# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - public API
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
api.py (Croquis) - the stable public API, for scripts, macros and other
addons, in the GUI or in freecadcmd. Plain Python: no server, no network.

    from freecad.croquis import api
    s = api.create_sheet("MyDoc", format="A5L", plane="XZ")
    api.add_strokes(s["name"], [{"tool": "spline", "points": [[20, 100], [80, 40],
                                 [160, 90]]}], doc="MyDoc")
    api.render_png(s["name"], "/tmp/sketch.png", doc="MyDoc")

Contract:
  * no dialog; works in freecadcmd except the functions marked GUI;
  * documents: a document object, its name, or None for the active one;
    sheets: a sheet object or its name (Name or Label) in `doc`;
  * lengths in millimetres on the sheet (origin top left, y down),
    colours "#rrggbb", returns made of dict / list / str / number / bool
    only (json.dumps works on every result);
  * one FreeCAD transaction (undo step) per call that changes a document;
  * errors are the typed exceptions of errors.py;
  * API_VERSION follows semantic versioning: a minor bump adds functions
    or optional arguments, a major bump breaks callers.

Stroke format of add_strokes() / list_strokes():
    {"tool": "pencil" | "grease" | "marker" | "highlight" | "eraser"
             | "line" | "spline" | "arrow" | "fill",
     "points": [[x, y, pressure], ...]   raster tools and eraser (mm, 0..1;
                                         pressure optional, default 1)
               [[x, y], ...]             line / spline: points the curve goes
                                         through (2 for a line)
     "bezier": [[x, y], ...]             line / spline instead of "points":
                                         Bezier chain P0 C1 C2 P1 ... (3n + 1)
     "color": "#rrggbb" or "#rrggbbaa" (alpha multiplies the opacity),
     "size": mm (max width for line / spline),
     "opacity": 0..1, "layer": layer key ("*" = all layers, eraser only),
     "profile": {"peak": 0..1, "tin": 0..1, "tout": 0..1}  line / spline / arrow
     "heads": {"start": bool, "end": bool, "style": "open" | "filled" | "dot",
               "size": mm (0 = from the width)}                arrow only
     "rings": [[[x, y], ...], ...]       fill only: outlines (mm), filled
                                         with the even-odd rule}
