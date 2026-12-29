import sqlite3
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
import multiprocessing

import pytest
import budget as b


def receipt(model=b.LUNA, i=2000, c=0, o=120, r=100):
    return dict(
        model=model,
        service_tier="default",
        usage=dict(
            prompt_tokens=i,
            prompt_tokens_details={"cached_tokens": c},
            completion_tokens=o,
            completion_tokens_details={"reasoning_tokens": r},
            total_tokens=i + o,
        ),
    )


def request():
    return dict(
        model=b.LUNA,
        reasoning_effort="none",
        stream=True,
        max_tokens=4096,
        messages=[
            dict(role="system", content="You pilot one seat in a Magic: ..."),
            dict(role="user", content="Decision 1"),
        ],
    )


def attempt(job):
    path, i = job
    try:
        return b.reserve(path, ("cal", "test")[i % 2], b.LUNA)
    except b.CapReached:
        return None


def test_global_concurrent_guard(tmp_path):
    path = tmp_path / "guard.db"
    b.initialize(path)
    with ProcessPoolExecutor(
        3, mp_context=multiprocessing.get_context("spawn")
    ) as pool:
        first = list(pool.map(attempt, [(path, i) for i in range(60)]))
    with ThreadPoolExecutor(12) as pool:
        more = list(pool.map(attempt, [(path, i) for i in range(32)]))
    assert len(set(filter(None, first))) == b.STUDY_CAP // b.ceiling(b.LUNA)
    assert not any(more)
    b.initialize(path)
    s = b.status(path)
    assert s["reservations"] <= b.STUDY_CAP < s["reservations"] + b.ceiling(b.LUNA)
    b.settle(path, next(filter(None, first)), receipt())
    assert b.reserve(path, "retry", b.LUNA)


def test_shared_provider_and_prior_usage(tmp_path):
    path = tmp_path / "db"
    b.initialize(path)
    with sqlite3.connect(path) as db:
        db.executemany(
            "INSERT INTO moves(id,provider,cost) VALUES (?,?,?)",
            [("o", "openai", 34 * b.USD), ("a", "anthropic", 9 * b.USD)],
        )
    with pytest.raises(b.CapReached):
        b.reserve(path, "one", b.LUNA)
    assert b.reserve(path, "other", b.NANO)


def test_global_limit_including_external_reservations(tmp_path, monkeypatch):
    path = tmp_path / "db"
    b.initialize(path)
    monkeypatch.setattr(b, "CAP", 10 * b.USD)
    with sqlite3.connect(path) as db:
        db.execute(
            "INSERT INTO moves(id,provider,cost) VALUES ('prior','anthropic',?)",
            (9 * b.USD,),
        )
    with pytest.raises(b.CapReached):
        b.reserve(path, "test", b.LUNA)


def test_ceiling_and_known_cost():
    assert (
        b.charge(b.NANO, 4096, receipt(b.NANO, c=1100))[0]
        == 900 * 200 + 1100 * 20 + 120 * 1250
    )
    assert b.charge(b.LUNA, 4096, receipt(i=272001))[0] == 272001 * 200 + 120 * 750
    for m, p in b.PRICES.items():
        assert b.ceiling(m) >= p.context * p.max_input_rate + 4096 * p.long_completion
        assert b.charge(m, 4096, receipt(m, i=p.context, o=4096, r=4096))[
            0
        ] <= b.ceiling(m)


def test_unresolved_kept_duplicate_rejected(tmp_path):
    path = tmp_path / "db"
    b.initialize(path)
    key = b.reserve(path, "a", b.LUNA, 256)
    with pytest.raises(sqlite3.IntegrityError):
        b.reserve(path, "a", b.LUNA, 256, key=key)
    for bad in [
        {},
        receipt(i=0),
        receipt(o=300),
        receipt(c=1),
        receipt(i=1.5),
        receipt(o=-2),
        receipt(r=200),
        receipt(b.NANO),
        receipt() | {"service_tier": "auto"},
        receipt() | {"usage": {}},
    ]:
        with pytest.raises((KeyError, ValueError)):
            b.settle(path, key, bad)
        assert b.status(path)["reservations"] == b.ceiling(b.LUNA, 256)
    assert b.settle(path, key, receipt()) == 260000
    with pytest.raises(ValueError):
        b.settle(path, key, receipt(i=100))
    assert b.status(path)["settled"] == 260000


