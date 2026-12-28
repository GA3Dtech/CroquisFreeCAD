# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - 3D grid to pick the plane of a new sheet (geometry)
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
grid.py (Croquis) - the 3D grid sheets are placed with: a box or a cylinder
around the model, seen from inside (only its far walls show), with lines
every `step`.

What a line of sight picks on the wall it reaches:
  near a line    the surface through that line, across the wall: a plane of
                 the box, a plane holding the axis or across it, a cylinder
                 (circles of a disc);
  in a cell      the surface parallel to the wall, in the middle of the grid.
Choice.shifted() moves it from line to line. Pure Python and numpy: no
FreeCAD, no Qt.
"""

import math

from .support import _np, _unit

NEAR = 0.25             # a line is picked within this part of a cell
MAX_LINES = 60          # per direction: a smaller step is raised
ANGLE_STEP = 15         # degrees between the planes holding the axis
EMPTY_SIZE = 200.0      # grid of an empty document, mm


def nice_step(size):
    """1, 2 or 5 x 10^n: 5 to 13 cells over `size`."""
    raw = max(1e-6, float(size)) / 12.0
    p = 10.0 ** math.floor(math.log10(raw))
    return next((m * p for m in (1.0, 2.0, 5.0) if m * p >= raw * 0.999), 10.0 * p)


def _step_for(size, step):
    return nice_step(size) if not step or step <= 0 else max(float(step), size / MAX_LINES)


def _values(lo, hi, step):
    """Multiples of step from just under lo to just over hi."""
    a, b = math.floor(lo / step - NEAR), math.ceil(hi / step + NEAR)
    return [round(i * step, 6) + 0.0 for i in range(a, b + 1)]


def _nearest(values, x):
    return min(range(len(values)), key=lambda i: abs(values[i] - x))


class Choice(object):
    """A surface of a grid. family: "X" "Y" "Z" (plane across that axis),
    "height", "angle" (degrees) or "radius" of a cylinder; index in the
    grid's values of that family; cell: picked in a cell, not on a line."""

    def __init__(self, grid, family, index, cell=False):
        self.grid, self.family, self.index, self.cell = grid, family, index, cell

    @property
    def key(self):
        return self.family, self.index, self.cell

    @property
    def value(self):
        return self.grid.families[self.family][self.index]

    @property
    def curved(self):
        return self.family == "radius"

    def shifted(self, n):
        """The surface n lines further, stopping at the ends of the grid
        (angles go round)."""
        count = len(self.grid.families[self.family])
        i = self.index + n
        i = i % count if self.family == "angle" else max(0, min(count - 1, i))
        return Choice(self.grid, self.family, i, self.cell)

    def frame(self, eye):
        """Of a plane: (centre, normal towards the eye, up, width, height)."""
        np = _np()
        c, n, up, w, h = self.grid.plane(self.family, self.value)
        if float(np.dot(n, np.asarray(eye, dtype=float) - c)) < 0:
            n = -n
        return c, n, up, w, h

    def mesh(self):
        """Rows of points (rows, columns, 3) to show the surface."""
        np = _np()
        if self.curved:
            return self.grid.cylinder(self.value)
        c, n, up, w, h = self.grid.plane(self.family, self.value)
        x, y = np.cross(up, n) * (w / 2.0), up * (h / 2.0)
        return np.array([[c - x - y, c + x - y], [c - x + y, c + x + y]])

    def outline(self):
        """Closed or open polylines around the surface."""
        np = _np()
        m = self.mesh()
        if self.curved:
            return [m[0], m[1]]
        return [np.array([m[0, 0], m[0, 1], m[1, 1], m[1, 0], m[0, 0]])]


