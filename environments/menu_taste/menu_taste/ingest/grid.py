"""Import spreadsheets where each row is a menu of (title, description) column pairs.

Section headers sit in the same cells as dishes, e.g.

    | PASSED CANAPES | 4 included | Seared Scallop | romesco | SALAD COURSE: Frisée (V/GF) | ...

This walks each row left to right, starts a new section at every header, and turns the
remaining cells into dishes. No model is involved, so nothing leaves the machine.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path

from ..schema import (
    Course,
    Dietary,
    EventType,
    Item,
    ItemRole,
    MealPeriod,
    Menu,
    MenuKind,
    Season,
    Section,
    SelectionMode,
    ServiceStyle,
    SourceRef,
)
from .headers import (
    GUEST_COUNT,
    classify_header,
    clean_header,
    looks_like_header,
    split_inline_header,
)
from .redact import redact_menu

DIET_TOKENS = {
    **dict.fromkeys(["V", "VEG", "VEGETARIAN"], Dietary.vegetarian),
    **dict.fromkeys(["VG", "VEGAN"], Dietary.vegan),
    **dict.fromkeys(["GF", "GLUTEN FREE"], Dietary.gluten_free),
    **dict.fromkeys(["DF", "DAIRY FREE"], Dietary.dairy_free),
    **dict.fromkeys(["NF", "NUT FREE"], Dietary.nut_free),
}
# Tags with no schema field; stripped from the name. "AF" marks the allergy-friendly
# plate served in place of the menu's dish, so the item becomes a dietary alternate.
IGNORED_DIET_TOKENS = {"AF", "GARLIC", "GARLIC FREE", "SOY FREE"}
_PARENS = re.compile(r"\s*\(([^()]*)\)")
_BREAD = re.compile(
    r"(?<!flat )(?<!flat)\b(bread|breads|baguettes?|focaccia|dinner rolls|epi|sourdough|levain|ciabatta)\b"
    r"(?!\s*(pudding|crumb|salad|crostini|crisp))",
    re.IGNORECASE,
)
# Placeholders and tasting-only extras weren't part of the served menu.
_PLACEHOLDER = re.compile(r"\btbd\b|\btasting only\b|\bnot priced in\b", re.IGNORECASE)
_LEADING_NOTE = re.compile(r"^\s*\([^)]*\)\s*")
_CLIENT_PROVIDED = re.compile(
    r"\b(provided by (?!(the )?(chef|kitchen)\b)|client[- ]provid|(client|couple|host) (to|will) "
    r"(provide|source|bring))",
    re.IGNORECASE,
)
# A special plate for one person ("(BRIDE ONLY)") is an alternate, not part of the menu.
_ONE_PERSON = re.compile(
    r"\s*\((bride|groom|couple|host|dj|officiant)s?\s+only\)", re.IGNORECASE
)
_NOT_GUEST_FOOD = re.compile(
    r"\b(staff|vendor|crew) (meals?|buffet)\b|\binvoice only\b|\bgift tote\b|\braffle\b",
    re.IGNORECASE,
)
_ALLERGY_FRIENDLY = re.compile(r"\((?:[^()]*[/,&+]\s*)?AF\s*(?:[/,&+][^()]*)?\)")
# Service notes, not dishes: "Olive Oil on Each Table", "CANAPÉS: TERRACE 6pm",
# "accompaniments" under a station.
_TABLE_NOTE = re.compile(
    r"\s*\b(to share\s+)?(on|at)\s+(the\s+|each\s+|ea\.\s*|all\s+)?(dining\s+|guest\s+)?"
    r"tables?\b(\s+as guests are (sat|seated))?[.\s]*([-–:]\s*)?",
    re.IGNORECASE,
)
_CONDIMENT = re.compile(r"^((whipped|cultured|salted) )?(butter|olive oil|evoo)$", re.I)
_TIMING = re.compile(r"@\s*\d|\b\d{1,2}(:\d{2})?\s*[ap]m\b", re.IGNORECASE)
_ACCOMPANIMENTS = re.compile(
    r"^(accompaniments?|toppings?|condiments?|garnish(es)?|fixings)\b", re.IGNORECASE
)
_PICK_COUNT = re.compile(
    r"\b(?:choose|choice of|selection of|select|up to|pick)\s*(?:up to\s*)?(\d+)|\b(\d+)\s+included\b",
    re.IGNORECASE,
)
_SIDE_DISH = re.compile(
    r"\b(potato(es)?|fingerlings?|gratin|rice pilaf|pilaf|polenta|fries|mashed|succotash|"
    r"collard greens)\b",
    re.IGNORECASE,
)
_PROTEIN = re.compile(
    r"\b(chicken|beef|filet|steak|strip|tri ?tip|short ribs?|pork|lamb|salmon|cod|halibut|fish|"
    r"shrimp|duck|tofu|bass|trout|scallops?|tenderloin|brisket|porchetta|sausage|meatballs?)\b",
    re.IGNORECASE,
)
_PASTA = re.compile(
    r"\b(pasta|penne|farfalle|rigatoni|tortellini|ravioli|gnocchi|gnocchetti|orecchiette|"
    r"cavatelli|cavatappi|bucatini|lasagna|gemelli|fusilli|linguine|spaghetti|pappardelle|"
    r"tagliatelle|campanelle)\b",
    re.IGNORECASE,
)
# With a protein, words that make a tart, cake, or pie savory ("Onion & Comté Tart").
_SAVORY = (
    r"tomato|ch[eè]vre|goat cheese|blue cheese|brie|camembert|gruy[eè]re|parmesan|"
    r"pecorino|fontina|cheddar|feta|chanterelle|mushroom|fava|onion|leek|shallot|garlic|"
    r"pancetta|bacon|prosciutto|guanciale|chorizo|crab|polenta|risotto|lentil|edam[ae]me|"
    r"edaname|shishito|potato|pizz|white pie|salami|soppressata|pepperoni"
)
_DESSERT = re.compile(
    rf"^(?!.*(\b({_SAVORY})|{_PROTEIN.pattern})).*\b(cookies?|brownies?|blondies?|tarts?|cakes?|cupcakes?|"
    r"pies?|crisp|cobbler|eclairs?|mousse|panna cotta|cheesecakes?|macarons?|truffles|"
    r"pot de cr[eè]me|crumb bar|curd bar|sundae|gelato|ice cream|affogato|sorbet|"
    r"tira ?misu|bark|rocky road)\b",
    re.IGNORECASE,
)
# Desserts that stand alone as a station, wherever the export put them.
_DESSERT_STATION = re.compile(r"\b(sundae|gelato|ice cream|affogato|sorbet)\b", re.I)
_LATE_NIGHT = re.compile(r"^late night\b", re.IGNORECASE)
# Stations and bars are staffed tables, not bites on a tray.
_STATION_DISH = re.compile(r"\bstation\b|\bbar\b|^active\b", re.IGNORECASE)
_RAW_BAR = re.compile(r"\braw bar\b|\boysters?\b", re.IGNORECASE)
# "FOURTH COURSE" says where a dish falls, not what it is.
_NUMBERED_COURSE = re.compile(r"\b(first|second|third|fourth|fifth) course\b", re.I)
_MOVABLE = {Course.salad, Course.soup, Course.dessert, Course.other}
_SEPARATE_MEALS = {ItemRole.boxed_lunch, ItemRole.kids}
# For sections whose header names no course ("SERVED FAMILY STYLE"), read the dish.
_ITEM_COURSE = [
    (
        re.compile(
            r"\b(potato|potatoes|fries|gratin|rice|polenta|succotash|beans|vegetables|veggies|brussels|carrots|broccolini|corn|mac and cheese|mac & cheese)\b",
            re.IGNORECASE,
        ),
        Course.side,
    ),
    (
        re.compile(
            r"\b(salad|caesar|(?<!collard )greens|slaw|chicories|romaine|little gems?)\b",
            re.IGNORECASE,
        ),
        Course.salad,
    ),
    (re.compile(r"\b(soup|bisque|chowder|gazpacho)\b", re.IGNORECASE), Course.soup),
    (
        re.compile(
            r"\b(board|charcuterie|crudit[eé]s?|cheese (and|&) salumi|snack table|mezze)\b",
            re.IGNORECASE,
        ),
        Course.display,
    ),
    (_PASTA, Course.pasta),
    (_DESSERT, Course.dessert),
    # Snacks packed with a boxed lunch are not a course.
    (
        re.compile(
            r"\b(nuts|cashews|almonds|pecans|walnuts|peanuts|popcorn|chips|pretzels)$",
            re.IGNORECASE,
        ),
        Course.other,
    ),
]
_BOARD = re.compile(r"\b(boards?|platters?|grazing table)\b", re.IGNORECASE)
_STATION_ITEM = re.compile(r"\bstation\b", re.IGNORECASE)
_ALLERGY_HEADER = re.compile(
    r"^allergy[- ]friendly (meal|entr[eé]e|option)\b", re.IGNORECASE
)
_CATALOG = re.compile(r"\btasting \d", re.IGNORECASE)  # "choose N": by item count
_SAMPLE = re.compile(r"\bsample menu\b", re.IGNORECASE)
_JUNK = re.compile(r"^[\W_]*$|^.{0,2}$")


def parse_dietary(name: str) -> tuple[str, list[Dietary]]:
    """'Brownies (GF/VG)' -> ('Brownies', [gluten_free, vegan])."""
    tags: list[Dietary] = []

    def repl(m: re.Match) -> str:
        tokens = [
            t.strip().upper()
            for t in re.split(r"[/,&+]|\band\b", m.group(1))
            if t.strip()
        ]
        known = [DIET_TOKENS[t] for t in tokens if t in DIET_TOKENS]
        ignored = [t for t in tokens if t in IGNORED_DIET_TOKENS]
        if tokens and len(known) + len(ignored) == len(tokens):
            tags.extend(k for k in known if k not in tags)
            return ""
        if known and len(known) >= 2:
            tags.extend(k for k in known if k not in tags)
            return ""
        return m.group(0)

    cleaned = _PARENS.sub(repl, name)

    def star(m: re.Match) -> str:  # "Citrus Salad *GF"
        tag = DIET_TOKENS.get(m.group(1).upper())
        if tag and tag not in tags:
            tags.append(tag)
        return ""

    cleaned = re.sub(r"\s*\*\s*(GF|VG|V|DF|NF)\b", star, cleaned, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", cleaned).strip(" ,;-"), tags


def load_scrub_terms(path: str | Path | None) -> list[re.Pattern]:
    """One name per line (business, supplier, venue); '#' starts a comment."""
    if not path:
        return []
    terms = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        term = line.split("#", 1)[0].strip()
        if term:
            terms.append(re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", re.IGNORECASE))
    return terms


def scrub_names(text: str | None, terms: list[re.Pattern]) -> str | None:
    if not text:
        return text
    for term in terms:
        text = term.sub("", text)
    text = re.sub(r"\s*,\s*(,\s*)+", ", ", text)
    text = re.sub(r"\(\s*\)|\s{2,}", " ", text)
    text = re.sub(r"\b(by|from|with)\s*([,;.]|$)", r"\2", text)
    return text.strip(" ,;:-–") or None


def _event_hints(texts: list[str]) -> dict:
    blob = " ".join(texts).lower()
    hints: dict = {}
    if "wedding" in blob:
        hints["event_type"] = EventType.wedding
    elif "rehearsal" in blob:
        hints["event_type"] = EventType.rehearsal_dinner
    if "christmas" in blob or "holiday" in blob:
        hints.setdefault("event_type", EventType.holiday_party)
        hints["season"] = Season.winter
        if "christmas" in blob:
            hints["month"] = 12
    elif "thanksgiving" in blob:
        hints.update(season=Season.fall, month=11)
    for word, period in (
        ("brunch", MealPeriod.brunch),
        ("breakfast", MealPeriod.breakfast),
        ("lunch(es)?", MealPeriod.lunch),
        ("dinner", MealPeriod.dinner),
    ):
        if re.search(rf"\b{word}\b", blob):
            hints["meal_period"] = period
            break
    return hints


def _menu_service(sections: list[Section], drop_off: bool) -> ServiceStyle:
    if drop_off:
        return ServiceStyle.drop_off
    main = {s.service for s in sections if s.course is Course.main and s.service}
    if len(main) == 1:
        return main.pop()
    if len(main) > 1:
        return ServiceStyle.mixed
    styles = Counter(s.service for s in sections if s.service)
    if not styles:
        return ServiceStyle.unknown
    if set(styles) <= {
        ServiceStyle.passed,
        ServiceStyle.display,
        ServiceStyle.stations,
    }:
        return ServiceStyle.reception
    return styles.most_common(1)[0][0]


def _misplaced(
    section: Section, name: str
) -> tuple[Course, ServiceStyle | None] | None:
    """The (course, service) of a dish its header got wrong, or None."""
    if _LATE_NIGHT.match(name):
        if section.course is Course.late_night:
            return None
        return Course.late_night, section.service
    if section.course is Course.dessert:
        if _PASTA.search(name):
            return Course.pasta, None
        return (Course.main, None) if _PROTEIN.search(name) else None
    station = _STATION_ITEM.search(name) or _DESSERT_STATION.search(name)
    if _DESSERT.search(name) and (
        section.course is Course.hors_doeuvres or _DESSERT_STATION.search(name)
    ):
        return Course.dessert, ServiceStyle.stations if station else section.service
    if section.service is ServiceStyle.passed and _STATION_DISH.search(name):
        course = Course.raw_bar if _RAW_BAR.search(name) else section.course
        return course, ServiceStyle.stations
    return None


def _dish_follows(pairs: list[tuple[str, str]], index: int) -> bool:
    for title, desc in pairs[index + 1 :]:
        title = title.strip()
        if not title or _ACCOMPANIMENTS.match(title):
            continue
        head, _ = split_inline_header(title)
        return not (
            head
            or _STATION_ITEM.search(title)
            or looks_like_header(title, desc.strip())
        )
    return False


def parse_row(
    pairs: list[tuple[str, str]], *, menu_id: str, scrub: list[re.Pattern] | None = None
) -> tuple[Menu | None, list[str]]:
    """Turn one spreadsheet row into a menu. Returns (menu or None, warnings)."""
    scrub = scrub or []
    warnings: list[str] = []
    sections: list[Section] = []
    current: Section | None = None
    dropping = False
    role = ItemRole.standard
    kind = MenuKind.event
    drop_off = False
    header_texts: list[str] = []
    meal_headers: list[str] = []
    notes: list[str] = []
    pick_counts: dict[int, int] = {}
    marked_alternates: set[int] = set()  # "(AF)" or "(HOST ONLY)" on the dish itself

    def start(header: str, description: str = "", inherit_course: bool = False) -> None:
        nonlocal current, dropping, role, kind, drop_off
        info = classify_header(header)
        # "BOXED LUNCHES" followed immediately by "PRE-ORDERED ENTREES"
        # describes the choice inside the box, not a new plated meal.
        if (
            current is not None
            and not current.items
            and current.service is ServiceStyle.drop_off
            and role in _SEPARATE_MEALS
            and info.role is ItemRole.standard
            and re.match(r"pre-?(ordered|selected)\b", header, re.I)
        ):
            info = replace(
                info, course=current.course, service=current.service, role=role
            )
        if (
            inherit_course
            and current is not None
            and info.course in (Course.main, Course.other)
        ):
            info = replace(
                info,
                course=current.course,
                service=info.service or ServiceStyle.stations,
                role=role if role in _SEPARATE_MEALS else info.role,
            )
        # A separate boxed lunch or kids' menu doesn't turn a plated dinner into lunch.
        if info.role in _SEPARATE_MEALS:
            meal_headers.append(header)
        else:
            header_texts.append(header)
            if info.service is ServiceStyle.drop_off:
                drop_off = True
        if _CATALOG.search(header) or _CATALOG.search(description):
            kind = MenuKind.catalog
        if info.action == "attach":
            return
        dropping = info.action == "drop"
        if dropping:
            return
        role = info.role
        current = Section(
            course=info.course,
            heading=clean_header(header) or None,
            service=info.service,
            selection=info.selection,
            items=[],
        )
        sections.append(current)
        if description:
            notes.append(f"{current.heading}: {description}")
            m = _PICK_COUNT.search(description)
            if m:
                pick_counts[id(current)] = int(m.group(1) or m.group(2))

    for index, (raw_title, raw_desc) in enumerate(pairs):
        title, desc = GUEST_COUNT.sub("", raw_title).strip(), raw_desc.strip()
        if _JUNK.match(title) and _JUNK.match(desc):
            continue
        if _SAMPLE.search(title):
            kind = MenuKind.sample if kind is MenuKind.event else kind
            continue
        if not title:
            warnings.append(f"description without a dish: {desc[:40]!r}")
            continue
        head, rest = split_inline_header(title)
        if head and _TIMING.search(rest):
            start(head)
            notes.append(rest)  # "CANAPÉS: TERRACE @ 6pm"
            continue
        if head:
            start(head)
            title = rest
        elif _ALLERGY_HEADER.match(title) or looks_like_header(
            title, desc if index else ""
        ):
            start(title, desc)
            continue
        elif _STATION_ITEM.search(title) and _dish_follows(pairs, index):
            # "Ramen Station" followed by "Shoyu Ramen" names the station its
            # dishes are served from; it is a sub-header, not a dish. A station with
            # nothing listed after it ("Gelato Station") is the dish.
            start(title, desc, inherit_course=True)
            continue
        if dropping:
            continue
        if _TABLE_NOTE.search(title):  # "Olive Oil on Each Table"
            title = _TABLE_NOTE.sub(" ", title).strip(" -–:.")
        if (
            title.startswith("*")  # "*vegan option for the band"
            or _ACCOMPANIMENTS.match(title)
            or _CONDIMENT.match(title)
        ):
            notes.append(" ".join(filter(None, [title.lstrip("* "), desc])))
            continue
        if _NOT_GUEST_FOOD.search(title) or _PLACEHOLDER.search(f"{title} {desc}"):
            continue
        if _CLIENT_PROVIDED.search(f"{title} {desc}"):
            header_texts.append(title)  # "Wedding Cake provided by client" is a hint
            continue
        item_role = role
        marked = bool(_ALLERGY_FRIENDLY.search(title) or _ONE_PERSON.search(title))
        if marked and role not in _SEPARATE_MEALS:
            item_role = ItemRole.dietary_alternate
        title = _ONE_PERSON.sub("", title)
        name, dietary = parse_dietary(_LEADING_NOTE.sub("", title))
        desc, desc_tags = parse_dietary(desc)
        dietary += [t for t in desc_tags if t not in dietary]
        name = scrub_names(name, scrub)
        if not name:
            continue
        item = Item(
            name=name,
            description=scrub_names(desc, scrub) or None,
            dietary=dietary,
            role=item_role,
        )
        if marked:
            marked_alternates.add(id(item))
        if current is None:
            current = Section(course=Course.other, items=[])
            sections.append(current)
        current.items.append(item)

    # "Choose 4" over a list of eight is a proposal; over a list of four, it's the choice.
    for section in sections:
        count = pick_counts.get(id(section))
        if count and len(section.items) > count:
            section.selection = SelectionMode.host_choice
            section.select_count = count
            kind = MenuKind.catalog

    def split_off(section: Section, at: int, items: list[Item], **update) -> None:
        """Move ``items`` out of ``section`` into a new section at ``at``."""
        section.items = [i for i in section.items if i not in items]
        update = {
            "heading": None,
            "items": items,
            "selection": SelectionMode.all,
            **update,
        }
        sections.insert(at, section.model_copy(update=update))

    # A dish that names its course ("... Salad", "... Brownies") under an entrée header
    # usually means the export lost a header (boxed lunches list everything in a row).
    for section in [s for s in sections if s.course is Course.main]:
        moved: dict[Course, list[Item]] = {}
        for item in section.items:
            if _PROTEIN.search(item.name):
                continue
            course = next(
                (c for rx, c in _ITEM_COURSE if c in _MOVABLE and rx.search(item.name)),
                None,
            )
            if course:
                moved.setdefault(course, []).append(item)
        numbered = _NUMBERED_COURSE.search(section.heading or "")
        if moved and (numbered or sum(map(len, moved.values())) < len(section.items)):
            at = sections.index(section) + 1
            for k, (course, items) in enumerate(moved.items()):
                split_off(section, at + k, items, course=course)

    # Sides listed among the entrées ("Potato Pavé") are sides.
    for section in [s for s in sections if s.course is Course.main]:
        sides = [
            it
            for it in section.items
            if _SIDE_DISH.search(it.name) and not _PROTEIN.search(it.name)
        ]
        if sides and len(sides) < len(section.items):
            split_off(section, sections.index(section) + 1, sides, course=Course.side)

    # Boards and platters listed under a passed header ("PASSED CANAPES ... Cheese
    # Board") sit on a table, not a tray: they are a display.
    for section in [s for s in sections if s.service is ServiceStyle.passed]:
        boards = [it for it in section.items if _BOARD.search(it.name)]
        if boards:
            split_off(
                section,
                sections.index(section) + 1,
                boards,
                course=Course.display,
                service=ServiceStyle.display,
            )

    # Sections with no course in their header get one per dish, when the dish says it.
    resolved: list[Section] = []
    for section in sections:
        if section.course is not Course.other:
            resolved.append(section)
            continue
        groups: dict[Course, list[Item]] = {}
        for item in section.items:
            course = next(
                (c for rx, c in _ITEM_COURSE if rx.search(item.name)), Course.other
            )
            groups.setdefault(course, []).append(item)
        for course, items in groups.items():
            resolved.append(
                section.model_copy(update={"course": course, "items": items})
            )
    sections = resolved

    # Dishes filed under the wrong header: a late-night station after the desserts, a
    # dessert station after the mains, pasta in the dessert list, a bar among passed bites.
    for section in list(sections):
        moves: dict[tuple, list[Item]] = {}
        for item in section.items:
            if dest := _misplaced(section, item.name):
                moves.setdefault(dest, []).append(item)
        at = sections.index(section) + 1
        for k, ((course, service), items) in enumerate(moves.items()):
            split_off(section, at + k, items, course=course, service=service)
            if course in (Course.dessert, Course.late_night):
                for item in items:  # a dessert after "VEGAN OPTION" isn't its alternate
                    if (
                        item.role is ItemRole.dietary_alternate
                        and id(item) not in marked_alternates
                    ):
                        item.role = ItemRole.standard

    # House bread served with a course is its own course, not a main or a salad.
    breads = []
    for section in sections:
        keep = []
        for item in section.items:
            if (
                section.course is not Course.bread
                and item.role not in _SEPARATE_MEALS
                and _BREAD.search(item.name)
            ):
                breads.append(item.model_copy(update={"role": ItemRole.standard}))
            else:
                keep.append(item)
        section.items = keep
    sections = [s for s in sections if s.items]
    if breads:
        sections.append(Section(course=Course.bread, items=breads))
    if not sections:
        return None, warnings

    primary = [
        s for s in sections if any(i.role not in _SEPARATE_MEALS for i in s.items)
    ]
    if drop_off:  # "pre-ordered" in a delivery means drop-off, not plated
        for section in primary:
            if section.service is ServiceStyle.plated:
                section.service = None

    hints = _event_hints(header_texts if primary else header_texts + meal_headers)
    menu = Menu(
        menu_id=menu_id,
        kind=kind,
        service=_menu_service(primary or sections, drop_off),
        sections=sections,
        notes=[scrub_names(n, scrub) for n in notes if scrub_names(n, scrub)],
    )
    for key, value in hints.items():
        setattr(menu.event, key, value)
    for section in menu.sections:
        section.heading = scrub_names(section.heading, scrub)
    menu = redact_menu(menu)
    menu.warnings = warnings + menu.warnings
    return menu, warnings


def read_grid(
    path: str | Path, *, pair_columns: int | None = None
) -> list[tuple[int, int, list[tuple[str, str]]]]:
    """(sheet number from 1, row number, pairs) for every non-empty row of every sheet."""
    from openpyxl import load_workbook

    wb = load_workbook(path, read_only=True, data_only=True)
    rows = []
    for sheet_no, ws in enumerate(wb.worksheets, 1):
        for row_no, values in enumerate(ws.iter_rows(values_only=True), 1):
            cells = ["" if v is None else str(v).strip() for v in values]
            width = pair_columns * 2 if pair_columns else len(cells) + len(cells) % 2
            cells += [""] * (width - len(cells))
            pairs = [(cells[i], cells[i + 1]) for i in range(0, width, 2)]
            if any(a or b for a, b in pairs):
                rows.append((sheet_no, row_no, pairs))
    return rows


def import_grid(
    path: str | Path,
    *,
    scrub_file: str | Path | None = None,
    pair_columns: int | None = None,
) -> tuple[list[Menu], dict]:
    data = Path(path).read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    scrub = load_scrub_terms(scrub_file)
    menus: list[Menu] = []
    seen: dict[tuple, int] = {}
    report = Counter()
    for sheet_no, row_no, pairs in read_grid(path, pair_columns=pair_columns):
        key = tuple((a.lower(), b.lower()) for a, b in pairs if a or b)
        if key in seen:
            report["exact duplicate rows skipped"] += 1
            continue
        seen[key] = row_no
        # Only later sheets name theirs, so single-sheet imports keep their IDs.
        sheet = f"-s{sheet_no}" if sheet_no > 1 else ""
        menu_id = f"{sha[:8]}{sheet}-r{row_no}"
        menu, _ = parse_row(pairs, menu_id=menu_id, scrub=scrub)
        if menu is None:
            report["rows with no dishes"] += 1
            continue
        menu.source = SourceRef(
            sha256=sha,
            media_type="application/vnd.ms-excel.grid",
            index_in_source=row_no,
        )
        report[f"kind: {menu.kind.value}"] += 1
        menus.append(menu)
    return menus, dict(report)
