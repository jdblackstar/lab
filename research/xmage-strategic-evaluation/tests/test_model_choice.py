import numpy as np
from model_choice import select, analyze


def test_tie_and_heldout_choice():
    y = np.zeros((32, 2, 4))
    spec = select(y)
    assert spec["selected"] == "Q1"
    y[12, 1, 0] = 1
    decision = select(y)
    assert decision["selected"] == "Q1K" and decision["leave_one_changes"] == 1
    rng = np.random.default_rng(896)
    a = rng.binomial(1, np.array([0.2, 0.8])[None, :, None], (32, 2, 4))
    # In the stored outcome, each peer occupies A and scores more against K.
    test = rng.binomial(1, np.array([0.3, 0.7])[None, None, :, None], (64, 2, 2, 4))
    flags = (rng.random(test.shape) < 0.01).astype(int)

    def results(rule):
        return analyze(rule, a, np.zeros_like(a), test, flags)

    check = results(decision)
    effect = check["option"]["reference"]
    assert effect["adverse"][0] <= effect["change"] <= effect["adverse"][1]
    assert effect["change"] < -0.2 and check["holm"][1] < 0.05
    no = results(spec)
    assert no["p"] is None and np.all(no["realized_change"] == 0)


def test_both_technical_retries_at_opposite_extremes():
    from local_results import calibration, interrupted_sensitivity

    a, m = calibration()
    frozen = a.copy()
    scenarios = {r["case"]: r for r in interrupted_sensitivity(a, m)}
    np.testing.assert_array_equal(a, frozen)
    main = scenarios["retained"]
    assert len(scenarios) == 8 and main["gain"] == 41 / 128
    assert scenarios["omit-all"]["heldout"] == 30
    assert scenarios["omit-5058"]["blocks"] == 63
    assigned = [v for k, v in scenarios.items() if "=" in k]
    assert min(v["gain"] for v in assigned) == main["gain"]
    assert max(v["gain"] for v in assigned) == 43 / 128
    assert all(v["direct4p"] == main["direct4p"] for v in assigned)
    assert min(v["direct41"] for v in assigned) == main["direct41"]
