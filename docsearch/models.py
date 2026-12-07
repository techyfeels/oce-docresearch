"""Shared data structures."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class Word:
    """A word with an optional bounding box (PDF points, origin top-left)."""
    text: str
    bbox: Optional[tuple] = None  # (x0, y0, x1, y1)
    conf: Optional[float] = None  # OCR confidence 0-100, None for native text
    line_key: Optional[tuple] = None  # words sharing a key are on the same line


@dataclass
class TextUnit:
    """A searchable chunk of a document with a human-readable location.

    Examples: one PDF page, one Word paragraph, one Excel cell, one text line.
    """
    source_file: str
    file_type: str
    location: str                      # e.g. "page 3", "Sheet1!B7", "paragraph 12"
    text: str
    page: Optional[int] = None
    sheet: Optional[str] = None
    cell: Optional[str] = None
    row: Optional[int] = None
    method: str = "text"               # "text" | "ocr" | "converted"
    words: Optional[list] = None       # list[Word] when positional data exists
    page_size: Optional[tuple] = None  # (width, height) in PDF points
    row_text: Optional[str] = None     # whole spreadsheet row, appended to context


@dataclass
class Match:
    term: str
    matched_text: str
    source_file: str
    file_type: str
    location: str
    context: str
    page: Optional[int] = None
    sheet: Optional[str] = None
    cell: Optional[str] = None
    row: Optional[int] = None
    method: str = "text"
    ocr_confidence: Optional[float] = None
    bbox: Optional[str] = None
    page_region: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class FileResult:
    source_file: str
    file_type: str
    status: str = "ok"                # "ok" | "error" | "skipped"
    message: str = ""
    units_scanned: int = 0
    pages_ocr: int = 0
    match_count: int = 0
    warnings: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)
