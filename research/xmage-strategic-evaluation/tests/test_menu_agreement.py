from math import isclose

from menu_agreement import scores


def test_observed_predictability_with_ties_unseen_and_effective_singletons():
    A = (0, ("land", "cast", "pass"))
    B = (0, ("mana", "pass"))
    C = (1, ("yes", "no"))
    D = (0, ("remove_attacker", "pass"))
    test = {A: {0: 1, 1: 3, 2: 1}, B: {0: 2, 1: 1}, C: {1: 5}, D: {1: 2}}
    # An unseen menu selects mana. In a tie, the lower index wins.
    trained = {A: {0: 4, 1: 4}, C: {1: 2}}
    s = scores(test, trained, "Q1K", True)
    assert s["calls"] == 8 and s["hindsight"] == 5 / 8
    assert s["seen"] == 5 / 8 and s["unsupported"] == 2 / 8
    assert s["mode"] == s["priority"] == 3 / 8 and s["draw"] == 4 / 8
    assert isclose(s["uniform"], (5 / 3 + 3 / 2) / 8)
    combined = scores(test, trained, "Q1K", False)
    assert combined["calls"] == 15 and combined["draw"] == 11 / 15
    assert combined["seen"] == 10 / 15
    assert scores(test, trained, "Q4", True)["calls"] == 13
    assert scores(test, trained, "Q4", False)["uniform"] < combined["uniform"]
