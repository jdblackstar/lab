"""Rebuild offline in scratch space and compare with the checked-in artifacts."""

import argparse
import filecmp
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

from common import HERE, ROOT

# These are read-only, aggregate checks against other, private worktrees.
# Their raw inputs are never required by the portable regeneration path.
ARCHIVE = {"archives.json", "opening_archive_check.json"}


def rebuild(tmp, *, baseline=False):
    root = Path(tmp)
    work = root / "research" / HERE.name
    work.mkdir(parents=True)
    for folder in ("environments", "packages"):
        (root / folder).symlink_to(ROOT / folder, target_is_directory=True)
    for p in HERE.glob("*.py"):
        shutil.copy(p, work / p.name)
    shutil.copytree(HERE / "data", work / "data")
    for area in ("results", "figures"):
        (work / area).mkdir()
    for name in ARCHIVE:
        p = HERE / "results" / name
        if p.exists():
            shutil.copy(p, work / "results" / name)
    env = dict(
        os.environ,
        PYTHONPATH=str(ROOT / "environments/xmage_poc"),
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        MPLCONFIGDIR=str(work / ".mplcache"),
        PYTHONHASHSEED="0",
    )

    def run(*args):
        print("  ", args[0], flush=True)
        subprocess.run([sys.executable, *args], cwd=work, env=env, check=True)

    for name in (
        "historical",
        "replays",
        "power",
        "precision",
        "next_power",
        "probe_results",
        "cancel_results",
    ):
        run(f"{name}.py")
    run("matched.py", "history", "--freeze")
    if baseline:
        run(
            "-c",
            "from local_results import PILOTS, phase_stats; phase_stats(PILOTS,'pilots')",
        )
    else:
        run("integrity.py")
        run("keep_probe.py", "results")
        if (work / "data/keep_order.csv").is_file():
            run("keep_probe.py", "results", "--retest")
        run("formats.py", "results")
        run("aim.py")
        if (work / "data/aim_indices.csv").exists():
            run("aim_index.py")
        if (work / "data/change_time.json").exists():
            run("change.py", "rebuild")
            run("menu_deck.py", "rebuild")
        run("openings.py")
        run("botfit.py")
        run("population.py")
        run("difficulty.py", "bot")
        run("pooled.py", "bot", "--freeze")
        run("pooled.py", "bot")
        run("matched.py", "bot", "--freeze")
        run("matched.py", "bot")
        run("bot_results.py")
        run("repeats.py")
        run("confirm.py", "freeze")
        run("confirm.py", "results")
        run("split.py", "freeze")
        run("rematch.py", "freeze")
        run("split.py", "results")
        run("model_choice.py", "freeze")
        run("localfit.py")
        run("opening_shift.py", "freeze")
        run("difficulty.py", "local")
        run("pooled.py", "local", "--freeze")
        run("pooled.py", "local")
        run("matched.py", "local", "--freeze")
        run("matched.py", "local")
        run("local_results.py")
        run("primary_sensitivity.py")
        run("model_choice.py", "results")
        run("opening_shift.py", "results")
        run(
            "-c",
            "from orientation import LOCK,forecast,write_json; write_json(LOCK,forecast())",
        )
        run("orientation.py", "results")
        if (work / "data/seatA2K.csv").is_file():
            run("name_probe.py", "games")
        if (work / "data/damage.csv").is_file():
            run("damage.py")
        if (work / "data/redirect.csv").is_file():
            run("redirect.py")
        if (work / "data/redirect_normalized.csv").is_file():
            run("redirect.py", "--normalize")
        if (work / "data/finish_replays.csv").is_file():
            run("finish.py")
        if (work / "data/target_scope.csv").is_file():
            run("target_scope.py")
        if (work / "data/finish_triggers.csv").is_file():
            run("finish_triggers.py")
            run("finish_effect.py")
        if (work / "data/reach.csv").is_file():
            run("reach.py")
        if all((work / f"data/name_{actor}.csv").is_file() for actor in ("Q1K", "Q4")):
            run("name_probe.py", "results")
        if (work / "data/tactic_Q4T.csv").is_file():
            run("tactic.py", "results")
        if (work / "data/life_Q4T.csv").is_file():
            run("one_life.py", "results")
            run("life_targets.py")
        if (work / "data/action_counts_test.csv").is_file():
            run("menu_agreement.py")
        if (work / "data/menu_games.csv").is_file():
            run("menu_scores.py")
        if (work / "data/matched.csv").is_file():
            run("deal_match.py")
        if (work / "data/raid_test.csv").is_file():
            run("positive.py")
        if (work / "data/timing_games.csv").is_file():
            run("timing_scores.py")
            if (work / "data/timing_stops.csv").is_file():
                run("timing_stops.py")
        if (work / "data/layout_test.csv").is_file():
            run("layout_scores.py")
            run("schedule.py")
        elif (work / "data/layout_fit.csv").is_file():
            # The choice file is committed before test games begin.
            run("layout.py", "freeze")
        run("rival.py", "rebuild")
        run("difficulty.py", "results")
        run("fixed_roles.py")
        run("allocation.py")
        run("ordering.py")
        run("cycle_strength.py")
        run("rematch.py", "results")
        run("combined.py")
        # Derive the trajectory from search scores, without starting any JVM.
        run(
            "-c",
            "from optimize import FROZEN, optimize, json; FROZEN.write_text(json.dumps(optimize(),indent=2)+'\\n')",
        )
        run("optimize.py", "check")
        run("selection.py", "freeze", "--seeds", "64")
        run("opt_results.py")
        run("selection.py", "results")
        run("upgrades.py", "freeze")
        run("upgrades.py", "results")
        run("panel_figures.py")
    run("figures.py")
    return work


def verify(work, destination=None, *, baseline=False):
    problems = []
    checked = 0
    for folder in ("results", "figures"):
        expected = {x.name for x in (HERE / folder).glob("*") if x.is_file()}
        got = {x.name for x in (work / folder).glob("*") if x.is_file()}
        if destination:
            shutil.copytree(work / folder, destination / folder)
        for name in sorted(got if baseline else got | expected):
            if name in ARCHIVE:
                continue
            path = Path(folder) / name
            if (
                name not in got
                or name not in expected
                or not filecmp.cmp(work / path, HERE / path, shallow=False)
            ):
                problems.append(str(path))
            else:
                checked += 1
    print(
        checked,
        "regenerated files match byte for byte, excluding private archive summaries",
    )
    if problems:
        raise SystemExit(
            "Check outputs that differ (library version or platform may affect floats and rendering): "
            + ", ".join(problems)
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--save-to",
        type=Path,
        help="Also write results and figures into a new directory.",
    )
    parser.add_argument(
        "--baseline",
        action="store_true",
        help="Only historical, pilots, probe, and prospective power studies.",
    )
    options = parser.parse_args()
    if options.save_to:
        options.save_to.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="xse-reproduce-") as tmp:
        verify(
            rebuild(tmp, baseline=options.baseline),
            options.save_to,
            baseline=options.baseline,
        )


if __name__ == "__main__":
    main()
