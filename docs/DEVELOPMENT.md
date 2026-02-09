# Development

*Special note on GovQA URLs:* GovQA will always attempt to inject a session ID
into the URL. To preserve your privacy, be sure to remove this before adding to a
departments.yaml file. Look for the text `(S(<string>))` and remove the string from
the inner parentheses, which will prompt GovQA to generate a fresh session ID upon
page load. This holds for `govqa` and `mycusthelp` domains.

## Project structure

```
docs/                      # documents regarding development, contributing, and
                           # tips on sending requests and handling responses
src/alpr_requests/
  cli.py                   # argparse CLI (init / render / populate subcommands)
  config.py                # config and Defaults dataclasses, YAML serialization
  renderer.py              # jinja2 template rendering engine
  converters.py            # PDF conversion (abstract factory, two backends)
  models.py                # department, Requester, and Pseudonym data classes
  pseudonyms.py            # hardcoded pseudonym identities for anonymous mode
  utils.py                 # slugify helper
  address_parser.py        # multi-strategy US address state extraction
  plate_populator.py       # auto-populate plates from manifest data sources
  data_parsers/
    cleanup.py             # XML pseudo-tag cleanup for malformed records
    <...>.py               # parsers; one parser per data source
  templates/
    input.yaml.j2          # config file template
    <...>.md.j2            # state-specific public records request template,
                           # filename formatted as two-letter state abbreviation
                           # followed by abbreviation of the state's public
                           # record legislation, e.g. 'pra' for 'public records act'.
  data/
    manifest.json          # registry of data files and their parser sources
    manifest.json.schema   # schema for the manifest file
    national/              # national-level data sources
      <...>                # one file per data source
    <state...>/            # per-state directories
      departments.yaml     # department list for the state, used to generate requests
      <...>                # additional state-level license plate data
tests/                     # pytest tests
tools/                     # additional tools which may be useful for future development
                           # and updating data, e.g. validating bulk-gathered police
                           # department addresses, or normalizing StopICE addresses
```

## Setup

```bash
uv sync --group dev
```

## Versioning and releases

Versions are derived from git tags via **setuptools-scm** and released
automatically via **python-semantic-release**. See `pyproject.toml` for
details on accepted tags. For breaking changes, at least one paragrpah
in the commit body must begin with "BREAKING CHANGE:".

### Semantic Release Details

