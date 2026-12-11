"""Per-rollout dbt + DuckDB workspace and the model-visible tools, served over MCP.

The spec and workspace paths stay in this process; ``DbtDebuggerState`` is synced with
the host around every tool call. Tool docstrings and ``Annotated[..., Field(...)]``
parameters become the MCP tool schemas, so do not use ``from __future__ import annotations``.
"""

import asyncio
import contextlib
import json
import logging
import os
import re
import shutil
import sys
import tempfile
from collections.abc import AsyncIterator
from fnmatch import fnmatchcase
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

import duckdb
import yaml
from pydantic import Field

import verifiers.v1 as vf
from dbt_debugger.scoring import (
    RECORD_NAME_KEY,
    entry_matches,
    matching_sample_rows,
    parse_match_json,
    project_files,
    run_history_entries,
)

if TYPE_CHECKING:
    from dbt_debugger.taskset import DbtDebuggerData

logger = logging.getLogger(__name__)

GOLD_DIR = Path(__file__).resolve().parent / "scenarios" / "gold"
TRAIN_DIR = GOLD_DIR.parent / "train"
SPLIT_DIRS = {"gold": GOLD_DIR, "train": TRAIN_DIR}
"""Bundled scenario splits. Scenario ids are unique across splits."""
_MARKER = ".dbt_debugger_workspace.json"
_SUBCOMMANDS = frozenset("parse compile ls run test build".split())
_RESOURCE_TYPES = frozenset("model test source seed snapshot exposure".split())
_RECORD_TYPES = frozenset("summary model test warning".split())
_DUCKDB_TYPES = {
    "string": "VARCHAR",
    "integer": "BIGINT",
    "numeric": "DOUBLE",
    "timestamp": "TIMESTAMP",
    "boolean": "BOOLEAN",
}
_MAX_TRACE_ENTRIES = 500


_DBT_MAIN = (
    "import json, sys\n"
    "from dbt.cli.main import cli\n"
    "sys.argv = json.loads(sys.stdin.readline())\n"
    "sys.exit(cli())\n"
)
"""A ``dbt`` process that imports dbt before it reads its argv from stdin.

Importing dbt takes most of a short command's time, so the tool server starts the next
command's process ahead of time. Each command still runs in a fresh process with the
same ``sys.argv`` (which dbt records as ``invocation_command``) and the same output."""


@cache
def load_scenario_spec(scenario_id: str) -> dict[str, Any]:
    """Return one bundled scenario by id, from any split. The cached dict is shared; do
    not mutate it."""
    for directory in SPLIT_DIRS.values():
        path = directory / f"{scenario_id}.json"
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"No bundled scenario {scenario_id!r}")


# -- project-relative paths and manifest globs ----------------------------------------


def normalize_rel_path(path: str) -> str:
    """Return a POSIX relative path with no leading ``./`` or ``..`` segments."""
    segments = path.strip().replace("\\", "/").lstrip("/").split("/")
    parts = [seg for seg in segments if seg not in ("", ".")]
    if ".." in parts:
        raise ValueError("Path must not contain '..'")
    return "/".join(parts)


@cache
def _glob_match(path: tuple[str, ...], pattern: tuple[str, ...]) -> bool:
    """Match path segments against glob segments, where ``**`` spans zero or more."""
    if not pattern:
        return not path
    if pattern[0] == "**":
        return _glob_match(path, pattern[1:]) or (
            bool(path) and _glob_match(path[1:], pattern)
        )
    return (
        bool(path)
        and fnmatchcase(path[0], pattern[0])
        and _glob_match(path[1:], pattern[1:])
    )


def path_matches_globs(rel: str, globs: list[str]) -> bool:
    path = tuple(normalize_rel_path(rel).split("/"))
    patterns = [g.replace("\\", "/").strip() for g in globs]
    return any(
        _glob_match(
            path, tuple(s for s in p.lstrip("/").split("/") if s not in ("", "."))
        )
        for p in patterns
        if p
    )


