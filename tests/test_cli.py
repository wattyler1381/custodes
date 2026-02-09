"""Tests for alpr_requests.cli module."""

import argparse
import sys
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch


from alpr_requests.cli import (
    _interactive_config,
    _load_or_init_config,
    _run_init,
    _run_populate,
    _run_render,
    main,
)
from alpr_requests.config import Config


# ── helpers ──────────────────────────────────────────────────────────────


def _make_pyip_mock(side_effects: dict) -> MagicMock:
    """Build a mock for pyinputplus with pre-programmed return values.

    *side_effects* maps method names to either a single return value or a
    list of return values (consumed in order via ``side_effect``).
    """
    mock = MagicMock()
    for method, values in side_effects.items():
        attr = getattr(mock, method)
        if isinstance(values, list):
            attr.side_effect = values
        else:
            attr.return_value = values
    return mock


# ── _interactive_config ──────────────────────────────────────────────────


class TestInteractiveConfigNormalMode:
    def test_returns_config_with_prompted_values(self):
        pyip = _make_pyip_mock(
            {
                "inputStr": [
                    "Jane Doe",
                    "100 Oak Ave",
                    "Seattle",
                    "555-0000",
                    "jane@example.com",
                ],
                "inputUSState": "WA",
                "inputZip": "98101",
                "inputYesNo": "yes",
                "inputDate": [date(2024, 1, 1), None],
                "inputFloat": 20.0,
            }
        )
        with patch("alpr_requests.cli.pyip", pyip):
            cfg = _interactive_config(anonymous=False)

        assert isinstance(cfg, Config)
        assert cfg.requester.name == "Jane Doe"
        assert cfg.requester.street == "100 Oak Ave"
        assert cfg.requester.city == "Seattle"
        assert cfg.requester.state == "WA"
        assert cfg.requester.zip_code == "98101"
        assert cfg.requester.phone == "555-0000"
        assert cfg.requester.email == "jane@example.com"
        assert cfg.fee_threshold == "20.0"


class TestInteractiveConfigContactRetry:
    def test_blank_phone_and_email_rejected_then_accepted(self):
        pyip = _make_pyip_mock(
            {
                "inputStr": [
                    "Jane Doe",
                    "100 Oak Ave",
                    "Seattle",
                    # first contact attempt — both blank
                    "",
                    "",
                    # second contact attempt — valid
                    "555-1111",
                    "j@example.com",
                ],
                "inputUSState": "WA",
                "inputZip": "98101",
                "inputYesNo": "yes",
                "inputDate": [date(2024, 1, 1), None],
                "inputFloat": 20.0,
            }
        )
        with patch("alpr_requests.cli.pyip", pyip):
            cfg = _interactive_config(anonymous=False)

        assert cfg.requester.phone == "555-1111"
        assert cfg.requester.email == "j@example.com"


class TestInteractiveConfigAnonymousNoOverride:
    def test_pseudonym_values_kept_when_user_declines(self, fake_pseudonym):
        pyip = _make_pyip_mock(
            {
                "inputStr": ["", ""],  # blank phone and email to keep pseudonym values
                "inputDate": [date(2024, 1, 1), None],
                "inputFloat": 0.0,
            }
        )
        with (
            patch("alpr_requests.cli.pyip", pyip),
            patch(
                "alpr_requests.pseudonyms.random_identity", return_value=fake_pseudonym
            ),
        ):
            cfg = _interactive_config(anonymous=True)

        assert cfg.requester.name == "William Morris"
        assert cfg.requester.phone == "555-555-5555"
        assert cfg.requester.email == "fake@email.com"


class TestInteractiveConfigAnonymousWithOverride:
    def test_user_overrides_both_phone_and_email(self, fake_pseudonym):
        pyip = _make_pyip_mock(
            {
                "inputYesNo": "yes",
                "inputStr": ["555-9999", "anon@example.com"],
                "inputDate": [date(2024, 1, 1), None],
                "inputFloat": 10.0,
            }
        )
        with (
            patch("alpr_requests.cli.pyip", pyip),
            patch(
                "alpr_requests.pseudonyms.random_identity", return_value=fake_pseudonym
            ),
        ):
            cfg = _interactive_config(anonymous=True)

        assert cfg.requester.phone == "555-9999"
        assert cfg.requester.email == "anon@example.com"