1. Push commits to `main` using [Conventional Commits](https://www.conventionalcommits.org/) format.
2. The `release.yml` GitHub Action runs `semantic-release`, which inspects
   commit messages since the last tag and determines the next version:
   - `fix:` commits bump the **patch** version (0.1.0 -> 0.1.1)
   - `feat:` commits bump the **minor** version (0.1.1 -> 0.2.0)
   - A `BREAKING CHANGE:` footer bumps the **major** version (0.2.0 -> 1.0.0),
     but only once `major_on_zero` is enabled (currently off, so breaking
     changes bump minor while < 1.0)
3. If a version bump is warranted, semantic-release creates the git tag and a
   GitHub release.
4. setuptools-scm reads that tag at build time to set the package version.

### Commit message format

```
<type>(<optional scope>): <description>

<optional body>

<optional footer>
```

Examples:

```
feat: add OR PRA template
fix: handle missing department zip code gracefully
docs: update README examples for new CLI defaults
chore: remove unused import in renderer
feat(parsers): add San Francisco ICE data parser

BREAKING CHANGE: rename --anonymous-request to --anonymous
```

### Bootstrapping the first release

Before any tags exist, setuptools-scm produces dev versions like `0.1.dev1`.
To create the initial release, tag the commit manually:

```bash
git tag v0.1.0
git push origin v0.1.0
```

After that, semantic-release handles all subsequent tagging.

## Architecture

### CLI (`cli.py`)

Uses argparse with subparsers. Three subcommands:

- **init** — interactively creates a config file; warns and asks before overwriting an existing one
- **render** — loads config + template, renders letters for each department
- **populate** — reads data sources via manifest, writes plates into config

Both `render` and `populate` call `_load_or_init_config()`, which transparently
falls back to interactive setup (via `_interactive_config()`) when the config
file doesn't exist. `init` provides an explicit entry point for the same flow.

Bare `custodes` (no subcommand) and `custodes --<flag> ...` both default to `render` for convenience. This is handled by inspecting `sys.argv` before parsing.

### Config (`config.py`)

`Defaults` holds template and data discovery settings (`templates_dir`, `data_dir`, `template_suffix`). By default these point to the bundled directories inside the installed package (resolved via `Path(__file__).parent`), so the tool works immediately after `pip install`. They can be overridden via the `CUSTODES_TEMPLATES_DIR` and `CUSTODES_TEMPLATE_SUFFIX` environment variables, or with the `--data-dir` / `--template` CLI flags.

`Config` is a dataclass holding `requester`, `start_date`, `end_date`, `fee_threshold`, `plates`, and `departments`. Key methods:

- `from_yaml(path)` / `to_yaml(path)` — YAML round-trip
- `load_departments(path)` — override departments from an external YAML file
- `set_plates(plates, merge=False)` — replace or merge plates; returns `(total, added)`

### Renderer (`renderer.py`)

`Renderer` receives a pre-loaded `Config`, compiles a Jinja2 template, and renders one letter per department. PDF conversion is delegated to a `Converter` instance.

Key flow:
1. `__init__()` — stores config, calls `_load_template()` to compile the Jinja2 template
2. `render_all()` — iterates departments, calls `render_one()` for each, writes output files
3. `convert_to_pdf()` — if PDF format requested, converts via converter

### Address parser (`address_parser.py`)

Extracts a US state code from free-form address text using three strategies tried in order of confidence:

1. **Zip code lookup** — extracts a 5-digit zip via regex (preferring the rightmost match to avoid street numbers), maps the 3-digit prefix to a state via a bundled USPS range table.
2. **`usaddress` CRF parsing** — probabilistic ML parser (conditional random fields) trained on US address data. Extracts tagged components including `StateName` and normalizes to a two-letter code. Handles "Washington" vs "D.C." disambiguation.
3. **Pattern fallback** — simple regex for `, CA` / `, California` style suffixes with negative lookahead for street suffixes.

All 50 states + DC are supported automatically — no per-state configuration is needed.

Public API:

- `extract_state(text)` — returns a two-letter state code or `None`
- `matches_state(text, state)` — returns `True` if the text appears to be an address in the given state
- `get_available_states()` — returns sorted list of all 51 state codes (50 states + DC)

### Plate populator (`plate_populator.py`)

Built around the `DataSource` abstract base class:

```python
class DataSource(ABC):
    source_name: str                                    # matches manifest "source" field

    def parse(self, file_path: Path) -> list[str]: ...          # all plates
    def parse_filtered(self, file_path: Path, state: str) -> list[str]: ...  # state-filtered
```

Concrete subclasses (`StopiceSource`, `PdxIcePlatesSource`) are registered via the `@register_source` class decorator, which instantiates the class and adds it to `SOURCE_REGISTRY`.

**Manifest scoping.** Groups in `manifest.json` are either national (`"national"` key) or state-local (key is a lowercase state code, e.g. `"or"`). `collect_plates_from_sources()` uses this distinction when `--state` is given:

- **State-local groups** whose key matches the requested state are parsed in full via `parse()`.
- **National groups** are parsed with `parse_filtered()` so only plates matching the state are returned.
- State-local groups that don't match the requested state are skipped.
- If `include_national=False`, national groups are skipped entirely.

Plate updates go through `Config.set_plates()` followed by `Config.to_yaml()`.

### Data parsers

Because abstraction occurs within the populator, parsers are flexible enough to handle arbitrary data sources. A new data parser should generally be implemented for each data source, though if two data sources implement compatible schemas, this may not be necessary.

### Converters (`converters.py`)

Abstract `Converter` base class with a registry pattern. Two implementations:

- `Md2PdfConverter` — uses `md2pdf` (WeasyPrint-based, requires system dependencies)
- `MarkdownPdfConverter` — uses `markdown-pdf` (pure Python)

`new_converter(override_type=None)` instantiates the appropriate backend.

## Adding a new data source

1. Place the data file under `src/alpr_requests/data/<region>/` (use a lowercase
   state code for state-local data, or `national/` for national data).
2. Add a manifest group (or file entry in an existing group) to
   `src/alpr_requests/data/manifest.json`:
   ```json
   {
     "ca": {
       "directory": "ca",
       "files": [
         {
           "name": "filename.ext",
           "format": "json",
           "source": "my_source"
         }
       ]
     }
   }
   ```
   The group key determines scoping: `"national"` for national data, otherwise a
   lowercase state code.
3. Subclass `DataSource` in `plate_populator.py` and decorate with `@register_source`:
   ```python
   @register_source
   class MySource(DataSource):
       source_name = "my_source"   # matches manifest "source" field

       def parse(self, file_path: Path) -> list[str]:
           # return all plates
           ...

       def parse_filtered(self, file_path: Path, state: str) -> list[str]:
           # return plates matching the given state
           ...
   ```

The `populate` command will automatically discover and use it.

## State filtering

The address parser supports all US states automatically. No per-state configuration is required — pass any two-letter state code to `--state` and the multi-strategy parser handles the rest.

For higher accuracy on messy StopICE addresses, consider pre-normalizing the data with `tools/normalize_stopice.py` (currently a stub; see its docstring for the intended Census Geocoder workflow).

## Adding a new department list

Create a YAML file (e.g. `src/alpr_requests/data/or/departments.yaml`) containing a list of department dicts:

```yaml
- name: "Portland Police Bureau"
  street: "1111 SW 2nd Avenue"
  city: "Portland"
  state: "OR"
  zip_code: "97204"
```

Pass it at render time with `--departments departments.yaml`. The bundled
`data/wa/departments.yaml` is discovered automatically via the manifest.

## Testing

### Running tests

```bash
uv sync --group dev
uv run pytest tests/ -v
```

### Test structure

```
tests/
  __init__.py
  conftest.py              # shared fixtures
  test_cli.py              # CLI unit tests (27 tests)
  test_address_parser.py   # address parser unit tests (64 tests)
  test_plate_populator.py  # plate populator unit tests (19 tests)
```

### Fixtures (`conftest.py`)

| Fixture | Description |
|---------|-------------|
| `fake_requester` | Deterministic `Requester` with known field values |
| `fake_pseudonym` | `Pseudonym` instance with known field values (William Morris) |
| `fake_config` | `Config` built from `fake_requester` with sample plates and dates |
| `config_yaml_path` | Writes `fake_config` to a temp file and returns the `Path` |
| `init_args` | `argparse.Namespace` for `_run_init` |
| `render_args` | `argparse.Namespace` for `_run_render` (points at `config_yaml_path`) |
| `populate_args` | `argparse.Namespace` for `_run_populate` |

### Test coverage (`test_cli.py`)

**`_interactive_config`** (5 tests) — all mock `alpr_requests.cli.pyip` to avoid blocking on stdin.

- Normal mode prompts for name/address/contact/dates/fees
- Blank phone+email rejected, then valid input accepted on retry
- Anonymous mode: user declines contact override, pseudonym values kept
- Anonymous mode: user overrides both phone and email
- Anonymous mode: user overrides only email, phone kept from pseudonym

**`_load_or_init_config`** (4 tests)

- Existing file loads via `Config.from_yaml`, skips interactive setup
- Missing file triggers `_interactive_config` and writes to disk
- `anonymous=True` forwarded to `_interactive_config`
- Prints "Config saved to ..." when creating a new file

**`_run_init`** (4 tests)

- No existing config delegates to `_load_or_init_config`
- Existing config + user confirms overwrite triggers `_interactive_config` + `to_yaml`
- Existing config + user declines prints "Aborted." with no write
- `args.anonymous=True` forwarded through

**`_run_render`** (4 tests) — mocks `Renderer` entirely, focuses on config loading.

- Calls `_load_or_init_config` with correct path
- Nonexistent config still calls `_load_or_init_config`
- `args.anonymous=True` sets `config.requester.anonymous = True`
- `args.departments` set triggers `load_departments`

**`_run_populate`** (5 tests) — mocks `collect_plates_from_sources`.

- Empty plates causes early return, no config load
- `dry_run=True` prints plates without loading config
- Normal flow loads config, calls `set_plates`, writes YAML
- `append=True` calls `set_plates(merge=True)` to merge with existing plates
- Missing config triggers `_load_or_init_config`

**`main()` dispatch** (5 tests) — uses `monkeypatch.setattr` on `sys.argv`.

- `render` subcommand dispatches to `_run_render`
- `populate` subcommand dispatches to `_run_populate`
- `init` subcommand dispatches to `_run_init`
- Bare `custodes` (no args) defaults to `_run_render`
- Old-style flags (`--config x`) insert `render` and dispatch to `_run_render`

### Test coverage (`test_plate_populator.py`)

Uses a `FakeSource(DataSource)` test double with configurable `plates` and `filtered` returns. Helper functions `_write_manifest()` and `_write_data_file()` create temp directory structures. Sources are injected via `patch.dict(SOURCE_REGISTRY, ...)`.

**`load_manifest`** (2 tests) — loads JSON, raises `FileNotFoundError` when missing.

**`_is_national`** (2 tests) — `"national"` returns `True`, any state key returns `False`.

**`register_source`** (2 tests) — verifies built-in sources exist in registry; decorator returns the class.

**`collect_plates_from_sources`** (13 tests)

- No state: collects all plates from all groups, deduplicates
- With state: national groups use `parse_filtered`, matching state groups use `parse`, non-matching state groups skipped
- `include_national=False` skips national groups
- `sources` filter limits which sources are processed
- Non-plate `kind` entries skipped
- `$schema` manifest key ignored
- Falls back to group key when `directory` is absent
- Warns and skips missing files
- Warns and skips unregistered sources
- All plates uppercased

### Mocking conventions

- **`alpr_requests.cli.pyip`** — module-level import; patch the whole object with a `MagicMock` whose methods have pre-programmed return values or `side_effect` lists.
- **`alpr_requests.pseudonyms.random_identity`** — imported inside `_interactive_config` at call time; patch at its definition site.
- **`alpr_requests.plate_populator.collect_plates_from_sources`** — imported inside `_run_populate`; patch at its definition site.
- **`sys.argv`** — use `monkeypatch.setattr` for automatic cleanup.
- **`capsys`** — pytest built-in fixture for stdout/stderr assertions.
