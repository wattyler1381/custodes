"""Tests for alpr_requests.plate_populator module."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from alpr_requests.plate_populator import (
    DataSource,
    SOURCE_REGISTRY,
    _is_national,
    collect_plates_from_sources,
    load_manifest,
    register_source,
)


# ── helpers ─────────────────────────────────────────────────────────────


def _write_manifest(data_dir: Path, manifest: dict) -> None:
    """Write a manifest.json into *data_dir*."""
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "manifest.json").write_text(json.dumps(manifest))


def _write_data_file(data_dir: Path, directory: str, name: str, content: str) -> None:
    """Write a data file at *data_dir/directory/name*."""
    target = data_dir / directory / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)


class FakeSource(DataSource):
    """Minimal DataSource for testing the collection pipeline."""

    source_name = "fake"

    def __init__(
        self, plates: list[str] | None = None, filtered: list[str] | None = None
    ):
        self._plates = plates or []
        self._filtered = filtered or []

    def parse(self, file_path: Path) -> list[str]:
        return list(self._plates)

    def parse_filtered(self, file_path: Path, state: str) -> list[str]:
        return list(self._filtered)


# ── load_manifest ──────────────────────────────────────────────────────


class TestLoadManifest:
    def test_loads_json(self, tmp_path):
        _write_manifest(tmp_path, {"national": {"files": []}})
        manifest = load_manifest(tmp_path)
        assert "national" in manifest

    def test_raises_when_missing(self, tmp_path):
        with pytest.raises(FileNotFoundError, match="Manifest not found"):
            load_manifest(tmp_path)


# ── _is_national ───────────────────────────────────────────────────────


class TestIsNational:
    def test_national(self):
        assert _is_national("national") is True

    def test_state_key(self):
        assert _is_national("wa") is False
        assert _is_national("or") is False


# ── register_source ───────────────────────────────────────────────────


class TestRegisterSource:
    def test_registered_sources_in_registry(self):
        assert "stopice" in SOURCE_REGISTRY
        assert "pdx_ice_plates" in SOURCE_REGISTRY

    def test_decorator_returns_class(self):
        original_len = len(SOURCE_REGISTRY)

        @register_source
        class _TestSource(DataSource):
            source_name = "_test_register"

            def parse(self, file_path):
                return []

            def parse_filtered(self, file_path, state):
                return []

        assert "_test_register" in SOURCE_REGISTRY
        # Clean up
        del SOURCE_REGISTRY["_test_register"]


# ── collect_plates_from_sources ────────────────────────────────────────


class TestCollectNoState:
    """No --state: all groups parsed in full via parse()."""

    def test_collects_all_plates(self, tmp_path):
        manifest = {
            "national": {
                "directory": "national",
                "files": [{"name": "data.xml", "kind": "plates", "source": "fake"}],
            },
            "or": {
                "directory": "or",
                "files": [{"name": "data.json", "kind": "plates", "source": "fake"}],
            },
        }
        _write_manifest(tmp_path, manifest)
        _write_data_file(tmp_path, "national", "data.xml", "")
        _write_data_file(tmp_path, "or", "data.json", "")

        fake = FakeSource(plates=["abc123", "xyz789"])
        with patch.dict(SOURCE_REGISTRY, {"fake": fake}):
            result = collect_plates_from_sources(tmp_path)

        assert result == ["ABC123", "XYZ789"]

    def test_deduplicates(self, tmp_path):
        manifest = {
            "national": {
                "directory": "national",
                "files": [{"name": "a.xml", "kind": "plates", "source": "fake"}],
            },
            "or": {
                "directory": "or",
                "files": [{"name": "b.json", "kind": "plates", "source": "fake"}],
            },
        }
        _write_manifest(tmp_path, manifest)
        _write_data_file(tmp_path, "national", "a.xml", "")
        _write_data_file(tmp_path, "or", "b.json", "")

        fake = FakeSource(plates=["DUP111"])
        with patch.dict(SOURCE_REGISTRY, {"fake": fake}):
            result = collect_plates_from_sources(tmp_path)

        assert result == ["DUP111"]


class TestCollectWithState:
    """--state given: national filtered, matching state-local parsed in full."""

    def test_national_uses_parse_filtered(self, tmp_path):
        manifest = {
            "national": {
                "directory": "national",
                "files": [{"name": "data.xml", "kind": "plates", "source": "fake"}],
            },
        }
        _write_manifest(tmp_path, manifest)
        _write_data_file(tmp_path, "national", "data.xml", "")

        fake = FakeSource(plates=["ALL1"], filtered=["FILTERED1"])
        with patch.dict(SOURCE_REGISTRY, {"fake": fake}):
            result = collect_plates_from_sources(tmp_path, state="WA")

        assert result == ["FILTERED1"]

    def test_matching_state_group_uses_parse(self, tmp_path):
        manifest = {
            "wa": {
                "directory": "wa",
                "files": [{"name": "local.json", "kind": "plates", "source": "fake"}],
            },
        }
        _write_manifest(tmp_path, manifest)
        _write_data_file(tmp_path, "wa", "local.json", "")

        fake = FakeSource(plates=["LOCAL1"], filtered=["WRONG"])
        with patch.dict(SOURCE_REGISTRY, {"fake": fake}):
            result = collect_plates_from_sources(tmp_path, state="WA")

        assert result == ["LOCAL1"]

    def test_non_matching_state_group_skipped(self, tmp_path):
        manifest = {
            "ca": {
                "directory": "ca",
                "files": [{"name": "ca.json", "kind": "plates", "source": "fake"}],
            },
        }
        _write_manifest(tmp_path, manifest)
        _write_data_file(tmp_path, "ca", "ca.json", "")

        fake = FakeSource(plates=["CA_PLATE"])
        with patch.dict(SOURCE_REGISTRY, {"fake": fake}):
            result = collect_plates_from_sources(tmp_path, state="WA")

        assert result == []


class TestExcludeNational:
    def test_skips_national_when_excluded(self, tmp_path):
        manifest = {
            "national": {
                "directory": "national",
                "files": [{"name": "n.xml", "kind": "plates", "source": "fake"}],
            },
            "wa": {
                "directory": "wa",
                "files": [{"name": "w.json", "kind": "plates", "source": "fake"}],
            },
        }
        _write_manifest(tmp_path, manifest)
        _write_data_file(tmp_path, "national", "n.xml", "")
        _write_data_file(tmp_path, "wa", "w.json", "")

        fake_national = FakeSource(plates=["NAT1"])
        fake_state = FakeSource(plates=["STATE1"])
        with patch.dict(SOURCE_REGISTRY, {"fake": fake_state}):
            result = collect_plates_from_sources(
                tmp_path, state="WA", include_national=False
            )

        assert result == ["STATE1"]


class TestSourceFilter:
    def test_only_named_sources_processed(self, tmp_path):
        manifest = {
            "national": {
                "directory": "national",
                "files": [
                    {"name": "a.xml", "kind": "plates", "source": "wanted"},
                    {"name": "b.xml", "kind": "plates", "source": "unwanted"},
                ],
            },
        }
        _write_manifest(tmp_path, manifest)
        _write_data_file(tmp_path, "national", "a.xml", "")
        _write_data_file(tmp_path, "national", "b.xml", "")

        wanted = FakeSource(plates=["YES1"])
        unwanted = FakeSource(plates=["NO1"])
        with patch.dict(SOURCE_REGISTRY, {"wanted": wanted, "unwanted": unwanted}):
            result = collect_plates_from_sources(tmp_path, sources=["wanted"])

        assert result == ["YES1"]


class TestNonPlateFilesSkipped:
    def test_departments_kind_skipped(self, tmp_path):
        manifest = {
            "wa": {
                "directory": "wa",
                "files": [
                    {"name": "departments.yaml", "kind": "departments"},
                    {"name": "plates.json", "kind": "plates", "source": "fake"},
                ],
            },
        }
        _write_manifest(tmp_path, manifest)
        _write_data_file(tmp_path, "wa", "departments.yaml", "")
        _write_data_file(tmp_path, "wa", "plates.json", "")

        fake = FakeSource(plates=["P1"])
        with patch.dict(SOURCE_REGISTRY, {"fake": fake}):
            result = collect_plates_from_sources(tmp_path)

        assert result == ["P1"]


class TestSchemaEntryIgnored:
    def test_dollar_schema_stripped(self, tmp_path):
        manifest = {
            "$schema": "./manifest.schema.json",
            "national": {
                "directory": "national",
                "files": [{"name": "d.xml", "kind": "plates", "source": "fake"}],
            },
        }
        _write_manifest(tmp_path, manifest)
        _write_data_file(tmp_path, "national", "d.xml", "")

        fake = FakeSource(plates=["S1"])
        with patch.dict(SOURCE_REGISTRY, {"fake": fake}):
            result = collect_plates_from_sources(tmp_path)

        assert result == ["S1"]


class TestDirectoryFallback:
    def test_defaults_to_group_key_when_no_directory(self, tmp_path):
        manifest = {
            "wa": {
                "files": [{"name": "p.json", "kind": "plates", "source": "fake"}],
            },
        }
        _write_manifest(tmp_path, manifest)
        _write_data_file(tmp_path, "wa", "p.json", "")

        fake = FakeSource(plates=["DIR1"])
        with patch.dict(SOURCE_REGISTRY, {"fake": fake}):
            result = collect_plates_from_sources(tmp_path)

        assert result == ["DIR1"]


class TestMissingFileWarning:
    def test_warns_and_skips_missing_file(self, tmp_path, capsys):
        manifest = {
            "national": {
                "directory": "national",
                "files": [{"name": "gone.xml", "kind": "plates", "source": "fake"}],
            },
        }
        _write_manifest(tmp_path, manifest)
        # Don't create the data file

        fake = FakeSource(plates=["NOPE"])
        with patch.dict(SOURCE_REGISTRY, {"fake": fake}):
            result = collect_plates_from_sources(tmp_path)

        assert result == []
        assert "file not found" in capsys.readouterr().out.lower()


class TestUnregisteredSourceWarning:
    def test_warns_and_skips_unknown_source(self, tmp_path, capsys):
        manifest = {
            "national": {
                "directory": "national",
                "files": [{"name": "d.xml", "kind": "plates", "source": "nope"}],
            },
        }
        _write_manifest(tmp_path, manifest)
        _write_data_file(tmp_path, "national", "d.xml", "")

        with patch.dict(SOURCE_REGISTRY, {}, clear=True):
            result = collect_plates_from_sources(tmp_path)

        assert result == []
        assert "no source registered" in capsys.readouterr().out.lower()


class TestUppercasePlates:
    def test_plates_uppercased(self, tmp_path):
        manifest = {
            "national": {
                "directory": "national",
                "files": [{"name": "d.xml", "kind": "plates", "source": "fake"}],
            },
        }
        _write_manifest(tmp_path, manifest)
        _write_data_file(tmp_path, "national", "d.xml", "")

        fake = FakeSource(plates=["abc123", "Xyz789"])
        with patch.dict(SOURCE_REGISTRY, {"fake": fake}):
            result = collect_plates_from_sources(tmp_path)

        assert result == ["ABC123", "XYZ789"]
