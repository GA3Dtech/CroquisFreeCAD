# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - 3D view capture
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
capture.py (Croquis) - pictures of the 3D view, shared by the manual
capture (B2) and the underlay guides (B3, B4). GUI only.

The board is an MDI view too: when it is the active tab, "the active view"
is the board. Captures always target the document's own 3D view.
"""

import os
import tempfile

import FreeCAD as App

from .errors import GuiRequiredError

BACKGROUNDS = {"current": "Current", "white": "White", "transparent": "Transparent"}


def require_gui():
    if not App.GuiUp:
        raise GuiRequiredError("capturing the 3D view needs the FreeCAD GUI")


def view_3d(doc):
    """The 3D view of a document: the active one when it is a 3D view of
    that document, else its first 3D view."""
    require_gui()
    import FreeCADGui as Gui
    gdoc = Gui.getDocument(doc.Name)
    views = gdoc.mdiViewsOfType("Gui::View3DInventor")
    if not views:
        raise GuiRequiredError("the document %r has no 3D view" % doc.Name)
    try:
        active = gdoc.ActiveView
        if active in views:
            return active
    except Exception:
        pass
    return views[0]


def camera_of(view):
    """Camera of a 3D view, JSON-ready (the Inventor camera node as text,
    plus a few readable fields)."""
    text = view.getCamera()
    # the node type is in its text (no need for pivy)
    ortho = "OrthographicCamera" in text.split("{", 1)[0]
    rot = view.getCameraOrientation()
    return {"inventor": text, "type": "ortho" if ortho else "perspective",
            "orientation": [rot.Q[0], rot.Q[1], rot.Q[2], rot.Q[3]]}


def stop_animation(view):
    """A running camera animation (standard views, fit all) would overwrite
    a camera set now: stop it first."""
    try:
        view.stopAnimating()
    except Exception:
        pass


def restore_camera(view, camera):
    stop_animation(view)
    view.setCamera(camera["inventor"])


def sheet_planes(doc):
    """What shows the Croquis sheets of a document in the 3D view: their
    image planes, or the sheets themselves when they are curved."""
    from . import sheet
    return [sheet.display_object(o) for o in doc.Objects
            if sheet.is_sheet(o) and o.ImagePlane is not None]


class HiddenObjects(object):
    """Context manager: hide some objects in the 3D view, then restore."""

    def __init__(self, objects):
        self.objects = [o for o in objects if o is not None and o.ViewObject is not None]
        self.saved = []

    def __enter__(self):
        self.saved = [(o, o.ViewObject.Visibility) for o in self.objects]
        for o, _v in self.saved:
            o.ViewObject.Visibility = False
        return self

    def __exit__(self, *exc):
        for o, visible in self.saved:
            o.ViewObject.Visibility = visible
        return False


class NoNaviCube(object):
    """Context manager: the navigation cube is drawn into saved images;
    hide it during a capture."""

    def __init__(self, view):
        self.viewer = None
        self.was = False
        try:
            self.viewer = view.getViewer()
            self.was = self.viewer.isEnabledNaviCube()
        except Exception:
            self.viewer = None

    def __enter__(self):
        if self.viewer is not None and self.was:
            self.viewer.setEnabledNaviCube(False)
        return self

    def __exit__(self, *exc):
        if self.viewer is not None and self.was:
            self.viewer.setEnabledNaviCube(True)
        return False


def grab(view, width, height, background="current"):
    """QImage of the 3D view at width x height pixels (no navigation cube)."""
    from .images import read
    fd, path = tempfile.mkstemp(prefix="croquis_capture_", suffix=".png")
    os.close(fd)
    try:
        with NoNaviCube(view):
            view.saveImage(path, int(width), int(height), BACKGROUNDS[background])
        return read(path)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def view_size(view):
    """Pixel size of a 3D view's widget."""
    try:
        size = view.getSize()
        return int(size[0]), int(size[1])
    except Exception:
        return 800, 600


