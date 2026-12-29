# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - where a sheet lies in space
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
support.py (Croquis) - the surface a sheet lies on: a plane (every ordinary
sheet) or a curved surface made by two crossing curves, one sliding along
the other:

    S(u, v) = A(u) + B(v) - P        P: where the curves cross

A gives the width of the sheet, B its height; both are walked by arc
length, so the drawing is not stretched along them (it is, a little, away
from them when both are curved). Both supports answer the same questions:
the 3D point of a sheet point, and the sheet point a ray hits. Pure Python
and numpy: no FreeCAD, no Qt (points are (x, y, z) tuples).

Sheet points are in mm, origin at the top left corner, y down.
"""

import json

SAMPLES = 257           # points kept on each curve
MESH = 64               # cells of the displayed / picked mesh, each way
LONG_SIDE = 297.0       # mm of the sheet; the Scale gives the real size
MIN_SIDE = 20.0
MAX_GAP = 0.1           # curves further apart than this x their length do not cross
MIN_ANGLE = 0.1         # sine of the angle under which the curves are parallel


class SupportError(ValueError):
    pass


def _np():
    import numpy as np
    return np


def _unit(v):
    np = _np()
    n = float(np.linalg.norm(v))
    if n < 1e-12:
        raise SupportError("no direction")
    return np.asarray(v, dtype=float) / n


def resample(points, count=SAMPLES):
    """(count, 3) array of points evenly spaced along a polyline, and its
    length."""
    np = _np()
    p = np.asarray(points, dtype=float)
    if p.ndim != 2 or p.shape[1] != 3 or len(p) < 2 or not np.isfinite(p).all():
        raise SupportError("a curve needs at least two 3D points")
    steps = np.linalg.norm(np.diff(p, axis=0), axis=1)
    keep = np.concatenate(([True], steps > 1e-9))
    p = p[keep]
    if len(p) < 2:
        raise SupportError("the curve has no length")
    s = np.concatenate(([0.0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))))
    t = np.linspace(0.0, s[-1], count)
    return np.stack([np.interp(t, s, p[:, k]) for k in range(3)], axis=1), float(s[-1])


def _closest_on_segments(p1, q1, p2, q2):
    """Closest points of two segments."""
    np = _np()
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, b = d1.dot(d1), d2.dot(d2), d1.dot(d2)
    c, f = d1.dot(r), d2.dot(r)
    det = a * e - b * b
    s = float(np.clip((b * f - c * e) / det, 0, 1)) if det > 1e-12 * a * e else 0.0
    t = (b * s + f) / e
    if t < 0:
        t, s = 0.0, float(np.clip(-c / a, 0, 1))
    elif t > 1:
        t, s = 1.0, float(np.clip((b - c) / a, 0, 1))
    return p1 + d1 * s, p2 + d2 * t


def crossing(a, b):
    """(point on a, point on b, index on a, index on b, distance) where two
    sampled curves come closest."""
    np = _np()
    d = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
    i, j = np.unravel_index(int(np.argmin(d)), d.shape)
    best = (a[i], b[j], int(i), int(j), float(d[i, j]))
    for m in range(max(0, i - 2), min(len(a) - 1, i + 2)):
        for n in range(max(0, j - 2), min(len(b) - 1, j + 2)):
            p, q = _closest_on_segments(a[m], a[m + 1], b[n], b[n + 1])
            dist = float(np.linalg.norm(p - q))
            if dist < best[4] - 1e-12:
                best = (p, q, int(i), int(j), dist)
    return best


def _tangent(c, i):
    return _unit(c[min(len(c) - 1, i + 1)] - c[max(0, i - 1)])


class FlatSupport(object):
    """Plane of an ordinary sheet: centre, unit axes (x right, y up), mm in
    space per sheet mm, sheet size."""

    curved = False

    def __init__(self, centre, xdir, ydir, scale, width, height):
        np = _np()
        self.centre = np.asarray(centre, dtype=float)
        self.xdir, self.ydir = _unit(xdir), _unit(ydir)
        self.normal = np.cross(self.xdir, self.ydir)
        self.scale, self.width, self.height = float(scale), float(width), float(height)

    def points(self, xy):
        """(n, 3) array of the 3D points of sheet points [(x, y), ...]."""
        np = _np()
        p = np.asarray([(q[0], q[1]) for q in xy], dtype=float).reshape(-1, 2)
        dx = (p[:, 0] - self.width / 2.0) * self.scale
        dy = (self.height / 2.0 - p[:, 1]) * self.scale
        return self.centre + dx[:, None] * self.xdir + dy[:, None] * self.ydir

    def normal_at(self, x, y):
        return self.normal

    def hit(self, origin, direction, inside=True):
        """Sheet point (x, y) a line hits, or None (inside: only on the
        sheet itself)."""
        np = _np()
        o, d = np.asarray(origin, dtype=float), _unit(direction)
        den = float(d.dot(self.normal))
        if abs(den) < 1e-6:
            return None
        q = o + d * (float((self.centre - o).dot(self.normal)) / den) - self.centre
        x = float(q.dot(self.xdir)) / self.scale + self.width / 2.0
        y = self.height / 2.0 - float(q.dot(self.ydir)) / self.scale
        if inside and not (0 <= x <= self.width and 0 <= y <= self.height):
            return None
        return x, y


class CurvedSupport(object):
    """Surface of a curve sliding along another (see the module text). a:
    curve along the width (left to right), b: along the height (bottom to
    top), both sampled evenly; b is moved to cross a exactly."""

    curved = True

    def __init__(self, a, b):
        np = _np()
        self.a, self.length_a = resample(a)
        b, self.length_b = resample(b)
        pa, pb, i, j, gap = crossing(self.a, b)
        if gap > MAX_GAP * max(self.length_a, self.length_b):
            raise SupportError("the curves do not cross (%.3g mm apart)" % gap)
        ta, tb = _tangent(self.a, i), _tangent(b, j)
        if float(np.linalg.norm(np.cross(ta, tb))) < MIN_ANGLE:
            raise SupportError("the curves are parallel where they cross")
        self.b = b - pb             # offsets from the crossing point
        self.crossing = pa
        self.gap = gap
        self.cross_uv = (i / float(len(self.a) - 1), j / float(len(b) - 1))
        long_side = max(self.length_a, self.length_b)
        self.scale = long_side / LONG_SIDE
        self.width = max(MIN_SIDE, round(self.length_a / self.scale, 2))
        self.height = max(MIN_SIDE, round(self.length_b / self.scale, 2))
        self._mesh = None

    # --- storage
    def to_json(self):
        np = _np()
        return json.dumps({"kind": "sweep", "a": np.round(self.a, 5).tolist(),
                           "b": np.round(self.b + self.crossing, 5).tolist()},
                          separators=(",", ":"))

    @classmethod
    def from_json(cls, text):
        d = json.loads(text)
        if d.get("kind") != "sweep":
            raise SupportError("unknown support %r" % (d.get("kind"),))
        return cls(d["a"], d["b"])

    # --- geometry
    @staticmethod
    def _at(curve, t):
        """Points at parameters t (0..1); beyond the ends, along the end
        segments."""
        np = _np()
        n = len(curve) - 1
        q = np.asarray(t, dtype=float) * n
        i = np.clip(np.floor(q).astype(int), 0, n - 1)
        f = (q - i)[..., None]
        return curve[i] * (1 - f) + curve[i + 1] * f

    def at_uv(self, u, v):
        return self._at(self.a, u) + self._at(self.b, v)

    def points(self, xy):
        np = _np()
        p = np.asarray([(q[0], q[1]) for q in xy], dtype=float).reshape(-1, 2)
        return self.at_uv(p[:, 0] / self.width, 1.0 - p[:, 1] / self.height)

    def normal_at(self, x, y):
        np = _np()
        n = len(self.a) - 1
        i = int(np.clip(round(x / self.width * n), 0, n))
        j = int(np.clip(round((1.0 - y / self.height) * n), 0, n))
        return _unit(np.cross(_tangent(self.a, i), _tangent(self.b, j)))

    def grid(self, n=MESH):
        """(n + 1, n + 1, 3) points, first index v (bottom to top)."""
        np = _np()
        t = np.linspace(0.0, 1.0, n + 1)
        return self._at(self.a, t)[None, :, :] + self._at(self.b, t)[:, None, :]

    def _triangles(self):
        """Corners of the mesh triangles and their (u, v), cached."""
        if self._mesh is None:
            np = _np()
            g = self.grid()
            t = np.linspace(0.0, 1.0, MESH + 1)
            uv = np.stack(np.meshgrid(t, t), axis=2)

            def tri(m, k):
                m00, m10 = m[:-1, :-1], m[:-1, 1:]
                m01, m11 = m[1:, :-1], m[1:, 1:]
                return np.concatenate([np.stack([m00, m10, m11], axis=2).reshape(-1, 3, k),
                                       np.stack([m00, m11, m01], axis=2).reshape(-1, 3, k)])
            self._mesh = tri(g, 3), tri(uv, 2)
        return self._mesh

    def hit(self, origin, direction, inside=True):
        """Sheet point (x, y) of the first hit of a ray, or None. (`inside`
        is accepted for the common interface: there is nothing outside.)"""
        np = _np()
        tri, uv = self._triangles()
        o, d = np.asarray(origin, dtype=float), _unit(direction)
        e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        h = np.cross(d, e2)
        det = (e1 * h).sum(axis=1)
        size = np.linalg.norm(e1, axis=1) * np.linalg.norm(e2, axis=1)
        ok = np.abs(det) > 1e-9 * size
        inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
        s = o - tri[:, 0]
        b1 = (s * h).sum(axis=1) * inv
        q = np.cross(s, e1)
        b2 = (q * d).sum(axis=1) * inv
        t = (e2 * q).sum(axis=1) * inv
        eps = 1e-6
        good = ok & (b1 >= -eps) & (b2 >= -eps) & (b1 + b2 <= 1 + eps) & (t > 0)
        if not good.any():
            return None
        k = int(np.argmin(np.where(good, t, np.inf)))
        w = uv[k, 0] * (1 - b1[k] - b2[k]) + uv[k, 1] * b1[k] + uv[k, 2] * b2[k]
        return float(w[0]) * self.width, (1.0 - float(w[1])) * self.height


def under_ray(supports, origin, direction):
    """[(index, (x, y))] of the supports a line of sight meets in front of
    its origin, nearest first."""
    np = _np()
    o, d = np.asarray(origin, dtype=float), _unit(direction)
    found = []
    for i, lie in enumerate(supports):
        xy = lie.hit(o, d)
        if xy is not None:
            depth = float((lie.points([xy])[0] - o).dot(d))
            if depth > 0:
                found.append((depth, i, xy))
    return [(i, xy) for _t, i, xy in sorted(found)]


def facing(normal, toward=(1.0, -1.0, 1.0)):
    """True when a sheet with this normal is seen the right way round from
    the standard isometric view."""
    return float(_np().dot(normal, toward)) >= 0


def oriented_curves(a, b, toward=(1.0, -1.0, 1.0)):
    """(a, b) ordered and directed so the drawing reads normally: b is the
    more vertical one and goes up, a goes to the right seen from `toward`."""
    np = _np()
    a, b = resample(a)[0], resample(b)[0]
    _pa, _pb, i, j, _gap = crossing(a, b)
    ta, tb = _tangent(a, i), _tangent(b, j)
    if abs(ta[2]) > abs(tb[2]) + 1e-6:
        a, b, ta, tb = b, a, tb, ta
    up = (0.0, 0.0, 1.0) if abs(tb[2]) > 0.05 else (0.0, 1.0, 0.0)
    if float(np.dot(tb, up)) < 0:
        b, tb = b[::-1], -tb
    if not facing(np.cross(ta, tb), toward):
        a = a[::-1]
    return a, b


def frame_from_line(p1, p2, direction, depth=None, toward=(1.0, -1.0, 1.0)):
    """The plane standing on a line drawn on the screen: it holds the line
    and the viewing direction. Returns (centre, xdir, ydir, width, height)
    in space units: axes along the line and the view, y being the more
    vertical one (going up), the sheet facing `toward`. The line's own
    slant along the view is ignored (its length is the one seen). depth:
    size along the view (default: A4 proportions)."""
    np = _np()
    p1, p2 = np.asarray(p1, dtype=float), np.asarray(p2, dtype=float)
    d = _unit(direction)
    line = p2 - p1
    line = line - d * float(line.dot(d))
    length = float(np.linalg.norm(line))
    if length < 1e-6:
        raise SupportError("the line is too short")
    along = line / length
    depth = float(depth) if depth is not None else length * 210.0 / 297.0
    axes = [(along, length), (d, depth)]
    if abs(axes[0][0][2]) > abs(axes[1][0][2]):
        axes.reverse()
    (x, w), (y, h) = axes
    # a level plane (seen from the side): away from the viewer reads as up
    if abs(y[2]) > 0.05:
        if y[2] < 0:
            y = -y
    elif y is not d:
        (x, w), (y, h) = (y, h), (x, w)
    if not facing(np.cross(x, y), toward):
        x = -x
    return (p1 + p2) / 2.0, x, y, w, h
