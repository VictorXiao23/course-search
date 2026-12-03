import argparse
from contextlib import closing
import hashlib
from pathlib import Path
import re
import sqlite3
from typing import NamedTuple

from extract_document import LOCATION_NAMES, extract_sections


DEFAULT_DB = Path("course_search.db")


class SearchResult(NamedTuple):
    filename: str
    extension: str
    course: str
    number: int
    snippet: str
    document_id: int
    has_original: bool

    @property
    def location(self) -> str:
        return f"{LOCATION_NAMES[self.extension]} {self.number}"


def initialize_index(db: sqlite3.Connection) -> None:
    with db:
        db.execute("BEGIN IMMEDIATE")
        columns = {column[1] for column in db.execute("PRAGMA table_info(documents)")}
        legacy_index = bool(columns) and "course" not in columns
        if legacy_index:
            db.execute("ALTER TABLE documents RENAME TO legacy_documents")

        db.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY,
                filename TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                course TEXT NOT NULL,
                extension TEXT NOT NULL,
                original BLOB,
                UNIQUE (course, sha256)
            )
        """)
        db.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(
                body,
                document_id UNINDEXED,
                page_number UNINDEXED
            )
        """)
        db.execute("CREATE TABLE IF NOT EXISTS courses (name TEXT PRIMARY KEY NOT NULL)")
        if legacy_index:
            db.execute("""
                INSERT INTO documents (id, filename, sha256, course, extension)
                SELECT id, filename, sha256, '', '.pdf' FROM legacy_documents
            """)
            db.execute("DROP TABLE legacy_documents")


def normalize_course(course: str) -> str:
    return " ".join(course.upper().split())


def index_document(db: sqlite3.Connection, filename: str, contents: bytes, course: str = "") -> int | None:
    """Store the original and index its text, or return None for an existing copy."""
    extension = Path(filename).suffix.lower()
    if extension not in LOCATION_NAMES:
        raise ValueError("Choose a .pdf, .txt, .md, .pptx, or .docx file.")
    course = normalize_course(course)
    digest = hashlib.sha256(contents).hexdigest()
    existing = db.execute(
        "SELECT id, original IS NOT NULL FROM documents WHERE course = ? AND sha256 = ?",
        (course, digest),
    ).fetchone()
    if existing is not None:
        document_id, has_original = existing
        if not has_original:
            # Older indexes stored the hash and page text without the original bytes.
            with db:
                db.execute(
                    "UPDATE documents SET original = ? WHERE id = ? AND original IS NULL",
                    (contents, document_id),
                )
        return None

    sections = extract_sections(extension, contents)
    if not any(text.strip() for _, text in sections):
        message = f"{filename} has no extractable text."
        if extension == ".pdf":
            message += " It may need OCR."
        raise ValueError(message)

    with db:
        # Another process can index the same file while we extract its text.
        document = db.execute(
            "INSERT INTO documents (filename, sha256, course, extension, original) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(course, sha256) DO NOTHING",
            (filename, digest, course, extension, contents),
        )
        if document.rowcount == 0:
            return None

        # Keep the existing FTS column and use it for each format's numbered location.
        db.executemany(
            "INSERT INTO pages_fts (body, document_id, page_number) VALUES (?, ?, ?)",
            ((text, document.lastrowid, number) for number, text in sections),
        )
    return len(sections)


def search(db: sqlite3.Connection, query: str, course: str = "") -> list[SearchResult]:
    terms = re.findall(r"[^\W_]+", query)
    if not terms:
        raise ValueError("Enter at least one letter or number to search.")
    match_query = " AND ".join(f'"{term}"' for term in terms)
    course = normalize_course(course)

    rows = db.execute(
        """
        SELECT documents.filename, documents.extension, documents.course, pages_fts.page_number,
               snippet(pages_fts, 0, '', '', ' … ', 20), documents.id,
               documents.original IS NOT NULL
        FROM pages_fts
        JOIN documents ON documents.id = pages_fts.document_id
        WHERE pages_fts MATCH ?
          AND (? = '' OR documents.course = ?)
        ORDER BY bm25(pages_fts), documents.id, pages_fts.page_number
        LIMIT 3
        """,
        (match_query, course, course),
    )
    return [
        SearchResult(filename, extension, course, number, snippet, document_id, bool(has_original))
        for filename, extension, course, number, snippet, document_id, has_original in rows
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Index and search local course files.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite database path")
    commands = parser.add_subparsers(dest="command", required=True)

    index_command = commands.add_parser("index", help="add a file to the index")
    index_command.add_argument("file", type=Path, help="path to a local course file")
    index_command.add_argument("--course", default="", help="course to assign to the file")

    search_command = commands.add_parser("search", help="find the top three matching locations")
    search_command.add_argument("query", help="search terms, quoted if they contain spaces")

    args = parser.parse_args()
    try:
        with closing(sqlite3.connect(args.db)) as db:
            initialize_index(db)
            if args.command == "index":
                count = index_document(db, args.file.name, args.file.read_bytes(), args.course)
                if count is None:
                    print(f"{args.file.name} is already indexed.")
                else:
                    unit = LOCATION_NAMES[args.file.suffix.lower()].lower()
                    print(f"Indexed {args.file.name} ({count} {unit}{'' if count == 1 else 's'}).")
                return

            results = search(db, args.query)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")

    if not results:
        print("No results found.")
    for result in results:
        course = f" | {result.course}" if result.course else ""
        print(f"{result.filename} | {result.location.lower()}{course}")
        print(" ".join(result.snippet.split()))


if __name__ == "__main__":
    main()
