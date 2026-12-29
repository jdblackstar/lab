"""Report the predeclared primary family and empirical variance diagnostics."""

import json
import numpy as np

from common import OUT, csv_rows, holm, write_csv, write_json


def family(bot, model):
    assert (model["first"], model["second"]) == ("Q4", "Q1")
    valid = model["p"] != ""
    p = [float(bot["p"]), float(model["p"]) if valid else 1.0]
    hb, hm = holm(p)
    effect = float(model["error"])
    interval = [float(model["joint_" + v]) for v in ("lo", "hi")]
    box = [float(model["kl_" + v]) for v in ("lo", "hi")]
    return dict(
        bot_brier_gain=dict(
            estimate=bot["mean"],
            fixed95=bot["bootstrap"],
            joint95=bot["joint"]["brier95"],
            p=p[0],
            holm=hb,
            reject=bool(hb <= 0.05),
            practical_gain=bool(hb <= 0.05 and bot["mean"] >= 0.005),
        ),
        model_error=dict(
            estimate=effect,
            valid_t=valid,
            fixed95=[float(model["fixed_" + v]) for v in ("lo", "hi")],
            joint95=interval,
            conservative95=box,
            p=p[1] if valid else None,
            holm=hm if valid else None,
            reject=bool(hm <= 0.05),
            practical_miss=bool(hm <= 0.05 and abs(effect) >= 0.10),
            supports_agreement=valid and max(map(abs, interval)) < 0.10,
            agreement_bounded=max(map(abs, box)) < 0.1,
        ),
    )


def dependence(prefix, y, pairs):
    """Ratio of measured seed variance to hypothetical iid Bernoulli variance.

    Use descriptive labels rather than ICC estimates. Role-specific means can
    differ and the four roles are deterministic blocks, not exchangeable trials.
    """
    result = []
    for i, (a, b) in enumerate(pairs):
        x = y[:, i]
        p = x.mean()
        v = x.mean(-1).var(ddof=1)
        independent = x.var(0, ddof=1).sum() / 16
        result.append(
            dict(
                panel=prefix,
                left=a,
                right=b,
                blocks=len(x),
                score=p,
                block_se=np.sqrt(v / len(x)),
                iid_bernoulli_se=np.sqrt(p * (1 - p) / (4 * len(x))),
                independent_roles_se=np.sqrt(independent / len(x)),
                vs_bernoulli=4 * v / (p * (1 - p)) if 0 < p < 1 else "",
                vs_roles=v / independent if independent > 0 else "",
            )
        )
    return result


def main():
    from botfit import PAIRS, panel
    import localfit as loc

    record = json.loads((OUT / "bot.json").read_text())["primary"]
    primary = csv_rows(OUT / "local_transfer.csv")[0]
    write_json(OUT / "primary.json", family(record, primary))
    rows = dependence("heuristic", panel("test", 2001, 128, PAIRS), PAIRS)
    rows.extend(
        dependence("anchor", loc.games(loc.CAL), [(n, loc.SCRIPT) for n in loc.NAMES])
    )
    for key, pair in zip(loc.DIRECT, loc.PAIRS, strict=True):
        rows.extend(dependence("direct", loc.games([key]), [pair]))
    write_csv(OUT / "seed_variance.csv", rows)


if __name__ == "__main__":
    main()
