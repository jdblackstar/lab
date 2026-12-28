"""Remove prices and contact details; flag anything that might identify a client.

The extractor is told to leave these out, and this pass catches what it misses. Prices
and contact details are unambiguous, so they're removed. Names and events ("the Smith
wedding") are too easy to confuse with dish names ("Beef Wellington"), so they're only
flagged for a person to review.
"""

from __future__ import annotations

import re

from ..schema import Menu

_UNIT = r"(?:\s*(?:\+\+|pp|p/p|/\s*(?:person|guest|pp|piece|pc|dozen|doz|bottle|box|couple|plate|tray|head)|per\s+(?:person|guest|piece|dozen|serving|platter|tray|bottle|box|couple|plate|head)|each|ea\.?))?"
PRICE_PATTERNS = [
    re.compile(r"[$£€]\s?\d[\d,]*(?:\.\d{1,2})?" + _UNIT, re.IGNORECASE),
    re.compile(r"\b\d[\d,]*(?:\.\d{2})?\s?(?:USD|dollars)\b" + _UNIT, re.IGNORECASE),
    re.compile(
        r"\b\d+(?:\.\d{2})?\s*(?:pp|p/p|/\s*(?:person|guest|pp|piece|pc|dozen|doz|bottle|box|couple|plate|tray|head)|per\s+(?:person|guest|piece|dozen|serving|platter|tray|bottle|box|couple|plate|head)|each|ea\.?)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b\d+(?:\.\d{2})?\s?\+\+"),  # "125++" = plus tax and service
    re.compile(r"\bmarket\s+price\b|\(\s*MP\s*\)|\bMP\b|\bM\.P\.(?!\w)", re.IGNORECASE),
    # A bare decimal amount at the end of any line ("Burrata ... 14.50").
    re.compile(r"(?:\s*[|·•]\s*|\s+)\d{1,4}\.\d{2}\s*$", re.MULTILINE),
    # A bare decimal amount mid-text ("Ribeye steak, 85.00, with fries").
    re.compile(r"(?:\s*[|·•,;]\s*|\s+)\d{1,4}\.\d{2}(?!\.?\d)"),
    # Symbol after the amount ("Pasta 12€", German "12,50 €").
    re.compile(r"\b\d[\d,]*(?:[.,]\d{1,2})?\s?[$£€](?!\w)"),
]
CONTACT_PATTERNS = [
    re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\b"),  # any word@word address
    re.compile(r"(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b"),
    re.compile(r"\+\d[\d\s.-]{7,}\b"),  # international numbers
    re.compile(r"(?<!\d)\d{3}[\s.-]\d{4}(?!\d)"),  # 7-digit local "555-0134"
    re.compile(r"(?<!\d)\d{7}(?!\d)"),  # bare 7 digits "5550134"
    re.compile(r"\b(?:ext\.?|x)\s?\d{3,4}\b", re.IGNORECASE),  # "x1234", "ext. 204"
    re.compile(r"\bhttps?://\S+|\bwww\.\S+", re.IGNORECASE),
    re.compile(r"(?<![\w@.-])[\w-]+\.[A-Za-z]{2,}(?:\.[A-Za-z]{2,})*\b"),  # bare domains
]

_MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?"
    r"|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
)
# An exact date with a year is as unambiguous as a price, so it is removed too.
DATE_PATTERNS = [
    # "June 14, 2025", "Oct. 21 2025", "JUNE 14TH, 2025"
    re.compile(rf"\b{_MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}\b", re.IGNORECASE),
    # "14 June 2025", "21 Oct. 2025"
    re.compile(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTH},?\s+\d{{4}}\b", re.IGNORECASE),
    # "10/21/2025", "10-21-2025", "10.21.2025", "10/21-2025" (separators may differ),
    # two-digit years for every separator ("10.21.25", "10-21-25")
    re.compile(r"\b\d{1,2}[/.\-]\d{1,2}[/.\-](?:\d{4}|\d{2})\b"),
    re.compile(r"\b\d{4}[/.\-]\d{1,2}[/.\-]\d{1,2}\b"),  # ISO with any separator
    # apostrophe years: "Oct. 21 '25", "21 Oct '25"
    re.compile(rf"\b{_MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+'\d{{2}}\b", re.IGNORECASE),
    re.compile(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTH},?\s+'\d{{2}}\b", re.IGNORECASE),
]


def _i(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.IGNORECASE)


