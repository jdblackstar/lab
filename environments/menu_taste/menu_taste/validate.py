"""``vf-validate menu-taste`` on the local subprocess runtime, and only there.

``vf-validate`` checks a taskset, not the env, so it would default to hosted Prime
sandboxes; verifiers 0.4 gives a taskset no way to change that, so this sets the
runtime itself and refuses any other.
"""

from __future__ import annotations

import sys

from verifiers.v1.cli.validate import main as vf_validate


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    for i, arg in enumerate(argv):
        if arg == "--runtime.type":
            value = argv[i + 1] if i + 1 < len(argv) else ""
        elif arg.startswith("--runtime.type="):
            value = arg.split("=", 1)[1]
        else:
            continue
        if value != "subprocess":
            raise SystemExit(
                f"menu-taste validates on the subprocess runtime only, not {value!r}: "
                "every question carries a whole menu, and the checks need no sandbox."
            )
    # Last, so it overrides a runtime set in a `@ file.toml`.
    vf_validate(["--taskset.id", "menu-taste", *argv, "--runtime.type", "subprocess"])
