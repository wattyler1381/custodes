"""Centralized configuration for alpr_requests."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from alpr_requests.models import Requester

# Root of the installed package — used to locate bundled data and templates.
_PACKAGE_DIR = Path(__file__).resolve().parent


@dataclass
class Defaults:
    templates_dir: Path = None
    data_dir: Path = None
    template_suffix: str = "-pra.md.j2"

    # Other loading methods can be defined as needed; precedence is easily controlled by ordering in __post_init__.
    def _load_from_env(self):
        env_dir = os.environ.get("CUSTODES_TEMPLATES_DIR")
        if env_dir is not None:
            self.templates_dir = Path(env_dir)
        self.template_suffix = os.environ.get(
            "CUSTODES_TEMPLATE_SUFFIX", self.template_suffix
        )

    def __post_init__(self) -> None:
        """Set bundled paths, then override from environment variables when set."""
        if self.templates_dir is None:
            self.templates_dir = _PACKAGE_DIR / "templates"
        if self.data_dir is None:
            self.data_dir = _PACKAGE_DIR / "data"
        self._load_from_env()


@dataclass
class Config:
    requester: Requester
    start_date: str
    end_date: str = ""
    fee_threshold: str = "0"
    plates: list[str] = field(default_factory=list)
    departments: list[dict] = field(default_factory=list)
    debug: bool = False

    def __post_init__(self) -> None:
        if not self.end_date:
            self.end_date = date.today().strftime("%B %d, %Y")

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------

    @classmethod
    def from_yaml(cls, path: Path, debug: bool = False) -> Config:
        """Load a Config from a YAML file."""
        with open(path) as f:
            raw = yaml.safe_load(f)

        requester = Requester(**raw["requester"])
        return cls(
            requester=requester,
            start_date=raw["start_date"],
            end_date=raw.get("end_date", ""),
            fee_threshold=str(raw.get("fee_threshold", "0")),
            plates=raw.get("plates", []) or [],
            departments=raw.get("departments", []) or [],
            debug=debug,
        )

    def to_yaml(self, path: Path) -> None:
        """Write the config to *path* in a human-friendly YAML format."""
        lines: list[str] = [
            (
                "# custodes configuration\n"
                "# Auto-generated; manual edits are okay; re-run 'custodes populate' to update plates.\n\n"
            )
        ]

        # requester block
        r = self.requester
        lines.append("requester:")
        lines.append(f'  name: "{r.name}"')
        lines.append(f'  street: "{r.street}"')
        lines.append(f'  city: "{r.city}"')
        lines.append(f'  state: "{r.state}"')
        lines.append(f'  zip_code: "{r.zip_code}"')
        lines.append(f'  phone: "{r.phone}"')
        lines.append(f'  email: "{r.email}"')
        lines.append("")

        # scalar fields
        lines.append(f'start_date: "{self.start_date}"')
        lines.append(f'end_date: "{self.end_date}"')
        lines.append(f'fee_threshold: "{self.fee_threshold}"')
        lines.append("")

        # plates in flow style
        if self.plates:
            plate_entries = [f'  "{p}",' for p in self.plates]
            lines.append("plates: [")
            lines.extend(plate_entries)
            lines.append("]")
        else:
            lines.append("plates: []")
        lines.append("")

        # departments
        if self.departments:
            lines.append("departments:")
            for dept in self.departments:
                lines.append(f'  - name: "{dept["name"]}"')
                for key in ("street", "city", "state", "zip_code"):
                    if key in dept:
                        lines.append(f'    {key}: "{dept[key]}"')
        else:
            lines.append("# departments: []")
            lines.append(
                "# Departments are maintained in a separate file. Use --departments to specify:"
            )
            lines.append("#   custodes render --departments departments.yaml")

        lines.append("")
        path.write_text("\n".join(lines))

    # ------------------------------------------------------------------
    # Departments
    # ------------------------------------------------------------------

    def load_departments(self, path: Path = None) -> None:
        """Override departments from an external YAML file."""
        if path is None:
            raise ValueError("No departments.yaml path provided to load_departments.")
        with open(path) as f:
            departments = yaml.safe_load(f)
        if not isinstance(departments, list):
            raise ValueError(
                f"Expected a YAML list in '{path}', got {type(departments).__name__}"
            )
        self.departments = departments

    # ------------------------------------------------------------------
    # Plates
    # ------------------------------------------------------------------

    def set_plates(self, plates: list[str], merge: bool = False) -> tuple[int, int]:
        """Replace or merge plates. Returns (total, added)."""
        existing = set(self.plates) if merge else set()
        new_set = set(plates)
        merged = sorted(existing | new_set)
        added = len(new_set - existing)
        self.plates = merged
        return len(merged), added
