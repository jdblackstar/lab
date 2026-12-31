"""Spreadsheet rows of (title, description) pairs with headers inline. All data invented."""

from menu_taste.cloze import cloze_questions
from menu_taste.ingest.grid import (
    import_grid,
    load_scrub_terms,
    parse_dietary,
    parse_row,
)
from menu_taste.schema import (
    Course,
    Dietary,
    ItemRole,
    MenuKind,
    SelectionMode,
    ServiceStyle,
)


def _row(*cells):
    pairs = [(c, "") if isinstance(c, str) else c for c in cells]
    return pairs + [("", "")] * (20 - len(pairs))


def _sections(menu):
    return [(s.course, [i.name for i in s.items]) for s in menu.sections]


def test_headers_split_the_row_into_courses_with_service_and_choice():
    menu, _ = parse_row(
        _row(
            "PASSED HORS D'OEUVRES",
            ("Duck Rillettes (DF)", "cherry mostarda"),
            "Beet Tartare (VG/GF)",
            "SALAD COURSE: Frisée Salad (V)",
            "PLATED CHOICE OF ENTREES",
            ("Halibut (GF)", "leeks"),
            "Pork Chop",
            "VEGETARIAN OPTION",
            "Squash Risotto (V)",
            "Sourdough Bread, Local Bakery",
            "Dessert Bar",
            "Zorbleberry Moon Bar (GF)",
        ),
        menu_id="m",
    )
    assert _sections(menu) == [
        (Course.hors_doeuvres, ["Duck Rillettes", "Beet Tartare"]),
        (Course.salad, ["Frisée Salad"]),
        (Course.main, ["Halibut", "Pork Chop"]),
        (Course.main, ["Squash Risotto"]),
        (Course.dessert, ["Zorbleberry Moon Bar"]),
        (Course.bread, ["Sourdough Bread, Local Bakery"]),
    ]
    passed, _, entrees, veg, dessert, bread = menu.sections
    assert (
        passed.service is ServiceStyle.passed
        and passed.items[0].description == "cherry mostarda"
    )
    assert passed.items[1].dietary == [Dietary.vegan, Dietary.gluten_free]
    assert (
        entrees.selection is SelectionMode.guest_choice
        and entrees.service is ServiceStyle.plated
    )
    assert veg.items[0].role is ItemRole.dietary_alternate
    assert (
        bread.items[0].role is ItemRole.standard
    )  # not an alternate just because it came after one
    assert dessert.service is ServiceStyle.stations
    assert menu.kind is MenuKind.event and menu.service is ServiceStyle.plated


def test_things_the_caterer_did_not_serve_are_left_out():
    menu, _ = parse_row(
        _row(
            "FAMILY STYLE MAIN COURSE",
            "Grilled Hanger Steak",
            ("Pasta Alla Norma (extra side not priced in, tasting only)", ""),
            ("Wedding Cake", "Provided by client; cut and served by us"),
            "VENDOR MEALS",
            "Turkey Sandwich",
            "LATE NIGHT SNACK",
            ("Late night bites", "selection tbd"),
            "Staff Meal",
            ("Cheese Display", "Provided by Jordan Example"),
            ("Late Night Tacos", "client to source the zorble wraps"),
            "++",
        ),
        menu_id="m",
    )
    assert [i.name for i in menu.items()] == ["Grilled Hanger Steak"]
    assert menu.event.event_type.value == "wedding"
    assert menu.service is ServiceStyle.family_style


def test_choose_n_over_a_longer_list_is_a_proposal_but_over_n_dishes_is_the_choice():
    chosen, _ = parse_row(
        _row(
            ("SMALL BITES", "Choose 2."),
            "Gougeres",
            "Oysters",
            "MAIN COURSE",
            "Roast Chicken",
        ),
        menu_id="a",
    )
    offered, _ = parse_row(
        _row(
            ("SMALL BITES", "Choose 2."),
            "Gougeres",
            "Oysters",
            "Arancini",
            "MAIN COURSE",
            "Roast Chicken",
        ),
        menu_id="b",
    )
    assert chosen.kind is MenuKind.event
    assert offered.kind is MenuKind.catalog
    assert offered.sections[0].selection is SelectionMode.host_choice
    assert offered.sections[0].select_count == 2


