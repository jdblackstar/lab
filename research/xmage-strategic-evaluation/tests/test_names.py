"""Counterfactual target display and factorial estimates, without model calls."""

from itertools import product

import numpy as np
import pytest
from scipy.stats import t

import name_probe as probe
from common import DATA, csv_rows
from local_models import grammar


def test_rename_whole_prompt_and_inverse_relabeling():
    for original in range(2):
        a, b = probe.SEATS[original], probe.SEATS[1 - original]
        prompt = [
            dict(role="system", content=f"Example 0. Deck of {a}."),
            dict(
                role="user",
                content=f"You: {a}\n{b} played first\n"
                + probe.QUERY
                + probe.MARKER
                + probe.NORMAL,
            ),
        ]
        for name, index, line in product(range(2), repeat=3):
            new = probe.render(prompt, original, name, index, line)
            own, other = probe.SEATS[name], probe.SEATS[1 - name]
            assert new[0]["content"] == f"Example 0. Deck of {own}."
            head, menu = new[1]["content"].split(probe.MARKER)
            assert head == f"You: {own}\n{other} played first\n" + probe.QUERY
            options = menu.splitlines()
            assert options[line] == f"  {index}: target | {own} [{own}]"
            assert options[1 - line] == f"  {1 - index}: target | {other} [{other}]"
            g, n = grammar(new[1]["content"], "commit")
            assert n == 2 and f"target | {own}." in g and f"target | {other}." in g
            if original == name == index == line:
                assert new == prompt
            if name == index == line:
                assert probe.render(new, name, original, original, original) == prompt
        with pytest.raises(AssertionError):
            probe.render(prompt, 1 - original, 0, 0, 0)
        prompt[1]["content"] += " extra"
        with pytest.raises(AssertionError):
            probe.render(prompt, original, 0, 0, 0)


def test_selection_uses_priority_in_the_focal_role():
    selected = probe.sample()
    assert len(selected) == 87
    for source, n in [("calk", 55), ("direct4k", 32)]:
        eligible = set()
        ledger = csv_rows(DATA / (source + ".csv"))
        valid = {
            (
                int(g["seed"]),
                3 - int(g["role"]) if source == "direct4k" else int(g["role"]),
            )
            for g in ledger
            if int(g["audit"])
        }
        for r in csv_rows(probe.CASES):
            if r["phase"] == source and r["decision"]:
                seed = int(r["seed"])
                assert (seed, int(r["role"])) in valid
                assert int(selected[seed]["role"]) <= int(r["role"])
                eligible.add(seed)
        assert len(eligible) == n


def test_name_index_and_order_are_orthogonal_and_preserve_one_draw_per_hand():
    selected = probe.sample()
    jobs = probe.assignments(selected)
    assert len(jobs) == 696 and len({x[1] for x in jobs}) == 87
    for feature in range(3):
        rows = []
        for seed, draw, a, b, c in jobs:
            choose_self = (a, b, c)[feature] == 0
            index = b if choose_self else 1 - b
            rows.append(
                dict(
                    seed=seed,
                    rng=draw,
                    name=a,
                    own_index=b,
                    line=c,
                    index=index,
                    finish="stop",
                    input=2,
                    output=1,
                )
            )
        data = {k: rows for k in probe.ACTORS}
        x = probe.responses(data, selected)
        effects, cells, loo = probe.factorial(x, selected)
        assert len(loo) == 522 and len(cells) == 16
        for j, r in enumerate(effects):
            assert r["change"] == int(j % 3 == feature)
            assert r["p"] == "" and not r["large"]
        for patch in [dict(rng=-1), dict(line=9), dict(index=2), dict(finish="length")]:
            with pytest.raises(AssertionError):
                probe.responses(
                    dict(data, Q4=[dict(rows[0], **patch), *rows[1:]]), selected
                )
        with pytest.raises(ValueError):
            probe.responses(dict(data, Q4=rows[:-1]), selected)


