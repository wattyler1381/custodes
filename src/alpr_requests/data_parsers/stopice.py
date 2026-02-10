#!/usr/bin/env python3
"""Parse and filter StopICE license plate records."""

import argparse
import re
import sys
import logging
import defusedxml.ElementTree as ET
from xml.etree.ElementTree import ParseError
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from alpr_requests.data_parsers.cleanup import strip_pseudo_tags


_LOGGER = logging.getLogger(__name__)


def init_logger(level: int = logging.INFO) -> None:
    """Initialize the logger with the specified log level."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


# Pattern to extract individual plate_file blocks
PLATE_FILE_PATTERN = re.compile(
    r"(<plate_file_[^>]+>.*?</plate_file_[^>]+>)", re.DOTALL
)


@dataclass
class ParseResult:
    """Collects records into clean / cleaned-up / failed buckets."""

    clean: list[dict] = field(default_factory=list)
    cleaned_up: list[dict] = field(default_factory=list)
    failed_blocks: list[tuple[str, str, str]] = field(default_factory=list)

    clean_plate_count: int = 0
    cleaned_up_plate_count: int = 0
    fail_plate_count: int = 0


def extract_plate_files(xml_content: str) -> Iterator[tuple[str, str]]:
    """
    Extract individual plate_file XML blocks from the content.

    Yields:
        Tuples of (plate_id, xml_block) for each plate_file found
    """
    for match in PLATE_FILE_PATTERN.finditer(xml_content):
        block = match.group(1)
        # Extract plate ID from opening tag
        tag_match = re.match(r"<plate_file_([^>]+)>", block)
        if tag_match:
            plate_id = tag_match.group(1)
            yield plate_id, block


def _records_from_xml(plate_id: str, xml_block: str) -> list[dict]:
    """Parse a plate_file XML block into a list of record dicts."""
    root = ET.fromstring(xml_block)
    records = []
    for record in root.findall("record"):
        record_dict = {"plate": plate_id}
        for child in record:
            record_dict[child.tag] = child.text or ""
        records.append(record_dict)
    return records


def parse_plate_records(
    xml_content: str, failures_file: Path | None = None
) -> ParseResult:
    """
    Parse XML plate records into clean, cleaned-up, and failed buckets.

    Each plate_file block is tried with the standard parser first.  If that
    fails, pseudo-tag cleanup is applied and the block is retried.  If that
    also fails, the raw block is saved for manual review.

    Args:
        xml_content: The full XML content
        failures_file: Optional path to write blocks that could not be parsed
    """
    result = ParseResult()

    for plate_id, block in extract_plate_files(xml_content):
        # Try parsing as-is first
        try:
            records = _records_from_xml(plate_id, block)
            result.clean.extend(records)
            result.clean_plate_count += 1
            continue
        except ParseError:
            pass

        # Try again after stripping pseudo-tags
        cleaned = strip_pseudo_tags(block)
        try:
            records = _records_from_xml(plate_id, cleaned)
            result.cleaned_up.extend(records)
            result.cleaned_up_plate_count += 1
        except ParseError as e:
            result.fail_plate_count += 1
            result.failed_blocks.append((plate_id, block, str(e)))
            _LOGGER.warning(f"Failed to parse plate_file_{plate_id}: {e}")

    # Write failures to file if requested
    if failures_file and result.failed_blocks:
        with open(failures_file, "w") as f:
            f.write(
                f"<!-- {len(result.failed_blocks)} plate files failed to parse -->\n"
            )
            f.write("<failed_plate_files>\n\n")
            for plate_id, block, error in result.failed_blocks:
                f.write(f"<!-- Error: {error} -->\n")
                f.write(block)
                f.write("\n\n")
            f.write("</failed_plate_files>\n")
        _LOGGER.info(
            f"Wrote {len(result.failed_blocks)} failed blocks to {failures_file}",
        )

    total = (
        result.clean_plate_count
        + result.cleaned_up_plate_count
        + result.fail_plate_count
    )
    _LOGGER.info(
        f"Parsed {total} plate files: "
        f"{result.clean_plate_count} clean, "
        f"{result.cleaned_up_plate_count} cleaned up, "
        f"{result.fail_plate_count} failed",
    )

    return result


def _filter_records(records: list[dict], field: str, regex: re.Pattern) -> list[dict]:
    return [r for r in records if regex.search(r.get(field, ""))]


def _filter_records_multi(
    records: list[dict], fields: list[str], regex: re.Pattern
) -> list[dict]:
    """Filter records matching regex against any of the given fields."""
    results = []
    for r in records:
        for f in fields:
            if regex.search(r.get(f, "")):
                results.append(r)
                break
    return results


def _deduplicate(records: list[dict]) -> OrderedDict[str, list[str]]:
    """Group records by plate, collecting unique addresses in seen order."""
    plates: OrderedDict[str, list[str]] = OrderedDict()
    for r in records:
        plate = r["plate"]
        addr = r.get("address", "")
        if plate not in plates:
            plates[plate] = []
        if addr and addr not in plates[plate]:
            plates[plate].append(addr)
    return plates


def _format_yaml(plates: OrderedDict[str, list[str]]) -> str:
    """Format deduplicated plates as a YAML list of strings."""
    lines = []
    for plate in plates:
        lines.append(f'- "{plate}"')
    return "\n".join(lines)


def _format_report(plates: OrderedDict[str, list[str]]) -> str:
    """Format deduplicated plates as a text report with indented addresses."""
    lines = []
    for plate, addrs in plates.items():
        lines.append(plate)
        for addr in addrs:
            lines.append(f"  {addr}")
    return "\n".join(lines)


def _print_record(r: dict, verbose: bool) -> None:
    if verbose:
        print(f"{r['plate']}:")
        for k, v in r.items():
            if k != "plate":
                print(f"  {k}: {v}")
    else:
        print(r["plate"])


def _filter_records_by_state(
    records: list[dict], fields: list[str], state: str
) -> list[dict]:
    """Filter records whose *fields* match *state* via address parsing."""
    from alpr_requests.address_parser import matches_state

    results = []
    for r in records:
        for f in fields:
            if matches_state(r.get(f, ""), state):
                results.append(r)
                break
    return results


def filter_plates_by_state(
    xml_content: str,
    state_code: str,
    failures_file: Path | None = None,
) -> list[str]:
    """Filter StopICE XML data by state and return a sorted, deduplicated plate list.

    This is the programmatic entry point used by the plate populator.
    """
    result = parse_plate_records(xml_content, failures_file)
    all_records = result.clean + result.cleaned_up

    # Match against both address and comments fields
    matches = _filter_records_by_state(all_records, ["address", "comments"], state_code)
    plates = _deduplicate(matches)
    return sorted(plates.keys())


def main():
    from alpr_requests.address_parser import get_available_states

    parser = argparse.ArgumentParser(
        description="Filter license plate records by field regex"
    )
    parser.add_argument("file", type=Path, help="Path to XML file")
    parser.add_argument(
        "-f",
        "--field",
        default="address",
        help="Field to match against (default: address)",
    )
    parser.add_argument(
        "-p", "--pattern", required=False, default=None, help="Regex pattern to match"
    )
    parser.add_argument(
        "-s",
        "--state",
        default=None,
        help="Filter by US state code (e.g. WA, OR, CA, NY)",
    )
    parser.add_argument(
        "--match-comments",
        action="store_true",
        help="Also filter against the comments field",
    )
    parser.add_argument(
        "-i", "--ignore-case", action="store_true", help="Case-insensitive matching"
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Show full record details, not just plate numbers",
    )
    parser.add_argument(
        "--format",
        choices=["yaml", "report"],
        default="yaml",
        help="Output format: yaml (YAML list of strings), "
        "report (plate with indented addresses)",
    )
    parser.add_argument(
        "--failures",
        default="/tmp/failed_plates.xml",
        type=str,
        help="Path to write failed plate_file blocks for cleanup",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        help="Logging level (default: INFO; default in yaml mode: ERROR)",
    )
    args = parser.parse_args()

    # Require at least one of --pattern or --state
    if not args.pattern and not args.state:
        parser.error("at least one of --pattern or --state is required")

    # Validate state code when provided
    if args.state and args.state.upper() not in get_available_states():
        parser.error(
            f"unknown state code '{args.state}'; "
            f"use a two-letter US state abbreviation (e.g. WA, OR, CA)"
        )

    # --state implies --match-comments
    if args.state:
        args.match_comments = True

    failures = Path(args.failures)
    if args.format == "yaml" and args.log_level == "INFO":
        init_logger(logging.ERROR)
    else:
        init_logger(args.log_level.upper())

    xml_content = args.file.read_text()
    result = parse_plate_records(xml_content, failures)

    # Determine which fields to search
    fields = [args.field]
    if args.match_comments and "comments" not in fields:
        fields.append("comments")

    all_records = result.clean + result.cleaned_up

    if args.state:
        # Use multi-strategy address parser for state filtering
        all_matches = _filter_records_by_state(all_records, fields, args.state)
    else:
        # Use custom regex for --pattern
        flags = re.IGNORECASE if args.ignore_case else 0
        regex = re.compile(args.pattern, flags)
        if len(fields) > 1:
            all_matches = _filter_records_multi(all_records, fields, regex)
        else:
            clean_matches = _filter_records(result.clean, args.field, regex)
            cleaned_up_matches = _filter_records(result.cleaned_up, args.field, regex)
            all_matches = clean_matches + cleaned_up_matches

    if args.format in ("yaml", "report"):
        plates = _deduplicate(all_matches)
        if args.format == "yaml":
            print(_format_yaml(plates))
        else:
            print(_format_report(plates))
    else:
        for r in all_matches:
            _print_record(r, args.verbose)

    # --- Summary ---
    if result.fail_plate_count and args.format != "yaml":
        print(
            f"--- {result.fail_plate_count} plate files could not be parsed; "
            f"see {failures} ---",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main()
