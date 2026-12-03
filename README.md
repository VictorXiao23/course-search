# Course Search

Course Search indexes local course materials and searches them from your terminal or browser.

## Milestone 1 · Extract text from one PDF page

Run these commands from the repository root.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python extract_pdf.py examples/ugba104-sample.pdf 3
```

The output starts with `Page 3 - Shadow price and allowable increase`. Open the sample in a PDF viewer and go to page 3 to compare it with the terminal output. Page 2 is intentionally blank so you can check that a blank page still counts toward the page number.

`extract_page()` opens the file with `PdfReader`, checks the requested number against the document's page count, and subtracts one to get Python's list index. `extract_text()` reads that page's selectable text. The CLI prints the result and reports an error if the page has no extractable text.

## Milestone 2 · Search from the terminal

After installing the dependencies above, run these commands from the repository root.

```sh
.venv/bin/python course_search.py index examples/ugba104-sample.pdf
.venv/bin/python course_search.py search "shadow price"
.venv/bin/python course_search.py index examples/ugba104-sample.pdf
.venv/bin/python course_search.py search "shadow price"
```

Both searches should show one result for `ugba104-sample.pdf` on page 3. The second `index` should report that the PDF is already indexed. You can use the page number with the Milestone 1 command to print the full page.

The index lives in `course_search.db` in the current directory. To use a separate database, put `--db PATH` before the subcommand. Your Python installation needs SQLite with FTS5 enabled.

`index` hashes the PDF bytes, so the same file under a different name still counts as a duplicate. It opens the PDF once to extract every page and writes the filename, hash, and page rows in one transaction. Blank pages still count toward the PDF's physical page numbers. A PDF with no extractable text gets an OCR message.

`search` requires all query terms on the same page and returns up to three matches. SQLite FTS5 ranks them using BM25, which weighs term frequency, term rarity, and page length. FTS5 also chooses a snippet around the matches. [SQLite FTS5 reference](https://www.sqlite.org/fts5.html)

## Milestone 3 · Search in the browser

Run these commands from the repository root.

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python course_search.py index examples/ugba104-sample.pdf
.venv/bin/python -m flask --app web_app run --port 8000
```

Open [Course Search](http://127.0.0.1:8000/) and search for `shadow price`. You should see `ugba104-sample.pdf`, page 3, and a snippet. Press Ctrl+C in the terminal to stop the server.

Flask passes the query to the existing `search()` function and renders the results as HTML. Searches open the same SQLite index as the CLI in read-only mode.

### Upload course materials

Open the browser page and choose a course such as `UGBA 104` from the dropdown. Choose **Add a new course…** to save and select a course before uploading. Drop a file into the upload area or use the file picker, then click **Upload and index**. Each search result shows the filename, its location, and the course if one was assigned. Search currently spans all courses.

| Format | Search location |
| --- | --- |
| PDF (`.pdf`) | Page |
| UTF-8 notes (`.txt`, `.md`) | Line |
| PowerPoint (`.pptx`) | Slide text and tables |
| Word (`.docx`) | Body paragraph, including headings |

For a text demo, save `Allowable increase measures how far a coefficient can rise.` in a file named `optimization.txt`, upload it, and search `coefficient`. The result should point to line 1. Upload the same file to the same course again to see the duplicate message. The terminal `index` command accepts the same formats and an optional `--course "UGBA 104"` argument.

### Open a search result

Click **Open original PDF** to open a PDF at the matching page in your browser. Text and Markdown open as plain text. PowerPoint and Word documents download with their original filename so you can open them in their respective apps.

The original file and its search rows are stored together in SQLite. Duplicate detection uses the file's bytes and normalized course name. PDFs indexed before original files were saved remain searchable. If a result says **Original file unavailable**, run `course_search.py index` on the same PDF without `--course` to attach the bytes to that unassigned result. The existing page rows stay in place.
