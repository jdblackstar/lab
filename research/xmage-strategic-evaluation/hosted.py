"""Offline planning, forecasting and analysis for the unrun hosted triangle.

This script cannot send a request. It consumes the pinned runner's outputs only.
"""

import argparse
from collections import Counter
import json

import numpy as np
from scipy.special import expit

from budget import LUNA, NANO, USD, status
from collect import ALLOCATION, SIZES, STUDY, phase_plan
from common import OUT, RNG, block_weights, ci, star, role_star, write_csv, write_json
from evaluate import evaluate
from panels import blocks, panel, offsets
from trace_data import records, read_game
from transfer import transfer_rows

PAIR = [("L", "N")]
FORECAST = OUT / "llm_forecasts.json"


def reconcile(ledger, phase, calls):
    """Match the runner and the persistent financial side by phase and model."""
    receipts = Counter()
    for r in ledger["rows"]:
        if r["phase"] != phase:
            continue
        if not r["settled"]:
            raise ValueError("Unsettled dispatch")
        for field in ("n", "inputs", "outputs"):
            receipts[r["model"], field] += r[field]
    if not receipts or receipts != calls:
        raise ValueError("Trace and receipt totals disagree")


def verified(phase):
    """Require full plan/index coverage, per-game rating eligibility and audit."""
    left, right, seed, n, _ = phase_plan(phase, True)
    root = STUDY / "private" / phase / "eval/monitors/file"
    total = sum(
        sum(v.values()) for v in json.loads((root / "plan.json").read_text()).values()
    )
    logs = list(
        map(json.loads, (root / "traces/stream.index.jsonl").read_text().splitlines())
    )
    ids = {e["id"] for e in logs}
    assert total == len(logs) == len(ids) == 4 * n and all(
        e["ok"] and not e["num_errors"] and not e["timeout"] for e in logs
    )
    scores = np.full((n, 4), np.nan)
    caps = 0
    calls = Counter()
    for r in records(root):
        ids.remove(r["id"])
        g = read_game(r)
        assert not isinstance(g, str) and r["ok"] and not r["errors"]
        task = r["task"]["data"]
        actors = {t["info"]["seat"]: t["agent"]["config"]["model"] for t in r["traces"]}
        assert actors == (
            {"player_a": left, "player_b": right} if right else {"player_a": left}
        )
        for trace in r["traces"]:
            model = actors[trace["info"]["seat"]]
            calls[model, "n"] += len(trace["calls"])
            calls[model, "inputs"] += trace["num_input_tokens"]
            calls[model, "outputs"] += trace["num_output_tokens"]
        assert task["pilot_seat"] == "player_a" and g.cluster == task["seed"]
        if g.forfeit:
            caps += 1
        else:
            check = r["traces"][0]["info"]["recording_audit"]
            assert check["privacy_passed"] and check["model_prompt_privacy_passed"]
        j = 2 * int(task["pilot_deck"] == "deck_b") + int(
            task["pilot_play_order"] == "draw"
        )
        i = task["seed"] - seed
        assert 0 <= i < n and np.isnan(scores[i, j])
        scores[i, j] = 0.5 if g.winner is None else int(g.winner == "player_a")
    assert not ids and np.isfinite(scores).all()
    ledger = (
        status(STUDY / "private/mock/simulation.sqlite3")
        if phase == "mock"
        else status()
    )
    reconcile(ledger, phase, calls)
    return scores, caps


def allocation(ledger, caps):
    if ledger["reservations"] or max(caps) >= 2:
        raise ValueError("Reassess incomplete receipts or frequent pilot forfeits")
    rows = ledger["rows"]
    if {(r["phase"], r["model"], r["settled"]) for r in rows} != {
        ("pilot-l", LUNA, 1),
        ("pilot-n", NANO, 1),
    } or any(r["cost"] <= 0 for r in rows):
        raise ValueError("Expected settled pilots only")
    cost = sum(r["cost"] for r in rows)
    if cost != ledger["settled"]:
        raise ValueError("Unconfirmed prices")
    for cal, test in SIZES:
        projection = cost * (cal + test)
        if (
            projection < 24 * USD
            or (projection == 24 * USD and (cal, test) == SIZES[0])
        ) and projection - cost <= ledger["ledger_headroom"]:
            return dict(
                calibration=cal,
                test=test,
                baseline_nanodollars=cost,
                estimate_usd=projection / USD,
            )
    raise ValueError("No registered allocation meets the cost target")


def fit(y, m, n):
    def expand(p):
        return np.broadcast_to(p[..., None, None], (*p.shape, 1, 4))

    s = y.mean(-1)
    return dict(
        star=expand(star(s, 4 * n)[..., 0, 1]),
        prior4=expand(star(s, 4 * n, 4)[..., 0, 1]),
        prior10=expand(star(s, 4 * n, 10)[..., 0, 1]),
        role_star=role_star(y[..., 0, :], y[..., 1, :], m, n)[..., None, :],
        mirror=expit(offsets(m, n))[..., None, :],
        intuitive=expand(np.full(s.shape[:-1], 0.65)),
        coin=expand(np.full(s.shape[:-1], 0.5)),
    )


def forecast(anchors, m, actual=None):
    n = len(anchors)
    point = fit(anchors.mean(0), m.mean(0), n)
    w = block_weights(n, 50000, RNG + 272)
    forecasts = fit(blocks(w, anchors), w @ m, n)
    if actual is None:
        write_json(
            FORECAST,
            dict(
                blocks=n,
                probabilities=point,
                interval={k: ci(v.mean(-1)) for k, v in forecasts.items()},
            ),
        )
    else:
        saved = json.loads(FORECAST.read_text())
        for k, p in point.items():
            np.testing.assert_allclose(p, saved["probabilities"][k], rtol=0, atol=1e-12)
        evaluate("hosted", actual[:, None, :], PAIR, point)
        boot = block_weights(len(actual), 50000, RNG + 273) @ actual.mean(1)
        rows = transfer_rows(
            PAIR,
            anchors.mean(-1),
            actual.mean(1)[:, None],
            ([0], [1]),
            boot[:, None],
            forecasts["star"][..., 0],
        )
        write_csv(OUT / "hosted_transfer.csv", rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["mock", "plan", "freeze", "score"])
    phase = parser.parse_args().phase
    if phase == "mock":
        scores, caps = verified("mock")
        print("Mock audited games", scores.size - caps, "forfeits", caps)
        return
    pilots = [verified("pilot-" + s) for s in ("l", "n")]
    if phase == "plan":
        spec = allocation(status(), [k for _, k in pilots])
        if ALLOCATION.exists():
            assert spec == json.loads(ALLOCATION.read_text())
        else:
            write_json(ALLOCATION, spec)
        print(spec)
        return
    y = np.stack(
        [
            np.vstack([p, verified("cal-" + s)[0]])
            for s, (p, _) in zip(("l", "n"), pilots, strict=True)
        ],
        axis=1,
    )
    mirror = panel("mirror", 5001, 64, [("scripted_v1", "scripted_v1")])[: len(y), 0]
    forecast(y, mirror, verified("direct")[0] if phase == "score" else None)


if __name__ == "__main__":
    main()
