from collections.abc import Iterable, Iterator
from io import BytesIO
from zipfile import BadZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError as WordPackageError
from lxml.etree import XMLSyntaxError
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.exc import PackageNotFoundError as PowerPointPackageError
from pypdf.errors import PdfReadError

from extract_pdf import extract_pages


LOCATION_NAMES = {
    ".pdf": "Page",
    ".txt": "Line",
    ".md": "Line",
    ".pptx": "Slide",
    ".docx": "Paragraph",
}


def slide_text(shapes: Iterable) -> Iterator[str]:
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from slide_text(shape.shapes)
        elif shape.has_text_frame:
            yield shape.text
        elif shape.has_table:
            yield from (cell.text for cell in shape.table.iter_cells() if not cell.is_spanned)


def extract_sections(extension: str, contents: bytes) -> list[tuple[int, str]]:
    """Extract numbered units of text, keeping blanks in their original positions."""
    if extension == ".pdf":
        try:
            return extract_pages(contents)
        except PdfReadError as error:
            raise ValueError("Could not read this PDF.") from error

    if extension in {".txt", ".md"}:
        try:
            lines = contents.decode("utf-8-sig").splitlines()
        except UnicodeDecodeError as error:
            raise ValueError("Save plain text and Markdown files as UTF-8.") from error
        return list(enumerate(lines, 1))

    with BytesIO(contents) as source:
        try:
            if extension == ".docx":
                return [(number, paragraph.text) for number, paragraph in enumerate(Document(source).paragraphs, 1)]
            if extension == ".pptx":
                return [
                    (number, "\n".join(slide_text(slide.shapes)))
                    for number, slide in enumerate(Presentation(source).slides, 1)
                ]
        except (BadZipFile, WordPackageError, PowerPointPackageError, XMLSyntaxError, KeyError, ValueError) as error:
            raise ValueError(f"Could not read this {extension} file.") from error

    raise ValueError("Choose a .pdf, .txt, .md, .pptx, or .docx file.")
