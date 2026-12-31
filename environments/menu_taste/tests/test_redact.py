import pytest
from menu_taste.ingest.redact import flags, redact_menu, scrub
from menu_taste.schema import Menu


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Seared scallops $18", "Seared scallops"),
        ("Beef tenderloin crostini $4.50 per piece", "Beef tenderloin crostini"),
        ("Plated dinner 125++", "Plated dinner"),
        ("Raw bar 32 per person", "Raw bar"),
        ("Burrata, peaches · 14.00", "Burrata, peaches"),
        ("Lobster (MP)", "Lobster"),
        ("Questions? events@example.com or (212) 555-0199", "Questions? or"),
    ],
)
def test_scrub_removes_prices_and_contacts(text, expected):
    assert scrub(text)[0] == expected


@pytest.mark.parametrize(
    "dish",
    [
        "72-hour short rib",
        "Five-spice duck breast",
        "1/2 dozen Kumamoto oysters",
        "Tomato salad, 3 ways",
        "Chocolate 70% torte",
        "Dry-aged 40 days ribeye",
        "Pork 1.25 lb",
        "Caviar 1.25oz",
        "Wine 12.50%",
    ],
)
def test_scrub_keeps_numbers_that_belong_to_dishes(dish):
    assert scrub(dish) == (dish, 0)


@pytest.mark.parametrize("dish", ["St.Louis ribs", "Coquilles St.Jacques"])
def test_dish_abbreviations_are_not_domains(dish):
    for text in (dish, dish.upper(), dish.lower()):
        assert scrub(text) == (text, 0)


@pytest.mark.parametrize(
    "text",
    [
        "The Goldberg Wedding",
        "Sarah & James's wedding dinner",
        "In honor of Margaret",
        "Dinner for Mrs. Alvarez",
        "Jack's 40th birthday",
    ],
)
def test_client_details_are_flagged(text):
    assert flags(text)


def test_dish_names_are_not_flagged():
    for text in [
        "Beef Wellington",
        "Chicken Marbella",
        "Lobster Thermidor",
        "Spring Garden Wedding",
    ]:
        assert not flags(text), text


def test_redact_menu_cleans_every_text_field_and_records_warnings():
    menu = Menu.model_validate(
        {
            "menu_id": "m",
            "kind": "event",
            "service": "plated",
            "title": "The Goldberg Wedding",
            "notes": ["Call 212-555-0199 with changes"],
            "sections": [
                {
                    "course": "main",
                    "heading": "Entrées $85 per person",
                    "items": [
                        {
                            "name": "Halibut",
                            "description": "peas, morels $12",
                            "pairing": "Chablis $60",
                        }
                    ],
                }
            ],
        }
    )
    out = redact_menu(menu)
    item = out.sections[0].items[0]
    assert (out.sections[0].heading, item.description, item.pairing) == (
        "Entrées",
        "peas, morels",
        "Chablis",
    )
    assert out.notes == ["Call with changes"]
    assert any("family name" in w for w in out.warnings)
    assert menu.sections[0].heading == "Entrées $85 per person"  # input untouched


def test_item_whose_name_is_only_a_price_or_contact_is_dropped():
    menu = Menu.model_validate(
        {
            "menu_id": "m",
            "kind": "event",
            "service": "plated",
            "sections": [
                {
                    "course": "main",
                    "items": [
                        {"name": "Halibut"},
                        {"name": "$125"},
                        {"name": "john@example.com"},
                    ],
                }
            ],
        }
    )
    out = redact_menu(menu)
    assert [i.name for i in out.sections[0].items] == ["Halibut"]


@pytest.mark.parametrize(
    "date",
    [
        "June 14, 2025",
        "JUNE 14, 2025",
        "Oct. 21, 2025",
        "Sept 3rd 2025",
        "14 June 2025",
        "10/21/2025",
        "10/21/25",
        "10.21.2025",
        "10.21.25",
        "10-21-25",
        "10/21-2025",
        "10.21-2025",
        "2025.10-21",
        "2025-10-21",
        "2025/10/21",
        "Oct. 21 '25",
        "21 Oct '25",
    ],
)
def test_exact_dates_are_removed_not_just_flagged(date):
    text, n = scrub(f"Toast at dinner, {date}, champagne")
    assert n == 1 and text.startswith("Toast at dinner,") and text.endswith("champagne")
    assert not any(c.isdigit() for c in text)


def test_dish_numbers_that_are_not_dates_survive():
    text, n = scrub("Oysters, 1/2 dozen; May wine; 12 June peas; 2025 vintage")
    assert n == 0 and text == "Oysters, 1/2 dozen; May wine; 12 June peas; 2025 vintage"


