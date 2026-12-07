"""Run a search over a project set (files and/or folders). Public Python API."""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from . import __version__
from .config import SearchConfig, load_config
from .extractors import EXTRACTORS, SUPPORTED, ExtractionError
from .models import FileResult
from .search import compile_terms, search_units


@dataclass
class RunResult:
    project: str
    term_file: str
    terms: list
    files: list = field(default_factory=list)     # list[FileResult]
    matches: list = field(default_factory=list)   # list[Match]
    started: str = ""
    seconds: float = 0.0
    version: str = __version__

    @property
    def no_match_files(self) -> list:
        return [f.source_file for f in self.files if f.status != "error" and f.match_count == 0]


def collect_files(inputs: list) -> tuple:
    """Expand files/folders. Returns ([(path, display_name)], skipped_paths)."""
    files, skipped = [], []
    for item in inputs:
        if os.path.isdir(item):
            for root, _dirs, names in os.walk(item):
                for n in sorted(names):
                    p = os.path.join(root, n)
                    if n.startswith("~$") or n.startswith("."):
                        continue
                    if os.path.splitext(n)[1].lower() in SUPPORTED:
                        files.append((p, os.path.relpath(p, item).replace(os.sep, "/")))
                    else:
                        skipped.append(p)
        elif os.path.isfile(item):
            if os.path.splitext(item)[1].lower() in SUPPORTED:
                files.append((item, os.path.basename(item)))
            else:
                skipped.append(item)
        else:
            skipped.append(item)
    # de-duplicate while keeping order
    seen, unique = set(), []
    for f in files:
        k = os.path.abspath(f[0])
        if k not in seen:
            seen.add(k)
            unique.append(f)
    return unique, skipped


def run_search(inputs: list, config: SearchConfig | str, project: str = "",
               progress=None) -> RunResult:
    if isinstance(config, str):
        config = load_config(config)
    compiled = compile_terms(config)
    files, skipped = collect_files(inputs)
    rr = RunResult(project=project or "project", term_file=config.source_path,
                   terms=[t.name for t in config.terms],
                   started=time.strftime("%Y-%m-%d %H:%M:%S"))
    t0 = time.time()

    for p in skipped:
        rr.files.append(FileResult(source_file=os.path.basename(p), file_type="-", status="skipped",
                                   message="Unsupported file type or path not found"))

    for i, (path, display) in enumerate(files, 1):
        ftype = SUPPORTED[os.path.splitext(path)[1].lower()]
        fr = FileResult(source_file=display, file_type=ftype)
        if progress:
            progress(f"[{i}/{len(files)}] {fr.source_file}")
        try:
            units = []
            for u in EXTRACTORS[ftype](path, config.settings, fr):
                u.source_file = display
                units.append(u)
            fr.units_scanned = len(units)
            found = search_units(units, compiled, config.settings)
            fr.match_count = len(found)
            rr.matches.extend(found)
            if fr.warnings:
                fr.status = "warning"
            fr.message = (f"{len(found)} match(es)" if found else "No matching terms found")
            if fr.units_scanned == 0:
                fr.message = "No readable text found. " + fr.message
        except ExtractionError as e:
            fr.status, fr.message = "error", str(e)
        except Exception as e:  # never let one bad file stop the run
            fr.status, fr.message = "error", f"Unexpected error: {type(e).__name__}: {e}"
        rr.files.append(fr)

    rr.seconds = round(time.time() - t0, 1)
    return rr
