from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional


class Converter(ABC):
    _registry: dict[str, type["Converter"]] = {}

    def __init_subclass__(cls, converter_type: str = "", **kwargs):
        super().__init_subclass__(**kwargs)
        if converter_type:
            cls.converter_type = converter_type
            Converter._registry[converter_type] = cls

    @abstractmethod
    def _convert(self, path: Path, md_text: str = "", **kwargs) -> None: ...

    def convert(self, path: str | Path, md_text: str = "", **kwargs) -> None:
        self._convert(Path(path), md_text=md_text, **kwargs)


class MarkdownPdfConverter(Converter, converter_type="markdown_pdf"):
    """Pure-Python PDF converter via markdown-pdf. No system dependencies."""

    def __init__(self):
        from markdown_pdf import MarkdownPdf, Section

        self._MarkdownPdf = MarkdownPdf
        self._Section = Section

    def _convert(
        self,
        path: Path,
        md_text: str = "",
        title: str = "Document",
        **kwargs,  # Safety against unexpected args from dispatch
    ) -> None:
        pdf = self._MarkdownPdf()
        pdf.meta["title"] = title
        pdf.add_section(self._Section(md_text, toc=False))
        pdf.save(str(path))


class Md2PdfConverter(Converter, converter_type="md2pdf"):
    """CSS-aware PDF converter via md2pdf / WeasyPrint. Requires system libs."""

    def __init__(self):
        from md2pdf import md2pdf

        self._md2pdf = md2pdf

    def _convert(
        self,
        path: Path,
        md_text: str = "",
        context: Optional[dict] = None,
        **kwargs,  # Safety against unexpected args from dispatch
    ) -> None:
        self._md2pdf(
            pdf=path,
            raw=md_text,
            context=context or {},
        )


def new_converter(override_type: str = "md2pdf") -> Converter:
    """Factory method to create a converter based on type."""
    try:
        return Converter._registry[override_type]()
    except KeyError as e:
        available = list(Converter._registry.keys())
        raise ValueError(
            f"Unsupported converter type: '{override_type}'. Available: {available}"
        ) from e
