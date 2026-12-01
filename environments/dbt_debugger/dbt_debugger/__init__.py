__all__ = ["DbtDebuggerEnv", "DbtDebuggerTaskset"]


def __getattr__(name: str):
    # dbt imports every installed top-level module named `dbt_*` when it looks for
    # plugins, so every `dbt` command imports this package. Loading verifiers here
    # eagerly would add seconds to each one.
    if name in __all__:
        from dbt_debugger import taskset

        return getattr(taskset, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
