__all__ = ["MenuTasteEnv", "MenuTasteTaskset"]


def __getattr__(name: str):
    # The menu-taste-* CLIs import this package; loading verifiers here would add
    # seconds to each of them.
    if name in __all__:
        from . import taskset

        return getattr(taskset, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
