#!/usr/bin/env python3
"""Clean up malformed plate_file XML blocks by stripping pseudo-tags.

Pseudo-tags are lines that look like XML but aren't valid, e.g.:
  <Color: Dark Grey > Plate Cover: No Rear Cover</Color: Dark Grey >
  <* State: OR > Make: Dodge </* State: OR >
  <  Additional Information  :   TOP:  Chino Hills Ford >

These are data entry artifacts where structured data was formatted with
angle brackets. The information is already duplicated in <comments>.
"""

import re
import xml.etree.ElementTree as ET
from xml.etree.ElementTree import ParseError

# Matches entire lines that begin with a pseudo-tag opener.
# Three variants:
#   1. <Color: Dark Grey > ...  — word + colon + space
#   2. <* State: OR > ...       — non-ASCII / non-alpha after <
#   3. <  Additional Info ...>  — whitespace after <
# The line may contain a matching pseudo-close-tag too; we drop the whole line.
PSEUDO_TAG_LINE = re.compile(
    r"^[ \t]*<"
    r"(?:"
    r"/?[a-zA-Z_]\w*:\s"  # <Color: ... or </Color: ...
    r"|"
    r"/?[^a-zA-Z_/?!\s]"  # <* ... or </* ...
    r"|"
    r"/?\s"  # <  ... or </  ... (whitespace after < or </)
    r")"
    r".*$",  # consume rest of line
    re.MULTILINE,
)


def strip_pseudo_tags(block: str) -> str:
    """Remove lines that are pseudo-tags from an XML block."""
    return PSEUDO_TAG_LINE.sub("", block)


def try_parse(block: str) -> tuple[bool, str, str]:
    """Try to parse a block. Returns (success, cleaned_block, error_or_empty)."""
    cleaned = strip_pseudo_tags(block)
    try:
        ET.fromstring(cleaned)
        return True, cleaned, ""
    except ParseError as e:
        return False, cleaned, str(e)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    failures_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("failures.xml")
    if not failures_path.exists():
        print(f"File not found: {failures_path}", file=sys.stderr)
        sys.exit(1)

    content = failures_path.read_text()

    # Extract individual plate_file blocks from the failures file
    block_pattern = re.compile(r"(<plate_file_[^>]+>.*?</plate_file_[^>]+>)", re.DOTALL)
    blocks = block_pattern.findall(content)

    fixed = 0
    still_broken = []

    for block in blocks:
        tag_match = re.match(r"<plate_file_([^>]+)>", block)
        plate_id = tag_match.group(1) if tag_match else "???"

        cleaned = strip_pseudo_tags(block)
        changed = cleaned != block

        try:
            ET.fromstring(cleaned)
            if changed:
                print(f"  {plate_id}: fixed by stripping pseudo-tags")
            else:
                print(f"  {plate_id}: already valid (no fix needed)")
            fixed += 1
        except ParseError as e:
            print(f"  {plate_id}: still broken after cleanup: {e}")
            still_broken.append((plate_id, cleaned, str(e)))

    print(f"\nResults: {fixed}/{len(blocks)} fixed, {len(still_broken)} remaining")

    if still_broken:
        print("\nStill broken:")
        for plate_id, _, err in still_broken:
            print(f"  {plate_id}: {err}")