def test_request_allowlist():
    assert b.prepare(request())["prompt_cache_options"] == {"mode": "explicit"}
    for bad in (
        dict(model="unpriced"),
        dict(tools=[]),
        dict(max_tokens=True),
        dict(max_tokens=4097),
        dict(reasoning_effort="high"),
        dict(n=2),
        dict(max_completion_tokens=1),
        dict(messages=[]),
        dict(stream=False),
        dict(service_tier="fast"),
        dict(prompt_cache_retention="24h"),
    ):
        with pytest.raises(ValueError):
            b.prepare(request() | bad)


def test_transport_admission_and_timeout(tmp_path, monkeypatch):
    import collect

    db = tmp_path / "one.sqlite3"
    monkeypatch.setattr(collect, "LIVE", db)
    b.initialize(db)

    class FakeClient:
        calls = 0

        def post(self, url, **kwargs):
            self.calls += 1
            assert b.status(db)["reservations"] == self.calls * b.ceiling(b.LUNA)
            assert kwargs["follow_redirects"] is False
            raise TimeoutError

    client = FakeClient()
    for phase in ("seat-a", "seat-b"):
        with pytest.raises(TimeoutError):
            collect.dispatch_live(b.prepare(request()), phase, client, "mock")
    monkeypatch.setattr(b, "STUDY_CAP", 2 * b.ceiling(b.LUNA))
    with pytest.raises(b.CapReached):
        collect.dispatch_live(b.prepare(request()), "retry", client, "mock")
    assert client.calls == 2
    assert b.status(db)["ledger_headroom"] == 0


def test_accounted_receipt_can_be_read_after_restart(tmp_path, monkeypatch):
    import collect

    db = tmp_path / "one.sqlite3"
    monkeypatch.setattr(collect, "LIVE", db)
    b.initialize(db)

    class FakeClient:
        status_code = 200

        def post(self, url, **kwargs):
            assert b.status(db)["reservations"] == b.ceiling(b.LUNA)
            return self

        def json(self):
            return receipt()

    collect.dispatch_live(b.prepare(request()), "mock", FakeClient(), "secret")
    b.initialize(db)
    assert b.status(db)["settled"] == 260000
    assert b.status(db)["reservations"] == 0


def test_old_or_missing_db_read_without_modification(tmp_path):
    db = tmp_path / "existing.sqlite3"
    assert b.status(db)["ledger_headroom"] == b.STUDY_CAP
    assert not db.exists()
    with sqlite3.connect(db) as con:
        con.execute(
            "CREATE TABLE moves (id TEXT PRIMARY KEY, provider TEXT, model TEXT, cost INTEGER, settled INTEGER DEFAULT 0, created TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        con.execute(
            "INSERT INTO moves(id, provider, cost) VALUES ('other','openai',?)",
            (33 * b.USD,),
        )
    before = db.read_bytes()
    assert b.status(db) == dict(
        reservations=0, settled=0, remaining=b.CAP, ledger_headroom=2 * b.USD, rows=[]
    )
    assert db.read_bytes() == before
    b.initialize(db)
    b.reserve(db, "pilot-l", b.LUNA)
    assert b.status(db)["ledger_headroom"] == 2 * b.USD - b.ceiling(b.LUNA)
    with pytest.raises(b.CapReached):
        b.reserve(db, "pilot-l", b.LUNA)


