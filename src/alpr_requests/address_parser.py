"""Multi-strategy address parser for extracting US state from free-form text.

Strategies are tried in order of confidence:

1. **Zip code lookup** -- extract a 5-digit zip via regex, map the 3-digit
   prefix to a state.  Highest confidence when the zip is valid.
2. **usaddress CRF parsing** -- probabilistic ML parser trained on US address
   data.  Extracts tagged components including ``StateName``.
3. **Pattern fallback** -- simple regex for ", CA" / ", California" style
   suffixes.  No city lists required.
"""

from __future__ import annotations

import re

import usaddress

# ---------------------------------------------------------------------------
# State name <-> abbreviation mappings
# ---------------------------------------------------------------------------

STATE_ABBR_TO_NAME: dict[str, str] = {
    "AL": "Alabama",
    "AK": "Alaska",
    "AZ": "Arizona",
    "AR": "Arkansas",
    "CA": "California",
    "CO": "Colorado",
    "CT": "Connecticut",
    "DE": "Delaware",
    "DC": "District of Columbia",
    "FL": "Florida",
    "GA": "Georgia",
    "HI": "Hawaii",
    "ID": "Idaho",
    "IL": "Illinois",
    "IN": "Indiana",
    "IA": "Iowa",
    "KS": "Kansas",
    "KY": "Kentucky",
    "LA": "Louisiana",
    "ME": "Maine",
    "MD": "Maryland",
    "MA": "Massachusetts",
    "MI": "Michigan",
    "MN": "Minnesota",
    "MS": "Mississippi",
    "MO": "Missouri",
    "MT": "Montana",
    "NE": "Nebraska",
    "NV": "Nevada",
    "NH": "New Hampshire",
    "NJ": "New Jersey",
    "NM": "New Mexico",
    "NY": "New York",
    "NC": "North Carolina",
    "ND": "North Dakota",
    "OH": "Ohio",
    "OK": "Oklahoma",
    "OR": "Oregon",
    "PA": "Pennsylvania",
    "RI": "Rhode Island",
    "SC": "South Carolina",
    "SD": "South Dakota",
    "TN": "Tennessee",
    "TX": "Texas",
    "UT": "Utah",
    "VT": "Vermont",
    "VA": "Virginia",
    "WA": "Washington",
    "WV": "West Virginia",
    "WI": "Wisconsin",
    "WY": "Wyoming",
}

# Reverse map: lowercase full name -> abbreviation
_NAME_TO_ABBR: dict[str, str] = {
    name.lower(): abbr for abbr, name in STATE_ABBR_TO_NAME.items()
}

# Also accept abbreviations themselves (case-insensitive)
_ALL_CODES: set[str] = set(STATE_ABBR_TO_NAME)

# ---------------------------------------------------------------------------
# Strategy 1 -- Zip code to state via 3-digit prefix ranges
# ---------------------------------------------------------------------------

# Ranges are inclusive on both ends.  Source: USPS Publication 65.
_STATE_ZIP_RANGES: dict[str, list[tuple[int, int]]] = {
    "AL": [(350, 369)],
    "AK": [(995, 999)],
    "AZ": [(850, 865)],
    "AR": [(716, 729), (755, 755)],
    "CA": [(900, 961)],
    "CO": [(800, 816)],
    "CT": [(60, 69)],
    "DC": [(200, 205), (569, 569)],
    "DE": [(197, 199)],
    "FL": [(320, 349)],
    "GA": [(300, 319), (398, 399)],
    "HI": [(967, 968)],
    "ID": [(832, 838)],
    "IL": [(600, 629)],
    "IN": [(460, 479)],
    "IA": [(500, 528)],
    "KS": [(660, 679)],
    "KY": [(400, 427)],
    "LA": [(700, 714)],
    "ME": [(39, 49)],
    "MD": [(206, 219)],
    "MA": [(10, 27), (55, 55)],
    "MI": [(480, 499)],
    "MN": [(550, 567)],
    "MS": [(386, 397)],
    "MO": [(630, 658)],
    "MT": [(590, 599)],
    "NE": [(680, 693)],
    "NV": [(889, 898)],
    "NH": [(30, 38)],
    "NJ": [(70, 89)],
    "NM": [(870, 884)],
    "NY": [(100, 149), (5, 5), (63, 63)],
    "NC": [(270, 289)],
    "ND": [(580, 588)],
    "OH": [(430, 459)],
    "OK": [(730, 749)],
    "OR": [(970, 979)],
    "PA": [(150, 196)],
    "RI": [(28, 29)],
    "SC": [(290, 299)],
    "SD": [(570, 577)],
    "TN": [(370, 385)],
    "TX": [(750, 799), (885, 885)],
    "UT": [(840, 847)],
    "VT": [(50, 59)],
    "VA": [(220, 246)],
    "WA": [(980, 994)],
    "WV": [(247, 268)],
    "WI": [(530, 549)],
    "WY": [(820, 831)],
}

# Build flat lookup: 3-digit prefix string -> state code
_ZIP3_TO_STATE: dict[str, str] = {}
for _st, _ranges in _STATE_ZIP_RANGES.items():
    for _lo, _hi in _ranges:
        for _z in range(_lo, _hi + 1):
            _ZIP3_TO_STATE[f"{_z:03d}"] = _st

