"""Automated acceptance tests A-H (Section 6 of the task spec).

Usage:
    python tests/make_samples.py          # create synthetic sample documents
    python tests/run_acceptance.py        # run tests, write TEST_RECORD.md

Real OCE documents (optional, run automatically when present):
    tests/oce_samples/              OCE's test documents (any supported type)
    config/terms_oce<NAME>.yaml|txt one run per OCE term list (else terms_drywall.yaml),
                                    e.g. terms_oce.yaml, terms_oce_drywall.txt
    tests/oce_expected<NAME>.csv    optional, checked against the run with the same NAME.
                                    Columns: file,term,location[,method][,note]
                                    location: blank, "page 3", "paragraph 8", "Sheet1!B7"
                                    or a sheet name ("Combined"); method: blank, text or ocr.
                                    term "(none)": the file must have no matches.
Results for the real documents are written to results/oce_samples<NAME>/.

A test is SKIP (not FAIL) only when a sample could not be created because an
optional program is missing (LibreOffice makes the legacy .doc/.xls samples).
The run passes when no test FAILs.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import csv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from docsearch import __version__  # noqa: E402
from docsearch.config import load_config  # noqa: E402
from docsearch.extractors import find_soffice, find_tesseract  # noqa: E402
from docsearch.report import write_all  # noqa: E402
from docsearch.runner import run_search  # noqa: E402

S = os.path.join(ROOT, "tests", "samples")
TERMS = os.path.join(ROOT, "config", "terms_drywall.yaml")
OCE_DIR = os.path.join(ROOT, "tests", "oce_samples")
results = []
oce_section = []


def record(test, name, ok, notes):
    """ok: True = PASS, False = FAIL, None = SKIP (optional program missing)."""
    results.append((test, name, ok, notes))
    print(f"[{status_word(ok)}] {test} - {name}: {notes}")


def status_word(ok):
    return "SKIP" if ok is None else ("PASS" if ok else "FAIL")




def found(rr, file_suffix):
    return [m for m in rr.matches if m.source_file.endswith(file_suffix)]


def expect(matches, expected, key):
    """expected: list of (term, location-value). Returns missing items."""
    have = {(m.term, getattr(m, key)) for m in matches}
    return [e for e in expected if e not in have]


def pkg_hash():
    h = hashlib.sha256()
    pkg = os.path.join(ROOT, "docsearch")
    for n in sorted(os.listdir(pkg)):
        if n.endswith(".py"):
            h.update(open(os.path.join(pkg, n), "rb").read())
    return h.hexdigest()[:16]


def main():
    if not os.path.isdir(S):
        sys.exit("Run tests/make_samples.py first")
    cfg = load_config(TERMS)
    t0 = time.time()

    # ---------------- A - text PDF
    rr = run_search([os.path.join(S, "A_plan_text.pdf")], cfg)
    m = found(rr, "A_plan_text.pdf")
    exp = [("Gypsum Board", 1), ("Type X", 1), ("Metal Stud", 1), ("Deflection Track", 1),
           ("UL Design", 2), ("Shaft Wall", 2), ("Type C", 2), ("Level 5 Finish", 2),
           ("Control Joint", 2), ("Resilient Channel", 2)]
    miss = expect(m, exp, "page")
    ok = not miss and all(x.method == "text" for x in m)
    record("A", "Text PDF search", ok,
           f"{len(m)} matches; {len(exp) - len(miss)}/{len(exp)} expected term+page pairs found"
           + (f"; missing {miss}" if miss else "") + "; e.g. " +
           f"'{m[0].matched_text}' @ {m[0].source_file} {m[0].location}" if m else "no matches")

    # ---------------- B - scanned PDF (OCR)
    rr = run_search([os.path.join(S, "B_plan_scanned.pdf")], cfg)
    m = found(rr, "B_plan_scanned.pdf")
    exp_b = [e for e in exp if e[0] != "Resilient Channel"]  # vertical text needs rotation 90
    miss = expect(m, exp_b, "page")
    fr = rr.files[0]
    confs = [x.ocr_confidence for x in m if x.ocr_confidence is not None]
    ok = not miss and fr.pages_ocr == 2 and all(x.method == "ocr" for x in m)
    record("B", "Scanned plan OCR", ok,
           f"image-only PDF, {fr.pages_ocr} pages OCR'd, {len(m)} matches; "
           f"{len(exp_b) - len(miss)}/{len(exp_b)} expected term+page pairs found"
           + (f"; missing {miss}" if miss else "")
           + (f"; OCR confidence {min(confs):.0f}-{max(confs):.0f}" if confs else ""))
    cfg_rot = load_config(TERMS, {"ocr_rotations": [0, 90]})
    rr = run_search([os.path.join(S, "B_plan_scanned.pdf")], cfg_rot)
    vert = [x for x in rr.matches if x.term == "Resilient Channel" and x.page == 2]
    record("B+", "Scanned plan OCR - vertical text (ocr_rotations [0, 90])", bool(vert),
           f"vertical note found: {vert[0].matched_text!r} @ {vert[0].location}" if vert else "not found")

    # ---------------- C - Word
    for fname, label in (("C_addendum_01.docx", "C"), ("C_addendum_01.doc", "C+")):
        p = os.path.join(S, fname)
        if not os.path.exists(p):
            record(label, f"Word addendum ({fname})", None if fname.endswith(".doc") else False,
                   "sample missing (LibreOffice is needed to create the .doc sample)")
            continue
        rr = run_search([p], cfg)
        m = found(rr, fname)
        terms = {x.term for x in m}
        exp_c = {"Type C", "Spec 09 21 16 Gypsum Board Assemblies", "Resilient Channel", "Abuse Resistant"}
        # .doc without LibreOffice is read by the built-in reader: status "warning", still a pass
        good = ("ok", "warning") if fname.endswith(".doc") else ("ok",)
        ok = exp_c <= terms and rr.files[0].status in good and all(x.context for x in m)
        tbl = next((x for x in m if "table" in x.location), None)
        reader = ""
        if fname.endswith(".doc"):
            reader = ("; read via LibreOffice" if find_soffice({}) else
                      "; read via built-in reader (LibreOffice not installed)")
        record(label, f"Word addendum ({fname})", ok,
               f"no manual conversion{reader}; {len(m)} matches; terms {sorted(terms)}"
               + (f"; e.g. {tbl.term!r} @ {tbl.location}" if tbl else ""))

    # ---------------- D - Excel
    for fname, label in (("D_partition_schedule.xlsx", "D"), ("D_partition_schedule.xls", "D+")):
        p = os.path.join(S, fname)
        if not os.path.exists(p):
            record(label, f"Excel schedule ({fname})", None if fname.endswith(".xls") else False,
                   "sample missing (LibreOffice is needed to create the .xls sample)")
            continue
        rr = run_search([p], cfg)
        m = found(rr, fname)
        exp_d = [("UL Design", "Partition Schedule!C2"), ("UL Design", "Partition Schedule!C3"),
                 ("Shaft Wall", "Partition Schedule!B3"), ("Furring Channel", "Partition Schedule!B4"),
                 ("Level 5 Finish", "Finish Schedule!B2"), ("Abuse Resistant", "Finish Schedule!C2")]
        miss = expect(m, exp_d, "location")
        ok = not miss and all(x.sheet and x.cell for x in m)
        record(label, f"Excel schedule ({fname})", ok,
               f"{len(m)} matches with worksheet + cell; {len(exp_d) - len(miss)}/{len(exp_d)} expected "
               f"cells found" + (f"; missing {miss}" if miss else ""))

    # ---------------- E - mixed set
    rr = run_search([os.path.join(S, "E_mixed_project")], cfg, project="Mixed")
    srcs = {x.source_file for x in rr.matches}
    types = {x.file_type for x in rr.matches}
    ok = {"pdf", "word", "excel"} <= types and len(srcs) == 3 and all(f.status == "ok" for f in rr.files)
    record("E", "Mixed project set", ok,
           f"1 run, {len(rr.files)} files, {len(rr.matches)} matches; sources {sorted(srcs)}")

    # ---------------- F - configurable terms
    h_before = pkg_hash()
    sample = [os.path.join(S, "A_plan_text.pdf"), os.path.join(S, "C_addendum_01.docx")]
    before = run_search(sample, cfg)
    tmp = tempfile.mkdtemp()
    new_terms = os.path.join(tmp, "terms_plus.yaml")
    shutil.copy(TERMS, new_terms)
    with open(new_terms, "a", encoding="utf-8") as fh:
        fh.write("\n  - term: Corner Bead\n    aliases: [Corner Beads]\n")
    after = run_search(sample, load_config(new_terms))
    b = [x for x in before.matches if x.term == "Corner Bead"]
    a = [x for x in after.matches if x.term == "Corner Bead"]
    ok = not b and len({x.source_file for x in a}) == 2 and pkg_hash() == h_before
    record("F", "Configurable search terms", ok,
           f"added 'Corner Bead' to term file only (code hash unchanged {h_before}); "
           f"before: {len(b)} matches, after: {len(a)} matches in "
           f"{sorted({x.source_file + ' ' + x.location for x in a})}")
    txt_cfg = load_config(os.path.join(ROOT, "config", "terms_simple_example.txt"))
    rr = run_search([os.path.join(S, "A_plan_text.pdf")], txt_cfg)
    record("F+", "Plain-text term list (.txt)", len(rr.matches) > 0,
           f"{len(txt_cfg.terms)} terms from .txt file, {len(rr.matches)} matches")

    # ---------------- G - no match
    files = [os.path.join(S, "G_electrical_only.pdf"), os.path.join(S, "G_minutes_no_terms.docx")]
    rr = run_search(files, cfg)
    ok = not rr.matches and all(f.status == "ok" and f.match_count == 0 and
                                "No matching terms found" in f.message for f in rr.files)
    record("G", "No-match handling", ok,
           "; ".join(f"{f.source_file}: status={f.status}, '{f.message}'" for f in rr.files))

    # ---------------- H - repeatability via the documented CLI command
    out1, out2 = os.path.join(tmp, "run1"), os.path.join(tmp, "run2")
    inputs, h_note = [S], "full sample set"
    cmd = [sys.executable, "-m", "docsearch", "-q", "-t", TERMS, "-p", "Repeat"] + inputs
    r1 = subprocess.run(cmd + ["-o", out1], cwd=ROOT, capture_output=True, text=True,
                        encoding="utf-8", errors="replace")
    r2 = subprocess.run(cmd + ["-o", out2], cwd=ROOT, capture_output=True, text=True,
                        encoding="utf-8", errors="replace")

    def key(path):
        d = json.load(open(os.path.join(path, "results.json"), encoding="utf-8"))
        return sorted((m["term"], m["source_file"], m["location"], m["matched_text"]) for m in d["matches"])
    same = r1.returncode == 0 and r2.returncode == 0 and key(out1) == key(out2)
    outputs = all(os.path.exists(os.path.join(out1, f)) for f in ("results.xlsx", "matches.csv", "results.json"))
    record("H", "Repeatability / handoff (CLI)", same and outputs,
           f"two clean CLI runs over {h_note} -> identical results ({len(key(out1))} matches); "
           f"xlsx/csv/json written" if same else f"exit codes {r1.returncode}/{r2.returncode}: {r1.stderr[-300:]}")

    run_oce_samples()

    write_record(time.time() - t0)
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if all(r[2] is not False for r in results) else 1


def oce_runs():
    """[(name, term_file, expected_csv_or_None)] for every config/terms_oce*.yaml|yml|txt."""
    cfg = os.path.join(ROOT, "config")
    runs = []
    for n in sorted(os.listdir(cfg)):
        base, ext = os.path.splitext(n)
        if base.startswith("terms_oce") and ext.lower() in (".yaml", ".yml", ".txt"):
            name = base[len("terms_oce"):]
            exp = os.path.join(ROOT, "tests", f"oce_expected{name}.csv")
            runs.append((name, os.path.join(cfg, n), exp if os.path.exists(exp) else None))
    return runs or [("", TERMS, None)]


def location_ok(m, loc):
    return (not loc or m.location == loc or m.location.startswith(loc + " ")
            or m.location.startswith(loc + "!"))


def check_expected(rr, path, label):
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    miss = []
    for r in rows:
        f, t = r.get("file", "").strip(), r.get("term", "").strip()
        loc, method = r.get("location", "").strip(), r.get("method", "").strip().lower()
        if t.lower() == "(none)":
            fr = [x for x in rr.files if x.source_file.endswith(f)]
            if not fr or fr[0].status == "error" or fr[0].match_count:
                miss.append(f"{f}: expected no matches, got "
                            + (f"{fr[0].match_count}" if fr else "file not found"))
            continue
        hit = [m for m in rr.matches if m.source_file.endswith(f) and m.term.lower() == t.lower()
               and location_ok(m, loc) and (not method or m.method == method)]
        if not hit:
            miss.append(f"{f} / {t}" + (f" / {loc}" if loc else "") + (f" / {method}" if method else ""))
    record("OCE", f"Expected results in {os.path.relpath(path, ROOT)} ({label})", not miss,
           f"{len(rows) - len(miss)}/{len(rows)} expected rows confirmed"
           + (f"; missing: {'; '.join(miss)}" if miss else ""))


def run_oce_samples():
    """Run OCE's real test documents when tests/oce_samples/ has files."""
    global oce_section
    if not os.path.isdir(OCE_DIR) or not any(
            not n.startswith(".") for _r, _d, ns in os.walk(OCE_DIR) for n in ns):
        print("\n(no files in tests/oce_samples/ - real-document run skipped)")
        oce_section.append("Not run yet: `tests/oce_samples/` is empty or missing.")
        return
    for name, terms, expected in oce_runs():
        label = os.path.basename(terms)
        print(f"\n--- OCE real documents ({label}) ---")
        rr = run_search([OCE_DIR], load_config(terms), project=f"OCE samples - {label}",
                        progress=lambda msg: print(msg, flush=True))
        out = os.path.join(ROOT, "results", f"oce_samples{name}")
        write_all(rr, out, ("xlsx", "csv", "json"))
        oce_section += [f"### Term file `{os.path.relpath(terms, ROOT)}` ({len(rr.terms)} terms)", "",
                        f"- Files: {len(rr.files)}, matches: {len(rr.matches)}, time: {rr.seconds}s. "
                        f"Full results: `{os.path.relpath(out, ROOT)}/results.xlsx`",
                        "", "| File | Status | Matches | OCR pages | Message |", "|---|---|---|---|---|"]
        for f in rr.files:
            oce_section.append(f"| {f.source_file} | {f.status} | {f.match_count} | {f.pages_ocr} | "
                               f"{f.message.replace('|', '/')} |")
        found_terms = {m.term for m in rr.matches}
        missing_terms = [t for t in rr.terms if t not in found_terms]
        if missing_terms:
            oce_section += ["", f"Terms not found in any OCE document: {', '.join(map(str, missing_terms))}"]
        oce_section.append("")
        if expected:
            check_expected(rr, expected, label)
        errors = [f for f in rr.files if f.status == "error"]
        record("OCE", f"Real documents read without errors ({label})", not errors,
               "; ".join(f"{f.source_file}: {f.message}" for f in errors) or f"{len(rr.files)} files read")


