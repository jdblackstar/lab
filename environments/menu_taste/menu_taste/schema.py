"""Canonical menu format: an ordered list of sections, each with its role in the meal
(``course``) and how it reaches guests (``service``). There are no fields for prices or
client details; the ingest pipeline scrubs them from free text.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from enum import Enum
from importlib import resources
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


def _enum(name: str, values: str):
    """A ``(str, Enum)`` whose member names are its values."""
    return Enum(name, [(v, v) for v in values.split()], type=str, module=__name__)


class MenuKind(str, Enum):
    """Whether the document is a composed menu or a list of options."""

    event = "event"  # what was served (or planned) for one event
    sample = "sample"  # a fully composed showcase menu, not tied to an event
    package = "package"  # a priced/tiered offering ("Gold package") with fixed contents
    catalog = "catalog"  # options to choose from ("select 3 of the following")
    unknown = "unknown"


class ServiceStyle(str, Enum):
    plated = "plated"  # individually plated, served to seated guests
    family_style = "family_style"  # shared platters passed at the table
    buffet = "buffet"  # guests serve themselves from a line
    stations = "stations"  # attended or themed stations
    passed = "passed"  # butler-passed bites
    display = "display"  # stationary displays (cheese, crudités, raw bar)
    reception = "reception"  # cocktail-style event with no seated meal
    drop_off = "drop_off"  # delivered, boxed, or set-and-leave
    mixed = "mixed"  # menu-level only: sections use different styles
    unknown = "unknown"


# display: cheese, charcuterie, crudités, mezze boards; appetizer: a plated first
# course; cheese: a cheese course within the meal; bar_service: a bar package as a whole.
Course = _enum(
    "Course",
    """hors_doeuvres raw_bar display bread soup salad appetizer pasta intermezzo main side
    cheese dessert late_night kids cocktail wine beer spirits non_alcoholic coffee_tea
    bar_service other""",
)


DRINK_COURSES = frozenset(
    map(
        Course,
        "cocktail wine beer spirits non_alcoholic coffee_tea bar_service".split(),
    )
)


Dietary = _enum(
    "Dietary",
    """vegetarian vegan gluten_free dairy_free nut_free contains_nuts pescatarian
    shellfish kosher halal raw""",
)


class ItemRole(str, Enum):
    standard = "standard"
    dietary_alternate = "dietary_alternate"  # "vegetarian guests will receive..."
    boxed_lunch = "boxed_lunch"
    kids = "kids"
    upgrade = "upgrade"  # optional add-on


class SelectionMode(str, Enum):
    all = "all"  # every item is served
    guest_choice = "guest_choice"  # each guest picks one (e.g. entrée choice)
    host_choice = "host_choice"  # the client picks some of these when booking


class GuestCountBand(str, Enum):
    under_25 = "under_25"
    from_25_to_75 = "25_to_75"
    from_75_to_150 = "75_to_150"
    from_150_to_300 = "150_to_300"
    over_300 = "over_300"
    unknown = "unknown"


EventType = _enum(  # celebration: birthday, anniversary, graduation
    "EventType",
    """wedding rehearsal_dinner corporate gala holiday_party celebration memorial
    cocktail_party private_dinner other unknown""",
)
MealPeriod = _enum(
    "MealPeriod",
    "breakfast brunch lunch afternoon cocktail_hour dinner late_night unknown",
)
Season = _enum("Season", "winter spring summer fall unknown")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", use_enum_values=False)


class Item(_Model):
    name: str = Field(description="Dish or drink name, verbatim from the source.")
    description: str | None = Field(
        default=None,
        description="Ingredients/preparation text, verbatim, with prices removed.",
    )
    dietary: list[Dietary] = Field(default_factory=list)
    role: ItemRole = ItemRole.standard
    pairing: str | None = Field(
        default=None, description="A drink paired with this item, if listed."
    )


class Section(_Model):
    course: Course
    heading: str | None = Field(
        default=None, description="The section heading as written, if any."
    )
    service: ServiceStyle | None = Field(
        default=None,
        description="How this section is served, when it differs from or refines the menu's style.",
    )
    selection: SelectionMode = SelectionMode.all
    select_count: int | None = Field(
        default=None, description="For host_choice: how many items the client picks."
    )
    items: list[Item]


class EventContext(_Model):
    event_type: EventType = EventType.unknown
    meal_period: MealPeriod = MealPeriod.unknown
    month: int | None = Field(default=None, description="1-12, if known.")
    season: Season = Season.unknown
    guest_count: GuestCountBand = GuestCountBand.unknown


class MenuBody(_Model):
    """The part of a menu that an extractor fills in from a source document."""

    kind: MenuKind
    title: str | None = Field(
        default=None,
        description="A generic title such as 'Autumn Wedding Dinner'. Never a client or person name.",
    )
    service: ServiceStyle
    event: EventContext = Field(default_factory=EventContext)
    sections: list[Section]
    notes: list[str] = Field(
        default_factory=list,
        description="Service or kitchen notes worth keeping (e.g. 'all breads baked in house').",
    )


class SourceRef(_Model):
    sha256: str
    media_type: str
    index_in_source: int = 0
    extractor: str | None = None


class Menu(MenuBody):
    menu_id: str
    caterer: str | None = Field(
        default=None,
        description="An opaque label for the business that wrote the menu ('c1', not "
        "its name). Menus without one count as one caterer.",
    )
    source: SourceRef | None = None
    warnings: list[str] = Field(default_factory=list)

    def items(self):
        for section in self.sections:
            yield from section.items


def load_menus(path: str | os.PathLike) -> list[Menu]:
    """A JSON Lines corpus, one ``Menu`` per line."""
    menus = []
    with open(path, encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                menus.append(Menu.model_validate_json(line))
            except ValueError as e:
                raise ValueError(f"{path}:{line_no}: invalid menu record: {e}") from e
    return menus


def write_menus(menus: Iterable[Menu], path: str | os.PathLike) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(menu.model_dump_json(exclude_none=True) + "\n" for menu in menus)


def sample_corpus_path() -> Path:
    return Path(str(resources.files("menu_taste") / "data" / "sample_menus.jsonl"))
