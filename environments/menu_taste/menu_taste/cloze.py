"""Missing-course task: hide one dish, offer it among dishes from other menus.

Distractors come from the same caterer and the same course (a missing dessert competes
with that caterer's other desserts), so every option reads like it was written by the
same kitchen. A corpus may pool several caterers (``Menu.caterer``); options never
cross between them. What separates the real dish from the rest is how well it fits the
menu around it.

Menus are rendered the same way regardless of how their source looked, and section
headings are replaced with canonical course labels by default: a verbatim heading like
"Cheese Board" can give away which dish belongs in a section without any judgment.
"""

from __future__ import annotations

import math
import random
import string
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass

from .schema import (
    DRINK_COURSES,
    Course,
    Dietary,
    Item,
    ItemRole,
    Menu,
    MenuKind,
    SelectionMode,
    ServiceStyle,
)

COURSE_LABELS = dict(
    zip(
        Course,
        (
            "Hors d'oeuvres|Raw bar|Display|Bread|Soup|Salad|First course|Pasta|"
            "Intermezzo|Main|Sides|Cheese course|Dessert|Late night|Children's menu|"
            "Cocktails|Wine|Beer|Spirits|Non-alcoholic|Coffee and tea|Bar|Other"
        ).split("|"),
        strict=True,
    )
)
SERVICE_LABELS = dict(  # every style but unknown
    zip(
        ServiceStyle,
        (
            "plated|family style|buffet|stations|passed|displayed|cocktail reception|"
            "drop-off|mixed service"
        ).split("|"),
    )
)
MISSING_MARKER = "[MISSING DISH]"

DEFAULT_COURSES = (
    frozenset(Course) - DRINK_COURSES - {Course.bread, Course.kids, Course.other}
)
ELIGIBLE_KINDS = frozenset({MenuKind.event, MenuKind.sample})

# Two dish names this similar count as the same dish (token Jaccard).
SAME_DISH_THRESHOLD = 0.5
# Two menus sharing this fraction of the larger menu's dishes count as versions of one
# menu. Measured against the smaller menu instead, a two-dish add-on matches every menu
# that serves either dish, and its versions chain most of a corpus into one family.
SAME_MENU_THRESHOLD = 0.5
# With surface matching, how many next-best wrong options may replace the best ones to
# avoid leaving one option alone with its dietary tags.
_SPARE_CANDIDATES = 6

_STOPWORDS = frozenset(
    "a an and the of with in on de du la le au aux et served house our fresh".split()
)
# Words whose final s is not a plural: keep them whole so token matching does not
# conflate "glass" with "gla".
_NON_PLURALS = frozenset(
    "glass cross address bus gas lens axis chaos campus status canvas series "
    "species mathematics physics boss class press dress grass brass".split()
)
_PUNCT = str.maketrans({c: " " for c in string.punctuation + "–—’‘“”"})

LETTERS = string.ascii_uppercase

SYSTEM_PROMPT = (
    "You are an experienced chef and caterer reviewing menus. Judge how well dishes "
    "fit together: balance, pacing, seasonality, and how the food is served."
)

INSTRUCTIONS = """One dish has been removed from this catered menu and replaced with {marker}. \
The options below are the removed dish plus dishes of the same course taken from other menus \
by {source}. Pick the dish that was removed: the one that fits this menu's balance, \
flavors, season, and service best.

<menu>
{menu}
</menu>

Options:
{options}

Reason briefly if useful, then give only the letter inside <answer></answer> tags."""


def _label(value) -> str:
    return value.value.replace("_", " ")


def render_item(item: Item) -> str:
    line = item.name
    if item.description:
        line += f" — {item.description}"
    tags = [_label(d) for d in item.dietary]
    if item.role is not ItemRole.standard:
        tags.insert(0, _label(item.role))
    if tags:
        line += f" ({', '.join(tags)})"
    if item.pairing:
        line += f" [paired with {item.pairing}]"
    return line


