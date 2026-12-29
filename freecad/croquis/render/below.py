# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - what lies under a sheet, seen through it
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
below.py (Croquis) - light table: the pictures of the sheets lying under a
flat sheet, projected straight onto it (true size, along its normal), so
the drawing can be laid over them; the lines of Sketcher sketches too.
Shown on the board only, never stored nor exported. Only what is on or
behind the sheet's plane is drawn (a sheet crossing it is cut there), unless
`front` asks for what lies before it as well. Qt and numpy, no FreeCAD.
"""

import numpy as np

from ..qt import QtCore, QtGui
from .compositor import new_image

EDGE_ON = 0.03          # sheets closer to perpendicular than this are lines
CELLS = 32              # flat pieces of a curved sheet, each way
LEVEL = 0.002           # x the sheet's diagonal: still "on" its plane
EVERYWHERE = 1e7        # mm: the level when what is in front shows too
LINES = "#2864c8"       # sketch lines: seen on a white and on a black paper
LINE_WIDTH = 1 / 700.0  # ... x the long side of the picture


class _Target(object):
    """Points in space -> pixels of the picture and height over the sheet."""

    def __init__(self, support, w, h, front=False):
        self.s, self.w, self.h = support, w, h
        self.level = EVERYWHERE if front else \
            LEVEL * float(np.hypot(support.width, support.height)) * support.scale

    def __call__(self, points):
        s = self.s
        rel = np.asarray(points, dtype=float) - s.centre
        x = (rel.dot(s.xdir) / s.scale / s.width + 0.5) * self.w
        y = (0.5 - rel.dot(s.ydir) / s.scale / s.height) * self.h
        return np.stack([x, y], axis=-1), rel.dot(s.normal) - self.level


def _corners(support):
    w, h = support.width, support.height
    return support.points([(0, 0), (w, 0), (w, h), (0, h)])


def _shape(support):
    """Points enough to tell where a sheet is."""
    return support.grid(8).reshape(-1, 3) if support.curved else _corners(support)


def under(target, support, front=False):
    """True when a sheet has something to show under `target` (or before
    it, with `front`)."""
    if not support.curved and abs(float(target.normal.dot(support.normal))) < EDGE_ON:
        return False
    px, over = _Target(target, 1.0, 1.0, front)(_shape(support))
    return bool(over.min() <= 0 and (px.max(axis=0) > 0).all() and (px.min(axis=0) < 1).all())


def _transform(p0, px, py, w, h):
    """Affine map of a w x h picture: its top left, top right and bottom
    left corners go to p0, px and py."""
    return QtGui.QTransform((px[0] - p0[0]) / w, (px[1] - p0[1]) / w,
                            (py[0] - p0[0]) / h, (py[1] - p0[1]) / h, p0[0], p0[1])


def _reduced(img, factor):
    """Smaller copy when it will be shown much smaller (thin strokes stay)."""
    if factor >= 0.6:
        return img
    return img.scaled(max(1, int(img.width() * factor)), max(1, int(img.height() * factor)),
                      QtCore.Qt.IgnoreAspectRatio, QtCore.Qt.SmoothTransformation)


def _draw_flat(painter, to_px, support, img):
    px, over = to_px(_corners(support))
    if over.min() > 0:
        return
    size = max(np.linalg.norm(px[1] - px[0]) / img.width(),
               np.linalg.norm(px[3] - px[0]) / img.height())
    img = _reduced(img, float(size))
    w, h = img.width(), img.height()
    # part behind the plane: the rectangle cut by a line
    rect = [(0.0, 0.0), (w, 0.0), (w, h), (0.0, h)]
    keep = []
    for i in range(4):
        a, b = rect[i], rect[(i + 1) % 4]
        u, v = float(over[i]), float(over[(i + 1) % 4])
        if u <= 0:
            keep.append(a)
        if (u <= 0) != (v <= 0):
            t = u / (u - v)
            keep.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    painter.setTransform(_transform(px[0], px[1], px[3], float(w), float(h)))
    path = QtGui.QPainterPath()
    path.addPolygon(QtGui.QPolygonF([QtCore.QPointF(*p) for p in keep]))
    painter.setClipPath(path)
    painter.drawImage(0, 0, img)
    painter.setClipping(False)


def _draw_curved(painter, to_px, support, img):
    """Cell by cell: a curve sliding along another makes parallelograms."""
    n = CELLS
    px, over = to_px(support.grid(n))               # rows from bottom to top
    size = max(np.linalg.norm(np.diff(px, axis=1), axis=2).max() * n / img.width(),
               np.linalg.norm(np.diff(px, axis=0), axis=2).max() * n / img.height())
    img = _reduced(img, float(size))
    cw, ch = img.width() / float(n), img.height() / float(n)
    cells = []
    for j in range(n):
        for i in range(n):
            height = float(over[j, i] + over[j + 1, i + 1]) / 2.0
            if height <= 0:
                cells.append((height, i, j))
    for _height, i, j in sorted(cells):
        p0, p1, p2 = px[j + 1, i], px[j + 1, i + 1], px[j, i]
        a, b = p1 - p0, p2 - p0
        if abs(float(a[0] * b[1] - a[1] * b[0])) < 1e-3:
            continue                                # seen from the side
        painter.setTransform(_transform(p0, p1, p2, cw, ch))
        painter.drawImage(QtCore.QRectF(0, 0, cw, ch), img,
                          QtCore.QRectF(i * cw, (n - 1 - j) * ch, cw, ch))


def project(target, sheets, w, h, front=False):
    """Transparent w x h picture of `sheets`, [(support, QImage)], seen
    through the flat sheet `target`; the deepest ones first."""
    out = new_image(w, h)
    to_px = _Target(target, w, h, front)
    todo = sorted(((float(to_px(_shape(s))[1].mean()), k) for k, (s, img) in enumerate(sheets)
                   if not img.isNull() and under(target, s, front)))
    painter = QtGui.QPainter(out)
    try:
        painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, True)
        for _depth, k in todo:
            (_draw_curved if sheets[k][0].curved else _draw_flat)(painter, to_px, *sheets[k])
    finally:
        painter.end()
    return out


def project_lines(target, lines, w, h, front=False):
    """Transparent w x h picture of polylines in space, [N x 3 points], cut
    where they come before the sheet. The same clear line whatever the
    colours and widths of the 3D view."""
    out = new_image(w, h)
    to_px = _Target(target, w, h, front)
    path = QtGui.QPainterPath()
    for points in lines:
        px, over = to_px(points)
        drawing = False
        for i in range(len(px) - 1):
            a, b, u, v = px[i], px[i + 1], float(over[i]), float(over[i + 1])
            if u > 0 and v > 0:
                drawing = False
                continue
            start = a + (b - a) * (u / (u - v)) if u > 0 else a
            end = a + (b - a) * (u / (u - v)) if v > 0 else b
            if not drawing:
                path.moveTo(float(start[0]), float(start[1]))
            path.lineTo(float(end[0]), float(end[1]))
            drawing = v <= 0
    painter = QtGui.QPainter(out)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setPen(QtGui.QPen(QtGui.QColor(LINES), max(1.5, LINE_WIDTH * max(w, h)),
                                  QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin))
        painter.drawPath(path)
    finally:
        painter.end()
    return out


def stack(w, h, layers):
    """One picture of [(QImage, opacity)], bottom first."""
    out = new_image(w, h)
    painter = QtGui.QPainter(out)
    try:
        painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, True)
        for img, opacity in layers:
            painter.setOpacity(opacity)
            painter.drawImage(QtCore.QRectF(0, 0, w, h), img)
    finally:
        painter.end()
    return out
