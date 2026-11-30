# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - drawing of spreadsheet tables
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
table.py (Croquis) - draws a model.TableElement from its stored cells
(values read from the spreadsheet by tables.py): cell backgrounds, text
with its style, colour and alignment, grid. Same code for the board, the
PNG and the PDF (vector there).
"""

from .. import model
from ..qt import QtCore, QtGui

GRID_COLOR = "#8a8f96"
GRID_MM = 0.2
PAD_MM = 1.0


def _font(cell, px):
    f = QtGui.QFont("Sans Serif")
    f.setStyleHint(QtGui.QFont.SansSerif)
    f.setPixelSize(max(1, int(round(px))))
    f.setBold(bool(cell.get("b")))
    f.setItalic(bool(cell.get("i")))
    f.setUnderline(bool(cell.get("u")))
    return f


def draw(painter, e, scale):
    """Draw a table element with a painter whose unit is the sheet pixel."""
    if not e.cols or not e.rows:
        return
    nw, nh = e.natural_size
    kx, ky = e.w / nw, e.h / nh
    k = min(kx, ky)
    s = scale
    painter.save()
    try:
        painter.setOpacity(e.opacity)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
        painter.translate((e.x + e.w / 2.0) * s, (e.y + e.h / 2.0) * s)
        painter.rotate(e.rotation)
        painter.translate(-e.w / 2.0 * s, -e.h / 2.0 * s)
        text_px = model.TABLE_TEXT_MM * k * s
        pad = PAD_MM * kx * s
        y = 0.0
        for r, rh in enumerate(e.rows):
            row = e.cells[r] if r < len(e.cells) else []
            x = 0.0
            for c, cw in enumerate(e.cols):
                cell = row[c] if c < len(row) and row[c] else {}
                rect = QtCore.QRectF(x * kx * s, y * ky * s, cw * kx * s, rh * ky * s)
                if cell.get("bg"):
                    painter.fillRect(rect, QtGui.QColor(cell["bg"]))
                text = cell.get("t", "")
                if text:
                    painter.setFont(_font(cell, text_px))
                    painter.setPen(QtGui.QColor(cell.get("fg") or "#1b1b1d"))
                    align = {"center": QtCore.Qt.AlignHCenter,
                             "right": QtCore.Qt.AlignRight}.get(cell.get("a"),
                                                                 QtCore.Qt.AlignLeft)
                    painter.drawText(rect.adjusted(pad, 0, -pad, 0),
                                     int(align | QtCore.Qt.AlignVCenter), text)
                x += cw
            y += rh
        if e.grid:
            pen = QtGui.QPen(QtGui.QColor(GRID_COLOR), max(0.5, GRID_MM * k * s))
            painter.setPen(pen)
            painter.setBrush(QtCore.Qt.NoBrush)
            total_w, total_h = nw * kx * s, nh * ky * s
            y = 0.0
            for rh in [0.0] + list(e.rows):
                y += rh
                painter.drawLine(QtCore.QPointF(0, y * ky * s), QtCore.QPointF(total_w, y * ky * s))
            x = 0.0
            for cw in [0.0] + list(e.cols):
                x += cw
                painter.drawLine(QtCore.QPointF(x * kx * s, 0), QtCore.QPointF(x * kx * s, total_h))
    finally:
        painter.restore()
