#!/usr/bin/env python3
"""
Render PRA public record ALPR request letters from a Jinja2 template and YAML config.

Usage:
    custodes                                        # renders all departments (backwards compat)
    custodes render --department "Bellingham"        # renders matching departments
    custodes render --departments departments.yaml
    custodes populate --state NY                     # auto-populate plates
    custodes populate --state CA --dry-run
"""

import argparse
import pyinputplus as pyip
import sys
from datetime import date
from pathlib import Path

from pysimplevalidate import ValidationException, validateUSState

from alpr_requests.config import Config, Defaults
from alpr_requests.converters import new_converter
from alpr_requests.renderer import Renderer
from alpr_requests.models import Requester

_DEFAULTS = Defaults()


def _add_render_args(parser: argparse.ArgumentParser) -> None:
    """Add render-specific arguments to a parser."""
    parser.add_argument("--config", default="inputs.yaml", help="YAML config file")
    parser.add_argument(
        "--template",
        type=str,
        required=False,
        help="Jinja2 template file",
    )
    parser.add_argument("--outdir", default="requests", help="Output directory")
    parser.add_argument(
        "--data-dir",
        default=str(_DEFAULTS.data_dir),
        help="Directory containing manifest.json (default: bundled)",
    )
    parser.add_argument(
        "--department",
        default=None,
        help="Filter: only render departments matching this string",
    )
    parser.add_argument(
        "--departments",
        default=None,
        help="Path to external departments YAML file (overrides config file)",
    )
    parser.add_argument(
        "--anonymous",
        action="store_true",
        help="[RECOMMENDED] Use a pseudonym and non-specific address in requests, even if your inputs file has real data.",
    )
    parser.add_argument(
        "--format",
        choices=["md", "pdf"],
        default="md",
        help="Output format (default: md)",
    )
    parser.add_argument(
        "--no-deps",
        action="store_true",
        help="Use libraries which do not require external dependencies (still requires Python libraries)",
    )
    parser.add_argument("--debug", action="store_true", help="Enable debug output")


def _add_populate_args(parser: argparse.ArgumentParser) -> None:
    """Add populate-specific arguments to a parser."""
    parser.add_argument(
        "--config",
        default="inputs.yaml",
        help="Which config file to update (default: inputs.yaml)",
    )
    parser.add_argument(
        "--data-dir",
        default=str(_DEFAULTS.data_dir),
        help="Directory containing manifest.json (default: bundled)",
    )
    parser.add_argument(
        "--state",
        default=None,
        help="Filter stopice results by state code (e.g. WA, OR)",
    )
    parser.add_argument(
        "--source",
        action="append",
        dest="sources",
        default=None,
        help="Only process named sources (repeatable)",
    )
    parser.add_argument(
        "--exclude-national-data",
        action="store_true",
        help="Skip national data sources; only use state-local data",
    )
    parser.add_argument(
        "--append",
        action="store_true",
        help="Merge with existing plates instead of replacing them",
    )
    parser.add_argument(
        "--anonymous",
        action="store_true",
        help="Not used in populate; will suppress identity prompts if no config file is found",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print plates without writing to config file",
    )
    parser.add_argument("--debug", action="store_true", help="Enable debug output")