def _list_globs(manifest_globs: list[str]) -> list[str]:
    """Manifest globs plus ``debug_context/**`` so list/search can see debug_context."""
    if any(
        g.replace("\\", "/").strip().endswith("debug_context/**")
        for g in manifest_globs
    ):
        return list(manifest_globs)
    return [*manifest_globs, "debug_context/**"]


def _read_globs(manifest_globs: list[str]) -> list[str]:
    return [*manifest_globs, "debug_context/**", "target/**", "logs/**"]


# -- workspace materialization ------------------------------------------------------


Source = tuple[str, str, str, str]
"""A declared dbt source table: ``(source name, table name, schema, identifier)``."""


def _declared_sources(files: dict[str, str]) -> list[Source]:
    """Every table declared under ``sources:`` in any project YAML file."""
    declared = []
    for path, content in files.items():
        if not path.endswith((".yml", ".yaml")):
            continue
        data = yaml.safe_load(content)
        for src in (data.get("sources") if isinstance(data, dict) else None) or []:
            name = str(src["name"])
            schema = str(src.get("schema") or name)
            for t in src.get("tables") or []:
                table = str(t if isinstance(t, str) else t["name"])
                identifier = (
                    table if isinstance(t, str) else str(t.get("identifier", table))
                )
                declared.append((name, table, schema, identifier))
    return declared


def _source_for_sample_key(key: str, sources: list[Source]) -> tuple[str, str]:
    """Map a ``sample_data`` key to the physical ``(schema, identifier)`` it fills.

    The key names a source by its dbt names, ``{source}_{table}`` or
    ``source_{source}__{table}``; failing that, by ``{schema}_{table}``."""

    def only(matches: set[tuple[str, str]]) -> tuple[str, str] | None:
        if len(matches) > 1:
            raise ValueError(
                f"sample_data key {key!r} is ambiguous: {sorted(matches)!r}"
            )
        return next(iter(matches), None)

    by_name = {
        (schema, ident)
        for name, table, schema, ident in sources
        if key in (f"{name}_{table}", f"source_{name}__{table}")
    }
    by_schema = {(s, i) for _, table, s, i in sources if key == f"{s}_{table}"}
    found = only(by_name) or only(by_schema)
    if found is None:
        raise ValueError(
            f"sample_data key {key!r} does not match any declared source as "
            f"{{source}}_{{table}} or {{schema}}_{{table}}; sources={sources!r}"
        )
    return found


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _load_sample_tables(con: duckdb.DuckDBPyConnection, spec: dict[str, Any]) -> None:
    sources = _declared_sources(project_files(spec))
    for key, table in spec["sample_data"].items():
        schema, name = _source_for_sample_key(key, sources)
        columns = [c["name"] for c in table["columns"]]
        col_defs = ", ".join(
            f'"{c["name"]}" {_DUCKDB_TYPES.get(c["type"].lower().strip(), "VARCHAR")}'
            for c in table["columns"]
        )
        fq = f"{_quote(schema)}.{_quote(name)}"
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {_quote(schema)}")
        con.execute(f"CREATE OR REPLACE TABLE {fq} ({col_defs})")
        col_list = ", ".join(f'"{n}"' for n in columns)
        insert = (
            f"INSERT INTO {fq} ({col_list}) VALUES ({', '.join('?' * len(columns))})"
        )
        for row in table["rows"]:
            con.execute(insert, [row.get(n) for n in columns])


