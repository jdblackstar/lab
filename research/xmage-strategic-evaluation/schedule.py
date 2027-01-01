"""One census across the original tournaments and all frequency-table controls."""

from common import DATA, OUT, csv_rows, write_csv


def original(records):
    seeds = set()
    for r in records:
        start = int(r["first_seed"])
        n = int(r["blocks"])
        assert 4 * n * int(r["pairings"]) == int(r["games"])
        seeds.update(range(start, start + n))

    def total(k):
        return sum(int(r[k]) for r in records)

    assert total("games") == total("audited") + total("forfeits")
    return (seeds, total("audited"), total("forfeits"), 0, 0, total("decisions"))


def control(rows):
    # An audit after reaching a cap concerns the continuation. The operational
    # result has already been decided. A prior cap also survives an audit stall.
    ordinary = limited = prefix = unknown = 0
    for r in rows:
        if "score" in r:
            assert int(r["audit"]) == 1
            if r["stop"]:
                limited += 1
            else:
                ordinary += 1
        elif r["stop"]:
            prefix += 1
        else:
            unknown += 1
    return (
        {int(r["seed"]) for r in rows},
        ordinary,
        prefix,
        limited,
        unknown,
        sum(int(r["decisions"]) for r in rows),
    )


def census(sources):
    rows = []
    seeds = set()
    for tag, (subset, regular, cap, audited_cap, missing, n) in sources.items():
        seeds.update(subset)
        rows.append(
            dict(
                series=tag,
                distinct_seeds=len(subset),
                scheduled=regular + cap + audited_cap + missing,
                terminal_audit=regular + audited_cap,
                ordinary=regular,
                limit_with_prefix=cap,
                limit_with_terminal=audited_cap,
                unresolved=missing,
                decisions=n,
            )
        )
    rows.append(
        dict(
            series="all",
            distinct_seeds=len(seeds),
            **{
                k: sum(r[k] for r in rows)
                for k in rows[0]
                if k not in ("series", "distinct_seeds")
            },
        )
    )
    return rows


def main():
    from menu_stalls import FILE, ledger
    from imitation import read
    from layout import read as layouts

    base = csv_rows(OUT / "games.csv")
    series = {
        "heuristics": original([r for r in base if not int(r["model_seats"])]),
        "local_models": original([r for r in base if int(r["model_seats"])]),
        "menu": control(ledger() + (csv_rows(FILE) if FILE.exists() else [])),
    }
    for stage in ("raid_fit", "raid_test", "matched"):
        games, stalled = read(stage)
        series[stage] = control(games + stalled)
    for phase in ("fit", "test"):
        series["layout_" + phase] = control(layouts(phase))
    if (DATA / "timing_games.csv").is_file():
        from timing_games import read as timing

        series["timing"] = control(timing())
    write_csv(OUT / "schedule.csv", census(series))


if __name__ == "__main__":
    main()
