"""Classify inline section headers ("FAMILY STYLE MAINS", "Passed Canapés").

Spreadsheet exports often put section headers in the same cells as dishes. A header
tells us the course, how it is served, whether guests choose, and sometimes that the
items below aren't guest food at all (vendor meals, things the client brings).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..schema import Course, ItemRole, SelectionMode, ServiceStyle


@dataclass(frozen=True)
class HeaderInfo:
    course: Course
    service: ServiceStyle | None = None
    selection: SelectionMode = SelectionMode.all
    role: ItemRole = ItemRole.standard
    # "drop": items under it are not guest food the caterer served.
    # "attach": continues the previous section ("SERVED WITH", "INCLUDED IN ...").
    action: str = "section"


def _rx(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.IGNORECASE)


_KIDS = _rx(r"\b(kid(s['’]?|['’]s)?|children(['’]?s)?)[- ](menu|meals?)\b")
_BOXED_LUNCH = _rx(r"\bboxed[- ]lunch(es)?\b")

HEADER_WORDS = _rx(
    r"\b(small bites?|bites|h/?d'?s?|hors d'?oeuvres|canap[eé]s|amuse|passed|tray|stationa?r?y|"
    r"stations?|stationed|course|salads?|soups?|entr[eé]es?|mains?|sides?|desserts?|sweets|"
    r"buffet|family[- ]style|plated|pre-?set|seated|pre-?selected|pre-?ordered|choice of|"
    r"late night|snacks?|grazing|board|platter(ed|s)?|reception|delivery|pick ?up|to go|boxed|"
    r"boxes|lunch(es)?|dinner|brunch|breakfast|option|vegetarian|vegan|allergy|veg\.?|"
    r"cart|bar|pizza|pastas?|taco|carving|active|at the table|on the table|served with|"
    r"included in|included with|each box contains|client|vendor|invoice|sample menu|cheese|ice cream|"
    r"gelato|sundae|bowls|beverages|restaurant style|duet|pairing|tasting|activation|"
    r"kitchen|flatbreads|potatoes|breads)\b"
)

# Match whole phrases rather than adding dish words to the vocabulary:
# "Cheese Board" starts a section, but "Cheese Pizza" is a dish.
_DISPLAY_HEADER = _rx(
    r"(cheese|crudit[eé]s?|mezze) (board|station)|cheese course|raw bar"
)

MIXED_CASE_HEADER_VOCAB = frozenset(
    """
