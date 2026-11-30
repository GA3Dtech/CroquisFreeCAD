# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - spreadsheet ranges read into table elements
# Copyright (C) 2026 GA3Dtech
#
# This library is free software; you can redistribute it and/or modify it
# under the terms of the GNU Lesser General Public License as published by
# the Free Software Foundation; either version 2.1 of the License, or (at
# your option) any later version.
#
# This library is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY
# or FITNESS FOR A PARTICULAR PURPOSE. See the GNU Lesser General Public
# License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with this library; if not, see <https://www.gnu.org/licenses/>.
"""
tables.py (Croquis) - reads a range of a FreeCAD spreadsheet into a
model.TableElement: shown values (with units and display units), bold /
italic / underline, text and background colours, alignment, column widths
and row heights. Works in freecadcmd. Tables are read again each time
their sheet is written (sheet.write) and when the board opens, so they
follow the spreadsheet; the last values stay in the element, so the table
still draws when the spreadsheet is gone (its `error` says so).

Merged cells are not readable from Python: they show as separate cells.
"""

import re

from . import model

_CELL = re.compile(r"^([A-Z]{1,3})([0-9]{1,5})$")
MAX_CELLS = 2000


def is_spreadsheet(obj):
    return getattr(obj, "TypeId", "") == "Spreadsheet::Sheet"


def col_index(letters):
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def col_name(index):
    s = ""
    index += 1
    while index:
        index, r = divmod(index - 1, 26)
        s = chr(65 + r) + s
    return s


def parse_range(text):
    """(col0, row0, col1, row1), 0-based and inclusive, of "A1:D12" (or
    "B3" for one cell); ValueError when malformed."""
    parts = [p.strip().upper() for p in str(text).split(":")]
    if len(parts) == 1:
        parts *= 2
    if len(parts) != 2:
        raise ValueError("a range is like A1:D12, got %r" % (text,))
    out = []
    for p in parts:
        m = _CELL.match(p)
        if not m:
            raise ValueError("a range is like A1:D12, got %r" % (text,))
        out.append((col_index(m.group(1)), int(m.group(2)) - 1))
    (c0, r0), (c1, r1) = out
    c0, c1 = min(c0, c1), max(c0, c1)
    r0, r1 = min(r0, r1), max(r0, r1)
    if (c1 - c0 + 1) * (r1 - r0 + 1) > MAX_CELLS:
        raise ValueError("a table holds at most %d cells" % MAX_CELLS)
    return c0, r0, c1, r1


def range_text(c0, r0, c1, r1):
    return "%s%d:%s%d" % (col_name(c0), r0 + 1, col_name(c1), r1 + 1)


def used_range(ss):
    """The range holding every non-empty cell, or None."""
    cells = list(ss.getNonEmptyCells()) if hasattr(ss, "getNonEmptyCells") else []
    if not cells:
        return None
    cols, rows = [], []
    for name in cells:
        m = _CELL.match(name)
        if m:
            cols.append(col_index(m.group(1)))
            rows.append(int(m.group(2)) - 1)
    if not cols:
        return None
    return range_text(min(cols), min(rows), max(cols), max(rows))


def _hex(color):
    if not color:
        return None
    r, g, b = [max(0, min(255, int(round(v * 255)))) for v in tuple(color)[:3]]
    return "#%02x%02x%02x" % (r, g, b)


def _number(v):
    if float(v).is_integer() and abs(v) < 1e15:
        return str(int(v))
    return "%g" % v


def shown_text(ss, addr):
    """The text the spreadsheet shows in a cell: "" when empty, "#ERR"
    when the expression fails."""
    if not ss.getContents(addr):
        return "", False
    try:
        v = ss.get(addr)
    except Exception:
        return "#ERR", False
    if hasattr(v, "UserString"):                     # a quantity
        unit = ss.getDisplayUnit(addr)
        if unit:
            try:
                return "%s %s" % (_number(float(v.getValueAs(unit))), unit), True
            except Exception:
                pass
        return v.UserString, True
    if isinstance(v, bool):
        return str(v), False
    if isinstance(v, (int, float)):
        return _number(v), True
    return str(v), False


def read_cell(ss, addr):
    text, numeric = shown_text(ss, addr)
    cell = {}
    if text:
        cell["t"] = text
    style = ss.getStyle(addr) or set()
    for key, flag in (("bold", "b"), ("italic", "i"), ("underline", "u")):
        if key in style:
            cell[flag] = True
    fg, bg = _hex(ss.getForeground(addr)), _hex(ss.getBackground(addr))
    if fg:
        cell["fg"] = fg
    if bg:
        cell["bg"] = bg
    align = ss.getAlignment(addr) or set()
    for key in ("left", "center", "right"):
        if key in align:
            cell["a"] = key
            break
    else:
        if numeric:
            cell["a"] = "right"                       # as the spreadsheet shows numbers
    return cell


def read(e, ss):
    """Fill the element's cells, columns and rows from the spreadsheet;
    keeps its width (or takes the natural size). Returns the element."""
    c0, r0, c1, r1 = parse_range(e.range)
    k = 1.0 / model.TABLE_PX_PER_MM
    cols = [float(ss.getColumnWidth(col_name(c))) * k for c in range(c0, c1 + 1)]
    rows = [float(ss.getRowHeight(str(r + 1))) * k for r in range(r0, r1 + 1)]
    cells = [[read_cell(ss, "%s%d" % (col_name(c), r + 1)) for c in range(c0, c1 + 1)]
             for r in range(r0, r1 + 1)]
    old_k = (e.w / sum(e.cols)) if e.cols and sum(e.cols) > 0 and e.w > 0 else None
    same_cols = len(cols) == len(e.cols) and all(abs(a - b) < 1e-3
                                                 for a, b in zip(cols, e.cols))
    e.cols, e.rows, e.cells = cols, rows, cells
    e.source, e.label, e.error = ss.Name, ss.Label, None
    if old_k is not None and same_cols:
        e.fit_size(e.w)                               # same width (no rounding drift)
    elif old_k is not None:
        e.fit_size(old_k * sum(cols))                 # same scale as before
    else:
        e.fit_size(e.w if e.w > 0 else None)          # given width, else natural size
    return e


def refresh(data, doc):
    """Read every table of a SheetData again from its spreadsheet in `doc`.
    Returns the tables whose content changed."""
    changed = []
    for e in data.tables():
        before = e.to_dict()
        ss = doc.getObject(e.source) if doc is not None else None
        if ss is None or not is_spreadsheet(ss):
            e.error = "spreadsheet %s not found" % e.source
        else:
            try:
                read(e, ss)
            except Exception as exc:
                e.error = str(exc)
        if e.to_dict() != before:
            changed.append(e)
    return changed
