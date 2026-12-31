"""A controlled replay of one redirected hit at a time. See REDIRECT.md."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from multiprocessing import get_context
from pathlib import Path
import re
import tempfile

from common import DATA, OUT, csv_rows, write_csv, write_json
from damage import DAMAGE, FILE, PHASES, confirmed
from trace_data import PRIVATE, SEATS, manifest_role, retained_folders
from xmage_poc.render import UUID
from xmage_poc.transport import GameSession, ROOT
from xmage_poc.verify import verify

REPLAYS = DATA / "redirect.csv"
NORMALIZED = DATA / "redirect_normalized.csv"
LABELS = DATA / "redirect_labels.csv"
REFERENCE = re.compile(
    r"object_id='(" + UUID.pattern + r")'>([^<]+)</font> \[([0-9a-f]{3})\]"
)


def key(r):
    return r["phase"], int(r["seed"]), int(r["role"])


def cohort():
    games, hits = {}, defaultdict(dict)
    for phase, side in PHASES.items():
        for g in csv_rows(DATA / f"{phase}.csv"):
            role = int(g["role"])
            role = 3 - role if side else role
            if role >= 2:
                assert g["right" if side else "left"] == "Q1K"
                games[phase, int(g["seed"]), role] = (
                    int(g["audit"]),
                    int(g["score"]) ^ side,
                    int(g["decisions"]),
                )
    assert len(games) == 320
    own = [r for r in csv_rows(FILE) if int(r["own"])]
    verified = [r for r in own if confirmed(r)]
    legal = [r for r in verified if int(r["both"])]
    for r in legal:
        k = key(r)
        if games[k][0]:
            hits[k][int(r["decision"])] = r
    counts = dict(
        self=len(own),
        confirmed=len(verified),
        legal=len(legal),
        audited=sum(map(len, hits.values())),
        games=len(hits),
    )
    return games, hits, counts


def action_labels(o, normalize):
    """Replace only verified public references embedded in allocation labels."""
    if not normalize or o["query_type"] != "MULTI_AMOUNT":
        return [(a["kind"], a["label"]) for a in o["actions"]]
    board = {
        oid: (p["name"], card)
        for p in o["view"]["players"]
        for oid, card in p["battlefield"].items()
    }
    aliases = {}

    def replace(m):
        oid, name, short = m.groups()
        if oid not in board or not oid.startswith(short):
            return m[0]
        seat, card = board[oid]
        if name != card["name"]:
            return m[0]
        alias = aliases.setdefault(oid, len(aliases))
        public = [
            card.get(k)
            for k in (
                "power",
                "toughness",
                "tapped",
                "damage",
                "summoningSickness",
                "canAttack",
                "canBlock",
            )
        ]
        return f"object_id='{seat}/{alias}/{public}'>{name}</font>"

    return [
        (
            a["kind"],
            REFERENCE.sub(replace, a["label"])
            if a["kind"] == "allocation"
            else a["label"],
        )
        for a in o["actions"]
    ]


def projection(o, side, *, normalize=False):
    """Keep card names and public status. Compare life separately."""
    v = o["view"]
    by_name = {p["name"]: p for p in v["players"]}
    seats = [by_name[SEATS[j]] for j in (side, 1 - side)]
    zones = []
    for p in seats:
        board = sorted(
            json.dumps(
                [
                    c.get(k)
                    for k in (
                        "name",
                        "power",
                        "toughness",
                        "tapped",
                        "damage",
                        "summoningSickness",
                        "canAttack",
                        "canBlock",
                    )
                ]
            )
            for c in p["battlefield"].values()
        )
        zones.append(
            (
                p["handCount"],
                p["libraryCount"],
                board,
                sorted(c["name"] for c in p["graveyard"].values()),
            )
        )
    shape = (
        o["decision"],
        o["player"],
        v["turn"],
        v.get("step"),
        o["query_type"],
        v.get("activePlayerName"),
        action_labels(o, normalize),
        sorted(c["name"] for c in v.get("myHand", {}).values()),
        [c["name"] for c in v.get("stack", {}).values()],
        zones,
    )
    return shape, tuple(p["life"] for p in seats)


def exchange(o, idx, side, hit, life):
    assert o["player"] == SEATS[side]
    assert life == (int(hit["before_self"]), int(hit["before_other"]))
    targets = {
        a["label"]: a["index"]
        for a in o["actions"]
        if a["kind"] == "target" and a["label"] in SEATS
    }
    assert targets[SEATS[side]] == idx
    assert o["actions"][idx]["value"] == o["player_id"]
    other = targets[SEATS[1 - side]]
    assert o["actions"][other]["value"] != o["player_id"]
    return other


def execute(session, folder, steps, side, hit=None, *, normalize=False):
    i = int(hit["decision"]) if hit else 0
    end = i + int(hit["mana"]) + 2 if hit else 0
    forced = ""

    def result(status, n, score="", audit=0):
        return dict(
            status=status, sent=n, score=score, audit=audit, opponent_forced=forced
        )

    for n in range(len(steps) + 1):
        msg = session.receive()
        if msg["type"] == "result":
            session.process.wait(timeout=10)
            audit = verify(folder)
            assert (
                audit["privacy_passed"] and audit["decisions"] == n == msg["decisions"]
            )
            wins = [p["name"] for p in msg["players"] if p["won"]]
            assert len(wins) <= 1
            score = int(wins[0] == SEATS[side]) if wins else 0.5
            if n < end or (not hit and n < len(steps)):
                return result("early", n, audit=1)
            return result("terminal", n, score, 1)
        if n == len(steps):
            return result("exhausted", n)
        o = msg["observation"]
        shape, life = projection(o, side, normalize=normalize)
        (expected, (own, other)), idx = steps[n]
        if shape != expected:
            return result("projection", n)
        if hit and n >= end:
            amount = DAMAGE[hit["spell"]]
            own += amount
            other -= amount
        if life != (own, other):
            return result("life", n)
        if n + 1 == i:
            idx = exchange(o, idx, side, hit, life)
        if hit and i < n + 1 <= end and o["player"] != SEATS[side]:
            assert forced == "" and o["actions"][idx]["kind"] == "pass"
            forced = int(len(o["actions"]) == 1)
        session.send(o, idx)
    raise AssertionError("No outcome")


def play(k, path, score, count, hits, normalize):
    phase, seed, role = k
    side = PHASES[phase]
    with (path / "internal/decisions.jsonl").open() as f:
        steps = [
            (
                projection(a["observation"], side, normalize=normalize),
                a["response"]["action"],
            )
            for a in map(json.loads, f)
        ]
    assert len(steps) == count

    def replay(hit=None):
        with tempfile.TemporaryDirectory(prefix="xse-redirect-") as tmp:
            folder = Path(tmp) / "game"
            red, white = ROOT / "decks/red.txt", ROOT / "decks/white.txt"
            session = GameSession(
                folder,
                seed,
                deck_a=white if side else red,
                deck_b=red if side else white,
                recording_mode="benchmark",
                starting_player=SEATS[side ^ (role % 2)],
            )
            try:
                return execute(session, folder, steps, side, hit, normalize=normalize)
            finally:
                session.close()

    control = replay()
    if control["status"] == "terminal" and control["score"] != score:
        control["status"] = "winner"
    header = dict(phase=phase, seed=seed, role=role, original=score, length=count)
    rows = [dict(**header, decision=0, **control)]
    for i, hit in sorted(hits.items()):
        outcome = (
            replay(hit)
            if control["status"] == "terminal"
            else dict(status="control", sent=0, score="", audit=0, opponent_forced="")
        )
        rows.append(dict(**header, decision=i, **outcome))
    return rows


def diagnose(paths):
    """Only the old observation at each mismatch survived the first check."""
    rows = []
    for r in csv_rows(REPLAYS):
        if r["status"] != "projection":
            continue
        n = int(r["sent"]) + 1
        with (paths[key(r)] / "internal/decisions.jsonl").open() as f:
            o = next(x["observation"] for x in map(json.loads, f) if x["decision"] == n)
        seq = action_labels(o, False)
        changed = action_labels(o, True)
        rows.append(
            dict(
                phase=r["phase"],
                seed=r["seed"],
                role=r["role"],
                decision=r["decision"],
                mismatch=n,
                query=o["query_type"],
                step=o["view"]["step"],
                choices=len(seq),
                references=sum(len(REFERENCE.findall(t)) for _, t in seq),
                replaced=sum(a != b for a, b in zip(seq, changed, strict=True)),
                remaining=sum(len(UUID.findall(t)) for _, t in changed),
            )
        )
    write_csv(LABELS, rows)


def run(workers, normalize):
    games, hits, _ = cohort()
    target = NORMALIZED if normalize else REPLAYS
    if target.exists():
        raise FileExistsError(target)
    paths = {}
    for phase, side in PHASES.items():
        for path in retained_folders(PRIVATE / phase):
            m = json.loads((path / "internal/manifest.json").read_text())
            role = manifest_role(m)
            k = (phase, m["seed"], 3 - role if side else role)
            if k in hits:
                assert k not in paths
                paths[k] = path
    assert paths.keys() == hits.keys()
    if normalize:
        diagnose(paths)
    rows = []
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=get_context("spawn")
    ) as pool:
        jobs = [
            pool.submit(play, k, paths[k], *games[k][1:], hits[k], normalize)
            for k in sorted(paths)
        ]
        for j, job in enumerate(jobs, 1):
            rows.extend(job.result())
            print("Replayed", j, "of", len(paths), flush=True)
    summarize(rows)
    write_csv(target, rows)


def summarize(rows):
    games, hits, counts = cohort()
    controls, status = Counter(), Counter()
    booked = {}
    for r in rows:
        k = key(r)
        i = int(r["decision"])
        assert (k, i) not in booked
        booked[k, i] = r
        assert games[k] == (1, int(r["original"]), int(r["length"]))
        assert 0 <= int(r["sent"]) <= games[k][2]
        assert int(r["audit"]) == int(r["status"] in ("terminal", "early", "winner"))
        (status if i else controls)[r["status"]] += 1
    assert set(booked) == {(k, i) for k in hits for i in (0, *hits[k])}
    outcomes = defaultdict(list)
    for k, cases in hits.items():
        control = booked[k, 0]
        _, score, count = games[k]
        valid = control["status"] == "terminal"
        if valid:
            assert (float(control["score"]), int(control["sent"])) == (score, count)
        for i, hit in cases.items():
            r = booked[k, i]
            assert valid == (r["status"] != "control")
            if r["status"] != "terminal":
                assert r["score"] == ""
                outcomes["unresolved"].append(k)
                continue
            n = int(r["sent"])
            last = i + int(hit["mana"]) + 2
            assert n >= last and int(r["opponent_forced"]) in (0, 1)
            new = float(r["score"])
            label = (
                "draw"
                if new == 0.5
                else "unchanged"
                if new == score
                else "gain"
                if new
                else "loss"
            )
            outcomes[label].append(k)
            if label == "gain" and n == last:
                outcomes["immediate_gain"].append(k)
                if int(r["opponent_forced"]):
                    outcomes["forced_immediate_gain"].append(k)
    return dict(
        cohort=counts,
        controls=controls,
        redirected=status,
        original_losses=sum(games[k][1] == 0 for k in hits),
        outcomes={
            label: dict(decisions=len(v), games=len(set(v)))
            for label, v in outcomes.items()
        },
    )


def compare():
    raw = csv_rows(REPLAYS)
    corrected = csv_rows(NORMALIZED)
    summarize(raw)
    result = summarize(corrected)
    failures = {
        (key(r), int(r["decision"])): int(r["sent"]) + 1
        for r in raw
        if r["status"] == "projection"
    }
    note = csv_rows(LABELS)
    assert len(failures) == len(note)
    assert failures == {(key(r), int(r["decision"])): int(r["mismatch"]) for r in note}
    result["previous_mismatches"] = {
        k: sum(1 for r in note if r["query"] == k)
        for k in sorted({r["query"] for r in note})
    }

    def index(r):
        return key(r), int(r["decision"])

    revised = {index(r): r for r in corrected}
    same = Counter()
    for r in raw:
        z = revised[index(r)]
        if r["status"] == "terminal":
            same["terminal"] += 1
            same["terminal_reproduced"] += int(z == r)
        else:
            same["new_terminal"] += int(z["status"] == "terminal")
        same["same_row"] += int(z == r)
    result["agreement"] = dict(same)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--replay", action="store_true")
    cli.add_argument("--normalize", action="store_true")
    cli.add_argument("--workers", type=int, default=4)
    args = cli.parse_args()
    if args.replay:
        run(args.workers, args.normalize)
    if args.normalize:
        write_json(OUT / "redirect_normalized.json", compare())
    else:
        write_json(OUT / "redirect.json", summarize(csv_rows(REPLAYS)))