def _interactive_config(anonymous: bool = False) -> Config:
    """Guided input, if the user has not provided a existing config file."""
    requester = None
    print("No config file found; please provide configuration details.\n")
    if anonymous:
        from alpr_requests.pseudonyms import random_identity

        print("Using anonymous mode, the following random pseudonym will be used:")
        requester = random_identity()
        print(
            f"  Name: {requester.name}\n  Address: United States of America\n  Phone: {requester.phone}\n  Email: {requester.email}\n"
        )
        print(
            "\nWe also need a phone number or an email, so you can hear back about your records request. Feel free to provide both, or just press Enter to skip one.\n"
        )
        phone = pyip.inputStr(
            "Phone number (or leave blank to use fake phone): ", blank=True
        )
        email = pyip.inputStr(
            "Email address (or leave blank to use fake email): ", blank=True
        )
        if phone:
            requester.phone = phone
        if email:
            requester.email = email
    else:
        print(
            "Let's start with your personal information (or restart with '--anonymous' to automatically assign a pseudonym).\n"
        )
        requester = Requester(
            name=pyip.inputStr("Full Name: "),
            street=pyip.inputStr("Street Address (e.g. 123 Main St): "),
            city=pyip.inputStr("City: "),
            state=pyip.inputUSState("State (e.g. KS): "),
            zip_code=pyip.inputZip("ZIP Code: "),
        )
        print(
            "\nWe also need a phone number or an email, so you can hear back about your records request. Feel free to provide both, or just press Enter to skip one.\n"
        )
        contact_valid = False
        while not contact_valid:
            requester.phone = pyip.inputStr(
                "Phone Number (or leave blank to skip): ", blank=True
            )
            requester.email = pyip.inputStr(
                "Email Address (or leave blank to skip): ", blank=True
            )
            if not requester.phone and not requester.email:
                print(
                    "\nYou must provide at least a phone number or an email address.\n"
                )
                continue
            print("\nHere's what you entered, let's just double-check.\n")
            print(f"  Phone: {requester.phone or '(none)'}")
            print(f"  Email: {requester.email or '(none)'}\n")
            contact_valid = (
                pyip.inputYesNo(
                    "Remember, if these aren't valid, the records you request will be lost. Do they look right? (y/n): "
                )
                == "yes"
            )

    print(
        "\nOkay, just a few more pieces of information. Let's start with some dates - use the format '2025-02-01'.\n"
    )
    formats = ("%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%y/%m/%d", "%Y-%m-%d", "%x")
    start_date = pyip.inputDate(
        "When requesting records, what's the earliest date you'd like records from? (default 2025-02-01) ",
        blank=True,
        formats=formats,
    ) or date(2025, 2, 1)
    end_date = (
        pyip.inputDate(
            "If you'd like to specify an end date for the request, you can do that now, or leave this blank to use the current date: ",
            blank=True,
            formats=formats,
        )
        or date.today()
    )
    fee_limit = pyip.inputFloat(
        "\nMost public records acts allow departments to charge 'reasonable' fees for producing records. What's the maximum amount (in USD) you'd like to authorize for any single request? $20 is a good starting point for small requests, though offer more if you're willing and able. (e.g. 0 for no fees, 20 for up to $20) ",
        strip="$",
        min=0,
    )
    print(
        f"\nGotcha. ${fee_limit:.2f} maximum fee, records from {start_date.strftime('%Y-%m-%d')} to {(end_date.strftime('%Y-%m-%d') if end_date else 'present')}. Be aware that the records requests we're generating instruct departments to contact you if fees exceed that amount.\n"
    )

    config = Config(
        requester=requester,
        start_date=start_date.strftime("%B %d, %Y"),
        end_date=end_date.strftime("%B %d, %Y")
        if end_date
        else date.today().strftime("%B %d, %Y"),
        fee_threshold=str(fee_limit),
        plates=[],
        departments=[],
    )
    return config


def _load_or_init_config(
    config_path: Path, anonymous: bool = False, debug: bool = False
) -> Config:
    """Load an existing config or interactively create one."""
    if config_path.exists():
        return Config.from_yaml(config_path, debug=debug)
    config = _interactive_config(anonymous=anonymous)
    config.to_yaml(config_path)
    print(f"Config saved to {config_path}\n")
    return config


def _resolve_template(state: str, defaults: Defaults) -> str:
    """Infer a template path from the requester's state.

    Tries to normalize *state* to a US two-letter abbreviation via
    ``pysimplevalidate.validateUSState``.  If that fails (e.g. "Sealand"),
    the raw value is used as-is for the filename lookup.

    When no exact template is found, any templates whose filename starts with
    the same first letter are offered as interactive choices.  If there are no
    first-letter matches either, a descriptive error is raised.
    """
    try:
        normalized = validateUSState(state, excMsg=state)
    except ValidationException as e:
        normalized = str(e)

    suffix = defaults.template_suffix
    templates_dir = defaults.templates_dir

    # Exact match
    template_path = templates_dir / f"{normalized.lower()}{suffix}"
    if template_path.exists():
        return str(template_path)

    # First-letter matches
    prefix = normalized[0].lower() if normalized else ""
    if prefix:
        candidates = sorted(templates_dir.glob(f"{prefix}*{suffix}"))
        if candidates:
            print(
                f"\nNo template found for state '{state}' "
                f"(looked for {template_path.name})."
            )
            print("\nMaybe one of these is what you wanted?:\n")
            for i, c in enumerate(candidates, 1):
                print(f"  {i}. {c.name}")
            choice = pyip.inputInt(
                f"\nChoose a template (1-{len(candidates)}), or 0 to cancel: ",
                min=0,
                max=len(candidates),
            )
            if choice == 0:
                raise SystemExit("Cancelled.")
            return str(candidates[choice - 1])

    # Nothing matched
    available = sorted(templates_dir.glob(f"*{suffix}"))
    if available:
        print(
            f"No template found for state '{state}' (looked for "
            f"{template_path.name}) and no templates starting with "
            f"'{prefix.upper()}'.\n"
            f"Available templates in {templates_dir}:"
        )
        [print(f"  - {c.name}") for c in available]
        print("\nUse --template to specify a path directly.")
        raise FileNotFoundError(
            f"No template file for state '{state}' found in {templates_dir}."
        )
    print(
        f"No template files (*{suffix}) found in {templates_dir}.\n"
        f"Use --template to specify a path directly."
    )
    raise FileNotFoundError(f"No template files found in {templates_dir}.")


