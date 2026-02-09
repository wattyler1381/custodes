# custodes

*Special note on GovQA URLs:* GovQA will always attempt to inject a session ID
into the URL. To preserve your privacy, be sure to remove this before adding to a
departments.yaml file. Look for the text `(S(<string>))` and remove the string from
the inner parentheses, which will prompt GovQA to generate a fresh session ID upon
page load.

## Contributions Welcome

See the following documents for details on how you can contribute to **custodes**.

- [DEVELOPMENT.md](docs/DEVELOPMENT.md) for details on contributing to the codebase.
- [CONTRIBUTING.md](docs/CONTRIBUTING.md) for details on contributing in other ways.
- [GUIDANCE.md](docs/GUIDANCE.md) for guidance on submitting and responding to requests.

## Usage

***Note:*** These instructions assume a certain level of techincal expertise, as well as access to a desktop or laptop computer. If you are comfortable with the command line (e.g. Command Prompt or PowerShell in Windows, Terminal in MacOS, or whatever shell is native to your preferred open-source operating system), nothing here is too difficult, and I have faith in you! You can always post an issue for assistance.

If, however, some of the above paragraph seems like jargon or gibberish to you, you have a couple of options:

1. Find a technical friend to lend a hand - this is community work after all.
2. Have a look at the [templates directory](src/alpr_requests/templates/) and see if we have one for your state yet. If we do, save the file, then open it up in a tool which supports markdown formatting. A good free, local option is [LibreOffice](https://www.libreoffice.org/). If you must, you can use your preferred online editor like Word or Google Docs, but be aware that this will compromise your privacy, and that most major tech companies contribute to the surveillance state we are trying to fight.

In the future, we would like to have an option for you to run this via the web, but doing this in a privacy-preserving way would take some time, and we want to get this software out in front of you as soon as possible!

```bash
# Render all departments (markdown) — bundled data is used by default
custodes render

# Render a single department
custodes render --department "Auburn"

# Override with an external departments file
custodes render --departments /path/to/departments.yaml

# Anonymous mode (recommended)
custodes render --anonymous

# PDF output
custodes render --format pdf

# PDF without system dependencies (pure-Python converter)
custodes render --format pdf --no-deps

# Custom config, template, and output directory
custodes render --config my_config.yaml --template my_template.j2 --outdir ./output
```

Running `custodes` without a subcommand defaults to `render`, so old-style invocations still work:

```bash
custodes --department "Kent"
```

#### render flags

| Flag | Default | Description |
|------|---------|-------------|
| `--config` | `inputs.yaml` | YAML config file |
| `--template` | auto-detected | Jinja2 template (inferred from requester state) |
| `--outdir` | `requests` | Output directory |
| `--data-dir` | bundled | Directory containing `manifest.json` |
| `--department` | all | Filter by department name substring |
| `--departments` | none | External departments YAML (overrides config) |
| `--anonymous` | off | Use a pseudonym and non-specific address |
| `--format` | `md` | `md` or `pdf` |
| `--no-deps` | off | Pure-Python PDF converter |

### Initializing a config file

```bash
# Interactive setup
custodes init

# Anonymous mode (random pseudonym)
custodes init --anonymous

# Write to a custom path
custodes init --config my_config.yaml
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

Departments are bundled with the package and discovered automatically via the manifest. You can also pass an external file with `--departments`.

#### init flags

| Flag | Default | Description |
|------|---------|-------------|
| `--config` | `inputs.yaml` | Config file to create |
| `--anonymous` | off | Use a random pseudonym |

### Auto-populating plates into the config

Pull plates from data sources into `inputs.yaml`.

When `--state` is given, state-local data is parsed in full, and national data is parsed and filtered to that state. Without `--state`, all sources are parsed in full. The bundled data directory is used by default; override with `--data-dir`.

```bash
# Preview plates from all sources, filtered to WA
custodes populate --state WA --dry-run

# Write plates into inputs.yaml (replaces existing plates)
custodes populate --state WA

# State-local data only, skip national sources
custodes populate --state OR --exclude-national-data

# Keep existing plates and add new ones
custodes populate --state WA --append

# Only pull from a specific source
custodes populate --state WA --source stopice

# Use a custom data directory instead of bundled data
custodes populate --data-dir /path/to/data --state WA
```

#### populate flags

| Flag | Default | Description |
|------|---------|-------------|
| `--config` | `inputs.yaml` | Config file to update |
| `--data-dir` | bundled | Directory containing `manifest.json` |
| `--state` | none | Two-letter US state code (e.g. `WA`, `OR`, `CA`); filters national data, includes matching state-local data |
| `--source` | all | Only process named source (repeatable) |
| `--exclude-national-data` | off | Skip national data sources; only use state-local data |
| `--append` | off | Merge with existing plates instead of replacing |
| `--dry-run` | off | Print plates without writing |

### Rendering request letters

## Installation

### Prerequisites

This package is implemented using [uv](https://docs.astral.sh/uv/). To install and/or contribute, you should install `uv` first. If you already have `pip` installed, installing uv is as easy as:

```
pip install uv
```

If you do not have `pip` installed, you can reference installation instructions at the [uv GitHub project](https://github.com/astral-sh/uv).

### Installing custodes

Once you have `uv` installed, you can simply install straight from github:

```
uv tool install git+<https://github.com/<user>/>custodes
```

## Data sources

Data files are bundled inside the package at `src/alpr_requests/data/` and registered in `manifest.json`. Each entry specifies the file path, format, and parser source name. The `populate` command reads this manifest to discover available files.

Current sources:

- **stopice** — StopICE XML plate tracking data (`data/national/`)
- **pdx_ice_plates** — Portland, OR-area ICE plate tracking (`data/or/`)

You can point `--data-dir` at an external directory with the same structure to use your own data files.
