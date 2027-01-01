"""Select between two controllers on half the scripted calibration seeds."""

import argparse
import json

import numpy as np

from common import OUT, RNG, block_test, block_weights, ci, holm, write_json
from localfit import games
from panels import field
from payoffs import positive

DECISION = OUT / "model_choice_forecast.json"


def select(y, actors=("Q1", "Q1K")):
    assert y.shape == (len(y), 2, 4) and len(y) >= 2
    if actors[0] == "Q1":
        assert len(y) == 32
    differences = (y[:, 1] - y[:, 0]).sum(-1)
    gap = differences.sum()
    return dict(
        start=actors[0],
        option=actors[1],
        training=y.mean((0, 2)).tolist(),
        selected=actors[int(gap > 0)],
        leave_one_changes=int(((gap - differences > 0) != (gap > 0)).sum()),
    )


def raw(phases):
    x = games(phases, keep=True)
    return field(x, "score"), field(x, "forfeit")


def changes(y, caps, reverse):
    """Shape seed x opponent x variant x role, variant order baseline then change."""
    if reverse:
        y = 1 - y[..., ::-1]
        caps = caps[..., ::-1]
    lo = y * (1 - caps)
    hi = lo + caps
    d = (y[:, :, 1] - y[:, :, 0]).mean(-1)
    sensitivity = np.stack(
        (
            (lo[:, :, 1] - hi[:, :, 0]).mean((0, -1)),
            (hi[:, :, 1] - lo[:, :, 0]).mean((0, -1)),
        )
    )
    return y.mean((0, 3)), d, sensitivity


def estimate(series, samples, adverse):
    mean, low, high, _ = block_test(series)

    def finite(x):
        return x if np.isfinite(x) else None

    return dict(
        change=mean,
        t95=[finite(low), finite(high)],
        bootstrap95=ci(samples),
        improvement_p=positive(series)[2],
        decline_p=positive(-series)[2],
        adverse=adverse,
    )


def analyze(spec, anchor, flags, cross, stops, *, reverse=True, refs=("Q4", "Phi")):
    levels, script, sc = changes(anchor[:, None], flags[:, None], False)
    peers, d, pc = changes(cross, stops, reverse)
    s = script[:, 0]
    z = d.mean(1)
    boot_s = block_weights(len(s), 50000, RNG + 1024) @ s
    boot_d = block_weights(len(d), 50000, RNG + 1025) @ d
    boot_z = boot_d.mean(1)
    score = estimate(s, boot_s, sc[:, 0])
    ref = estimate(z, boot_z, pc.mean(1))
    options = dict(
        script=score,
        reference=ref,
        **{
            name: estimate(d[:, i], boot_d[:, i], pc[:, i])
            for i, name in enumerate(refs)
        },
        target_minus_reference=s.mean() - z.mean(),
        gap_bootstrap95=ci(boot_s - boot_z),
    )
    adopt = spec["selected"] == spec["option"]
    p = np.array(
        [max(score["improvement_p"], ref[k]) for k in ("improvement_p", "decline_p")]
    )
    outcome = dict(
        decision=spec,
        reference_order=list(refs),
        script_scores=levels[0],
        reference_scores=peers,
        option=options,
        realized_change=np.array([s.mean(), z.mean()]) * int(adopt),
        test_order=["improve_both", "active_harm"],
        p=p if adopt else None,
        holm=holm(p) if adopt else None,
    )
    return outcome


def main(phase):
    a, f = raw(["cal1", "calk"])
    rule = select(a[:32])
    if phase == "freeze":
        if DECISION.exists():
            assert rule == json.loads(DECISION.read_text())
        else:
            write_json(DECISION, rule)
        return
    assert rule == json.loads(DECISION.read_text())
    test, flags = raw(["direct41", "direct4k", "directp1", "directpk"])
    result = analyze(
        rule, a[32:], f[32:], test.reshape(-1, 2, 2, 4), flags.reshape(-1, 2, 2, 4)
    )
    write_json(OUT / "model_choice.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["freeze", "results"])
    main(parser.parse_args().phase)
