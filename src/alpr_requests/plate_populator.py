import json
from abc import ABC, abstractmethod
from pathlib import Path


# ---------------------------------------------------------------------------
# DataSource base class
# ---------------------------------------------------------------------------


class DataSource(ABC):
    """Base class for plate data source parsers.

    Subclasses must set ``source_name`` (matching the ``"source"`` field in
    ``manifest.json``) and implement :meth:`parse` and :meth:`parse_filtered`.
    """

    source_name: str

    @abstractmethod
    def parse(self, file_path: Path) -> list[str]:
        """Return all plates from *file_path*."""

    @abstractmethod
    def parse_filtered(self, file_path: Path, state: str) -> list[str]:
        """Return plates from *file_path* that match *state*."""


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

SOURCE_REGISTRY: dict[str, DataSource] = {}


def register_source(cls: type[DataSource]) -> type[DataSource]:
    """Class decorator — instantiate *cls* and add it to the registry."""
    instance = cls()
    SOURCE_REGISTRY[instance.source_name] = instance
    return cls


# ---------------------------------------------------------------------------
# Concrete sources
# ---------------------------------------------------------------------------


@register_source
class StopiceSource(DataSource):
    source_name = "stopice"

    def parse(self, file_path: Path) -> list[str]:
        from alpr_requests.data_parsers.stopice import parse_plate_records

        result = parse_plate_records(file_path.read_text())
        plates = {r["plate"] for r in result.clean + result.cleaned_up}
        return sorted(plates)

    def parse_filtered(self, file_path: Path, state: str) -> list[str]:
        from alpr_requests.data_parsers.stopice import filter_plates_by_state

        return filter_plates_by_state(file_path.read_text(), state)


@register_source
class PdxIcePlatesSource(DataSource):
    source_name = "pdx_ice_plates"

    def parse(self, file_path: Path) -> list[str]:
        from alpr_requests.data_parsers.pdx_ice_plates import parse_plates

        return sorted(parse_plates(file_path.read_text()).keys())

    def parse_filtered(self, file_path: Path, state: str) -> list[str]:
        from alpr_requests.data_parsers.pdx_ice_plates import parse_plates

        plates = parse_plates(file_path.read_text())
        return sorted(
            plate
            for plate, rec in plates.items()
            if rec.get("STATE", "").upper() == state.upper()
        )


# ---------------------------------------------------------------------------
# Manifest helpers
# ---------------------------------------------------------------------------

_NATIONAL_KEY = "national"


def load_manifest(data_dir: Path) -> dict:
    """Read manifest.json from *data_dir* and return its contents."""
    manifest_path = data_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")
    with open(manifest_path) as f:
        return json.load(f)


def _is_national(group_key: str) -> bool:
    return group_key == _NATIONAL_KEY


# ---------------------------------------------------------------------------
# Collection
# ---------------------------------------------------------------------------


def collect_plates_from_sources(
    data_dir: Path,
    state: str | None = None,
    sources: list[str] | None = None,
    include_national: bool = True,
) -> list[str]:
    """Iterate manifest entries, dispatch to sources, deduplicate, return sorted list.

    When *state* is provided:
      - State-local groups (group key matches state, case-insensitive) are
        parsed in full — all plates are included.
      - National groups are parsed with ``parse_filtered`` so only plates
        matching the state are returned.
    When *state* is ``None``, all groups are parsed in full.

    If *include_national* is ``False``, national groups are skipped entirely.
    """
    manifest = load_manifest(data_dir)
    all_plates: set[str] = set()

    manifest.pop("$schema", None)  # Ignore schema entry if present

    for group_key, group in manifest.items():
        national = _is_national(group_key)

        # Skip national sources when asked
        if national and not include_national:
            continue

        # When filtering by state, skip state-local groups that don't match
        if state and not national:
            if group_key.upper() != state.upper():
                continue

        directory = group.get("directory", group_key)

        for file_entry in group.get("files", []):
            if file_entry.get("kind") != "plates":
                continue

            source_name = file_entry["source"]

            if sources and source_name not in sources:
                continue

            if source_name not in SOURCE_REGISTRY:
                print(f"  Warning: no source registered for '{source_name}', skipping")
                continue

            file_path = data_dir / directory / file_entry["name"]
            if not file_path.exists():
                print(f"  Warning: file not found: {file_path}, skipping")
                continue

            ds = SOURCE_REGISTRY[source_name]

            if state and national:
                plates = ds.parse_filtered(file_path, state)
            elif state and not national:
                # State-local group matching the requested state — take all
                plates = ds.parse(file_path)
            else:
                plates = ds.parse(file_path)

            all_plates.update([plate.upper() for plate in plates])

    return sorted(all_plates)