def capture(doc, width=None, height=None, background="current", hide_sheets=True,
            factor=1.0):
    """(QImage, camera dict) of the document's 3D view. Default size: the
    view's own size times `factor`."""
    view = view_3d(doc)
    stop_animation(view)        # capture the view where it ends, not mid-way
    if width is None or height is None:
        w, h = view_size(view)
        width, height = int(w * factor), int(h * factor)
    hidden = sheet_planes(doc) if hide_sheets else []
    with HiddenObjects(hidden):
        img = grab(view, width, height, background)
    return img, camera_of(view)


# ----------------------------------------------------------------------
#  Underlay guide aligned on the sheet plane (B3)
# ----------------------------------------------------------------------
UNDERLAY_STYLES = ("edges", "wireframe", "shaded")
FAR = 100000.0      # mm: the camera sees the whole model on both sides


def plane_camera(placement, width, height, distance=FAR):
    """Inventor text of an orthographic camera looking at an image plane
    of width x height mm (centred on its placement, facing its +Z) along
    its normal, framing exactly the sheet. With ADJUST_CAMERA, a portrait
    viewport keeps the camera height as its width: height is set so the
    sheet fills the picture either way. distance: from the plane (nearly 0:
    only what lies behind it is seen)."""
    rot = placement.Rotation
    normal = rot.multVec(App.Vector(0, 0, 1))
    pos = placement.Base + normal * distance
    axis, angle = rot.Axis, rot.Angle
    h = height if width >= height else width
    return ("#Inventor V2.1 ascii\n\nOrthographicCamera {\n"
            "  viewportMapping ADJUST_CAMERA\n"
            "  position %.9g %.9g %.9g\n"
            "  orientation %.9g %.9g %.9g %.9g\n"
            "  nearDistance %d\n  farDistance %.9g\n  aspectRatio 1\n"
            "  focalDistance %.9g\n  height %.9g\n}\n"
            % (pos.x, pos.y, pos.z, axis.x, axis.y, axis.z, angle,
               0 if distance < 1 else 1, 2 * FAR, max(distance, 1.0), h))


class DrawStyle(object):
    """Context manager: every shape shown as wireframe (black lines for the
    'edges' style), then restored."""

    def __init__(self, doc, style):
        self.doc = doc
        self.style = style
        self.saved = []

    def __enter__(self):
        if self.style == "shaded":
            return self
        for o in self.doc.Objects:
            vo = getattr(o, "ViewObject", None)
            if vo is None or not hasattr(vo, "DisplayMode") or not vo.Visibility:
                continue
            # the modes of a view provider: listDisplayModes() (getDisplayModes
            # is a Python view provider method), or the property enumeration
            try:
                modes = vo.listDisplayModes()
            except Exception:
                try:
                    modes = vo.getEnumerationsOfProperty("DisplayMode")
                except Exception:
                    modes = []
            if "Wireframe" not in modes:
                continue
            saved = {"DisplayMode": vo.DisplayMode}
            if self.style == "edges" and hasattr(vo, "LineColor"):
                saved["LineColor"] = vo.LineColor
                vo.LineColor = (0.0, 0.0, 0.0)
            vo.DisplayMode = "Wireframe"
            self.saved.append((vo, saved))
        return self

    def __exit__(self, *exc):
        for vo, saved in self.saved:
            for k, v in saved.items():
                setattr(vo, k, v)
        return False


def grayscale(img):
    from .qt import QtGui
    return img.convertToFormat(QtGui.QImage.Format_Grayscale8) \
        .convertToFormat(QtGui.QImage.Format_ARGB32)


def _plane_shot(obj, data, hidden, style, background, max_px, distance=FAR):
    """Picture of the sheet's plane seen from its normal, framed on the
    sheet in true size; the user's camera, draw styles and visibilities
    restored."""
    doc = obj.Document
    view = view_3d(doc)
    w_px, h_px = data.pixel_size()
    k = min(1.0, float(max_px) / max(w_px, h_px))
    w_px, h_px = max(16, int(round(w_px * k))), max(16, int(round(h_px * k)))
    stop_animation(view)
    user = view.getCamera()
    try:
        with HiddenObjects(hidden), DrawStyle(doc, style):
            # frame the image plane as it is in 3D: sheet size x Scale
            k = float(getattr(obj, "Scale", 1.0) or 1.0)
            view.setCamera(plane_camera(obj.ImagePlane.Placement, data.width * k,
                                        data.height * k, distance))
            return grab(view, w_px, h_px, background)
    finally:
        view.setCamera(user)