def test_dish_names_that_contain_header_words_stay_dishes():
    menu, _ = parse_row(
        _row(
            "Breakfast Zorble Buns",
            "Glimmernut Pie Bar",
            "Quorlish Flat Bread",
            "Late Night Snack",
            "Fries",
        ),
        menu_id="m",
    )
    by_course = {s.course: [i.name for i in s.items] for s in menu.sections}
    assert by_course[Course.late_night] == ["Fries"]
    assert by_course[Course.dessert] == ["Glimmernut Pie Bar"]
    assert sorted(by_course[Course.other]) == [
        "Breakfast Zorble Buns",
        "Quorlish Flat Bread",
    ]


def test_mixed_case_headings_keep_dishes_and_kids_meals_distinct():
    menu, _ = parse_row(
        _row(
            "Cheese Board",
            "Aged Gouda",
            "Crudités Platter",
            "Raw Bar",
            "Oysters",
            "Family Style Mains",
            ("Cheese Pizza", "mozzarella, basil"),
            "Kids Meal",
            "Kids Pizza",
            "Children's Meals",
            "Buttered Noodles",
            "Plated Kids Menu",
            "Chicken Tenders",
            "Kids Menu - Family Style",
            "Mini Burgers",
        ),
        menu_id="m",
    )
    assert _sections(menu) == [
        (Course.display, ["Aged Gouda", "Crudités Platter"]),
        (Course.raw_bar, ["Oysters"]),
        (Course.main, ["Cheese Pizza"]),
        (Course.kids, ["Kids Pizza"]),
        (Course.kids, ["Buttered Noodles"]),
        (Course.kids, ["Chicken Tenders"]),
        (Course.kids, ["Mini Burgers"]),
    ]
    assert menu.sections[2].items[0].description == "mozzarella, basil"
    assert all(s.items[0].role is ItemRole.kids for s in menu.sections[3:])
    assert menu.sections[5].service is ServiceStyle.plated
    assert menu.sections[6].service is ServiceStyle.family_style


def test_boxed_lunch_and_kids_meal_labels_are_not_dishes():
    menu, _ = parse_row(
        _row(
            "Boxed Lunches",
            "Pesto Wrap",
            "Oatmeal Cookies",
            "Kid’s Meal",
            ("Pizza Platter", "mushrooms and peppers"),
            "Buttered Noodles",
            "Boxed Lunch: Turkey Sandwich",
            ("Kids Meal: Mini Pizza Platter", "mozzarella and tomato sauce"),
            "Delivery Mains",
            "Braised Lamb",
        ),
        menu_id="m",
    )
    assert _sections(menu) == [
        (Course.main, ["Pesto Wrap"]),
        (Course.dessert, ["Oatmeal Cookies"]),
        (Course.kids, ["Pizza Platter", "Buttered Noodles"]),
        (Course.main, ["Turkey Sandwich"]),
        (Course.kids, ["Mini Pizza Platter"]),
        (Course.main, ["Braised Lamb"]),
    ]
    assert menu.sections[0].items[0].role is ItemRole.boxed_lunch
    assert all(i.role is ItemRole.kids for i in menu.sections[2].items)
    assert menu.sections[4].items[0].description == "mozzarella and tomato sauce"

    other, _ = parse_row(
        _row("Mains", "Grilled Trout", "Dessert", "Apple Pie"), menu_id="n"
    )
    questions = cloze_questions([menu, other], num_options=2, min_menu_items=1)
    eligible = {"Braised Lamb", "Grilled Trout"}
    assert {q.target.name for q in questions} == eligible
    assert {i.name for q in questions for i in q.options} == eligible


