"""Paired script-to-peer transfer test. Only the explicit play command runs models."""

import argparse
import json

from local_models import PRIVATE, STUDY, PLANS, Q4, TARGET, KEEP, PHI

N, M = 384, 192
ANCHOR = ("changeScript", "changeScriptT")
BASE = ("changeK", "changePhi")
TEST = ("changeKT", "changePhiT")
LOCK = STUDY / "results/change_forecasts.json"


def enroll():
    for k, model in zip(ANCHOR, [Q4, TARGET], strict=True):
        PLANS[k] = (model, None, 15001, N, 4)
    for phases, model in [(BASE, Q4), (TEST, TARGET)]:
        for k, opponent in zip(phases, [KEEP, PHI], strict=True):
            PLANS[k] = (model, opponent, 20001, M, 4)


def project(script, control, n, m):
    from scipy.special import expit
    from common import skill

    delta = skill(script[..., 1], 4 * n) - skill(script[..., 0], 4 * n)
    return expit(skill(control, 4 * m) + delta[..., None])


def forecast(a, b):
    """One row per seed. Columns are script arms or peer controllers."""
    assert a.shape[1:] == b.shape[1:] == (2,)
    return dict(
        script_blocks=len(a),
        peer_blocks=len(b),
        peer_order=["Q1K", "Phi"],
        script_order=["Q4", "Q4T"],
        script=a.mean(0),
        control=b.mean(0),
        predicted=project(a.mean(0), b.mean(0), len(a), len(b)),
    )


def analyze(a, b, y, frozen):
    import numpy as np
    from scipy.stats import t
    from common import RNG, block_weights, ci, losses
    from transfer import log_estimate

    for key, val in forecast(a, b).items():
        if key.endswith("order"):
            assert val == frozen[key]
        else:
            np.testing.assert_allclose(frozen[key], val, rtol=0, atol=1e-12)
    assert y.shape == b.shape
    n, m = len(a), len(b)
    q = np.asarray(frozen["predicted"])
    gap = y.mean(0) - q
    # Influence of the shared script change, plus the paired peer contribution.
    slope = q * (1 - q)
    _, u = log_estimate(a)
    _, v = log_estimate(b)
    first = slope.mean() * (u[:, 1] - u[:, 0])
    second = (y - v * slope).mean(1)
    se = np.sqrt(first.var(ddof=1) / n + second.var(ddof=1) / m)
    valid = se > 1e-12 and all((np.ptp(x, axis=0) > 0).all() for x in (a, b, y))
    radius = t.ppf(0.975, min(n, m) - 1) * se
    wa = block_weights(n, 20000, RNG + 904)
    wb = block_weights(m, 20000, RNG + 905)
    boot = wb @ y - project(wa @ a, wb @ b, n, m)
    return dict(
        observed=y.mean(0),
        script_change=a[:, 1].mean() - a[:, 0].mean(),
        script_change95=ci(wa @ (a[:, 1] - a[:, 0])),
        peer_changes=(y - b).mean(0),
        per_peer_change95=ci(wb @ (y - b)),
        predicted_changes=q - b.mean(0),
        brier_gain_vs_unchanged=(losses(y, b.mean(0))[0] - losses(y, q)[0]).mean(),
        peer_change95=ci(wb @ (y - b).mean(1)),
        miss=gap,
        mean_miss=gap.mean(),
        standard_error=se if valid else None,
        p=2 * t.sf(abs(gap.mean()) / se, min(n, m) - 1) if valid else None,
        t95=[gap.mean() - radius, gap.mean() + radius] if valid else None,
        bootstrap95=ci(boot.mean(1)) if valid else None,
        per_peer_bootstrap95=ci(boot) if valid else None,
    )


def measure(keys):
    from localfit import games
    from panels import field
    from integrity import totals

    for k in keys:
        totals(k)
        if k in ANCHOR + BASE + TEST:
            from prefix_audit import reconcile

            path = STUDY / "data" / f"{k}_prefixes.json"
            reconcile(json.loads(path.read_text()), [k])
    data = games(keys, keep=True)
    return field(data, "score").mean(-1), field(data, "audit"), field(data, "score")


def run_analysis(action):
    from common import OUT, write_csv, write_json
    from menu_deck import assess, by_deck, extreme, flags, frozen

    a, b = measure(ANCHOR), measure(BASE)
    script, base = by_deck(a[2]), by_deck(b[2])
    if action == "freeze":
        if LOCK.exists() or any(
            (PRIVATE / k).exists() or (STUDY / "data" / (k + ".csv")).exists()
            for k in TEST
        ):
            raise FileExistsError("Lock forecasts once and before any validation games")
        write_json(LOCK, dict(forecast(a[0], b[0]), deck=frozen(script, base)))
        return
    saved = json.loads(LOCK.read_text())
    y = measure(TEST)
    result = score_panels(a, b, y, saved)
    result["deck"], loo = assess(
        script, base, by_deck(y[2]), saved["deck"]["predictions"], starts=(15001, 20001)
    )
    result["deck"]["adverse"] = extreme(
        b[2], y[2], flags(BASE, b[1]), flags(TEST, y[1])
    )
    write_csv(OUT / "change_deck_loo.csv", loo)
    write_json(OUT / "change_results.json", result)


def score_panels(a, b, y, frozen):
    import numpy as np

    result = analyze(a[0], b[0], y[0], frozen)

    def extreme(data, value):
        _, audit, score = data
        return (audit * score + (1 - audit) * value).mean((0, 2))

    # A cap in either seat can hide either winner. Bound the operational gap.
    result["forfeits"] = [(1 - x[1]).sum((0, 2)) for x in (a, b, y)]
    result["uncapped_range"] = [
        (
            extreme(y, u)
            - project(
                extreme(a, np.array([u, 1 - u])[:, None]),
                extreme(b, 1 - u),
                len(a[0]),
                len(b[0]),
            )
        ).mean()
        for u in (0, 1)
    ]
    return result


if __name__ == "__main__":
    enroll()
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["play", "extract", "freeze", "score"])
    parser.add_argument("phase", choices=ANCHOR + BASE + TEST, nargs="?")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if (args.phase is None) != (args.action in ("freeze", "score")) or (
        args.resume and args.action != "play"
    ):
        parser.error("Use a phase only for play or extract, and resume only with play")
    if args.action == "play":
        from local_models import run

        if args.phase in TEST and not LOCK.is_file():
            parser.error("Run freeze first")
        run(args.phase, resume=args.resume)
    elif args.action == "extract":
        from trace_data import convert
        from prefix_audit import audit_phases
        from common import DATA, write_json

        convert(args.phase)
        write_json(DATA / f"{args.phase}_prefixes.json", audit_phases([args.phase]))
    else:
        run_analysis(args.action)