def materialize_workspace(spec: dict[str, Any]) -> Path:
    """Write the dbt project, debug context, profile, and DuckDB tables for one rollout
    under a new temp dir; return it (``project/`` plus server-only ``.internal/``)."""
    base = Path(tempfile.mkdtemp(prefix="dbt_debugger_"))
    try:
        internal = base / ".internal"
        (internal / "profiles").mkdir(parents=True)
        marker = {
            "kind": "dbt_debugger_workspace",
            "scenario_id": str(spec.get("scenario_id", "")),
            "schema_version": 1,
        }
        (base / _MARKER).write_text(
            json.dumps(marker, indent=2, sort_keys=True), encoding="utf-8"
        )
        files = project_files(spec)
        for rel, content in files.items():
            dest = base / "project" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
        context = base / "project" / "debug_context"
        context.mkdir(parents=True, exist_ok=True)
        for name in ("sample_data", "run_history"):
            text = json.dumps(spec[name], indent=2, sort_keys=True)
            (context / f"{name}.json").write_text(text, encoding="utf-8")
        found = re.search(
            r"^profile:\s*(\S+)", files.get("dbt_project.yml", ""), re.MULTILINE
        )
        profile = (
            found.group(1).strip().strip('"').strip("'") if found else "debug_project"
        )
        duckdb_path = internal / "rollout.duckdb"
        (internal / "profiles" / "profiles.yml").write_text(
            f"{profile}:\n  target: dev\n  outputs:\n    dev:\n      type: duckdb\n"
            f"      path: {json.dumps(str(duckdb_path.resolve()))}\n      threads: 4\n",
            encoding="utf-8",
        )
        con = duckdb.connect(str(duckdb_path))
        try:
            _load_sample_tables(con, spec)
        finally:
            con.close()
        return base
    except BaseException:
        shutil.rmtree(base, ignore_errors=True)
        raise


