"""Check compact game ledgers against manifests, roles, rewards and attempts."""

import hashlib
import json
from collections import Counter

from common import DATA, ENV, HERE, OUT, csv_rows, write_csv
from local_models import PLANS
from trace_data import SHORT  # also makes the ratings package importable
from lab_ratings import MODEL_FAILURES


def source_hashes():
    src = ENV / "xmage_poc"
    files = [
        HERE / "policies.py",
        src / "transport.py",
        src / "verify.py",
        src / "decks/red.txt",
        src / "decks/white.txt",
    ]
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def model_game(r):
    two = bool(r["b_stop"])
    sides = "ab" if two else "a"
    score = float(r["score"])
    stopped = [q for q in sides if r[q + "_stop"] in MODEL_FAILURES]
    if int(r["forfeit"]):
        assert stopped == (["a"] if score == 0 else ["b"]) and score != 0.5
        assert not int(r["audit"])
    else:
        assert int(r["audit"])
    for q in sides:
        expected = score if q == "a" else 1 - score
        # Unfinished games give zero reward even when the rival forfeited.
        assert float(r[q + "_reward"]) == int(int(r["audit"]) and expected == 1)
        assert 0 <= int(r[q + "_attempts"]) <= 256
        assert 0 <= int(r[q + "_fallback"]) <= int(r[q + "_invalid"])
    return stopped


def totals(key):
    # Live collectors check source hashes without the offline SciPy dependency.
    from panels import panel

    bot = key not in PLANS
    if bot:
        spec = json.loads((DATA / (key + ".json")).read_text())
        release = json.loads((ENV / "xmage_poc/runtime/release.json").read_text())
        assert (
            spec["runtime"] == release["sha256"] and spec["sources"] == source_hashes()
        )
        assert spec["stage"] == key
        pairs = [tuple(p) for p in spec["pairs"]]
        start, n, seat = spec["start"], spec["seeds"], spec["seat"]
    else:
        a, b, start, n, _ = PLANS[key]
        pairs, seat = [(SHORT[a], SHORT[b])], "player_a"
    cube = panel(key, start, n, pairs, seat, keep=True)
    count = Counter()
    for row in cube.flat:
        assert int(row["role"]) in range(4)
        count["decisions"] += int(row["decisions"])
        count["audited"] += int(row["audit"])
        if bot:
            assert int(row["snapshots"]) == int(row["decisions"]) + 2
            continue
        for name in model_game(row):
            count["forfeits"] += 1
            count[row[name + "_stop"]] += 1
        for side in "ab" if b else "a":
            count["model_seats"] += 1
            num = int(row[side + "_cast_cancel"])
            assert 0 <= int(row[side + "_longest_repeat"]) <= num
            assert num <= min(int(row[side + "_" + k]) for k in ("cast", "cancel"))
            assert 2 * num <= int(row[side + "_attempts"])
            assert (
                0
                <= int(row[side + "_menu_cancel"])
                <= min(int(row[side + "_" + k]) for k in ("cancel", "target_menus"))
            )
            for field in (
                "attempts",
                "input",
                "output",
                "unsent",
                "invalid",
                "fallback",
            ):
                count[field] += int(row[side + "_" + field])
    assert count["audited"] + count["forfeits"] == cube.size
    return dict(
        stage=key,
        blocks=n,
        first_seed=start,
        pairings=len(pairs),
        games=cube.size,
        **{
            k: count[k]
            for k in (
                "audited",
                "forfeits",
                "max_input_tokens",
                "max_output_tokens",
                "max_turns",
                "model_seats",
                "decisions",
                "attempts",
                "input",
                "output",
                "unsent",
                "invalid",
                "fallback",
            )
        },
    )


def check_retries():
    groups = Counter()
    for r in csv_rows(DATA / "attempts.csv"):
        f = tuple(r[k] for k in ("phase", "left", "right", "seed", "seat", "role"))
        groups[f] += 1
        assert groups[f] == int(r["attempt"])
        if r["status"] == "audited":
            matches = [
                x
                for x in csv_rows(DATA / (r["phase"] + ".csv"))
                if tuple(x[k] for k in ("left", "right", "seed", "seat", "role"))
                == f[1:]
            ]
            assert len(matches) == 1 and int(matches[0]["audit"]) == 1
            groups[f] = 0
        else:
            assert r["status"] == "incomplete"
    assert not any(groups.values())


