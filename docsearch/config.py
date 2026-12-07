"""Search-term configuration loading.

Two formats are accepted so non-developers can edit terms:

1. YAML (recommended) - terms with aliases, regex patterns and settings.
2. Plain text (.txt) - one term per line; '#' starts a comment;
   "Term = alias1 | alias2" lines define aliases.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

import yaml

DEFAULT_SETTINGS = {
    "case_sensitive": False,
    "whole_word": True,
    # Treat space / hyphen / underscore / period between words as interchangeable,
    # so "GYP BD" also matches "GYP. BD." and "GYP-BD". Helps with OCR noise.
    "flexible_separators": True,
    # Also match simple plurals: "Metal Stud" -> "Metal Studs", "Control Joint" -> "Control Joints".
    "allow_plurals": True,
    "context_chars": 100,
    # PDF / OCR
    "ocr_mode": "auto",            # auto | always | never
    "ocr_dpi": 300,
    "ocr_max_pixels": 60_000_000,  # DPI is reduced for huge sheets to stay under this
    "ocr_language": "eng",
    "ocr_psm": 11,                 # 11 = sparse text; works best on drawings
    "ocr_rotations": [0],          # add 90 (bottom-to-top) / 270 (top-to-bottom) for vertical text on plans
    "ocr_min_confidence": 30,      # OCR words below this confidence are dropped
    "min_text_chars": 50,          # a PDF page with fewer native chars gets OCR (auto mode)
    "image_coverage_ocr": 0.5,     # ...or a page whose images cover >= this share of the page
    "tesseract_cmd": None,         # path to tesseract executable if not on PATH
    "libreoffice_cmd": None,       # path to soffice for legacy .doc conversion
}


@dataclass
class Term:
    name: str
    aliases: list = field(default_factory=list)
    regex: list = field(default_factory=list)
    whole_word: Optional[bool] = None
    case_sensitive: Optional[bool] = None
    category: str = ""


@dataclass
class SearchConfig:
    terms: list
    settings: dict
    source_path: str = ""


def _parse_txt(path: str) -> list:
    terms = []
    with open(path, encoding="utf-8-sig") as fh:
        for raw in fh:
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            if "=" in line:
                name, rest = line.split("=", 1)
                aliases = [a.strip() for a in rest.split("|") if a.strip()]
                terms.append(Term(name=name.strip(), aliases=aliases))
            else:
                terms.append(Term(name=line))
    return terms


def _parse_yaml(path: str) -> tuple:
    with open(path, encoding="utf-8-sig") as fh:
        data = yaml.safe_load(fh) or {}
    settings = data.get("settings") or {}
    terms = []
    for i, item in enumerate(data.get("terms") or []):
        if isinstance(item, str):
            terms.append(Term(name=item))
            continue
        if not isinstance(item, dict) or not item.get("term"):
            raise ValueError(f"{path}: terms[{i}] needs a 'term' field")

        def as_list(v):
            if v is None:
                return []
            return [v] if isinstance(v, str) else list(v)

        terms.append(Term(
            name=str(item["term"]),
            aliases=[str(a) for a in as_list(item.get("aliases"))],
            regex=[str(r) for r in as_list(item.get("regex"))],
            whole_word=item.get("whole_word"),
            case_sensitive=item.get("case_sensitive"),
            category=str(item.get("category", "")),
        ))
    return terms, settings


def load_config(path: str, overrides: Optional[dict] = None) -> SearchConfig:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Search-term file not found: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".yaml", ".yml"):
        terms, file_settings = _parse_yaml(path)
    elif ext == ".txt":
        terms, file_settings = _parse_txt(path), {}
    else:
        raise ValueError("Search-term file must be .yaml, .yml or .txt")
    if not terms:
        raise ValueError(f"No search terms found in {path}")

    settings = dict(DEFAULT_SETTINGS)
    unknown = set(file_settings) - set(DEFAULT_SETTINGS)
    if unknown:
        raise ValueError(f"Unknown setting(s) in {path}: {', '.join(sorted(unknown))}")
    settings.update(file_settings)
    settings.update({k: v for k, v in (overrides or {}).items() if v is not None})
    if isinstance(settings["ocr_rotations"], int):
        settings["ocr_rotations"] = [settings["ocr_rotations"]]
    return SearchConfig(terms=terms, settings=settings, source_path=os.path.abspath(path))
