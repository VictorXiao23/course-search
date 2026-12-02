# Course Search

Course Search starts with a terminal command for reading a single page of a local PDF.

## Milestone 1 · Extract text from one PDF page

Run these commands from the repository root.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python extract_pdf.py examples/ugba104-sample.pdf 3
```

The output starts with `Page 3 - Shadow price and allowable increase`. Open the sample in a PDF viewer and go to page 3 to compare it with the terminal output. Page 2 is intentionally blank so you can check that a blank page still counts toward the page number.

`extract_page()` opens the file with `PdfReader`, checks the requested number against the document's page count, and subtracts one to get Python's list index. `extract_text()` reads that page's selectable text. The CLI prints the result and reports an error if the page has no extractable text.