class BoxGrid(object):
    """Lines at the multiples of `step` of the global axes, around the box
    lo - hi."""

    def __init__(self, lo, hi, step=0.0):
        np = _np()
        lo, hi = np.asarray(lo, dtype=float), np.asarray(hi, dtype=float)
        self.step = _step_for(float((hi - lo).max()), step)
        self.values = [_values(lo[k], hi[k], self.step) for k in range(3)]
        self.families = dict(zip("XYZ", self.values))
        self.lo = np.array([v[0] for v in self.values])
        self.hi = np.array([v[-1] for v in self.values])
        self.centre = (self.lo + self.hi) / 2.0

    def plane(self, family, value):
        np = _np()
        k = "XYZ".index(family)
        n = np.eye(3)[k]
        c = self.centre.copy()
        c[k] = value
        up = np.eye(3)[1 if k == 2 else 2]
        x = np.abs(np.cross(up, n))
        size = self.hi - self.lo
        return c, n, up, float(size.dot(x)), float(size.dot(up))

    def lines(self, eye):
        """[(polyline, through the origin?)] of the walls seen from inside."""
        out = []
        for k in range(3):
            for wall, seen in ((self.hi[k], eye[k] < self.hi[k]),
                               (self.lo[k], eye[k] > self.lo[k])):
                if not seen:
                    continue
                for a in range(3):
                    if a == k:
                        continue
                    b = 3 - k - a               # the line runs along b
                    for v in self.values[a]:
                        p = self.centre.copy()
                        p[k], p[a], p[b] = wall, v, self.lo[b]
                        q = p.copy()
                        q[b] = self.hi[b]
                        out.append((_np().array([p, q]), v == 0))
        return out

    def pick(self, origin, direction):
        """Choice under a line of sight, or None beside the grid."""
        np = _np()
        o, d = np.asarray(origin, dtype=float), _unit(direction)
        enter, leave, wall = -np.inf, np.inf, None
        for k in range(3):
            if abs(d[k]) < 1e-9:
                if not self.lo[k] <= o[k] <= self.hi[k]:
                    return None
                continue
            t = sorted(((self.lo[k] - o[k]) / d[k], (self.hi[k] - o[k]) / d[k]))
            enter = max(enter, t[0])
            if t[1] < leave:
                leave, wall = t[1], k
        if enter > leave:
            return None
        p = o + d * leave
        best = None
        for a in range(3):
            if a != wall:
                i = _nearest(self.values[a], p[a])
                gap = abs(self.values[a][i] - p[a])
                if gap <= NEAR * self.step and (best is None or gap < best[0]):
                    best = (gap, a, i)
        if best is not None:
            return Choice(self, "XYZ"[best[1]], best[2])
        return Choice(self, "XYZ"[wall], _nearest(self.values[wall], self.centre[wall]), True)


