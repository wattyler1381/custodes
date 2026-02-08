# flock-ice

*Special note on GovQA URLs:* GovQA will always attempt to inject a session ID
into the URL. To preserve your privacy, be sure to remove this before adding to a
departments.yaml file. Look for the text `(S(<string>))` and remove the string from
the inner parentheses, which will prompt GovQA to generate a fresh session ID upon
page load.

## Installation

Requires Python 3.11+.

```bash
python -m venv venv
source venv/bin/activate
pip install -e .
```

For PDF output, install the optional dependencies:

```bash
pip install -e '.[pdf]'
```

## Configuration

The easiest way to create a config file is with `init`:

```bash
flock-ice init                     # interactive setup, writes inputs.yaml
flock-ice init --anonymous         # uses a random pseudonym
flock-ice init --config other.yaml # writes to a different path
```

If you skip `init`, both `render` and `populate` will automatically prompt for
interactive setup when the config file doesn't exist.

You can also create `inputs.yaml` by hand:

```yaml
requester:
  name: "Your Name"
  street: "123 Main St"
  city: "Seattle"
  state: "WA"
  zip_code: "98101"
  phone: ""
  email: "you@example.com"

start_date: "February 1, 2025"
fee_threshold: "200"
```

Plates can be listed directly in `inputs.yaml` or auto-populated with the `populate` command.

Departments are maintained in `data/wa/departments.yaml` and passed via `--departments`.

## Usage

### Rendering request letters

```bash
# Render all departments (markdown)
flock-ice render --departments data/wa/departments.yaml

# Render a single department
flock-ice render --departments data/wa/departments.yaml --department "Auburn"

# Anonymous mode (recommended)
flock-ice render --departments data/wa/departments.yaml --anonymous-request

# PDF output
flock-ice render --departments data/wa/departments.yaml --format pdf

# PDF without system dependencies (pure-Python converter)
flock-ice render --departments data/wa/departments.yaml --format pdf --no-deps

# Custom config, template, and output directory
flock-ice render --config my_config.yaml --template my_template.j2 --outdir ./output
```

Running `flock-ice` without a subcommand defaults to `render`, so old-style invocations still work:

```bash
flock-ice --departments data/wa/departments.yaml --department "Kent"
```

#### render flags

| Flag | Default | Description |
|------|---------|-------------|
| `--config` | `inputs.yaml` | YAML config file |
| `--template` | `template.md.j2` | Jinja2 template |
| `--outdir` | `requests` | Output directory |
| `--department` | all | Filter by department name substring |
| `--departments` | none | External departments YAML (overrides config) |
| `--anonymous-request` | off | Use pseudonym "William Morris" |
| `--format` | `md` | `md` or `pdf` |
| `--no-deps` | off | Pure-Python PDF converter |

### Initializing a config file

```bash
# Interactive setup
flock-ice init

# Anonymous mode (random pseudonym)
flock-ice init --anonymous

# Write to a custom path
flock-ice init --config my_config.yaml
```

If the config file already exists, `init` will ask before overwriting.

#### init flags

| Flag | Default | Description |
|------|---------|-------------|
| `--config` | `inputs.yaml` | Config file to create |
| `--anonymous` | off | Use a random pseudonym |

### Auto-populating plates

Pull plates from data sources into `inputs.yaml`.

When `--state` is given, state-local data (e.g. `data/or/`) is parsed in full, and national data is parsed and filtered to that state. Without `--state`, all sources are parsed in full.

```bash
# Preview plates from all sources, filtered to WA
flock-ice populate --data-dir data --state WA --dry-run

# Write plates into inputs.yaml (replaces existing plates)
flock-ice populate --data-dir data --state WA

# State-local data only, skip national sources
flock-ice populate --data-dir data --state OR --exclude-national-data

# Keep existing plates and add new ones
flock-ice populate --data-dir data --state WA --append

# Only pull from a specific source
flock-ice populate --data-dir data --state WA --source stopice
```

#### populate flags

| Flag | Default | Description |
|------|---------|-------------|
| `--config` | `inputs.yaml` | Config file to update |
| `--data-dir` | `data` | Directory containing `manifest.json` |
| `--state` | none | State code (e.g. `WA`, `OR`); filters national data, includes matching state-local data |
| `--source` | all | Only process named source (repeatable) |
| `--exclude-national-data` | off | Skip national data sources; only use state-local data |
| `--append` | off | Merge with existing plates instead of replacing |
| `--dry-run` | off | Print plates without writing |

### Data parsers

Standalone commands for inspecting raw data files.

#### flock-ice-stopice

Filter STOPICE XML records by address pattern or state:

```bash
# Filter by state
flock-ice-stopice data/national/stopice_feb_2_2026.xml --state WA --format report

# Filter by regex pattern
flock-ice-stopice data/national/stopice_feb_2_2026.xml -p "Santa Ana" -i

# YAML output (for piping into other tools)
flock-ice-stopice data/national/stopice_feb_2_2026.xml --state WA --format yaml
```

`--state` implies `--ignore-case` and `--match-comments`. At least one of `--pattern` or `--state` is required.

| Flag | Default | Description |
|------|---------|-------------|
| `-p`, `--pattern` | none | Regex pattern to match |
| `-s`, `--state` | none | State code (`WA`, `OR`) |
| `-f`, `--field` | `address` | Field to match against |
| `--match-comments` | off | Also match against comments field |
| `-i`, `--ignore-case` | off | Case-insensitive matching |
| `--format` | `yaml` | `yaml` or `report` |
| `--failures` | `/tmp/failed_plates.xml` | Path for unparseable records |

#### flock-ice-pdx-ice

Parse Portland ICE JSON plate records:

```bash
flock-ice-pdx-ice --input data/or/ice-license-plates.json --format report
flock-ice-pdx-ice --input data/or/ice-license-plates.json --format yaml
```

## Data sources

Data files are registered in `data/manifest.json`. Each entry specifies the file path, format, and parser source name. The `populate` command reads this manifest to discover available files.

Current sources:

- **stopice** — STOPICE XML plate tracking data (`data/national/`)
- **pdx_ice_plates** — Portland ICE JSON records (`data/or/`)
