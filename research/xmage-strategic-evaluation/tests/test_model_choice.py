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