class TestInteractiveConfigAnonymousPartialOverride:
    def test_user_overrides_only_email(self, fake_pseudonym):
        pyip = _make_pyip_mock(
            {
                "inputYesNo": "yes",
                "inputStr": ["", "real@email.com"],  # blank phone, real email
                "inputDate": [date(2024, 1, 1), None],
                "inputFloat": 5.0,
            }
        )
        with (
            patch("alpr_requests.cli.pyip", pyip),
            patch(
                "alpr_requests.pseudonyms.random_identity", return_value=fake_pseudonym
            ),
        ):
            cfg = _interactive_config(anonymous=True)

        assert cfg.requester.phone == "555-555-5555"  # kept from pseudonym
        assert cfg.requester.email == "real@email.com"


# ── _load_or_init_config ─────────────────────────────────────────────────


class TestLoadOrInitExistingFile:
    def test_loads_from_yaml_when_file_exists(self, config_yaml_path, fake_config):
        cfg = _load_or_init_config(config_yaml_path)
        assert cfg.requester.name == fake_config.requester.name
        assert cfg.start_date == fake_config.start_date


class TestLoadOrInitCreatesConfig:
    def test_calls_interactive_and_writes_file(self, tmp_path, fake_config):
        path = tmp_path / "new_config.yaml"
        with patch(
            "alpr_requests.cli._interactive_config", return_value=fake_config
        ) as mock_ic:
            cfg = _load_or_init_config(path)

        mock_ic.assert_called_once_with(anonymous=False)
        assert path.exists()
        assert cfg.requester.name == fake_config.requester.name


class TestLoadOrInitAnonymousForwarded:
    def test_anonymous_passed_through(self, tmp_path, fake_config):
        path = tmp_path / "anon_config.yaml"
        with patch(
            "alpr_requests.cli._interactive_config", return_value=fake_config
        ) as mock_ic:
            _load_or_init_config(path, anonymous=True)

        mock_ic.assert_called_once_with(anonymous=True)


class TestLoadOrInitPrintsSaveMessage:
    def test_prints_saved_message(self, tmp_path, fake_config, capsys):
        path = tmp_path / "saved_config.yaml"
        with patch("alpr_requests.cli._interactive_config", return_value=fake_config):
            _load_or_init_config(path)

        captured = capsys.readouterr()
        assert f"Config saved to {path}" in captured.out


# ── _run_init ────────────────────────────────────────────────────────────


class TestRunInitNoExistingConfig:
    def test_delegates_to_load_or_init(self, init_args):
        with patch("alpr_requests.cli._load_or_init_config") as mock_load:
            _run_init(init_args)

        mock_load.assert_called_once_with(
            Path(init_args.config), anonymous=init_args.anonymous, debug=init_args.debug
        )


class TestRunInitOverwriteYes:
    def test_overwrites_when_user_confirms(self, tmp_path, fake_config):
        path = tmp_path / "inputs.yaml"
        fake_config.to_yaml(path)
        args = argparse.Namespace(config=str(path), anonymous=False, debug=False)

        pyip = _make_pyip_mock({"inputYesNo": "yes"})
        with (
            patch("alpr_requests.cli.pyip", pyip),
            patch(
                "alpr_requests.cli._interactive_config", return_value=fake_config
            ) as mock_ic,
        ):
            _run_init(args)

        mock_ic.assert_called_once_with(anonymous=False)


class TestRunInitOverwriteNo:
    def test_aborts_when_user_declines(self, tmp_path, fake_config, capsys):
        path = tmp_path / "inputs.yaml"
        fake_config.to_yaml(path)
        args = argparse.Namespace(config=str(path), anonymous=False, debug=False)

        pyip = _make_pyip_mock({"inputYesNo": "no"})
        with (
            patch("alpr_requests.cli.pyip", pyip),
            patch("alpr_requests.cli._interactive_config") as mock_ic,
        ):
            _run_init(args)

        mock_ic.assert_not_called()
        captured = capsys.readouterr()
        assert "Aborted." in captured.out


