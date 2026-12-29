"""Synthetic menu counterbalancing and paired decision estimands."""

import numpy as np
import pytest

from cancel_probe import DESIGN, render, MARKER
from cancel_results import result
from local_models import grammar


def test_same_options_are_preserved_and_renumbered():
    rows = ["target | A", "target | B", "cancel | Done / cancel"]
    text = "Before" + MARKER + "\n".join(f"  {i}: {s}" for i, s in enumerate(rows))
    raw = [dict(role="system", content="test"), dict(role="user", content=text)]
    assert render(raw, 0) == raw
    after = render(raw, 1)
    assert after[0] == raw[0] and raw[1]["content"] == text
    result = after[1]["content"]
    assert result.startswith("Before" + MARKER + "  0: cancel | Done / cancel")
    assert result.endswith("\n  2: target | A")
    assert "  1: target | B" in result
    for mode in ["index", "label"]:
        assert grammar(result, mode)[1] == 3
    assert grammar(text, "hybrid") == grammar(text, "index")
    assert grammar(result, "hybrid") == grammar(result, "commit")
    spell = text.replace("target | B", "cast | B")
    assert grammar(spell, "hybrid") == grammar(spell, "commit")
    assert grammar(spell, "hybrid") != grammar(spell, "index")


def test_unequal_numbers_of_menus_and_invalid_bounds():
    cases, records = [], []
    for seed, role in [(1, 0), (1, 1), (2, 0), (3, 0)]:
        row = dict(seed=seed, role=role, choices=3)
        cases.append(dict(row, eligible=1, audited=1, observed_cancel=0))
        # All cancel when moved first under index. Under label only seed 1
        # cancels, in both positions.
        for mode, first in DESIGN:
            cancel = first if mode == "index" else seed == 1
            records.append(
                dict(
                    row,
                    mode=mode,
                    first=first,
                    rng=seed,
                    finish="stop",
                    index=(0 if first else 2) if cancel else 1,
                    input=10,
                    output=2,
                )
            )
    out = result(cases, records)
    a, b = out["contrasts"].values()
    assert out["blocks"] == 3 and out["eligible"] == 4
    assert out["by_size"]["3"]["same_index_mode"] == 0
    assert out["by_size"]["3"]["same_label_mode"] == 4
    assert a["mean"] == 0.5 and b["mean"] == 1 and "p" not in b
    # Seed totals [2,0,0], menu counts [2,1,1], estimate .5.
    assert np.isclose(a["se"], np.std([1, -0.5, -0.5], ddof=1) / np.sqrt(3) / (4 / 3))
    records[0]["finish"] = "length"
    a, b = result(cases, records)["contrasts"].values()
    assert a == {"bounds": [0.25, 0.5]} and b == {"bounds": [0.75, 1.0]}
    with pytest.raises(AssertionError):
        result(cases, records[:-1])
    records[0]["rng"] = 42
    with pytest.raises(AssertionError):
        result(cases, records)
