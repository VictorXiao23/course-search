from contextlib import closing
from io import BytesIO
from pathlib import Path
import sqlite3

from flask import Flask, abort, render_template, request, send_file

from course_search import DEFAULT_DB, index_document, initialize_index, normalize_course, search
from extract_document import LOCATION_NAMES


MAX_FILE_BYTES = 25 * 1024 * 1024
DEFAULT_COURSE = "UGBA 104"
FILE_MIME_TYPES = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".md": "text/plain",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


def create_app(database_path: str | Path = DEFAULT_DB) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_BYTES + 64 * 1024
    database = Path(database_path).resolve()
    read_only_database = database.as_uri() + "?mode=ro"
    with closing(sqlite3.connect(database)) as db:
        initialize_index(db)

    def page(status=200, **context):
        context.setdefault("course", DEFAULT_COURSE)
        context.setdefault("search_course", "")
        try:
            with closing(sqlite3.connect(read_only_database, uri=True)) as db:
                rows = db.execute("""
                    SELECT name FROM courses
                    UNION SELECT course FROM documents WHERE course <> ''
                    UNION SELECT ?
                    ORDER BY 1
                """, (DEFAULT_COURSE,))
                courses = [name for (name,) in rows]
        except sqlite3.Error:
            app.logger.exception("Could not list courses")
            courses = [DEFAULT_COURSE]
            context.setdefault("error", "Could not load courses. Try again.")
            status = 503
        return render_template(
            "search.html", courses=courses, file_types=", ".join(LOCATION_NAMES), **context
        ), status

    @app.get("/")
    def home():
        query = request.args.get("q")
        course = normalize_course(request.args.get("course", ""))
        form = {"query": query, "search_course": course}
        if query is None:
            return page(**form)

        try:
            with closing(sqlite3.connect(read_only_database, uri=True)) as db:
                results = search(db, query, course)
        except ValueError as error:
            return page(400, error=str(error), **form)
        except sqlite3.Error:
            app.logger.exception("Could not read the search index")
            return page(503, error="Could not read the search index. Try again.", **form)
        return page(results=results, **form)

    @app.get("/files/<int:document_id>")
    def original_file(document_id):
        try:
            with closing(sqlite3.connect(read_only_database, uri=True)) as db:
                document = db.execute(
                    "SELECT filename, extension, original FROM documents WHERE id = ? AND original IS NOT NULL",
                    (document_id,),
                ).fetchone()
        except sqlite3.Error:
            app.logger.exception("Could not read original file")
            abort(503, description="Could not read the original file. Try again.")

        if document is None:
            abort(404, description="Original file unavailable.")

        filename, extension, contents = document
        response = send_file(
            BytesIO(contents),
            download_name=filename,
            mimetype=FILE_MIME_TYPES[extension],
            as_attachment=extension in {".docx", ".pptx"},
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.post("/courses")
    def add_course():
        name = normalize_course(request.form.get("name", ""))
        if not name or len(name) > 80:
            return {"error": "Enter a course name of 1 to 80 characters."}, 400

        try:
            with closing(sqlite3.connect(database)) as db, db:
                db.execute("INSERT INTO courses (name) VALUES (?) ON CONFLICT(name) DO NOTHING", (name,))
        except sqlite3.Error:
            app.logger.exception("Could not save course")
            return {"error": "Could not save the course. Try again."}, 503
        return {"course": name}

    @app.post("/upload")
    def upload():
        course = normalize_course(request.form.get("course", ""))
        if not course:
            return page(400, upload_message="Choose a course for this upload.")

        uploaded = request.files.get("file")
        if not uploaded:
            return page(400, course=course, upload_message="Choose a file to upload.")

        filename = Path(uploaded.filename.replace("\\", "/")).name
        contents = uploaded.stream.read(MAX_FILE_BYTES + 1)
        if len(contents) > MAX_FILE_BYTES:
            return page(413, course=course, upload_message="Choose a file of 25 MiB or less.")

        try:
            with closing(sqlite3.connect(database)) as db:
                count = index_document(db, filename, contents, course)
        except ValueError as error:
            return page(400, course=course, upload_message=str(error))
        except sqlite3.Error:
            app.logger.exception("Could not write to the search index")
            return page(503, course=course, upload_message="Could not save the file. Try again.")

        if count is None:
            return page(course=course, upload_message=f"This file is already indexed for {course}.")

        unit = LOCATION_NAMES[Path(filename).suffix.lower()].lower()
        units = unit if count == 1 else f"{unit}s"
        return page(course=course, upload_message=f"Indexed {filename} for {course} ({count} {units}).")

    @app.errorhandler(413)
    def upload_too_large(error):
        return page(413, upload_message="Choose a file of 25 MiB or less.")

    return app