def cleanup_workspace(root: Path) -> str | None:
    """Remove a rollout workspace; return why it was not removed, if it was not."""
    if not root.exists():
        return None
    if not root.is_dir():
        return "Workspace root is not a directory"
    try:
        marker = json.loads((root / _MARKER).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        marker = {}
    if marker.get("kind") != "dbt_debugger_workspace":
        return "Refusing to delete directory without dbt_debugger workspace marker"
    try:
        shutil.rmtree(root)
    except OSError as exc:
        return f"Workspace cleanup failed: {type(exc).__name__}: {exc}"
    return None


def _remove_workspace(root: Path) -> None:
    if message := cleanup_workspace(root):
        logger.warning("dbt-debugger workspace cleanup: %s", message)


# -- the tool server ----------------------------------------------------------------


class DbtDebuggerState(vf.State):
    """Rollout state shared by the tool server (writes) and the task (stop + scoring)."""

    collected_evidence: list[dict[str, Any]] = Field(default_factory=list)
    """Normalized evidence refs stored by the ``add_*_evidence`` tools."""
    submitted_diagnosis: dict[str, Any] | None = None
    """The accepted ``submit_diagnosis`` payload; set once, ends the rollout."""
    tool_trace: list[dict[str, Any]] = Field(default_factory=list)
    """Bounded log of successful tool calls, for inspection."""


class DbtDebuggerToolset(vf.Toolset[vf.ToolsetConfig, DbtDebuggerState]):
    TOOL_PREFIX = None
    """Advertise the tool names verbatim; the prompt refers to them by name."""

    spec: dict[str, Any]
    """The rollout's full scenario; server-local, never sent to the model."""
    project: Path
    """The rollout's resolved dbt project root."""
    _next_dbt: asyncio.subprocess.Process | None = None

    async def setup_task(self, task: "DbtDebuggerData") -> None:
        self.spec = load_scenario_spec(task.scenario_id)
        root = await asyncio.to_thread(materialize_workspace, self.spec)
        # The server's TMPDIR is its runtime workdir, which the runtime also removes.
        self._exit_stack.callback(_remove_workspace, root)
        self.project = (root / "project").resolve()
        self._exit_stack.push_async_callback(self._stop_next_dbt)
        self._next_dbt = await self._start_dbt()

    def _manifest(self, key: str) -> list[str]:
        return self.spec["artifact_manifest"][key]

    def _models(self) -> list[str]:
        return [model["name"] for model in self.spec["dag"]["models"]]

    @contextlib.asynccontextmanager
    async def in_process(
        self, task: "DbtDebuggerData"
    ) -> AsyncIterator["DbtDebuggerToolset"]:
        """Set up *task* in this process (as verifiers does around MCP serving) and remove
        its workspace on exit; ``self.state`` is then this server's own state."""
        async with self._exit_stack:
            await self.setup_task(task)
            yield self

    async def _start_dbt(self) -> asyncio.subprocess.Process:
        """Start a ``dbt`` process that imports dbt, then waits for its argv."""
        return await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            _DBT_MAIN,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env={
                **os.environ,
                "DBT_PROFILES_DIR": str(self.project.parent / ".internal" / "profiles"),
                # Each command would otherwise post a usage event to dbt Labs.
                "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
            },
        )

    async def _stop_next_dbt(self) -> None:
        proc, self._next_dbt = self._next_dbt, None
        if proc is not None and proc.returncode is None:
            proc.kill()
            await proc.wait()

    def _resolve(self, path: str) -> tuple[Path, str]:
        """Resolve *path* under the project root to ``(absolute, project-relative)``."""
        root = self.project
        rel = normalize_rel_path(path)
        target = (root / rel).resolve() if rel else root
        if not target.is_relative_to(root):
            raise ValueError("Path escapes project root")
        return target, target.relative_to(root).as_posix()

    def _trace(self, tool: str, **fields: Any) -> None:
        if len(self.state.tool_trace) < _MAX_TRACE_ENTRIES:
            self.state.tool_trace.append({"tool": tool, **fields})

    def _store_evidence(self, message: str, ref: dict[str, Any], **extra: Any) -> str:
        """Store *ref* unless an identical ref is stored; return the tool response."""
        evidence = self.state.collected_evidence
        added = ref not in evidence
        if added:
            evidence.append(ref)
        fields = {key: value for key, value in ref.items() if key != "kind"}
        kind = ref["kind"]
        fields = (
            {"added": added, **fields}
            if kind == "run_history"
            else {**fields, "added": added}
        )
        self._trace(f"add_{kind.replace('file_span', 'file')}_evidence", **fields)
        payload = {
            "status": "accepted",
            "message": message,
            "evidence": ref,
            "evidence_count": len(evidence),
            "added": added,
            **extra,
        }
        return json.dumps(payload, indent=2, sort_keys=True)

    async def _read(
        self, path: str, start_line: int, end_line: int, tag_immutable: bool
    ) -> str:
        try:
            target, rel = self._resolve(path)
        except ValueError as exc:
            return f"Error: {exc}"
        if not target.is_file():
            return f"Error: not a file: {path!r}"
        if not path_matches_globs(
            rel, _read_globs(self._manifest("tool_visible_globs"))
        ):
            return "Error: path not allowed for read"
        lines = (
            await asyncio.to_thread(target.read_text, encoding="utf-8")
        ).splitlines()
        start = max(1, start_line)
        end = max(start, end_line)
        chunk = lines[start - 1 : end]
        immutable = tag_immutable and rel in self._manifest("immutable_paths")
        imm = " [immutable source]" if immutable else ""
        if chunk:
            header = f"# {rel}{imm} (lines {start}-{start + len(chunk) - 1})"
        else:
            header = (
                f"# {rel}{imm} (no lines in range; file has {len(lines)} line(s); "
                f"requested {start}-{end})\n"
            )
        # read_artifact is traced as ``read_file`` too, as it always has been.
        self._trace("read_file", path=rel, start_line=start, end_line=end)
        return "\n".join(
            [header, *(f"{i}| {line}" for i, line in enumerate(chunk, start))]
        )

    # -- investigation tools --------------------------------------------------------

    @vf.tool
    async def list_files(self, path: str = ".", max_entries: int = 200) -> str:
        """List files under *path* (project-relative). Hidden internal paths are never visible."""
        try:
            base, rel_base = self._resolve(path)
        except ValueError as exc:
            return f"Error: {exc}"
        if not base.exists():
            return f"Error: path not found: {path!r}"
        globs = _list_globs(self._manifest("tool_visible_globs"))

        def tagged(rel: str) -> str:
            return (
                f"{rel} [immutable]"
                if rel in self._manifest("immutable_paths")
                else rel
            )

        if base.is_file():
            if not path_matches_globs(rel_base, globs):
                return "Error: path not allowed by artifact manifest"
            self._trace("list_files", path=path, max_entries=max_entries)
            return f"FILE {tagged(rel_base)}"

        def _walk() -> str:
            entries: list[str] = []
            for dirpath, dirnames, filenames in os.walk(base, topdown=True):
                dirnames.sort()
                filenames.sort()
                rel_dir = Path(dirpath).relative_to(self.project).as_posix()
                for kind, names in (("DIR ", dirnames), ("FILE", filenames)):
                    for name in names:
                        if len(entries) >= max_entries:
                            return "\n".join(
                                [*entries, f"... truncated after {max_entries} entries"]
                            )
                        rel = name if rel_dir == "." else f"{rel_dir}/{name}"
                        if path_matches_globs(rel, globs):
                            entries.append(f"{kind} {tagged(rel)}")
            return "\n".join(entries) if entries else "(empty)"

        result = await asyncio.to_thread(_walk)
        self._trace("list_files", path=path, max_entries=max_entries)
        return result

    @vf.tool
    async def read_file(
        self, path: str, start_line: int = 1, end_line: int = 220
    ) -> str:
        """Read a text file with line numbers (1-based inclusive range)."""
        return await self._read(path, start_line, end_line, tag_immutable=True)

    @vf.tool
    async def search_project(
        self, pattern: str, glob_pattern: str = "**/*", max_matches: int = 50
    ) -> str:
        """Search file contents under the project (regex *pattern*)."""
        if not pattern.strip():
            return "Error: empty pattern"
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            return f"Error: invalid regex: {exc}"
        globs = _read_globs(_list_globs(self._manifest("tool_visible_globs")))

        def _search() -> str:
            root = self.project
            matches: list[str] = []
            for path_obj in root.rglob("*"):
                rel = path_obj.relative_to(root).as_posix()
                if not path_obj.is_file() or not path_matches_globs(rel, globs):
                    continue
                if not path_matches_globs(rel, [glob_pattern]):
                    continue
                text = path_obj.read_text(encoding="utf-8", errors="replace")
                for line_number, line in enumerate(text.splitlines(), start=1):
                    if regex.search(line):
                        matches.append(f"{rel}:{line_number}:{line[:500]}")
                        if len(matches) >= max_matches:
                            return "\n".join(
                                [*matches, f"... truncated after {max_matches} matches"]
                            )
            return "\n".join(matches) if matches else "(no matches)"

        result = await asyncio.to_thread(_search)
        self._trace(
            "search_project",
            pattern=pattern,
            glob_pattern=glob_pattern,
            max_matches=max_matches,
        )
        return result

    @vf.tool
    async def run_dbt_command(
        self,
        subcommand: Annotated[
            str,
            Field(
                description="One of ``parse``, ``compile``, ``ls``/``list``, ``run``, "
                "``test``, or ``build``."
            ),
        ],
        select: Annotated[
            list[str] | None,
            Field(description="Optional dbt selectors passed after ``--select``."),
        ] = None,
        exclude: Annotated[
            list[str] | None,
            Field(description="Optional dbt selectors passed after ``--exclude``."),
        ] = None,
        resource_types: Annotated[
            list[str] | None,
            Field(description="Optional resource-type filters for ``ls``."),
        ] = None,
        full_refresh: Annotated[
            bool, Field(description="Only valid for ``run`` or ``build``.")
        ] = False,
        fail_fast: Annotated[
            bool, Field(description="Only valid for ``run``, ``test``, or ``build``.")
        ] = False,
        timeout_seconds: Annotated[
            int, Field(description="Subprocess timeout in seconds.")
        ] = 120,
    ) -> str:
        """Run a restricted ``dbt`` command without exposing arbitrary CLI flags."""
        sub = subcommand.lower().strip()
        sub = "ls" if sub == "list" else sub
        if sub not in _SUBCOMMANDS:
            return f"Error: disallowed dbt subcommand {sub!r}; allowed={sorted(_SUBCOMMANDS)}"
        selected, excluded = (
            [v.strip() for v in vals or [] if v.strip()] for vals in (select, exclude)
        )
        rtypes = [
            value.strip().lower() for value in resource_types or [] if value.strip()
        ]
        if bad := next((v for v in (*selected, *excluded) if v.startswith("-")), None):
            return f"Error: selector values must not start with '-': {bad!r}"
        if bad := next((v for v in rtypes if v not in _RESOURCE_TYPES), None):
            return f"Error: disallowed resource_type {bad!r}; allowed={sorted(_RESOURCE_TYPES)}"
        if full_refresh and sub not in {"run", "build"}:
            return "Error: full_refresh is only supported for run/build"
        if fail_fast and sub not in {"run", "test", "build"}:
            return "Error: fail_fast is only supported for run/test/build"
        if rtypes and sub != "ls":
            return "Error: resource_types is only supported for ls/list"

        args = [sub]
        if selected:
            args += ["--select", *selected]
        if excluded:
            args += ["--exclude", *excluded]
        for value in rtypes:
            args += ["--resource-type", value]
        if full_refresh:
            args.append("--full-refresh")
        if fail_fast:
            args.append("--fail-fast")

        proc, self._next_dbt = self._next_dbt, None
        if proc is None:
            proc = await self._start_dbt()
        argv = ["dbt", *args, "--project-dir", str(self.project)]
        try:
            out_bytes, _ = await asyncio.wait_for(
                proc.communicate(json.dumps(argv).encode() + b"\n"),
                timeout=timeout_seconds,
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return f"Error: dbt timed out after {timeout_seconds}s"
        finally:
            # Warm up the next command while the model reads this one's output.
            if self._next_dbt is None:
                self._next_dbt = await self._start_dbt()
        if proc.returncode == 0:
            self._trace(
                "run_dbt_command",
                subcommand=sub,
                select=selected,
                exclude=excluded,
                resource_types=rtypes,
                full_refresh=full_refresh,
                fail_fast=fail_fast,
            )
        text = out_bytes.decode("utf-8", errors="replace")
        return f"exit_code={proc.returncode}\n{text[-40000:]}"

    @vf.tool
    async def read_artifact(
        self, path: str, start_line: int = 1, end_line: int = 220
    ) -> str:
        """Read logs or ``target/`` artifacts (plus normal project files allowed by globs)."""
        return await self._read(path, start_line, end_line, tag_immutable=False)

    # -- evidence tools -------------------------------------------------------------

    @vf.tool
    async def add_file_evidence(
        self,
        path: Annotated[
            str,
            Field(
                description="Project-relative file path, such as "
                "``models/intermediate/x.sql``."
            ),
        ],
        start_line: Annotated[
            int, Field(description="1-based start line (inclusive).")
        ],
        end_line: Annotated[int, Field(description="1-based end line (inclusive).")],
    ) -> str:
        """Store one project-file citation for the final diagnosis."""
        if start_line < 1:
            return "Error: start_line must be >= 1"
        if end_line < start_line:
            return "Error: end_line must be >= start_line"
        try:
            target, rel = self._resolve(path)
        except ValueError as exc:
            return f"Error: {exc}"
        if not target.is_file():
            return f"Error: not a file: {path!r}"
        if rel in ("debug_context/run_history.json", "debug_context/sample_data.json"):
            tool = "run_history" if rel.endswith("run_history.json") else "sample_rows"
            return f"Error: Use add_{tool}_evidence(...) for facts from {rel}."
        if rel.startswith("debug_context/"):
            return (
                "Error: Only project files can be stored with add_file_evidence(...). "
                "Use add_sample_rows_evidence(...) or add_run_history_evidence(...) "
                "for debug_context facts."
            )
        if rel.startswith(("target/", "logs/")):
            return (
                "Error: Artifacts under target/ or logs/ are not valid file evidence. "
                "Cite the underlying project file, sample rows, or run history fact instead."
            )
        text = await asyncio.to_thread(target.read_text, encoding="utf-8")
        line_count = len(text.splitlines())
        if line_count < 1:
            return f"Error: file is empty: {rel!r}"
        if start_line > line_count:
            return (
                f"Error: start_line {start_line} exceeds file length "
                f"({line_count} line(s))"
            )
        end = min(end_line, line_count)
        ref = {
            "kind": "file_span",
            "path": rel,
            "start_line": start_line,
            "end_line": end,
        }
        message = f"Stored file evidence for {rel} lines {start_line}-{end}."
        if end != end_line:
            message += (
                f" Requested end_line {end_line} exceeded file length, so it was "
                f"clipped to {end}."
            )
        return self._store_evidence(message, ref)

    @vf.tool
    async def add_sample_rows_evidence(
        self,
        table: Annotated[
            str,
            Field(
                description="Sample table key from ``debug_context/sample_data.json``."
            ),
        ],
        match_json: Annotated[
            str,
            Field(
                description="JSON object selecting one or more rows, for example\n"
                '``{"order_id": 1001}``.'
            ),
        ],
        min_rows: Annotated[
            int, Field(description="Minimum number of matching rows expected.")
        ] = 1,
    ) -> str:
        """Store one sample-row citation for the final diagnosis."""
        if min_rows < 1:
            return "Error: min_rows must be >= 1"
        sample_data = self.spec["sample_data"]
        if table not in sample_data:
            return (
                f"Error: unknown sample_data table {table!r}. "
                f"Available tables: {sorted(sample_data)!r}"
            )
        try:
            match = parse_match_json(match_json)
        except ValueError as exc:
            return f"Error: {exc}"
        rows = matching_sample_rows(sample_data[table], match)
        if len(rows) < min_rows:
            return (
                f"Error: sample_rows match returned {len(rows)} row(s) in "
                f"{table!r}; need at least {min_rows}"
            )
        ref = {
            "kind": "sample_rows",
            "table": table,
            "match_json": json.dumps(match, sort_keys=True),
            "min_rows": min_rows,
        }
        return self._store_evidence(
            f"Stored sample_rows evidence for {table!r}; {len(rows)} matching row(s).",
            ref,
            matched_rows=len(rows),
            preview_rows=rows[:3],
        )

    @vf.tool
    async def add_run_history_evidence(
        self,
        record_type: Annotated[
            str,
            Field(
                description="One of ``summary``, ``model``, ``test``, or ``warning``."
            ),
        ],
        model: Annotated[
            str, Field(description='Model name for ``record_type="model"``.')
        ] = "",
        name: Annotated[
            str, Field(description='Test name for ``record_type="test"``.')
        ] = "",
        status: Annotated[
            str,
            Field(
                description="Optional status filter, such as ``success`` or ``passed``."
            ),
        ] = "",
        contains: Annotated[
            str,
            Field(
                description="Optional snippet expected to appear in the matching record."
            ),
        ] = "",
    ) -> str:
        """Store one run-history citation for the final diagnosis."""
        rtype = record_type.strip().lower()
        if rtype not in _RECORD_TYPES:
            return f"Error: record_type must be one of {sorted(_RECORD_TYPES)!r}"
        status = status.strip().lower()
        contains = contains.strip()
        ref: dict[str, Any] = {"kind": "run_history", "record_type": rtype}
        if rtype in ("summary", "warning"):
            if not contains:
                return f"Error: {rtype} evidence requires contains"
            ref["contains"] = contains
        else:
            name_key = RECORD_NAME_KEY[rtype]
            target = (model if rtype == "model" else name).strip()
            if not target:
                return f"Error: {rtype} evidence requires {name_key}"
            if rtype == "model" and target not in self._models():
                return f"Error: unknown model {target!r}"
            ref[name_key] = target
            if status:
                ref["status"] = status
            if contains:
                ref["contains"] = contains

        entries = run_history_entries(rtype, self.spec["run_history"])
        entry = next((e for e in entries if entry_matches(e, ref)), None)
        if entry is None:
            if rtype == "summary":
                return f"Error: run_history.summary does not contain {contains!r}"
            if rtype == "warning":
                return f"Error: no run_history warning contains {contains!r}"
            filters = f"{name_key}={target!r}, status={status or '*'}"
            if contains:
                filters += f", contains={contains!r}"
            return f"Error: no run_history {rtype} result matches {filters}"
        matched_key = {"summary": "matched_summary", "warning": "matched_warning"}
        return self._store_evidence(
            f"Stored run_history evidence for record_type={rtype!r}.",
            ref,
            **{matched_key.get(rtype, "matched_record"): entry},
        )

    @vf.tool
    async def list_collected_evidence(self) -> str:
        """List all evidence refs currently stored for the rollout."""
        evidence = self.state.collected_evidence
        return json.dumps(
            {"status": "ok", "evidence_count": len(evidence), "evidence": evidence},
            indent=2,
            sort_keys=True,
        )

    @vf.tool
    async def submit_diagnosis(
        self,
        has_bug: Annotated[
            bool,
            Field(
                description="Whether the dbt project itself contains a defect requiring "
                "a code change."
            ),
        ],
        root_cause: Annotated[
            str, Field(description="Plain-language explanation of the primary cause.")
        ],
        buggy_models: Annotated[
            list[str],
            Field(
                description="Models that must change to fix a real bug. Must be ``[]`` "
                "when\n``has_bug`` is false (false alarm / semantics / BI-only cases)."
            ),
        ],
        fix: Annotated[
            str,
            Field(
                description="Plain-language remediation, or ``No fix needed — ...`` when "
                "there is no dbt bug.\nEvidence is collected beforehand with "
                "``add_file_evidence(...)``,\n``add_sample_rows_evidence(...)``, and "
                "``add_run_history_evidence(...)``."
            ),
        ],
    ) -> str:
        """Submit a structured diagnosis for evaluator-only scoring."""
        state = self.state
        if state.submitted_diagnosis is not None:
            return "Error: diagnosis already submitted"
        root_cause = root_cause.strip()
        fix = fix.strip()
        if not root_cause or not fix:
            return "Error: root_cause and fix must be non-empty strings"
        models = [model.strip() for model in buggy_models]
        for model in models:
            if not model:
                return "Error: buggy_models must contain non-empty strings"
            if model not in self._models():
                return f"Error: Unknown model in buggy_models: {model!r}"
        if not has_bug and models:
            return (
                "Error: When has_bug is false, buggy_models must be empty "
                "(no dbt defect to fix)."
            )
        if not state.collected_evidence:
            return (
                "Error: no evidence collected. Use add_file_evidence(...), "
                "add_sample_rows_evidence(...), or add_run_history_evidence(...) first."
            )
        state.submitted_diagnosis = {
            "has_bug": bool(has_bug),
            "root_cause": root_cause,
            "buggy_models": sorted(set(models)),
            "fix": fix,
            "evidence": [dict(ref) for ref in state.collected_evidence],
        }
        self._trace("submit_diagnosis", scenario_id=self.spec["scenario_id"])
        return json.dumps(
            {
                "status": "accepted",
                "message": "Diagnosis stored for evaluator-only scoring.",
            },
            indent=2,
        )


if __name__ == "__main__":
    DbtDebuggerToolset.run()