def usage(data, root=DATA):
    """Local token receipts. An attempted request can lack a successful reply."""

    def aggregate(label, rows, *, individual=False):
        return dict(
            source=label,
            replies=len(rows) if individual else sum(int(r["attempts"]) for r in rows),
            input=sum(int(r["input"]) for r in rows),
            output=sum(int(r["output"]) for r in rows),
            prompts_without_reply=sum(
                int(r.get("unsent", r.get("unmatched", 0))) for r in rows
            ),
        )

    extra = []
    for path in sorted(root.glob("*_interrupted.csv")):
        phase = path.stem.removesuffix("_interrupted")
        assert phase in PLANS
        resolved = {(r["seed"], r["role"]) for r in csv_rows(root / f"{phase}.csv")}
        rows = csv_rows(path)
        assert all((r["seed"], r["role"]) in resolved for r in rows)
        extra.extend(rows)
    probes = ["probe1", "probe4", "cancel_probe", "context_probe", "keep1", "keep4"]
    if (root / "keep_order.csv").exists():
        probes.append("keep_order")
    probes.extend(k for k in ("name_Q1K", "name_Q4") if (root / f"{k}.csv").is_file())
    for label in ("tactic", "life"):
        for who in ("Q4", "Q1K", "Phi", "Q4T"):
            key = f"{label}_{who}"
            if (root / f"{key}.csv").is_file():
                probes.append(key)
    return [
        aggregate("rated_games_including_pilots", data),
        aggregate("interrupted_games", extra),
    ] + [
        aggregate(name, csv_rows(root / f"{name}.csv"), individual=True)
        for name in probes
    ]


def main():
    from formats import register
    import change
    import orientation
    import rival
    from prefix_audit import reconcile
    from upgrades import CLOCK, size

    register()
    change.register()
    orientation.register()
    rival.register()
    check_retries()
    reconcile(csv_rows(DATA / "prefix_audits.csv"), PLANS)
    if (DATA / "menu_load.csv").is_file():
        from menu_audit import verify

        verify(
            csv_rows(DATA / "menu_load.csv"),
            csv_rows(DATA / "menu_tail.csv"),
            csv_rows(DATA / "context_limits.csv"),
            PLANS,
        )
        if (DATA / "allocation_sizes.csv").is_file():
            import allocation_size

            allocation_size.verify(csv_rows(allocation_size.FILE))
    jobs = [
        "train",
        "test",
        "seats",
        "repeat_a",
        "repeat_b",
        "mirror",
        "mirror_archive",
        "mirror_bots",
        "mirror_direct",
        *(f"search{i}" for i in range(1, 7)),
        "optimization",
        "alternatives",
        "confirm_a",
        "confirm_b",
        "split",
        "rematch_script",
        "rematch_peers",
        *PLANS,
    ]
    if size(json.loads(CLOCK.read_text())["available_seconds"]):
        jobs.append("upgrade")
    data = [totals(k) for k in jobs]
    write_csv(OUT / "games.csv", data)
    write_csv(OUT / "local_usage.csv", usage(data))
    # Separate from the scored games. Paired prompts and calls are not matches.
    probes = csv_rows(DATA / "probe1.csv") + csv_rows(DATA / "probe4.csv")
    for k in (
        "games",
        "audited",
        "forfeits",
        "model_seats",
        "attempts",
        "input",
        "output",
    ):
        print(k, sum(row[k] for row in data))
    print(
        "probe_source_games",
        len({r["seed"] for r in csv_rows(DATA / "probe_sources.csv")}),
    )
    print("probe_requests", len(probes))
    replay = csv_rows(DATA / "cancel_probe.csv")
    print("cancel_requests", len(replay))
    keep = csv_rows(DATA / "keep1.csv") + csv_rows(DATA / "keep4.csv")
    if (DATA / "keep_order.csv").exists():
        keep.extend(csv_rows(DATA / "keep_order.csv"))
    print("opening_requests", len(keep))
    for k in ("input", "output"):
        print("decision_probe_" + k, sum(int(r[k]) for r in probes + replay + keep))


if __name__ == "__main__":
    main()
