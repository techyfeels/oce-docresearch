"""Installation check: python -m docsearch --check

Prints one line per requirement with [OK], [MISSING] or [INFO] and what to do.
Uses only the standard library at import time, so it still runs (and says
what is missing) when the Python packages are not installed yet.
Exit code: 0 = ready to use, 1 = something required is missing.
"""
from __future__ import annotations

import glob
import importlib
import os
import platform
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IS_WIN = platform.system() == "Windows"

# (import name, pip name, purpose, required)
PACKAGES = [
    ("pymupdf", "PyMuPDF", "PDF reading", True),
    ("pytesseract", "pytesseract", "OCR for scanned PDFs", True),
    ("PIL", "Pillow", "images for OCR", True),
    ("docx", "python-docx", "Word .docx", True),
    ("openpyxl", "openpyxl", "Excel .xlsx and the results.xlsx report", True),
    ("xlrd", "xlrd", "Excel .xls", True),
    ("yaml", "PyYAML", "search-term files", True),
    ("olefile", "olefile", "Word .doc without LibreOffice", True),
    ("reportlab", "reportlab", "creating the sample test documents (tests only)", False),
]

TESSERACT_URL = "https://github.com/UB-Mannheim/tesseract/wiki"
LIBREOFFICE_URL = "https://www.libreoffice.org/download/"


def _line(tag, name, detail=""):
    print(f"  [{tag:<7}] {name}" + (f" - {detail}" if detail else ""))


def run_check() -> int:
    problems = 0
    pip_cmd = ("double-click install.bat" if IS_WIN else
               f"{os.path.basename(sys.executable)} -m pip install -r requirements.txt")
    print("OCE Document Search - installation check\n")

    # Python
    v = sys.version_info
    bits = "64-bit" if sys.maxsize > 2**32 else "32-bit"
    if v >= (3, 10):
        _line("OK", f"Python {v.major}.{v.minor}.{v.micro} ({bits})")
    else:
        problems += 1
        _line("MISSING", f"Python {v.major}.{v.minor} is too old",
              "install Python 3.10 or newer from https://www.python.org/downloads/")

    # Python packages
    missing = []
    for mod, pip_name, purpose, required in PACKAGES:
        try:
            m = importlib.import_module(mod)
            ver = getattr(m, "__version__", None) or getattr(m, "VersionBind", None) or ""
            _line("OK", f"{pip_name} {ver}".strip(), purpose)
        except Exception:
            if required:
                missing.append(pip_name)
                _line("MISSING", pip_name, purpose)
            else:
                _line("INFO", f"{pip_name} not installed", f"only needed for {purpose}")

    if missing:
        problems += 1
        print(f"            -> Fix for the missing Python packages: {pip_cmd}")

    # Tesseract
    from .extractors import find_soffice, find_tesseract

    tess = find_tesseract({})
    if not tess:
        problems += 1
        _line("MISSING", "Tesseract OCR (needed for scanned PDFs)",
              f"install from {TESSERACT_URL} into the default folder"
              + (r" C:\Program Files\Tesseract-OCR" if IS_WIN else "")
              + (" (macOS: brew install tesseract)" if platform.system() == "Darwin" else ""))
    else:
        try:
            out = subprocess.run([tess, "--version"], capture_output=True, text=True, timeout=30)
            ver = (out.stdout or out.stderr).splitlines()[0]
            langs = subprocess.run([tess, "--list-langs"], capture_output=True, text=True, timeout=30)
            has_eng = "eng" in (langs.stdout + langs.stderr).split()
            if has_eng:
                _line("OK", ver, tess)
            else:
                problems += 1
                _line("MISSING", f"{ver}: English language data (eng) not found",
                      "reinstall Tesseract with the English language selected")
        except Exception as e:
            problems += 1
            _line("MISSING", "Tesseract found but does not run", f"{tess}: {e}")

    # OCR smoke test: only when everything it needs is present
    if tess and not {"PyMuPDF", "pytesseract", "Pillow"} & set(missing):
        ok, detail = _ocr_smoke_test(tess)
        if ok:
            _line("OK", "OCR test", detail)
        else:
            problems += 1
            _line("MISSING", "OCR test failed", detail)

    # LibreOffice (optional)
    soffice = find_soffice({})
    if soffice:
        _line("OK", "LibreOffice", f"{soffice} (best quality for legacy .doc)")
    else:
        _line("INFO", "LibreOffice not found (optional)",
              ".doc files are still read with the built-in reader (text only, "
              f"no table positions). For full .doc support install from {LIBREOFFICE_URL}")

    # Search-term files
    if "PyYAML" not in missing:
        from .config import load_config
        for path in sorted(glob.glob(os.path.join(ROOT, "config", "terms_*.*"))):
            if not path.lower().endswith((".yaml", ".yml", ".txt")):
                continue
            rel = os.path.relpath(path, ROOT)
            try:
                cfg = load_config(path)
                _line("OK", f"term file {rel}", f"{len(cfg.terms)} terms")
            except Exception as e:
                problems += 1
                mark = getattr(e, "problem_mark", None)   # YAML errors carry the position
                where = f"line {mark.line + 1}, column {mark.column + 1}: " if mark else ""
                msg = getattr(e, "problem", None) or str(e).splitlines()[0]
                _line("MISSING", f"term file {rel} has an error", f"{where}{msg}")

    print()
    if problems:
        print(f"NOT READY: {problems} problem(s) above. Fix the [MISSING] lines, then run this check again.")
        return 1
    print("READY: the module can be used. Next: python tests/run_acceptance.py, "
          "or drag a project folder onto run_search.bat.")
    return 0


def _ocr_smoke_test(tess: str) -> tuple:
    """Render a small page with known words and OCR it."""
    try:
        import pymupdf
        import pytesseract
        from PIL import Image

        doc = pymupdf.open()
        page = doc.new_page(width=400, height=120)
        page.insert_text((20, 70), "GYPSUM BOARD TYPE X", fontsize=24)
        pix = page.get_pixmap(dpi=200)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        pytesseract.pytesseract.tesseract_cmd = tess
        text = pytesseract.image_to_string(img, lang="eng").upper()
        if "GYPSUM" in text and "BOARD" in text:
            return True, "read 'GYPSUM BOARD TYPE X' from a test image"
        return False, f"expected 'GYPSUM BOARD', got {text.strip()[:60]!r}"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
