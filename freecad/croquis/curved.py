# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - sheets shown on a curved surface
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
curved.py (Croquis) - display of curved sheets in the 3D view, and the
curves and surfaces read from / written to the document.

A curved sheet is an ordinary sheet whose `Support` property holds two
crossing curves (support.CurvedSupport). Its flat image plane still holds
the render, hidden, so the file opens without the addon; the sheet object
itself draws the picture on the curved surface, with a light tint and grid
so a transparent sheet can be seen (`ShowSurface`; always there while drawing
in the 3D view).
"""

import FreeCAD as App

from . import support as sup

TEXTURE_MAX = 4096
TINT = (0.45, 0.62, 0.80)
LIFT = 0.002            # grid lines above the picture, ratio of the size


# ----------------------------------------------------------------------
#  3D display (Coin)
# ----------------------------------------------------------------------
def coin_image(q):
    """(size, bytes) of a QImage for SoTexture2 (bottom row first)."""
    from pivy import coin

    from .qt import QtCore, QtGui
    if max(q.width(), q.height()) > TEXTURE_MAX:
        q = q.scaled(TEXTURE_MAX, TEXTURE_MAX, QtCore.Qt.KeepAspectRatio,
                     QtCore.Qt.SmoothTransformation)
    q = q.convertToFormat(QtGui.QImage.Format_RGBA8888).mirrored(False, True)
    bits = q.constBits()
    if hasattr(bits, "setsize"):
        bits.setsize(q.sizeInBytes())
    return coin.SbVec2s(q.width(), q.height()), bytes(bits)


def _faces(n):
    """Coordinate indices of the (n x n) cells, column by column."""
    out = []
    for j in range(n):
        for i in range(n):
            k = j * (n + 1) + i
            out += [k, k + 1, k + n + 2, k + n + 1, -1]
    return out


def _lines(n, step):
    out = []
    for j in range(0, n + 1, step):
        out += [j * (n + 1) + i for i in range(n + 1)] + [-1]
        out += [i * (n + 1) + j for i in range(n + 1)] + [-1]
    return out


def build_scene(root, support, show_surface=True):
    """Fill the separator `root` with the surface: tint and grid, then the
    picture (its SoTexture2 is filled by set_picture)."""
    from pivy import coin
    root.removeAllChildren()
    n = sup.MESH
    pts = support.grid(n).reshape(-1, 3)
    hints = coin.SoShapeHints()
    hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
    hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE      # both sides
    root.addChild(hints)
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    root.addChild(light)
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, len(pts), [tuple(float(c) for c in p) for p in pts])
    root.addChild(coords)
    faces = _faces(n)
    surface = coin.SoSwitch()               # tint and grid: set_surface_shown
    root.addChild(surface)
    tint = coin.SoSeparator()
    mat = coin.SoMaterial()
    mat.diffuseColor = TINT
    mat.transparency = 0.85
    tint.addChild(mat)
    shape = coin.SoIndexedFaceSet()
    shape.coordIndex.setValues(0, len(faces), faces)
    tint.addChild(shape)
    surface.addChild(tint)
    grid = coin.SoSeparator()
    mat = coin.SoMaterial()
    mat.diffuseColor = TINT
    mat.transparency = 0.45
    grid.addChild(mat)
    style = coin.SoDrawStyle()
    style.lineWidth = 1
    grid.addChild(style)
    lines = _lines(n, n // 8)
    shape = coin.SoIndexedLineSet()
    shape.coordIndex.setValues(0, len(lines), lines)
    grid.addChild(shape)
    surface.addChild(grid)
    picture = coin.SoSeparator()
    offset = coin.SoPolygonOffset()         # in front of the tint: same surface
    offset.factor = -1.0
    offset.units = -1.0
    picture.addChild(offset)
    mat = coin.SoMaterial()
    mat.diffuseColor = (1.0, 1.0, 1.0)
    # the picture's holes are in its texture: a hair of transparency tells
    # viewport effects that only look at materials (ambient occlusion...)
    # not to take it for an opaque wall
    mat.transparency = 0.012
    picture.addChild(mat)
    quality = coin.SoComplexity()           # mipmaps: thin strokes seen from afar
    quality.textureQuality = 1.0
    picture.addChild(quality)
    picture.addChild(coin.SoTexture2())
    uv = [(i / float(n), j / float(n)) for j in range(n + 1) for i in range(n + 1)]
    tex = coin.SoTextureCoordinate2()
    tex.point.setValues(0, len(uv), uv)
    picture.addChild(tex)
    shape = coin.SoIndexedFaceSet()
    shape.coordIndex.setValues(0, len(faces), faces)
    picture.addChild(shape)
    root.addChild(picture)
    set_surface_shown(root, show_surface)


def _first(root, kind):
    """First node of a Coin class under `root`, or None."""
    from pivy import coin
    search = coin.SoSearchAction()
    search.setType(kind.getClassTypeId())
    search.setInterest(coin.SoSearchAction.FIRST)
    search.setSearchingAll(True)
    search.apply(root)
    path = search.getPath()
    return path.getTail() if path is not None else None


def set_surface_shown(root, shown):
    """Show or hide the tint and grid; the picture is left alone."""
    from pivy import coin
    switch = _first(root, coin.SoSwitch)
    if switch is None:                      # not built yet
        return False
    switch.whichChild = coin.SO_SWITCH_ALL if shown else coin.SO_SWITCH_NONE
    return True


def set_picture(root, q):
    """Put a QImage on the surface built by build_scene."""
    from pivy import coin
    texture = _first(root, coin.SoTexture2)
    if texture is None:
        return False
    size, raw = coin_image(q)
    texture.image.setValue(size, 4, raw)
    return True


# ----------------------------------------------------------------------
#  Curves of the document
# ----------------------------------------------------------------------
def smooth_curve(points):
    """Points the curve goes through -> dense points (two: a line)."""
    import Part
    pts = [App.Vector(*p) for p in points]
    if len(pts) <= 2 or len(pts) > 200:         # already a dense polyline
        return [tuple(p) for p in pts]
    curve = Part.BSplineCurve()
    curve.interpolate(pts)
    return [tuple(p) for p in curve.toShape().discretize(Number=sup.SAMPLES)]


def shape_curve(shape):
    """(dense points, plane normal or None) of an edge or a wire."""
    edges = list(shape.Edges)
    if not edges:
        raise sup.SupportError("no curve in the selected object")
    import Part
    if len(edges) > 1:
        chains = Part.sortEdges(edges)
        if len(chains) != 1:
            raise sup.SupportError("the edges do not make one curve")
        edges = chains[0]
    wire = Part.Wire(edges)
    if wire.isClosed():
        raise sup.SupportError("the curve is closed")
    pts = []
    for e in wire.OrderedEdges:
        part = [tuple(p) for p in e.discretize(Number=sup.SAMPLES)]
        if e.Orientation == "Reversed":
            part.reverse()
        if pts and sum((a - b) ** 2 for a, b in zip(pts[-1], part[0])) > \
                sum((a - b) ** 2 for a, b in zip(pts[-1], part[-1])):
            part.reverse()
        pts += part
    straight = len(edges) == 1 and edges[0].Curve.TypeId in ("Part::GeomLine",
                                                             "Part::GeomLineSegment")
    plane = None if straight else wire.findPlane()
    return pts, (tuple(plane.Axis) if plane is not None else None)


def surface_shape(support, n=24):
    """Part face of a curved support (B-spline through a grid of points)."""
    import Part
    g = support.grid(n)
    surf = Part.BSplineSurface()
    surf.interpolate([[App.Vector(*[float(c) for c in p]) for p in row] for row in g])
    return surf.toShape()


def stroke_edges(stroke, support):
    """Part edges of a stroke's centre line on its support: exact Bezier
    curves on a plane, B-splines through mapped points on a surface."""
    import Part

    from .render import stroke_geom as geom
    pts = [(p[0], p[1]) for p in stroke.points]
    chain = pts
    if stroke.kind != "vector":
        chain = geom.fit_chain(pts, 0.3) if len(pts) > 2 else \
            (geom.line_chain(pts[0][0], pts[0][1], pts[1][0], pts[1][1])
             if len(pts) == 2 else [])
        chain = [(p[0], p[1]) for p in chain]
    if len(chain) < 4:
        return []
    edges = []
    if not support.curved:
        for i in range(0, len(chain) - 3, 3):
            poles = [App.Vector(*[float(c) for c in p]) for p in support.points(chain[i:i + 4])]
            if max((q - poles[0]).Length for q in poles) < 1e-7:
                continue
            curve = Part.BezierCurve()
            curve.setPoles(poles)
            edges.append(curve.toShape())
        return edges
    for i in range(0, len(chain) - 3, 3):       # one curve per segment: corners stay sharp
        flat = [(p[0], p[1]) for p in geom.sample_chain(chain[i:i + 4], 2.0)]
        if len(flat) < 4:
            p0, p1, p2, p3 = chain[i:i + 4]
            flat = [geom._bez(p0, p1, p2, p3, t / 4.0) for t in range(5)]
        pts3 = [App.Vector(*[float(c) for c in p]) for p in support.points(flat)]
        clean = [pts3[0]]
        for p in pts3[1:]:
            if (p - clean[-1]).Length > 1e-6:
                clean.append(p)
        if len(clean) < 2:
            continue
        curve = Part.BSplineCurve()
        curve.interpolate(clean)
        edges.append(curve.toShape())
    return edges
