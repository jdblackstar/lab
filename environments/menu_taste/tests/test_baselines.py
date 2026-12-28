"""The no-taste baselines must catch a cue that gives the answer away. All data invented."""

import numpy as np
from menu_taste.baselines import (
    BEST,
    FEATURES,
    bar,
    choose_l2,
    cross_validated_choice_model,
    fit_choice_model,
    report,
    report_numbers,
)
from menu_taste.cloze import cloze_questions
from menu_taste.schema import load_menus, sample_corpus_path


def test_choice_model_finds_a_planted_cue_only_on_held_out_menus():
    rng = np.random.default_rng(0)
    n, k = 400, 4
    X = rng.normal(size=(n, k, len(FEATURES)))
    y = rng.integers(0, k, size=n)
    groups = [f"m{i // 4}" for i in range(n)]

    pred, _ = cross_validated_choice_model(X, y, groups)
    assert (pred == y).mean() < 0.35  # noise: about chance

    X[np.arange(n), y, FEATURES.index("popularity")] += (
        2.0  # the answer is the common dish
    )
    pred, _ = cross_validated_choice_model(X, y, groups)
    assert (pred == y).mean() > 0.6
    # The cue weight itself is fit on train menus only, inside a held-out fold, so the
    # dominance is held-out too -- not the full-corpus fit the predictions came from.
    menus = sorted(set(groups))
    held_out = set(menus[::10])
    train = np.array([g not in held_out for g in groups])
    train_groups = [g for g, t in zip(groups, train) if t]
    l2 = choose_l2(X[train], y[train], train_groups)
    _, w = fit_choice_model(X[train], y[train], l2)
    assert np.argmax(np.abs(w)) == FEATURES.index("popularity")


def test_report_runs_on_the_sample_corpus():
    menus = load_menus(sample_corpus_path())
    text = report(cloze_questions(menus), menus)
    assert "most words shared with the menu" in text
    assert "best combination of all cues" in text


def test_one_menu_has_no_held_out_combination_score():
    menus = load_menus(sample_corpus_path())
    first = menus[0].menu_id
    questions = [q for q in cloze_questions(menus) if q.menu.menu_id == first]
    assert questions
    assert BEST not in report_numbers(questions, menus)
    assert f"| {BEST} | unavailable" in report(questions, menus)


def test_the_bar_is_the_higher_of_the_best_cue_and_the_combination():
    def row(accuracy):
        return {"accuracy": accuracy, "low": 0.0, "high": 1.0}

    numbers = {
        "random guess": row(0.40),  # luck, not a cue
        "most words shared with the menu": row(0.30),
        "most common dish in the corpus": row(0.33),
        BEST: row(0.26),
    }
    assert bar(numbers) == ["most common dish in the corpus", BEST]
    numbers[BEST] = row(0.45)
    assert bar(numbers) == [BEST, "most common dish in the corpus"]


def test_cooccurrence_ignores_the_menus_own_versions():
    from menu_taste.baselines import context, dish_cooccurrence
    from menu_taste.cloze import ClozeQuestion
    from menu_taste.schema import Menu

    def menu(menu_id, dishes, caterer=None):
        return Menu.model_validate(
            {
                "menu_id": menu_id,
                "kind": "event",
                "service": "plated",
                "caterer": caterer,
                "sections": [
                    {"course": "main", "items": [{"name": d} for d in dishes]}
                ],
            }
        )

    target = menu("t", ["Roast duck", "Seared scallops", "Braised lamb"])
    version = menu("t2", ["Roast duck", "Seared scallops", "Pork chop"])
    other = menu("o", ["Grilled trout", "Seared scallops", "Short rib"])
    answer, wrong = target.sections[0].items[0], other.sections[0].items[0]
    cooc = dish_cooccurrence([target, version, other])

    def scores(related, cooc=cooc, target=target):
        q = ClozeQuestion(
            menu=target,
            section_idx=0,
            item_idx=0,
            options=(answer, wrong),
            option_menu_ids=("t", "o"),
            answer_index=0,
            related_menu_ids=related,
        )
        ctx = context(q)
        return cooc(answer, ctx), cooc(wrong, ctx)

    (answer_hits, _), (wrong_hits, _) = scores(("t", "t2"))
    assert answer_hits == 0 and wrong_hits > 0  # duck with scallops only in a version
    (answer_hits, _), _ = scores(("t",))
    assert answer_hits > 0

    # In a pooled corpus, another caterer's pairings don't count: the question's
    # options come from its own caterer, so only that caterer's habits can leak.
    a = [menu("t", ["Roast duck", "Seared scallops", "Braised lamb"], "a")]
    b = [
        menu("b1", ["Grilled trout", "Seared scallops", "Short rib"], "b"),
        menu("b2", ["Grilled trout", "Braised lamb", "Quail"], "b"),
    ]
    pooled = dish_cooccurrence(a + b)
    _, (wrong_hits, wrong_share) = scores(("t",), cooc=pooled, target=a[0])
    assert wrong_hits == 0 and wrong_share == 0.0


def test_season_is_inferred_only_when_the_dishes_clearly_point_to_one():
    from menu_taste.baselines import infer_season, words
    from menu_taste.schema import Season

    assert infer_season(words("ramp pesto, morels, roast chicken")) is Season.spring
    assert infer_season(words("ramp pesto, roast chicken")) is Season.unknown
    assert infer_season(words("ramp pesto, morels, squash, apple")) is Season.unknown


def test_season_pick_takes_the_option_with_the_most_season_words():
    from menu_taste.baselines import season_pick, words
    from menu_taste.schema import Season

    options = ["Asparagus and morel tart", "Pea soup", "Chocolate cake", "Rice pudding"]
    assert season_pick(Season.spring, [words(o) for o in options]) == 0
    assert (
        season_pick(Season.spring, [words(o) for o in ["Pea soup", "Ramp tart"]])
        is None
    )
    assert season_pick(Season.unknown, [words(o) for o in options]) is None
