"""Historical sensitivity conditional on the README's reported replay counts.

No claim that an unfinished game has a defined counterfactual winner. This is a
missing-outcome stress test, separate from the published retained-game score.
"""

from itertools import combinations

from common import OUT, star, write_csv
from historical import NAMES, load

# Interrupted games whose final versions are in the table, assuming all counts
# refer to distinct cells. Zero means none reported. No IDs can be linked.
REPORTED = dict(H45=0, S45=6, H55=7, S55=49)


def bounds(w, n, r):
    """Intersection of two subsets of a universe of n, sizes w and n-r."""
    if not (0 <= w <= n and 0 <= r <= n):
        raise ValueError("Out of range")
    lo = max(0, w - r)
    hi = min(w, n - r)
    return lo, hi, lo, hi + r


def main():
    _, _, y = load()
    assert set(y.ravel()) <= {0, 1}
    n = len(y) * 4
    rates = {}
    rows = []
    for i, name in enumerate(NAMES):
        w = int(y[:, i].sum())
        r = REPORTED[name]
        a, b, c, d = bounds(w, n, r)
        rates[name] = (c / n, d / n)
        rows.append(
            dict(
                name=name,
                retained=w,
                planned=n,
                interrupted_if_reported=r,
                first_service_low=a / n,
                first_service_high=b / n,
                potential_low=c / n,
                potential_high=d / n,
            )
        )
    write_csv(OUT / "historical_replays.csv", rows)

    def forecast(x, z):
        return star([x, z], n)[0, 1]

    output = []
    for b, a in combinations(NAMES, 2):
        low, high = rates[a]
        x, z = rates[b]
        output.append(
            dict(
                first=a,
                second=b,
                delta_lo=low - z,
                delta_hi=high - x,
                p_lo=forecast(low, z),
                p_hi=forecast(high, x),
            )
        )
    write_csv(OUT / "historical_replay_stress.csv", output)


if __name__ == "__main__":
    main()
