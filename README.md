![Logo of the project](custodes.png)

# Custodes
> *Quis custodiet ipsos custodes?*

*kʊsˈtoː.deːs* - *COOS-toh-dase*  
**Latin:** Guards, protectors, watchmen.

(*Current per-stage coverage details in [CONTRIBUTING.md](docs/CONTRIBUTING.md)*)

**Custodes** is a project which helps to watch the watchmen. It allows users to generate public records requests for data collected by automated license plate readers, or about contracts with ALPR providers, such as Flock Safety. The requests are built from templates, and automatically generated markdown and, optionally, PDF formats, based on provided lists of law enforcement agencies who are known to have contracts with ALPR providers.

Additional functionality is provided to request data on license plates known to be associated with vehicles operated by Immigration and Customs Enforcement (ICE), and there is flexible support for adding new sources of ICE license plate data.

This project is intended to increase public awareness and government transparency, and not to be used as a tool of fear.

**Secret police and confidental surveillance are not acceptable to a free society.**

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
custodes populate --state OR

# State-local data only, skip national sources
custodes populate --state ID --exclude-national-data

# Keep existing plates and add new ones
custodes populate --state GA --append

# Only pull from a specific source
custodes populate --state AZ --source stopice

# Use a custom data directory instead of bundled data
custodes populate --data-dir /path/to/data --state LA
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
uv tool install git+https://github.com/wattyler1381/custodes
```

## Data sources

Data files are bundled inside the package at `src/alpr_requests/data/` and registered in `manifest.json`. Each entry specifies the file path, format, and parser source name. The `populate` command reads this manifest to discover available files.

Current sources:

- **stopice** — StopICE XML plate tracking data (`data/national/`)
- **pdx_ice_plates** — Portland, OR-area ICE plate tracking (`data/or/`)

You can point `--data-dir` at an external directory with the same structure to use your own data files.

## Developing

See [deveopment docs](docs/DEVELOPMENT.md).

## Contributing

When you publish something open source, one of the greatest motivations is that anyone can just jump in and start contributing to your project.

These paragraphs are meant to welcome those kind souls to feel that they are needed. You should state something like:

"If you'd like to contribute, please fork the repository and use a feature branch. Pull requests are warmly welcome."

If there's anything else the developer needs to know (e.g. the code style guide), you should link it here. If there's a lot of things to take into consideration, it is common to separate this section to its own file called `CONTRIBUTING.md` (or similar). If so, you should say that it exists here.

## Links

Even though this information can be found inside the project on machine-readable format like in a .json file, it's good to include a summary of most useful links to humans using your project. You can include links like:

- Project homepage: https://your.github.com/awesome-project/
- Repository: https://github.com/your/awesome-project/
- Issue tracker: https://github.com/your/awesome-project/issues
  - In case of sensitive bugs like security vulnerabilities, please contact
    my@email.com directly instead of using issue tracker. We value your effort
    to improve the security and privacy of this project!
- Related projects:
  - Your other project: https://github.com/your/other-project/
  - Someone else's project: https://github.com/someones/awesome-project/


## Licensing

This project is licensed under the GNU General Public License, version 3.0. More details are available in the [complete license text](LICENSE).