def render_menu(
    menu: Menu,
    *,
    missing: tuple[int, int] | None = None,
    verbatim_headings: bool = False,
    include_notes: bool = False,
) -> str:
    """Render a menu, optionally replacing item ``(section_idx, item_idx)`` with a marker."""
    event = menu.event
    context = [
        f"Service: {SERVICE_LABELS[menu.service]}"
        if menu.service is not ServiceStyle.unknown
        else "",
        f"Event: {_label(event.event_type)}" if event.event_type != "unknown" else "",
        f"Meal: {_label(event.meal_period)}" if event.meal_period != "unknown" else "",
        f"Season: {event.season.value}" if event.season != "unknown" else "",
        f"Guests: {_label(event.guest_count)}"
        if event.guest_count != "unknown"
        else "",
    ]
    context = "\n".join(c for c in context if c)
    lines = [context, ""] if context else []
    for s_idx, section in enumerate(menu.sections):
        heading = COURSE_LABELS[section.course]
        if verbatim_headings and section.heading:
            heading = section.heading
        details = []
        if section.service and section.service is not menu.service:
            details.append(SERVICE_LABELS.get(section.service, ""))
        if section.selection is SelectionMode.guest_choice:
            details.append("guests choose one")
        details = [d for d in details if d]
        if details:
            heading += f" ({', '.join(details)})"
        lines.append(heading)
        for i_idx, item in enumerate(section.items):
            shown = MISSING_MARKER if missing == (s_idx, i_idx) else render_item(item)
            lines.append(f"- {shown}")
        lines.append("")
    if include_notes and menu.notes:
        lines.append("Notes")
        lines += [f"- {n}" for n in menu.notes]
    return "\n".join(lines).strip()


def _stem(word: str) -> str:
    """One trailing plural s, when the word is long enough to be a plural."""
    if word.endswith("s") and len(word) > 3 and word not in _NON_PLURALS:
        return word[:-1]
    return word


def dish_tokens(name: str) -> frozenset[str]:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    words = text.lower().translate(_PUNCT).split()
    return frozenset(_stem(w) for w in words if w not in _STOPWORDS and len(w) > 1)


def same_dish(a: frozenset[str], b: frozenset[str]) -> bool:
    jaccard = len(a & b) / len(a | b) if a or b else 1.0
    return jaccard >= SAME_DISH_THRESHOLD


@dataclass(frozen=True)
class _Slot:
    menu_idx: int
    section_idx: int
    item_idx: int
    course: Course
    tokens: frozenset[str]
    surface: tuple[bool, bool]
    """Whether the dish has a description, and whether it has dietary tags."""
    tags: frozenset[Dietary]


def _near_dishes(
    token_sets: list[set[frozenset[str]]],
) -> dict[frozenset[str], set[frozenset[str]]]:
    """For each dish, every dish in the corpus that ``same_dish`` matches (itself
    included). Matching dishes share a word, unless neither has any, so only dishes
    sharing a word are compared."""
    dishes = set().union(*token_sets)
    by_word: defaultdict[str, set[frozenset[str]]] = defaultdict(set)
    for t in dishes:
        for w in t:
            by_word[w].add(t)
    return {
        t: {u for u in set().union(*(by_word[w] for w in t)) if same_dish(t, u)}
        if t
        else {t}
        for t in dishes
    }


def _dish_families(
    near: dict[frozenset[str], set[frozenset[str]]],
) -> dict[frozenset[str], frozenset[str]]:
    """Each dish -> the canonical member of its rename family: the connected
    components of ``same_dish`` matches, since A~B and B~C make C a rename of A even
    when the two share no word. The canonical member is the lexicographically
    smallest dish of the component, so the key is stable."""
    dishes = list(near)
    parent = {t: t for t in dishes}

    def find(t: frozenset[str]) -> frozenset[str]:
        while parent[t] != t:
            parent[t] = parent[parent[t]]
            t = parent[t]
        return t

    for t in dishes:
        for u in near[t]:
            if u == t:
                continue
            a, b = find(t), find(u)
            if a != b:
                parent[a] = b
    components: dict[frozenset[str], list[frozenset[str]]] = {}
    for t in dishes:
        components.setdefault(find(t), []).append(t)
    canonical: dict[frozenset[str], frozenset[str]] = {}
    for members in components.values():
        head = min(members, key=sorted)
        for t in members:
            canonical[t] = head
    return canonical


