"""Per-state regex patterns for filtering STOPICE address records."""

import re
from dataclasses import dataclass


@dataclass
class StatePattern:
    state: str
    state_name: str
    pattern: re.Pattern
    description: str


# Cities extracted from the departments list and known OR cities.
# Used as fallback matchers when the state abbreviation alone is ambiguous.
WA_CITIES = [
    "Aberdeen",
    "Airway Heights",
    "Arlington",
    "Auburn",
    "Bellingham",
    "Black Diamond",
    "Bonney Lake",
    "Brewster",
    "Centralia",
    "Chehalis",
    "Clyde Hill",
    "College Place",
    "Des Moines",
    "Eatonville",
    "Ellensburg",
    "Everett",
    "Federal Way",
    "Granite Falls",
    "Grandview",
    "Granger",
    "Harrah",
    "Hoquiam",
    "Hunts Point",
    "Issaquah",
    "Kennewick",
    "Kent",
    "Lake Stevens",
    "Lakewood",
    "Liberty Lake",
    "Lynnwood",
    "Mabton",
    "Marysville",
    "Medina",
    "Mercer Island",
    "Monroe",
    "Moses Lake",
    "Mount Vernon",
    "Mountlake Terrace",
    "Moxee",
    "Mukilteo",
    "Napavine",
    "Newcastle",
    "Normandy Park",
    "Olympia",
    "Omak",
    "Othello",
    "Pacific",
    "Pasco",
    "Prosser",
    "Puyallup",
    "Reardan",
    "Redmond",
    "Renton",
    "Richland",
    "SeaTac",
    "Seattle",
    "Sedro-Woolley",
    "Selah",
    "Shelton",
    "Spokane",
    "Stanwood",
    "Sultan",
    "Sumner",
    "Sunnyside",
    "Tacoma",
    "Tieton",
    "Toppenish",
    "Tukwila",
    "Union Gap",
    "Vancouver",
    "Walla Walla",
    "Wapato",
    "Warden",
    "Wenatchee",
    "West Richland",
    "Yakima",
    "Yarrow Point",
    "Yelm",
    "Zillah",
]

OR_CITIES = [
    "Beaverton",
    "Bend",
    "Corvallis",
    "Eugene",
    "Gresham",
    "Hillsboro",
    "Lake Oswego",
    "Medford",
    "Oregon City",
    "Portland",
    "Salem",
    "Springfield",
    "Tigard",
    "Tualatin",
]


def _build_state_pattern(
    abbr: str,
    full_name: str,
    cities: list[str],
    negative_lookahead: str = "",
) -> re.Pattern:
    """Build a compiled regex that matches addresses in the given state.

    Matches:
      - ", WA" / ", Washington" (with optional negative lookahead)
      - "Everett wa" (lowercase abbr at end of string)
      - Known city names at start-of-line or after comma
    """
    parts = []

    # ", WA" or ", Washington" with optional negative lookahead
    if negative_lookahead:
        parts.append(rf",\s*{abbr}(?:{negative_lookahead})\b")
        parts.append(rf",\s*{full_name}(?:{negative_lookahead})\b")
    else:
        parts.append(rf",\s*{abbr}\b")
        parts.append(rf",\s*{full_name}\b")

    # Lowercase abbreviation at end of string: "Everett wa$"
    parts.append(rf"\b{abbr.lower()}\s*$")

    # Known city names — match at start-of-line or after comma to avoid
    # false positives like "Portland Ave" or "Everett St"
    if cities:
        city_group = "|".join(re.escape(c) for c in cities)
        parts.append(rf"(?:^|,\s*)(?:{city_group})\b")

    combined = "|".join(f"(?:{p})" for p in parts)
    return re.compile(combined, re.IGNORECASE | re.MULTILINE)


# --- State pattern registry ---

_WA_NEGATIVE_LOOKAHEAD = r"(?!\s*D\.?C\.?)(?!\s+(?:Blvd|Ave|St|Street|Boulevard|Avenue|Road|Rd|Dr|Drive|Way|Place|Pl|Circle|Cir|Lane|Ln|Court|Ct|Pike|Hwy|Highway))"

STATE_PATTERNS: dict[str, StatePattern] = {
    "WA": StatePattern(
        state="WA",
        state_name="Washington",
        pattern=_build_state_pattern(
            "WA",
            "Washington",
            WA_CITIES,
            negative_lookahead=_WA_NEGATIVE_LOOKAHEAD,
        ),
        description="Washington state addresses",
    ),
    "OR": StatePattern(
        state="OR",
        state_name="Oregon",
        pattern=_build_state_pattern("OR", "Oregon", OR_CITIES),
        description="Oregon state addresses",
    ),
}


def get_state_pattern(state_code: str) -> re.Pattern:
    """Look up the compiled regex for a state code.

    Raises KeyError if the state code is not registered.
    """
    code = state_code.upper()
    if code not in STATE_PATTERNS:
        available = ", ".join(sorted(STATE_PATTERNS))
        raise KeyError(
            f"No pattern registered for state '{code}'. Available: {available}"
        )
    return STATE_PATTERNS[code].pattern


def get_available_states() -> list[str]:
    """Return sorted list of state codes with registered patterns."""
    return sorted(STATE_PATTERNS)