def test_preordered_boxed_lunch_stays_boxed():
    menu, _ = parse_row(
        _row(
            "Boxed Lunches",
            "PRE-ORDERED ENTREES",
            "Turkey Sandwich",
            "Each Box Contains",
            "Oatmeal Cookie",
        ),
        menu_id="m",
    )
    assert menu.service is ServiceStyle.drop_off
    assert menu.event.meal_period.value == "lunch"
    assert menu.sections[0].selection is SelectionMode.guest_choice
    assert [i.name for i in menu.items()] == ["Turkey Sandwich", "Oatmeal Cookie"]
    assert all(i.role is ItemRole.boxed_lunch for i in menu.items())


def test_boxed_kids_meals_do_not_change_plated_dinner_service():
    for cells in (
        ("BOXED LUNCH KIDS MENU", "Kids Pizza"),
        ("Kids Menu - Boxed Lunch", "Kids Pizza"),
        ("Kids Menu - Boxed Lunch: Kids Pizza",),
    ):
        menu, _ = parse_row(_row("PLATED DINNER", "Roast Chicken", *cells), menu_id="m")
        assert _sections(menu) == [
            (Course.main, ["Roast Chicken"]),
            (Course.kids, ["Kids Pizza"]),
        ]
        assert menu.service is menu.sections[0].service is ServiceStyle.plated
        assert menu.event.meal_period.value == "dinner"
        assert menu.sections[1].service is ServiceStyle.drop_off
        assert menu.sections[1].items[0].role is ItemRole.kids


def test_sides_listed_with_entrees_become_their_own_course():
    menu, _ = parse_row(
        _row(
            "FAMILY STYLE MAIN COURSE",
            "Roast Chicken",
            "Potato Pavé",
            "Grilled Salmon",
        ),
        menu_id="m",
    )
    assert _sections(menu) == [
        (Course.main, ["Roast Chicken", "Grilled Salmon"]),
        (Course.side, ["Potato Pavé"]),
    ]


def test_parse_dietary_only_strips_tag_groups():
    assert parse_dietary("Chocolate Tart (GF/VG)") == (
        "Chocolate Tart",
        [Dietary.gluten_free, Dietary.vegan],
    )
    assert parse_dietary("Eggplant (AF)") == ("Eggplant", [])
    assert parse_dietary("Clams (Manila)") == ("Clams (Manila)", [])


def test_import_scrubs_listed_names_and_skips_duplicate_rows(tmp_path):
    from openpyxl import Workbook

    wb = Workbook()
    row = [
        "SMALL BITES",
        "",
        "Smoked Sturgeon Rillette",
        "from Acme Smokehouse",
        "Country Bread, Acme Bakery",
        "",
    ]
    wb.active.append(row)
    wb.active.append(row)
    wb.active.append(["Catered by Acme Catering Co.", ""])
    path = tmp_path / "menus.xlsx"
    wb.save(path)
    scrub = tmp_path / "scrub.txt"
    scrub.write_text("# private\nAcme Catering Co.\nAcme Bakery\nAcme Smokehouse\n")

    menus, report = import_grid(path, scrub_file=scrub, pair_columns=3)
    assert report["exact duplicate rows skipped"] == 1
    text = " ".join(m.model_dump_json() for m in menus)
    assert "Acme" not in text
    first = menus[0]
    assert [(i.name, i.description) for i in first.items()] == [
        ("Smoked Sturgeon Rillette", None),
        ("Country Bread", None),
    ]
    assert len(load_scrub_terms(scrub)) == 3


