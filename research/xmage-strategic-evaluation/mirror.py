"""Additional script vs script covariates on fixed schedules. See DIFFICULTY.md."""

import argparse

from arena import run, SCRIPT

STAGES = {
    "local": ("mirror", 5001, 64),
    "history": ("mirror_archive", 7, 25),
    "heuristic": ("mirror_bots", 2001, 128),
    "direct": ("mirror_direct", 6001, 64),
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--panel", choices=STAGES, default="local")
    args = parser.parse_args()
    run(
        *STAGES[args.panel],
        [(SCRIPT, SCRIPT)],
        "player_a",
        {SCRIPT: None},
        args.workers,
        keep="openings" if args.panel == "history" else False,
    )
