"""How much of the finishing diagnostic could affect the original tournament?

This uses the engine answer key with hindsight. It is not a policy evaluation.
"""

import json
import numpy as np

from common import OUT, csv_rows, star, losses, write_csv
from finish import CASES, REPLAYS, WINS, counts, key
from finish_triggers import FILE, analyze
from localfit import CAL, DIRECT, PAIRS, INDEX, games


def proofs():
    rows = csv_rows(CASES)
    extra = csv_rows(FILE)
    analyze(extra)
    alt = {key(r): r for r in extra}
    primary = []
    for won, ledger in [(0, REPLAYS), (1, WINS)]:
        replay = csv_rows(ledger)
        counts(rows, replay, wins=bool(won))
        primary.extend(replay)
    assert len(primary) == len({key(r) for r in primary})
    final = [alt.pop(key(r), r) for r in primary]
    assert not alt
    return {key(r): r for r in rows}, (
        ("observed", []),
        ("strict", primary),
        ("with_prowess", final),
    )


def apply(values, phases, starts, keys):
    y = values.copy()
    for phase, seed, role in keys:
        if phase not in phases:
            continue
        i, j = seed - starts, phases.index(phase)
        assert 0 <= i < len(y)
        red_left = int(role >= 2)
        assert y[i, j, role] == 1 - red_left
        y[i, j, role] = red_left
    return y


def effect():
    records, levels = proofs()
    cal_base, direct_base = games(CAL), games(DIRECT)
    assert cal_base.shape == (64, 4, 4) and direct_base.shape == (48, 6, 4)
    lock = json.loads((OUT / "local_forecasts.json").read_text())
    assert lock["direct_order"] == [list(p) for p in PAIRS]
    frozen = np.array(lock["probabilities"]["star"])
    summary, odds = [], []
    for label, eligible in levels:
        checked = [r for r in eligible if r["status"] == "forced"]
        changed = {key(r) for r in checked if int(records[key(r)]["red_score"]) == 0}
        time = [
            int(r["control_actions"]) - int(r["actions"])
            for r in checked
            if key(r) not in changed
        ]
        cal = apply(cal_base, CAL, 5001, changed)
        direct = apply(direct_base, DIRECT, 6001, changed)
        ps = star(cal.mean((0, 2)), 256)[tuple(INDEX)]
        if label == "observed":
            np.testing.assert_allclose(
                np.broadcast_to(ps[:, None], frozen.shape), frozen, rtol=1e-12
            )
        scores = direct.mean((0, 2))
        brier, log = losses(direct, ps[None, :, None])
        summary.append(
            dict(
                sample=label,
                forced=len(checked),
                loss_flips=len(changed),
                faster=len(time),
                saved=sum(time),
                median_saved=float(np.median(time)) if time else "",
                cal_changes=int((cal != cal_base).sum()),
                direct_changes=int((direct != direct_base).sum()),
                max_forecast_shift=max(abs(ps - frozen[:, 0])),
                correct=int((np.sign(ps - 0.5) == np.sign(scores - 0.5)).sum()),
                brier=brier.mean(),
                log_loss=log.mean(),
                mae=np.abs(ps - scores).mean(),
            )
        )
        for (a, b), p, s in zip(PAIRS, ps, scores, strict=True):
            odds.append(dict(sample=label, first=a, second=b, forecast=p, score=s))
    return summary, odds


if __name__ == "__main__":
    summary, pairs = effect()
    write_csv(OUT / "finish_effect.csv", summary)
    write_csv(OUT / "finish_effect_pairs.csv", pairs)
