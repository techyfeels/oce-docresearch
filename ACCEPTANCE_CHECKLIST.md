# Acceptance Checklist - OCE Document Search & OCR Module

Follows Section 6 of the task specification. Each test can be done in a few minutes
once the module is installed. Fill in Pass/Fail and notes, then return this sheet.

- Tester: ______________________  Date: ____________
- Computer / Windows version: ______________________
- Module version: 1.0.0

## Step 0 - Install (this is also Test H)

1. Install **Python** and **Tesseract OCR**, and preferably **LibreOffice** (README section 1).
2. Double-click **`install.bat`**. It installs the Python packages and runs the check.
   You can rerun the check at any time with **`check_install.bat`**.
3. The check must end with `READY`. Every `[MISSING]` line says what to install.
   `[INFO]` lines are optional.
4. Run the built-in sample tests in Command Prompt from this folder:

   ```bat
   python tests\make_samples.py
   python tests\run_acceptance.py
   ```

   Expected: tests A-H show `PASS`. A `SKIP` line only means a legacy `.doc`/`.xls`
   sample could not be created because LibreOffice is not installed. It is not a failure.

## Step 1 - Prepare OCE's test material

| Item | Where to put it |
|---|---|
| Test documents (plans, addenda, schedules) | `tests\oce_samples\` |
| Search-term list | `config\terms_oce.yaml` (copy `config\terms_drywall.yaml` and edit it) |
| Optional: list of matches that must be found | `tests\oce_expected.csv` (format in README section 4) |

Then either run `python tests\run_acceptance.py` (checks everything and writes
`TEST_RECORD.md`), or search any folder by hand:

```bat
python -m docsearch -t config\terms_oce.yaml -o results\Check -p "Check" tests\oce_samples
```

and open `results\Check\results.xlsx`. Its **Matches** sheet lists every hit with
term, file, location and surrounding text. Its **Files** sheet lists the status of
each file. Its **Summary** sheet shows counts per term and terms not found.

## Step 2 - Tests

| Test | What to do | What to check | Pass/Fail | Notes |
|---|---|---|---|---|
| **A - Text PDF search** | Search a text-based plan PDF that contains known terms. | Expected terms are listed; `source_file` and `page` are correct. | [ ] Pass [ ] Fail | |
| **B - Scanned plan OCR** | Search a scanned/image-only plan PDF with known readable terms. | Expected terms are listed with `method` = `ocr`, correct file and page. | [ ] Pass [ ] Fail | |
| **C - Word addendum** | Search a `.docx` addendum as it was received (no conversion). | Expected terms listed; `location` (paragraph/table + heading) and `context` let you find the text. | [ ] Pass [ ] Fail | |
| **D - Excel schedule** | Search an `.xlsx` workbook as received. | Expected terms listed with worksheet and cell (e.g. `Schedule!C7`) and the full row as context. | [ ] Pass [ ] Fail | |
| **E - Mixed project set** | Put at least one PDF and one Word/Excel file in one folder and search the folder once. | Matches from both file types appear in the same `results.xlsx`, each with its own correct source file. | [ ] Pass [ ] Fail | |
| **F - Configurable terms** | Add a new term to `config\terms_oce.yaml` (e.g. `- term: Corner Bead`) and rerun. No code change. | The new term appears in the results (or under "terms not found" if it is not in the documents). | [ ] Pass [ ] Fail | |
| **G - No-match handling** | Search a supported document that contains none of the terms. | The run completes; the file shows `No matching terms found` in the Files sheet. | [ ] Pass [ ] Fail | |
| **H - Repeatability / handoff** | Install from the README on your own computer (Step 0) and repeat A-G. | Install works from the instructions; results are materially the same as in `TEST_RECORD.md`. | [ ] Pass [ ] Fail | |

## Notes for reviewing OCR results

- OCR reads what is legible on the scan. Very faint, tiny or handwritten text can be
  missed. The `ocr_confidence` column shows how sure the OCR was (0-100).
- If small text is missed, rerun with `--dpi 400`. For vertical notes, add
  `--rotations 0,90`.
- Please report any expected term that is missed or misread (file, page, term). It will
  be tuned before acceptance, as Section 8 of the specification provides.
