"""Independent tallies of one-digit changes, using displayed response indices."""

from collections import Counter
from itertools import product

from common import DATA, csv_rows


def load(name):
    return csv_rows(DATA / f"life_{name}.csv")


def pairs():
    return {int(r["seed"]): r for r in load("cases") if not r["reason"]}


def test_one_digit_trials_all_eight_paths():
    sample = pairs()
    assert len(sample) == 64
    assert Counter(int(r["cell"]) for r in sample.values()) == {i: 16 for i in range(4)}
    rows = load("branches")
    assert len(rows) == 512
    missing = set(product(sample, [2, 3], range(4)))
    wins = Counter()
    for r in rows:
        i, h, k = [int(r[t]) for t in ("seed", "life", "choice")]
        a = sample[i]
        missing.remove((i, h, k))
        happened = int(r["white_life"]) <= 0
        assert happened == (r["red_win"] == "1" and int(r["red_life"]) == 2)
        assert r["white_options"] == "0" and r["audit"] == "1"
        delta = int(r["decisions"]) - int(a["decision"])
        assert (happened and delta == 3) == (h == 2 and k == int(a["white"]))
        assert (happened and delta > 3) == (k == int(a["attacker"]))
        wins[i, h] += happened
    assert not missing
    assert all(wins[i, 2] == 2 and wins[i, 3] == 1 for i in sample)
