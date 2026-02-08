#!/usr/bin/env python3
"""
Validate police department addresses using the Foursquare Places API.

This script checks that each address in a departments.yaml file corresponds to
a police station or government building by searching Foursquare's POI database.

Usage:
    python tools/validate_addresses.py                           # Uses default WA file
    python tools/validate_addresses.py -d data/or/departments.yaml  # Oregon
    python tools/validate_addresses.py -d data/ca/departments.yaml  # California

=============================================================================
HOW TO GET A FOURSQUARE API KEY:
=============================================================================
1. Go to https://foursquare.com/developers/signup
2. Create a free account (no credit card required)
3. Create a new project in the developer console
4. Go to "Service API Keys" and generate a key
5. Copy the Service API key, as you will not be able to retriever it again

The free tier includes 200,000 API calls per month, which is more than enough
for validating addresses.

Note: As of 2025, Foursquare uses the new Places API at places-api.foursquare.com
which requires a Service API key with Bearer authentication. If you have issues,
validate that you are not using a legacy API key (one which begins with "fqs3",
typically), and see https://docs.foursquare.com/fsq-developers-places/reference/migration-guide

=============================================================================
HOW TO SET YOUR API KEY:
=============================================================================
Set the FOURSQUARE_API_KEY environment variable before running this script.

On macOS/Linux:
    export FOURSQUARE_API_KEY="your_api_key_here"
    python tools/validate_addresses.py

On Windows (PowerShell):
    $env:FOURSQUARE_API_KEY="your_api_key_here"
    python tools/validate_addresses.py

Or create a .env file in the project root (already in .gitignore):
    echo 'FOURSQUARE_API_KEY=your_api_key_here' > .env

=============================================================================
IMPORTANT: Never commit your API key to version control!
=============================================================================
The .env file is already listed in .gitignore for this reason.
"""

import backoff
import os
import sys
import time
import json
import argparse
from pathlib import Path
from dataclasses import dataclass
from typing import Tuple
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError

import yaml


# Foursquare API configuration
FOURSQUARE_API_BASE = "https://places-api.foursquare.com/places/search"
FOURSQUARE_API_VERSION = "2025-06-17"  # Required version header

# Foursquare category IDs for law enforcement and government
# See: https://docs.foursquare.com/data-products/docs/categories
POLICE_CATEGORIES = [
    "12072",  # Police Station
    "12071",  # Government Building
    "12073",  # Sheriff's Office (if available)
]


@dataclass
class ValidationResult:
    """Result of validating a single department address."""

    department_name: str
    address: str
    status: str  # "match", "partial", "mismatch", "not_found", "error"
    foursquare_name: str | None = None
    foursquare_address: str | None = None
    foursquare_categories: list[str] | None = None
    error_message: str | None = None


def load_api_key() -> str:
    """
    Load the Foursquare API key from environment.

    Checks FOURSQUARE_API_KEY env var first, then tries to load from .env file.
    """
    api_key = os.environ.get("FOURSQUARE_API_KEY")

    if not api_key:
        # Try loading from .env file
        env_path = Path(__file__).parent.parent / ".env"
        if env_path.exists():
            with open(env_path) as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("FOURSQUARE_API_KEY="):
                        api_key = line.split("=", 1)[1].strip().strip("'\"")
                        break

    if not api_key:
        print("ERROR: FOURSQUARE_API_KEY environment variable not set.")
        print()
        print("To get an API key:")
        print("  1. Sign up at https://foursquare.com/developers/signup")
        print("  2. Create a project and copy your API key")
        print("  3. Run: export FOURSQUARE_API_KEY='your_key_here'")
        print()
        print("Or create a .env file in the project root with:")
        print("  FOURSQUARE_API_KEY=your_key_here")
        sys.exit(1)

    return api_key


def load_departments(yaml_path: Path) -> list[dict]:
    """Load departments from the YAML file."""
    with open(yaml_path) as f:
        departments = yaml.safe_load(f)

    # Filter to only departments with complete addresses
    complete = []
    for dept in departments:
        if all(
            dept.get(field) for field in ["name", "street", "city", "state", "zip_code"]
        ):
            complete.append(dept)

    return complete