def test_unsettled_previous_run_stops_before_network(tmp_path, monkeypatch):
    import collect

    db = tmp_path / "existing.sqlite3"
    monkeypatch.setattr(collect, "LIVE", db)
    monkeypatch.setattr(
        collect, "lookup_key", lambda: pytest.fail("Should stop before key lookup")
    )
    b.initialize(db)
    b.reserve(db, "pilot-l", b.LUNA)
    with pytest.raises(RuntimeError, match="Unsettled"):
        collect.run_phase("pilot-n", tmp_path / "unused")


def test_hosted_design_limits_and_manifest(tmp_path, monkeypatch):
    from hosted import allocation
    import collect
    import json

    def ledger(cents):
        n = int(cents * b.USD // 100)
        return dict(
            reservations=0,
            settled=n,
            rows=[
                dict(phase="pilot-l", model=b.LUNA, settled=1, cost=n // 2),
                dict(phase="pilot-n", model=b.NANO, settled=1, cost=n - n // 2),
            ],
            ledger_headroom=31 * b.USD - n,
        )

    a = allocation(ledger(30), [0, 1])
    assert (a["calibration"], a["test"]) == (48, 32)
    assert a["estimate_usd"] == 24
    assert allocation(ledger(31), [0, 0])["calibration"] == 40
    a = allocation(ledger(45), [0, 0])
    assert (a["calibration"], a["test"]) == (24, 24)
    with pytest.raises(ValueError):
        allocation(ledger(100), [0, 0])
    for fail in (
        dict(reservations=1),
        dict(ledger_headroom=0),
        dict(rows=[]),
        dict(settled=0),
    ):
        with pytest.raises(ValueError):
            allocation(ledger(23) | fail, [0, 0])
    with pytest.raises(ValueError):
        allocation(ledger(24), [0, 2])
    path = tmp_path / "plan"
    monkeypatch.setattr(collect, "ALLOCATION", path)
    path.write_text(json.dumps(a))
    assert collect.phase_plan("pilot-n", True)[2:4] == (5001, 1)
    assert collect.phase_plan("cal-n", True)[2:4] == (5002, 23)
    assert collect.phase_plan("direct", True)[2:4] == (6001, 24)
    path.write_text(json.dumps(a | {"test": 21}))
    with pytest.raises(ValueError):
        collect.phase_plan("direct", True)


def test_offline_forecast_frozen_before_reveal(tmp_path, monkeypatch):
    import numpy as np
    import hosted
    import evaluate

    rng = np.random.default_rng(72)
    a = rng.binomial(1, 0.65, (48, 2, 4))
    m = rng.binomial(1, 0.5, (48, 4))
    t = rng.binomial(1, 0.5, (32, 4))
    path = tmp_path / "freeze.json"
    monkeypatch.setattr(hosted, "OUT", tmp_path)
    monkeypatch.setattr(evaluate, "OUT", tmp_path)
    monkeypatch.setattr(hosted, "FORECAST", path)
    hosted.forecast(a, m)
    saved = path.read_bytes()
    hosted.forecast(a, m, t)
    assert (
        path.read_bytes() == saved
        and (tmp_path / "hosted_transfer.csv").stat().st_size > 0
    )
    a[:, 0] = 1
    with pytest.raises(AssertionError):
        hosted.forecast(a, m, t)


def test_receipts_agree_by_model_not_just_sum(tmp_path):
    from collections import Counter
    from hosted import reconcile

    p = tmp_path / "account"
    b.initialize(p)
    totals = Counter()
    for model, n in [(b.NANO, 10), (b.LUNA, 14)]:
        token = b.reserve(p, "test", model)
        b.settle(p, token, receipt(model, i=n))
        totals[model, "n"] = 1
        totals[model, "inputs"] = n
        totals[model, "outputs"] = 120
    reconcile(b.status(p), "test", totals)
    totals[b.NANO, "inputs"] += 1
    totals[b.LUNA, "inputs"] -= 1
    with pytest.raises(ValueError, match="disagree"):
        reconcile(b.status(p), "test", totals)
    b.reserve(p, "test", b.LUNA)
    with pytest.raises(ValueError, match="Unsettled"):
        reconcile(b.status(p), "test", totals)
