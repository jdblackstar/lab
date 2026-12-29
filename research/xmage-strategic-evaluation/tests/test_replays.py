from itertools import combinations
from replays import bounds


def test_missing_outcome_bounds_attained_by_some_assignment():
    for w in range(8):
        for r in range(8):
            obs = [sum(x < w for x in kept) for kept in combinations(range(7), 7 - r)]
            assert bounds(w, 7, r) == (min(obs), max(obs), min(obs), max(obs) + r)