@pytest.mark.parametrize(
    "text, expected",
    [
        # A bare decimal at the end of any line, not just the last field.
        ("Wagyu beef\n42.00\nserved rare", "Wagyu beef\nserved rare"),
        ("Burrata 14.50\nduck", "Burrata\nduck"),
        ("Dish line\nBurrata · 14.50\nnext line", "Dish line\nBurrata\nnext line"),
        ("12.50\nSteak", "Steak"),
        ("12,50", ""),
        ("Dinner 12500.00", "Dinner"),
        ("Dinner 1,200.00", "Dinner"),
        # A bare decimal mid-text.
        ("Ribeye steak, 85.00, with fries", "Ribeye steak, with fries"),
        ("Burrata | 14.50 | served", "Burrata | served"),
        ("Schnitzel 12,50 mit Pommes", "Schnitzel mit Pommes"),
        # Bare amounts with units outside the old list.
        ("Steak 85 per plate", "Steak"),
        ("Steak 85/head", "Steak"),
        ("Dinner 85 per couple", "Dinner"),
        ("Box 12 per box", "Box"),
        ("Dish 60/bottle", "Dish"),
        ("Slice 4 each", "Slice"),
        ("Slice 4 ea", "Slice"),
        ("Oysters 3/dozen", "Oysters"),
        # Symbol after the amount, comma decimals.
        ("Pasta 12€", "Pasta"),
        ("Schnitzel 12,50 €", "Schnitzel"),
        ("Schnitzel 12.50 €", "Schnitzel"),
        ("Schnitzel 12,50 per person", "Schnitzel"),
        # Market price without parentheses.
        ("Fish MP", "Fish"),
        ("Fish m.p.", "Fish"),
        ("Lobster (mp)", "Lobster"),
        # Short and international phones.
        ("call 555-0199", "call"),
        ("call 5550199", "call"),
        ("c1 4155550123", "c1"),
        ("call (415)555-0123", "call"),
        ("call +44 20 7946 0958", "call"),
        ("+44\u00a0(0)20 7946 0958\n72-hour short rib", "72-hour short rib"),
        ("call x1234", "call"),
        ("call ext. 204", "call"),
        # Bare domains and short email addresses.
        ("see goldbergcatering.com", "see"),
        ("see events.example.co.uk", "see"),
        ("see example.catering", "see"),
        ("see St.Louis.com", "see"),
        ("see ST.JACQUES.COM", "see"),
        ("see st.com", "see"),
        ("contact chef+events@kitchen", "contact"),
    ],
)
def test_scrub_removes_the_review_leaks(text, expected):
    assert scrub(text)[0] == expected


@pytest.mark.parametrize(
    "text",
    [
        "Goldberg Wedding Dinner",
        "Smith Wedding",
        "the smith wedding",
        "Mr. smith",
        "Mr. O'Brien",
        "1600 pennsylvania avenue",
        "llc",
    ],
)
def test_lowercase_and_title_client_details_are_flagged(text):
    assert flags(text)


@pytest.mark.parametrize(
    "text",
    [
        "Beef Wellington",
        "Chicken Marbella",
        "Lobster Thermidor",
        "Spring Garden Wedding",
        "Seaside Summer Wedding",
        "The Spring Wedding",
        "Toast at dinner",
    ],
)
def test_generic_titles_and_dishes_are_still_not_flagged(text):
    assert not flags(text), text


def test_year_less_exact_dates_are_flagged_for_review():
    # Not removed (a day-month dish like "12 June peas" must survive), but flagged
    # so a person reviews them instead of letting them pass silently.
    for text in ["on June 14th", "June 14 without year", "June 2025", "on 14 June"]:
        out, n = scrub(text)
        assert n == 0 and out == text
        assert flags(text)


def test_obfuscated_emails_are_flagged():
    assert "obfuscated email" in flags("jane (at) x.com")
    assert "obfuscated email" in flags("jane dot smith at example dot com")


def test_caterer_and_pre_existing_warnings_are_scrubbed_and_flagged():
    menu = Menu.model_validate(
        {
            "menu_id": "m",
            "kind": "event",
            "service": "plated",
            "sections": [],
            "caterer": "Goldberg & Sons Catering LLC",
            "warnings": ["call chef 555-0134", "keep me"],
        }
    )
    out = redact_menu(menu)
    assert out.warnings == [
        "call chef",
        "keep me",
        "removed 1 price/contact/date fragment(s)",
        "review caterer: organization name: 'Goldberg & Sons Catering LLC'",
    ]
