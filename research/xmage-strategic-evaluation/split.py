"""Compare opponents with the same total budget per five-controller tournament."""

import argparse
import json
from pathlib import Path

from confirm import FIRST, FROZEN, N

OUT = Path(__file__).resolve().parent / "results"
PLAN = OUT / "split_forecasts.json"
BLOCKS = 128


def references():
    import numpy as np
    from botfit import PANEL, HELD

    return np.array([[PANEL.index(k) for k in PANEL if k not in pair] for pair in HELD])


def predict(x):
    """x[...,half,player,opponent]. Return [...,schedule,edge,peer] probabilities."""
    import numpy as np
    from allocation import odds
    from botfit import SIDES

    i, j = SIDES[:, :, None]
    ref = references()
    first = x[..., :, i, -np.ones_like(ref)]
    second = x[..., :, j, -np.ones_like(ref)]
    left = x[..., :, i, ref]
    right = x[..., :, j, ref]

    def smooth(v, n):
        return (v * n + 0.5) / (n + 1)

    def single(a, b, n):
        p = odds(smooth(a.mean(-3), n)[..., None], smooth(b.mean(-3), n)[..., None])
        return np.stack((p, p), -3)

    def both(a, b):
        return smooth(np.stack((a, b[..., ::-1, :, :]), -1), 128)

    return dict(
        script=single(first, second, 256),
        peer=single(left, right, 256),
        split=odds(both(first, left), both(second, right)),
        script_prior2=single(first, second, 128),
    )


def train():
    from botfit import PAIRS, POOL, TRAIN, panel
    from payoffs import matrix

    x = panel("train", 1001, 64, TRAIN)[:, :-1]
    return matrix(x, PAIRS, POOL).mean(-1).reshape(2, 32, len(POOL), len(POOL))


def plan():
    from botfit import PANEL, HELD
    from common import OUT, csv_rows
    import numpy as np

    fixtures = json.loads(FROZEN.read_text())["fixtures"]
    missing = [list(p) for p in HELD if list(p) not in fixtures]
    p = predict(train().mean(1))
    old = [float(z["star"]) for z in csv_rows(OUT / "bot_forecasts.csv")]
    np.testing.assert_allclose(
        p["script"][0], np.array(old).reshape(-1, 4), rtol=0, atol=1e-12
    )
    return dict(
        first=FIRST,
        blocks=BLOCKS,
        missing=missing,
        pairs=list(HELD),
        references=[[PANEL[k] for k in group] for group in references()],
        schedules=["script_first", "peer_first"],
        predictions=p,
    )


def sample(locked):
    import numpy as np
    from botfit import HELD, panel

    parts = {}
    for name, n, pairs in [
        ("confirm_a", N, json.loads(FROZEN.read_text())["fixtures"]),
        ("split", BLOCKS, locked["missing"]),
    ]:
        rows = [tuple(p) for p in pairs]
        cells = panel(name, FIRST, n, rows)[:BLOCKS].mean(-1)
        for e, edge in enumerate(rows):
            if edge in HELD:
                assert edge not in parts
                parts[edge] = cells[:, e]
    assert set(parts) == set(HELD)
    return np.stack([parts[p] for p in HELD], axis=-1)


def summarize(x, y, prob):
    import numpy as np
    from botfit import PANEL
    from common import RNG, ci, losses, block_weights
    from panels import blocks
    from payoffs import positive

    for k, q in predict(x.mean(1)).items():
        np.testing.assert_allclose(q, prob[k], rtol=0, atol=1e-12)

    # Losses are affine in the realization. Average the *losses* across designs.
    def score(z, p):
        return np.stack(
            [v.mean((-3, -2, -1)) for v in losses(z[..., None, :, None], p)], -1
        )

    test = block_weights(len(y), 20000, RNG + 982)
    refits = predict(
        np.stack(
            [
                blocks(block_weights(len(h), 20000, RNG + 980 + r), h)
                for r, h in enumerate(x)
            ],
            1,
        )
    )
    boot = test @ y
    sample_loss = {k: score(y, v) for k, v in prob.items()}
    joint = {k: score(boot, v) for k, v in refits.items()}
    group = references()
    res = {}
    for k, p in prob.items():
        observed = y.mean(0)[None, :, None]
        brier, log = losses(observed, p)
        # Post hoc teaching example. An ensemble can use every reference and
        # schedule. It is a different, more expensive decision than drawing one.
        ensemble = p.mean((0, 2))
        ensemble_loss = losses(y.mean(0), ensemble)[0].mean()
        spread = p.var((0, 2)).mean()
        np.testing.assert_allclose(brier.mean(), ensemble_loss + spread)
        row = dict(
            brier=brier.mean(),
            log_loss=log.mean(),
            mae=abs(observed - p).mean(),
            ensemble_brier=ensemble_loss,
            prediction_variance=spread,
            reference_brier={
                key: brier[:, group == i].mean() for i, key in enumerate(PANEL)
            },
        )
        if k != "split":
            d = sample_loss[k] - sample_loss["split"]
            row.update(
                split_gain=d.mean(0),
                fixed95=ci(test @ d),
                joint95=ci(joint[k] - joint["split"]),
                p=positive(d[:, 0])[2],
            )
        res[k] = row
    p = max(res[k]["p"] for k in ("script", "peer"))
    return dict(
        measure_order=["brier", "log_loss"],
        blocks=len(y),
        designs=res,
        p_both=p,
        supported=p < 0.05
        and min(res[k]["split_gain"][0] for k in ("script", "peer")) >= 0.005,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["freeze", "play", "results"])
    cli.add_argument("--workers", type=int, default=2)
    args = cli.parse_args()
    if args.action == "freeze":
        spec = plan()
        with PLAN.open("x") as f:
            f.write(
                json.dumps(
                    spec, indent=2, default=lambda z: z.tolist(), allow_nan=False
                )
                + "\n"
            )
        return
    spec = json.loads(PLAN.read_text())
    assert (spec["first"], spec["blocks"]) == (FIRST, BLOCKS)
    if args.action == "play":
        from arena import run
        from policies import STYLES

        run(
            "split",
            FIRST,
            BLOCKS,
            [tuple(p) for p in spec["missing"]],
            "player_a",
            STYLES,
            args.workers,
        )
    else:
        import numpy as np
        from common import write_json
        from botfit import HELD

        assert spec["pairs"] == [list(p) for p in HELD]
        p = {k: np.asarray(v) for k, v in spec["predictions"].items()}
        write_json(OUT / "split.json", summarize(train(), sample(spec), p))


if __name__ == "__main__":
    main()
