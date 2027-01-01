from precision import efficient, SCENARIOS
from power import joint, INDEX
import numpy as np
from scipy.special import expit, logit


def test_agreement_sizing_uses_covariance():
    for a, b in SCENARIOS:
        q, c, d, n, m = efficient(a, b)
        assert np.isclose(q, expit(logit(a) - logit(b)))
        distribution = joint(a, b, 0.2)
        x, y = INDEX.T
        influence = q * (1 - q) * ((x - a) / (a * (1 - a)) - (y - b) / (b * (1 - b)))
        assert np.isclose(c, distribution @ (influence**2))
        assert np.isclose(d, q * (1 - q) * 1.6 / 4)
        assert d / m + c / n <= (0.1 / 3.24) ** 2
        assert abs(n / m - np.sqrt(c / d)) < 0.015