class TestRunInitAnonymousForwarded:
    def test_anonymous_flag_forwarded(self, tmp_path):
        path = tmp_path / "inputs.yaml"
        args = argparse.Namespace(config=str(path), anonymous=True, debug=False)

        with patch("alpr_requests.cli._load_or_init_config") as mock_load:
            _run_init(args)

        mock_load.assert_called_once_with(path, anonymous=True, debug=False)


# ── _run_render ──────────────────────────────────────────────────────────


class TestRunRenderLoadsExistingConfig:
    def test_calls_load_or_init(self, render_args, fake_config):
        with (
            patch(
                "alpr_requests.cli._load_or_init_config", return_value=fake_config
            ) as mock_load,
            patch(
                "alpr_requests.cli._resolve_template",
                return_value="templates/wa-pra.md.j2",
            ),
            patch("alpr_requests.cli.Renderer") as MockRenderer,
        ):
            MockRenderer.return_value.render_all = MagicMock()
            _run_render(render_args)

        mock_load.assert_called_once()


class TestRunRenderPromptsWhenNoConfig:
    def test_nonexistent_config_still_calls_load_or_init(self, tmp_path, fake_config):
        args = argparse.Namespace(
            config=str(tmp_path / "missing.yaml"),
            template="templates/wa-pra.md.j2",
            outdir="requests",
            data_dir=str(tmp_path / "data"),
            department=None,
            departments=None,
            anonymous=False,
            debug=False,
            format="md",
            no_deps=False,
        )
        with (
            patch(
                "alpr_requests.cli._load_or_init_config", return_value=fake_config
            ) as mock_load,
            patch(
                "alpr_requests.cli._resolve_template",
                return_value="templates/wa-pra.md.j2",
            ),
            patch("alpr_requests.cli.Renderer") as MockRenderer,
        ):
            MockRenderer.return_value.render_all = MagicMock()
            _run_render(args)

        mock_load.assert_called_once()


class TestRunRenderSetsAnonymousFlag:
    def test_anonymous_true_set_on_config(self, tmp_path, fake_config):
        args = argparse.Namespace(
            config="inputs.yaml",
            template="templates/wa-pra.md.j2",
            outdir="requests",
            data_dir=str(tmp_path / "data"),
            department=None,
            departments=None,
            anonymous=True,
            debug=False,
            format="md",
            no_deps=False,
        )
        with (
            patch("alpr_requests.cli._load_or_init_config", return_value=fake_config),
            patch(
                "alpr_requests.cli._resolve_template",
                return_value="templates/wa-pra.md.j2",
            ),
            patch("alpr_requests.cli.Renderer") as MockRenderer,
        ):
            MockRenderer.return_value.render_all = MagicMock()
            _run_render(args)

        assert fake_config.requester.anonymous is True


class TestRunRenderLoadsExternalDepartments:
    def test_loads_departments_when_specified(self, tmp_path, fake_config):
        dept_file = tmp_path / "depts.yaml"
        dept_file.write_text(
            '- name: "Test PD"\n  street: "1 Main"\n  city: "X"\n  state: "WA"\n  zip_code: "98101"\n'
        )
        args = argparse.Namespace(
            config="inputs.yaml",
            template="templates/wa-pra.md.j2",
            outdir="requests",
            data_dir=str(tmp_path / "data"),
            department=None,
            departments=str(dept_file),
            anonymous=False,
            debug=False,
            format="md",
            no_deps=False,
        )
        with (
            patch("alpr_requests.cli._load_or_init_config", return_value=fake_config),
            patch(
                "alpr_requests.cli._resolve_template",
                return_value="templates/wa-pra.md.j2",
            ),
            patch("alpr_requests.cli.Renderer") as MockRenderer,
        ):
            MockRenderer.return_value.render_all = MagicMock()
            _run_render(args)

        assert len(fake_config.departments) == 1
        assert fake_config.departments[0]["name"] == "Test PD"


