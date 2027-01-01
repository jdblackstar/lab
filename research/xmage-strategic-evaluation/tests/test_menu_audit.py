"""Link local prompt sizes to observed menus, including technical failures."""

from hashlib import sha256
import json

import pytest

from common import csv_rows, write_csv
import menu_audit as audit


def test_context_limits_have_only_phase_and_seat_and_no_response_cost(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(audit, "DATA", tmp_path)
    monkeypatch.setattr(audit, "PRIVATE", tmp_path)
    phase = "cal4"
    model = audit.PLANS[phase][0]
    top = tmp_path / phase
    path = top / "games" / "game"
    (path / "internal").mkdir(parents=True)
    (path / "internal/manifest.json").write_text(
        json.dumps(dict(seed=5001, starting_player="player_a", deck_a=["# Red spells"]))
    )
    prompts = []
    for i in (1, 2):
        body = f"0: allocation | case {i}\n1: cancel | other"
        messages = [
            dict(content="instructions"),
            dict(content="hidden" + audit.MARKER + body),
        ]
        prompts.append(dict(decision=i, player="player_a", messages=messages))
    (path / "model-prompts.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in prompts)
    )
    digest = sha256(
        json.dumps(prompts[0]["messages"], sort_keys=True).encode()
    ).hexdigest()
    receipt = json.dumps(dict(prompt_sha=digest, input=8192, choices=2)) + "\n"
    (top / "local-requests.jsonl").write_text(receipt)
    (top / (model + ".log")).write_text(
        "error: request (12000 tokens) exceeds the available context size (8192 tokens)\n"
    )
    cell = dict(seed=5001, role=2)
    write_csv(
        tmp_path / "prefix_audits.csv",
        [dict(phase=phase, kind="interrupted", actions=1, unanswered=1, **cell)],
    )
    write_csv(
        tmp_path / "cal4_interrupted.csv",
        [dict(**cell, attempts=1, input=8192, unmatched=1)],
    )
    write_csv(
        tmp_path / "cal4.csv",
        [dict(**cell, a_attempts=0, a_input=0, b_attempts="", b_input="", forfeit=0)],
    )
    sizes, tail, over = audit.extract([phase])
    assert sizes == [
        dict(
            phase=phase,
            reply=1,
            input=8192,
            allocation_replies=1,
            large=1,
            cap=0,
            interrupted=1,
        )
    ]
    assert over == [dict(phase=phase, seat=0, request=12000, limit=8192)]
    assert len(tail) == 2 and tail[0]["allocations"] == 1
    assert tail[1]["input"] == "" and tail[1]["decision"] == 2
    audit.verify(sizes, tail, over, [phase])
    for changed, wrong in [
        (tail, [dict(over[0], seat=1)]),
        (tail, over * 2),
        (tail, [dict(over[0], limit=16384)]),
        (tail[:1], over),
        ([tail[0], dict(tail[1], decision=3)], over),
        ([dict(tail[0], input=8191), tail[1]], over),
    ]:
        with pytest.raises(AssertionError):
            audit.verify(sizes, changed, wrong, [phase])
    audit.write_optional(tmp_path / "tail.csv", tail, audit.TAIL_FIELDS)
    assert "hidden" not in (tmp_path / "tail.csv").read_text()
    audit.verify(sizes, csv_rows(tmp_path / "tail.csv"), over, [phase])
    audit.write_optional(tmp_path / "limits.csv", [], audit.LIMIT_FIELDS)
    assert csv_rows(tmp_path / "limits.csv") == []
    (top / "local-requests.jsonl").write_text(2 * receipt)
    with pytest.raises(AssertionError):
        audit.extract([phase])


def test_allocation_format_round_trip_preserves_duplicates_and_indices():
    from allocation_size import factor, expand

    body = "\n".join(
        f"  {i}: allocation | Foo: 3/3: {a}; Foo: 3/3: {b} [value={a} {b}]"
        for i, (a, b) in enumerate(((2, 1), (3, 0), (0, 3)))
    )
    short = factor(body)
    assert short.count("Foo") == 2 and expand(short) == body
    for changed in (
        body.replace("value=2 1", "value=1 2"),
        body.replace("3/3", "3/4", 1),
        body.replace("2: allocation", "3: allocation"),
        body.replace("allocation", "other", 1),
        body + "\n  3: cancel | cancel",
    ):
        with pytest.raises((AssertionError, ValueError)):
            factor(changed)


def test_retokenization_matches_all_demands_and_earlier_slot():
    from allocation_size import FILE, verify

    rows = csv_rows(FILE)
    verify(rows)
    assert len(rows) == 8
    assert all(
        0 < int(r["reduced"]) + 96 <= int(r["limit"]) < int(r["request"]) for r in rows
    )
    assert [sum(int(r[k]) for r in rows) for k in ("request", "reduced")] == [
        230651,
        53772,
    ]
    m = max(rows, key=lambda r: int(r["request"]))
    assert [int(m[k]) for k in ("seed", "decision", "request", "reduced")] == [
        12016,
        771,
        62388,
        10710,
    ]
    for patch in (dict(fits="0"), dict(request="11005"), dict(control_decision="0")):
        with pytest.raises(AssertionError):
            verify([dict(rows[0], **patch), *rows[1:]])
