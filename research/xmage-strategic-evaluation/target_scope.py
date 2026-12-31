"""Compare the same Red targeting screen across the v5 scripted games."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

from common import DATA, ROOT, csv_rows, write_csv
from finish import CASES, folders, key, scan
from historical import MODELS, NAMES

FILE = DATA / "target_scope.csv"
ARCHIVE = dict(zip(NAMES[2:], MODELS[2:], strict=True))
LOCAL = ("cal4", "cal1", "calp", "calk", "formatB", "formatT")
ACTIONS = ("red", "red_field", "white", "white_field", "cancel")


def archive(phase):
    """Repeat the privacy and game checks before reading the recorded actions."""
    from archives import read, historical_prompt, render, verify, case

    directory = ROOT.parent / "lab-xmage-runs/private/games"
    folder = directory / ("pilot-medium-" + ARCHIVE[phase].removeprefix("claude-"))
    original = render.SYSTEM
    try:
        render.SYSTEM = historical_prompt()
        keys = set()
        for path in sorted(folder.iterdir()):
            if not path.is_dir():
                continue
            metadata = read(path / "model-controller.json")
            assert metadata["opponent"] == "scripted_v1"
            assert metadata["pilot_seat"] == "player_a"
            s, deck, order = case(metadata)
            assert (s, deck, order) not in keys
            keys.add((s, deck, order))
            audit = verify.verify(path)
            assert audit["privacy_passed"] and audit["model_prompt_privacy_passed"]
            if deck == "red":
                yield (phase, s, 2 + int(order == "draw")), path
        assert keys == {
            (s, d, o)
            for s in range(7, 11)
            for d in ("white", "red")
            for o in ("play", "draw")
        }
    finally:
        render.SYSTEM = original


def local(phase):
    rows = csv_rows(DATA / f"{phase}.csv")
    assert all(r["right"] == "scripted_v1" and r["seat"] == "player_a" for r in rows)
    for cell, path in folders(phase):
        if cell[2] >= 2:
            yield cell, path


def summarize(phase, games):
    for subset in ("all", "first_in_range"):
        for menu in ("all", "players_only", "permanents_available"):
            counts = Counter()
            for decisions in games:
                if subset == "first_in_range":
                    decisions = [d for d in decisions if d[2]][:1]
                freq = Counter(
                    move
                    for many, move, _ in decisions
                    if menu == "all" or (menu == "permanents_available") == many
                )
                assert freq.keys() <= set(ACTIONS)
                counts["reached"] += bool(freq)
                counts["decisions"] += freq.total()
                counts.update(freq)
                counts.update("games_" + move for move in freq)
            fields = (
                "reached",
                "decisions",
                *ACTIONS,
                *("games_" + m for m in ACTIONS),
            )
            yield dict(
                phase=phase,
                subset=subset,
                menu=menu,
                games=len(games),
                **{k: counts[k] for k in fields},
            )


def extract(phase):
    historical = phase in ARCHIVE
    expected = {
        key(r): r
        for r in csv_rows(CASES)
        if r["phase"] == phase and int(r["role"]) >= 2
    }
    games = []
    for k, path in (archive if historical else local)(phase):
        items = []
        first = scan(path, 0, True, choices=items)
        if not historical:
            saved = expected.pop(k)
            assert all(saved[c] == str(v) for c, v in first.items())
        assert len(items) == first["offered"]
        assert sum(y for _, _, y in items) == first["in_range"]
        games.append(items)
    assert not expected
    assert len(games) == (
        8 if historical else 256 if phase.startswith("format") else 128
    )
    return list(summarize(phase, games))


def check(rows):
    lookup = {(r["phase"], r["subset"], r["menu"]): r for r in rows}
    assert len(lookup) == len(rows) == 48
    cases = csv_rows(CASES)
    for phase in (*ARCHIVE, *LOCAL):
        size = 8 if phase in ARCHIVE else 256 if phase.startswith("format") else 128
        for subset in ("all", "first_in_range"):
            a, b, c = [
                lookup[phase, subset, menu]
                for menu in ("all", "players_only", "permanents_available")
            ]
            for col in ("decisions", *ACTIONS):
                assert int(a[col]) == int(b[col]) + int(c[col])
            assert int(b["red_field"]) == int(b["white_field"]) == 0
            for r in (a, b, c):
                assert int(r["games"]) == size
                assert 0 <= int(r["reached"]) <= min(size, int(r["decisions"]))
                assert sum(int(r[m]) for m in ACTIONS) == int(r["decisions"])
                for m in ACTIONS:
                    assert (
                        0 <= int(r["games_" + m]) <= min(int(r[m]), int(r["reached"]))
                    )
                if subset == "first_in_range":
                    assert int(r["reached"]) == int(r["decisions"])
                    assert all(int(r[m]) == int(r["games_" + m]) for m in ACTIONS)
            if phase not in ARCHIVE:
                panel = [
                    r for r in cases if r["phase"] == phase and int(r["role"]) >= 2
                ]
                assert len(panel) == size
                if subset == "all":
                    assert sum(int(r["offered"]) for r in panel) == int(a["decisions"])
                else:
                    assert Counter(
                        r["choice"] for r in panel if r["choice"]
                    ) == Counter({m: int(a[m]) for m in ACTIONS})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract", action="store_true")
    args = parser.parse_args()
    if args.extract:
        if FILE.exists():
            raise FileExistsError(FILE)
        rows = []
        with ProcessPoolExecutor(3, mp_context=get_context("spawn")) as pool:
            for batch in pool.map(extract, (*ARCHIVE, *LOCAL)):
                rows.extend(batch)
                print("checked", batch[0]["phase"], flush=True)
        check(rows)
        write_csv(FILE, rows)
    check(csv_rows(FILE))
