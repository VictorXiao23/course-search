import argparse
from contextlib import closing
import hashlib
from pathlib import Path
import re
import sqlite3

from pypdf.errors import PdfReadError

from extract_pdf import extract_pages


DEFAULT_DB = Path("course_search.db")


def initialize_index(db: sqlite3.Connection) -> None:
    db.executescript("""
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY,
            filename TEXT NOT NULL,
            sha256 TEXT NOT NULL UNIQUE
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(
            body,
            document_id UNINDEXED,
            page_number UNINDEXED
        );
    """)


def index_pdf(db: sqlite3.Connection, pdf_path: Path) -> int | None:
    """Index a PDF and return its page count, or None if it is already indexed."""
    pdf_bytes = pdf_path.read_bytes()
    digest = hashlib.sha256(pdf_bytes).hexdigest()
    if db.execute("SELECT 1 FROM documents WHERE sha256 = ?", (digest,)).fetchone():
        return None

    pages = extract_pages(pdf_bytes)
    if not any(text.strip() for _, text in pages):
        raise ValueError(f"{pdf_path.name} has no extractable text. It may need OCR.")

    with db:
        # Another process can index the same file while we extract its text.
        document = db.execute(
            "INSERT INTO documents (filename, sha256) VALUES (?, ?) "
            "ON CONFLICT(sha256) DO NOTHING",
            (pdf_path.name, digest),
        )
        if document.rowcount == 0:
            return None

        db.executemany(
            "INSERT INTO pages_fts (body, document_id, page_number) VALUES (?, ?, ?)",
            ((text, document.lastrowid, number) for number, text in pages),
        )
    return len(pages)


def search(db: sqlite3.Connection, query: str) -> list[tuple[str, int, str]]:
    terms = re.findall(r"[^\W_]+", query)
    if not terms:
        raise ValueError("Enter at least one letter or number to search.")
    match_query = " AND ".join(f'"{term}"' for term in terms)

    return db.execute(
        """
        SELECT documents.filename, pages_fts.page_number,
               snippet(pages_fts, 0, '', '', ' … ', 20)
        FROM pages_fts
        JOIN documents ON documents.id = pages_fts.document_id
        WHERE pages_fts MATCH ?
        ORDER BY bm25(pages_fts), documents.id, pages_fts.page_number
        LIMIT 3
        """,
        (match_query,),
    ).fetchall()


def main() -> None:
    parser = argparse.ArgumentParser(description="Index and search local PDFs.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite database path")
    commands = parser.add_subparsers(dest="command", required=True)

    index_command = commands.add_parser("index", help="add a PDF to the index")
    index_command.add_argument("pdf", type=Path, help="path to a local PDF")

    search_command = commands.add_parser("search", help="find the top three matching pages")
    search_command.add_argument("query", help="search terms, quoted if they contain spaces")

    args = parser.parse_args()
    try:
        with closing(sqlite3.connect(args.db)) as db:
            initialize_index(db)
            if args.command == "index":
                page_count = index_pdf(db, args.pdf)
                if page_count is None:
                    print(f"{args.pdf.name} is already indexed.")
                else:
                    print(f"Indexed {args.pdf.name} ({page_count} pages).")
                return

            results = search(db, args.query)
    except (OSError, PdfReadError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")

    if not results:
        print("No results found.")
    for filename, page_number, snippet in results:
        print(f"{filename} | page {page_number}")
        print(" ".join(snippet.split()))


if __name__ == "__main__":
    main()