def test_dishes_that_name_another_course_leave_an_entree_list_without_headers():
    menu, _ = parse_row(
        _row(
            "CHOICE OF ENTREE:",
            ("Roast Quail", "romesco (GF/DF)"),
            "Lentil Stew (VG)",
            "Market Greens Salad",
            "Oatmeal Cookies",
            "Shrimp Louie Salad",
        ),
        menu_id="m",
    )
    by_course = {s.course: [i.name for i in s.items] for s in menu.sections}
    assert by_course[Course.main] == [
        "Roast Quail",
        "Lentil Stew",
        "Shrimp Louie Salad",
    ]
    assert by_course[Course.salad] == ["Market Greens Salad"]
    assert by_course[Course.dessert] == ["Oatmeal Cookies"]
    chicken = menu.sections[0].items[0]
    assert (chicken.description, chicken.dietary) == (
        "romesco",
        [Dietary.gluten_free, Dietary.dairy_free],
    )


def test_a_plate_for_one_person_is_an_alternate():
    menu, _ = parse_row(
        _row(
            "MAIN COURSE",
            "Roast Chicken",
            "Seared Scallops (HOST ONLY)",
            "Grilled Trout",
        ),
        menu_id="m",
    )
    roles = {i.name: i.role for i in menu.items()}
    assert roles == {
        "Roast Chicken": ItemRole.standard,
        "Seared Scallops": ItemRole.dietary_alternate,
        "Grilled Trout": ItemRole.standard,
    }


def test_a_station_is_a_sub_header_inside_its_course():
    menu, _ = parse_row(
        _row(
            "PASSED HORS D'OEUVRES",
            "Gougeres",
            ("Dumpling Station", "pork, chive, and mushroom"),
            "Pork Dumpling",
            "Mushroom Dumpling",
            "DESSERT",
            "Plum Galette",
        ),
        menu_id="m",
    )
    assert _sections(menu) == [
        (Course.hors_doeuvres, ["Gougeres"]),
        (Course.hors_doeuvres, ["Pork Dumpling", "Mushroom Dumpling"]),
        (Course.dessert, ["Plum Galette"]),
    ]
    assert menu.sections[1].service is ServiceStyle.stations
    assert "Dumpling Station" not in [i.name for i in menu.items()]


def test_parse_dietary_reads_star_tags():
    assert parse_dietary("Citrus Herb Salad *GF") == (
        "Citrus Herb Salad",
        [Dietary.gluten_free],
    )


def test_a_station_with_nothing_listed_under_it_is_the_dish():
    menu, _ = parse_row(
        _row(
            "DESSERT",
            ("Gelato Station", "three flavors in mini glasses"),
            ("Gyro Station", "lamb and chicken gyros"),
            ("Included with the Gyro Station", "pita, tzatziki"),
            "Coffee and Tea Station",
        ),
        menu_id="m",
    )
    assert [i.name for i in menu.items()] == [
        "Gelato Station",
        "Gyro Station",
        "Coffee and Tea Station",
    ]


def test_import_reads_every_sheet_and_names_only_later_ones(tmp_path):
    from openpyxl import Workbook

    wb = Workbook()
    wb.active.append(["SMALL BITES", "", "Deviled Eggs", "chive"])
    wb.create_sheet().append(["DESSERT", "", "Lemon Tart", "meringue"])
    path = tmp_path / "menus.xlsx"
    wb.save(path)

    menus, _ = import_grid(path, pair_columns=2)
    assert [m.menu_id.split("-", 1)[1] for m in menus] == ["r1", "s2-r1"]
    assert [next(m.items()).name for m in menus] == ["Deviled Eggs", "Lemon Tart"]


def test_boards_and_platters_under_a_passed_header_are_a_display():
    menu, _ = parse_row(
        _row(
            "PASSED CANAPES",
            ("Seared Scallop", "romesco"),
            ("Local Cheese Board (V)", "honeycomb, crackers"),
            "Gougeres",
            "Crudités Platter (VG/GF)",
            "PLATED DINNER",
            "Roast Chicken",
        ),
        menu_id="m",
    )
    assert _sections(menu) == [
        (Course.hors_doeuvres, ["Seared Scallop", "Gougeres"]),
        (Course.display, ["Local Cheese Board", "Crudités Platter"]),
        (Course.main, ["Roast Chicken"]),
    ]
    passed, display, _ = menu.sections
    assert passed.service is ServiceStyle.passed
    assert display.service is ServiceStyle.display
    assert display.items[0].dietary == [Dietary.vegetarian]


