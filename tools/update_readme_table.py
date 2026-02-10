#!/usr/bin/env python3
"""Generate the State Coverage table in CONTRIBUTING.md from manifest.json."""

import json
import re
from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parent.parent
_DATA_DIR = _ROOT / "src" / "alpr_requests" / "data"
_TEMPLATES_DIR = _ROOT / "src" / "alpr_requests" / "templates"
_CONTRIB = _ROOT / "docs" / "CONTRIBUTING.md"
_MANIFEST = _DATA_DIR / "manifest.json"

_START_MARKER = "<!-- STATE_COVERAGE_TABLE_START -->"
_END_MARKER = "<!-- STATE_COVERAGE_TABLE_END -->"
_MARKER_RE = re.compile(
    rf"{re.escape(_START_MARKER)}.*?{re.escape(_END_MARKER)}",
    re.DOTALL,
)

_ALL_STATES = [
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL",
    "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME",
    "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH",
    "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI",
    "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI",
    "WY",
]


def _latest_date(files: list[dict]) -> str:
    """Return the most recent date string from plate file entries, or '-'."""
    dates = [f["date"] for f in files if f.get("kind") == "plates" and f.get("date")]
    return max(dates) if dates else "-"


def _count_departments(state_key: str, group: dict) -> int:
    """Count department entries in the departments YAML for a state."""
    for f in group.get("files", []):
        if f.get("kind") == "departments":
            dept_path = _DATA_DIR / group.get("directory", state_key) / f["name"]
            if dept_path.exists():
                with open(dept_path) as fh:
                    data = yaml.safe_load(fh)
                return len(data) if isinstance(data, list) else 0
    return 0


def build_table(manifest: dict) -> str:
    """Build a markdown table from manifest data."""
    national_date = "-"
    national_group = manifest.get("national")
    if national_group:
        national_date = _latest_date(national_group.get("files", []))

    rows: list[tuple[str, str, str, str, str, str]] = []
    for state in _ALL_STATES:
        key = state.lower()
        group = manifest.get(key, {})
        template_exists = (_TEMPLATES_DIR / f"{key}-pra.md.j2").exists()
        successful = group.get("successful_requests", False)
        state_date = _latest_date(group.get("files", []))
        dept_count = _count_departments(key, group)

        rows.append((
            state,
            "Yes" if template_exists else "No",
            "Yes" if successful else "No",
            state_date,
            national_date,
            str(dept_count),
        ))

    header = "| State | Template | Successful Requests | State Data | National Data | Departments |"
    separator = "|-------|----------|---------------------|------------|---------------|-------------|"
    lines = [header, separator]
    for row in rows:
        lines.append(f"| {' | '.join(row)} |")
    return "\n".join(lines)


def update_contrib(doc_text: str, table: str) -> str:
    """Replace content between markers with the new table."""
    replacement = f"{_START_MARKER}\n{table}\n{_END_MARKER}"
    if _MARKER_RE.search(doc_text):
        return _MARKER_RE.sub(replacement, doc_text)
    raise ValueError(
        f"Could not find {_START_MARKER} / {_END_MARKER} markers in CONTRIBUTING.md"
    )


def main() -> None:
    manifest = json.loads(_MANIFEST.read_text())
    table = build_table(manifest)
    doc_text = _CONTRIB.read_text()
    updated = update_contrib(doc_text, table)
    if updated != doc_text:
        _CONTRIB.write_text(updated)
        print("CONTRIBUTING.md updated.")
    else:
        print("CONTRIBUTING.md already up to date.")


if __name__ == "__main__":
    main()
