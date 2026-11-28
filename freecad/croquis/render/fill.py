# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - fill (paint bucket)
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
fill.py (Croquis) - the paint bucket. The area around a point is found on a
picture of the sheet (what the board shows, or the drawing alone), then
turned into outlines in mm: a fill is a vector stroke (tool "fill") whose
points are its outline rings, (x, y, ring index), filled with the even-odd
rule. It stays sharp at any resolution and the erasers work on it.

Steps: pixels close to the colour under the click (tolerance), small gaps
of the line work closed first (gap), flood fill from the click, region
grown back by the gap and a little more so it tucks under the lines, then
its pixel edges chained into rings and simplified.
"""

from ..qt import QtCore, QtGui

GROW_MM = 0.25          # the fill goes this far under the lines around it
MIN_RING_PX = 6.0       # rings of a smaller area (pixels) are dropped


def _array(img):
    """(h, w, 3) uint8 array of a QImage laid on white."""
    import numpy as np
    w, h = img.width(), img.height()
    flat = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
    flat.fill(QtGui.QColor(255, 255, 255))
    p = QtGui.QPainter(flat)
    try:
        p.drawImage(0, 0, img)
    finally:
        p.end()
    bpl = flat.bytesPerLine()
    ptr = flat.constBits()
    if hasattr(ptr, "setsize"):
        ptr.setsize(h * bpl)
    buf = np.frombuffer(ptr, np.uint8, count=h * bpl)
    return buf.reshape(h, bpl)[:, :w * 4].reshape(h, w, 4)[:, :, :3].copy()


def _dilate(mask, radius):
    """Mask grown by `radius` pixels (8-neighbour steps)."""
    import numpy as np
    m = mask
    for _i in range(int(radius)):
        g = m.copy()
        g[1:, :] |= m[:-1, :]
        g[:-1, :] |= m[1:, :]
        g[:, 1:] |= m[:, :-1]
        g[:, :-1] |= m[:, 1:]
        g[1:, 1:] |= m[:-1, :-1]
        g[:-1, :-1] |= m[1:, 1:]
        g[1:, :-1] |= m[:-1, 1:]
        g[:-1, 1:] |= m[1:, :-1]
        m = g
    return np.asarray(m, dtype=bool)


def flood(open_mask, x, y):
    """Pixels of `open_mask` connected (4-neighbours) to (x, y): scanline
    fill, one numpy search per span."""
    import numpy as np
    h, w = open_mask.shape
    filled = np.zeros_like(open_mask, dtype=bool)
    if not open_mask[y, x]:
        return filled
    stack = [(x, y)]
    while stack:
        x, y = stack.pop()
        if filled[y, x] or not open_mask[y, x]:
            continue
        row = open_mask[y]
        stop = np.flatnonzero(~row[:x])
        left = int(stop[-1]) + 1 if stop.size else 0
        stop = np.flatnonzero(~row[x:])
        right = x + int(stop[0]) if stop.size else w
        filled[y, left:right] = True
        for ny in (y - 1, y + 1):
            if 0 <= ny < h:
                seg = open_mask[ny, left:right] & ~filled[ny, left:right]
                if seg.any():
                    d = np.diff(np.concatenate(([0], seg.astype(np.int8), [0])))
                    for s in np.flatnonzero(d == 1):
                        stack.append((left + int(s), ny))
    return filled


def region(img, x, y, tolerance=0.1, gap_px=0, grow_px=1):
    """Mask (numpy bool, h x w) of the area around pixel (x, y) of `img`:
    pixels within `tolerance` (0..1) of the colour under the point,
    connected to it, gaps up to about 2 x gap_px closed, grown by grow_px
    under the surrounding lines. None when the point is outside."""
    import numpy as np
    arr = _array(img)
    h, w = arr.shape[:2]
    if not (0 <= x < w and 0 <= y < h):
        return None
    seed = arr[y, x].astype(np.int16)
    diff = np.abs(arr.astype(np.int16) - seed).max(axis=2)
    barrier = diff > int(round(max(0.0, min(1.0, tolerance)) * 255))
    closed = _dilate(barrier, gap_px) if gap_px > 0 else barrier
    if closed[y, x]:            # clicked inside a narrow gap: no closing there
        closed, gap_px = barrier, 0
    mask = flood(~closed, x, y)
    if gap_px > 0:              # back into the corners the closing cut off
        mask = _dilate(mask, gap_px) & ~barrier | mask
    return _dilate(mask, grow_px) if grow_px > 0 else mask


# ----------------------------------------------------------------------
#  Mask -> outline rings
# ----------------------------------------------------------------------
def _edges(mask):
    """Directed pixel edges of the mask boundary, inside on the right
    (y down): {start corner: [end corners]}."""
    import numpy as np
    m = np.pad(mask, 1)
    out = {}

    def add(found, dx0, dy0, dx1, dy1):
        for py, px in zip(*found):
            px, py = int(px), int(py)
            out.setdefault((px + dx0, py + dy0), []).append((px + dx1, py + dy1))
    inner = m[1:-1, 1:-1]
    add(np.nonzero(inner & ~m[:-2, 1:-1]), 0, 0, 1, 0)      # top
    add(np.nonzero(inner & ~m[1:-1, 2:]), 1, 0, 1, 1)       # right
    add(np.nonzero(inner & ~m[2:, 1:-1]), 1, 1, 0, 1)       # bottom
    add(np.nonzero(inner & ~m[1:-1, :-2]), 0, 1, 0, 0)      # left
    return out


def _rings(edges):
    """Closed corner loops using every edge once."""
    rings = []
    while edges:
        start = next(iter(edges))
        ring = [start]
        cur = start
        while True:
            ends = edges.get(cur)
            if not ends:
                break
            nxt = ends.pop()
            if not ends:
                del edges[cur]
            if nxt == start:
                break
            ring.append(nxt)
            cur = nxt
        if len(ring) >= 4:
            rings.append(ring)
    return rings


def _area(ring):
    a = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        a += x0 * y1 - x1 * y0
    return a / 2.0


def _dp(pts, eps):
    """Douglas-Peucker on an open polyline (iterative)."""
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        (ax, ay), (bx, by) = pts[i], pts[j]
        dx, dy = bx - ax, by - ay
        n = (dx * dx + dy * dy) ** 0.5
        best, k = -1.0, None
        for m in range(i + 1, j):
            px, py = pts[m]
            d = abs(dy * (px - ax) - dx * (py - ay)) / n if n > 1e-12 else \
                ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5
            if d > best:
                best, k = d, m
        if k is not None and best > eps:
            keep[k] = True
            stack.append((i, k))
            stack.append((k, j))
    return [p for p, f in zip(pts, keep) if f]


def simplify(ring, eps=0.75):
    """Closed ring with its pixel stairs turned into straight runs."""
    if len(ring) < 5:
        return list(ring)
    # split at the corner farthest from the first one
    x0, y0 = ring[0]
    far = max(range(len(ring)), key=lambda i: (ring[i][0] - x0) ** 2 + (ring[i][1] - y0) ** 2)
    a = _dp(ring[:far + 1], eps)
    b = _dp(ring[far:] + ring[:1], eps)
    return a[:-1] + b[:-1]


def outline(mask, eps=0.75):
    """Rings [[(x, y) pixel corners], ...] of a mask, simplified."""
    out = []
    for ring in _rings(_edges(mask)):
        if abs(_area(ring)) < MIN_RING_PX:
            continue
        r = simplify(ring, eps)
        if len(r) >= 3:
            out.append(r)
    return out


def fill_points(img, x_mm, y_mm, scale, tolerance=0.1, gap_mm=1.5):
    """Stroke points (x mm, y mm, ring) of the fill at (x_mm, y_mm) on
    `img` (a picture of the sheet at `scale` px / mm); [] when nothing."""
    x, y = int(x_mm * scale), int(y_mm * scale)
    grow = max(1, int(round(GROW_MM * scale)))
    mask = region(img, x, y, tolerance, int(round(max(0.0, gap_mm) * scale / 2.0)), grow)
    if mask is None or not mask.any():
        return []
    pts = []
    for i, ring in enumerate(outline(mask)):
        pts.extend((round(px / scale, 2), round(py / scale, 2), float(i)) for px, py in ring)
    return pts


def rings_of(stroke):
    """Rings [[(x, y) mm], ...] of a fill stroke."""
    rings, cur, idx = [], [], None
    for x, y, r in stroke.points:
        if idx is not None and r != idx:
            rings.append(cur)
            cur = []
        idx = r
        cur.append((x, y))
    if cur:
        rings.append(cur)
    return rings


def path_of(stroke, scale):
    """QPainterPath (even-odd, sheet pixels) of a fill stroke."""
    path = QtGui.QPainterPath()
    path.setFillRule(QtCore.Qt.OddEvenFill)
    for ring in rings_of(stroke):
        if len(ring) >= 3:
            path.addPolygon(QtGui.QPolygonF([QtCore.QPointF(x * scale, y * scale)
                                             for x, y in ring]))
            path.closeSubpath()
    return path


def contains(stroke, x, y):
    """Is the sheet point (mm) inside the fill?"""
    return path_of(stroke, 1.0).contains(QtCore.QPointF(x, y))
