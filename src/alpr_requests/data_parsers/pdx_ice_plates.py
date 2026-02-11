#!/usr/bin/env python3
"""Parse Portland ICE license plate records: https://ipfs.io/ipfs/bafybeign25hjov5cjxt6oei6zp5ei7k4wbkgm4usxhahjkl3wsbi4w7gxu/"""

import argparse
import json
import logging
from pathlib import Path


_LOGGER = logging.getLogger(__name__)


def init_logger(level: int = logging.INFO) -> None:
    """Initialize the logger with the specified log level."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def parse_plates(input: str = "") -> dict[str, dict]:
    """Parse Portland ICE license plate records from JSON input."""
    results = {}
    try:
        plates = json.loads(input)
    except json.JSONDecodeError as e:
        _LOGGER.error(f"Failed to parse JSON input: {e}")
        raise
    for item in plates:
        results[item["PLATE"]] = item
    return results


def main():
    parser = argparse.ArgumentParser(
        description="Parse Portland ICE license plate records."
    )
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="Input JSON file path",
    )
    parser.add_argument(
        "--format",
        type=str,
        choices=["yaml", "report"],
        default="yaml",
        help="Output format (default: yaml)",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        help="Set the logging level (default: INFO)",
    )
    args = parser.parse_args()

    init_logger(args.log_level.upper())
    plates = parse_plates(args.input.read_text())

    if args.format == "yaml":
        for plate in plates:
            print(f'- "{plate}"')
    else:
        for plate, record in plates.items():
            print(f"{plate}:")
            for key, value in record.items():
                if key != "PLATE":
                    print(f"  {key}: {value}")


if __name__ == "__main__":
    main()