def _menu_families(
    token_sets: list[set[frozenset[str]]],
    near: dict[frozenset[str], set[frozenset[str]]],
) -> list[set[int]]:
    """For each menu, the indices of menus that are versions of it (including itself):
    menus ``i < j`` where the dishes of ``i`` that match some dish of ``j`` number at
    least ``SAME_MENU_THRESHOLD`` of the larger menu's dishes."""
    families = [{i} for i in range(len(token_sets))]
    menus_with: defaultdict[frozenset[str], set[int]] = defaultdict(set)
    for j, b in enumerate(token_sets):
        for u in b:
            menus_with[u].add(j)
    menus_near = {
        t: set().union(*(menus_with[u] for u in near_t)) for t, near_t in near.items()
    }
    for i, a in enumerate(token_sets):
        shared: Counter = Counter()
        for t in a:
            shared.update(menus_near[t])
        for j, n in shared.items():
            if j > i and n / max(len(a), len(token_sets[j])) >= SAME_MENU_THRESHOLD:
                families[i].add(j)
                families[j].add(i)
    return families


@dataclass(frozen=True)
class ClozeQuestion:
    """One question before formatting: a menu with one dish hidden, and the options."""

    menu: Menu
    section_idx: int
    item_idx: int
    options: tuple[Item, ...]
    option_menu_ids: tuple[str, ...]
    answer_index: int
    # Menus that are versions of this one (including itself).
    related_menu_ids: tuple[str, ...] = ()

    @property
    def target(self) -> Item:
        return self.options[self.answer_index]

    @property
    def course(self) -> Course:
        return self.menu.sections[self.section_idx].course

    def info(self) -> dict:
        menu = self.menu
        return {
            "menu_id": menu.menu_id,
            "caterer": menu.caterer,
            "course": self.course.value,
            "service": menu.service.value,
            "section_service": (
                menu.sections[self.section_idx].service or menu.service
            ).value,
            "target": self.target.name,
            "options": [item.name for item in self.options],
            "distractor_menu_ids": [
                m for i, m in enumerate(self.option_menu_ids) if i != self.answer_index
            ],
        }


def format_question(
    menu_text: str, options: list[str], caterer: str | None = None
) -> str:
    """``caterer`` is the menu's label (``Menu.caterer``). Unlabeled menus count as
    one caterer and keep the original wording, so frozen v1 prompts don't change; in a
    labeled corpus, every option comes from this menu's own caterer."""
    return INSTRUCTIONS.format(
        marker=MISSING_MARKER,
        source="the same caterer" if caterer is None else "this menu's caterer",
        menu=menu_text,
        options="\n".join(f"{LETTERS[i]}. {o}" for i, o in enumerate(options)),
    )


