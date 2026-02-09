#!/usr/bin/env python3
"""Normalize StopICE XML addresses via the US Census Geocoder.

This tool is intended to batch-geocode the free-form address strings in a
StopICE XML file and write back a version with normalized city/state/zip
fields.  Normalized addresses make the offline address parser
(``address_parser.py``) significantly more accurate because it no longer
needs to guess state from typos, landmarks, or partial text.

The US Census Geocoder API is free and requires no authentication.
  - Endpoint: https://geocoding.geo.census.gov/geocoder/geographies/addressbatch
  - Accepts CSV batches of up to 10,000 addresses per request.
  - Returns matched address, coordinates, state FIPS, county, tract, block.

Typical workflow:
  1. Run this script against the StopICE XML to produce a normalized copy.
  2. Use the normalized copy with ``custodes populate --state XX`` for
     higher-accuracy plate filtering.
"""

import sys


def main() -> None:
    print(
        "normalize_stopice is not yet implemented.\n"
        "\n"
        "When complete, this tool will:\n"
        "  1. Parse addresses from a StopICE XML file.\n"
        "  2. Batch-geocode them via the free US Census Geocoder API.\n"
        "  3. Write a normalized copy with proper city/state/zip fields.\n"
        "\n"
        "See the module docstring for details on the intended design.",
        file=sys.stderr,
    )
    raise SystemExit(1)


if __name__ == "__main__":
    main()
