# Development

## Project structure

```
src/flock_pra/
  __init__.py
  __main__.py              # python -m flock_pra entry point
  cli.py                   # argparse CLI (init / render / populate subcommands)
  renderer.py              # Jinja2 template rendering engine
  converters.py            # PDF conversion (abstract factory, two backends)
  models.py                # Department and Requester data classes
  utils.py                 # slugify helper
  state_patterns.py        # per-state regex patterns for address filtering
  plate_populator.py       # auto-populate plates from manifest data sources
  data_parsers/
    __init__.py
    stopice.py             # STOPICE XML parser and filter
    pdx_ice_plates.py      # Portland ICE JSON parser
    cleanup.py             # XML pseudo-tag cleanup for malformed records

data/
  manifest.json            # registry of data files and their parser sources
  national/                # STOPICE XML data
  or/                      # Portland ICE JSON data
  wa/
    departments.yaml       # WA department list for PRA requests

inputs.yaml                # requester config + plates
template.md.j2             # Jinja2 letter template
```

## Setup

```bash
python -m venv venv
source venv/bin/activate
pip install -e ".[dev]"
```

## Architecture

### CLI (`cli.py`)

Uses argparse with subparsers. Three subcommands:

- **init** — interactively creates a config file; warns and asks before overwriting an existing one
- **render** — loads config + template, renders letters for each department
- **populate** — reads data sources via manifest, writes plates into config

Both `render` and `populate` call `_load_or_init_config()`, which transparently
falls back to interactive setup (via `_interactive_config()`) when the config
file doesn't exist. `init` provides an explicit entry point for the same flow.

Bare `flock-ice` (no subcommand) and `flock-ice --flag ...` both default to `render` for backwards compatibility. This is handled by inspecting `sys.argv` before parsing.

### Renderer (`renderer.py`)

`Renderer` loads config from YAML, optionally overrides departments from an external file, compiles a Jinja2 template, and renders one letter per department. PDF conversion is delegated to a `Converter` instance.

Key flow:
1. `_load_config()` — reads `inputs.yaml` (requester, plates, dates, optional departments)
2. `_load_departments()` — if `--departments` is provided, overrides departments from external YAML
3. `_load_template()` — compiles the Jinja2 template
4. `render_all()` — iterates departments, calls `render_one()` for each, writes output files

### State patterns (`state_patterns.py`)

Provides per-state compiled regexes for filtering STOPICE address fields. Each pattern matches:

- State abbreviation after comma (`, WA`)
- Full state name after comma (`, Washington`)
- Lowercase abbreviation at end of string (`Everett wa`)
- Known city names at start-of-line or after comma

WA patterns include a negative lookahead to exclude "Washington D.C." and street names like "Washington Blvd".

Registry is `STATE_PATTERNS`, a dict keyed by two-letter code. Public API:

- `get_state_pattern(code)` — returns compiled `re.Pattern`
- `get_available_states()` — returns sorted list of codes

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

`update_inputs_yaml()` does string-level replacement of the `plates:` block in the config file, preserving comments and formatting elsewhere.

### Data parsers

#### stopice (`data_parsers/stopice.py`)

Parses STOPICE XML, which contains `<plate_file_*>` blocks with `<record>` children. Records that fail XML parsing are retried after pseudo-tag cleanup (`cleanup.py`). Results are bucketed into clean, cleaned-up, and failed.

Public functions:
- `parse_plate_records(xml_content, failures_file)` — full parse pipeline
- `filter_plates_by_state(xml_content, state_code, failures_file)` — parse + filter, returns sorted plate list (used by `plate_populator`)

#### pdx_ice_plates (`data_parsers/pdx_ice_plates.py`)

Parses a JSON array of vehicle records. `parse_plates(json_string)` returns a dict keyed by plate number.

### Converters (`converters.py`)

Abstract `Converter` base class with a registry pattern. Two implementations:

- `Md2PdfConverter` — uses `md2pdf` (WeasyPrint-based, requires system dependencies)
- `MarkdownPdfConverter` — uses `markdown-pdf` (pure Python)

`new_converter(override_type=None)` instantiates the appropriate backend.

## Adding a new data source

1. Place the data file under `data/<region>/` (use a lowercase state code for
   state-local data, or `national/` for national data).
2. Add a manifest group (or file entry in an existing group) to `data/manifest.json`:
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

## Adding a new state pattern

Edit `state_patterns.py`:

1. Add a city list (e.g. `CA_CITIES = [...]`). Does not have to be complete to start, just try to include the top 10.
2. Call `_build_state_pattern()` with the abbreviation, full name, cities, and any negative lookahead
3. Add the entry to `STATE_PATTERNS`

## Adding a new department list

Create a YAML file (e.g. `data/or/departments.yaml`) containing a list of department dicts:

```yaml
- name: "Portland Police Bureau"
  street: "1111 SW 2nd Avenue"
  city: "Portland"
  state: "OR"
  zip_code: "97204"
```

Pass it at render time with `--departments data/or/departments.yaml`.

## Testing

### Running tests

```bash
pip install -e ".[dev]"
pytest tests/ -v
```

### Test structure

```
tests/
  __init__.py
  conftest.py          # shared fixtures
  test_cli.py          # CLI unit tests (27 tests)
```

### Fixtures (`conftest.py`)

| Fixture | Description |
|---------|-------------|
| `fake_requester` | Deterministic `Requester` with known field values |
| `fake_pseudonym` | `Pseudonym` instance (`anonymous=True`) |
| `fake_config` | `Config` built from `fake_requester` with sample plates and dates |
| `config_yaml_path` | Writes `fake_config` to a temp file and returns the `Path` |
| `init_args` | `argparse.Namespace` for `_run_init` |
| `render_args` | `argparse.Namespace` for `_run_render` (points at `config_yaml_path`) |
| `populate_args` | `argparse.Namespace` for `_run_populate` |

### Test coverage (`test_cli.py`)

**`_interactive_config`** (5 tests) — all mock `flock_pra.cli.pyip` to avoid blocking on stdin.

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
- Bare `flock-ice` (no args) defaults to `_run_render`
- Old-style flags (`--config x`) insert `render` and dispatch to `_run_render`

### Mocking conventions

- **`flock_pra.cli.pyip`** — module-level import; patch the whole object with a `MagicMock` whose methods have pre-programmed return values or `side_effect` lists.
- **`flock_pra.pseudonyms.random_identity`** — imported inside `_interactive_config` at call time; patch at its definition site.
- **`flock_pra.plate_populator.collect_plates_from_sources`** — imported inside `_run_populate`; patch at its definition site.
- **`sys.argv`** — use `monkeypatch.setattr` for automatic cleanup.
- **`capsys`** — pytest built-in fixture for stdout/stderr assertions.
