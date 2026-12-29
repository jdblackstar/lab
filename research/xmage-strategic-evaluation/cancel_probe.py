"""Counterfactual choices on a fixed menu. All prompt content stays private."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import random

from local_models import MARKER, PRIVATE, Q4, STUDY
from probe import dispatch, sample_reply

CASES = PRIVATE / "cancel-menus.jsonl"
SAMPLE = STUDY / "data/cancel_cases.csv"
REPLIES = STUDY / "data/cancel_probe.csv"
DESIGN = list(product(("index", "label"), (0, 1)))


def render(messages, first):
    system, user = messages
    assert system["role"] == "system" and user["role"] == "user"
    head, menu = user["content"].rsplit(MARKER, 1)
    rows = menu.splitlines()
    assert len(rows) >= 2
    assert all(line.startswith(f"  {i}: target |") for i, line in enumerate(rows[:-1]))
    assert rows[-1].startswith(f"  {len(rows) - 1}: cancel |")
    if not first:
        return messages
    rows[0], rows[-1] = (
        "  0:" + rows[-1].split(":", 1)[1],
        f"  {len(rows) - 1}:" + rows[0].split(":", 1)[1],
    )
    return [system, dict(user, content=head + MARKER + "\n".join(rows))]


def find_case(folder, sent):
    last_cast = None
    with (
        (folder / "model-prompts.jsonl").open() as inp,
        (folder / "internal/decisions.jsonl").open() as log,
    ):
        prompts = {q["decision"]: q for q in map(json.loads, inp)}
        for r in map(json.loads, log):
            d = r["decision"]
            if d not in prompts:
                continue
            obs = r["observation"]
            assert obs["player"] == prompts[d]["player"] == "player_a"
            turn = obs["view"]["turn"]
            kinds = [a["kind"] for a in obs["actions"]]
            if (
                last_cast == turn
                and len(kinds) > 1
                and kinds == ["target"] * (len(kinds) - 1) + ["cancel"]
            ):
                messages = prompts[d]["messages"]
                digest = sha256(
                    json.dumps(messages, sort_keys=True).encode()
                ).hexdigest()
                assert digest in sent and sent[digest] == r["selected"]["index"]
                assert render(messages, 0) == messages
                assert render(messages, 1) != messages
                return messages, dict(
                    decision=d,
                    choices=len(kinds),
                    observed_cancel=int(r["selected"]["kind"] == "cancel"),
                )
            last_cast = turn if r["selected"]["kind"] == "cast" else None
    return None, dict(decision="", choices="", observed_cancel="")


def extract():
    from common import csv_rows, write_csv

    top = PRIVATE / "cal4"
    eligible, rows = [], []
    with (top / "local-requests.jsonl").open() as stream:
        sent = {r["prompt_sha"]: r["index"] for r in map(json.loads, stream)}
    games = {
        (int(r["seed"]), int(r["role"])): r for r in csv_rows(STUDY / "data/cal4.csv")
    }
    for folder in (top / "games").iterdir():
        m = json.loads((folder / "internal/manifest.json").read_text())
        seed = m["seed"]
        role = 2 * int(m["deck_a"][0].startswith("# Red")) + int(
            m["starting_player"] == "player_b"
        )
        audited = int(games.pop((seed, role))["audit"])
        messages, extra = (
            find_case(folder, sent)
            if audited
            else (None, dict(decision="", choices="", observed_cancel=""))
        )
        row = dict(
            seed=seed,
            role=role,
            audited=audited,
            eligible=int(messages is not None),
            **extra,
        )
        rows.append(row)
        if messages:
            eligible.append(dict(row, messages=messages))
    assert not games and len(rows) == 256

    def key(r):
        return r["seed"], r["role"]

    with CASES.open("w") as stream:
        CASES.chmod(0o600)
        for r in sorted(eligible, key=key):
            stream.write(json.dumps(r) + "\n")
    write_csv(SAMPLE, sorted(rows, key=key))
    print(
        "eligible",
        len(eligible),
        "blocks",
        len({r["seed"] for r in eligible}),
        "choices",
        Counter(r["choices"] for r in eligible),
    )


def schedule():
    rng = random.Random(20261229 + 565)
    tasks = []
    with CASES.open() as stream:
        for case in map(json.loads, stream):
            sample = rng.randrange(2**31)
            for mode, first in DESIGN:
                tasks.append((case, sample, mode, first))
    rng.shuffle(tasks)
    return tasks


def respond(client, url, name, task):
    case, sample, mode, first = task
    messages = render(case["messages"], first)
    out = sample_reply(client, url, name, messages, mode, sample)
    k = case["choices"]
    assert len(messages[1]["content"].rsplit(MARKER, 1)[1].splitlines()) == k
    return dict(
        seed=case["seed"], role=case["role"], choices=k, mode=mode, first=first, **out
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("extract", "run"))
    if parser.parse_args().action == "extract":
        extract()
    else:
        dispatch(Q4, REPLIES, schedule(), respond)
