"""Two fixture decks, private controller histories, omniscient engine records."""

__all__ = ["XMageEnv", "XMageHarness", "XMageTaskset"]


def __getattr__(name: str):
    # Keep the standalone game/audit CLIs independent of Verifiers startup.
    if name in __all__:
        from . import environment

        return getattr(environment, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