# ── _run_populate ────────────────────────────────────────────────────────


class TestRunPopulateNoPlates:
    def test_early_return_when_no_plates(self, populate_args, capsys):
        with patch(
            "alpr_requests.plate_populator.collect_plates_from_sources", return_value=[]
        ):
            _run_populate(populate_args)

        captured = capsys.readouterr()
        assert "No plates found" in captured.out


class TestRunPopulateDryRun:
    def test_prints_plates_without_writing(self, populate_args, capsys):
        populate_args.dry_run = True
        plates = ["ABC1234", "XYZ5678"]
        with (
            patch(
                "alpr_requests.plate_populator.collect_plates_from_sources",
                return_value=plates,
            ),
            patch("alpr_requests.cli._load_or_init_config") as mock_load,
        ):
            _run_populate(populate_args)

        mock_load.assert_not_called()
        captured = capsys.readouterr()
        assert "ABC1234" in captured.out
        assert "dry run" in captured.out


class TestRunPopulateWritesPlates:
    def test_normal_flow_writes_config(self, populate_args, fake_config):
        plates = ["NEW1111", "NEW2222"]
        with (
            patch(
                "alpr_requests.plate_populator.collect_plates_from_sources",
                return_value=plates,
            ),
            patch("alpr_requests.cli._load_or_init_config", return_value=fake_config),
        ):
            _run_populate(populate_args)

        config_path = Path(populate_args.config)
        assert config_path.exists()
        content = config_path.read_text()
        assert "NEW1111" in content
        assert "NEW2222" in content


class TestRunPopulateMergeMode:
    def test_append_flag_merges_plates(self, populate_args, fake_config):
        populate_args.append = True
        new_plates = ["NEW3333"]
        with (
            patch(
                "alpr_requests.plate_populator.collect_plates_from_sources",
                return_value=new_plates,
            ),
            patch("alpr_requests.cli._load_or_init_config", return_value=fake_config),
        ):
            _run_populate(populate_args)

        # Original plates plus new one should all be present
        assert "NEW3333" in fake_config.plates
        assert "ABC1234" in fake_config.plates
        assert "XYZ5678" in fake_config.plates


class TestRunPopulatePromptsWhenNoConfig:
    def test_missing_config_triggers_load_or_init(self, tmp_path, fake_config):
        args = argparse.Namespace(
            config=str(tmp_path / "missing.yaml"),
            data_dir=str(tmp_path / "data"),
            state="WA",
            sources=None,
            exclude_national_data=False,
            append=False,
            debug=False,
            dry_run=False,
            anonymous=False,
        )
        plates = ["PLATE1"]
        with (
            patch(
                "alpr_requests.plate_populator.collect_plates_from_sources",
                return_value=plates,
            ),
            patch(
                "alpr_requests.cli._load_or_init_config", return_value=fake_config
            ) as mock_load,
        ):
            _run_populate(args)

        mock_load.assert_called_once()


# ── main() dispatch ──────────────────────────────────────────────────────


class TestMainDispatchesRender:
    def test_render_subcommand(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["custodes", "render", "--config", "x.yaml"])
        with patch("alpr_requests.cli._run_render") as mock_render:
            main()
        mock_render.assert_called_once()


class TestMainDispatchesPopulate:
    def test_populate_subcommand(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["custodes", "populate", "--config", "x.yaml"])
        with patch("alpr_requests.cli._run_populate") as mock_populate:
            main()
        mock_populate.assert_called_once()


class TestMainDispatchesInit:
    def test_init_subcommand(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["custodes", "init"])
        with patch("alpr_requests.cli._run_init") as mock_init:
            main()
        mock_init.assert_called_once()


class TestMainBareDefaultsToRender:
    def test_bare_invocation_defaults_to_render(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["custodes"])
        with patch("alpr_requests.cli._run_render") as mock_render:
            main()
        mock_render.assert_called_once()


class TestMainOldFlagsDefaultToRender:
    def test_old_flags_insert_render(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["custodes", "--config", "x.yaml"])
        with patch("alpr_requests.cli._run_render") as mock_render:
            main()
        mock_render.assert_called_once()
