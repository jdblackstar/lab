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
