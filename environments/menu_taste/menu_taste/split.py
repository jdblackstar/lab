"""Build a question set as separate train and eval files, split by menu family.

- Menus that are versions of each other (the relation behind ``related_menu_ids``,
  joined transitively over every menu) all go to one side.
- Each side is built from its own menus only, and no eval option, right or wrong, is
  a dish training showed. A dish counts as shown when a train question shows it, on
  its menu or as an option, matched by ``same_dish`` as families are. Eval wrong
  options are drawn only from dishes not shown, and an eval question is dropped if its
  answer was shown, or if any option appears in training text (a menu or an option
  list), matched as in ``make_batches``: lowercased, whitespace collapsed, as a
  substring. Seen and unseen options side by side would let "pick by novelty" find
  the answer. A dish on a train menu that no train question shows (a catalog, a menu
  too small to ask about, one left out by ``max_menus``) can still be an eval option.

Splitting an already-built set can't give the second guarantee, since its wrong
options are drawn from the whole corpus; building per side can.
"""

from __future__ import annotations

import random
from pathlib import Path

from .cloze import (
    ELIGIBLE_KINDS,
    ClozeQuestion,
    _menu_families,
    _near_dishes,
    cloze_questions,
    dish_tokens,
)
from .batches import _norm
from .questions import record, set_meta, write_question_set
from .schema import Menu, load_menus


def menu_families(menus: list[Menu]) -> dict[str, str]:
    """Each eligible menu id -> a representative id of its family.

    Families are the connected components of the "version of" relation that
    ``cloze_questions`` uses for ``related_menu_ids``, taken over every eligible
    menu. Menus that produce no questions (too small, sampled out, capped) can still
    link two others, so the components can't come from the questions alone.
    """
    eligible = [m for m in menus if m.kind in ELIGIBLE_KINDS]
    token_sets = [{dish_tokens(i.name) for i in m.items()} for m in eligible]
    related = _menu_families(token_sets, _near_dishes(token_sets))
    parent = list(range(len(eligible)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, others in enumerate(related):
        for j in others:
            parent[find(j)] = find(i)
    return {m.menu_id: eligible[find(i)].menu_id for i, m in enumerate(eligible)}


def eval_menu_ids(
    menus: list[Menu], records: list[dict], eval_fraction: float, seed: int
) -> tuple[set[str], int]:
    """Menus of whole families, in seeded order, until they hold ``eval_fraction``
    of the questions; and the question count of the largest family."""
    if not 0 < eval_fraction < 1:
        raise ValueError("eval_fraction must be between 0 and 1")
    family = menu_families(menus)
    members: dict[str, set[str]] = {}
    for menu_id, fam in family.items():
        members.setdefault(fam, set()).add(menu_id)
    count: dict[str, int] = {}
    for rec in records:
        fam = family[rec["info"]["menu_id"]]
        count[fam] = count.get(fam, 0) + 1
    order = sorted(count)
    random.Random(f"{seed}:split").shuffle(order)
    chosen: set[str] = set()
    n = 0
    for fam in order:
        if n >= eval_fraction * len(records):
            break
        chosen |= members[fam]
        n += count[fam]
    return chosen, max(count.values(), default=0)


def seen_dishes(
    train: list[ClozeQuestion], held: list[Menu]
) -> frozenset[frozenset[str]]:
    """The dishes of eligible ``held`` menus (as ``dish_tokens``) that ``same_dish``
    matches to a dish the ``train`` questions show: on a shown menu (its hidden dish
    is an option) or as an option. Catalogs, menus too small to ask about, and dishes
    never drawn as options don't reach a model, so they don't count.
    """
    train_sets = [
        {dish_tokens(i.name) for i in (*q.menu.items(), *q.options)} for q in train
    ]
    held_sets = [
        {dish_tokens(i.name) for i in m.items()}
        for m in held
        if m.kind in ELIGIBLE_KINDS
    ]
    train_dishes = set().union(*train_sets)
    near = _near_dishes(train_sets + held_sets)
    return frozenset(t for t in set().union(*held_sets) if near[t] & train_dishes)


def unseen_in(
    train: list[dict], held: list[dict], seen: frozenset[frozenset[str]] = frozenset()
) -> list[dict]:
    """The ``held`` questions none of whose options appears in ``train``'s text, and
    whose answer isn't one of the ``seen`` dishes."""
    text = "\0".join(
        _norm(r["menu_text"] + "\n" + "\n".join(r["options"])) for r in train
    )
    return [
        r
        for r in held
        if dish_tokens(r["info"]["target"]) not in seen
        and not any(_norm(o) in text for o in r["info"]["options"])
    ]


def build_split(corpus: str, out: str, eval_fraction: float, **params) -> dict:
    """Write ``<stem>-train.jsonl`` and ``<stem>-eval.jsonl`` for ``out``, each with
    a ``.meta.json`` recording the split. Takes ``cloze_questions`` arguments."""
    menus = load_menus(corpus)
    seed = params.get("seed", 0)
    held_ids, largest = eval_menu_ids(
        menus,
        [record(q) for q in cloze_questions(menus, **params)],
        eval_fraction,
        seed,
    )
    sides = {
        "train": [m for m in menus if m.menu_id not in held_ids],
        "eval": [m for m in menus if m.menu_id in held_ids],
    }
    train_questions = cloze_questions(sides["train"], **params)
    seen = seen_dishes(train_questions, sides["eval"])
    base_eval = cloze_questions(
        sides["eval"],
        **{k: v for k, v in params.items() if k != "avoid_options"},
    )
    eval_questions = cloze_questions(sides["eval"], **params, avoid_options=seen)
    dropped_option_seen = len(base_eval) - len(eval_questions)
    questions = {
        "train": train_questions,
        "eval": eval_questions,
    }
    records = {k: [record(q) for q in v] for k, v in questions.items()}
    for part, recs in records.items():
        if len({r["id"] for r in recs}) != len(recs):
            raise ValueError(f"duplicate question ids in the {part} half")
    kept = unseen_in(records["train"], records["eval"], seen)
    dropped = len(records["eval"]) - len(kept)
    records["eval"] = kept
    kept_ids = {r["id"] for r in kept}
    questions["eval"] = [q for q in questions["eval"] if record(q)["id"] in kept_ids]
    if not records["train"] or not records["eval"]:
        raise ValueError(
            f"split left {len(records['train'])} train and {len(records['eval'])} "
            "eval questions; the corpus needs more unrelated menus"
        )

    path = Path(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    split = {
        "eval_fraction": eval_fraction,
        "seed": seed,
        # Versions chain (A~B, B~C), so one family can grow large; if it holds most
        # questions, the split can't be balanced.
        "largest_family_questions": largest,
        "train_menus": len(sides["train"]),
        "eval_menus": len(sides["eval"]),
        "train_questions": len(records["train"]),
        "eval_questions": len(records["eval"]),
        "eval_dropped_dish_seen_in_train": dropped,
        "eval_dropped_option_seen_in_train": dropped_option_seen,
        "guarantees": [
            "no menu family (versions of one menu) is on both sides; each side's "
            "wrong options come from its own menus",
            "no option of an eval question, right or wrong, is a dish a training "
            "question shows, on its menu or as an option, or appears by name in any "
            "training menu or option",
        ],
    }
    written = {}
    for part in ("train", "eval"):
        part_path = path.with_name(f"{path.stem}-{part}{path.suffix}")
        meta = set_meta(
            corpus, len(menus), params, questions[part], records[part], sides[part]
        )
        meta["split"] = {"part": part, **split}
        write_question_set(part_path, records[part], meta)
        written[part] = str(part_path)
    return {**written, **split}
