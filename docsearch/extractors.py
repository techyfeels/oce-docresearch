"""Text extraction for each supported file type.

Every extractor yields TextUnit objects so the search step is identical for
all formats. The user never converts files by hand: legacy .doc files are
converted internally (LibreOffice; else the built-in pure-Python reader in
doc_reader.py, which needs nothing installed; antiword only as a last resort).
"""
from __future__ import annotations

import csv
import io
import math
import os
import platform
import shutil
import subprocess
import tempfile
import zipfile
from typing import Iterator

from .doc_reader import DocReadError, read_doc_paragraphs
from .models import FileResult, TextUnit, Word

SUPPORTED = {
    ".pdf": "pdf",
    ".docx": "word", ".doc": "word",
    ".xlsx": "excel", ".xlsm": "excel", ".xls": "excel",
    ".txt": "text", ".csv": "csv",
}


class ExtractionError(Exception):
    pass


# --------------------------------------------------------------------------- helpers

def _find_executable(configured, names, windows_paths, mac_paths=()) -> str | None:
    if configured:
        return configured if os.path.isfile(configured) or shutil.which(configured) else None
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    if platform.system() == "Windows":
        for p in windows_paths:
            if os.path.isfile(p):
                return p
    if platform.system() == "Darwin":
        for p in mac_paths:
            if os.path.isfile(p):
                return p
    return None


