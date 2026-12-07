"""Command-line interface.

Example:
    python -m docsearch --terms config/terms_drywall.yaml --out results/ProjectA  docs/ProjectA
"""
from __future__ import annotations

import argparse
import sys

from . import __version__
from .config import load_config
from .report import console_summary, write_all
from .runner import run_search


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="docsearch",
        description="OCE Document Search & OCR - search project documents for configured terms.")
    ap.add_argument("inputs", nargs="+", help="Files and/or folders to search (folders are scanned recursively)")
    ap.add_argument("-t", "--terms", required=True, help="Search-term file (.yaml or .txt)")
    ap.add_argument("-o", "--out", default="results", help="Output folder (default: results)")
    ap.add_argument("-p", "--project", default="", help="Project name shown in the report")
    ap.add_argument("--formats", default="xlsx,csv,json", help="Comma list of xlsx,csv,json")
    ap.add_argument("--ocr", choices=["auto", "always", "never"], help="Override ocr_mode")
    ap.add_argument("--dpi", type=int, help="Override ocr_dpi")
    ap.add_argument("--rotations", help="Override ocr_rotations, e.g. 0,90")
    ap.add_argument("-q", "--quiet", action="store_true", help="Only print the summary")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    a = ap.parse_args(argv)

    overrides = {"ocr_mode": a.ocr, "ocr_dpi": a.dpi,
                 "ocr_rotations": [int(x) for x in a.rotations.split(",")] if a.rotations else None}
    try:
        cfg = load_config(a.terms, overrides)
    except Exception as e:
        print(f"ERROR in search-term file: {e}", file=sys.stderr)
        return 2

    progress = None if a.quiet else (lambda msg: print(msg, flush=True))
    rr = run_search(a.inputs, cfg, project=a.project, progress=progress)
    paths = write_all(rr, a.out, tuple(f.strip() for f in a.formats.split(",") if f.strip()))
    print()
    print(console_summary(rr))
    print()
    for k, p in paths.items():
        print(f"Wrote {k.upper()}: {p}")
    return 1 if any(f.status == "error" for f in rr.files) else 0


if __name__ == "__main__":
    sys.exit(main())
