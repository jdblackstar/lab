"""Retrospective historical difficulty check using fresh v5 script mirrors."""

from __future__ import annotations

import argparse
import json

import numpy as np

from common import (
    DATA,
    ENV,
    HERE,
    OUT,
    RNG,
    ROOT,
    block_weights,
    csv_rows,
    write_csv,
    write_json,
)
from difficulty import MIRROR, difficulty
from historical import NAMES, SEEDS, load
from panels import panel


def first_hands(folder):
    # Both decks use disjoint card names. Compare multisets, never UUIDs.
    decks = [
        {
            s.split(maxsplit=1)[1]
            for s in (ENV / f"xmage_poc/decks/{name}.txt").read_text().splitlines()
            if s and not s.startswith("#")
        }
        for name in ("white", "red")
    ]
    hands = {}
    with (folder / "internal/decisions.jsonl").open() as f:
        for r in map(json.loads, f):
            o = r["observation"]
            if "6 cards" not in (o.get("message") or "") or not o["message"].startswith(
                "Mulligan"
            ):
                continue
            cards = sorted(c["name"] for c in o["view"]["myHand"].values())
            assert len(cards) == 7
            (key,) = [i for i, names in enumerate(decks) if set(cards) <= names]
            assert key not in hands
            hands[key] = cards
            if len(hands) == 2:
                return hands
    raise ValueError("No paired opening hands")


def record(check):
    reconstructed = {}
    for seed in SEEDS:
        directory = HERE / f"private/examples/scripted_v1-scripted_v1-{seed}-0-player_a"
        assert (
            json.loads((directory / "internal/manifest.json").read_text())["seed"]
            == seed
        )
        reconstructed[seed] = first_hands(directory)
    write_csv(
        DATA / "lands.csv",
        (
            dict(seed=s, white=h[0].count("Plains"), red=h[1].count("Mountain"))
            for s, h in reconstructed.items()
        ),
    )
    if check:
        match = []
        for folder in sorted(
            (ROOT.parent / "lab-xmage-runs/private/games").glob("pilot-medium-*/*")
        ):
            if not folder.is_dir():
                continue
            seed = json.loads((folder / "internal/manifest.json").read_text())["seed"]
            match.append(first_hands(folder) == reconstructed[seed])
        assert len(match) == 32
        write_json(
            OUT / "opening_archive_check.json",
            dict(episodes=len(match), both_match=sum(match)),
        )


def association(z, y):
    """Permutation keeps models, roles and the two decks intact."""
    centered = y - y.mean(0)
    x = z - z.mean(0)
    raw = (x * centered).mean()
    rng = np.random.default_rng(RNG + 222)
    samples = []
    for _ in range(40):
        ix = rng.random((500, len(y))).argsort(1)
        samples.extend((x[ix] * centered).mean((1, 2)))
    p = (1 + np.sum(np.abs(samples) >= abs(raw) - 1e-14)) / (len(samples) + 1)
    return raw, p


def coefficient(z, y, w):
    """Within-role slope, arbitrarily correlated seats and models by seed."""
    var = w @ (z * z) - (w @ z) ** 2
    num = w @ (y * z) - (w @ z) * (w @ y)
    return np.divide(
        num.sum(-1), var.sum(-1), out=np.full(len(w), np.nan), where=var.sum(-1) > 1e-12
    )


def sample_law(blocks, n):
    """Exact empirical law for n independent draws of a whole script mirror.

    A seed contributes four games after reorienting every score to White.
    Doubled points are integers from 0 to 8, including possible draws.
    """
    scores = np.asarray(blocks) * 8
    np.testing.assert_array_equal(scores, scores.round())
    counts = np.bincount(scores.astype(int), minlength=9)
    law = np.polynomial.polynomial.polypow(counts / len(scores), n)
    return np.arange(len(law)) / (8 * n), law