def test_weighted_contrast_matches_explicit_seed_averages():
    selected = probe.sample()
    n = len(selected)
    rng = np.random.default_rng(527)
    panel = {k: rng.integers(0, 2, (n, 8)) for k in probe.ACTORS}
    effects, cells, omitted = probe.factorial(panel, selected)
    for r in effects:
        z = panel[r["actor"]].reshape(n, 2, 2, 2)
        k = ("name", "index", "line").index(r["factor"])
        d = -np.diff(z, axis=k + 1).mean((1, 2, 3))
        groups = [d[:55], d[55:]]
        v = [g.var(ddof=1) * (len(g) / n) ** 2 / len(g) for g in groups]
        df = sum(v) ** 2 / sum(
            a**2 / (len(g) - 1) for a, g in zip(v, groups, strict=True)
        )
        assert r["change"] == pytest.approx(d.mean())
        assert r["p"] == pytest.approx(2 * t.cdf(-abs(d.mean() / np.sqrt(sum(v))), df))
        assert r["p"] <= r["holm"] <= 1
        assert r["hoeffding_low"] <= r["low"] < r["high"] <= r["hoeffding_high"]
        loo = [
            x
            for x in omitted
            if x["actor"] == r["actor"] and x["factor"] == r["factor"]
        ]
        for i, key in enumerate(sorted(selected)):
            assert loo[i]["seed"] == key
            assert loo[i]["change"] == pytest.approx(np.delete(d, i).mean())
    assert sum(r["self_count"] for r in cells) == sum(v.sum() for v in panel.values())


def test_orient_target_tally_to_red_seat_without_using_repeats(tmp_path, monkeypatch):
    import orientation as s

    # Reuse the first panel as a fixture for both passes.
    monkeypatch.setattr(s, "register", lambda: None)
    monkeypatch.setattr(s, "GROUPS", (("seatBK",), ("seatBK",), ("targetBaseK",)))
    monkeypatch.setattr(probe, "OUT", tmp_path)
    s.change.register()
    monkeypatch.setitem(s.PLANS, "seatBK", (s.KEEP, s.Q4, 12001, 40, 4))
    probe.game_check()
    rows = csv_rows(tmp_path / "seat_targets.csv")
    assert len(rows) == 4
    for r in rows:
        first = r["actor"] == "Q1K"
        assert int(r["a_self"]) == (96 if first else 7)
        assert int(r["b_self"]) == 0
        assert int(r["a_other"]) == (29 if first else 192)
        assert int(r["b_other"]) == (123 if first else 224)
        assert int(r["a_wins"]) == (25 if first else 29)
        assert int(r["b_wins"]) == (36 if first else 37)
        assert float(r["change"]) == int(r["a_games_self"]) / 80
        assert float(r["low"]) <= float(r["change"]) <= float(r["high"])


def test_fixed_position_contrasts_from_recorded_responses():
    from common import OUT

    cells = csv_rows(OUT / "name_cells.csv")
    metrics = csv_rows(OUT / "name_effects.csv")
    omissions = csv_rows(OUT / "name_loo.csv")
    for actor in ("Q1K", "Q4"):
        raw = csv_rows(DATA / f"name_{actor}.csv")
        seen = {}
        for r in raw:
            key = tuple(int(r[k]) for k in ("seed", "name", "own_index", "line"))
            assert (
                r["index"] in ("0", "1") and r["finish"] == "stop" and key not in seen
            )
            seen[key] = int(r["index"] == r["own_index"])
        seeds = sorted({k[0] for k in seen})
        assert len(seeds) == 87 and len(seen) == 696
        y = np.array(
            [
                [[[seen[s, n, i, j] for j in (0, 1)] for i in (0, 1)] for n in (0, 1)]
                for s in seeds
            ]
        )
        for x in cells:
            if x["actor"] == actor:
                assert y[
                    :, int(x["name"]), int(x["own_index"]), int(x["line"])
                ].sum() == int(x["self_count"])
        if actor == "Q1K":
            assert (y[:, 0, 0, 0].sum(), y[:, 0, 0, 1].sum(), y[:, 1, 0, 0].sum()) == (
                57,
                0,
                81,
            )
            assert y.sum((0, 1, 2)).tolist() == [202, 8]
        else:
            assert y.sum() == 6
        for j, k in enumerate(("name", "index", "line")):
            v = y.mean(tuple(i for i in (1, 2, 3) if i != j + 1))
            d = v[:, 0] - v[:, 1]
            (effect,) = [r for r in metrics if r["actor"] == actor and r["factor"] == k]
            assert float(effect["change"]) == pytest.approx(d.mean(), abs=1e-13)
            assert int(effect["large"]) == int(actor == "Q1K")
            loo = {
                int(r["seed"]): float(r["change"])
                for r in omissions
                if r["actor"] == actor and r["factor"] == k
            }
            assert set(loo) == set(seeds)
            for i, s in enumerate(seeds):
                assert loo[s] == pytest.approx(np.delete(d, i).mean(), abs=1e-13)
