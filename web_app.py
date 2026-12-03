from contextlib import closing
from pathlib import Path
import sqlite3

from flask import Flask, render_template, request

from course_search import DEFAULT_DB, search


def create_app(database_path: str | Path = DEFAULT_DB) -> Flask:
    app = Flask(__name__)
    database = Path(database_path).resolve()

    @app.get("/")
    def home():
        query = request.args.get("q")
        index_exists = database.is_file()
        results = []
        error = None
        status = 200

        if query is not None and index_exists:
            try:
                with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
                    results = search(db, query)
            except ValueError as exception:
                error = str(exception)
                status = 400
            except sqlite3.Error:
                app.logger.exception("Could not read the PDF search index")
                error = "The search index could not be read. Check that it opens from the terminal."
                status = 503

        return render_template(
            "search.html", query=query, results=results, index_exists=index_exists, error=error
        ), status

    return app
