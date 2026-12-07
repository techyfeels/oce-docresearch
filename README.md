# OCE Document Search & OCR Module

A standalone module that reads construction project documents, searches them for a
configurable list of terms, and reports each match with its source file, location
and surrounding text so it can be checked.

| Input | How it is read | Location reported |
|---|---|---|
| PDF with a text layer | Text read directly | page number, sheet region (e.g. `bottom-right`), bounding box |
| Scanned or image-only PDF | OCR with Tesseract | page number, sheet region, bounding box, OCR confidence |
| Mixed PDF (vector text plus scanned areas) | Both: text first, then OCR on the image areas (no duplicates) | same as above |
| Word `.docx` | Read directly | paragraph number with nearest heading, or table/row/column; headers and footers |
| Word `.doc` (legacy) | Converted automatically with LibreOffice; without LibreOffice, a built-in reader extracts the text | with LibreOffice: same as `.docx`. Built-in reader: paragraph number (table rows as `a \| b \| c`) |
| Excel `.xlsx` / `.xlsm` / `.xls` | Read directly (cell values) | `Worksheet!Cell`, plus the full row as context |
| `.txt` / `.csv` | Read directly | line number / row, column and column header |

Out of scope (per the task spec): email intake, ClickUp/Outlook integration, wiring to
other OCE modules, a user interface, and estimating decisions.

---

## 1. Install

### Windows (intended environment)

1. **Python 3.10 or newer**: install from https://www.python.org/downloads/ and tick
   **"Add python.exe to PATH"** during setup.
2. **Tesseract OCR** (needed for scanned PDFs): install the 64-bit Windows build from
   https://github.com/UB-Mannheim/tesseract/wiki and keep the default folder
   `C:\Program Files\Tesseract-OCR\`. The module finds it there automatically.
3. **LibreOffice** (recommended, for legacy Word `.doc` files): https://www.libreoffice.org/download/.
   It is found automatically in its default folder. Without it, `.doc` files are still
   searched with a built-in reader, but only as plain text (no heading or table cell in
   the location) and the file is marked `WARN` in the report.
4. **Double-click `install.bat`** in this folder. It installs the Python packages and
   then runs the installation check.

   (Same thing by hand in Command Prompt: `python -m pip install -r requirements.txt`)

### macOS / Linux

```bash
# macOS:  brew install tesseract   (for .doc: brew install --cask libreoffice)
# Ubuntu: sudo apt install tesseract-ocr   (optional: libreoffice-writer)
python3 -m pip install -r requirements.txt
```

### Check the install

**Windows:** double-click `check_install.bat`. **Any system:** `python -m docsearch --check`.

It prints one line per requirement:

```
  [OK     ] Python 3.12.4 (64-bit)
  [OK     ] PyMuPDF 1.24.10 - PDF reading
  ...
  [MISSING] Tesseract OCR (needed for scanned PDFs) - install from https://github.com/UB-Mannheim/tesseract/wiki ...
  [INFO   ] LibreOffice not found (optional) - .doc files are still read with the built-in reader ...
  [OK     ] term file config/terms_drywall.yaml - 21 terms

NOT READY: 1 problem(s) above. Fix the [MISSING] lines, then run this check again.
```

- `[MISSING]` must be fixed. Each line says how.
- `[INFO]` is optional.
- It also runs a small OCR test and checks every term file in `config\` for typing
  errors (with the line number).
- When it ends with `READY`, the module can be used.

### Run the acceptance tests on the sample documents

```bash
python tests/make_samples.py      # creates sample plans/addenda in tests/samples
python tests/run_acceptance.py    # runs acceptance tests A-H and writes TEST_RECORD.md
```

All required tests (A-H) should show `PASS`. `SKIP` means a sample could not be
created because LibreOffice is not installed (it makes the legacy `.doc`/`.xls`
samples); it is not a failure. The script ends with exit code 0 when no test shows `FAIL`.

The step-by-step acceptance procedure for OCE is in `ACCEPTANCE_CHECKLIST.md`.

---

## 2. Run

```bash
python -m docsearch --terms config/terms_drywall.yaml --out results/ProjectA --project "Project A"  "C:\Bids\ProjectA"
```

- Inputs can be any mix of files and folders. Folders are searched recursively, so
  plans and addenda for one project can sit together in one folder.
- Unsupported files (images, .dwg, ...) are listed as `SKIP` and do not stop the run.
- A broken or password-protected file is listed as `ERR`. The other files are still processed.

**Windows shortcut:** drag a project folder onto `run_search.bat`. Results go to
`results\<folder name>\`. The term file it uses is set on the `set "TERMS=..."` line at
the top of `run_search.bat` (default `config\terms_drywall.yaml`); change that line to
use another list, e.g. `config\terms_oce.yaml`.

### Options

| Option | Meaning |
|---|---|
| `-t, --terms` | Search-term file (`.yaml` or `.txt`). Required. |
| `-o, --out` | Output folder (default `results`) |
| `-p, --project` | Project name shown in the report |
| `--ocr auto/always/never` | `auto` (default) runs OCR only on pages without usable text or that are mostly images |
| `--dpi 300` | OCR resolution. Higher can help small text but is slower. |
| `--rotations 0,90` | Also read vertical text: 90 = reads bottom-to-top, 270 = top-to-bottom |
| `--formats xlsx,csv,json` | Which outputs to write |

### Output

| File | Contents |
|---|---|
| `results.xlsx` | **Summary** (counts per term, files with no matches, terms not found), **Matches** (filterable), **Files** (status of each file) |
| `matches.csv` | One row per match. Opens in Excel or Google Sheets. |
| `results.json` | Full structured result, for later connection to other OCE modules |

Each match includes: `term`, `matched_text`, `source_file`, `file_type`, `location`,
`page`, `sheet`, `cell`, `row`, `method` (text / ocr / converted), `ocr_confidence`,
`page_region`, `bbox` (PDF points, measured from top-left), and `context` (the
surrounding text with the hit marked as `[[...]]`).

A file with no matches is reported as `No matching terms found`. This is not an error.

Every field, value and location format is described in `OUTPUT_SCHEMA.md`.

---

## 3. Change the search terms (no code changes)

Edit `config/terms_drywall.yaml`:

```yaml
terms:
  - term: Gypsum Board                 # name shown in results
    aliases: [GYP BD, GWB, Drywall]    # other spellings that count as this term
  - term: Corner Bead                  # add new terms like this
  - term: UL Design
    regex: ['UL\s*(?:DESIGN|DES\.?)?\s*[UVWL]\s*\d{3}\b']   # optional, advanced
