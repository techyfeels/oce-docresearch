"""Term matching over extracted text units."""
from __future__ import annotations

import re
from typing import Iterable

from .config import SearchConfig, Term
from .models import Match, TextUnit

_SEP = r"[\s\-_./]*"  # flexible separator between tokens (also allows "none")


def _literal_to_pattern(text: str, flexible: bool) -> str:
    """Escape a literal term; make internal separators flexible if requested."""
    text = text.strip()
    if not flexible:
        # still tolerate any run of whitespace (line breaks in PDFs/OCR)
        return r"\s+".join(re.escape(t) for t in text.split())
    tokens = [t for t in re.split(r"[\s\-_.]+", text) if t]
    if not tokens:
        return re.escape(text)
    return _SEP.join(re.escape(t) for t in tokens)


class CompiledTerm:
    def __init__(self, term: Term, settings: dict):
        self.term = term
        case_sensitive = term.case_sensitive if term.case_sensitive is not None else settings["case_sensitive"]
        whole_word = term.whole_word if term.whole_word is not None else settings["whole_word"]
        flags = 0 if case_sensitive else re.IGNORECASE
        flexible = settings["flexible_separators"]
        plurals = settings["allow_plurals"]

        patterns = []
        for lit in [term.name] + list(term.aliases):
            p = _literal_to_pattern(lit, flexible)
            if plurals and re.search(r"[A-Za-z]$", lit.strip()) and len(lit.strip()) > 3:
                p += r"(?:e?s)?"  # "Control Joint" also matches "Control Joints"
            if whole_word:
                # boundaries only where the literal starts/ends with a word char,
                # so terms like 5/8" or #10 still work
                if re.match(r"\w", lit.strip()):
                    p = r"(?<![A-Za-z0-9])" + p
                if re.search(r"\w$", lit.strip()):
                    p = p + r"(?![A-Za-z0-9])"
            patterns.append(p)
        for rx in term.regex:
            re.compile(rx)  # validate early, raises re.error with a clear message
            patterns.append(rx)
        # longest alternatives first so "Type X gypsum board" wins over "Type X"
        patterns.sort(key=len, reverse=True)
        self.regex = re.compile("|".join(f"(?:{p})" for p in patterns), flags)


def compile_terms(config: SearchConfig) -> list:
    return [CompiledTerm(t, config.settings) for t in config.terms]


def _context(text: str, start: int, end: int, width: int) -> str:
    a = max(0, start - width)
    b = min(len(text), end + width)
    snippet = text[a:start] + "[[" + text[start:end] + "]]" + text[end:b]
    snippet = re.sub(r"\s+", " ", snippet).strip()
    return ("..." if a > 0 else "") + snippet + ("..." if b < len(text) else "")


def _region(bbox, page_size) -> str:
    """Describe where on the sheet a match sits (3x3 grid) - handy on large plans."""
    if not bbox or not page_size:
        return ""
    w, h = page_size
    cx = (bbox[0] + bbox[2]) / 2 / w
    cy = (bbox[1] + bbox[3]) / 2 / h
    col = "left" if cx < 1 / 3 else "center" if cx < 2 / 3 else "right"
    row = "top" if cy < 1 / 3 else "middle" if cy < 2 / 3 else "bottom"
    return "center" if (row, col) == ("middle", "center") else f"{row}-{col}"


def build_text_with_offsets(words: list) -> tuple:
    """Join words into text, separating lines with newlines.

    Returns (text, spans) where spans[i] = (start, end) of words[i] in text.
    """
    parts, spans, pos, prev_line = [], [], 0, object()
    for w in words:
        if parts:
            sep = " " if w.line_key == prev_line else "\n"
            parts.append(sep)
            pos += 1
        spans.append((pos, pos + len(w.text)))
        parts.append(w.text)
        pos += len(w.text)
        prev_line = w.line_key
    return "".join(parts), spans


def search_units(units: Iterable[TextUnit], compiled: list, settings: dict) -> list:
    width = int(settings["context_chars"])
    matches = []
    for unit in units:
        text = unit.text
        if not text or not text.strip():
            continue
        spans = None
        if unit.words:
            text, spans = build_text_with_offsets(unit.words)
        for ct in compiled:
            for m in ct.regex.finditer(text):
                if m.end() == m.start():
                    continue
                bbox_str, region, conf = None, None, None
                if spans:
                    hit = [i for i, (s, e) in enumerate(spans) if s < m.end() and e > m.start()]
                    if hit:
                        boxes = [unit.words[i].bbox for i in hit if unit.words[i].bbox]
                        confs = [unit.words[i].conf for i in hit if unit.words[i].conf is not None]
                        if boxes:
                            bb = (min(b[0] for b in boxes), min(b[1] for b in boxes),
                                  max(b[2] for b in boxes), max(b[3] for b in boxes))
                            bbox_str = ",".join(f"{v:.0f}" for v in bb)
                            region = _region(bb, unit.page_size)
                        if confs:
                            conf = round(sum(confs) / len(confs), 1)
                matches.append(Match(
                    term=ct.term.name,
                    matched_text=re.sub(r"\s+", " ", m.group(0)),
                    source_file=unit.source_file,
                    file_type=unit.file_type,
                    location=unit.location + (f" ({region})" if region else ""),
                    context=_context(text, m.start(), m.end(), width)
                    + (f"  || row: {unit.row_text[:300]}" if unit.row_text and unit.row_text != text else ""),
                    page=unit.page, sheet=unit.sheet, cell=unit.cell, row=unit.row,
                    method=unit.method, ocr_confidence=conf,
                    bbox=bbox_str, page_region=region,
                ))
    return matches