def _add_init_args(parser: argparse.ArgumentParser) -> None:
    """Add init-specific arguments to a parser."""
    parser.add_argument(
        "--config",
        default="inputs.yaml",
        help="YAML config file to create (default: inputs.yaml)",
    )
    parser.add_argument(
        "--anonymous",
        action="store_true",
        help="Use a pseudonym instead of real personal information in the config.",
    )
    parser.add_argument("--debug", action="store_true", help="Enable debug output")


def _run_init(args: argparse.Namespace) -> None:
    """Execute the init subcommand."""
    config_path = Path(args.config)
    if config_path.exists():
        overwrite = pyip.inputYesNo(
            f"Config file '{config_path}' already exists. Overwrite? (y/n): "
        )
        if overwrite == "no":
            print("Aborted.")
            return
        config = _interactive_config(anonymous=args.anonymous)
        config.to_yaml(config_path)
        print(f"Config saved to {config_path}\n")
    else:
        _load_or_init_config(config_path, anonymous=args.anonymous, debug=args.debug)


def _run_render(args: argparse.Namespace) -> None:
    """Execute the render subcommand."""
    defaults = Defaults()
    config_path = Path(args.config)
    config = _load_or_init_config(
        config_path, anonymous=args.anonymous, debug=args.debug
    )

    if args.anonymous:
        config.requester.anonymous = True
    if args.departments:
        config.load_departments(path=Path(args.departments))

    template_path = args.template
    if not template_path:
        state = pyip.inputStr(
            "You didn't specify a template path, enter one here (like 'CA' or 'NY'), or leave this blank and we'll try to guess based on your config: ",
            blank=True,
        )
        if not state:
            state = config.requester.state
            print(
                f"\nOkay, we'll try to figure it out from your config. Looking at {config_path}, that seems to be {state}. Let's try that.\n"
            )
        try:
            template_path = _resolve_template(state, defaults)
        except FileNotFoundError as e:
            raise SystemExit(e)

    converter = None
    if args.no_deps and args.format == "pdf":
        converter = new_converter("markdown_pdf")
    elif args.format == "pdf":
        converter = new_converter()

    renderer = Renderer(
        config=config,
        template_path=template_path,
        data_dir=args.data_dir,
        outdir=args.outdir,
        output_format=args.format,
        converter=converter,
    )
    try:
        renderer.render_all(department_filter=args.department or "")
    except Exception as e:
        raise RuntimeError(f"Error during rendering: {e}") from e


def _run_populate(args: argparse.Namespace) -> None:
    """Execute the populate subcommand."""
    from alpr_requests.plate_populator import collect_plates_from_sources

    data_dir = Path(args.data_dir)
    config_path = Path(args.config)

    plates = collect_plates_from_sources(
        data_dir,
        state=args.state,
        sources=args.sources,
        include_national=not args.exclude_national_data,
    )

    if not plates:
        print("No plates found from data sources.")
        return

    if args.dry_run:
        print(f"Found {len(plates)} plates (dry run, not writing):\n")
        for p in plates:
            print(f"  {p}")
        return

    config = _load_or_init_config(
        config_path, anonymous=args.anonymous, debug=args.debug
    )
    total, added = config.set_plates(plates, merge=args.append)
    config.to_yaml(config_path)

    action = "Merged" if args.append else "Replaced"
    print(
        f"{action} plates in {config_path}: {total} total",
        f", {added} newly added" if args.append else "",
    )


def main():
    parser = argparse.ArgumentParser(
        description="Batch-render ALPR public record request letters"
    )
    subparsers = parser.add_subparsers(dest="command")

    # --- render subcommand ---
    render_parser = subparsers.add_parser(
        "render",
        help="Render PRA request letters",
    )
    _add_render_args(render_parser)

    # --- populate subcommand ---
    populate_parser = subparsers.add_parser(
        "populate",
        help="Auto-populate plates from data sources into inputs.yaml",
    )
    _add_populate_args(populate_parser)

    # --- init subcommand ---
    init_parser = subparsers.add_parser(
        "init",
        help="Interactively create a config file",
    )
    _add_init_args(init_parser)

    # If no subcommand is given, default to render for backwards compatibility.
    # We detect this by checking if the first arg looks like an old-style flag.
    if len(sys.argv) > 1 and sys.argv[1] not in (
        "render",
        "populate",
        "init",
        "-h",
        "--help",
    ):
        # Insert "render" as the subcommand so old-style invocations still work
        sys.argv.insert(1, "render")
    elif len(sys.argv) == 1:
        # Bare "custodes" with no args — treat as render
        sys.argv.insert(1, "render")

    args = parser.parse_args()

    if args.command == "render":
        _run_render(args)
    elif args.command == "populate":
        _run_populate(args)
    elif args.command == "init":
        _run_init(args)
    else:
        parser.print_help()