_ZIP_RE = re.compile(r"\b(\d{5})(?:-\d{4})?\b")


def _state_from_zip(text: str) -> str | None:
    """Extract a 5-digit zip code and return the corresponding state code.

    Scans right-to-left so trailing zip codes (the norm in US addresses)
    take precedence over leading 5-digit street numbers.  A 5-digit number
    at the very start of the string with text after it is assumed to be a
    street number and skipped (bare zip-only input like ``"90006"`` still
    works because nothing follows it).
    """
    matches = list(_ZIP_RE.finditer(text))
    for m in reversed(matches):
        prefix = m.group(1)[:3]
        state = _ZIP3_TO_STATE.get(prefix)
        if state is None:
            continue
        # If nothing precedes this number and there's text after it,
        # it is almost certainly a street number, not a zip code.
        before = text[: m.start()].strip()
        after = text[m.end() :].strip()
        if not before and after:
            continue
        return state
    return None


# ---------------------------------------------------------------------------
# Strategy 2 -- usaddress CRF parser
# ---------------------------------------------------------------------------

# "Washington" is ambiguous (state vs. D.C. vs. street name).  We accept it
# as WA only when the context clearly isn't D.C.
_DC_HINTS = re.compile(r"\bD\.?C\.?\b", re.IGNORECASE)


def _normalize_state_token(token: str) -> str | None:
    """Normalize a value tagged as StateName by usaddress.

    Returns a two-letter state code or None.
    """
    cleaned = token.strip(" ,.")
    upper = cleaned.upper()

    # Already an abbreviation?
    if upper in _ALL_CODES:
        return upper

    # Full name?
    abbr = _NAME_TO_ABBR.get(cleaned.lower())
    if abbr is not None:
        return abbr

    return None


def _state_from_usaddress(text: str) -> str | None:
    """Parse *text* with usaddress and extract a state code."""
    try:
        tagged = usaddress.parse(text)
    except usaddress.RepeatedLabelError:
        return None

    for token, label in tagged:
        if label == "StateName":
            code = _normalize_state_token(token)
            if code is None:
                continue
            # Disambiguate "Washington" -- if D.C. markers are present,
            # treat it as DC rather than WA.
            if code == "WA" and _DC_HINTS.search(text):
                return "DC"
            return code
    return None


# ---------------------------------------------------------------------------
# Strategy 3 -- simple pattern fallback
# ---------------------------------------------------------------------------

# Build a regex that matches state abbreviations or full names preceded by a
# comma or at end-of-string.  This catches patterns the CRF parser misses on
# very short or garbled input.
_ABBR_PATTERN = "|".join(
    re.escape(a) for a in sorted(_ALL_CODES, key=len, reverse=True)
)
_NAME_PATTERN = "|".join(
    re.escape(n) for n in sorted(STATE_ABBR_TO_NAME.values(), key=len, reverse=True)
)

# Match ", WA", ", Washington", or "Washington" at end of string.
# Negative lookahead prevents matching street suffixes after abbreviations
# (e.g. "WA Blvd" should not match).
_STREET_SUFFIXES = (
    r"(?!\s*(?:Ave|Blvd|St|Street|Boulevard|Avenue|Road|Rd|Dr|Drive|Way"
    r"|Place|Pl|Circle|Cir|Lane|Ln|Court|Ct|Pike|Hwy|Highway))"
)
_FALLBACK_RE = re.compile(
    rf"(?:,\s*|^|\s)(?:(?P<abbr>{_ABBR_PATTERN}){_STREET_SUFFIXES}\s*(?:\d{{5}})?$"
    rf"|(?P<name>{_NAME_PATTERN})\s*(?:\d{{5}})?$)",
    re.IGNORECASE | re.MULTILINE,
)


def _state_from_pattern(text: str) -> str | None:
    """Last-resort regex matching for state abbreviations/names at the end."""
    m = _FALLBACK_RE.search(text)
    if m is None:
        return None
    abbr = m.group("abbr")
    if abbr:
        code = abbr.upper()
        if code in _ALL_CODES:
            # Same D.C. disambiguation
            if code == "WA" and _DC_HINTS.search(text):
                return "DC"
            return code
    name = m.group("name")
    if name:
        return _NAME_TO_ABBR.get(name.lower())
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def extract_state(text: str) -> str | None:
    """Extract a US state code from free-form address text.

    Tries zip-code lookup, then usaddress CRF parsing, then regex fallback.
    Returns a two-letter state code (e.g. ``"CA"``) or ``None``.
    """
    if not text or not text.strip():
        return None
    return (
        _state_from_zip(text)
        or _state_from_usaddress(text)
        or _state_from_pattern(text)
    )


def matches_state(text: str, state: str) -> bool:
    """Return ``True`` if *text* appears to be an address in *state*.

    *state* should be a two-letter US state code (case-insensitive).
    """
    extracted = extract_state(text)
    return extracted is not None and extracted.upper() == state.upper()


def get_available_states() -> list[str]:
    """Return sorted list of all supported US state codes."""
    return sorted(STATE_ABBR_TO_NAME)