def capture_plane(obj, data, style="edges", hide_sheets=True, max_px=3000):
    """(QImage, settings) of the sheet's plane seen from its normal, framed
    on the sheet in true size, with the sheet's proportions; the sheet's
    own image plane (and the other sheets) hidden; the user's camera and
    the draw styles restored afterwards."""
    require_gui()
    if style not in UNDERLAY_STYLES:
        raise ValueError("style must be one of %s" % ", ".join(UNDERLAY_STYLES))
    from . import sheet as sheet_mod
    if sheet_mod.is_curved(obj):
        from .i18n import tr
        raise ValueError(tr("Not available on a curved sheet."))
    hidden = sheet_planes(obj.Document) if hide_sheets else [obj.ImagePlane]
    img = _plane_shot(obj, data, hidden, style, "white" if style == "edges" else "current",
                      max_px)
    if style == "edges":
        img = grayscale(img)
    return img, {"mode": "plane", "style": style, "hide_sheets": bool(hide_sheets)}


def capture_below(obj, data, max_px=1600, front=False):
    """Transparent QImage of the model under a flat sheet, without the
    sheets: the camera is on the sheet's plane, so what is in front of it
    is left out (unless `front`). The document is not marked as modified."""
    import FreeCADGui as Gui
    require_gui()
    gdoc = Gui.getDocument(obj.Document.Name)
    modified = gdoc.Modified
    try:
        return _plane_shot(obj, data, sheet_planes(obj.Document), "shaded", "transparent",
                           max_px, distance=FAR if front else 0.01)
    finally:
        if not modified:
            gdoc.Modified = False


# ----------------------------------------------------------------------
#  Sheet placed in the camera plane (capture onto a new sheet)
# ----------------------------------------------------------------------
def _floats(text, key, n):
    import re
    m = re.search(r"\b%s\s+([-+0-9.eE]+(?:\s+[-+0-9.eE]+){%d})" % (key, n - 1), text)
    return [float(v) for v in m.group(1).split()] if m else None


def camera_frame(camera_text, view_w, view_h):
    """(Placement, visible width mm, visible height mm) of the plane at
    the camera's focal distance, facing the camera, framing exactly what a
    view_w x view_h picture of that camera shows (orthographic: the view
    height; perspective: the field angle at the focal distance; Inventor's
    ADJUST_CAMERA rule for portrait views)."""
    import math
    pos = _floats(camera_text, "position", 3)
    ori = _floats(camera_text, "orientation", 4)
    focal = (_floats(camera_text, "focalDistance", 1) or [10.0])[0]
    if pos is None or ori is None:
        raise ValueError("unreadable camera")
    rot = App.Rotation(App.Vector(*ori[:3]), math.degrees(ori[3]))
    centre = App.Vector(*pos) + rot.multVec(App.Vector(0, 0, -1)) * focal
    if "OrthographicCamera" in camera_text.split("{", 1)[0]:
        h = (_floats(camera_text, "height", 1) or [100.0])[0]
    else:
        angle = (_floats(camera_text, "heightAngle", 1) or [math.pi / 4])[0]
        h = 2.0 * focal * math.tan(angle / 2.0)
    aspect = float(view_w) / float(view_h)
    vis_w, vis_h = (h * aspect, h) if aspect >= 1 else (h, h / aspect)
    return App.Placement(centre, rot), vis_w, vis_h


def camera_sheet(doc, size=None):
    """Placement and scale of a new sheet lying on the document's 3D view
    (camera plane at the focal distance): (placement, (width, height) mm,
    scale). size=None: the sheet takes the view's proportions (long side
    297 mm); otherwise the given sheet is fitted on the view's height."""
    view = view_3d(doc)
    stop_animation(view)
    w_px, h_px = view_size(view)
    placement, vis_w, vis_h = camera_frame(view.getCamera(), w_px, h_px)
    if size is None:
        k = 297.0 / float(max(w_px, h_px))
        size = (round(w_px * k, 2), round(h_px * k, 2))
        scale = vis_w / size[0]
    else:
        scale = vis_h / size[1]
    return placement, size, scale