# Backoff on 429 Too Many Requests
@backoff.on_predicate(backoff.expo, lambda x: x[-1] == "429", max_tries=5)
def search_foursquare(
    api_key: str, address: str, query: str = "police"
) -> Tuple[dict, str] | None:
    """
    Search Foursquare Places API for places near an address.

    Args:
        api_key: Foursquare API key
        address: Full address string to search near
        query: Search query (default: "police")

    Returns:
        API response dict or None if error
    """
    params = {
        "near": address,
        "query": query,
        "limit": 5,
    }

    url = f"{FOURSQUARE_API_BASE}?{urlencode(params)}"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "X-Places-Api-Version": FOURSQUARE_API_VERSION,
    }

    try:
        request = Request(url, headers=headers)
        with urlopen(request, timeout=10) as response:
            return (json.loads(response.read().decode()), str(response.status))
    except HTTPError as e:
        if e.code == 401:
            print("ERROR: Invalid API key. Please check your FOURSQUARE_API_KEY.")
            sys.exit(1)
        else:
            return ({"error": f"HTTP {e.code}: {e.reason}"}, str(e.code))
    except Exception as e:
        return ({"error": f"Non-HTTP error: {str(e)}"}, "0")


def validate_department(api_key: str, dept: dict) -> ValidationResult:
    """
    Validate a single department's address against Foursquare.

    Args:
        api_key: Foursquare API key
        dept: Department dict with name, street, city, state, zip_code

    Returns:
        ValidationResult with match status and details
    """
    full_address = (
        f"{dept['street']}, {dept['city']}, {dept['state']} {dept['zip_code']}"
    )
    dept_name = dept["name"].lower()

    # Search for police stations near this address
    result, _ = search_foursquare(api_key, full_address, "police")

    if result is None or "error" in result:
        error_msg = result.get("error", "Unknown error") if result else "No response"
        return ValidationResult(
            department_name=dept["name"],
            address=full_address,
            status="error",
            error_message=error_msg,
        )

    places = result.get("results", [])

    if not places:
        # Try a broader search without "police" query
        result, _ = search_foursquare(api_key, full_address, dept["name"].split()[0])
        places = result.get("results", []) if result and "error" not in result else []

    if not places:
        return ValidationResult(
            department_name=dept["name"],
            address=full_address,
            status="not_found",
        )

    # Check each result for a match
    for place in places:
        place_name = place.get("name", "").lower()
        place_location = place.get("location", {})
        place_address = place_location.get("formatted_address", "")
        place_zip = place_location.get("postcode", "")
        place_categories = [c.get("name", "") for c in place.get("categories", [])]
        distance = place.get("distance", 0)

        dept_words = set(dept_name.replace("'s", "").split())
        place_words = set(place_name.replace("'s", "").split())

        # Check if names match (fuzzy)
        name_keywords = set(
            [
                "police",
                "patrol",
                "station",
                "department",
                "sheriff",
                "office",
                "pd",
                "law enforcement",
                "public safety",
            ]
        )
        name_match = len(place_words & name_keywords) >= 1

        # Check if this is likely the same place - if there are more than just generic words in common,
        # then it's likely a match. And, if we remove all the dept_words from place_words, and there's
        # nothing left in place_words, then it's likely a match.
        common_words = dept_words & place_words
        significant_matches = common_words - {
            "police",
            "department",
            "office",
            "county",
            "city",
            "of",
            "the",
        }
        significant_match = (
            len(significant_matches) >= 1 or place_words - dept_words == set()
        )

        if significant_match and (distance < 500 or place_zip == dept["zip_code"]):
            return ValidationResult(
                department_name=dept["name"],
                address=full_address,
                status="match",
                foursquare_name=place.get("name"),
                foursquare_address=place_address,
                foursquare_categories=place_categories,
            )

        # Partial match: is a police station nearby
        if name_match and (distance < 500 or place_zip == dept["zip_code"]):
            return ValidationResult(
                department_name=dept["name"],
                address=full_address,
                status="partial",
                foursquare_name=place.get("name"),
                foursquare_address=place_address,
                foursquare_categories=place_categories,
            )

    # No good match found, return first result as potential mismatch
    first = places[0]
    return ValidationResult(
        department_name=dept["name"],
        address=full_address,
        status="mismatch",
        foursquare_name=first.get("name"),
        foursquare_address=first.get("location", {}).get("formatted_address", ""),
        foursquare_categories=[c.get("name", "") for c in first.get("categories", [])],
    )


