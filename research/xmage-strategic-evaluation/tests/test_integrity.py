import pytest

from integrity import totals, model_game


def test_known_pilots_and_control():
    assert totals("mirror")["audited"] == 256
    s = totals("smoke4")
    assert s["attempts"] == 617 and s["max_input_tokens"] == s["forfeits"] == 3
    assert totals("commit4")["audited"] == 4


def test_distinguish_forfeit_and_environment_reward():
    fields = dict(
        a_stop="user_closed",
        b_stop="max_input_tokens",
        a_reward=0,
        b_reward=0,
        audit=0,
        forfeit=1,
        score=1,
    )
    for seat in "ab":
        fields.update(
            {seat + "_attempts": 22, seat + "_fallback": 0, seat + "_invalid": 0}
        )
    assert model_game(fields) == ["b"]
    for patch in (
        dict(a_reward=1),
        dict(score=0),
        dict(a_stop="max_turns"),
        dict(b_stop="timeout"),
    ):
        with pytest.raises(AssertionError):
            model_game(fields | patch)
    finished = fields | dict(b_stop="user_closed", forfeit=0, audit=1, a_reward=1)
    assert not model_game(finished)
    assert not model_game(finished | dict(score=0.5, a_reward=0))


def test_interrupted_receipts_counted_separately(tmp_path):
    from integrity import usage

    for phase in [
        "probe1",
        "probe4",
        "cancel_probe",
        "context_probe",
        "keep1",
        "keep4",
    ]:
        (tmp_path / f"{phase}.csv").write_text("input,output\n12,2\n")
    (tmp_path / "cal1_interrupted.csv").write_text(
        "seed,role,attempts,input,output,unmatched\n5049,3,61,96557,1193,1\n"
    )
    (tmp_path / "cal1.csv").write_text("seed,role\n5049,3\n")
    data = [dict(attempts=52, input=12000, output=700, unsent=0)]
    rated, failed, *probes = usage(data, tmp_path)
    assert rated["replies"] == 52 and rated["prompts_without_reply"] == 0
    assert failed["replies"] == 61 and failed["prompts_without_reply"] == 1
    assert sum(v["replies"] for v in probes) == 6
    (tmp_path / "cal1.csv").write_text("seed,role\n5049,2\n")
    with pytest.raises(AssertionError):
        usage(data, tmp_path)


def test_prefix_audit_includes_unanswered_prompts_and_technical_restart():
    from common import DATA, csv_rows
    from prefix_audit import reconcile

    phases = ["cal1", "cal4", "smoke4", "smoke1", "label4", "label1"]
    rows = [r for r in csv_rows(DATA / "prefix_audits.csv") if r["phase"] in phases]
    assert len(rows) == 26 and sum(r["kind"] == "interrupted" for r in rows) == 1
    reconcile(rows, phases)
    for altered in [
        rows[1:],
        rows + [rows[0]],
        [dict(rows[0], prompts=23), *rows[1:]],
        [dict(rows[0], unanswered=0), *rows[1:]],
    ]:
        with pytest.raises(AssertionError):
            reconcile(altered, phases)


def test_script_interruption_has_an_unfinished_menu_and_no_missing_model_reply():
    import json
    from common import DATA, csv_rows
    from prefix_audit import reconcile

    rows = [r for r in csv_rows(DATA / "prefix_audits.csv") if r["phase"] == "calk"]
    reconcile(rows, ["calk"])
    (loop,) = [r for r in rows if r["kind"] == "script_loop"]
    spec = json.loads((DATA / "script_loop.json").read_text())
    assert int(loop["prompts"]) == 44 and int(loop["unanswered"]) == 0
    assert (
        int(loop["actions"]) == len(spec["indices"]) + 2 * spec["script_pairs"] == 33245
    )
    assert spec["partial_script_bytes"] == 40960
    for patch in (
        dict(unanswered=1),
        dict(prompts=45),
        dict(actions=33243, states=33245),
        dict(kind="interrupted"),
    ):
        with pytest.raises(AssertionError):
            reconcile([r if r != loop else {**r, **patch} for r in rows], ["calk"])
