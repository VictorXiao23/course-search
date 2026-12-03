from contextlib import closing
from pathlib import Path
import sqlite3

from flask import Flask, render_template, request

from course_search import DEFAULT_DB, index_document, initialize_index, normalize_course, search
from extract_document import LOCATION_NAMES


MAX_FILE_BYTES = 25 * 1024 * 1024
DEFAULT_COURSE = "UGBA 104"


def create_app(database_path: str | Path = DEFAULT_DB) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_BYTES + 64 * 1024
    database = Path(database_path).resolve()
    with closing(sqlite3.connect(database)) as db:
        initialize_index(db)

    def page(status=200, **context):
        context.setdefault("course", DEFAULT_COURSE)
        return render_template("search.html", file_types=", ".join(LOCATION_NAMES), **context), status

    @app.get("/")
    def home():
        query = request.args.get("q")
        if query is None:
            return page()

        try:
            with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
                results = search(db, query)
        except ValueError as error:
            return page(400, query=query, error=str(error))
        except sqlite3.Error:
            app.logger.exception("Could not read the search index")
            return page(503, query=query, error="Could not read the search index. Try again.")
        return page(query=query, results=results)

    @app.post("/upload")
    def upload():
        course = normalize_course(request.form.get("course", ""))
        if not course or len(course) > 80:
            return page(400, course=course, upload_message="Enter a course name of 1 to 80 characters.")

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