def find_tesseract(settings) -> str | None:
    return _find_executable(
        settings.get("tesseract_cmd") or os.environ.get("TESSERACT_CMD"),
        ["tesseract"],
        [r"C:\Program Files\Tesseract-OCR\tesseract.exe",
         r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
         os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")],
    )


def find_soffice(settings) -> str | None:
    return _find_executable(
        settings.get("libreoffice_cmd") or os.environ.get("LIBREOFFICE_CMD"),
        ["soffice", "libreoffice"],
        [r"C:\Program Files\LibreOffice\program\soffice.exe",
         r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"],
        ["/Applications/LibreOffice.app/Contents/MacOS/soffice"],
    )


def _cell_str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _read_text_file(path: str) -> str:
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


# --------------------------------------------------------------------------- PDF

def _image_coverage(page) -> float:
    area = page.rect.width * page.rect.height or 1
    covered = 0.0
    for info in page.get_image_info():
        r = page.rect & info["bbox"]  # clip to page
        if not r.is_empty:
            covered += r.width * r.height
    return min(1.0, covered / area)


def _ocr_page(page, settings, tess_cmd) -> list:
    import pymupdf
    import pytesseract
    from PIL import Image

    pytesseract.pytesseract.tesseract_cmd = tess_cmd
    w_pt, h_pt = page.rect.width, page.rect.height
    dpi = float(settings["ocr_dpi"])
    max_px = float(settings["ocr_max_pixels"])
    if (w_pt / 72 * dpi) * (h_pt / 72 * dpi) > max_px:
        dpi = math.sqrt(max_px * 72 * 72 / (w_pt * h_pt))
    scale = dpi / 72.0
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY, alpha=False)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    W, H = img.size

    words = []
    cfg = f"--psm {int(settings['ocr_psm'])}"
    for text_rot in settings["ocr_rotations"]:
        # text_rot = angle the TEXT is turned counter-clockwise on the sheet
        # (90 = vertical text reading bottom-to-top, the usual on drawings).
        # Turn the image back clockwise by that amount so the text is upright.
        rot = (360 - int(text_rot)) % 360
        im = img.rotate(rot, expand=True) if rot else img
        data = pytesseract.image_to_data(im, lang=settings["ocr_language"], config=cfg,
                                         output_type=pytesseract.Output.DICT)
        for i, txt in enumerate(data["text"]):
            txt = (txt or "").strip()
            try:
                conf = float(data["conf"][i])
            except (TypeError, ValueError):
                conf = -1
            if not txt or conf < float(settings["ocr_min_confidence"]):
                continue
            x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
            # map box from rotated image back to the unrotated image
            # (PIL rotates counter-clockwise)
            corners = [(x, y), (x + w, y), (x, y + h), (x + w, y + h)]
            if rot == 90:
                corners = [(W - cy, cx) for cx, cy in corners]
            elif rot == 180:
                corners = [(W - cx, H - cy) for cx, cy in corners]
            elif rot == 270:
                corners = [(cy, H - cx) for cx, cy in corners]
            xs, ys = [c[0] for c in corners], [c[1] for c in corners]
            bbox = (min(xs) / scale, min(ys) / scale, max(xs) / scale, max(ys) / scale)
            key = ("ocr", rot, data["block_num"][i], data["par_num"][i], data["line_num"][i])
            words.append(Word(text=txt, bbox=bbox, conf=conf, line_key=key))
    return words


def _drop_duplicates(ocr_words: list, native_words: list) -> list:
    """Remove OCR words already covered by native text (hybrid pages)."""
    if not native_words:
        return ocr_words
    cell = 50.0
    grid = {}
    for w in native_words:
        x0, y0, x1, y1 = w.bbox
        for gx in range(int(x0 // cell), int(x1 // cell) + 1):
            for gy in range(int(y0 // cell), int(y1 // cell) + 1):
                grid.setdefault((gx, gy), []).append(w.bbox)
    kept = []
    for w in ocr_words:
        cx, cy = (w.bbox[0] + w.bbox[2]) / 2, (w.bbox[1] + w.bbox[3]) / 2
        boxes = grid.get((int(cx // cell), int(cy // cell)), [])
        if not any(b[0] - 2 <= cx <= b[2] + 2 and b[1] - 2 <= cy <= b[3] + 2 for b in boxes):
            kept.append(w)
    return kept


def extract_pdf(path: str, settings: dict, result: FileResult) -> Iterator[TextUnit]:
    import pymupdf

    try:
        doc = pymupdf.open(path)
    except Exception as e:
        raise ExtractionError(f"Cannot open PDF: {e}")
    if doc.needs_pass:
        raise ExtractionError("PDF is password-protected")

    mode = settings["ocr_mode"]
    tess = find_tesseract(settings) if mode != "never" else None
    warned = False
    name = os.path.basename(path)
    for pno in range(doc.page_count):
        page = doc[pno]
        # keep MuPDF's line grouping (sorting by position would break vertical text)
        raw = sorted(page.get_text("words"), key=lambda w: (w[5], w[6], w[7]))
        native = [Word(text=w[4], bbox=tuple(w[:4]), line_key=("txt", w[5], w[6])) for w in raw]
        n_chars = sum(len(w.text) for w in native)

        need_ocr = False
        if mode == "always":
            need_ocr = True
        elif mode == "auto":
            need_ocr = n_chars < settings["min_text_chars"] or \
                _image_coverage(page) >= settings["image_coverage_ocr"]

        words, method = native, "text"
        if need_ocr:
            if not tess:
                if not warned:
                    result.warnings.append(
                        "OCR needed but Tesseract was not found - scanned pages were NOT searched. "
                        "Install Tesseract or set 'tesseract_cmd' in the term file.")
                    warned = True
            else:
                try:
                    ocr_words = _drop_duplicates(_ocr_page(page, settings, tess), native)
                except Exception as e:
                    result.warnings.append(f"OCR failed on page {pno + 1}: {e}")
                    ocr_words = []
                if ocr_words:
                    result.pages_ocr += 1
                    words = native + ocr_words
                    method = "ocr" if not native else "text+ocr"

        label = page.get_label() if hasattr(page, "get_label") else ""
        loc = f"page {pno + 1}" + (f" [label {label}]" if label and label != str(pno + 1) else "")
        yield TextUnit(
            source_file=name, file_type="pdf", location=loc,
            text=" ".join(w.text for w in words), page=pno + 1, method=method,
            words=words, page_size=(page.rect.width, page.rect.height),
        )
    doc.close()


# --------------------------------------------------------------------------- Word

def _docx_units(path: str, display_name: str, method: str) -> Iterator[TextUnit]:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        d = docx.Document(path)
    except Exception as e:
        raise ExtractionError(f"Cannot open Word document: {e}")

    heading = ""
    p_idx = 0
    t_idx = 0

    def where(base):
        return base + (f' under "{heading[:60]}"' if heading else "")

    for child in d.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = Paragraph(child, d)
            text = para.text.strip()
            if not text:
                continue
            p_idx += 1
            style = (para.style.name if para.style is not None else "") or ""
            if style.lower().startswith(("heading", "title")):
                heading = text
            yield TextUnit(display_name, "word", where(f"paragraph {p_idx}"), text, method=method)
        elif tag == "tbl":
            t_idx += 1
            table = Table(child, d)
            seen = set()
            for r_i, row in enumerate(table.rows, 1):
                for c_i, cell in enumerate(row.cells, 1):
                    if cell._tc in seen:
                        continue  # merged cell already reported
                    seen.add(cell._tc)
                    text = cell.text.strip()
                    if text:
                        row_text = " | ".join(c.text.strip() for c in row.cells)
                        yield TextUnit(display_name, "word",
                                       where(f"table {t_idx}, row {r_i}, col {c_i}"),
                                       text, row=r_i, method=method, row_text=row_text)

    for s_i, section in enumerate(d.sections, 1):
        for kind, part in (("header", section.header), ("footer", section.footer)):
            try:
                text = "\n".join(p.text for p in part.paragraphs).strip()
            except Exception:
                continue
            if text:
                yield TextUnit(display_name, "word", f"section {s_i} {kind}", text, method=method)


def _convert_doc(path: str, settings: dict, tmpdir: str) -> tuple:
    """Convert legacy .doc -> .docx with LibreOffice; else hand over to the built-in reader."""
    soffice = find_soffice(settings)
    if soffice:
        cmd = [soffice, "--headless", "--norestore",
               f"-env:UserInstallation=file:///{tmpdir.replace(os.sep, '/')}/lo_profile",
               "--convert-to", "docx", "--outdir", tmpdir, path]
        try:
            subprocess.run(cmd, capture_output=True, timeout=180, check=False)
        except subprocess.TimeoutExpired:
            raise ExtractionError("LibreOffice conversion timed out")
        out = os.path.join(tmpdir, os.path.splitext(os.path.basename(path))[0] + ".docx")
        if os.path.isfile(out):
            return "docx", out
    return "builtin", None


def _antiword_text(path: str) -> str | None:
    """Last resort for .doc files the built-in reader cannot parse (e.g. Word 6/95).

    Not used first: antiword wraps long table cells over several lines, which
    splits phrases (seen on Windows, where Git for Windows ships antiword).
    """
    antiword = shutil.which("antiword")
    if not antiword:
        return None
    try:
        r = subprocess.run([antiword, "-w", "0", path], capture_output=True, timeout=60)
    except Exception:
        return None
    return r.stdout.decode("utf-8", errors="replace") if r.returncode == 0 else None


def extract_word(path: str, settings: dict, result: FileResult) -> Iterator[TextUnit]:
    name = os.path.basename(path)
    if path.lower().endswith(".docx"):
        yield from _docx_units(path, name, "text")
        return
    if zipfile.is_zipfile(path):   # a .docx saved with a .doc name
        yield from _docx_units(path, name, "text")
        return
    with tempfile.TemporaryDirectory() as tmp:
        kind, out = _convert_doc(path, settings, tmp)
        if kind == "docx":
            yield from list(_docx_units(out, name, "converted"))
        else:
            yield from _builtin_doc_units(path, name, result)


def _builtin_doc_units(path: str, name: str, result: FileResult) -> Iterator[TextUnit]:
    """Read .doc without LibreOffice (plain text, tables as 'a | b | c')."""
    try:
        main, other = read_doc_paragraphs(path)
    except DocReadError as e:
        text = _antiword_text(path)
        if text is None:
            raise ExtractionError(f"Legacy .doc could not be read: {e}. Installing LibreOffice may help.")
        result.warnings.append("legacy .doc read with antiword (LibreOffice not found): text only")
        for i, line in enumerate(text.splitlines(), 1):
            if line.strip():
                yield TextUnit(name, "word", f"line {i}", line.strip(), row=i, method="converted")
        return
    result.warnings.append("legacy .doc read with the built-in reader (LibreOffice not found): "
                           "text only, table cells shown as 'a | b | c'")
    # Paragraphs are numbered like the .docx reader: empty paragraphs are not counted.
    for i, p in enumerate((p for p in main if p), 1):
        yield TextUnit(name, "word", f"paragraph {i}", p, row=i, method="converted")
    seen = set()
    for p in other:
        if p and p not in seen:
            seen.add(p)
            yield TextUnit(name, "word", "header/footer/footnote", p, method="converted")


# --------------------------------------------------------------------------- Excel

def extract_excel(path: str, settings: dict, result: FileResult) -> Iterator[TextUnit]:
    from openpyxl.utils import get_column_letter

    name = os.path.basename(path)
    if path.lower().endswith(".xls"):
        import xlrd
        try:
            wb = xlrd.open_workbook(path)
        except Exception as e:
            raise ExtractionError(f"Cannot open .xls workbook: {e}")
        for sh in wb.sheets():
            for r in range(sh.nrows):
                vals = [_cell_str(v) for v in sh.row_values(r)]
                row_text = " | ".join(v for v in vals if v)
                for c, v in enumerate(vals):
                    if v:
                        ref = f"{get_column_letter(c + 1)}{r + 1}"
                        yield TextUnit(name, "excel", f"{sh.name}!{ref}", v,
                                       sheet=sh.name, cell=ref, row=r + 1, row_text=row_text)
        return

    import openpyxl
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as e:
        raise ExtractionError(f"Cannot open workbook: {e}")
    for ws in wb.worksheets:
        for r_i, row in enumerate(ws.iter_rows(values_only=True), 1):
            vals = [_cell_str(v) for v in row]
            if not any(vals):
                continue
            row_text = " | ".join(v for v in vals if v)
            for c_i, v in enumerate(vals, 1):
                if v:
                    ref = f"{get_column_letter(c_i)}{r_i}"
                    yield TextUnit(name, "excel", f"{ws.title}!{ref}", v,
                                   sheet=ws.title, cell=ref, row=r_i, row_text=row_text)
    wb.close()


# --------------------------------------------------------------------------- text / csv

def extract_text(path: str, settings: dict, result: FileResult) -> Iterator[TextUnit]:
    name = os.path.basename(path)
    for i, line in enumerate(_read_text_file(path).splitlines(), 1):
        if line.strip():
            yield TextUnit(name, "text", f"line {i}", line.strip(), row=i)


def extract_csv(path: str, settings: dict, result: FileResult) -> Iterator[TextUnit]:
    from openpyxl.utils import get_column_letter

    name = os.path.basename(path)
    content = _read_text_file(path)
    try:
        dialect = csv.Sniffer().sniff(content[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(content), dialect))
    header = rows[0] if rows else []
    for r_i, row in enumerate(rows, 1):
        row_text = " | ".join(v.strip() for v in row if v.strip())
        for c_i, v in enumerate(row, 1):
            v = v.strip()
            if not v:
                continue
            ref = f"{get_column_letter(c_i)}{r_i}"
            col_name = header[c_i - 1].strip() if r_i > 1 and c_i <= len(header) else ""
            loc = f"row {r_i}, col {get_column_letter(c_i)}" + (f' "{col_name}"' if col_name else "")
            yield TextUnit(name, "csv", loc, v, cell=ref, row=r_i, row_text=row_text)


EXTRACTORS = {
    "pdf": extract_pdf,
    "word": extract_word,
    "excel": extract_excel,
    "text": extract_text,
    "csv": extract_csv,
}
