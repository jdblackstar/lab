"""Optional local archive verification. Only aggregates leave the private directory."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import sys
import subprocess
from pathlib import Path

import numpy as np

from common import ENV, OUT, ROOT, losses, write_json
from historical import MODELS, load

sys.path.insert(0, str(ENV))
from xmage_poc import render, verify  # noqa: E402
from xmage_poc.transport import advance_action  # noqa: E402


def read(path):
    return json.loads(path.read_text())


def lines(path):
    with path.open() as f:
        yield from map(json.loads, f)


def case(data):
    return (
        int(data["seed"]),
        {"deck_a": "white", "deck_b": "red"}[data["pilot_deck"]],
        data["pilot_play_order"],
    )


def claimed(checkout, published, path):
    derived = {}
    for r in lines(checkout / "published/games.jsonl"):
        m = r["match"]
        tag, model, s, d, o = m["id"].split(":")
        assert (
            tag == "published"
            and m["finished"]
            and m["bots"]["player_b"] == "scripted_v1"
        )
        derived[model, int(s), d, o] = int(m["winner"] == "player_a")
    assert published == derived
    summary = {}
    for model, short in zip(MODELS[2:], ["haiku55", "sonnet55"], strict=True):
        rr = read(path / (short + "-100-summary.json"))["rows"]
        rows = [r for r in load()[0] if r["model"] == model]
        seen = set()
        for r in rr:
            key = case(
                dict(seed=r["seed"], pilot_deck=r["deck"], pilot_play_order=r["order"])
            )
            assert published[(model, *key)] == r["win"]
            assert key not in seen
            seen.add(key)
            old = next(
                m
                for m in rows
                if (int(m["seed"]), m["pilot_deck"], m["pilot_play_order"]) == key
            )
            for left, right in (
                ("attempts", "model_calls"),
                ("invalid", "invalid_replies"),
                ("unparseable", "unparseable_replies"),
                ("fallback", "fallbacks"),
                ("auto_priority", "auto_passed_priority"),
                ("auto_forced", "auto_forced"),
                ("input_tokens", "input_tokens"),
                ("output_tokens", "output_tokens"),
            ):
                assert int(old[right]) == r[left]
        assert len(seen) == 100
        summary[short] = dict(
            matched=len(seen),
            valid=sum(
                bool(
                    r["ok"]
                    and r["finished"]
                    and r["audit"]
                    and not (
                        r["num_errors"]
                        or r["errors"]
                        or r["index_truncated"]
                        or r["timeout"]
                    )
                )
                for r in rr
            ),
        )
    return dict(derived_matched=len(derived), summary=summary)


def batch_accounting(path):
    """Historical proxy receipts vs final games. No billing API or credentials."""
    from historical import PRICES

    requests = list(lines(path / "requests.jsonl"))
    batches = list(lines(path / "batches.jsonl"))
    assert len({r["id"] for r in requests}) == len(requests)
    summary = {}
    for name, (pin, pout) in zip(MODELS[2:], PRICES[2:], strict=True):
        calls = [r for r in requests if r["model"] == name]
        group = [b for b in batches if b["model"] == name]
        valid = [b for b in group if "counts" in b]
        assert Counter(r["batch"] for r in calls) == {
            b["batch"]: b["counts"]["succeeded"] for b in valid
        }
        assert all(r["stop_reason"] == "end_turn" for r in calls)
        usage = [r["usage"] for r in calls]
        assert all(
            not u["cache_creation_input_tokens"] and not u["cache_read_input_tokens"]
            for u in usage
        )
        rows = [r for r in load()[0] if r["model"] == name]

        def cost(data):
            return (
                sum(
                    int(r["input_tokens"]) * pin + int(r["output_tokens"]) * pout
                    for r in data
                )
                / 2e6
            )

        assert abs(cost(usage) - sum(r["cost"] for r in calls)) < 1e-8
        assert abs(cost(usage) - sum(b["cost"] for b in valid)) < 1e-8
        summary[name] = dict(
            recorded_receipts=len(calls),
            recorded_input=sum(r["input_tokens"] for r in usage),
            recorded_output=sum(r["output_tokens"] for r in usage),
            finished_run_calls=sum(int(r["model_calls"]) for r in rows),
            max_generated_tokens=max(r["output_tokens"] for r in usage),
            completed_batches=len(valid),
            unresolved_batches=len(group) - len(valid),
            unreceipted=sum(b["n"] for b in group if "counts" not in b),
            recorded_usd=cost(usage),
            completed_usd=cost(rows),
            extra_usd=cost(usage) - cost(rows),
        )
    return summary


def iid_sum(hist):
    """Empirical bootstrap law of a sum of complete eight-game seed blocks."""
    n = int(sum(hist))
    freq = np.asarray(hist) / n
    mass = np.array([1.0])
    for _ in range(n):
        mass = np.convolve(mass, freq)
    return np.arange(len(mass)), mass


def discrete_ci(support, mass):
    values, weights = np.ravel(support), np.ravel(mass)
    assert (
        len(values) == len(weights)
        and min(weights) >= 0
        and abs(weights.sum() - 1) < 1e-9
    )
    ix = np.argsort(values)
    return values[ix[np.searchsorted(np.cumsum(weights[ix]), [0.025, 0.975])]]


def baselines(root):
    source = root / "baselines"
    info = {}
    for name, start, n in [
        ("random-vs-scripted-200", 7, 25),
        ("random-vs-scripted-800-s32", 32, 100),
    ]:
        obs = {}
        for r in lines(source / name / "games.jsonl"):
            m = r["match"]
            assert (
                r["recording_audit"]["privacy_passed"]
                and r["game_result"]["ended"]
                and m["finished"]
            )
            assert m["bots"][r["pilot_seat"]] == "random" and set(
                m["bots"].values()
            ) == {"scripted_v1", "random"}
            assert (m["winner"] == r["pilot_seat"]) == r["won"]
            assert (m["winner"] is None) == (not r["won"] and not r["lost"])
            key = (*case(r), r["pilot_seat"])
            assert key not in obs
            obs[key] = 1.0 - r["won"] - 0.5 * (m["winner"] is None)
        blocks = np.array(
            [
                [
                    [
                        [obs[s, d, o, seat] for seat in ("player_a", "player_b")]
                        for o in ("play", "draw")
                    ]
                    for d in ("white", "red")
                ]
                for s in range(start, start + n)
            ]
        )
        assert blocks.size == len(obs)
        assert np.isin(blocks, [0, 1]).all()
        hist = np.bincount(blocks.sum((1, 2, 3)).astype(int), minlength=9)
        points, mass = iid_sum(hist)
        answer = dict(
            games=len(obs),
            script_wins=(blocks == 1).sum(),
            draws=(blocks == 0.5).sum(),
            script_score=blocks.mean(),
            block_win_histogram=hist,
            interval=discrete_ci(points / (n * 8), mass),
            script_as_a_b=blocks.mean((0, 1, 2))[::-1],
            script_white_red=blocks.mean((0, 2, 3))[::-1],
            script_play_draw=blocks.mean((0, 1, 3))[::-1],
        )
        if n == 25:
            p = (blocks.sum() + 0.5) / (len(obs) + 1)
            forecast, weights = (points + 0.5) / 201, mass
        else:
            answer["forecasts"] = [
                dict(p=v, brier=b.mean(), log=logscore.mean())
                for v in (0.9, p, 0.5)
                for b, logscore in [losses(blocks, v)]
            ]
            answer["gap95"] = discrete_ci(
                points[:, None] / 800 - forecast[None, :], np.outer(mass, weights)
            )
        info[name] = answer
    return info


def medium_choices(folder):
    """Decisions reached by a model, once per decision even after a retry."""
    requested = {
        q["decision"]
        for q in lines(folder / "model-prompts.jsonl")
        if q["player"] == "player_a"
    }
    ct = Counter()
    for d in lines(folder / "internal/decisions.jsonl"):
        if d["decision"] not in requested:
            continue
        requested.remove(d["decision"])
        obs, action = d["observation"], d["selected"]
        assert obs["player"] == "player_a" and len(obs["actions"]) > 1
        kinds = {r["kind"] for r in obs["actions"]}
        ct["decisions"] += 1
        ct["index_zero"] += action["index"] == 0
        ct["matches_current_script"] += action["index"] == advance_action(obs)
        if (obs.get("message") or "").startswith("Mulligan"):
            ct["mulligan_queries"] += 1
            ct["mulligans"] += action["kind"] == "yes"
        if "pass" in kinds and kinds.intersection({"cast", "land"}):
            ct["develop_offered"] += 1
            ct["develop_pass"] += action["kind"] == "pass"
        if kinds.intersection({"remove_attacker", "remove_blocker"}):
            ct["undo_offered"] += 1
            ct["undo"] += action["kind"].startswith("remove_")
    assert not requested
    return ct


def medium(root, published):
    reports = {}
    for model in MODELS[2:]:
        name = "pilot-medium-" + model.removeprefix("claude-")
        p = root / "evals" / name / "monitors/file"
        plan = read(p / "plan.json")
        index = list(lines(p / "traces/stream.index.jsonl"))
        assert sum(sum(g.values()) for g in plan.values()) == len(index) == 16
        traces = {
            e["id"]: e
            for file in sorted((p / "traces/stream").glob("*.jsonl.zst"))
            for e in map(
                json.loads, subprocess.check_output(["zstd", "-dc", file]).splitlines()
            )
        }
        assert len(traces) == 16 and set(traces) == {i["id"] for i in index}
        games = root / "games" / name
        dirs = {
            case(read(d / "model-controller.json")): d
            for d in games.iterdir()
            if d.is_dir()
        }
        assert len(dirs) == 16
        original, restored, old = {}, {}, {}
        stats = Counter()
        decisions = Counter()
        for i in index:
            e = traces[i["id"]]
            (t,) = e["traces"]
            assert t["agent"]["config"]["model"] == model
            assert t["agent"]["config"]["sampling"]["reasoning_effort"] == "medium"
            key = case(t["task"]["data"])
            folder = dirs[key]
            old[key] = published[(model, *key)]
            r = read(folder / "internal/result.json")
            assert key not in restored
            assert (
                read(folder / "runtime-build.json")["jar_sha256"]
                == read(ENV / "xmage_poc/runtime/release.json")["sha256"][
                    "xmage-poc.jar"
                ]
            )
            if i["ok"] and i["num_errors"] == 0:
                assert (
                    e["ok"]
                    and not e["errors"]
                    and not t["errors"]
                    and t["info"]["recording_audit"]["privacy_passed"]
                )
                original[key] = int(t["info"]["match"]["winner"] == "player_a")
            else:
                assert any(
                    "Invalid model history reply" in err["message"]
                    for err in t["errors"]
                )
                stats["original_audit_errors"] += 1
            # Restore exactly the historical system string. Use the checkout's
            # newer verifier that allows null assistant content as well as text.
            passed = verify.verify(folder)
            assert passed["privacy_passed"] and passed["model_prompt_privacy_passed"]
            decisions.update(medium_choices(folder))
            restored[key] = int(
                next(x for x in r["players"] if x["name"] == "player_a")["won"]
            )
            assert restored[key] == original.get(key, restored[key])
            stats["null_history_games"] += any(
                m["role"] == "assistant" and m["content"] is None
                for prompt in lines(folder / "model-prompts.jsonl")
                for m in prompt["messages"]
            )
        assert set(restored) == set(dirs)
        p0 = 0.9 if "haiku" in model else 0.96
        p1 = (
            0.5
            + sum(r for (m, s, _, _), r in published.items() if m == model and s >= 11)
        ) / 85
        y = np.array(list(restored.values()))
        stats.update(
            dict(
                valid=len(original),
                wins=sum(original.values()),
                reaudited=len(restored),
                reaudited_wins=sum(restored.values()),
                old_wins=sum(old.values()),
                gained=sum(old[k] < v for k, v in restored.items()),
                lost=sum(old[k] > v for k, v in restored.items()),
            )
        )
        reports[model] = {
            **stats,
            "decisions_after_reaudit": dict(decisions),
            "planned_bounds": [
                sum(original.values()) / 16,
                (16 - len(original) + sum(original.values())) / 16,
            ],
            "reaudit_forecasts": [
                dict(p=v, brier=b.mean(), log=logscore.mean())
                for v in (p0, p1, 0.5)
                for b, logscore in [losses(y, v)]
            ],
        }
    return reports


def historical_prompt():
    # Check history without executing historical code or changing production files.
    import ast

    raw = subprocess.check_output(
        [
            "git",
            "show",
            "d6c0b9bc12b6f640c0f553e3b57a96786ff8a00a:environments/xmage_poc/xmage_poc/render.py",
        ],
        cwd=ROOT,
    )
    return next(
        ast.literal_eval(node.value)
        for node in ast.parse(raw).body
        if isinstance(node, ast.Assign)
        and getattr(node.targets[0], "id", None) == "SYSTEM"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--private", type=Path, default=ROOT.parent / "lab-xmage-runs/private"
    )
    parser.add_argument(
        "--summaries", type=Path, default=ROOT.parent / "xmage-55-results"
    )
    args = parser.parse_args()
    published = {
        (r["model"], int(r["seed"]), r["pilot_deck"], r["pilot_play_order"]): int(
            r["result"] == "win"
        )
        for r in load()[0]
    }
    current = render.SYSTEM
    try:
        render.SYSTEM = historical_prompt()
        write_json(
            OUT / "archives.json",
            dict(
                claimed=claimed(args.private, published, args.summaries),
                historical_proxy=batch_accounting(args.summaries),
                baselines=baselines(args.private),
                medium=medium(args.private, published),
            ),
        )
    finally:
        render.SYSTEM = current


if __name__ == "__main__":
    main()
