"""Train/eval question sets split by menu family. All menus invented."""

import json
import string
from itertools import product

import pytest
from menu_taste.cloze import cloze_questions, dish_tokens, same_dish
from menu_taste.batches import _norm
from menu_taste.questions import load_question_set, main
from menu_taste.schema import Course, Menu, load_menus
from menu_taste.split import build_split, menu_families, seen_dishes
from menu_taste.taskset import MenuTasteConfig, MenuTasteTaskset

# Two-letter codes that survive dish_tokens (not stopwords, no trailing s to stem),
# so dishes are distinct and no dish name is a substring of another's.
CODES = [
    c
    for c in map("".join, product(string.ascii_lowercase, repeat=2))
    if dish_tokens(c) == {c}
]
SHARED = "Quince Tart"
REWORDED = "Tart of Quince"


def _menu(menu_id, mains, desserts):
    return {
        "menu_id": menu_id,
        "kind": "event",
        "service": "plated",
        "sections": [
            {"course": "main", "items": [{"name": n} for n in mains]},
            {"course": "dessert", "items": [{"name": n} for n in desserts]},
        ],
    }


def _corpus(path):
    codes = iter(CODES)
    menus = []
    for i in range(20):
        mains = [f"Roast {next(codes)}" for _ in range(4)]
        desserts = [f"Cake {next(codes)}"]
        if i % 3 == 0:
            desserts.append(SHARED)  # one dish served on menus of both sides
        elif i == 1:
            desserts.append(REWORDED)  # the same dish, not a substring of it
        menus.append(_menu(f"m{i:02d}", mains, desserts))
        if i % 4 == 0:  # a revision: same mains, a new dessert
            menus.append(_menu(f"m{i:02d}-rev", mains, [f"Cake {next(codes)}"]))
    # A revision chain: each link shares three of five dishes, but chain-a and
    # chain-c share only two, so only chain-b joins them into one family.
    a, b, c, d, e, f = (f"Roast {next(codes)}" for _ in range(6))
    menus += [
        _menu("chain-a", [a, b, c, d], [f"Cake {next(codes)}"]),
        _menu("chain-b", [a, b, c, e], [f"Cake {next(codes)}"]),
        _menu("chain-c", [b, c, e, f], [f"Cake {next(codes)}"]),
    ]
    # A two-dish add-on serving one main of m01 and one of m02 is too small to be a
    # version of either, so it doesn't join them.
    first_main = {m["menu_id"]: m["sections"][0]["items"][0]["name"] for m in menus}
    menus.append(_menu("addon", [first_main["m01"], first_main["m02"]], []))
    # A catalog serving the reworded dessert: no question shows a catalog, so it
    # doesn't make that dish seen in training.
    menus.append(
        {**_menu("catalog", [f"Roast {next(codes)}"], [REWORDED]), "kind": "catalog"}
    )
    for m in menus:
        Menu.model_validate(m)
    path.write_text("".join(json.dumps(m) + "\n" for m in menus))
    return path


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    return _corpus(tmp_path_factory.mktemp("c") / "menus.jsonl")


def test_versions_join_but_small_add_ons_do_not(corpus):
    family = menu_families(load_menus(corpus))
    assert family["chain-a"] == family["chain-b"] == family["chain-c"]
    assert family["m04"] == family["m04-rev"]
    # Half of the add-on's two dishes is on each menu; that doesn't make it a version.
    assert len({family["m01"], family["m02"], family["addon"]}) == 3


def _family(menu_id):
    return "chain" if menu_id.startswith("chain-") else menu_id.removesuffix("-rev")


@pytest.mark.parametrize("seed", range(8))
def test_split_is_family_disjoint_and_eval_dishes_are_unseen(corpus, tmp_path, seed):
    out = build_split(str(corpus), str(tmp_path / "q.jsonl"), 0.3, seed=seed)
    train = load_question_set(out["train"])
    eval_ = load_question_set(out["eval"])
    assert train and eval_

    # Every menu a question shows or draws an option from stays on one side, and
    # versions of a menu (m04 and m04-rev) stay with it.
    sides = {}
    for part, rows in (("train", train), ("eval", eval_)):
        for r in rows:
            ids = [r["info"]["menu_id"], *r["info"]["distractor_menu_ids"]]
            for menu_id in ids + r["related_menu_ids"]:
                assert sides.setdefault(_family(menu_id), part) == part, menu_id

    train_text = [_norm(r["menu_text"]) for r in train] + [
        _norm(o) for r in train for o in r["options"]
    ]
    train_dishes = {dish_tokens(o) for r in train for o in r["info"]["options"]}
    for r in eval_:
        for option in r["info"]["options"]:
            assert not any(_norm(option) in t for t in train_text), option
            tokens = dish_tokens(option)
            assert not any(same_dish(tokens, d) for d in train_dishes), option


def test_eval_drops_seen_answers_and_draws_only_unseen_wrong_options(corpus, tmp_path):
    dropped = []
    for seed in range(8):
        out = build_split(str(corpus), str(tmp_path / f"q{seed}.jsonl"), 0.3, seed=seed)
        dropped.append(out["eval_dropped_dish_seen_in_train"])
        train = load_question_set(out["train"])
        if any(SHARED in r["menu_text"] for r in train):
            for r in load_question_set(out["eval"]):
                assert not {SHARED, REWORDED} & set(r["info"]["options"])
    # The shared dessert (and the add-on's mains) land on both sides for some seeds;
    # as an eval answer such a dish costs the question.
    assert any(dropped)


def test_only_dishes_train_questions_show_count_as_seen(corpus):
    menus = load_menus(corpus)
    held = [m for m in menus if m.menu_id == "m01"]
    rest = [m for m in menus if m.menu_id != "m01"]
    # The reworded dessert's twin, on a menu too small to ask about.
    tiny = Menu.model_validate(_menu("tiny", ["Roast zz"], [SHARED]))
    mains = {"courses": frozenset({Course.main})}  # desserts are never options

    def seen(train):
        return seen_dishes(cloze_questions(train, **mains), held)

    reworded = dish_tokens(REWORDED)
    unserved = [m for m in rest if SHARED not in {i.name for i in m.items()}]
    # On the catalog and the tiny menu only, no question shows it.
    assert reworded not in seen([*unserved, tiny])
    # A shown menu serves it, so it was seen.
    assert reworded in seen(rest)


def test_build_with_eval_fraction_writes_halves_the_taskset_loads(corpus, tmp_path):
    out = tmp_path / "questions.jsonl"
    argv = ["build", str(corpus), "-o", str(out), "--eval-fraction", "0.3"]
    assert main([*argv, "--courses", "dessert", "main"]) == 0
    assert not out.exists()

    halves = {}
    for part in ("train", "eval"):
        path = tmp_path / f"questions-{part}.jsonl"
        meta = json.loads((tmp_path / f"questions-{part}.meta.json").read_text())
        assert meta["split"]["part"] == part
        assert meta["params"]["courses"] == ["dessert", "main"]  # how it was built
        assert meta["questions"] == len(load_question_set(path))
        assert meta["split"][f"{part}_questions"] == meta["questions"]
        assert "best combination of all cues (held-out menus)" in meta["baselines"]
        tasks = list(
            MenuTasteTaskset(MenuTasteConfig(id="menu-taste", questions_path=str(path)))
        )
        halves[part] = {_family(t.data.menu_id) for t in tasks}
    assert not halves["train"] & halves["eval"]
