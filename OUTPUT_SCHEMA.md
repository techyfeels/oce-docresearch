# Output Schema - OCE Document Search & OCR Module

**Status: DRAFT FOR AGREEMENT.** Once OCE agrees, this schema is kept stable so later
modules can rely on it.

- Part A describes what module version 1.0.0 **produces today**.
- Part B lists **proposals** that are not OCE decisions yet. Please accept, change or reject each one.

Every run writes three files to the output folder, all with the same content:

| File | For | Contents |
|---|---|---|
| `results.json` | other OCE modules / software | Everything: run info, summary, every file, every match |
| `matches.csv` | spreadsheets, quick filtering | One row per match (the match fields below) |
| `results.xlsx` | people reviewing the results | Sheets **Summary**, **Matches**, **Files** |

---

## Part A - Current schema (module version 1.0.0)

### A1. `results.json`, top level

| Field | Type | Meaning | Example |
|---|---|---|---|
| `project` | text | Project name given with `--project` (empty if none) | `"Riverside Elementary"` |
| `module_version` | text | Version of the module that produced the file | `"1.0.0"` |
| `started` | text | Local start time, `YYYY-MM-DD HH:MM:SS` | `"2026-12-07 11:23:11"` |
| `seconds` | number | Run duration in seconds | `2.6` |
| `term_file` | text | Full path of the search-term file used | `"C:\\OCE\\config\\terms_oce.yaml"` |
| `terms` | list of text | Every term name searched, in term-file order | `["gypsum board", "drywall", ...]` |
| `summary` | object | Totals, see A2 | |
| `files` | list of objects | One entry per input file, see A3 | |
| `matches` | list of objects | One entry per match, see A4 | |

### A2. `summary`

| Field | Type | Meaning |
|---|---|---|
| `files_processed` | number | Files read successfully (status `ok` or `warning`) |
| `files_with_errors` | number | Files that could not be read (status `error`) |
| `total_matches` | number | Number of entries in `matches` |
| `files_with_no_matches` | list of text | Files read successfully that contain none of the terms |
| `matches_by_term` | object: term → number | Match count per term (terms with 0 matches are left out) |
| `terms_not_found` | list of text | Terms with no match in any file |

### A3. `files[]`, one per input file

| Field | Type | Meaning | Example |
|---|---|---|---|
| `source_file` | text | File name, with its sub-folder path (`/` separator) relative to the input folder | `"Addenda/Addendum_02.docx"` |
| `file_type` | text | `pdf`, `word`, `excel`, `text`, `csv` | `"word"` |
| `status` | text | `ok`, `warning` (read, see `warnings`), `error` (not read), `skipped` (unsupported type) | `"ok"` |
| `message` | text | Short result, e.g. `"8 match(es)"`, `"No matching terms found"` or the error reason | |
| `units_scanned` | number | Pieces of text read (pages, paragraphs, cells or lines) | `10` |
| `pages_ocr` | number | PDF pages read with OCR (0 for other types) | `2` |
| `match_count` | number | Matches found in this file | `8` |
| `warnings` | list of text | Notes such as "legacy .doc read with the built-in reader..." | `[]` |

A file with no matches has `status` `ok`, `match_count` 0 and the message
`No matching terms found`. That is a normal result, not an error.

### A4. `matches[]`, one per match (also the columns of `matches.csv` and the Matches sheet)

| Field | Type | Meaning | Example |
|---|---|---|---|
| `term` | text | Term name from the term file (not the alias that matched) | `"gypsum board"` |
| `matched_text` | text | The text actually found in the document | `"GYP. BD"` |
| `source_file` | text | Same as in `files[]` | `"A101_Floor_Plan.pdf"` |
| `file_type` | text | `pdf`, `word`, `excel`, `text`, `csv` | `"pdf"` |
| `location` | text | Human-readable location, see A5 | `"page 3 (top-right)"` |
| `context` | text | Surrounding text; the hit is marked `[[...]]`. For spreadsheets/CSV the whole row is added after `\|\| row:` | `"...5/8\" TYPE X [[GYP. BD]]. ON 3-5/8\"..."` |
| `page` | number or empty | PDF page number, counted from 1 | `3` |
| `sheet` | text or empty | Excel worksheet name | `"Partition Schedule"` |
| `cell` | text or empty | Excel/CSV cell reference | `"C7"` |
| `row` | number or empty | Excel/CSV row, text line, or (.doc without LibreOffice) paragraph number | `7` |
| `method` | text | How the text was read: `text` (direct), `ocr` (scanned page), `text+ocr` (page with both; OCR used for image areas), `converted` (legacy .doc) | `"ocr"` |
| `ocr_confidence` | number or empty | OCR certainty 0-100 for OCR matches (average over the matched words) | `75.0` |
| `bbox` | text or empty | PDF only: box around the match, `x0,y0,x1,y1` in PDF points (1/72 inch) from the top-left corner of the page | `"1556,171,1617,190"` |
| `page_region` | text or empty | PDF only: area of the sheet: `top-left`, `top-center`, `top-right`, `middle-left`, `center`, `middle-right`, `bottom-left`, `bottom-center`, `bottom-right` | `"top-right"` |

"Empty" is `null` in JSON and a blank cell in CSV/Excel.

### A5. `location` formats

| Source | Format | Example |
|---|---|---|
| PDF | `page N (region)`; the PDF's own page label is added when it differs | `page 3 (top-right)`, `page 3 [label A-101] (center)` |
| Word .docx, or .doc with LibreOffice | `paragraph N under "Heading"`, `table T, row R, col C under "Heading"`, or `section S header` / `section S footer` | `table 1, row 2, col 2 under "Changes to Drawings"`, `section 1 footer` |
| Word .doc without LibreOffice | `paragraph N`; header/footer/footnote text as `header/footer/footnote` | `paragraph 4` |
| Excel | `Worksheet!Cell` | `Partition Schedule!C7` |
| CSV | `row R, col C "Column header"` | `row 2, col B "Description"` |
| Text | `line N` | `line 3` |

Paragraph numbers count non-empty paragraphs only.

### A6. Matching behaviour that affects the output

- One text can match several terms. Each is a separate match: "deflection track" is
  reported as **deflection track** and as **track**.
- Matching ignores case and matches whole words only; aliases, plurals and separators
  (`GYP BD` = `GYP. BD.` = `GYP-BD`) are reported under the term name.
- Order of `matches`: by file; inside a file by page, paragraph, cell or line in document
  order; within one page or paragraph, in term-file order (not position on the page).

---

## Part B - Proposals for agreement (recommendations, not OCE decisions)

| # | Proposal | Why | Effect on current output |
|---|---|---|---|
| B1 | Add `"schema_version": "1.0"` at the top of `results.json` | Later modules can check which layout they are reading | One new field; nothing else changes |
| B2 | Change policy: once agreed, fields are only **added**, never renamed or removed, without OCE's approval | Keeps later modules working when this module is improved | None now |
| B3 | Treat `location` as **for people**, and `page`, `sheet`, `cell`, `row`, `bbox` as **for software** | `location` wording may be refined; the separate fields stay fixed | None now; documents the intent |
| B4 | Optionally add a `category` field per match, from the term file (e.g. board, framing, rating) | Lets later modules group results without a separate list | One new field, empty when the term file has no categories |

Please reply with: **agree / change / reject** for each of B1-B4, and anything in Part A
that later modules need in a different form.
