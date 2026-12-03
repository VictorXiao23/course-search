# Course Search

Course Search is a local app for searching lecture slides, notes, and other course materials. You can search from your browser or terminal and open the original file from a browser result.

## Run locally

Use Python 3.11 or newer with SQLite FTS5. From the repository root, run the setup commands once.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Start the web app.

```sh
.venv/bin/python -m flask --app web_app run --port 8000
```

Open [Course Search](http://127.0.0.1:8000/). Press Ctrl+C in the terminal to stop the server.

## Upload and search

1. Choose `UGBA 104` from the **Course** dropdown or select **Add a new course…** to create a course.
2. Drop `examples/ugba104-sample.pdf` into the upload area or choose it with the file picker. Click **Upload and index**.
3. Select `UGBA 104` under **Search in** and search for `shadow price`. The sample should appear on page 3 with a snippet. Click **Open original PDF** to open that page.

You can upload one file at a time, up to 25 MiB. Choose **All courses** to search across the entire index, or select one course to see only its matches. Each result shows its assigned course.

| Format | Result location | Original file |
| --- | --- | --- |
| PDF (`.pdf`) | Page | Opens at the matching page |
| UTF-8 text and Markdown (`.txt`, `.md`) | Line | Opens as plain text |
| PowerPoint (`.pptx`) | Slide | Downloads the original |
| Word (`.docx`) | Body paragraph | Downloads the original |

## Terminal commands

```sh
.venv/bin/python course_search.py index examples/ugba104-sample.pdf --course "UGBA 104"
.venv/bin/python course_search.py search "shadow price"
.venv/bin/python extract_pdf.py examples/ugba104-sample.pdf 3
```

`index` accepts the same formats as the browser upload. `search` uses the same index as the browser, and `extract_pdf.py` prints the text from a single PDF page. Put `--db PATH` before `index` or `search` to use a separate database.

## Search and storage

Flask serves the browser interface. SQLite FTS5 looks for all query terms in the same indexed page, slide, line, or paragraph. It uses BM25 to rank the results by term frequency, term rarity, and text length, then returns up to three matches with snippets. [SQLite FTS5 reference](https://www.sqlite.org/fts5.html)

Courses, originals, and the search index are saved in `course_search.db` in the directory where you start the app. The database stays on disk when the server stops and is ignored by Git. Course Search detects duplicates by file contents within each course.

If an older result says **Original file unavailable**, run `course_search.py index` on the same PDF without `--course` to attach the original to its existing unassigned entry.
