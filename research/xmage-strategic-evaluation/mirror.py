"""Scripted mirror, using exactly the local-model calibration schedule."""

import argparse

from arena import run, SCRIPT


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    run(
        "mirror", 5001, 64, [(SCRIPT, SCRIPT)], "player_a", {SCRIPT: None}, args.workers
    )
