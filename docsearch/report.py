"""Write run results: CSV, JSON, Excel workbook, and a console summary."""
from __future__ import annotations

import csv
import json
import os
from collections import Counter

from .runner import RunResult

MATCH_COLUMNS = ["term", "matched_text", "source_file", "file_type", "location", "page",
                 "sheet", "cell", "row", "method", "ocr_confidence", "page_region", "bbox", "context"]
FILE_COLUMNS = ["source_file", "file_type", "status", "message", "units_scanned",
                "pages_ocr", "match_count", "warnings"]


def to_dict(rr: RunResult) -> dict:
    return {
        "project": rr.project,
        "module_version": rr.version,
        "started": rr.started,
        "seconds": rr.seconds,
        "term_file": rr.term_file,
        "terms": rr.terms,
        "summary": {
            "files_processed": sum(1 for f in rr.files if f.status in ("ok", "warning")),
            "files_with_errors": sum(1 for f in rr.files if f.status == "error"),
            "total_matches": len(rr.matches),
            "files_with_no_matches": rr.no_match_files,
            "matches_by_term": dict(Counter(m.term for m in rr.matches)),
            "terms_not_found": [t for t in rr.terms if t not in {m.term for m in rr.matches}],
        },
        "files": [f.to_dict() for f in rr.files],
        "matches": [m.to_dict() for m in rr.matches],
    }


def write_json(rr: RunResult, path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(to_dict(rr), fh, indent=2, ensure_ascii=False)


def write_csv(rr: RunResult, path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=MATCH_COLUMNS, extrasaction="ignore")
        w.writeheader()
        for m in rr.matches:
            w.writerow(m.to_dict())


def write_xlsx(rr: RunResult, path: str) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    bold = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1F3864")

    def header(ws, cols, widths):
        ws.append(cols)
        for i, c in enumerate(ws[1], 1):
            c.font, c.fill = bold, fill
            ws.column_dimensions[get_column_letter(i)].width = widths.get(cols[i - 1], 14)
        ws.freeze_panes = "A2"

    d = to_dict(rr)
    ws = wb.active
    ws.title = "Summary"
    rows = [
        ("Project", rr.project), ("Run started", rr.started), ("Duration (s)", rr.seconds),
        ("Term file", rr.term_file), ("Module version", rr.version),
        ("Files processed", d["summary"]["files_processed"]),
        ("Files with errors", d["summary"]["files_with_errors"]),
        ("Total matches", d["summary"]["total_matches"]),
        ("Files with no matches", ", ".join(d["summary"]["files_with_no_matches"]) or "-"),
        ("Terms not found anywhere", ", ".join(d["summary"]["terms_not_found"]) or "-"),
    ]
    for r in rows:
        ws.append(r)
    ws.append(())
    ws.append(("Term", "Matches"))
    for t in rr.terms:
        ws.append((t, d["summary"]["matches_by_term"].get(t, 0)))
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 80
    for c in ws["A"]:
        c.font = Font(bold=True)

    ws = wb.create_sheet("Matches")
    header(ws, MATCH_COLUMNS, {"term": 22, "matched_text": 22, "source_file": 32, "location": 34,
                               "context": 90, "bbox": 18, "page_region": 14})
    for m in rr.matches:
        md = m.to_dict()
        ws.append([md[c] for c in MATCH_COLUMNS])
    for row in ws.iter_rows(min_row=2):
        row[-1].alignment = Alignment(wrap_text=True, vertical="top")
    if rr.matches:
        ws.auto_filter.ref = ws.dimensions

    ws = wb.create_sheet("Files")
    header(ws, FILE_COLUMNS, {"source_file": 36, "message": 40, "warnings": 60})
    for f in rr.files:
        fd = f.to_dict()
        fd["warnings"] = "; ".join(fd["warnings"])
        ws.append([fd[c] for c in FILE_COLUMNS])
    wb.save(path)


def write_all(rr: RunResult, out_dir: str, formats=("xlsx", "csv", "json")) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    paths = {}
    if "json" in formats:
        paths["json"] = os.path.join(out_dir, "results.json")
        write_json(rr, paths["json"])
    if "csv" in formats:
        paths["csv"] = os.path.join(out_dir, "matches.csv")
        write_csv(rr, paths["csv"])
    if "xlsx" in formats:
        paths["xlsx"] = os.path.join(out_dir, "results.xlsx")
        write_xlsx(rr, paths["xlsx"])
    return paths


def console_summary(rr: RunResult) -> str:
    lines = [f"Project: {rr.project}   Terms: {len(rr.terms)}   Time: {rr.seconds}s", ""]
    for f in rr.files:
        flag = {"ok": "OK  ", "warning": "WARN", "error": "ERR ", "skipped": "SKIP"}[f.status]
        extra = f" (OCR pages: {f.pages_ocr})" if f.pages_ocr else ""
        lines.append(f"  [{flag}] {f.source_file}: {f.message}{extra}")
        for w in f.warnings:
            lines.append(f"         ! {w}")
    lines.append("")
    if rr.matches:
        lines.append(f"Total matches: {len(rr.matches)}")
        for term, n in Counter(m.term for m in rr.matches).most_common():
            lines.append(f"  {n:5d}  {term}")
    else:
        lines.append("No matching terms were found in any file.")
    return "\n".join(lines)
