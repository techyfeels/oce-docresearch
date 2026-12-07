"""Pure-Python text reader for legacy Word .doc files (Word 97-2003).

Used only when neither LibreOffice nor antiword is installed, so a .doc file is
still searchable on a computer with nothing extra installed. It reads the text
pieces of the WordDocument stream (the "piece table" described in Microsoft's
[MS-DOC] specification). Plain text only: formatting and table layout are not
kept, but table cells are separated by " | " and each table row is one paragraph.
"""
from __future__ import annotations

import struct

# Word control characters (MS-DOC 2.8.25 and following)
_PARA_END = "\r"
_CELL_END = "\x07"
_FIELD_BEGIN, _FIELD_SEP, _FIELD_END = "\x13", "\x14", "\x15"
_REPLACE = {
    "\x0b": " ",    # manual line break
    "\x0c": "\r",   # page / section break
    "\x0e": "\r",   # column break
    "\x1e": "-",    # non-breaking hyphen
    "\x1f": "",     # optional hyphen
    "\xa0": " ",    # non-breaking space
    "\x01": "", "\x02": "", "\x05": "", "\x08": "",  # pictures, footnote refs, annotations, drawn objects
}


class DocReadError(Exception):
    pass


def read_doc_paragraphs(path: str) -> tuple:
    """Return (main_paragraphs, other_paragraphs).

    main = body text; other = footnotes, headers/footers, comments, text boxes.
    """
    try:
        return _read(path)
    except DocReadError:
        raise
    except Exception as e:   # damaged container / truncated stream
        raise DocReadError(f"damaged .doc file ({type(e).__name__}: {e})") from e


def _read(path: str) -> tuple:
    try:
        import olefile
    except ImportError as e:  # pragma: no cover
        raise DocReadError("Python package 'olefile' is missing (pip install -r requirements.txt)") from e

    if not olefile.isOleFile(path):
        raise DocReadError("not a Word 97-2003 .doc file (no OLE container)")
    with olefile.OleFileIO(path) as ole:
        if not ole.exists("WordDocument"):
            raise DocReadError("not a Word .doc file (no WordDocument stream)")
        wd = ole.openstream("WordDocument").read()
        if len(wd) < 0x1AA or struct.unpack_from("<H", wd, 0)[0] != 0xA5EC:
            raise DocReadError("unsupported or damaged .doc file (Word 6/95 or older?)")
        flags = struct.unpack_from("<H", wd, 0x0A)[0]
        if flags & 0x0100:
            raise DocReadError("file is password-protected / encrypted")
        table_name = "1Table" if flags & 0x0200 else "0Table"
        if not ole.exists(table_name):
            raise DocReadError(f"damaged .doc file (missing {table_name} stream)")
        table = ole.openstream(table_name).read()

    # FibRgLw97 starts at 0x40: ccpText 0x4C, ccpFtn 0x50, ccpHdd 0x54, ... (all int32)
    ccp_text = struct.unpack_from("<i", wd, 0x4C)[0]
    # FibRgFcLcb97: fcClx / lcbClx at 0x1A2 / 0x1A6
    fc_clx, lcb_clx = struct.unpack_from("<II", wd, 0x1A2)
    if lcb_clx == 0 or fc_clx + lcb_clx > len(table):
        raise DocReadError("damaged .doc file (no text piece table)")
    text = _read_pieces(wd, table[fc_clx:fc_clx + lcb_clx])

    main, other = text[:ccp_text], text[ccp_text:]
    return _paragraphs(main), _paragraphs(other)


def _read_pieces(wd: bytes, clx: bytes) -> str:
    i = 0
    while i < len(clx) and clx[i] == 0x01:           # Prc entries (formatting), skipped
        cb = struct.unpack_from("<h", clx, i + 1)[0]
        i += 3 + cb
    if i >= len(clx) or clx[i] != 0x02:
        raise DocReadError("damaged .doc file (bad piece table)")
    lcb = struct.unpack_from("<I", clx, i + 1)[0]
    plc = clx[i + 5:i + 5 + lcb]
    n = (len(plc) - 4) // 12
    if n <= 0:
        return ""
    cps = struct.unpack_from(f"<{n + 1}i", plc, 0)
    out = []
    for k in range(n):
        pcd = plc[4 * (n + 1) + 8 * k:4 * (n + 1) + 8 * (k + 1)]
        fc_raw = struct.unpack_from("<I", pcd, 2)[0]
        count = cps[k + 1] - cps[k]
        if count <= 0:
            continue
        if fc_raw & 0x40000000:                       # compressed: 8-bit cp1252
            start = (fc_raw & 0x3FFFFFFF) // 2
            out.append(wd[start:start + count].decode("cp1252", errors="replace"))
        else:                                         # UTF-16LE
            start = fc_raw & 0x3FFFFFFF
            out.append(wd[start:start + 2 * count].decode("utf-16-le", errors="replace"))
    return "".join(out)


def _strip_fields(text: str) -> str:
    """Keep field results (what the reader sees), drop field codes like HYPERLINK "...".

    Field = BEGIN code [SEP result] END, possibly nested.
    """
    out, stack = [], []   # stack of "in_code" flags for open fields
    for ch in text:
        if ch == _FIELD_BEGIN:
            stack.append(True)
        elif ch == _FIELD_SEP:
            if stack:
                stack[-1] = False
        elif ch == _FIELD_END:
            if stack:
                stack.pop()
        elif not any(stack):
            out.append(ch)
    return "".join(out)


def _paragraphs(text: str) -> list:
    text = _strip_fields(text)
    for k, v in _REPLACE.items():
        text = text.replace(k, v)
    # A table row ends with cell-end + row-end marks: make each row one paragraph.
    text = text.replace(_CELL_END + _CELL_END, _PARA_END).replace(_CELL_END, " | ")
    paras = []
    for p in text.split(_PARA_END):
        p = " ".join(p.split()).strip(" |")
        paras.append(p)
    return paras
