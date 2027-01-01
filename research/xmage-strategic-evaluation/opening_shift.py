"""Does the benefit of keeping travel by deck? See OPENING_SHIFT.md."""

import argparse
import json

import numpy as np
from scipy.special import expit

from common import (
    DATA,
    OUT,
    RNG,
    block_weights,
    ci,
    csv_rows,
    holm,
    losses,
    skill,
    write_json,
)
from localfit import NAMES, calibration
from model_choice import raw
from panels import blocks, marginal_fit
from payoffs import positive

LOCK = OUT / "opening_shift_forecast.json"


def by_deck(x):
    return x.reshape(*x.shape[:-1], 2, 2).mean(-1)


def forecast(a, m, n):
    """Only spokes and script mirrors. Return [..., model, Q1K's deck]."""
    rates = by_deck(a)
    before, after, rival = [rates[..., NAMES.index(k), :] for k in ("Q1", "Q1K", "Phi")]
    base = skill(before, 2 * n)
    # marginal_fit uses four games/block. With n/2 it smooths 2n games,
    # matching the average of the two separately smoothed deck rates.
    gain = marginal_fit(after.mean(-1, keepdims=True), base, n / 2)
    mirror = by_deck(m)
    correction = skill(rival[..., ::-1], 2 * n) + skill(
        (mirror + 1 - mirror[..., ::-1]) / 2, 4 * n
    )
    return expit(
        np.stack([base + gain, skill(after, 2 * n)], -2) - correction[..., None, :]
    )


def views(phases):
    """Both versions in seat B. Preserve initiative within each color."""
    x, stops = raw(phases)
    return 1 - x[..., ::-1], stops[..., ::-1]


def endpoints(x, q):
    delta = x[..., 1, :] - x[..., 0, :]
    scores = losses(x[..., None, 1, :], q)[0].mean(-1)
    return np.stack(
        [delta[..., 0] - delta[..., 1], scores[..., 0] - scores[..., 1]], -1
    )


def adverse(x, stops, q):
    """Both endpoints are affine in the four scores for fixed forecasts."""
    lo = by_deck(x * (1 - stops)).mean(0)
    hi = lo + by_deck(stops).mean(0)
    corners = np.indices((2,) * 4).reshape(4, -1).T.reshape(-1, 2, 2)
    scores = endpoints(np.where(corners, hi, lo), q)
    return np.stack([scores.min(0), scores.max(0)])


def test_heldout(a, m, q, x, stops):
    n = len(x)
    z = by_deck(x)
    d = endpoints(z, q)
    mean, _, p = positive(d)
    omitted = (d.sum(0) - d) / (n - 1)
    omit_p = np.array([holm(positive(np.delete(d, i, axis=0))[2]) for i in range(n)])
    wt = block_weights(n, 20000, RNG + 1500)
    wc = block_weights(len(a), 20000, RNG + 1501)
    fits = forecast(blocks(wc, a), wc @ m, len(a))
    refit = endpoints(blocks(wt, z), fits)
    return dict(
        blocks=n,
        order=["white_minus_red_gain", "one_minus_two_brier"],
        mean=mean,
        p=p,
        holm=holm(p),
        fixed95=ci(wt @ d),
        joint_brier95=ci(refit[:, 1]),
        adverse=adverse(x, stops, q),
        leave_one=[omitted.min(0), omitted.max(0)],
        leave_one_holm=[omit_p.min(0), omit_p.max(0)],
        leave_one_below_05=(omit_p < 0.05).sum(0),
        brier=losses(z.mean(0)[1], q)[0].mean(-1),
        log_loss=losses(z.mean(0)[1], q)[1].mean(-1),
    )


def main(action):
    a, m = calibration()
    q = forecast(a.mean(0), m.mean(0), len(a))
    spec = dict(
        roles=["White", "Red"],
        versions=["Q1", "Q1K"],
        estimators=["common_shift", "by_deck"],
        predictions=q.tolist(),
    )
    if action == "freeze":
        with LOCK.open("x") as f:
            f.write(json.dumps(spec, indent=2) + "\n")
        return
    assert spec == json.loads(LOCK.read_text())
    x, stops = views(["directp1", "directpk"])
    result = test_heldout(a, m, q, x, stops)
    # Post hoc sensitivity to a technical retry, separate from the cap rule.
    retried = np.zeros_like(x)
    for j, key in enumerate(["directp1", "directpk"]):
        path = DATA / f"{key}_interrupted.csv"
        if path.exists():
            for r in csv_rows(path):
                retried[int(r["seed"]) - 6001, j, 3 - int(r["role"])] = 1
    if retried.any():
        result["retry_bounds"] = adverse(x, retried, q)
        result["caps_and_retries"] = adverse(x, np.maximum(stops, retried), q)
        lo = (x * (1 - retried)).mean((0, 2))
        result["score_retry_bounds"] = [lo, lo + retried.mean((0, 2))]
        result["retry_holm_all_losses_then_all_wins"] = [
            holm(positive(endpoints(by_deck(np.where(retried, score, x)), q))[2])
            for score in (0.0, 1.0)
        ]
    result["scores"] = {
        "script": by_deck(raw(["cal1", "calk"])[0]).mean(0),
        "Q4": by_deck(views(["direct41", "direct4k"])[0]).mean(0),
        "Phi": by_deck(x).mean(0),
    }
    write_json(OUT / "opening_shift.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["freeze", "results"])
    main(parser.parse_args().action)
