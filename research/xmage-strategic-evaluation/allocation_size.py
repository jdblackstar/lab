"""Offline, tokenization only. Measure repeated allocation label costs."""

from collections import Counter
from functools import cache
from hashlib import file_digest, sha256
import json
import subprocess

from common import DATA, csv_rows, write_csv
from local_models import (
    BIN,
    CUDA,
    KEEP,
    LLAMA,
    MARKER,
    PLANS,
    PRIVATE,
    Q1,
    Q4,
    TARGET,
    WEIGHTS,
    segments,
)
from menu_audit import menu
from trace_data import SEATS, manifest_role

FILE = DATA / "allocation_sizes.csv"


def factor(body):
    """Encode the repeated column names once. Fail closed on any loss."""
    header = None
    rows = []
    for i, line in enumerate(body.splitlines()):
        fields, raw = line.removeprefix(f"  {i}: allocation | ").rsplit(" [value=", 1)
        names, values = zip(
            *(x.rsplit(": ", 1) for x in fields.split("; ")), strict=True
        )
        if header is None:
            header = names
        assert names == header and all(x.isdigit() for x in values)
        assert raw == " ".join(values) + "]"
        rows.append(f"{i}: {' '.join(values)}")
    short = "allocation columns in order: " + "; ".join(header) + "\n" + "\n".join(rows)
    assert expand(short) == body
    return short


def expand(short):
    line, *rows = short.splitlines()
    cols = line.removeprefix("allocation columns in order: ").split("; ")
    result = []
    for row in rows:
        index, values = row.split(": ")
        terms = [f"{a}: {b}" for a, b in zip(cols, values.split(), strict=True)]
        result.append(f"  {index}: allocation | {'; '.join(terms)} [value={values}]")
    return "\n".join(result)


@cache
def weights(name):
    model = BIN / (name + ".gguf")
    with model.open("rb") as f:
        assert file_digest(f, "sha256").hexdigest() == WEIGHTS[name]
    return model


def count(model, messages):
    # Specialization of the embedded templates to two messages and no thinking.
    assert [m["role"] for m in messages] == ["system", "user"] and model in (Q1, Q4)
    text = "".join(
        f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages
    )
    text += "<|im_start|>assistant\n" + (
        "<think>\n\n</think>\n\n" if model == Q1 else ""
    )
    proc = subprocess.run(
        [
            str(LLAMA / "llama-tokenize"),
            "--offline",
            "--stdin",
            "--ids",
            "-m",
            str(weights(model)),
        ],
        input=text.encode(),
        capture_output=True,
        check=True,
        env=dict(
            PATH="/usr/bin:/bin",
            HOME=str(PRIVATE),
            LD_LIBRARY_PATH=f"{LLAMA}:{CUDA}",
            CUDA_VISIBLE_DEVICES="",
        ),
    )
    return len(json.loads(proc.stdout))


def key(r):
    return (r["phase"], *(int(r[k]) for k in ("seed", "role", "decision", "seat")))


def cases():
    rows = csv_rows(DATA / "menu_tail.csv")
    return {
        key(r): r for r in rows if r["kind"] == "interrupted" and int(r["allocations"])
    }


def extract():
    import rival

    rival.register()
    errors = csv_rows(DATA / "context_limits.csv")
    for cell, r in cases().items():
        phase, seed, role, decision, seat = cell
        model = PLANS[phase][seat]
        model = {KEEP: Q1, TARGET: Q4}.get(model, model)
        (root,) = [
            PRIVATE / k for k, p in segments(phase) if p[2] <= seed < p[2] + p[3]
        ]
        receipts = {}
        with (root / "local-requests.jsonl").open() as f:
            for x in map(json.loads, f):
                receipts[x["prompt_sha"]] = x["input"]
        checks = []
        for path in (root / "games").glob("*/model-prompts.jsonl"):
            m = json.loads((path.parent / "internal/manifest.json").read_text())
            if m["seed"] != seed or manifest_role(m) != role:
                continue
            with path.open() as f:
                rows = [x for x in map(json.loads, f) if x["player"] == SEATS[seat]]

            def size(x):
                h = sha256(
                    json.dumps(x["messages"], sort_keys=True).encode()
                ).hexdigest()
                return receipts.get(h)

            if rows and rows[-1]["decision"] == decision and size(rows[-1]) is None:
                earlier, last = rows[-2:]
                assert all(int(r[k]) == v for k, v in menu(last).items())
                checks.append(
                    (
                        earlier["decision"],
                        size(earlier),
                        earlier["messages"],
                        last["messages"],
                    )
                )
        ((check_id, receipt, example, messages),) = checks
        assert count(model, example) == receipt
        request = count(model, messages)
        (limit,) = [
            int(x["limit"])
            for x in errors
            if (x["phase"], int(x["seat"]), int(x["request"])) == (phase, seat, request)
        ]
        prefix, body = messages[1]["content"].rsplit(MARKER, 1)
        short = factor(body)
        reduced = count(
            model, [messages[0], dict(messages[1], content=prefix + MARKER + short)]
        )
        yield dict(
            phase=phase,
            seed=seed,
            role=role,
            decision=decision,
            seat=seat,
            control_decision=check_id,
            control_tokens=receipt,
            request=request,
            limit=limit,
            reduced=reduced,
            fits=int(reduced + 96 <= limit),
        )


def verify(rows):
    tail = cases()
    assert len(rows) == len(tail) and {key(r) for r in rows} == tail.keys()
    fields = ("phase", "seat", "request", "limit")

    def ids(items):
        return Counter(tuple(str(r[k]) for k in fields) for r in items)

    assert ids(rows) == ids(csv_rows(DATA / "context_limits.csv"))
    for r in rows:
        assert 0 < int(r["control_decision"]) < int(r["decision"])
        assert 0 < int(r["control_tokens"]) <= int(r["limit"])
        assert int(r["reduced"]) > 0
        assert int(r["fits"]) == int(int(r["reduced"]) + 96 <= int(r["limit"]))


if __name__ == "__main__":
    results = list(extract())
    verify(results)
    write_csv(FILE, results)
