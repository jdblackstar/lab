"""The experimental and control arms are matched on seed, role and physical seat."""

import numpy as np

from formats import compare


def test_costs_bounds_and_paired_omissions():
    data = np.empty((8, 2, 4), object)
    for i, agent, c in np.ndindex(data.shape):
        capped = i == 0 and agent == 1
        data[i, agent, c] = dict(
            score=int(not capped and (c >= 2 or agent == 0 and i == 7)),
            audit=int(not capped),
            a_attempts=50 if agent == 1 else 40,
            a_input=1000,
            a_output=20,
            a_target_menus=i + 1,
            a_menu_cancel=int(agent == 1),
            a_cast_cancel=1,
            a_longest_repeat=1,
        )
    out = compare(data)
    scores = out["estimates"]["score"]
    assert scores["change"] == 0.125
    np.testing.assert_allclose(scores["leave_one"], [0.5 / 7, 1 / 7])
    np.testing.assert_allclose(out["uncapped_bounds"], [0, 0.125])
    np.testing.assert_allclose(out["call_change_fraction"], -0.2)
    np.testing.assert_allclose(out["estimates"]["cancel_rate"]["change"], -8 / 36)
    pilot = compare(data[:1])
    assert pilot["estimates"]["finished"]["change"] == 1
    assert "bootstrap" not in pilot["estimates"]["score"]


def test_restart_bounds_vary_both_arms_once_and_remove_paired_seeds(tmp_path):
    from formats import restart_bounds

    data = np.empty((4, 2, 4), object)
    for i, j, k in np.ndindex(data.shape):
        data[i, j, k] = dict(seed=i, role=k, score=int(j == 0 and k == 0))
    phases = ["T", "B"]
    assert not restart_bounds(data, phases, tmp_path)
    (tmp_path / "T_interrupted.csv").write_text("seed,role\n0,0\n0,0\n2,2\n")
    (tmp_path / "B_interrupted.csv").write_text("seed,role\n0,0\n1,2\n")
    x = restart_bounds(data, phases, tmp_path)
    np.testing.assert_equal(x["selection"]["cells"], [1, 2])
    assert x["selection"]["dropped"] == 2 and x["selection"]["omit"] is None
    assert x["selection"]["low"] == -1 / 8 and x["selection"]["high"] == 2 / 8
    assert x["validation"]["high"] == 3 / 8 and x["validation"]["low"] == 2 / 8
    assert x["all"]["low"] == 1 / 16 and x["all"]["high"] == 5 / 16
    assert x["all"]["omit"] == x["all"]["retained"] == 0.25