```

If YAML is inconvenient, a plain `.txt` list also works (see `config/terms_simple_example.txt`):

```
Gypsum Board = GYP BD | GWB | Drywall
Type X
```

To search a different trade, make another term file (e.g. `terms_framing.yaml`) and
pass it with `--terms`.

Matching rules (can be changed under `settings:` in the YAML file):
- not case-sensitive, and matches whole words only (`GWB` does not match inside `GWBX`)
- `flexible_separators`: `GYP BD` also matches `GYP. BD.`, `GYP-BD` and `GYPBD`.
  This helps with abbreviations and OCR noise.
- `allow_plurals`: `Metal Stud` also matches `Metal Studs`
- line breaks inside a phrase are ignored

### Other settings

| Setting | Default | Notes |
|---|---|---|
| `ocr_mode` | `auto` | `auto` / `always` / `never` |
| `ocr_dpi` | `300` | Automatically reduced on very large sheets to stay under `ocr_max_pixels` |
| `ocr_rotations` | `[0]` | `[0, 90]` also reads vertical text (about 2x slower for OCR) |
| `ocr_psm` | `11` | Tesseract page mode. 11 (sparse text) works best on drawings. |
| `ocr_min_confidence` | `30` | OCR words below this confidence are ignored |
| `min_text_chars` | `50` | In `auto` mode, a PDF page with less native text than this is OCR'd |
| `image_coverage_ocr` | `0.5` | ...and so is a page whose images cover at least half of the sheet |
| `tesseract_cmd` / `libreoffice_cmd` | auto | Set these only if the programs are installed in a non-default folder |

---

## 4. Test with OCE's own documents

1. Put the documents in `tests/oce_samples/` (any mix of supported files, sub-folders allowed).
2. Put the search-term list in `config/terms_oce.yaml` (same format as `terms_drywall.yaml`).
   If it is missing, `terms_drywall.yaml` is used.
3. Optional: list the matches that must be found in `tests/oce_expected.csv`:

   ```csv
   file,term,location
   A101_Floor_Plan.pdf,Type X,page 3
   Addendum_02.docx,Level 5 Finish,
   Door_Schedule.xlsx,UL Design,Schedule!C7
   ```

   `location` may be left blank (any location counts).
4. Run `python tests/run_acceptance.py`. The real documents are searched after tests A-H,
   results go to `results/oce_samples/`, and a summary is added to `TEST_RECORD.md`.
   Each missing expected match is listed by file and term.

---

## 5. Use from Python (for later integration)

```python
from docsearch.runner import run_search
from docsearch.report import to_dict

rr = run_search(["C:/Bids/ProjectA"], "config/terms_drywall.yaml", project="Project A")
data = to_dict(rr)          # plain dict: summary, files, matches
```

---

## 6. Known limits

- OCR quality depends on scan quality. Faint, very small, handwritten or heavily
  overlapping text on drawings can be missed or misread. Check `ocr_confidence` and
  `context`, and use `--dpi 400` for small text.
- Vertical text on scans is read only when `ocr_rotations` includes 90 or 270.
  Vertical text in PDFs with a text layer is always read.
- Excel: the last saved cell value is searched (not formula text). Text boxes and
  charts inside Office files are not searched.
- A phrase split across two spreadsheet cells is not matched as one phrase.
- Legacy `.doc` without LibreOffice: text only. The location is a paragraph number,
  table rows appear as `a | b | c`, and text boxes are not read. Word 6/95 files and
  password-protected files are reported as `ERR`.

## 7. Project layout

```
docsearch/           module source
  cli.py             command line
  runner.py          run_search(): file discovery, per-file error isolation
  extractors.py      PDF/OCR, Word, Excel, text, CSV readers
  doc_reader.py      built-in legacy .doc reader (used when LibreOffice is missing)
  check.py           installation check (python -m docsearch --check)
  search.py          term matching, context, location
  report.py          xlsx / csv / json / console output
  config.py          term file loading + settings
config/              search-term files
tests/               sample generator + acceptance tests A-H
  oce_samples/       put OCE's real test documents here
TEST_RECORD.md       latest acceptance test results (previous run kept below it)
ACCEPTANCE_CHECKLIST.md  step-by-step acceptance procedure for OCE (tests A-H)
OUTPUT_SCHEMA.md     output fields and formats (results.json / matches.csv / results.xlsx)
requirements.txt     dependencies
run_search.bat       Windows drag-and-drop launcher
install.bat          Windows: install Python packages + run the check
check_install.bat    Windows: installation check only
```
