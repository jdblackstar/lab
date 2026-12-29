import numpy as np
from scipy.special import expit, logit

from common import skill
from confirm import oriented
from fixed_roles import six, diagnostic, implied


def test_different_strengths_by_role_and_physical_seat_still_close():
    rng = np.random.default_rng(455)
    a, b = rng.normal(size=(2, 3, 4))
    a[1, 0] = b[1, 3] + 1.0
    pairs = [(0, 1), (0, 2), (1, 2)]
    # First name in A and B. Second game observes the other physical orientation.
    x = np.array([[expit(a[i] - b[j, ::-1]) for i, j in pairs]])
    y = np.array([[expit(b[i] - a[j, ::-1]) for i, j in pairs]])
    g = oriented(x, y, pairs)
    for r in range(4):
        probs = six(g, 0, 1, 2, r)[0]
        assert probs[0] == x[0, 0, r]
        assert abs(logit(probs).sum()) < 1e-12
        assert abs(implied(logit(probs)) - probs[0]) < 1e-12
    naive = logit(x[0, 0, 0]) - logit(x[0, 1, 0]) + logit(x[0, 2, 0])
    assert abs(naive - 1.0) < 1e-12


def test_paired_variance_and_full_refits_for_every_omission():
    rng = np.random.default_rng(235)
    x = rng.binomial(1, 0.7, (48, 2))
    y = rng.binomial(1, 0.5, (64, 2))
    y[:, 1] = 1 - y[:, 0]  # influences cancel exactly within each shared seed
    stats, omissions = diagnostic([(6001, x), (5001, y)])
    p = (x.sum(0) + 0.5) / 49
    u = (x - x.mean(0)) * 48 / 49 / (p * (1 - p))
    np.testing.assert_allclose(stats["se"], u.sum(1).std(ddof=1) / np.sqrt(48))
    assert stats["valid"] and len(omissions) == 112
    for item in omissions:
        seed = item["omitted"]
        d = np.delete(x, seed - 6001, axis=0) if seed >= 6001 else x
        c = np.delete(y, seed - 5001, axis=0) if seed < 6001 else y
        theta = np.r_[skill(d.mean(0), len(d)), skill(c.mean(0), len(c))]
        assert abs(item["error"] - (d[:, 0].mean() - implied(theta))) < 1e-12
    assert stats["kl_low"] < stats["error"] < stats["kl_high"]


def test_one_boundary_blocks_asymptotic_test():
    x = np.random.default_rng(1).binomial(1, 0.5, (32, 6))
    x[:, 2] = 0
    stats, _ = diagnostic([(9001, x)])
    assert not stats["valid"] and stats["p"] == "" and stats["minority"] == 0
    assert stats["kl_low"] <= 0 <= stats["kl_high"]
