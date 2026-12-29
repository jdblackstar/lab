import numpy as np
from combined import dependence, family


def test_primary_adjustment_and_boundary():
    b = dict(mean=0.008, p=0.03, bootstrap=[0, 0.02], joint={"brier95": [-0.01, 0.02]})
    m = dict(
        first="Q4",
        second="Q1",
        error=".11",
        p=".02",
        joint_lo=".01",
        joint_hi=".22",
        fixed_lo=".04",
        fixed_hi=".2",
        kl_lo="-.25",
        kl_hi=".4",
    )
    result = family(b, m)
    assert result["bot_brier_gain"]["holm"] == result["model_error"]["holm"] == 0.04
    assert (
        result["bot_brier_gain"]["practical_gain"]
        and result["model_error"]["practical_miss"]
    )
    m["p"] = ""
    result = family(b, m)
    assert result["bot_brier_gain"]["holm"] == 0.06
    assert not result["model_error"]["reject"]
    assert not result["model_error"]["supports_agreement"]


def test_dependence_preserves_balanced_roles():
    x = np.array([[[1, 1, 0, 0]], [[0, 0, 1, 1]]])
    r = dependence("toy", x, [("A", "B")])[0]
    assert r["block_se"] == 0 and r["independent_roles_se"] > 0
    x = np.array([[[1, 1, 1, 1]], [[0, 0, 0, 0]]])
    r = dependence("toy", x, [("A", "B")])[0]
    assert r["vs_roles"] == 4
