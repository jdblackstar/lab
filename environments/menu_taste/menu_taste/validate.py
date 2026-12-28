"""``vf-validate menu-taste`` on the local subprocess runtime, and only there.

``vf-validate`` checks a taskset, not the env, so it would default to hosted Prime
sandboxes; verifiers 0.4 gives a taskset no way to change that, so this sets the
runtime itself and refuses any other.
"""

from __future__ import annotations

import sys
import tomllib

from verifiers.v1.cli.validate import main as vf_validate


def _refuse_hosted(value: str) -> None:
    if value != "subprocess":
        raise SystemExit(
            f"menu-taste validates on the subprocess runtime only, not {value!r}: "
            "every question carries a whole menu, and the checks need no sandbox."
        )


def _toml_runtime_types(argv: list[str]) -> list[str]:
    """The runtime types the referenced `@ file.toml` configs set."""
    out: list[str] = []
    for i, arg in enumerate(argv):
        path = None
        if arg == "@" and i + 1 < len(argv):
            path = argv[i + 1]
        elif arg.startswith("@"):
            path = arg[1:]
        if not path:
            continue
        try:
            with open(path, "rb") as f:
                data = tomllib.load(f)
        except (OSError, tomllib.TOMLDecodeError):
            continue
        runtime = data.get("runtime")
        if isinstance(runtime, dict):
            type_ = runtime.get("type")
            if isinstance(type_, str):
                out.append(type_)
        type_ = data.get("runtime.type")
        if isinstance(type_, str):
            out.append(type_)
    return out


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    for i, arg in enumerate(argv):
        if arg == "--runtime.type":
            nxt = argv[i + 1] if i + 1 < len(argv) else ""
            value = nxt if not nxt.startswith("-") else None
        elif arg.startswith("--runtime.type="):
            value = arg.split("=", 1)[1]
        else:
            continue
        if value is not None:
            _refuse_hosted(value)
    for value in _toml_runtime_types(argv):
        _refuse_hosted(value)
    # Last, so it overrides a runtime set in a `@ file.toml` that did not refuse.
    vf_validate(["--taskset.id", "menu-taste", *argv, "--runtime.type", "subprocess"])
