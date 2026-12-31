"""Paired, randomized decoding experiment on natural two-action decision points."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import csv
from hashlib import sha256
import itertools
import json
import random
import secrets

from local_models import ANSWER, MARKER, PRIVATE, Q1, Q4, STUDY, engine, grammar

SOURCE = PRIVATE / "probe-sources"
DESIGN = list(itertools.product("01N", [0, 1], [0, 1], ["index"])) + [
    ("0", i, i, "label") for i in range(2)
]


def render(ex, example, assigned, line):
    """'assigned' and 'line' describe the non-pass action. 0 is first."""
    template = '<answer>{"action": 0}</answer>'
    assert ex["system"].count(template) == 1
    system = ex["system"].replace(template, template.replace("0", example))
    prefix, offered = ex["text"].rsplit(MARKER, 1)
    a, b = offered.splitlines()
    assert not a.startswith("  0: pass") and b.startswith("  1: pass")
    shown = [
        a.replace("  0:", f"  {assigned}:", 1),
        b.replace("  1:", f"  {1 - assigned}:", 1),
    ]
    if line:
        shown.reverse()
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": prefix + MARKER + "\n".join(shown)},
    ]


def schedule():
    tasks = []
    rng = random.Random(20170222)
    for seed in range(7001, 7065):
        cases = json.loads((SOURCE / f"{seed}.json").read_text())
        for category, ex in sorted(cases.items()):
            assert (
                sha256((ex["system"] + "\n" + ex["text"]).encode()).hexdigest()
                == ex["digest"]
            )
            sample = rng.randrange(2**31)
            for treatment in DESIGN:
                tasks.append((seed, category, ex, sample, treatment))
    rng.shuffle(tasks)
    return tasks


def sample_reply(client, url, name, messages, mode, sample, *, reply_cap=None):
    gr, k = grammar(messages[1]["content"], mode)
    if reply_cap is None:
        reply_cap = 32 if mode == "index" else 96
    response = client.post(
        url,
        json=dict(
            model=name,
            messages=messages,
            stream=False,
            temperature=0.7,
            top_p=0.8,
            top_k=20,
            min_p=0.0,
            seed=sample,
            max_tokens=reply_cap,
            grammar=gr,
            chat_template_kwargs={"enable_thinking": False},
        ),
    )
    response.raise_for_status()
    data = response.json()
    answer = data["choices"][0]["message"]["content"]
    match = ANSWER.search(answer or "")
    return dict(
        rng=sample,
        index=int(match[1]) if match and int(match[1]) < k else "",
        input=data["usage"]["prompt_tokens"],
        output=data["usage"]["completion_tokens"],
        finish=data["choices"][0]["finish_reason"],
    )


def respond(client, url, name, task):
    seed, category, ex, sample, (example, assigned, line, mode) = task
    messages = render(ex, example, assigned, line)
    return dict(
        model="Q4" if name == Q4 else "Q1",
        seed=seed,
        category=category,
        kind=ex["kind"],
        mode=mode,
        example=example,
        assigned=assigned,
        line=line,
        **sample_reply(client, url, name, messages, mode, sample),
    )


def dispatch(name, path, tasks, handler):
    import httpx

    if path.exists():
        raise FileExistsError(path)
    work = PRIVATE / path.stem
    work.mkdir(exist_ok=True, mode=0o700)
    token = secrets.token_hex(32)
    tokenfile = work / ".loopback"
    tokenfile.write_text(token + "\n")
    tokenfile.chmod(0o600)
    with ExitStack() as stack:
        stack.callback(tokenfile.unlink, missing_ok=True)
        client = stack.enter_context(
            httpx.Client(
                timeout=120,
                trust_env=False,
                follow_redirects=False,
                headers={"Authorization": "Bearer " + token},
            )
        )
        url = stack.enter_context(engine(name, tokenfile, work, client))
        pool = stack.enter_context(ThreadPoolExecutor(2))
        with path.open("x") as f:
            for i, row in enumerate(
                pool.map(lambda x: handler(client, url, name, x), tasks)
            ):
                if i == 0:
                    writer = csv.DictWriter(
                        f, fieldnames=list(row), lineterminator="\n"
                    )
                    writer.writeheader()
                writer.writerow(row)
                if (i + 1) % 100 == 0 or i + 1 == len(tasks):
                    f.flush()
                    print(name, i + 1, len(tasks), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "model", choices=["Q4", "Q1", "both"], default="both", nargs="?"
    )
    model = parser.parse_args().model
    for key, name in [("Q4", Q4), ("Q1", Q1)]:
        if model in [key, "both"]:
            path = STUDY / "data" / ("probe4.csv" if name == Q4 else "probe1.csv")
            dispatch(name, path, schedule(), respond)
