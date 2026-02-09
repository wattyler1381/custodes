"""Shared fixtures for custodes CLI tests."""

import argparse
from pathlib import Path

import pytest

from alpr_requests.config import Config
from alpr_requests.models import Pseudonym, Requester


@pytest.fixture()
def fake_requester() -> Requester:
    return Requester(
        name="Test User",
        street="123 Main St",
        city="Testville",
        state="WA",
        zip_code="98101",
        phone="555-123-4567",
        email="test@example.com",
    )


@pytest.fixture()
def fake_pseudonym() -> Pseudonym:
    return Pseudonym(
        name="William Morris",
        street="37 Kelmscott Road",
        city="Nowhere",
        state="ME",
        zip_code="04497",
        phone="555-555-5555",
        email="fake@email.com",
    )


@pytest.fixture()
def fake_config(fake_requester: Requester) -> Config:
    return Config(
        requester=fake_requester,
        start_date="January 01, 2024",
        end_date="December 31, 2024",
        fee_threshold="20",
        plates=["ABC1234", "XYZ5678"],
        departments=[],
    )


@pytest.fixture()
def config_yaml_path(tmp_path: Path, fake_config: Config) -> Path:
    path = tmp_path / "inputs.yaml"
    fake_config.to_yaml(path)
    return path


@pytest.fixture()
def init_args(tmp_path: Path) -> argparse.Namespace:
    return argparse.Namespace(
        config=str(tmp_path / "inputs.yaml"),
        anonymous=False,
        debug=False,
    )


@pytest.fixture()
def render_args(config_yaml_path: Path, tmp_path: Path) -> argparse.Namespace:
    return argparse.Namespace(
        config=str(config_yaml_path),
        template="templates/wa-pra.md.j2",
        outdir="requests",
        data_dir=str(tmp_path / "data"),
        department=None,
        departments=None,
        anonymous_request=False,
        anonymous=False,
        format="md",
        debug=False,
        no_deps=False,
    )


@pytest.fixture()
def populate_args(config_yaml_path: Path, tmp_path: Path) -> argparse.Namespace:
    return argparse.Namespace(
        config=str(config_yaml_path),
        data_dir=str(tmp_path / "data"),
        state="WA",
        sources=None,
        exclude_national_data=False,
        append=False,
        debug=False,
        dry_run=False,
        anonymous=False,
    )