passed h d's hd's ds h/d's hors d'oeuvres canapes canapés amuse bouche small
bite bites tray stationary station stations stationed late night snack snacks
boxed box boxes lunch lunches dinner breakfast brunch buffet family style
family-style main course courses dessert desserts sweets salad salads soup first
second third fourth plated pre-set preset seated served sides side entree
entrees entrée entrées vegetarian vegan veg option options menu reception
welcome grazing board mini at on the table of choice pre-selected pre-ordered
alfresco al fresco included with continental to go pick up delivery and cocktail
hour active chef chef's pizza oven from cart bar platter platters plattered
pasta each ea soups pastas mains breads
""".split()
)

_SERVICE_RULES: list[tuple[re.Pattern, ServiceStyle]] = [
    (
        _rx(r"\b(boxed|boxes|delivery|pick ?up|to go|disposable|re-?heatable)\b"),
        ServiceStyle.drop_off,
    ),
    (
        _rx(r"\b(family[- ]style|at the table|on the table)\b"),
        ServiceStyle.family_style,
    ),
    (_rx(r"\b(buffet|al ?fresco)\b"), ServiceStyle.buffet),
    (_rx(r"\b(passed|tray)\b"), ServiceStyle.passed),
    (
        _rx(r"\b(stationary|grazing|board|platter(ed|s)?|display)\b"),
        ServiceStyle.display,
    ),
    (
        _rx(r"\b(stations?|stationed|active|cart|bar|kitchen|activation)\b"),
        ServiceStyle.stations,
    ),
    (
        _rx(
            r"\b(plated|pre-?set|seated|pre-?selected|pre-?ordered|restaurant style)\b"
        ),
        ServiceStyle.plated,
    ),
    (_rx(r"\breception\b"), ServiceStyle.reception),
]

# First match wins; order goes from most to least specific.
_COURSE_RULES: list[tuple[re.Pattern, dict]] = [
    (_rx(r"\b(vendor|invoice only)\b"), {"course": Course.other, "action": "drop"}),
    (
        _rx(r"\b(client to provide|provided by client)\b"),
        {"course": Course.other, "action": "drop"},
    ),
    (
        _rx(r"\b(served with|included (in|with)|each box contains)\b"),
        {"course": Course.other, "action": "attach"},
    ),
    (_KIDS, {"course": Course.kids, "role": ItemRole.kids}),
    (_BOXED_LUNCH, {"course": Course.main, "role": ItemRole.boxed_lunch}),
    (
        _rx(
            r"\b(veg\.?|vegetarian|vegan|allergy)[\w\s/&.-]*\b(entr[eé]e|option|opt|meal)\b|\bveg(etarian)?\s*opt|"
            r"\bspecial entr[eé]e\b"
        ),
        {"course": Course.main, "role": ItemRole.dietary_alternate},
    ),
    (_rx(r"\blate night\b"), {"course": Course.late_night}),
    (
        _rx(r"\b(desserts?|sweets|ice cream|gelato|sundae|affogato|cake)\b"),
        {"course": Course.dessert},
    ),
    (
        _rx(
            r"\b(small bites?|bites|h/?d'?s?|hors d'?oeuvres|canap[eé]s|amuse|snacks?)\b|^passed$"
        ),
        {"course": Course.hors_doeuvres},
    ),
    (_rx(r"\breception\b"), {"course": Course.hors_doeuvres}),
    (
        _rx(r"\b(grazing|board|cheese station|crudit[eé]s?|mezze)\b"),
        {"course": Course.display},
    ),
    (_rx(r"\bcheese course\b"), {"course": Course.cheese}),
    (_rx(r"\bsalads?\b"), {"course": Course.salad}),
    (_rx(r"\bsoups?\b"), {"course": Course.soup}),
    (_rx(r"\b(first course|pre-?set first)\b"), {"course": Course.appetizer}),
    (_rx(r"\bsecond course\b"), {"course": Course.appetizer}),
    (_rx(r"\b(third|fourth|duet) course\b"), {"course": Course.main}),
    (_rx(r"\b(sides?|potatoes)\b"), {"course": Course.side}),
    (_rx(r"\bbreads?\b"), {"course": Course.bread}),
    (_rx(r"\braw\s+bars?\b"), {"course": Course.raw_bar}),
    (_rx(r"\bpastas?\b(?!.*\bmains?\b)"), {"course": Course.pasta}),
    (_rx(r"\bbeverages\b"), {"course": Course.non_alcoholic}),
    (
        _rx(
            r"\b(entr[eé]es?|mains?|dinner|lunch(es)?|brunch|breakfast|buffet|stations?|bowls|"
            r"taco|carving|pizza|flatbreads|kitchen|activation|platters|boxed)\b"
        ),
        {"course": Course.main},
    ),
]

_GUEST_CHOICE = _rx(r"\b(choice of|pre-?selected|pre-?ordered)\b")
_TIME = re.compile(
    r"\(?\b\d{1,2}(:\d{2})?\s*(-|–)\s*\d{1,2}(:\d{2})?\)?|\(\d{1,2}:\d{2}\)"
)


# "Included with the Gyros Station" continues the section above, whatever its casing.
_CONTINUES = _rx(r"^(served with|included (in|with)|each box contains)\b")


# "@ 130 guests", "(at 120 guests)", "Priced at 85 guests." are counts, not names.
GUEST_COUNT = re.compile(
    r"\s*\(\s*(at|for)\s+\d+\s*guests\)"
    r"|\s*(@\s*|(priced\s+|based\s+)?(at|for)\s+)\d+\s*(guests|ppl|people)\b\.?",
    re.IGNORECASE,
)


# "@ 6pm", "6:30 PM"
_CLOCK = re.compile(r"\s*@?\s*\b\d{1,2}(:\d{2})?\s*[ap]m\b", re.IGNORECASE)


def clean_header(text: str) -> str:
    text = _CLOCK.sub("", GUEST_COUNT.sub("", _TIME.sub("", text)))
    return re.sub(r"\s+", " ", text).strip(" :-–!*#")


def _only_header_words(text: str) -> bool:
    words = [
        w for w in re.split(r"[\s/&+,.!-]+", text.lower()) if w and not w.isdigit()
    ]
    return bool(words) and all(w in MIXED_CASE_HEADER_VOCAB for w in words)


def _is_meal_header(text: str) -> bool:
    # "Kids Menu - Boxed Lunch" is all heading. In "Kids Meal: Mini Pizza
    # Platter", the word "Platter" alone doesn't make the rest a service label.
    service, found = _KIDS.subn("", text, count=1)
    if not found:
        service, found = _BOXED_LUNCH.subn("", text, count=1)
    if not found:
        return False
    service = service.strip(" :-–")
    service = re.sub(
        r"[- ](breakfast|brunch|lunch(es)?|dinner)$", "", service, flags=re.I
    )
    return not service or any(p.fullmatch(service) for p, _ in _SERVICE_RULES)


def looks_like_header(text: str, description: str = "") -> bool:
    """A header has header vocabulary and reads like a label, not a dish."""
    t = clean_header(text)
    if _is_meal_header(t) or _DISPLAY_HEADER.fullmatch(t):
        return True
    if not t or not HEADER_WORDS.search(t):
        return False
    # Dietary tags keep their own casing: "VEGAN PLATE (GF/Soy Free)" is all caps.
    letters = [c for c in re.sub(r"\([^()]*\)", "", t) if c.isalpha()]
    all_caps = bool(letters) and all(c.isupper() for c in letters)
    if all_caps or _CONTINUES.match(t):
        return True
    # A named platter with its own description is a dish in the current section.
    if description and t.lower().endswith(" platter"):
        return False
    # Mixed-case labels ("Passed Canapés", "Late Night Snack") use only header words, so
    # "Zorbleberry Moon Bar" and "Breakfast Zorble Buns" stay dishes.
    return _only_header_words(t)


def classify_header(text: str) -> HeaderInfo:
    t = clean_header(text)
    fields: dict = {"course": Course.other}
    for pattern, values in _COURSE_RULES:
        if pattern.search(t):
            fields = dict(values)
            break
    service = next((s for p, s in _SERVICE_RULES if p.search(t)), None)
    if fields["course"] is Course.display and service is None:
        service = ServiceStyle.display
    selection = (
        SelectionMode.guest_choice if _GUEST_CHOICE.search(t) else SelectionMode.all
    )
    return HeaderInfo(service=service, selection=selection, **fields)


_INLINE = re.compile(r"^(?P<head>.{4,}?)(?:\s[-–]|:|[-–]\s)(?P<rest>.+)$")


def _is_service_label(text: str) -> bool:
    """'PASSED' or 'SERVED AT STATION': how a course is served, naming no dish."""
    return _only_header_words(text) and any(p.search(text) for p, _ in _SERVICE_RULES)


def split_inline_header(title: str) -> tuple[str | None, str]:
    """'SALAD COURSE: Frisée' -> ('SALAD COURSE', 'Frisée')."""
    m = _INLINE.match(title)
    if not m or _is_meal_header(clean_header(title)):
        return None, title
    # A dash may be part of the label: "Kids Menu - Boxed Lunch: Wrap".
    label, _, dish = title.partition(":")
    if dish.strip() and _is_meal_header(clean_header(label)):
        return label.strip(), dish.strip()
    head, rest = m.group("head").strip(), m.group("rest").strip()
    if not rest:
        return None, title
    if _is_meal_header(clean_header(head)):
        return head, rest
    # "CANAPÉS - PASSED" is one header, not a header and a dish.
    if (
        head.isupper()
        and looks_like_header(head)
        and not _is_service_label(_CLOCK.sub("", rest))
    ):
        return head, rest
    return None, title