def write_record(seconds):
    import pymupdf
    try:
        tver = subprocess.run([find_tesseract({}) or "tesseract", "--version"],
                              capture_output=True, text=True).stdout.splitlines()[0]
    except Exception:
        tver = "not found"
    lines = [
        "# Test Record - OCE Document Search & OCR Module",
        "",
        f"- Date: {time.strftime('%Y-%m-%d %H:%M')}",
        f"- Module version: {__version__}",
        f"- Environment: {platform.system()} {platform.release()}, Python {platform.python_version()}, "
        f"PyMuPDF {pymupdf.VersionBind}, {tver}, LibreOffice: {'yes' if find_soffice({}) else 'no'}",
        "- Test documents A-H: synthetic samples generated by `tests/make_samples.py` "
        "(24x18 in plan sheets, image-only scan with skew/blur/noise, Word addendum, Excel schedule).",
        f"- Total time: {seconds:.1f}s",
        "",
        "| Test | Description | Result | Notes |",
        "|---|---|---|---|",
    ]
    for t, name, ok, notes in results:
        lines.append(f"| {t} | {name} | {status_word(ok)} | {notes.replace('|', '/')} |")
    lines += ["", "Tests marked `+` are extra coverage beyond the required A-H "
              "(legacy .doc/.xls, vertical text, .txt term list). "
              "SKIP = a sample could not be created because LibreOffice is not installed "
              "(it makes the legacy .doc/.xls samples); it is not a failure of the required tests.",
              "", "## OCE real test documents", ""] + oce_section
    path = os.path.join(ROOT, "TEST_RECORD.md")
    previous = ""
    if os.path.exists(path):
        old = open(path, encoding="utf-8").read().split("\n## Previous run", 1)[0].strip()
        old = old.replace("# Test Record - OCE Document Search & OCR Module", "", 1).strip()
        previous = "\n\n## Previous run (kept for comparison)\n\n" + old.replace("\n## ", "\n### ") + "\n"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n" + previous)
    print("\nWrote TEST_RECORD.md")


if __name__ == "__main__":
    sys.exit(main())
