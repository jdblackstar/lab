"""Score a dictionary of frozen probability arrays on the same balanced games."""

from __future__ import annotations

import numpy as np

from common import OUT, ROLES, block_test, holm, losses, write_csv


def summary(x, null=0):
    mean, lo, hi, p = block_test(x, null)
    # The one-contrast tables use strict JSON. Preserve a constant sample as
    # an observed mean with unavailable limits and no evidence for rejection.
    if not np.isfinite(lo):
        assert np.isfinite(mean) and p == 1 and np.ptp(x) < 1e-11
        return dict(mean=mean, lo=None, hi=None, p=1.0)
    return dict(mean=mean, lo=lo, hi=hi, p=p)


def comparison(y, p, q, metric=0):
    """Positive means lower loss under q, conditional on the frozen fits."""
    delta = losses(y, p)[metric] - losses(y, q)[metric]
    return delta.mean(axis=(1, 2))


def decompose(y, baseline, p):
    """Score the balanced edge means separately from role-specific variation.

    For independent blocks, the squared residual of the sample mean has
    upward bias Var(X)/B. Estimate this term per edge before averaging.
    The correction is common to all frozen forecasts and cancels in gains.
    """
    x = y.mean(-1)
    q = p.mean(-1)
    variance = x.var(0, ddof=1).mean() / len(x)
    out = dict(
        sampling_mse=variance,
        corrected_edge_mse=np.mean((x.mean(0) - q) ** 2) - variance,
    )
    marginal = comparison(y, baseline.mean(-1, keepdims=True), q[:, None])
    within = comparison(y, baseline, p) - marginal
    for name, gain in [("balanced_gain", marginal), ("role_gain", within)]:
        mean, lo, hi, _ = block_test(gain)
        out[name] = mean
        out[name + "_lo"] = lo if np.isfinite(lo) else ""
        out[name + "_hi"] = hi if np.isfinite(hi) else ""
    return out


def evaluate(prefix, y, pairs, forecasts, baseline="star"):
    """y[seed,pair,role], predictions[pair,role]. Bins fixed before testing."""
    assert y.shape[1:] == (len(pairs), 4)
    empirical = y.mean(0)
    edge = empirical.mean(-1)
    _, lo, hi, _ = block_test(y.mean(-1))
    summary_rows = []
    details = []
    bins = []
    for k, p in forecasts.items():
        assert p.shape == empirical.shape and ((p > 0) & (p < 1)).all()
        avg = p.mean(-1)
        direction = np.sign(avg - 0.5).astype(int)
        direction[np.abs(avg - 0.5) < 1e-10] = 0
        true = np.sign(edge - 0.5).astype(int)
        delta_avg = avg - edge
        loss, logloss = losses(y, p)
        predictor = forecasts[baseline]
        diff = comparison(y, predictor, p)
        logdiff = comparison(y, predictor, p, 1)
        row = dict(
            model=k,
            brier=loss.mean(),
            log_loss=logloss.mean(),
            gain=diff.mean(),
            log_gain=logdiff.mean(),
            marginal_brier=losses(y, avg[:, None])[0].mean(),
            edge_mae=abs(delta_avg).mean(),
            edge_rmse=np.sqrt(np.mean(delta_avg**2)),
            cell_mae=abs(p - empirical).mean(),
            max_abs_edge_error=abs(delta_avg).max(),
            correct=((true == direction) & (true != 0)).sum(),
            wrong=(true * direction < 0).sum(),
            tied=(true * direction == 0).sum(),
            predicted=p.mean(),
            actual=empirical.mean(),
            **decompose(y, predictor, p),
        )
        for values, label in [(diff, "gain"), (logdiff, "log_gain")]:
            test = summary(values)
            for z in ["lo", "hi", "p"]:
                row[f"{label}_{z}"] = test[z] if np.ptp(values) > 1e-14 else ""
        summary_rows.append(row)
        for i, (a, b) in enumerate(pairs):
            detail = dict(
                left=a,
                right=b,
                model=k,
                forecast=avg[i],
                actual=edge[i],
                lo=lo[i],
                hi=hi[i],
                observed_minus_forecast=-delta_avg[i],
                brier=loss[:, i].mean(),
                log_loss=logloss[:, i].mean(),
            )
            for c, r in enumerate(ROLES):
                detail[f"forecast_{r}"] = p[i, c]
                detail[f"actual_{r}"] = empirical[i, c]
            details.append(detail)
        for j in range(5):
            take = (p >= j / 5) & (p < (j + 1) / 5)
            if not take.any():
                continue
            stats = summary(y[:, take].mean(1))
            bins.append(
                dict(
                    model=k,
                    lower=j / 5,
                    upper=(j + 1) / 5,
                    cells=int(take.sum()),
                    games=int(take.sum() * len(y)),
                    predicted=p[take].mean(),
                    observed=stats["mean"],
                    lo=stats["lo"],
                    hi=stats["hi"],
                )
            )
    # Exploratory family for the table of frozen-test comparisons, including
    # direct-frequency references. Primary inference is separately prespecified.
    for row, adj in zip(
        summary_rows,
        holm([x["gain_p"] if x["gain_p"] != "" else 1 for x in summary_rows]),
        strict=True,
    ):
        row["table_holm"] = adj if row["gain_p"] != "" else ""
    write_csv(OUT / f"{prefix}_metrics.csv", summary_rows)
    write_csv(OUT / f"{prefix}_edges.csv", details)
    write_csv(OUT / f"{prefix}_calibration.csv", bins)
    return summary_rows
