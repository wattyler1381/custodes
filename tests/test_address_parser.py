"""Tests for alpr_requests.address_parser module."""

import pytest

from alpr_requests.address_parser import (
    extract_state,
    get_available_states,
    matches_state,
)


# ── extract_state: well-formed addresses with zip ──────────────────────


class TestExtractStateFromZip:
    @pytest.mark.parametrize(
        "text, expected",
        [
            ("1001 S Seaside Ave, San Pedro, CA 90731", "CA"),
            ("4310 S Macadam Ave, Portland, OR 97239", "OR"),
            ("10545 Aurora Ave N, Seattle, WA 98133", "WA"),
            ("2300 South Michigan Avenue, Chicago, IL", "IL"),
            ("242 Meyran Ave, Pittsburgh, PA 15213", "PA"),
            ("4237 Wisconsin Ave NW, Washington, DC 20016", "DC"),
            ("1919 Austin Ave, McAllen, TX 78501", "TX"),
            ("2850 26th Ave S, Minneapolis, MN 55406", "MN"),
        ],
    )
    def test_well_formed_address_with_zip(self, text, expected):
        assert extract_state(text) == expected


# ── extract_state: zip-only entries ────────────────────────────────────


class TestExtractStateFromBareZip:
    @pytest.mark.parametrize(
        "text, expected",
        [
            ("90006", "CA"),
            ("97031", "OR"),
            ("55407", "MN"),
            ("90731", "CA"),
            ("98226", "WA"),
        ],
    )
    def test_bare_zip_code(self, text, expected):
        assert extract_state(text) == expected


# ── extract_state: state abbreviation without zip ──────────────────────


class TestExtractStateFromAbbreviation:
    @pytest.mark.parametrize(
        "text, expected",
        [
            ("Portland, OR", "OR"),
            ("Beaverton, OR", "OR"),
            ("Seattle, WA", "WA"),
            ("Chicago, IL", "IL"),
            ("San Diego, CA", "CA"),
            ("Minneapolis, MN", "MN"),
            ("Newark, NJ", "NJ"),
            ("Denver, CO", "CO"),
        ],
    )
    def test_city_comma_state_abbrev(self, text, expected):
        assert extract_state(text) == expected


# ── extract_state: full state names ────────────────────────────────────


class TestExtractStateFromFullName:
    @pytest.mark.parametrize(
        "text, expected",
        [
            ("Nashville, Tennessee", "TN"),
            ("Corvallis Oregon", "OR"),
            ("Portland Oregon", "OR"),
            ("Beaverton Oregon", "OR"),
            ("Chicago, Illinois", "IL"),
            ("Mesa, Arizona", "AZ"),
            ("Reno, Nevada", "NV"),
        ],
    )
    def test_full_state_name(self, text, expected):
        assert extract_state(text) == expected


# ── extract_state: messy / misspelled entries ──────────────────────────


class TestExtractStateMesyEntries:
    @pytest.mark.parametrize(
        "text, expected",
        [
            ("1030 N Mountain View ave, San Bernardo, ca 92410", "CA"),
            ("11710 Santa Monica Blvd Los Angeles Ca", "CA"),
            ("1001 S. Seaside Ave San Pedro CA", "CA"),
            ("Portland, OR 97214", "OR"),
            ("Hillsboro, OR, 97124", "OR"),
            ("WOODBURN OREGON", "OR"),
            ("COLORADO SPRINGS CO 80925", "CO"),
        ],
    )
    def test_messy_or_variant_formatting(self, text, expected):
        assert extract_state(text) == expected


# ── extract_state: intersections ───────────────────────────────────────


class TestExtractStateFromIntersections:
    @pytest.mark.parametrize(
        "text, expected",
        [
            ("44th and Snelling, Minneapolis, MN", "MN"),
            ("16th and Arkansas, NW, Washington, DC", "DC"),
            ("Cesar Chavez and Irvine San Diego Ca 92113", "CA"),
        ],
    )
    def test_intersections(self, text, expected):
        assert extract_state(text) == expected


# ── extract_state: Washington vs DC disambiguation ─────────────────────


class TestWashingtonDCDisambiguation:
    @pytest.mark.parametrize(
        "text, expected",
        [
            ("Washington, DC", "DC"),
            ("4237 Wisconsin Ave NW, Washington, DC 20016", "DC"),
            ("WASHINGTON DC", "DC"),
            ("16th and Kennedy St NW, Washington DC", "DC"),
            ("5200 Georgia Ave NW, Washington, DC 20011", "DC"),
            ("Vancouver, WA", "WA"),
            ("Vancouver, Washington", "WA"),
            ("Tacoma, WA, 98409", "WA"),
            ("Yakima, Washington", "WA"),
        ],
    )
    def test_washington_vs_dc(self, text, expected):
        assert extract_state(text) == expected


# ── extract_state: returns None for ambiguous / unresolvable input ─────


class TestExtractStateReturnsNone:
    @pytest.mark.parametrize(
        "text",
        [
            "",
            "   ",
            "-",
            "Pomona",
            "Oxnard",
            "Terminal island",
            "Highland Park",
            "Residence inn",
            "La Plata County Courthouse",
            "Baseline And Sycamore",
        ],
    )
    def test_returns_none_for_ambiguous_input(self, text):
        assert extract_state(text) is None


# ── matches_state ──────────────────────────────────────────────────────


class TestMatchesState:
    def test_matching_state(self):
        assert matches_state("Portland, OR 97239", "OR") is True

    def test_non_matching_state(self):
        assert matches_state("Portland, OR 97239", "CA") is False

    def test_case_insensitive_state_code(self):
        assert matches_state("Portland, OR 97239", "or") is True

    def test_none_text_returns_false(self):
        assert matches_state("", "OR") is False

    def test_unresolvable_returns_false(self):
        assert matches_state("Pomona", "CA") is False


# ── get_available_states ───────────────────────────────────────────────


class TestGetAvailableStates:
    def test_returns_all_50_states_plus_dc(self):
        states = get_available_states()
        assert len(states) == 51
        assert "CA" in states
        assert "WA" in states
        assert "OR" in states
        assert "DC" in states
        assert "NY" in states

    def test_sorted(self):
        states = get_available_states()
        assert states == sorted(states)