def ranges():
    """Post hoc check of how unusual the historical seed range looks in v5."""
    from botfit import TRAIN

    grouped = {}
    rows = []
    for key, start, n in [
        ("mirror_archive", 7, 25),
        ("train", 1001, 64),
        ("mirror_bots", 2001, 128),
        ("mirror", 5001, 64),
        ("mirror_direct", 6001, 64),
    ]:
        x = panel(key, start, n, TRAIN if key == "train" else MIRROR)[:, -1]
        w = difficulty(x)[:, :2]
        grouped[key] = w.mean(1)
        rows.append(
            dict(
                start=start,
                blocks=n,
                white_play=w[:, 0].mean(),
                white_draw=w[:, 1].mean(),
                white=w.mean(),
                swap_disagreement=np.mean(x != 1 - x[:, ::-1]),
                play_draw_disagreement=np.mean(w[:, 0] != w[:, 1]),
            )
        )
    write_csv(OUT / "mirror_ranges.csv", rows)
    old = grouped.pop("mirror_archive")
    new = np.concatenate(list(grouped.values()))
    fresh, probs = sample_law(new, len(old))
    q = [0.025, 0.5, 0.975]
    values = fresh[np.searchsorted(probs.cumsum(), q)]
    write_json(
        OUT / "mirror_sampling.json",
        dict(
            old=old.mean(),
            fresh=new.mean(),
            fresh_blocks=len(new),
            sample_size=len(old),
            at_or_below_old=probs[fresh <= old.mean()].sum(),
            sample_quantiles=values,
            quantiles=q,
            bootstrap_se=np.sqrt(new.var() / len(old)),
            four_iid_se=np.sqrt(new.mean() * (1 - new.mean()) / (4 * len(old))),
        ),
    )


def historical():
    _, _, y = load()
    m = panel("mirror_archive", 7, 25, MIRROR)[:, 0]
    z = difficulty(m)
    counts = csv_rows(DATA / "lands.csv")
    assert [int(r["seed"]) for r in counts] == SEEDS
    lands = np.repeat(
        np.array([[int(r[c]) for c in ("white", "red")] for r in counts]), 2, axis=1
    )
    extreme = ((lands <= 1) | (lands >= 5)).astype(float)
    outcomes = 1 - y.mean(1)
    raw, p = association(z, 1 - outcomes)
    w = block_weights(len(m), 50000, RNG + 333)
    loo = (1 - np.eye(len(m))) / (len(m) - 1)
    rows = []
    omissions = [{"seed": s} for s in SEEDS]
    for var, x in [
        ("scripted_loss", 1 - z),
        ("own_extreme", extreme),
        ("other_extreme", extreme[:, ::-1]),
    ]:
        sample = coefficient(x, outcomes, w)
        omitted = coefficient(x, outcomes, loo)
        for row, val in zip(omissions, omitted, strict=True):
            row[var] = val
        rows.append(
            dict(
                variable=var,
                model="all",
                positive_cells=int((x == 1).sum()),
                negative_cells=int((x == 0).sum()),
                loss_if_positive=outcomes[x == 1].mean(),
                loss_if_negative=outcomes[x == 0].mean(),
                slope=coefficient(x, outcomes, np.full((1, len(m)), 1 / len(m)))[0],
                lo=np.nanquantile(sample, 0.025),
                hi=np.nanquantile(sample, 0.975),
                usable=int(np.isfinite(sample).sum()),
                loo_min=omitted.min(),
                loo_max=omitted.max(),
            )
        )
    write_csv(OUT / "historical_difficulty.csv", rows)
    write_csv(OUT / "historical_difficulty_loo.csv", omissions)
    write_csv(
        OUT / "historical_script.csv",
        (
            dict(
                model=name,
                script_wins=int((z == 1).sum()),
                script_losses=int((z == 0).sum()),
                exceptions=int(((z > 0) & (z < 1)).sum()),
                win_if_script_wins=y[:, i, :][z == 1].mean(),
                win_if_script_loses=y[:, i, :][z == 0].mean(),
            )
            for i, name in enumerate(NAMES)
        ),
    )
    write_json(
        OUT / "historical_mirror.json",
        dict(
            start=7,
            n=25,
            mirror_disagreement=np.mean(m != 1 - m[:, ::-1]),
            score=m.mean(),
            roles=m.mean(0),
            covariance=raw,
            p_permutation=p,
            draws=20000,
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--extract", action="store_true")
    parser.add_argument("--compare-private", action="store_true")
    args = parser.parse_args()
    if args.extract:
        record(args.compare_private)
    historical()
    ranges()
