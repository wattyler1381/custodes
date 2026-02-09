import json
import os
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from alpr_requests.config import Config
from alpr_requests.converters import Converter, new_converter
from alpr_requests.models import Department
from alpr_requests.utils import slugify


class Renderer:
    def __init__(
        self,
        config: Config,
        template_path: str,
        data_dir: str,
        outdir: str,
        output_format: str = "md",
        converter: Converter | None = None,
    ):
        self._current_date = None
        self.config = config
        self.template_path = template_path
        self.data_dir = data_dir
        self.state = self.template_path.split("/")[-1][0:2].lower()
        self.outdir = outdir
        self.output_format = output_format
        self.converter = converter
        if not converter and output_format == "pdf":
            self.converter = new_converter()
        try:
            self._load_template()
        except Exception as e:
            raise type(e)(
                f"Error loading template file '{template_path}': {e}"
            ) from e

    @property
    def current_date(self) -> str:
        if not self._current_date:
            self._current_date = date.today().strftime("%B %d, %Y")
        return self._current_date

    def _load_template(self) -> None:
        template_dir = str(Path(self.template_path).parent) or "."
        template_file = Path(self.template_path).name
        env = Environment(
            loader=FileSystemLoader(template_dir),
            keep_trailing_newline=True,
        )
        self.template = env.get_template(template_file)

    def convert_to_pdf(
        self, content: str, base_path: Path, title: str = "Public Records Request"
    ) -> None:
        self.converter.convert(
            base_path.with_suffix(".pdf"),
            content,
            title=title,
        )

    def render_one(self, department: Department = None) -> str:
        try:
            context = {
                "requester": self.config.requester,
                "department": department,
                "current_date": self.current_date,
                "start_date": self.config.start_date,
                "end_date": self.config.end_date,
                "fee_threshold": self.config.fee_threshold,
                "plates": self.config.plates,
                "anonymous": self.config.requester.anonymous,
            }
            output = self.template.render(**context)
            return output
        except Exception as e:
            raise RuntimeError(
                f"Error rendering request for {department.name}: {e}"
            ) from e

    def render_all(self, department_filter: str = "") -> None:
        try:
            manifest_contents = {}
            manifest = Path(f"{self.data_dir}/manifest.json")
            with open(manifest) as f:
                manifest_contents = json.load(f)
        except Exception as e:
            print(f"Error loading manifest file '{manifest}': {e}")
            print(
                "Proceeding without manifest data; if you encounter errors related to missing departments or requester info, please check that your data directory contains a valid manifest.json file."
            )

        if not self.config.departments:
            try:
                for file in manifest_contents[self.state]["files"]:
                    if file["kind"] == "departments":
                        file_name = file["name"]
                        path = f"{manifest.parent}/{self.state.lower()}/{file_name}"
                        self.config.load_departments(Path(path))
                        break
            except Exception as e:
                raise ValueError(
                    "No departments configured. Tried to load from manifest but failed. "
                    "Please configure departments in the config file, or re-run with --departments "
                    "to manually specify a departments.yaml file."
                ) from e
        os.makedirs(self.outdir, exist_ok=True)

        departments = self.config.departments
        if department_filter:
            fltr = department_filter.lower()
            departments = [d for d in departments if fltr in d["name"].lower()]
            if not departments:
                raise ValueError(f"No departments matching '{department_filter}'")

        rendered = []
        skipped = 0
        for dept_dict in departments:
            try:
                dept = Department(**dept_dict)
                if not dept.valid:
                    if self.config.debug:
                        print(f"  Skipping invalid department entry: {dept.name}")
                    skipped += 1
                    continue
                rendered_file = self.render_one(dept)
                slug = slugify(dept.name)
                md_path = Path(self.outdir) / f"PRA_ALPR_{slug}.md"
                md_path.write_text(rendered_file)
                rendered.append((dept.name, str(md_path), dept.request_method))
                if self.output_format == "pdf":
                    if self.config.debug:
                        print(
                            f"  [{self.converter.converter_type}] Writing PDF for {dept.name}..."
                        )
                    try:
                        self.convert_to_pdf(
                            rendered_file,
                            md_path,
                            title=f"PRA ALPR Request - {dept.name}",
                        )
                    except Exception as e:
                        print(f"  Error converting to PDF for {dept.name}: {e}")
            except Exception as e:
                print(f"  Error rendering request for {dept_dict}: {e}")
        if skipped > 0:
            print(
                f"\nSkipped {skipped} invalid department {'entries' if skipped > 1 else 'entry'}."
            )

        # Print count; if global _DEBUG is true, print all rendered paths
        if self.config.debug:
            print("\nRendered requests:\n")
            for name, path, method in rendered:
                print(f"  {name}")
                print(f"    -> {path}")
                if method:
                    print(f"    -> request via: {method}")

        print(
            f"Rendered {len(rendered)} {'requests' if len(rendered) > 1 else 'request'}."
        )

        print(f"Output directory: {self.outdir}")

        try:
            if self.config.requester.anonymous:
                if (
                    manifest_contents[self.state]["anonymous_requester"]
                    == "unspecified"
                ):
                    print(
                        f"\nWARNING: Configured requester is anonymous, but current data (see {manifest}) does not specify whether anonymous requests are allowed in {self.state}."
                    )
                if manifest_contents[self.state]["anonymous_requester"] == "false":
                    print(
                        f"\nWARNING: Configured requester is anonymous, but current data (see {manifest}) indicates that anonymous requests are not allowed in {self.state}. Be aware that your request may be rejected; consider finding a third party such as a journalist to submit on your behalf."
                    )
        except:  # noqa E722
            pass
