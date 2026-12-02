import argparse
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError


def extract_page(pdf_path: Path, page_number: int) -> str:
    """Read the text on one physical PDF page, numbered from 1."""
    if page_number < 1:
        raise ValueError("Page numbers start at 1.")

    with pdf_path.open("rb") as pdf_file:
        reader = PdfReader(pdf_file)
        if reader.is_encrypted:
            raise ValueError("Open an unencrypted copy of the PDF.")

        page_count = len(reader.pages)
        if page_number > page_count:
            raise ValueError(f"Page {page_number} is outside this PDF's {page_count} pages.")

        text = reader.pages[page_number - 1].extract_text()

    if not text.strip():
        raise ValueError(f"Page {page_number} has no extractable text. It may need OCR.")
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description="Print the text from one PDF page.")
    parser.add_argument("pdf", type=Path, help="path to a local PDF")
    parser.add_argument("page", type=int, help="physical page number, starting at 1")
    args = parser.parse_args()

    try:
        text = extract_page(args.pdf, args.page)
    except (OSError, PdfReadError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")

    print(text.rstrip())


if __name__ == "__main__":
    main()