def test_dishes_under_the_wrong_header_move_to_their_course():
    menu, _ = parse_row(
        _row(
            "PASSED HORS D'OEUVRES",
            "Zorble Fritter",
            "Glorpberry Shortbread Cookie",
            ("Zorble Sundae Bar (AF)", "dairy-free"),
            ("Oysters on the Half Shell Raw Bar", "mignonette"),
            ("ACTIVE Glorp Hand Roll Station", "two kinds of hand rolls"),
            ("Included with the Hand Roll Station", "pickled ginger"),
            "FAMILY-STYLE ENTREES",
            "Grilled Hanger Steak",
            "Zorble, Leek & Comté Tart",
            ("Glorpberry Sundae Bar", "three flavors"),
            "PETITE SWEETS STATION",
            "Blorp Brownies",
            "Gluten-Free Rigatoni, Zorble Ragù",
            ("Late Night Flatbread Station", "choice of two"),
            "FOURTH COURSE",
            "Rhubarb Zorble Tiramisu",
        ),
        menu_id="m",
    )
    assert _sections(menu) == [
        (Course.hors_doeuvres, ["Zorble Fritter"]),
        (Course.dessert, ["Glorpberry Shortbread Cookie"]),
        (Course.dessert, ["Zorble Sundae Bar"]),
        (Course.raw_bar, ["Oysters on the Half Shell Raw Bar"]),
        (Course.hors_doeuvres, ["ACTIVE Glorp Hand Roll Station"]),
        (Course.main, ["Grilled Hanger Steak", "Zorble, Leek & Comté Tart"]),
        (Course.dessert, ["Glorpberry Sundae Bar"]),
        (Course.dessert, ["Blorp Brownies"]),
        (Course.pasta, ["Gluten-Free Rigatoni, Zorble Ragù"]),
        (Course.late_night, ["Late Night Flatbread Station"]),
        (Course.dessert, ["Rhubarb Zorble Tiramisu"]),
    ]
    passed, cookie, sundae, _, station = menu.sections[:5]
    assert passed.service is cookie.service is ServiceStyle.passed
    assert sundae.service is station.service is ServiceStyle.stations
    assert sundae.items[0].role is ItemRole.dietary_alternate


def test_service_notes_are_not_dishes():
    menu, _ = parse_row(
        _row(
            "CANAPÉS - PASSED @ 6pm",
            "Zorble Puff",
            "FAMILY STYLE DINNER: GARDEN ROOM @ 6:30pm",
            "Grilled Glorp Chop",
            "Charred Zorble Steak (AF)",
            "Cultured Butter at each table",
            "Zorble Flatbread at Each Table",
            ("Glorp Noodle Station", "two noodle bowls"),
            ("accompaniments", "chili crisp, scallions"),
            ("VEGAN PLATE (GF/Soy Free)", "for up to 5% of guests"),
            "Sourdough Bread",
            "PETITE SWEETS STATION @ 80 guests",
            "Blorp Tart",
        ),
        menu_id="m",
    )
    assert _sections(menu) == [
        (Course.hors_doeuvres, ["Zorble Puff"]),
        (
            Course.main,
            [
                "Grilled Glorp Chop",
                "Charred Zorble Steak",
                "Zorble Flatbread",
                "Glorp Noodle Station",
            ],
        ),
        (Course.dessert, ["Blorp Tart"]),
        (Course.bread, ["Sourdough Bread"]),
    ]
    assert menu.sections[0].service is ServiceStyle.passed
    assert menu.sections[2].heading == "PETITE SWEETS STATION"
    roles = {i.name: i.role for i in menu.items()}
    assert roles["Charred Zorble Steak"] is ItemRole.dietary_alternate
    assert roles["Grilled Glorp Chop"] is ItemRole.standard