def print_results(
    results: list[ValidationResult], show_suggested: bool = False
) -> None:
    """Print validation results in a readable format."""
    # Group by status
    matches = [r for r in results if r.status == "match"]
    partials = [r for r in results if r.status == "partial"]
    mismatches = [r for r in results if r.status == "mismatch"]
    not_found = [r for r in results if r.status == "not_found"]
    errors = [r for r in results if r.status == "error"]

    print("\n" + "=" * 70)
    print("ADDRESS VALIDATION REPORT")
    print("=" * 70)

    # Print all results in a simple format
    for r in results:
        status_icon = {
            "match": "✓",
            "partial": "~",
            "mismatch": "✗",
            "not_found": "?",
            "error": "!",
        }.get(r.status, "?")

        print(f"\n{status_icon} {r.department_name}")
        print(f"  Address: {r.address}")

        if r.status == "match":
            print(f"  Found:   {r.foursquare_name}")
        elif r.status == "partial":
            print(f"  Found:   {r.foursquare_name}")
            if show_suggested and r.foursquare_address:
                print(f"  Suggested: {r.foursquare_address}")
        elif r.status == "mismatch":
            print(f"  Found:   {r.foursquare_name}")
            if show_suggested and r.foursquare_address:
                print(f"  Suggested: {r.foursquare_address}")
        elif r.status == "not_found":
            print("  Found:   No police stations found nearby")
        elif r.status == "error":
            print(f"  Error:   {r.error_message}")

    # Print summary
    print("\n" + "-" * 70)
    print("SUMMARY")
    print("-" * 70)
    print(f"  ✓ Matches:     {len(matches):3d}")
    print(f"  ~ Partial:     {len(partials):3d}")
    print(f"  ✗ Mismatches:  {len(mismatches):3d}")
    print(f"  ? Not Found:   {len(not_found):3d}")
    print(f"  ! Errors:      {len(errors):3d}")
    print("  ---------------------")
    print(f"    Total:       {len(results):3d}")
    print()


def find_default_departments_file() -> Path | None:
    """Find a departments.yaml file in the data directory."""
    data_dir = Path(__file__).parent.parent / "data"

    # Look for departments.yaml in any subdirectory
    for yaml_file in data_dir.glob("*/departments.yaml"):
        return yaml_file

    # Fall back to data/departments.yaml if it exists
    direct_file = data_dir / "departments.yaml"
    if direct_file.exists():
        return direct_file

    return None


def main():
    default_file = find_default_departments_file()

    parser = argparse.ArgumentParser(
        description="Validate police department addresses using Foursquare Places API"
    )
    parser.add_argument(
        "--departments",
        "-d",
        type=Path,
        default=default_file,
        help="Path to departments YAML file (e.g., data/wa/departments.yaml)",
    )
    parser.add_argument(
        "--show-suggested",
        "-s",
        action="store_true",
        help="Show suggested addresses from Foursquare for mismatches",
    )
    parser.add_argument(
        "--limit",
        "-l",
        type=int,
        default=None,
        help="Limit number of departments to check (for testing)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.2,
        help="Delay between API requests in seconds (default: 0.2)",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=None,
        help="Save results to JSON file",
    )

    args = parser.parse_args()

    # Load API key
    api_key = load_api_key()

    # Load departments
    if args.departments is None:
        print(
            "ERROR: No departments file specified and none found in data/*/departments.yaml"
        )
        print()
        print("Usage:")
        print("  python tools/validate_addresses.py -d data/wa/departments.yaml")
        print("  python tools/validate_addresses.py -d data/or/departments.yaml")
        sys.exit(1)

    if not args.departments.exists():
        print(f"ERROR: Departments file not found: {args.departments}")
        sys.exit(1)

    departments = load_departments(args.departments)
    print(f"Loaded {len(departments)} departments from {args.departments}")

    if args.limit:
        departments = departments[: args.limit]
        print(f"Limiting to first {args.limit} departments")

    # Validate each department
    results = []
    for i, dept in enumerate(departments, 1):
        print(
            f"  [{i}/{len(departments)}] Checking {dept['name']}...", end="", flush=True
        )

        result = validate_department(api_key, dept)
        results.append(result)

        status_emoji = {
            "match": "✓",
            "partial": "~",
            "mismatch": "✗",
            "not_found": "?",
            "error": "!",
        }
        print(f" {status_emoji.get(result.status, '?')} {result.status}")

        # Rate limiting
        if i < len(departments):
            time.sleep(args.delay)

    # Print results
    print_results(results, show_suggested=args.show_suggested)

    # Save to JSON if requested
    if args.output:
        output_data = [
            {
                "department": r.department_name,
                "address": r.address,
                "status": r.status,
                "foursquare_name": r.foursquare_name,
                "foursquare_address": r.foursquare_address,
                "foursquare_categories": r.foursquare_categories,
                "error": r.error_message,
            }
            for r in results
        ]
        with open(args.output, "w") as f:
            json.dump(output_data, f, indent=2)
        print(f"Results saved to {args.output}")


if __name__ == "__main__":
    main()