Missing optional fields take the tool defaults (model.TOOLS).
"""

import inspect
import os
import re
import tempfile

import FreeCAD as App

from . import model
from .errors import (
    GuiRequiredError,  # noqa: F401  (part of the API, raised by capture.py)
    InvalidArgumentError,
    InvalidStrokeError,
    ModuleUnavailableError,
    NoDocumentError,
    SheetNotFoundError,
)
from .i18n import tr

API_VERSION = "1.14.0"

_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_COLOR_ALPHA = re.compile(r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")


def _color_alpha(color, error=None):
    """("#rrggbb", alpha 0..1) of "#rrggbb" or "#rrggbbaa" (CSS order)."""
    if not isinstance(color, str) or not _COLOR_ALPHA.match(color):
        raise (error or InvalidArgumentError)(
            "color must be '#rrggbb' or '#rrggbbaa', got %r" % (color,))
    alpha = int(color[7:9], 16) / 255.0 if len(color) == 9 else 1.0
    return color[:7].lower(), alpha


# ----------------------------------------------------------------------
#  Helpers
# ----------------------------------------------------------------------
def _ensure_qt():
    """Rendering needs a QGuiApplication: create an offscreen one in
    freecadcmd (the GUI already has its own)."""
    from .qt import QtCore, QtGui, use_offscreen_without_display
    if QtCore.QCoreApplication.instance() is None:
        use_offscreen_without_display()
        _ensure_qt.app = QtGui.QGuiApplication(["croquis"])


def _doc(doc):
    if doc is None:
        if App.ActiveDocument is None:
            raise NoDocumentError("no document given and no active document")
        return App.ActiveDocument
    if isinstance(doc, str):
        if doc in App.listDocuments():
            return App.getDocument(doc)
        for d in App.listDocuments().values():
            if d.Label == doc:
                return d
        raise NoDocumentError("no open document named %r" % doc)
    if not hasattr(doc, "Objects"):
        raise NoDocumentError("not a FreeCAD document: %r" % (doc,))
    return doc


def _sheet(sheet, doc=None):
    from . import sheet as sheet_mod
    if isinstance(sheet, str):
        d = _doc(doc)
        obj = d.getObject(sheet)
        if obj is None:
            matches = d.getObjectsByLabel(sheet)
            obj = matches[0] if matches else None
        if obj is None:
            raise SheetNotFoundError("no object %r in document %r" % (sheet, d.Name))
    else:
        obj = sheet
    if not sheet_mod.is_sheet(obj):
        # an image plane of a sheet stands for its sheet
        owner = [o for o in getattr(obj, "InList", []) if sheet_mod.is_sheet(o)]
        if not owner:
            raise SheetNotFoundError("%r is not a Croquis sheet"
                                     % getattr(obj, "Name", obj))
        obj = owner[0]
    return obj


def _transaction(doc, name, fn):
    doc.openTransaction(name)
    try:
        res = fn()
    except Exception:
        doc.abortTransaction()
        raise
    doc.commitTransaction()
    return res


def _format_key(w, h):
    for key, _label, fw, fh in model.FORMATS:
        if abs(fw - w) < 1e-6 and abs(fh - h) < 1e-6:
            return key
    return "custom"


def _num(value, name, lo=None, hi=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidArgumentError("%s must be a number, got %r" % (name, value))
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        raise InvalidArgumentError("%s must be in [%s, %s], got %r" % (name, lo, hi, value))
    return float(value)


def _sheet_info(obj):
    from . import sheet as sheet_mod
    from . import techdraw
    data = sheet_mod.sheet_data(obj)
    nb = sheet_mod.notebook_of(obj)
    counts = {}
    for s in data.strokes:
        counts[s.layer] = counts.get(s.layer, 0) + 1
    return {
        "name": obj.Name,
        "label": obj.Label,
        "document": obj.Document.Name,
        "format": _format_key(data.width, data.height),
        "width_mm": data.width,
        "height_mm": data.height,
        "dpi": data.dpi,
        "paper": data.paper,
        "plane": sheet_mod.plane_of(obj),
        "curved": sheet_mod.is_curved(obj),
        "surface_visible": sheet_mod.surface_visible(obj),
        "image_plane": obj.ImagePlane.Name if obj.ImagePlane is not None else None,
        "strokes": len(data.strokes),
        "images": len(data.images()),
        "texts": len(data.texts()),
        "scale": float(getattr(obj, "Scale", 1.0)),
        "underlay": data.underlay,
        "strokes_per_layer": counts,
        "layers": [{"key": k, "label": label, "blend": blend,
                    "visible": bool(data.layers[k]["visible"]),
                    "opacity": float(data.layers[k]["opacity"]),
                    "erasable": k in model.ERASABLE_LAYERS}
                   for k, label, blend in model.LAYERS],
        "format_version": data.version,
        "notebook": nb.Name if nb is not None else None,
        "techdraw_views": [v.Name for v in techdraw.views_of(obj)],
    }


def _stroke_out(index, s):
    if s.kind == "vector":
        pts = [[round(p[0], 3), round(p[1], 3)] for p in s.points]
        prof = s.profile()
        geom = {"bezier": pts, "profile": dict((k, prof[k]) for k in model.DEFAULT_PROFILE)}
        if s.tool == "arrow":
            geom["heads"] = {"start": prof["head_start"], "end": prof["head_end"],
                             "style": prof["head_style"], "size": prof["head_size"]}
    elif s.kind == "fill":
        from .render import fill
        geom = {"rings": [[[round(x, 3), round(y, 3)] for x, y in r] for r in fill.rings_of(s)]}
    else:
        geom = {"points": [[round(p[0], 3), round(p[1], 3), round(p[2], 3)] for p in s.points]}
    d = {"index": index, "tool": s.tool, "kind": s.kind, "color": s.color,
         "size": s.size, "opacity": s.opacity, "layer": s.layer}
    d.update(geom)
    return d


def _point(p, i, with_pressure):
    if not isinstance(p, (list, tuple)) or len(p) not in (2, 3):
        raise InvalidStrokeError("point %d must be [x, y] or [x, y, pressure], got %r" % (i, p))
    try:
        x = _num(p[0], "x")
        y = _num(p[1], "y")
        pr = _num(p[2], "pressure", 0.0, 1.0) if len(p) == 3 else 1.0
    except InvalidArgumentError as exc:
        raise InvalidStrokeError("point %d: %s" % (i, exc))
    return (x, y, pr) if with_pressure else (x, y)


def _heads(h):
    """Arrow head params from the API form {"start", "end", "style", "size"}."""
    if not isinstance(h, dict) or set(h) - {"start", "end", "style", "size"}:
        raise InvalidStrokeError("heads keys are start, end, style, size; got %r" % (h,))
    out = {"head_start": model.DEFAULT_ARROW["head_start"],
           "head_end": model.DEFAULT_ARROW["head_end"],
           "head_style": model.DEFAULT_ARROW["head_style"],
           "head_size": model.DEFAULT_ARROW["head_size"]}
    for key in ("start", "end"):
        if key in h:
            if not isinstance(h[key], bool):
                raise InvalidStrokeError("heads.%s must be True or False" % key)
            out["head_" + key] = h[key]
    if "style" in h:
        if h["style"] not in model.ARROW_STYLES:
            raise InvalidStrokeError("heads.style must be one of %s, got %r"
                                     % (", ".join(model.ARROW_STYLES), h["style"]))
        out["head_style"] = h["style"]
    if "size" in h:
        try:
            out["head_size"] = _num(h["size"], "heads.size", 0.0, 100.0)
        except InvalidArgumentError as exc:
            raise InvalidStrokeError(str(exc))
    return out


def stroke_from_dict(d):
    """model.Stroke from the API stroke format (strict validation)."""
    from .render import stroke_geom as geom
    if not isinstance(d, dict):
        raise InvalidStrokeError("a stroke must be a dict, got %r" % (d,))
    known = {"tool", "points", "bezier", "color", "size", "opacity", "layer", "profile",
             "heads", "rings"}
    extra = set(d) - known
    if extra:
        raise InvalidStrokeError("unknown stroke field(s): %s" % ", ".join(sorted(extra)))
    tool = d.get("tool")
    if tool not in model.TOOLS:
        raise InvalidStrokeError("tool must be one of %s, got %r"
                                 % (", ".join(model.TOOL_KEYS), tool))
    t = model.TOOLS[tool]
    color, alpha = _color_alpha(d.get("color", t["color"]), InvalidStrokeError)
    try:
        size = _num(d.get("size", t["size"]), "size", 0.0 if tool == "fill" else 0.01, 200.0)
        opacity = _num(d.get("opacity", t["opacity"]), "opacity", 0.0, 1.0) * alpha
    except InvalidArgumentError as exc:
        raise InvalidStrokeError(str(exc))
    layer = d.get("layer", t["layer"])
    if t["kind"] == "eraser":
        if layer != model.ALL_LAYERS and layer not in model.ERASABLE_LAYERS:
            raise InvalidStrokeError("an eraser works on '*' or one of %s, got %r"
                                     % (", ".join(model.ERASABLE_LAYERS), layer))
    elif layer not in model.ERASABLE_LAYERS:
        raise InvalidStrokeError("layer must be one of %s, got %r"
                                 % (", ".join(model.ERASABLE_LAYERS), layer))
    params = None
    if "rings" in d and t["kind"] != "fill":
        raise InvalidStrokeError("'rings' is for fill strokes")
    if t["kind"] == "fill":
        if set(d) & {"points", "bezier", "profile", "heads"}:
            raise InvalidStrokeError("a fill stroke has 'rings' only")
        rings = d.get("rings")
        if not isinstance(rings, (list, tuple)) or not rings:
            raise InvalidStrokeError("'rings' must be a non-empty list of outlines")
        pts = []
        for i, ring in enumerate(rings):
            if not isinstance(ring, (list, tuple)) or len(ring) < 3:
                raise InvalidStrokeError("ring %d needs at least 3 points" % i)
            pts.extend(_point(p, j, False) + (float(i),) for j, p in enumerate(ring))
    elif t["kind"] == "vector":
        if ("points" in d) == ("bezier" in d):
            raise InvalidStrokeError("a %s stroke needs either 'points' or 'bezier'" % tool)
        if "bezier" in d:
            chain = [_point(p, i, False) for i, p in enumerate(d["bezier"])]
            if len(chain) < 4 or (len(chain) - 1) % 3:
                raise InvalidStrokeError("'bezier' needs 3n + 1 points (n >= 1), got %d"
                                         % len(chain))
        else:
            anchors = [_point(p, i, False) for i, p in enumerate(d["points"])]
            if len(anchors) < 2:
                raise InvalidStrokeError("a %s stroke needs at least 2 points" % tool)
            if tool == "line" and len(anchors) != 2:
                raise InvalidStrokeError("a line has exactly 2 points, got %d" % len(anchors))
            straight = tool == "line" or (tool == "arrow" and len(anchors) == 2)
            chain = geom.line_chain(*(anchors[0] + anchors[1])) if straight \
                else geom.anchors_to_chain(anchors)
        pts = [(x, y, 1.0) for x, y in chain]
        prof = dict(model.DEFAULT_PROFILE if tool != "arrow" else
                    dict((k, model.DEFAULT_ARROW[k]) for k in model.DEFAULT_PROFILE))
        given = d.get("profile", {})
        if not isinstance(given, dict) or set(given) - set(prof):
            raise InvalidStrokeError("profile keys are peak, tin, tout; got %r" % (given,))
        try:
            for k, v in given.items():
                prof[k] = _num(v, "profile." + k, 0.0, 1.0)
        except InvalidArgumentError as exc:
            raise InvalidStrokeError(str(exc))
        params = prof
        if tool == "arrow":
            params.update(_heads(d.get("heads", {})))
        elif "heads" in d:
            raise InvalidStrokeError("'heads' is for arrow strokes")
    else:
        if "bezier" in d or "profile" in d or "heads" in d:
            raise InvalidStrokeError("'bezier', 'profile' and 'heads' are for line / spline / "
                                     "arrow strokes")
        raw = d.get("points")
        if not isinstance(raw, (list, tuple)) or not raw:
            raise InvalidStrokeError("'points' must be a non-empty list")
        pts = [_point(p, i, True) for i, p in enumerate(raw)]
    return model.Stroke(tool, color.lower(), size, opacity, layer, pts, params)


# ----------------------------------------------------------------------
#  Sheets
# ----------------------------------------------------------------------
def list_sheets(doc=None):
    """Sheets of a document, with their metadata."""
    from . import sheet as sheet_mod
    return [_sheet_info(o) for o in _doc(doc).Objects if sheet_mod.is_sheet(o)]


PLANES = ("XY", "XZ", "YZ", "camera")


def create_sheet(doc=None, format="A4L", dpi=150, paper="transparent", plane="XZ",
                 placement=None, label=None, width_mm=None, height_mm=None):
    """New sheet and its image plane. format: key of model.FORMATS,
    "custom" with width_mm and height_mm, or "view" (GUI: the proportions
    of the 3D view, long side 297 mm); plane: XY / XZ / YZ, or "camera"
    (GUI: in the camera plane at the focal distance, scaled so it lies on
    the 3D view, true size where the camera focuses); placement: optional
    FreeCAD Placement of the image plane (overrides plane). Returns the
    sheet metadata."""
    from . import sheet as sheet_mod
    d = _doc(doc)
    size = None
    if format == "custom":
        size = (_num(width_mm, "width_mm", 10, 5000), _num(height_mm, "height_mm", 10, 5000))
    elif format != "view" and format not in [k for k, _l, _w, _h in model.FORMATS]:
        raise InvalidArgumentError("format must be one of %s, custom or view, got %r"
                                   % (", ".join(k for k, _l, _w, _h in model.FORMATS), format))
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not 10 <= dpi <= 1200:
        raise InvalidArgumentError("dpi must be an integer in [10, 1200], got %r" % (dpi,))
    if paper not in [k for k, _l, _c in model.PAPERS]:
        raise InvalidArgumentError("paper must be one of %s, got %r"
                                   % (", ".join(k for k, _l, _c in model.PAPERS), paper))
    if plane not in PLANES:
        raise InvalidArgumentError("plane must be one of XY, XZ, YZ, camera, got %r" % (plane,))
    if placement is not None and not isinstance(placement, App.Placement):
        raise InvalidArgumentError("placement must be a FreeCAD.Placement")
    scale = None
    if format == "view" or plane == "camera":
        from . import capture
        capture.require_gui()
        fmt_size = size if size is not None else \
            (None if format == "view" else model.format_size(format))
        cam_placement, size, cam_scale = capture.camera_sheet(d, fmt_size)
        if plane == "camera":
            if placement is None:
                placement = cam_placement
            scale = cam_scale
    _ensure_qt()

    def run():
        obj = sheet_mod.create_sheet(d, format, dpi, paper,
                                     "XZ" if plane == "camera" else plane, label, size=size)
        if placement is not None:
            obj.ImagePlane.Placement = placement
        if scale is not None:
            obj.Scale = scale
        return obj
    obj = _transaction(d, tr("New sketch sheet"), run)
    d.recompute()
    return _sheet_info(obj)


def create_sheet_on_face(obj, face, point=None, up=None, dpi=150, label=None, doc=None):
    """New sheet lying on a face of the model, to annotate it: on the face's
    plane (the tangent plane at `point` for a curved face), facing outwards,
    a hair above it, framed on the face with a margin, transparent paper,
    scaled to the face's real size. obj: object (or name) holding the face,
    face: "Face3", or a full sub-name through containers ("Body.Pad.Face3");
    point: picked point [x, y, z] (global mm); up: [x, y, z] that should
    read as up on the sheet (default global Z). Returns the metadata."""
    from . import face as face_mod
    from . import sheet as sheet_mod
    d = _doc(doc)
    target = d.getObject(obj) if isinstance(obj, str) else obj
    if target is None or not hasattr(target, "Name"):
        raise InvalidArgumentError("no object %r" % (obj,))
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not 10 <= dpi <= 1200:
        raise InvalidArgumentError("dpi must be an integer in [10, 1200], got %r" % (dpi,))

    def vec(value, name):
        if value is None:
            return None
        try:
            return App.Vector(*[_num(c, name) for c in value])
        except (TypeError, ValueError):
            raise InvalidArgumentError("%s must be [x, y, z]" % name)
    try:
        f = face_mod.face_shape(target, face)
        placement, size, scale = face_mod.face_frame(f, vec(point, "point"), vec(up, "up"))
    except face_mod.FaceError as exc:
        raise InvalidArgumentError(str(exc))
    _ensure_qt()

    def run():
        o = sheet_mod.create_sheet(d, "custom", dpi, "transparent", "XY",
                                   label or tr("Note on {name}").format(name=target.Label),
                                   size=size)
        o.ImagePlane.Placement = placement
        o.Scale = scale
        return o
    o = _transaction(d, tr("New sketch sheet"), run)
    d.recompute()
    return _sheet_info(o)


def _vec(value, name):
    try:
        x, y, z = [_num(c, name) for c in value]
    except (TypeError, ValueError):
        raise InvalidArgumentError("%s must be [x, y, z], got %r" % (name, value))
    return x, y, z


def _flat_only(obj):
    from . import sheet as sheet_mod
    if sheet_mod.is_curved(obj):
        raise InvalidArgumentError(tr("Not available on a curved sheet."))


def create_sheet_from_line(start, end, direction, depth_mm=None, dpi=150,
                           paper="transparent", label=None, doc=None):
    """New flat sheet standing on a line: its plane holds the line from
    `start` to `end` ([x, y, z], global mm) and `direction` ([x, y, z], the
    viewing direction when the line is drawn on the screen), so it is
    perpendicular to the screen. The line's slant along the direction is
    ignored. depth_mm: size along the direction (default: A4 proportions).
    At the real size in space. Returns the metadata."""
    from . import sheet as sheet_mod
    from . import support
    d = _doc(doc)
    _check_sheet_args(dpi, paper, "XY")
    if depth_mm is not None:
        depth_mm = _num(depth_mm, "depth_mm", 1e-3, 1e9)
    try:
        centre, x, y, w, h = support.frame_from_line(
            _vec(start, "start"), _vec(end, "end"), _vec(direction, "direction"), depth_mm)
    except support.SupportError as exc:
        raise InvalidArgumentError(str(exc))
    scale = max(w, h) / support.LONG_SIDE
    size = (max(support.MIN_SIDE, round(w / scale, 2)), max(support.MIN_SIDE, round(h / scale, 2)))
    vx, vy, base = [App.Vector(*[float(c) for c in v]) for v in (x, y, centre)]
    _ensure_qt()

    def run():
        obj = sheet_mod.create_sheet(d, "custom", dpi, paper, "XY", label, size=size)
        obj.ImagePlane.Placement = App.Placement(
            base, App.Rotation(vx, vy, vx.cross(vy), "ZYX"))
        obj.Scale = scale
        return obj
    obj = _transaction(d, tr("New sketch sheet"), run)
    d.recompute()
    return _sheet_info(obj)


def create_sheet_on_plane(origin, normal, up=None, width_mm=297.0, height_mm=210.0, dpi=150,
                          paper="transparent", label=None, doc=None):
    """New flat sheet on a plane given in space: centred on origin, facing
    normal, up ([x, y, z], default global Z) reading as up on it. width_mm
    and height_mm: its real size in space (the sheet's own long side is
    297 mm, its scale does the rest). Returns the metadata."""
    from . import face as face_mod
    from . import sheet as sheet_mod
    from . import support
    d = _doc(doc)
    _check_sheet_args(dpi, paper, "XY")
    w, h = _num(width_mm, "width_mm", 1e-3, 1e9), _num(height_mm, "height_mm", 1e-3, 1e9)
    base, n = App.Vector(*_vec(origin, "origin")), App.Vector(*_vec(normal, "normal"))
    if n.Length < 1e-9:
        raise InvalidArgumentError("normal must not be null")
    n.normalize()
    x, y, n = face_mod._axes(n, None if up is None else App.Vector(*_vec(up, "up")))
    scale = max(w, h) / support.LONG_SIDE
    size = (max(support.MIN_SIDE, round(w / scale, 2)), max(support.MIN_SIDE, round(h / scale, 2)))
    _ensure_qt()

    def run():
        obj = sheet_mod.create_sheet(d, "custom", dpi, paper, "XY", label, size=size)
        obj.ImagePlane.Placement = App.Placement(base, App.Rotation(x, y, n, "ZYX"))
        obj.Scale = scale
        return obj
    obj = _transaction(d, tr("New sketch sheet"), run)
    d.recompute()
    return _sheet_info(obj)


def create_sheet_on_cylinder(centre, axis, radius_mm, height_mm, toward=(1.0, -1.0, 1.0),
                             dpi=150, paper="transparent", label=None, doc=None):
    """New curved sheet all around a cylinder: centre [x, y, z] in the
    middle of its axis, read from outside. toward: [x, y, z] direction the
    middle of the sheet looks to (the edges meet on the other side).
    Returns the metadata ("curved": true)."""
    import math

    from . import sheet as sheet_mod
    from . import support
    d = _doc(doc)
    _check_sheet_args(dpi, paper, "XY")
    r, h = _num(radius_mm, "radius_mm", 1e-3, 1e9), _num(height_mm, "height_mm", 1e-3, 1e9)
    c, z = App.Vector(*_vec(centre, "centre")), App.Vector(*_vec(axis, "axis"))
    if z.Length < 1e-9:
        raise InvalidArgumentError("axis must not be null")
    z.normalize()
    out = App.Vector(*_vec(toward, "toward"))
    out = out - z * out.dot(z)
    if out.Length < 1e-6:                   # seen along the axis: any side
        out = App.Vector(0, -1, 0) if abs(z.y) < 0.9 else App.Vector(0, 0, 1)
        out = out - z * out.dot(z)
    out.normalize()
    side = z.cross(out)
    ring = [tuple(c + out * (r * math.cos(t)) + side * (r * math.sin(t)))
            for t in (math.pi * (i / 128.0 - 1.0) for i in range(257))]
    front = c + out * r
    try:
        surface = support.CurvedSupport(*support.oriented_curves(
            ring, [tuple(front - z * (h / 2.0)), tuple(front + z * (h / 2.0))], tuple(out)))
    except support.SupportError as exc:
        raise InvalidArgumentError(str(exc))
    _ensure_qt()
    obj = _transaction(d, tr("New curved sheet"),
                       lambda: sheet_mod.create_curved_sheet(d, surface, dpi, paper, label))
    d.recompute()
    return _sheet_info(obj)


def create_sketch_on_sheet(sheet, body=None, label=None, doc=None):
    """New empty Sketcher sketch in the plane of a flat sheet, its origin at
    the centre of the sheet, to trace the drawing with constraints. body: a
    PartDesign Body (or its name) that gets the sketch. The sketch is placed
    once: it does not follow the sheet. Returns {"object", "body"}."""
    obj = _sheet(sheet, doc)
    _flat_only(obj)
    if obj.ImagePlane is None:
        raise InvalidArgumentError("the sheet has no image plane")
    d = obj.Document
    target = d.getObject(body) if isinstance(body, str) else body
    if body is not None and (target is None or target.Document != d
                             or not target.isDerivedFrom("PartDesign::Body")):
        raise InvalidArgumentError("no body %r in the document" % (body,))
    placement = obj.ImagePlane.getGlobalPlacement()

    def run():
        o = d.addObject("Sketcher::SketchObject", "Sketch")
        o.Label = label or tr("Sketch on {name}").format(name=obj.Label)
        if target is not None:
            target.addObject(o)
            o.Placement = target.getGlobalPlacement().inverse().multiply(placement)
        else:
            o.Placement = placement
        return o
    o = _transaction(d, tr("New sketch on a sheet"), run)
    d.recompute()
    return {"object": o.Name, "body": target.Name if target is not None else None}


def _curve(ref, name, d):
    """(points, plane normal or None) of a curve given to the API."""
    from . import curved
    from . import sheet as sheet_mod
    if isinstance(ref, (list, tuple)) and len(ref) == 2 and not isinstance(ref[0], (list, tuple)) \
            and isinstance(ref[1], str):
        ref = {"object": ref[0], "sub": ref[1]}
    if isinstance(ref, (list, tuple)):
        return curved.smooth_curve([_vec(p, name) for p in ref]), None
    if isinstance(ref, dict) and "sheet" in ref:
        obj = _sheet(ref["sheet"], d)
        strokes = sheet_mod.sheet_data(obj).strokes
        index = ref.get("stroke", -1)
        usable = [i for i, s in enumerate(strokes) if s.kind in ("vector", "raster")]
        if isinstance(index, bool) or not isinstance(index, int) or not usable \
                or (index != -1 and index not in usable):
            raise InvalidArgumentError("%s: no stroke %r on %s" % (name, index, obj.Label))
        lie = sheet_mod.support_of(obj)
        edges = curved.stroke_edges(strokes[usable[-1] if index == -1 else index], lie)
        if not edges:
            raise InvalidArgumentError("%s: the stroke has no length" % name)
        import Part
        pts, normal = curved.shape_curve(Part.Compound(edges))
        if not lie.curved:
            normal = tuple(float(c) for c in lie.normal)
        return pts, normal
    sub = None
    if isinstance(ref, dict):
        ref, sub = ref.get("object"), ref.get("sub")
    obj = d.getObject(ref) if isinstance(ref, str) else ref
    if obj is None or not hasattr(obj, "Name"):
        raise InvalidArgumentError("%s: no curve %r" % (name, ref))
    if sheet_mod.is_sheet(obj):
        return _curve({"sheet": obj}, name, d)
    import Part
    try:
        shape = Part.getShape(obj, sub or "", needSubElement=bool(sub))
    except Exception as exc:
        raise InvalidArgumentError("%s: %s" % (name, exc))
    return curved.shape_curve(shape)


def create_curved_sheet(curve_a, curve_b=None, depth_mm=None, direction=None, dpi=150,
                        paper="transparent", label=None, doc=None):
    """New sheet lying on a curved surface: curve_b slides along curve_a
    (they must cross, or nearly: curve_b is then moved onto curve_a).
    Without curve_b, curve_a is extruded on both sides along `direction`
    ([x, y, z]; default: across the plane of the curve) over depth_mm
    (default: 70 % of its length). A curve is a list of points [[x, y, z],
    ...] it goes through (global mm), {"object": name, "sub": "Edge1"} (or
    an object made of one curve), or {"sheet": name, "stroke": index} (the
    last stroke by default). The curves are read once. The drawing is not
    stretched along the curves. Returns the metadata ("curved": true)."""
    from . import sheet as sheet_mod
    from . import support
    from .curved import smooth_curve
    d = _doc(doc)
    _check_sheet_args(dpi, paper, "XY")
    try:
        a, normal = _curve(curve_a, "curve_a", d)
        if curve_b is not None:
            b = _curve(curve_b, "curve_b", d)[0]
        else:
            axis = _vec(direction, "direction") if direction is not None else normal
            if axis is None:
                raise InvalidArgumentError("a straight or 3D curve needs a direction")
            pts, length = support.resample(a)
            depth = 0.7 * length if depth_mm is None else _num(depth_mm, "depth_mm", 1e-3, 1e9)
            v = App.Vector(*axis)
            if v.Length < 1e-9:
                raise InvalidArgumentError("direction must not be null")
            v.normalize()
            mid = App.Vector(*[float(c) for c in pts[len(pts) // 2]])
            b = smooth_curve([tuple(mid - v * (depth / 2.0)), tuple(mid + v * (depth / 2.0))])
        surface = support.CurvedSupport(*support.oriented_curves(a, b))
    except support.SupportError as exc:
        raise InvalidArgumentError(str(exc))
    _ensure_qt()
    obj = _transaction(d, tr("New curved sheet"),
                       lambda: sheet_mod.create_curved_sheet(d, surface, dpi, paper, label))
    d.recompute()
    return _sheet_info(obj)


def strokes_to_curves(sheet, strokes=None, label=None, doc=None):
    """Turn strokes of a sheet, flat or curved, into real 3D curves (a
    Part::Feature with their centre lines), to model with them. strokes:
    indices (default: every line, spline, arrow and vector shape); freehand
    strokes given by index are smoothed. Returns {"object", "strokes",
    "edges"}."""
    import Part

    from . import curved
    from . import sheet as sheet_mod
    obj = _sheet(sheet, doc)
    all_strokes = sheet_mod.sheet_data(obj).strokes
    if strokes is None:
        indices = [i for i, s in enumerate(all_strokes) if s.kind == "vector"]
        if not indices:
            raise InvalidArgumentError(tr("The sheet has no line, spline, arrow or shape "
                                          "to turn into curves."))
    else:
        indices = [strokes] if isinstance(strokes, int) else list(strokes)
        for i in indices:
            if isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < len(all_strokes) \
                    or all_strokes[i].kind not in ("vector", "raster"):
                raise InvalidArgumentError("no curve to make from stroke %r" % (i,))
    lie = sheet_mod.support_of(obj)
    wires = []
    for i in indices:
        edges = curved.stroke_edges(all_strokes[i], lie)
        if edges:
            try:
                wires.append(Part.Wire(edges))
            except Exception:           # tiny gaps: keep the edges apart
                wires += edges
    if not wires:
        raise InvalidArgumentError("the strokes have no length")

    def run():
        o = obj.Document.addObject("Part::Feature", obj.Name + "_Curves")
        o.Label = label or tr("Curves of {name}").format(name=obj.Label)
        o.Shape = Part.Compound(wires)
        return o
    o = _transaction(obj.Document, tr("Strokes to 3D curves"), run)
    return {"object": o.Name, "strokes": indices, "edges": len(o.Shape.Edges)}


def sheet_to_surface(sheet, label=None, doc=None):
    """The surface of a curved sheet as a real face (a Part::Feature with a
    B-spline surface), to model with it. Returns {"object", "area_mm2"}."""
    from . import curved
    from . import sheet as sheet_mod
    obj = _sheet(sheet, doc)
    if not sheet_mod.is_curved(obj):
        raise InvalidArgumentError(tr("The sheet is flat."))
    shape = curved.surface_shape(sheet_mod.support_of(obj))

    def run():
        o = obj.Document.addObject("Part::Feature", obj.Name + "_Surface")
        o.Label = label or tr("Surface of {name}").format(name=obj.Label)
        o.Shape = shape
        return o
    o = _transaction(obj.Document, tr("Sheet to surface"), run)
    return {"object": o.Name, "area_mm2": float(o.Shape.Area)}


def set_surface_visible(sheet, visible, doc=None):
    """Show or hide the surface (light tint and grid) of a curved sheet in
    the 3D view; the drawing stays. While somebody draws on the sheet in the
    3D view the surface is always shown. Returns the metadata."""
    from . import sheet as sheet_mod
    obj = _sheet(sheet, doc)
    if not sheet_mod.is_curved(obj):
        raise InvalidArgumentError(tr("The sheet is flat."))
    if not isinstance(visible, bool):
        raise InvalidArgumentError("visible must be True or False")
    _transaction(obj.Document, tr("Show the surface when not drawing"),
                 lambda: setattr(obj, "ShowSurface", visible))
    return _sheet_info(obj)


def get_sheet(sheet, doc=None):
    """Metadata of a sheet: size, dpi, paper, plane, layers, stroke count."""
    return _sheet_info(_sheet(sheet, doc))


def regenerate(sheet, doc=None):
    """Render the sheet again into its image plane. Returns the metadata."""
    from . import sheet as sheet_mod
    obj = _sheet(sheet, doc)
    _ensure_qt()
    _transaction(obj.Document, tr("Edit sketch sheet"),
                 lambda: sheet_mod.update_image(obj, sheet_mod.sheet_data(obj)))
    return _sheet_info(obj)


def set_paper(sheet, paper, doc=None):
    """Change the paper (transparent, white, layout, grey, kraft)."""
    if paper not in [k for k, _l, _c in model.PAPERS]:
        raise InvalidArgumentError("paper must be one of %s, got %r"
                                   % (", ".join(k for k, _l, _c in model.PAPERS), paper))
    return _edit(sheet, doc, tr("Edit sketch sheet"), lambda data: setattr(data, "paper", paper))


def set_layer(sheet, layer, visible=None, opacity=None, doc=None):
    """Visibility and / or opacity (0..1) of a layer."""
    if layer not in model.LAYER_KEYS:
        raise InvalidArgumentError("layer must be one of %s, got %r"
                                   % (", ".join(model.LAYER_KEYS), layer))
    if visible is not None and not isinstance(visible, bool):
        raise InvalidArgumentError("visible must be True, False or None")
    if opacity is not None:
        opacity = _num(opacity, "opacity", 0.0, 1.0)

    def change(data):
        if visible is not None:
            data.layers[layer]["visible"] = visible
        if opacity is not None:
            data.layers[layer]["opacity"] = opacity
    return _edit(sheet, doc, tr("Edit sketch sheet"), change)


def _edit(sheet, doc, name, change):
    from . import sheet as sheet_mod
    obj = _sheet(sheet, doc)
    _ensure_qt()

    def run():
        data = sheet_mod.sheet_data(obj)
        result = change(data)
        sheet_mod.write(obj, data)
        return result
    result = _transaction(obj.Document, name, run)
    return _sheet_info(obj) if result is None else result


# ----------------------------------------------------------------------
#  Strokes
# ----------------------------------------------------------------------
def list_strokes(sheet, layer=None, doc=None):
    """Strokes of a sheet (optionally of one layer), in drawing order, in
    the API stroke format plus "index" and "kind"."""
    from . import sheet as sheet_mod
    if layer is not None and layer not in model.LAYER_KEYS + [model.ALL_LAYERS]:
        raise InvalidArgumentError("unknown layer %r" % (layer,))
    data = sheet_mod.sheet_data(_sheet(sheet, doc))
    return [_stroke_out(i, s) for i, s in enumerate(data.strokes)
            if layer is None or s.layer == layer]


def add_strokes(sheet, strokes, doc=None):
    """Append strokes (API stroke format, validated before anything is
    changed). Returns {"indices": [...], "sheet": metadata}."""
    if not isinstance(strokes, (list, tuple)) or not strokes:
        raise InvalidStrokeError("strokes must be a non-empty list")
    built = []
    for i, d in enumerate(strokes):
        try:
            built.append(stroke_from_dict(d))
        except InvalidStrokeError as exc:
            raise InvalidStrokeError("stroke %d: %s" % (i, exc))

    def change(data):
        first = len(data.strokes)
        data.strokes.extend(built)
        return list(range(first, first + len(built)))
    obj = _sheet(sheet, doc)
    indices = _edit(obj, None, tr("Edit sketch sheet"), change)
    return {"indices": indices, "sheet": _sheet_info(obj)}


def add_arrow(sheet, points, curved=False, head_start=False, head_end=True, style="open",
              width_mm=0.8, color="#1b1b1d", layer="lines", head_size_mm=0.0, opacity=1.0,
              doc=None):
    """Arrow from points[0] (tail) to points[-1] (tip): straight between two
    points, or a smooth curve through all the points when curved. Heads at
    the start and / or the end, style open / filled / dot, size in mm (0:
    from the width). Returns {"indices": [...], "sheet": metadata}."""
    if not isinstance(points, (list, tuple)) or len(points) < 2:
        raise InvalidStrokeError("an arrow needs at least 2 points")
    if not curved and len(points) != 2:
        raise InvalidStrokeError("a straight arrow has exactly 2 points (use curved=True)")
    stroke = {"tool": "arrow", "points": [list(p)[:2] for p in points], "size": width_mm,
              "color": color, "layer": layer, "opacity": opacity,
              "heads": {"start": head_start, "end": head_end, "style": style,
                        "size": head_size_mm}}
    return add_strokes(sheet, [stroke], doc=doc)


def delete_strokes(sheet, indices, doc=None):
    """Remove strokes by index (as listed by list_strokes)."""
    from . import sheet as sheet_mod
    obj = _sheet(sheet, doc)
    n = len(sheet_mod.sheet_data(obj).strokes)
    if not isinstance(indices, (list, tuple)) or not indices:
        raise InvalidArgumentError("indices must be a non-empty list")
    for i in indices:
        if isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < n:
            raise InvalidArgumentError("stroke index %r out of range [0, %d)" % (i, n))
    drop = set(indices)

    def change(data):
        data.strokes = [s for i, s in enumerate(data.strokes) if i not in drop]
    _edit(obj, None, tr("Edit sketch sheet"), change)
    return _sheet_info(obj)


# ----------------------------------------------------------------------
#  Image elements (pictures on the sheet)
# ----------------------------------------------------------------------
IMAGE_FIELDS = ("x", "y", "w", "h", "rotation", "opacity", "render", "locked", "layer")


def _image_out(e):
    d = e.to_dict()
    d.pop("file", None)
    return d


def _find_image(data, image_id):
    for e in data.images():
        if e.id == image_id:
            return e
    raise InvalidArgumentError("no image element %r on the sheet" % (image_id,))


def image_element(data, img, path, x_mm=None, y_mm=None, width_mm=None, layer="images",
                  render=True, opacity=1.0, rotation=0.0, keep_original=False, camera=None,
                  margin=0.05):
    """New ImageElement for a QImage on `data` (placed, picture reduced and
    written to a temporary file registered in data.files). Shared by the
    API and the board (paste, drop, capture)."""
    from . import images
    if width_mm is None:
        x, y, w, h = model.fit_rect(img.width(), img.height(), data.width, data.height, margin)
    else:
        w = _num(width_mm, "width_mm", 0.1, 10000)
        h = w * img.height() / float(img.width())
        x, y = (data.width - w) / 2.0, (data.height - h) / 2.0
    if x_mm is not None:
        x = _num(x_mm, "x_mm")
    if y_mm is not None:
        y = _num(y_mm, "y_mm")
    if not keep_original:
        img = images.reduce(img, *images.useful_size(w, h, data.dpi))
    tmp = path if (keep_original and path) else images.save_temp(img, "croquis_image")
    image_id = data.new_id()
    e = model.ImageElement(image_id, "Image_" + image_id, x, y, w, h, rotation, opacity, layer,
                           render, camera=camera, source_px=[img.width(), img.height()])
    data.files[e.file] = tmp
    return e


def add_image(sheet, path, x_mm=None, y_mm=None, width_mm=None, layer="images",
              include_in_render=True, opacity=1.0, rotation=0.0, keep_original=False,
              doc=None):
    """Put a picture file on the sheet (content image: drawn in the image
    plane unless include_in_render is False). By default it fits inside the
    sheet, centred, proportions kept; width_mm sets its width (height from
    the proportions), x_mm / y_mm its top left corner. The picture is
    reduced to the resolution the sheet can use unless keep_original.
    Returns the image element."""
    from . import images
    obj = _sheet(sheet, doc)
    if layer not in model.LAYER_KEYS or layer == "underlay":
        raise InvalidArgumentError("layer must be one of the drawing layers, got %r" % (layer,))
    opacity = _num(opacity, "opacity", 0.0, 1.0)
    rotation = _num(rotation, "rotation", -3600, 3600)
    if not isinstance(path, str) or not os.path.isfile(path):
        raise InvalidArgumentError("no image file %r" % (path,))
    _ensure_qt()
    try:
        img = images.read(path)
    except ValueError as exc:
        raise InvalidArgumentError(str(exc))

    temps = []

    def change(data):
        e = image_element(data, img, path, x_mm, y_mm, width_mm, layer,
                          bool(include_in_render), opacity, rotation, keep_original)
        data.elements.append(e)
        temps.append(data.files[e.file])
        return e
    try:
        e = _edit(obj, None, tr("Edit sketch sheet"), change)
    finally:
        _remove_temps(temps, keep=path)
    return _image_out(e)


def _remove_temps(paths, keep=None):
    """Temporary pictures, once the document has its own copy."""
    for p in paths:
        if p and p != keep and os.path.isfile(p):
            try:
                os.remove(p)
            except OSError:
                pass


def _sheet_with_picture(d, img, path, size, dpi, paper, plane, label, camera=None,
                        placement=None, scale=None, notebook=None, index=None):
    """New sheet of `size` mm with the picture filling it, as ONE
    transaction (optionally at `placement`, image plane scaled by
    `scale`, or as a page of `notebook` at `index`). Returns (sheet
    object, element)."""
    from . import sheet as sheet_mod
    temps = []

    def run():
        obj = sheet_mod.create_sheet(d, "custom", dpi, paper, plane, label, size=size)
        if placement is not None:
            obj.ImagePlane.Placement = placement
        if scale is not None:
            obj.Scale = scale
        data = sheet_mod.sheet_data(obj)
        e = image_element(data, img, path, margin=0.0, camera=camera)
        data.elements.append(e)
        temps.append(data.files[e.file])
        sheet_mod.write(obj, data)
        if notebook is not None:
            sheet_mod.put_in_notebook(obj, notebook, index)
        return obj, e
    try:
        obj, e = _transaction(d, tr("New notebook page") if notebook is not None
                              else tr("New sketch sheet"), run)
    finally:
        _remove_temps(temps, keep=path)
    d.recompute()
    return obj, e


def new_sheet_from_image(doc, path, plane="XY", dpi=150, paper="white", long_side_mm=297.0,
                         label=None):
    """New sheet whose proportions follow the picture (long side
    long_side_mm), with the picture filling it. Returns {"sheet": metadata,
    "image": element}."""
    from . import images
    if not isinstance(path, str) or not os.path.isfile(path):
        raise InvalidArgumentError("no image file %r" % (path,))
    _ensure_qt()
    try:
        img = images.read(path)
    except ValueError as exc:
        raise InvalidArgumentError(str(exc))
    long_side_mm = _num(long_side_mm, "long_side_mm", 20, 5000)
    d = _doc(doc)
    _check_sheet_args(dpi, paper, plane)
    k = long_side_mm / float(max(img.width(), img.height()))
    size = (round(img.width() * k, 2), round(img.height() * k, 2))
    placement = None
    if plane == "camera":
        from . import capture
        capture.require_gui()
        placement = capture.camera_sheet(d, size)[0]
        plane = "XZ"
    obj, e = _sheet_with_picture(d, img, path, size, dpi, paper, plane, label,
                                 placement=placement)
    return {"sheet": _sheet_info(obj), "image": _image_out(e)}


def _check_sheet_args(dpi, paper, plane):
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not 10 <= dpi <= 1200:
        raise InvalidArgumentError("dpi must be an integer in [10, 1200], got %r" % (dpi,))
    if paper not in [k for k, _l, _c in model.PAPERS]:
        raise InvalidArgumentError("paper must be one of %s, got %r"
                                   % (", ".join(k for k, _l, _c in model.PAPERS), paper))
    if plane not in PLANES:
        raise InvalidArgumentError("plane must be one of XY, XZ, YZ, camera, got %r" % (plane,))


def list_images(sheet, doc=None):
    """Image elements of a sheet, bottom to top."""
    from . import sheet as sheet_mod
    return [_image_out(e) for e in sheet_mod.sheet_data(_sheet(sheet, doc)).images()]


def update_image_element(sheet, image_id, doc=None, **changes):
    """Change an image element: x, y, w, h (mm), rotation (degrees),
    opacity (0..1), render (bool: drawn in the image plane), locked (bool),
    layer. Returns the element."""
    bad = set(changes) - set(IMAGE_FIELDS)
    if bad:
        raise InvalidArgumentError("unknown image field(s): %s" % ", ".join(sorted(bad)))
    checked = {}
    for k, v in changes.items():
        if k in ("render", "locked"):
            if not isinstance(v, bool):
                raise InvalidArgumentError("%s must be True or False" % k)
            checked[k] = v
        elif k == "layer":
            if v not in model.LAYER_KEYS or v == "underlay":
                raise InvalidArgumentError("layer must be a drawing layer, got %r" % (v,))
            checked[k] = v
        elif k == "opacity":
            checked[k] = _num(v, k, 0.0, 1.0)
        elif k in ("w", "h"):
            checked[k] = _num(v, k, 0.1, 10000)
        else:
            checked[k] = _num(v, k)

    def change(data):
        e = _find_image(data, image_id)
        for k, v in checked.items():
            setattr(e, k, v)
        return e
    return _image_out(_edit(sheet, doc, tr("Edit sketch sheet"), change))


def delete_image_element(sheet, image_id, doc=None):
    """Remove an image element (and its stored picture)."""
    def change(data):
        data.elements.remove(_find_image(data, image_id))
    _edit(sheet, doc, tr("Edit sketch sheet"), change)
    return get_sheet(sheet, doc)


# ----------------------------------------------------------------------
#  Text boxes and callouts
# ----------------------------------------------------------------------
TEXT_FIELDS = ("text", "x", "y", "w", "size", "font", "bold", "italic", "color", "opacity",
               "align", "frame", "background", "layer", "leader", "locked")


def _check_text_fields(fields):
    out = {}
    for k, v in fields.items():
        if k not in TEXT_FIELDS:
            raise InvalidArgumentError("unknown text field %r" % (k,))
        if k in ("text", "font"):
            if not isinstance(v, str):
                raise InvalidArgumentError("%s must be a string" % k)
        elif k in ("bold", "italic", "frame", "background", "locked"):
            if not isinstance(v, bool):
                raise InvalidArgumentError("%s must be True or False" % k)
        elif k == "color":
            if not isinstance(v, str) or not _COLOR.match(v):
                raise InvalidArgumentError("color must be '#rrggbb', got %r" % (v,))
            v = v.lower()
        elif k == "align":
            if v not in model.TEXT_ALIGNS:
                raise InvalidArgumentError("align must be one of %s" % ", ".join(model.TEXT_ALIGNS))
        elif k == "layer":
            if v not in model.ERASABLE_LAYERS:
                raise InvalidArgumentError("layer must be one of %s"
                                           % ", ".join(model.ERASABLE_LAYERS))
        elif k == "leader":
            if v is not None:
                try:
                    v = [_num(v[0], "leader x"), _num(v[1], "leader y")]
                except (TypeError, IndexError):
                    raise InvalidArgumentError("leader must be [x, y] or None")
        elif k == "size":
            v = _num(v, k, 0.2, 500)
        elif k == "w":
            v = _num(v, k, 0, 10000)
        elif k == "opacity":
            v = _num(v, k, 0, 1)
        else:
            v = _num(v, k)
        out[k] = v
    return out


def _text_out(e):
    return e.to_dict()


def _find_text(data, text_id):
    for e in data.texts():
        if e.id == text_id:
            return e
    raise InvalidArgumentError("no text %r on the sheet" % (text_id,))


def add_text(sheet, text, x_mm, y_mm, width_mm=None, size_mm=5.0, color="#1b1b1d",
             font="Sans Serif", bold=False, italic=False, align="left", frame=False,
             background=False, leader_to=None, layer="lines", doc=None):
    """Text box with its top left corner at (x_mm, y_mm); width_mm wraps
    the lines (None: no wrapping); size_mm is the height of a line. With
    leader_to [x, y], a callout arrow goes from the box to that point.
    Returns the text element (with its computed height h)."""
    from .render import text as text_mod
    fields = _check_text_fields({"text": text, "x": x_mm, "y": y_mm,
                                 "w": 0.0 if width_mm is None else width_mm, "size": size_mm,
                                 "color": color, "font": font, "bold": bold, "italic": italic,
                                 "align": align, "frame": frame, "background": background,
                                 "leader": leader_to, "layer": layer})
    _ensure_qt()

    def change(data):
        e = model.TextElement(data.new_id("txt"), "", 0, 0)
        for k, v in fields.items():
            setattr(e, k, v)
        text_mod.fit(e)
        data.elements.append(e)
        return e
    return _text_out(_edit(sheet, doc, tr("Edit sketch sheet"), change))


def list_texts(sheet, doc=None):
    """Text elements of a sheet."""
    from . import sheet as sheet_mod
    return [_text_out(e) for e in sheet_mod.sheet_data(_sheet(sheet, doc)).texts()]


def edit_text(sheet, text_id, doc=None, **changes):
    """Change a text element (fields of add_text by their element names:
    text, x, y, w, size, font, bold, italic, color, opacity, align, frame,
    background, layer, leader, locked). Returns the element."""
    from .render import text as text_mod
    fields = _check_text_fields(changes)
    _ensure_qt()

    def change(data):
        e = _find_text(data, text_id)
        for k, v in fields.items():
            setattr(e, k, v)
        text_mod.fit(e)
        return e
    return _text_out(_edit(sheet, doc, tr("Edit sketch sheet"), change))


def delete_text(sheet, text_id, doc=None):
    """Remove a text element."""
    def change(data):
        data.elements.remove(_find_text(data, text_id))
    _edit(sheet, doc, tr("Edit sketch sheet"), change)
    return get_sheet(sheet, doc)


# ----------------------------------------------------------------------
#  Tables (spreadsheet ranges)
# ----------------------------------------------------------------------
def _spreadsheet(spreadsheet, doc):
    from . import tables
    if isinstance(spreadsheet, str):
        obj = doc.getObject(spreadsheet)
        if obj is None:
            matches = [o for o in doc.getObjectsByLabel(spreadsheet) if tables.is_spreadsheet(o)]
            obj = matches[0] if matches else None
    else:
        obj = spreadsheet
    if obj is None or not tables.is_spreadsheet(obj):
        raise InvalidArgumentError("%r is not a spreadsheet of document %r"
                                   % (spreadsheet, doc.Name))
    if obj.Document is not doc:
        raise InvalidArgumentError("the spreadsheet and the sheet are in different documents")
    return obj


def _find_table(data, table_id):
    for e in data.tables():
        if e.id == table_id:
            return e
    raise InvalidArgumentError("no table %r on this sheet" % (table_id,))


TABLE_FIELDS = ("x", "y", "w", "range", "grid", "opacity", "rotation", "layer", "render",
                "locked")


def _check_table_fields(fields):
    from . import tables
    out = {}
    for k, v in fields.items():
        if k not in TABLE_FIELDS:
            raise InvalidArgumentError("unknown table field %r (fields: %s)"
                                       % (k, ", ".join(TABLE_FIELDS)))
        if k in ("x", "y", "rotation"):
            out[k] = _num(v, k)
        elif k == "w":
            out[k] = _num(v, k, 1, 5000)
        elif k == "opacity":
            out[k] = _num(v, k, 0, 1)
        elif k == "range":
            try:
                tables.parse_range(v)
            except ValueError as exc:
                raise InvalidArgumentError(str(exc))
            out[k] = str(v).upper().replace(" ", "")
        elif k == "layer":
            if v not in model.LAYER_KEYS or v == "underlay":
                raise InvalidArgumentError("layer must be one of %s"
                                           % ", ".join(k2 for k2 in model.LAYER_KEYS
                                                       if k2 != "underlay"))
            out[k] = v
        else:
            if not isinstance(v, bool):
                raise InvalidArgumentError("%s must be True or False" % k)
            out[k] = v
    return out


def add_table(sheet, spreadsheet, cell_range=None, x_mm=None, y_mm=None, width_mm=None,
              grid=True, layer="lines", doc=None):
    """A range of a FreeCAD spreadsheet drawn as a table on the sheet:
    shown values (units included), bold / italic / underline, colours,
    alignment, column widths and row heights (96 pixels per inch). It
    follows the spreadsheet: read again each time the sheet is written and
    when its board opens. cell_range: "A1:D12" (None: every non-empty
    cell); width_mm: width on the sheet (None: natural size, reduced to fit
    the sheet); top left corner at (x_mm, y_mm), centred by default.
    Returns the table element."""
    from . import tables
    obj = _sheet(sheet, doc)
    ss = _spreadsheet(spreadsheet, obj.Document)
    if cell_range is None:
        cell_range = tables.used_range(ss)
        if cell_range is None:
            raise InvalidArgumentError("the spreadsheet %s is empty" % ss.Label)
    fields = _check_table_fields({"range": cell_range, "grid": grid, "layer": layer})
    if width_mm is not None:
        width_mm = _num(width_mm, "width_mm", 1, 5000)
    x = None if x_mm is None else _num(x_mm, "x_mm")
    y = None if y_mm is None else _num(y_mm, "y_mm")
    def change(data):
        e = table_element(data, ss, fields["range"], x, y, width_mm, fields["grid"],
                          fields["layer"])
        data.elements.append(e)
        return e
    return _edit(obj, None, tr("Insert table"), change).to_dict()


def table_element(data, ss, cell_range, x_mm=None, y_mm=None, width_mm=None, grid=True,
                  layer="lines"):
    """New TableElement of a spreadsheet range for `data` (not added):
    natural size reduced to fit the sheet unless width_mm, centred unless
    x_mm / y_mm. Shared by the API and the board."""
    from . import tables
    e = model.TableElement(data.new_id("tbl"), ss.Name, cell_range, grid=grid, layer=layer)
    tables.read(e, ss)
    nw, nh = e.natural_size
    w = width_mm
    if w is None:
        w = nw * min(1.0, 0.9 * data.width / nw, 0.9 * data.height / nh)
    e.fit_size(w)
    e.x = (data.width - e.w) / 2.0 if x_mm is None else x_mm
    e.y = (data.height - e.h) / 2.0 if y_mm is None else y_mm
    return e


def list_tables(sheet, doc=None):
    """Table elements of a sheet (with their last values)."""
    from . import sheet as sheet_mod
    return [e.to_dict() for e in sheet_mod.sheet_data(_sheet(sheet, doc)).tables()]


def update_table(sheet, table_id, doc=None, **changes):
    """Change a table element (fields x, y, w, range, grid, opacity,
    rotation, layer, render, locked); the height follows the width.
    Returns the element."""
    fields = _check_table_fields(changes)

    def change(data):
        e = _find_table(data, table_id)
        for k, v in fields.items():
            if k != "w":
                setattr(e, k, v)
        if "range" in fields:            # new range: natural scale, or the given width
            e.cols, e.w = [], fields.get("w", 0.0)
        elif "w" in fields:
            e.fit_size(fields["w"])
        return e
    return _edit(sheet, doc, tr("Edit sketch sheet"), change).to_dict()


def delete_table(sheet, table_id, doc=None):
    """Remove a table element."""
    def change(data):
        data.elements.remove(_find_table(data, table_id))
    _edit(sheet, doc, tr("Edit sketch sheet"), change)
    return get_sheet(sheet, doc)


def refresh_tables(sheet, doc=None):
    """Read the sheet's tables again from their spreadsheets (done anyway
    each time the sheet is written). Returns the number of tables whose
    content changed."""
    from . import sheet as sheet_mod
    from . import tables
    obj = _sheet(sheet, doc)
    data = sheet_mod.sheet_data(obj)
    if not data.tables():
        return 0
    changed = tables.refresh(data, obj.Document)
    if changed:
        _ensure_qt()
        _transaction(obj.Document, tr("Update tables"), lambda: sheet_mod.write(obj, data))
    return len(changed)


def fill_area(sheet, x_mm, y_mm, color=None, opacity=None, tolerance=0.1, gap_mm=1.5,
              boundaries="all", doc=None):
    """Paint bucket: fill the area of the sheet around (x_mm, y_mm), closed
    by what the sheet shows (boundaries "all": strokes, texts, pictures and
    the 3D guide; "drawing": strokes and texts only). tolerance (0..1):
    colour difference still filled; gap_mm: openings smaller than this are
    closed. The fill is a stroke of tool "fill" on the marker layer.
    Returns its stroke (list_strokes form), or None when nothing was
    filled (point on a line)."""
    from .render import compositor, fill
    obj = _sheet(sheet, doc)
    t = model.TOOLS["fill"]
    color, alpha = _color_alpha(t["color"] if color is None else color)
    opacity = _num(t["opacity"] if opacity is None else opacity, "opacity", 0.0, 1.0) * alpha
    tolerance = _num(tolerance, "tolerance", 0.0, 1.0)
    gap_mm = _num(gap_mm, "gap_mm", 0.0, 50.0)
    if boundaries not in ("all", "drawing"):
        raise InvalidArgumentError("boundaries must be 'all' or 'drawing', got %r"
                                   % (boundaries,))
    from . import sheet as sheet_mod
    data = sheet_mod.sheet_data(obj)
    x, y = _num(x_mm, "x_mm"), _num(y_mm, "y_mm")
    if not (0 <= x < data.width and 0 <= y < data.height):
        raise InvalidArgumentError("the point is outside the sheet")
    _ensure_qt()
    comp = compositor.Compositor(data, underlay=True)
    pts = fill.fill_points(comp.reference(drawing_only=boundaries == "drawing"), x, y,
                           comp.scale, tolerance, gap_mm)
    if not pts:
        return None
    stroke = model.Stroke("fill", color.lower(), 0.0, opacity, t["layer"], pts)

    def change(d):
        d.strokes.append(stroke)
        return len(d.strokes) - 1
    index = _edit(obj, None, tr("Edit sketch sheet"), change)
    return _stroke_out(index, stroke)


# ----------------------------------------------------------------------
#  3D view capture (GUI)
# ----------------------------------------------------------------------
def capture_3d_view(doc=None, width_px=None, height_px=None, background="current",
                    hide_sheets=True, target_sheet=None, factor=1.0, align="camera",
                    fill=False):
    """GUI. Picture of the document's 3D view (never the board), put on a
    new sheet shaped like the view, or on target_sheet (fitted). The view's
    camera is kept with the picture (restore_image_view). background:
    current / white / transparent; hide_sheets: Croquis sheets are hidden
    during the capture. align (new sheet): "camera" places the sheet in the
    camera plane at the focal distance and scales it so it lies exactly on
    the captured view (true scale there); "plane" puts it on XZ, scale 1.
    fill (target sheet): the picture fills the sheet instead of fitting
    with a margin; it is the sheet's background picture (under the other
    pictures, replaced by set_background).
    Returns {"sheet": metadata, "image": element, "camera": camera}."""
    from . import capture
    capture.require_gui()
    d = _doc(doc)
    if background not in capture.BACKGROUNDS:
        raise InvalidArgumentError("background must be one of %s, got %r"
                                   % (", ".join(capture.BACKGROUNDS), background))
    for name, v in (("width_px", width_px), ("height_px", height_px)):
        if v is not None and (isinstance(v, bool) or not isinstance(v, int)
                              or not 16 <= v <= 8000):
            raise InvalidArgumentError("%s must be an integer in [16, 8000]" % name)
    factor = _num(factor, "factor", 0.25, 4.0)
    if align not in ("camera", "plane"):
        raise InvalidArgumentError("align must be 'camera' or 'plane', got %r" % (align,))
    target = _sheet(target_sheet, d) if target_sheet is not None else None
    img, camera = capture.capture(d, width_px, height_px, background, bool(hide_sheets),
                                  factor)
    _ensure_qt()
    if target is None:
        k = 297.0 / float(max(img.width(), img.height()))
        size = (round(img.width() * k, 2), round(img.height() * k, 2))
        placement = scale = None
        if align == "camera":
            placement, vis_w, _vis_h = capture.camera_frame(camera["inventor"], img.width(),
                                                            img.height())
            scale = vis_w / size[0]
        obj, e = _sheet_with_picture(d, img, None, size, 150, "white", "XZ", tr("3D view"),
                                     camera, placement, scale)
    else:
        obj = target
        temps = []

        def change(data):
            e = image_element(data, img, None, camera=camera, margin=0.0 if fill else 0.05)
            if fill:                    # the background picture: at the bottom
                e.extra["background"] = True
                data.elements.insert(0, e)
            else:
                data.elements.append(e)
            temps.append(data.files[e.file])
            return e
        try:
            e = _edit(obj, None, tr("Edit sketch sheet"), change)
        finally:
            _remove_temps(temps)
    return {"sheet": _sheet_info(obj), "image": _image_out(e), "camera": camera}


def capture_underlay(sheet, mode="plane", style="edges", opacity=0.4, hide_sheets=True,
                     doc=None):
    """GUI. 3D view guide under the strokes of a sheet: mode "plane" = an
    orthographic view along the sheet's normal, framed exactly on the sheet
    in true size (a stroke drawn on an edge falls on it in 3D). style:
    edges (black lines on white), wireframe, shaded. Stored apart from the
    strokes, shown on the board, never in the image plane nor the exports
    (render_png(include_underlay=True) to include it). Returns metadata."""
    from . import capture
    from . import sheet as sheet_mod
    capture.require_gui()
    if mode != "plane":
        raise InvalidArgumentError("mode must be 'plane' (camera mode: next version)")
    if style not in capture.UNDERLAY_STYLES:
        raise InvalidArgumentError("style must be one of %s, got %r"
                                   % (", ".join(capture.UNDERLAY_STYLES), style))
    opacity = _num(opacity, "opacity", 0.0, 1.0)
    obj = _sheet(sheet, doc)
    _flat_only(obj)
    _ensure_qt()
    img, settings = capture.capture_plane(obj, sheet_mod.sheet_data(obj), style,
                                          bool(hide_sheets))
    from . import images
    tmp = images.save_temp(img, "croquis_underlay")

    def change(data):
        data.underlay = settings
        data.files[model.SheetData.UNDERLAY_FILE] = tmp
        data.layers["underlay"]["opacity"] = opacity
        data.layers["underlay"]["visible"] = True
    try:
        return _edit(obj, None, tr("Edit sketch sheet"), change)
    finally:
        _remove_temps([tmp])


def refresh_underlay(sheet, doc=None):
    """GUI. Capture the guide again with its stored settings."""
    from . import sheet as sheet_mod
    obj = _sheet(sheet, doc)
    data = sheet_mod.sheet_data(obj)
    if data.underlay is None:
        raise InvalidArgumentError("the sheet has no underlay")
    s = data.underlay
    return capture_underlay(obj, s.get("mode", "plane"), s.get("style", "edges"),
                            data.layers["underlay"]["opacity"], s.get("hide_sheets", True))


def sheets_visible(doc=None):
    """True when every sheet's image plane is shown, False when none is,
    None when mixed or when the document has no sheet. Notebook pages do
    not count (they stay off the 3D view)."""
    from . import sheet as sheet_mod
    planes = [sheet_mod.display_object(o) for o in _doc(doc).Objects
              if sheet_mod.is_sheet(o) and o.ImagePlane is not None
              and sheet_mod.notebook_of(o) is None]
    if not planes:
        return None
    shown = [bool(p.Visibility) for p in planes]
    return True if all(shown) else (False if not any(shown) else None)


def set_sheets_visible(doc=None, visible=None):
    """Show or hide the image planes of every sheet of the document at once
    (visible=None: toggle, hiding when all are shown), notebook pages
    excepted. Returns the number of sheets changed."""
    from . import sheet as sheet_mod
    d = _doc(doc)
    if visible is None:
        visible = sheets_visible(d) is not True
    if not isinstance(visible, bool):
        raise InvalidArgumentError("visible must be True, False or None")
    n = 0
    for o in d.Objects:
        if sheet_mod.is_sheet(o) and o.ImagePlane is not None \
                and sheet_mod.notebook_of(o) is None \
                and sheet_mod.is_shown(o) != visible:
            sheet_mod.set_shown(o, visible)
            n += 1
    return n


def resize_sheet(sheet, left=0.0, right=0.0, top=0.0, bottom=0.0, doc=None):
    """Grow (or shrink, with negative values) the sheet on its sides, in mm
    of the sheet. Strokes, pictures, texts and shapes keep their place on
    the paper and in 3D: the image plane is moved accordingly. A 3D guide no
    longer fits: it is captured again in the GUI, removed in freecadcmd.
    Returns the metadata."""
    from . import sheet as sheet_mod
    obj = _sheet(sheet, doc)
    _flat_only(obj)
    lf, rt = _num(left, "left"), _num(right, "right")
    tp, bt = _num(top, "top"), _num(bottom, "bottom")
    data0 = sheet_mod.sheet_data(obj)
    if data0.width + lf + rt < 10 or data0.height + tp + bt < 10:
        raise InvalidArgumentError("the sheet would be smaller than 10 mm")
    had_guide = data0.underlay is not None
    k = float(getattr(obj, "Scale", 1.0) or 1.0)
    _ensure_qt()

    def run():
        data = sheet_mod.sheet_data(obj)
        data.extend(lf, rt, tp, bt)
        if had_guide:                   # stretched over the new size it would lie
            data.underlay = None
            data.files.pop(model.SheetData.UNDERLAY_FILE, None)
        img = obj.ImagePlane
        if img is not None:
            plc = img.Placement
            # the plane is centred on its base: move it by half the growth
            shift = plc.Rotation.multVec(App.Vector((rt - lf) / 2.0 * k, (tp - bt) / 2.0 * k, 0))
            img.Placement = App.Placement(plc.Base + shift, plc.Rotation)
        sheet_mod.write(obj, data)      # sizes the plane from the new sheet size
    _transaction(obj.Document, tr("Edit sketch sheet"), run)
    if had_guide and App.GuiUp:
        old = data0.underlay
        try:
            capture_underlay(obj, old.get("mode", "plane"), old.get("style", "edges"),
                             data0.layers["underlay"]["opacity"], old.get("hide_sheets", True))
        except Exception as exc:
            App.Console.PrintWarning("Croquis: 3D guide not captured again (%s)\n" % exc)
    return _sheet_info(obj)


def set_scale(sheet, scale=None, segment=None, length_mm=None, doc=None):
    """Size of the sheet in 3D: either `scale` (3D mm per sheet mm), or a
    `segment` [[x1, y1], [x2, y2]] on the sheet (mm) whose real length is
    `length_mm`. Returns metadata (with "scale")."""
    if scale is None:
        if segment is None or length_mm is None:
            raise InvalidArgumentError("give scale, or segment and length_mm")
        try:
            (x1, y1), (x2, y2) = segment
        except (TypeError, ValueError):
            raise InvalidArgumentError("segment must be [[x1, y1], [x2, y2]]")
        seg = ((_num(x2, "x2") - _num(x1, "x1")) ** 2 + (_num(y2, "y2") - _num(y1, "y1")) ** 2) \
            ** 0.5
        if seg <= 0:
            raise InvalidArgumentError("the segment has no length")
        scale = _num(length_mm, "length_mm", 1e-6, 1e9) / seg
    scale = _num(scale, "scale", 1e-6, 1e6)
    _flat_only(_sheet(sheet, doc))

    def change(data):
        data.plane_scale = scale
    return _edit(sheet, doc, tr("Edit sketch sheet"), change)


BACKGROUNDS = ("guide_edges", "guide_wireframe", "guide_shaded", "picture", "none")


def set_background(sheet, background, hide_sheets=True, doc=None):
    """Change the background of a sheet, as chosen in the New sheet
    dialog: "guide_edges" / "guide_wireframe" / "guide_shaded" (3D guide,
    GUI), "picture" (capture of the 3D view filling the sheet, GUI) or
    "none". The former guide and background picture are removed; strokes,
    texts and other pictures stay. Returns the metadata."""
    if background not in BACKGROUNDS:
        raise InvalidArgumentError("background must be one of %s, got %r"
                                   % (", ".join(BACKGROUNDS), background))
    obj = _sheet(sheet, doc)
    if background != "none":
        from . import capture
        capture.require_gui()

    def change(data):
        data.elements = [e for e in data.elements
                         if not (getattr(e, "kind", None) == "image"
                                 and e.extra.get("background"))]
        data.underlay = None
        data.files.pop(model.SheetData.UNDERLAY_FILE, None)
    _edit(obj, None, tr("Change background"), change)
    if background.startswith("guide_"):
        capture_underlay(obj, style=background[6:], hide_sheets=hide_sheets)
    elif background == "picture":
        capture_3d_view(obj.Document, hide_sheets=hide_sheets, target_sheet=obj, fill=True)
    return _sheet_info(obj)


def clear_underlay(sheet, doc=None):
    """Remove the 3D view guide of a sheet."""
    def change(data):
        data.underlay = None
        data.files.pop(model.SheetData.UNDERLAY_FILE, None)
    return _edit(sheet, doc, tr("Edit sketch sheet"), change)


def restore_image_view(sheet, image_id, doc=None):
    """GUI. Put the 3D view back to the camera recorded with a captured
    picture. Returns the camera."""
    from . import capture
    from . import sheet as sheet_mod
    capture.require_gui()
    obj = _sheet(sheet, doc)
    e = _find_image(sheet_mod.sheet_data(obj), image_id)
    if not e.camera:
        raise InvalidArgumentError("the picture %r has no recorded view" % (image_id,))
    capture.restore_camera(capture.view_3d(obj.Document), e.camera)
    return e.camera


# ----------------------------------------------------------------------
#  Notebooks: pages kept off the 3D scene
# ----------------------------------------------------------------------
def _notebook(notebook, doc=None):
    from . import sheet as sheet_mod
    if isinstance(notebook, str):
        d = _doc(doc)
        obj = d.getObject(notebook)
        if obj is None:
            matches = [o for o in d.getObjectsByLabel(notebook) if sheet_mod.is_notebook(o)]
            obj = matches[0] if matches else None
        if obj is None:
            raise SheetNotFoundError("no notebook %r in document %r" % (notebook, d.Name))
    else:
        obj = notebook
    if not sheet_mod.is_notebook(obj):
        raise SheetNotFoundError("%r is not a Croquis notebook" % getattr(obj, "Name", obj))
    return obj


def _notebook_info(nb):
    from . import sheet as sheet_mod
    return {"name": nb.Name, "label": nb.Label, "document": nb.Document.Name,
            "pages": [{"name": p.Name, "label": p.Label,
                       "width_mm": float(p.SheetWidth.Value),
                       "height_mm": float(p.SheetHeight.Value)}
                      for p in sheet_mod.notebook_pages(nb)]}


def _page_index(index):
    if index is None:
        return None
    if isinstance(index, bool) or not isinstance(index, int) or index < 0:
        raise InvalidArgumentError("index must be a non-negative integer or None, got %r"
                                   % (index,))
    return index


def list_notebooks(doc=None):
    """Notebooks of a document, with their pages in order."""
    from . import sheet as sheet_mod
    return [_notebook_info(o) for o in _doc(doc).Objects if sheet_mod.is_notebook(o)]


def create_notebook(doc=None, label=None):
    """New empty notebook: a group of pages kept off the 3D scene (their
    image planes exist, hidden, so files open without the addon). Returns
    the notebook metadata."""
    from . import sheet as sheet_mod
    d = _doc(doc)
    if label is not None and not isinstance(label, str):
        raise InvalidArgumentError("label must be a string")
    nb = _transaction(d, tr("New notebook"), lambda: sheet_mod.create_notebook(d, label))
    d.recompute()
    return _notebook_info(nb)


def get_notebook(notebook, doc=None):
    """Metadata of a notebook: name, label, pages in order."""
    return _notebook_info(_notebook(notebook, doc))


def add_notebook_page(notebook, format="A4P", dpi=150, paper="white", label=None,
                      index=None, width_mm=None, height_mm=None, doc=None):
    """New page in a notebook, at `index` (None: last). format: key of
    model.FORMATS, or "custom" with width_mm and height_mm. The page is an
    ordinary sheet (strokes, pictures, texts, exports) whose image plane is
    hidden. Returns the sheet metadata."""
    from . import sheet as sheet_mod
    nb = _notebook(notebook, doc)
    d = nb.Document
    size = None
    if format == "custom":
        size = (_num(width_mm, "width_mm", 10, 5000), _num(height_mm, "height_mm", 10, 5000))
    elif format not in [k for k, _l, _w, _h in model.FORMATS]:
        raise InvalidArgumentError("format must be one of %s or custom, got %r"
                                   % (", ".join(k for k, _l, _w, _h in model.FORMATS), format))
    _check_sheet_args(dpi, paper, "XZ")
    index = _page_index(index)
    _ensure_qt()

    def run():
        obj = sheet_mod.create_sheet(d, format, dpi, paper, "XZ",
                                     label or tr("Page {n}").format(
                                         n=len(sheet_mod.notebook_pages(nb)) + 1),
                                     size=size)
        sheet_mod.put_in_notebook(obj, nb, index)
        return obj
    obj = _transaction(d, tr("New notebook page"), run)
    d.recompute()
    return _sheet_info(obj)


def move_to_notebook(sheet, notebook, index=None, doc=None):
    """Make a sheet a page of a notebook at `index` (None: last), its image
    plane hidden; also reorders a page within its notebook. Returns the
    sheet metadata."""
    from . import sheet as sheet_mod
    obj = _sheet(sheet, doc)
    nb = _notebook(notebook, doc if doc is not None else obj.Document)
    if nb.Document is not obj.Document:
        raise InvalidArgumentError("the sheet and the notebook are in different documents")
    index = _page_index(index)
    _transaction(obj.Document, tr("Move to notebook"),
                 lambda: sheet_mod.put_in_notebook(obj, nb, index))
    obj.Document.recompute()
    return _sheet_info(obj)


def remove_from_notebook(sheet, doc=None):
    """Take a page out of its notebook: it becomes a sheet of the 3D scene
    again, image plane shown. Returns the sheet metadata."""
    from . import sheet as sheet_mod
    obj = _sheet(sheet, doc)
    if sheet_mod.notebook_of(obj) is None:
        raise InvalidArgumentError("%s is not a notebook page" % obj.Name)
    _transaction(obj.Document, tr("Show in 3D"), lambda: sheet_mod.take_out_of_notebook(obj))
    obj.Document.recompute()
    return _sheet_info(obj)


SCREEN_PX_PER_MM = 96.0 / 25.4     # natural size of a picture without DPI (screen)


def add_notebook_page_from_image(notebook, path, dpi=150, paper="white", long_side_mm=None,
                                 label=None, index=None, doc=None):
    """New notebook page shaped like the picture, the picture filling it
    (screenshots, catalogue scans). long_side_mm: size of the long side;
    None: the natural size of a screen picture (96 pixels per inch),
    between 50 and 297 mm. Returns {"sheet": metadata, "image": element}."""
    from . import images
    nb = _notebook(notebook, doc)
    if not isinstance(path, str) or not os.path.isfile(path):
        raise InvalidArgumentError("no image file %r" % (path,))
    _check_sheet_args(dpi, paper, "XZ")
    index = _page_index(index)
    _ensure_qt()
    try:
        img = images.read(path)
    except ValueError as exc:
        raise InvalidArgumentError(str(exc))
    long_px = float(max(img.width(), img.height()))
    if long_side_mm is None:
        long_side_mm = min(297.0, max(50.0, long_px / SCREEN_PX_PER_MM))
    long_side_mm = _num(long_side_mm, "long_side_mm", 10, 5000)
    k = long_side_mm / long_px
    size = (round(img.width() * k, 2), round(img.height() * k, 2))
    from . import sheet as sheet_mod
    obj, e = _sheet_with_picture(nb.Document, img, path, size, dpi, paper, "XZ",
                                 label or tr("Page {n}").format(
                                     n=len(sheet_mod.notebook_pages(nb)) + 1),
                                 notebook=nb, index=index)
    return {"sheet": _sheet_info(obj), "image": _image_out(e)}


def export_notebook_pdf(notebook, path, dpi=300, doc=None):
    """Write every page of a notebook, in order, to one PDF (as
    export_pdf). Returns the path."""
    from . import sheet as sheet_mod
    nb = _notebook(notebook, doc)
    pages = sheet_mod.notebook_pages(nb)
    if not pages:
        raise InvalidArgumentError("the notebook %s has no page" % nb.Name)
    return export_pdf(pages, path, dpi)


# ----------------------------------------------------------------------
#  TechDraw
# ----------------------------------------------------------------------
def _techdraw():
    from . import techdraw
    if not techdraw.available():
        raise ModuleUnavailableError("the TechDraw module is not available")
    return techdraw


def _td_view_out(view):
    from . import techdraw
    page = techdraw.page_of(view)
    return {"view": view.Name, "label": view.Label,
            "page": page.Name if page is not None else None,
            "sheet": getattr(view, techdraw.SHEET_PROP).Name,
            "scale": float(getattr(view, techdraw.SCALE_PROP)),
            "x_mm": float(view.X.Value), "y_mm": float(view.Y.Value),
            "width_mm": float(view.Width), "height_mm": float(view.Height)}


def send_to_techdraw(sheet, page=None, scale=None, x_mm=None, y_mm=None, template=None,
                     label=None, doc=None):
    """Show a sheet (or notebook page) on a TechDraw page, kept up to date
    when the sheet changes. page: an existing TechDraw page (object, Name or
    Label), or None for a new page with `template` (an SVG file; None: the
    TechDraw default template, else an A4 landscape one). scale: size on
    the page of one millimetre of the sheet (None: fitted on the page, at
    most 1). x_mm, y_mm: centre of the view
    from the page's bottom left corner (default: the page centre). The view
    is a plain TechDraw image view holding a copy of the render, so the
    page opens without the addon. Returns the view metadata."""
    obj = _sheet(sheet, doc)
    td = _techdraw()
    d = obj.Document
    if scale is not None:
        scale = _num(scale, "scale", 0.001, 1000)
    x = None if x_mm is None else _num(x_mm, "x_mm")
    y = None if y_mm is None else _num(y_mm, "y_mm")
    if template is not None and (not isinstance(template, str)
                                 or not os.path.isfile(template)):
        raise InvalidArgumentError("no template file %r" % (template,))
    target = None
    if page is not None:
        target = d.getObject(page) if isinstance(page, str) else page
        if target is None and isinstance(page, str):
            matches = [o for o in d.getObjectsByLabel(page) if td.is_page(o)]
            target = matches[0] if matches else None
        if target is None or not td.is_page(target):
            raise InvalidArgumentError("%r is not a TechDraw page" % (page,))
        if target.Document is not d:
            raise InvalidArgumentError("the sheet and the page are in different documents")
    _ensure_qt()

    def run():
        pg = target if target is not None else td.new_page(d, template)
        return td.add_view(obj, pg, scale, x, y, label)
    view = _transaction(d, tr("Send to TechDraw"), run)
    d.recompute()
    return _td_view_out(view)


def list_techdraw_views(sheet, doc=None):
    """TechDraw views showing a sheet: view, page, scale, position, size."""
    from . import techdraw
    return [_td_view_out(v) for v in techdraw.views_of(_sheet(sheet, doc))]


def update_techdraw_views(sheet, doc=None):
    """Give the sheet's TechDraw views its current image (done anyway each
    time the sheet is written). Returns the number of views."""
    from . import techdraw
    obj = _sheet(sheet, doc)
    views = techdraw.views_of(obj)
    if views:
        _ensure_qt()
        _transaction(obj.Document, tr("Update TechDraw views"),
                     lambda: techdraw.refresh_views(obj))
        obj.Document.recompute()
    return len(views)


# ----------------------------------------------------------------------
#  Rendering
# ----------------------------------------------------------------------
def render_png(sheet, path=None, include_underlay=False, dpi=None, doc=None):
    """Render the sheet to a PNG file (a temporary file when path is None)
    without changing the document. Returns the path."""
    from . import sheet as sheet_mod
    from .render import compositor
    obj = _sheet(sheet, doc)
    if dpi is not None and (isinstance(dpi, bool) or not isinstance(dpi, int)
                            or not 10 <= dpi <= 1200):
        raise InvalidArgumentError("dpi must be an integer in [10, 1200], got %r" % (dpi,))
    if path is None:
        fd, path = tempfile.mkstemp(prefix="croquis_%s_" % obj.Name, suffix=".png")
        os.close(fd)
    _ensure_qt()
    data = sheet_mod.sheet_data(obj)
    if not compositor.save_png(data, path, dpi=dpi, underlay=bool(include_underlay)):
        raise InvalidArgumentError("could not write %r" % (path,))
    return path


def export_pdf(sheets, path, dpi=300, doc=None):
    """Write one sheet or a list of sheets to a PDF (one page per sheet at
    its size in mm). Line, spline, arrow strokes and texts are vector
    graphics; pencil, marker, pictures and paper are pictures at `dpi`;
    the 3D view guide is never exported. Returns the path."""
    from . import sheet as sheet_mod
    from .render import pdf
    if not isinstance(path, str) or not path:
        raise InvalidArgumentError("path must be a file name")
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not 50 <= dpi <= 1200:
        raise InvalidArgumentError("dpi must be an integer in [50, 1200], got %r" % (dpi,))
    items = sheets if isinstance(sheets, (list, tuple)) else [sheets]
    if not items:
        raise InvalidArgumentError("no sheet given")
    datas = [sheet_mod.sheet_data(_sheet(s, doc)) for s in items]
    _ensure_qt()
    pdf.save_pdf(datas, path, dpi)
    return path


def export_png(sheet, path, dpi=None, doc=None):
    """Write the sheet as a PNG file at `path`. Returns the path."""
    if not isinstance(path, str) or not path:
        raise InvalidArgumentError("path must be a file name")
    return render_png(sheet, path, dpi=dpi, doc=doc)


# ----------------------------------------------------------------------
#  Introspection
# ----------------------------------------------------------------------
PUBLIC = ["list_sheets", "create_sheet", "get_sheet", "regenerate", "set_paper", "set_layer",
          "list_strokes", "add_strokes", "add_arrow", "delete_strokes", "add_image",
          "new_sheet_from_image", "list_images", "update_image_element",
          "delete_image_element", "capture_3d_view", "restore_image_view", "capture_underlay",
          "refresh_underlay", "clear_underlay", "set_scale", "resize_sheet", "sheets_visible",
          "set_sheets_visible", "create_sheet_on_face", "create_sheet_from_line",
          "create_sheet_on_plane", "create_sheet_on_cylinder", "create_sketch_on_sheet",
          "create_curved_sheet", "strokes_to_curves", "sheet_to_surface",
          "set_surface_visible", "add_text", "list_texts",
          "edit_text", "delete_text", "fill_area", "set_background", "render_png",
          "export_png", "export_pdf", "add_table", "list_tables", "update_table",
          "delete_table", "refresh_tables", "list_notebooks", "create_notebook", "get_notebook",
          "add_notebook_page", "add_notebook_page_from_image", "move_to_notebook",
          "remove_from_notebook", "export_notebook_pdf", "send_to_techdraw", "list_techdraw_views",
          "update_techdraw_views", "describe"]

GUI_ONLY = ["capture_3d_view", "restore_image_view", "capture_underlay", "refresh_underlay"]


def describe():
    """Catalogue of the API: version, functions (signature, summary, GUI
    requirement), tools, layers, formats and papers."""
    funcs = {}
    for name in PUBLIC:
        fn = globals()[name]
        doc = inspect.getdoc(fn) or ""
        funcs[name] = {"signature": name + str(inspect.signature(fn)),
                       "summary": doc.split("\n\n")[0].replace("\n", " "),
                       "gui": name in GUI_ONLY}
    return {
        "api_version": API_VERSION,
        "format_version": model.FORMAT_VERSION,
        "functions": funcs,
        "tools": {k: {"kind": t["kind"], "layer": t["layer"], "color": t["color"],
                      "size": t["size"], "opacity": t["opacity"]}
                  for k, t in model.TOOLS.items()},
        "layers": [k for k, _l, _b in model.LAYERS],
        "erasable_layers": list(model.ERASABLE_LAYERS),
        "formats": {k: [w, h] for k, _l, w, h in model.FORMATS},
        "papers": [k for k, _l, _c in model.PAPERS],
        "planes": ["XY", "XZ", "YZ"],
    }