def cloze_questions(
    menus: list[Menu],
    *,
    num_options: int = 4,
    courses: frozenset[Course] | None = None,
    include_drinks: bool = False,
    max_per_menu: int | None = None,
    min_menu_items: int = 4,
    max_menus: int | None = None,
    max_per_dish: int | None = 2,
    match_surface: bool = True,
    seed: int = 0,
    avoid_options: frozenset[frozenset[str]] = frozenset(),
) -> list[ClozeQuestion]:
    """Pick hidden dishes and wrong options.

    ``num_options``: choices per question including the right one (2 to 26).
    ``courses``: courses to hide; ``None`` hides the default food courses, an empty
    frozenset hides nothing. ``include_drinks``: also hide cocktails, wine, and other
    drinks. ``max_per_menu``: cap questions per menu. ``min_menu_items``: menus with
    fewer dishes give too little context to ask about, though their dishes still serve
    as wrong options. Count the default food courses and any other courses requested.
    ``max_menus``: draw questions and wrong options from one seeded sample, giving
    menus with enough context first pick. ``max_per_dish``: how many questions one dish can
    be the answer to, counted per rename family (``same_dish`` matches joined), so a
    dish renamed with new words still shares its cap. House staples appear on dozens
    of menus; without a cap they dominate the questions. ``match_surface``: draw wrong
    options that look like the answer on the surface (has a description, has dietary
    tags, about as common in the corpus), so formatting habits and popularity don't
    give the answer away. ``seed``: draws and option order. ``avoid_options``: dishes
    (as ``dish_tokens``) never to use as wrong options; a question that can't get
    enough others is skipped.

    Wrong options never come from the target menu, from any menu of its version
    family (joined transitively), or from another caterer. host_choice sections,
    non-standard roles (dietary alternates, kids, upgrades) are never hidden, and
    they never supply wrong options either; catalogs and packages are neither.
    """
    if num_options < 2 or num_options > len(LETTERS):
        raise ValueError("num_options must be between 2 and 26")
    allowed = set(courses) if courses is not None else set(DEFAULT_COURSES)
    if include_drinks:
        allowed |= DRINK_COURSES

    eligible = [m for m in menus if m.kind in ELIGIBLE_KINDS]
    slots: list[_Slot] = []
    menu_tokens: list[set[frozenset[str]]] = []
    for m_idx, menu in enumerate(eligible):
        tokens_here: set[frozenset[str]] = set()
        for s_idx, section in enumerate(menu.sections):
            for i_idx, item in enumerate(section.items):
                tokens = dish_tokens(item.name)
                tokens_here.add(tokens)
                if (
                    section.course in allowed
                    and section.selection is not SelectionMode.host_choice
                    and item.role is ItemRole.standard
                    and tokens
                ):
                    slots.append(
                        _Slot(
                            m_idx,
                            s_idx,
                            i_idx,
                            section.course,
                            tokens,
                            (bool(item.description), bool(item.dietary)),
                            frozenset(item.dietary),
                        )
                    )
        menu_tokens.append(tokens_here)

    def item_of(slot: _Slot):
        return eligible[slot.menu_idx].sections[slot.section_idx].items[slot.item_idx]

    menus_serving: Counter = Counter(t for tokens in menu_tokens for t in tokens)
    log_serving = {t: math.log(n) for t, n in menus_serving.items()}

    near = _near_dishes(menu_tokens)
    dish_family = _dish_families(near)
    # Words only a few dishes share are distinctive: a distractor carrying one of the
    # answer's distinctive words is a rename or a near-duplicate of it.
    word_dishes: Counter = Counter()
    for tokens in menu_tokens:
        for t in tokens:
            word_dishes.update(t)
    distinctive = frozenset(w for w, n in word_dishes.items() if n <= 3)
    families = _menu_families(menu_tokens, near)
    # Versions chain: A~B and B~C make C a version of A, so the families must be the
    # connected components of the direct relation, not the direct pairs themselves.
    parent = list(range(len(eligible)))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, others in enumerate(families):
        for j in others:
            parent[_find(j)] = _find(i)
    families = [
        {j for j in range(len(eligible)) if _find(j) == _find(i)}
        for i in range(len(eligible))
    ]
    # Per menu, every dish that resembles one of its own; none may be a wrong option.
    near_menu = [set().union(*(near[t] for t in tokens)) for tokens in menu_tokens]

    context_courses = DEFAULT_COURSES | allowed
    sources = {s.menu_idx for s in slots}
    askable = {
        i
        for i in sources
        if sum(
            len(s.items) for s in eligible[i].sections if s.course in context_courses
        )
        >= min_menu_items
    }
    if max_menus is not None and max_menus < len(sources):
        # Smaller menus can supply options only within the remaining budget.
        rng = random.Random(f"{seed}:menus")
        if max_menus <= len(askable):
            sampled = set(rng.sample(sorted(askable), max_menus))
        else:
            small = sorted(sources - askable)
            sampled = askable.union(rng.sample(small, max_menus - len(askable)))
        slots = [s for s in slots if s.menu_idx in sampled]

    by_course: dict[Course, list[_Slot]] = {}
    for slot in slots:
        by_course.setdefault(slot.course, []).append(slot)

    questions: list[ClozeQuestion] = []
    per_menu: Counter = Counter()
    per_dish: Counter = Counter()
    order = list(slots)
    random.Random(f"{seed}:order").shuffle(order)  # which copies of a staple get asked
    for target in order:
        if target.menu_idx not in askable:
            continue
        if max_per_menu is not None and per_menu[target.menu_idx] >= max_per_menu:
            continue
        dish = dish_family[target.tokens]
        if max_per_dish is not None and per_dish[dish] >= max_per_dish:
            continue
        menu = eligible[target.menu_idx]
        rng = random.Random(
            f"{seed}:{menu.menu_id}:{target.section_idx}:{target.item_idx}"
        )
        pool = [
            s
            for s in by_course[target.course]
            if s.menu_idx not in families[target.menu_idx]
            # A corpus can pool several caterers; the prompt says the options come
            # from the same caterer, so they must.
            and eligible[s.menu_idx].caterer == menu.caterer
            and s.tokens not in near_menu[target.menu_idx]
            and dish_family[s.tokens] != dish
            and s.tokens not in avoid_options
            and not ((s.tokens & target.tokens) & distinctive)
        ]
        rng.shuffle(pool)
        if match_surface:
            # Same formatting as the answer first, then the same dietary tags (one
            # "(vegetarian)" among three "(vegan)" stands out), then as close in
            # popularity as possible; the shuffle above breaks ties.
            want = target.surface
            want_log = log_serving[target.tokens]
            pool.sort(
                key=lambda c: (
                    c.surface != want,
                    c.tags != target.tags,
                    abs(log_serving[c.tokens] - want_log),
                )
            )
        need = num_options - 1
        window = need + (_SPARE_CANDIDATES if match_surface else 0)
        head: list[_Slot] = []
        for cand in pool:
            if len(head) == window:
                break
            if any(same_dish(cand.tokens, d.tokens) for d in head):
                continue
            if any(cand.menu_idx == d.menu_idx for d in head):
                continue
            head.append(cand)
        if len(head) < need:
            # Not enough menus for one dish per menu; take the rest from wherever
            # they come, still never the same dish twice.
            for cand in pool:
                if len(head) == window:
                    break
                if any(cand.tokens == d.tokens for d in head):
                    continue
                if any(same_dish(cand.tokens, d.tokens) for d in head):
                    continue
                head.append(cand)
        if len(head) < need:
            continue
        distractors = head[:need]
        if match_surface:
            # The best-ranked set of wrong options that leaves no option alone with its
            # dietary tags: an answer that stands out gives itself away, and a wrong
            # option that stands out can be ruled out. Formatting still comes first.
            def cost(picked: tuple[int, ...]) -> tuple:
                chosen = [head[i] for i in picked]
                tags = [s.tags for s in (target, *chosen)]
                counts = Counter(tags)
                odd = len(tags) > 2 and any(c == 1 for c in counts.values())
                return (
                    sum(s.surface != want for s in chosen),
                    odd and counts[tags[0]] == 1,
                    # If a singleton is unavoidable, avoid the baseline's
                    # giveaway: all the other options have identical tags.
                    odd and len(counts) == 2,
                    odd,
                    sum(picked),
                )

            # Try the best-ranked set and its single swaps, not every combination
            # (which grows combinatorially with num_options). One swap always keeps
            # the answer from standing alone when any set can; a lone wrong option
            # occasionally needs two and then stays.
            base = tuple(range(need))
            swaps = [
                tuple(sorted(set(base) - {out} | {spare}))
                for out in base
                for spare in range(need, len(head))
            ]
            best = min([base, *swaps], key=cost)
            distractors = [head[i] for i in best]

        options = [target, *distractors]
        rng.shuffle(options)

        questions.append(
            ClozeQuestion(
                menu=menu,
                section_idx=target.section_idx,
                item_idx=target.item_idx,
                options=tuple(item_of(o) for o in options),
                option_menu_ids=tuple(eligible[o.menu_idx].menu_id for o in options),
                answer_index=options.index(target),
                related_menu_ids=tuple(
                    sorted(eligible[i].menu_id for i in families[target.menu_idx])
                ),
            )
        )
        per_menu[target.menu_idx] += 1
        per_dish[dish] += 1
    questions.sort(key=lambda q: (q.menu.menu_id, q.section_idx, q.item_idx))
    return questions