FLAG_PATTERNS = [
    (re.compile(r"\b(?:Mr|Mrs|Ms|Mx|Dr)\.?\s+[A-Za-z'’-]+", re.IGNORECASE), "honorific + name"),
    (
        _i(
            r"\b[A-Z][a-z]+\s*(?:&|and)\s*[A-Z][a-z]+(?:'s)?\s+(?:wedding|reception|dinner|party|celebration)"
        ),
        "couple's names",
    ),
    (
        re.compile(
            r"(?i)\b(?:the\s+)?"
            r"(?!garden\b|spring\b|summer\b|autumn\b|fall\b|winter\b|seaside\b|barn\b|harvest\b|rooftop\b|office\b|holiday\b"
            r"|cocktail\b|benefit\b|corporate\b|mediterranean\b|rehearsal\b|anniversary\b|graduation\b|retirement\b"
            r"|birthday\b|chicken\b|beef\b|pork\b|fish\b|salmon\b|steak\b|pasta\b|salad\b|soup\b|dessert\b|cake\b"
            r"|wedding\b|reception\b|dinner\b|party\b|celebration\b|gala\b|brunch\b|lunch\b|supper\b"
            r"|at\b|of\b|in\b|for\b|to\b|with\b|on\b|by\b|from\b)"
            r"[a-z]+(?:[-\s](?!at\b|of\b|in\b|for\b|to\b|with\b|on\b|by\b|from\b)[a-z]+)?\s+(?:wedding|reception|dinner|party|celebration|gala|brunch|lunch|supper|bar mitzvah|bat mitzvah)\b"
        ),
        "family name",
    ),
    (_i(r"\b(?:wedding|marriage|celebration|memorial)\s+of\b"), "names an honoree"),
    (_i(r"\bin\s+(?:honou?r|memory)\s+of\b"), "names an honoree"),
    (
        _i(
            r"\b[A-Z][a-z]+'s\s+(?:\d+\w*\s+)?(?:birthday|wedding|retirement|bar mitzvah|bat mitzvah|graduation|party)"
        ),
        "names an honoree",
    ),
    (
        re.compile(
            r"\b\d{1,5}\s+[A-Za-z][\w.'’-]*(?:\s+[A-Za-z][\w.'’-]*)*\s+(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr|Place|Pl)\b",
            re.IGNORECASE,
        ),
        "street address",
    ),
    (
        re.compile(r"\b(?:Inc|LLC|Corp|Corporation|Foundation|Associates)\b", re.IGNORECASE),
        "organization name",
    ),
    (
        _i(r"\b(?:invoice|deposit|gratuity|service charge|tax|subtotal|total)\b"),
        "billing language",
    ),
    (_i(r"\b\w+\s*\(\s*at\s*\)"), "obfuscated email"),
    (_i(r"\b\w+\s+dot\s+\w+(?:\s+dot\s+\w+)*\s+at\b"), "obfuscated email"),
    (_i(rf"\b{_MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?\b"), "exact date without year"),
    (_i(rf"\b{_MONTH}\s+\d{{4}}\b"), "exact date without year"),
]


def scrub(text: str) -> tuple[str, int]:
    """Remove prices, contact details and exact dates. Returns the cleaned text and removal count."""
    count = 0
    for pattern in PRICE_PATTERNS + CONTACT_PATTERNS + DATE_PATTERNS:
        text, n = pattern.subn("", text)
        count += n
    text = re.sub(r"\s{2,}", " ", text).strip(" ,;|·•-–—")
    return text, count


def flags(text: str) -> list[str]:
    return [label for pattern, label in FLAG_PATTERNS if pattern.search(text)]


def redact_menu(menu: Menu) -> Menu:
    """Return a copy with prices/contacts removed and review warnings attached."""
    menu = menu.model_copy(deep=True)
    removed = 0
    warnings: list[str] = []

    def clean(value: str | None, where: str) -> str | None:
        nonlocal removed
        if not value:
            return value
        out, n = scrub(value)
        removed += n
        for label in flags(out):
            warnings.append(f"review {where}: {label}: {out!r}")
        return out or None

    menu.title = clean(menu.title, "title")
    menu.caterer = clean(menu.caterer, "caterer")
    menu.notes = [n for n in (clean(n, "note") for n in menu.notes) if n]
    for section in menu.sections:
        section.heading = clean(section.heading, "heading")
        for item in section.items:
            item.name = clean(item.name, "item name") or ""
            item.description = clean(item.description, f"description of {item.name!r}")
            item.pairing = clean(item.pairing, f"pairing for {item.name!r}")
        # A name that was nothing but a price or contact is not a dish.
        section.items = [item for item in section.items if item.name]
    # Warnings that arrived with the menu (JSON input, grid rows) are scrubbed too.
    incoming: list[str] = []
    for w in menu.warnings:
        out_w, n = scrub(w)
        removed += n
        if not out_w:
            continue
        incoming.append(out_w)
        for label in flags(out_w):
            warnings.append(f"review warning: {label}: {out_w!r}")
    if removed:
        warnings.insert(0, f"removed {removed} price/contact/date fragment(s)")
    menu.warnings = list(dict.fromkeys(incoming + warnings))
    return menu
