"""Post hoc decomposition of the one-life choices and verified outcomes by target."""

from collections import Counter
from itertools import product

from common import OUT, csv_rows, write_csv
from one_life import CHECKS, CONDITIONS, FILES, codes, sample


def label(case, j):
    if j == -1:
        return "invalid"
    if j == 4:
        return "cancel"
    if j == int(case["white"]):
        return "white"
    if j == int(case["attacker"]):
        return "attacker"
    assert j in range(4)
    return "own_creature" if j < 2 else "red"


def directions(choices):
    for h in (2, 3):
        base = choices["ordinary", 0, h]
        yield "order", str(h), base, choices["ordinary", 1, h]
        yield "repeat", str(h), base, choices["repeat", 0, h]
    for swap in (0, 1):
        yield (
            "life",
            str(swap),
            choices["ordinary", swap, 2],
            choices["ordinary", swap, 3],
        )


def main():
    selected = sample()
    answer = {
        (int(r["seed"]), int(r["life"]), int(r["choice"])): int(r["red_win"])
        for r in csv_rows(CHECKS)
    }
    counts = []
    switches = Counter()
    for actor, file in FILES.items():
        data = codes(selected, csv_rows(file))
        for seed, acts in zip(selected, data, strict=True):
            assert int(selected[seed]["attacker"]) == 1
            kind = {
                (cue, swap, h): label(selected[seed], int(m))
                for (cue, swap), pair in zip(CONDITIONS, acts, strict=True)
                for h, m in enumerate(pair, 2)
            }
            for change, level, a, b in directions(kind):
                switches[actor, change, level, a, b] += 1
        for j, ((cue, swap), life) in enumerate(product(CONDITIONS, (2, 3))):
            tally = Counter()
            wins = 0
            for s, k in zip(selected, data[:, j // 2, life - 2], strict=True):
                tag = label(selected[s], k)
                tally[tag] += 1
                if tag not in ("invalid", "cancel"):
                    wins += answer[s, life, k]
            known = len(selected) - tally["invalid"] - tally["cancel"]
            assert wins == tally["attacker"] + (life == 2) * tally["white"]
            counts.append(
                dict(
                    actor=actor,
                    cue=cue,
                    swap=swap,
                    life=life,
                    **{
                        k: tally[k]
                        for k in (
                            "white",
                            "attacker",
                            "red",
                            "own_creature",
                            "cancel",
                            "invalid",
                        )
                    },
                    committed=known,
                    wins=wins,
                    losses=known - wins,
                    upper=wins + len(selected) - known,
                )
            )
    write_csv(OUT / "life_targets.csv", counts)
    write_csv(
        OUT / "life_transitions.csv",
        [
            dict(actor=a, change=c, level=h, before=b, after=d, n=n)
            for (a, c, h, b, d), n in sorted(switches.items())
        ],
    )


if __name__ == "__main__":
    main()
