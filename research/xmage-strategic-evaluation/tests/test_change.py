"""Synthetic tests of enrollment, choice, holdout gates and fresh peer panels."""

import json
from datetime import timedelta

import numpy as np
import pytest

import change as c
import formats
import model_choice
from common import csv_rows


def test_time_and_storage_caps_and_first_valid_size():
    free = (20 * 1024 + 160 * 16 * 40) * 2**20
    times = [4700, 7300]
    assert c.capacity(31500, free, times, 128) == 40
    assert c.capacity(31499, free, times, 128) == 32
    assert c.capacity(40000, free - 1, times, 128) == 32
    assert c.capacity(12599, free, times, 128) == 0
    assert c.capacity(50000, free, times, 8) == 0
    assert c.capacity(1000000, 10**12, times, 16) == 64


def data():
    rng = np.random.default_rng(91)
    out = {}
    for phase, n, p in [
        (c.ANCHOR, 32, [0.3, 0.6]),
        (c.BASE, 16, [0.4, 0.7]),
        (c.TEST, 16, [0.3, 0.5]),
    ]:
        y = rng.binomial(1, np.array(p)[None, :, None], (n, 2, 4))
        out[phase] = (y.mean(-1), np.ones_like(y), y)
    return out


def test_score_direction_and_every_omission():
    x = data()
    a, b, y = [x[k][0] for k in (c.ANCHOR, c.BASE, c.TEST)]
    rule = model_choice.select(x[c.ANCHOR][2][:16], ("Q4", "Q4T"))
    assert rule["selected"] == "Q4T"
    outcome = c.summarize(rule, x[c.ANCHOR], x[c.BASE], x[c.TEST], c.forecast(a, b))
    choice = outcome["choice"]
    assert choice["reference_order"] == ["Q1K", "Phi"]
    assert choice["option"]["reference"]["change"] == (y - b).mean()
    assert choice["option"]["script"]["change"] == (a[16:, 1] - a[16:, 0]).mean()
    np.testing.assert_allclose(outcome["uncapped_range"], outcome["mean_miss"])
    rows = c.omissions(a, b, y)
    assert len(rows) == 48
    for r in rows:
        seed = r["omitted"]
        new = a if seed >= 12001 else np.delete(a, seed - 8101, axis=0)
        base, test = [
            np.delete(v, seed - 12001, axis=0) if seed >= 12001 else v for v in (b, y)
        ]
        v = (test.mean(0) - c.forecast(new, base)["predicted"]).mean()
        assert abs(r["mean_miss"] - v) < 1e-12


def test_forecast_before_any_target_and_deterministic_rebuild(tmp_path, monkeypatch):
    for attr in ("OUT", "DATA", "PRIVATE"):
        monkeypatch.setattr(c, attr, tmp_path)
    for attr in ("CLOCK", "DECISION", "LOCK"):
        monkeypatch.setattr(c, attr, tmp_path / getattr(c, attr).name)
    file = tmp_path / "format_blocks.json"
    file.write_text(json.dumps(dict(start=8101, blocks=32)))
    monkeypatch.setattr(formats, "LOCK", file)
    plans = c.PLANS.copy()
    for mod in (c, formats):
        monkeypatch.setattr(mod, "PLANS", plans)
    x = data()
    monkeypatch.setattr(model_choice, "raw", lambda keys: (x[keys][2], 1 - x[keys][1]))
    monkeypatch.setattr(c, "measure", x.__getitem__)
    at = (c.UNTIL - timedelta(seconds=12600)).isoformat()
    c.CLOCK.write_text(
        json.dumps(
            dict(
                usable=12600,
                at=at,
                times=[4700, 7300],
                script=32,
                free=10**12,
                blocks=16,
            )
        )
    )
    c.research("decide")
    assert c.register() == list(c.BASE + c.TEST)
    assert plans[c.BASE[0]] == (c.Q4, c.KEEP, 12001, 16, 4)
    assert plans[c.TEST[1]] == (c.TARGET, c.PHI, 12001, 16, 4)
    started = tmp_path / c.TEST[0]
    started.mkdir()
    with pytest.raises(FileExistsError):
        c.research("freeze")
    started.rmdir()
    c.research("freeze")
    with pytest.raises(FileExistsError):
        c.research("freeze")
    c.research("score")
    actual = (tmp_path / "target_transfer.json").read_bytes()
    assert len(csv_rows(tmp_path / "target_loo.csv")) == 48
    monkeypatch.setattr(c, "PRIVATE", tmp_path / "no-records")
    monkeypatch.setattr(c, "LOCK", tmp_path / "regenerated.json")
    monkeypatch.setattr(c, "power", lambda: None)
    c.research("rebuild")
    assert actual == (tmp_path / "target_transfer.json").read_bytes()