class CylinderGrid(object):
    """Grid around an axis: circles, planes across the axis and planes
    holding it. point: on the axis; bottom, top: along the axis, measured
    from the origin of space; radii: more circles (the radius of a picked
    face)."""

    def __init__(self, point, axis, radius, bottom, top, step=0.0, radii=()):
        np = _np()
        self.axis = _unit(axis)
        self.step = _step_for(max(2.0 * radius, top - bottom), step)
        point = np.asarray(point, dtype=float)
        self.base = point - self.axis * float(point.dot(self.axis))     # height 0
        ref = np.eye(3)[0 if abs(self.axis[0]) < 0.9 else 1]
        self.x = _unit(ref - self.axis * float(ref.dot(self.axis)))
        self.y = np.cross(self.axis, self.x)
        circles = {r for r in _values(self.step, radius, self.step) if r > 0}
        circles |= {round(float(r), 6) for r in radii if r > 0}
        self.radii = sorted(circles)
        self.heights = _values(bottom, top, self.step)
        self.radius = self.radii[-1]
        self.families = {"radius": self.radii, "height": self.heights,
                         "angle": list(range(0, 180, ANGLE_STEP))}
        self.centre = self.base + self.axis * ((self.heights[0] + self.heights[-1]) / 2.0)

    def _at(self, r, degrees, z):
        np = _np()
        t = np.radians(np.asarray(degrees, dtype=float))[..., None]
        return self.base + self.axis * z + (self.x * np.cos(t) + self.y * np.sin(t)) * r

    def plane(self, family, value):
        size = self.heights[-1] - self.heights[0]
        if family == "height":
            return (self.base + self.axis * value, self.axis, self.y,
                    2.0 * self.radius, 2.0 * self.radius)
        n = self._at(1.0, value + 90.0, 0.0) - self.base
        return self.centre, n, self.axis, 2.0 * self.radius, size

    def cylinder(self, radius):
        np = _np()
        t = np.linspace(0.0, 360.0, 73)
        return np.array([self._at(radius, t, z) for z in (self.heights[0], self.heights[-1])])

    def lines(self, eye):
        np = _np()
        eye = np.asarray(eye, dtype=float)
        z = float((eye - self.base).dot(self.axis))
        out = []
        around = np.arange(0, 361, 5)
        lo, hi = self.heights[0], self.heights[-1]
        for wall, seen in ((hi, z < hi), (lo, z > lo)):
            if not seen:
                continue
            out += [(self._at(r, around, wall), False) for r in self.radii]
            for a in range(0, 360, ANGLE_STEP):
                out.append((np.array([self._at(self.radii[0], a, wall),
                                      self._at(self.radius, a, wall)]), a % 90 == 0))
        # the far half of the side: seen from inside
        out_dir = self._at(1.0, around, 0.0) - self.base
        rim = self._at(self.radius, around, (lo + hi) / 2.0)
        far = ((rim - eye) * out_dir).sum(axis=1) > 0
        for i, a in enumerate(around[:-1]):
            if far[i] and a % ANGLE_STEP == 0:
                out.append((np.array([self._at(self.radius, a, lo),
                                      self._at(self.radius, a, hi)]), a % 90 == 0))
        for v in self.heights:
            ring = self._at(self.radius, around, v)
            for i in range(len(around) - 1):
                if far[i] and far[i + 1]:
                    out.append((ring[i:i + 2], v == 0))
        return out

    def pick(self, origin, direction):
        np = _np()
        rel, d3 = np.asarray(origin, dtype=float) - self.base, _unit(direction)
        o = np.array([rel.dot(v) for v in (self.x, self.y, self.axis)])
        d = np.array([d3.dot(v) for v in (self.x, self.y, self.axis)])
        lo, hi = self.heights[0], self.heights[-1]
        enter, leave, side = -np.inf, np.inf, True
        a = d[0] ** 2 + d[1] ** 2
        c = o[0] ** 2 + o[1] ** 2 - self.radius ** 2
        if a > 1e-12:
            b = o[0] * d[0] + o[1] * d[1]
            delta = b * b - a * c
            if delta < 0:
                return None
            enter, leave = (-b - math.sqrt(delta)) / a, (-b + math.sqrt(delta)) / a
        elif c > 0:
            return None
        if abs(d[2]) > 1e-9:
            t = sorted(((lo - o[2]) / d[2], (hi - o[2]) / d[2]))
            enter = max(enter, t[0])
            if t[1] < leave:
                leave, side = t[1], False
        elif not lo <= o[2] <= hi:
            return None
        if enter > leave:
            return None
        p = o + d * leave
        rho = math.hypot(p[0], p[1])
        angle = math.degrees(math.atan2(p[1], p[0]))
        k = int(round(angle / ANGLE_STEP))
        cell = rho * math.radians(ANGLE_STEP)
        found = []
        gap = rho * math.radians(abs(angle - k * ANGLE_STEP))
        if gap <= NEAR * min(self.step, cell):
            found.append((gap, "angle", k % (180 // ANGLE_STEP)))
        family, x = ("height", p[2]) if side else ("radius", rho)
        i = _nearest(self.families[family], x)
        gap = abs(self.families[family][i] - x)
        if gap <= NEAR * self.step:
            found.append((gap, family, i))
        if found:
            _gap, family, i = min(found)
            return Choice(self, family, i)
        if side:
            return Choice(self, "radius", len(self.radii) - 1, True)
        return Choice(self, "height", _nearest(self.heights, (lo + hi) / 2.0), True)


def make(shape, lo=None, hi=None, step=0.0, size=0.0, face=None):
    """The grid around the box lo - hi (None: nothing in the document).
    shape: "box", "X" / "Y" / "Z" (cylinder along that axis) or "face"
    (cylinder of a picked face, given as (point, axis, radius)); step and
    size in mm, 0 = automatic."""
    np = _np()
    if lo is None:
        lo, hi = [-EMPTY_SIZE / 2.0] * 3, [EMPTY_SIZE / 2.0] * 3
    # clean numbers: the box of a round shape is a hair off
    lo, hi = np.round(np.asarray(lo, float), 2), np.round(np.asarray(hi, float), 2)
    if size and size > 0:
        mid = (lo + hi) / 2.0
        lo, hi = mid - size / 2.0, mid + size / 2.0
    if shape == "box":
        return BoxGrid(lo, hi, step)
    mid = (lo + hi) / 2.0
    radii = ()
    if shape == "face":
        point, axis, r = face
        point, axis, radii = np.asarray(point, float), _unit(axis), (r,)
    else:
        point, axis = mid, np.eye(3)["XYZ".index(shape)]
    corners = np.array([[(lo, hi)[i][0], (lo, hi)[j][1], (lo, hi)[k][2]]
                        for i in (0, 1) for j in (0, 1) for k in (0, 1)])
    along = corners.dot(axis)
    # radius: up to the middle of the sides (the model itself when it is round)
    sides = np.array([np.where(np.arange(3) == k, v, mid) for k in range(3) for v in (lo, hi)])
    rel = sides - point
    rel = rel - rel.dot(axis)[:, None] * axis
    radius = max([float(np.linalg.norm(rel, axis=1).max()), 1e-3] + list(radii))
    return CylinderGrid(point, axis, radius, float(along.min()), float(along.max()), step, radii)
