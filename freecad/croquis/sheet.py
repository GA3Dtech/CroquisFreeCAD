# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - sheet document object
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
sheet.py (Croquis) - the "Croquis::Sheet" object of a document.

A sheet is an App::FeaturePython holding the strokes as JSON (property
SheetData, model.SheetData) and a link to an Image::ImagePlane showing the
rendered PNG in the 3D scene. The image plane is a plain FreeCAD image
plane: everything that works with an imported picture works with it.

    create_sheet(doc, ...)     new sheet + image plane, returns the sheet
    update_image(obj, data)    render the PNG and load it in the image plane
    open_board(obj)            drawing board in a FreeCAD tab (GUI)

This module must import without the GUI (the proxies are restored when a
document is opened in FreeCADCmd): Qt and FreeCADGui are imported lazily.
"""

import os
import tempfile

import FreeCAD as App

from . import icon, model
from .i18n import tr

TYPE = "Croquis::Sheet"
PLANES = ("XY", "XZ", "YZ")


def is_sheet(obj):
    proxy = getattr(obj, "Proxy", None)
    return getattr(proxy, "Type", None) == TYPE


def is_curved(obj):
    """A sheet lying on a curved surface (see curved.py)."""
    return bool(getattr(obj, "Support", ""))


def support_of(obj):
    """Where the sheet lies in space: support.FlatSupport (its image plane)
    or support.CurvedSupport."""
    from . import support
    if is_curved(obj):
        return support.CurvedSupport.from_json(obj.Support)
    plc = obj.ImagePlane.Placement
    rot = plc.Rotation
    return support.FlatSupport(tuple(plc.Base), tuple(rot.multVec(App.Vector(1, 0, 0))),
                               tuple(rot.multVec(App.Vector(0, 1, 0))),
                               float(getattr(obj, "Scale", 1.0) or 1.0),
                               obj.SheetWidth.Value, obj.SheetHeight.Value)


def display_object(obj):
    """The object showing the sheet in the 3D view: its image plane, or the
    sheet itself when it is curved (its flat image plane stays hidden)."""
    return obj if is_curved(obj) else obj.ImagePlane


def plane_rotation(plane):
    """Rotation putting the image (X right, Y up, facing +Z) on a plane of
    the document, seen the right way up from the matching standard view."""
    if plane == "XZ":       # front view: image X -> X, image up -> Z
        return App.Rotation(App.Vector(1, 0, 0), 90)
    if plane == "YZ":       # right view: image X -> Y, image up -> Z
        return App.Rotation(App.Vector(1, 1, 1), 120)
    return App.Rotation()


def sheet_data(obj):
    """model.SheetData of a sheet object (paper and dpi from its properties,
    picture files from its file properties)."""
    data = model.SheetData.from_json(obj.SheetData)
    data.paper = obj.Paper
    data.dpi = int(obj.Resolution)
    for e in data.elements:
        name = getattr(e, "file", None)
        if name and hasattr(obj, name):
            data.files[name] = getattr(obj, name)
    # Scale of the image plane (3D mm per sheet mm), changed by the board's
    # scale tool; not in the JSON: the Scale property is the reference
    data.plane_scale = data.plane_scale_read = float(getattr(obj, "Scale", 1.0) or 1.0)
    if data.underlay is not None and hasattr(obj, model.SheetData.UNDERLAY_FILE):
        data.files[model.SheetData.UNDERLAY_FILE] = getattr(obj, model.SheetData.UNDERLAY_FILE)
    return data


IMAGE_PREFIX = "Image_"


def sync_files(obj, data):
    """Store the picture of every image element in a file property of the
    sheet (App::PropertyFileIncluded: the file is saved inside the .FCStd),
    drop the properties no element uses any more."""
    used = set()
    for e in data.images():
        name = e.file
        used.add(name)
        path = data.files.get(name)
        if not path:
            continue
        if not hasattr(obj, name):
            obj.addProperty("App::PropertyFileIncluded", name, "Croquis images",
                            "Picture of an image element of the sheet")
            obj.setEditorMode(name, 2)
        if getattr(obj, name) != path:
            setattr(obj, name, path)
        data.files[name] = getattr(obj, name)      # the document's own copy
    for name in list(obj.PropertiesList):
        if name.startswith(IMAGE_PREFIX) and name not in used:
            obj.removeProperty(name)
    # the 3D view guide (never drawn in the image plane)
    guide = model.SheetData.UNDERLAY_FILE
    path = data.files.get(guide) if data.underlay is not None else None
    if path:
        if not hasattr(obj, guide):
            obj.addProperty("App::PropertyFileIncluded", guide, "Croquis images",
                            "3D view guide under the strokes (not in the image plane)")
            obj.setEditorMode(guide, 2)
        if getattr(obj, guide) != path:
            setattr(obj, guide, path)
        data.files[guide] = getattr(obj, guide)
    elif hasattr(obj, guide):
        obj.removeProperty(guide)


# ----------------------------------------------------------------------
#  Feature
# ----------------------------------------------------------------------
class SheetFeature(object):
    """Proxy of a sketch sheet."""

    Type = TYPE

    def __init__(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def setup(self, obj):
        grp = "Croquis"
        if not hasattr(obj, "SheetData"):
            obj.addProperty("App::PropertyString", "SheetData", grp,
                            "Strokes, layers and paper of the sheet (JSON)")
        if not hasattr(obj, "Paper"):
            obj.addProperty("App::PropertyEnumeration", "Paper", grp,
                            "Paper under the strokes (transparent: PNG with alpha)")
            obj.Paper = [k for k, _l, _c in model.PAPERS]
            obj.Paper = "transparent"
        if not hasattr(obj, "Resolution"):
            obj.addProperty("App::PropertyInteger", "Resolution", grp,
                            "Resolution of the rendered image, in dots per inch")
            obj.Resolution = 150
        if not hasattr(obj, "SheetWidth"):
            obj.addProperty("App::PropertyLength", "SheetWidth", grp, "Width of the sheet")
        if not hasattr(obj, "SheetHeight"):
            obj.addProperty("App::PropertyLength", "SheetHeight", grp, "Height of the sheet")
        if not hasattr(obj, "ImagePlane"):
            obj.addProperty("App::PropertyLink", "ImagePlane", grp,
                            "Image plane showing the sheet in the 3D view")
        if not hasattr(obj, "Scale"):
            obj.addProperty("App::PropertyFloat", "Scale", grp,
                            "Size in the 3D view of one millimetre of the sheet (1 = true "
                            "size); scaling the image plane by hand updates it")
            obj.Scale = 1.0
        obj.setEditorMode("SheetData", 2)       # hidden: large JSON
        obj.setEditorMode("SheetWidth", 1)      # read-only
        obj.setEditorMode("SheetHeight", 1)

    def onDocumentRestored(self, obj):
        self.setup(obj)

    def onChanged(self, obj, prop):
        if prop == "ShowSurface":
            if "Restore" not in obj.State:
                refresh_surface(obj)
            return
        if prop == "Scale":
            if not _storing and "Restore" not in obj.State and hasattr(obj, "ImagePlane"):
                if obj.Scale <= 0:
                    obj.Scale = 1.0
                    return
                size_plane(obj)
            return
        # Paper / resolution edited in the property view: re-render
        if prop not in ("Paper", "Resolution"):
            return
        if _storing or "Restore" in obj.State or not hasattr(obj, "ImagePlane"):
            return
        if prop == "Resolution" and obj.Resolution < 10:
            obj.Resolution = 10
            return
        if App.GuiUp and obj.ImagePlane is not None and obj.SheetData:
            try:
                update_image(obj, sheet_data(obj))
            except Exception as exc:
                App.Console.PrintError("Croquis: image not updated (%s)\n" % exc)

    def execute(self, obj):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


class ViewProviderSheet(object):
    """Tree entry of a sheet: image plane as child, double-click to draw."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object
        try:
            from pivy import coin
            self.scene = coin.SoSeparator()     # filled for curved sheets
            vobj.addDisplayMode(self.scene, "Default")
        except Exception:
            self.scene = None
        # opened file: the image plane's picture is restored after this
        if "Restore" in vobj.Object.State or getattr(vobj.Object, "Support", ""):
            refresh_later(vobj.Object)

    def updateData(self, obj, prop):
        # undo / redo of a drawing: the picture of the surface follows
        if prop in ("SheetData", "Support") and not _storing \
                and getattr(obj, "Support", ""):
            refresh_later(obj)

    def getDisplayModes(self, vobj):
        return ["Default"]

    def getDefaultDisplayMode(self):
        return "Default"

    def getIcon(self):
        return icon("Croquis.svg")

    def claimChildren(self):
        obj = getattr(self, "Object", None)
        plane = getattr(obj, "ImagePlane", None) if obj is not None else None
        return [plane] if plane is not None else []

    def doubleClicked(self, vobj):
        open_board(vobj.Object)
        return True

    def setupContextMenu(self, vobj, menu):
        from .qt import QtGui
        action = menu.addAction(QtGui.QIcon(icon("EditSheet.svg")), tr("Edit sketch sheet"))
        action.triggered.connect(lambda: open_board(vobj.Object))
        if is_curved(vobj.Object):
            action = menu.addAction(tr("Show the surface when not drawing"))
            action.setCheckable(True)
            action.setChecked(surface_visible(vobj.Object))
            action.triggered.connect(lambda _c=False: toggle_surface(vobj.Object))

    def onDelete(self, vobj, subelements):
        close_board(vobj.Object, save=False)
        return True

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


# ----------------------------------------------------------------------
#  Creation and image
# ----------------------------------------------------------------------
def create_sheet(doc, fmt="A4L", dpi=150, paper="transparent", plane="XZ",
                 label=None, size=None):
    """New sheet and its image plane (inside the caller's transaction).
    size: (width, height) in mm instead of a format."""
    import Image  # noqa: F401  (registers Image::ImagePlane)
    w, h = size if size is not None else model.format_size(fmt)
    data = model.SheetData(w, h, dpi, paper)

    obj = doc.addObject("App::FeaturePython", "Croquis")
    SheetFeature(obj)
    if App.GuiUp:
        ViewProviderSheet(obj.ViewObject)
    if label:
        obj.Label = label
    obj.SheetWidth = w
    obj.SheetHeight = h
    obj.Resolution = int(dpi)
    obj.Paper = paper
    obj.SheetData = data.to_json()

    img = doc.addObject("Image::ImagePlane", obj.Name + "_Image")
    img.Label = obj.Label + " " + tr("(image)")
    img.Placement = App.Placement(App.Vector(0, 0, 0), plane_rotation(plane))
    img.XSize, img.YSize = w, h
    obj.ImagePlane = img
    container(doc).addObject(obj)
    update_image(obj, data)
    return obj


def create_curved_sheet(doc, support, dpi=150, paper="transparent", label=None):
    """New sheet lying on a support.CurvedSupport (inside the caller's
    transaction). Its flat image plane, tangent to the surface where the
    curves cross, holds the render, hidden."""
    from . import face
    obj = create_sheet(doc, "custom", dpi, paper, "XY", label,
                       size=(support.width, support.height))
    u, v = support.cross_uv
    n = support.normal_at(u * support.width, (1.0 - v) * support.height)
    x, y, n = face._axes(App.Vector(*[float(c) for c in n]), None)
    obj.ImagePlane.Placement = App.Placement(App.Vector(*[float(c) for c in support.crossing]),
                                             App.Rotation(x, y, n, "ZYX"))
    obj.addProperty("App::PropertyBool", "ShowSurface", "Croquis",
                    "Show the surface (tint and grid) under the drawing in the 3D view; "
                    "always shown while drawing in the 3D view")
    obj.ShowSurface = True
    obj.Scale = support.scale
    obj.ImagePlane.Visibility = False
    obj.addProperty("App::PropertyString", "Support", "Croquis",
                    "Curves of the surface the sheet lies on (JSON)")
    obj.setEditorMode("Support", 2)
    obj.Support = support.to_json()
    obj.setEditorMode("Scale", 1)
    refresh_display(obj)
    return obj


def container(doc):
    """The document's "Croquis" group, holding every sheet (created on
    first use; a plain group, so files still open without the addon)."""
    for o in doc.Objects:
        if o.TypeId == "App::DocumentObjectGroup" and hasattr(o, "CroquisContainer"):
            return o
    grp = doc.addObject("App::DocumentObjectGroup", "Croquis_Sheets")
    grp.Label = "Croquis"
    grp.addProperty("App::PropertyBool", "CroquisContainer", "Croquis",
                    "Group of the Croquis sheets of the document")
    grp.CroquisContainer = True
    grp.setEditorMode("CroquisContainer", 2)
    return grp


# ----------------------------------------------------------------------
#  Notebooks: pages kept off the 3D scene
# ----------------------------------------------------------------------
NOTEBOOK_PROP = "CroquisNotebook"


def is_notebook(obj):
    """A notebook is a plain group (it opens without the addon) holding its
    pages, sheets whose image plane is hidden, in order."""
    return getattr(obj, "TypeId", "") == "App::DocumentObjectGroup" \
        and hasattr(obj, NOTEBOOK_PROP)


def notebook_of(obj):
    """The notebook holding the sheet, or None."""
    for o in getattr(obj, "InList", []):
        if is_notebook(o) and obj in o.Group:
            return o
    return None


def notebook_pages(nb):
    """Pages of a notebook, in order."""
    return [o for o in nb.Group if is_sheet(o)]


def create_notebook(doc, label=None):
    """New empty notebook in the Croquis group (inside the caller's
    transaction)."""
    grp = doc.addObject("App::DocumentObjectGroup", "Croquis_Notebook")
    grp.Label = label or tr("Notebook")
    grp.addProperty("App::PropertyBool", NOTEBOOK_PROP, "Croquis",
                    "Notebook of Croquis pages, in order, kept off the 3D view")
    setattr(grp, NOTEBOOK_PROP, True)
    grp.setEditorMode(NOTEBOOK_PROP, 2)
    container(doc).addObject(grp)
    return grp


def _leave_groups(obj):
    for g in list(getattr(obj, "InList", [])):
        if g.TypeId == "App::DocumentObjectGroup" and obj in g.Group:
            g.removeObject(obj)


def put_in_notebook(obj, nb, index=None):
    """Make the sheet a page of `nb` at `index` (None: last; it may already
    be in it, to reorder) and hide its image plane."""
    _leave_groups(obj)
    pages = notebook_pages(nb)
    others = [o for o in nb.Group if not is_sheet(o)]
    if index is None or index >= len(pages):
        pages.append(obj)
    else:
        pages.insert(max(0, int(index)), obj)
    nb.Group = pages + others
    set_shown(obj, False)


def take_out_of_notebook(obj):
    """Back to a sheet of the 3D scene: in the Croquis group, image plane
    shown."""
    _leave_groups(obj)
    container(obj.Document).addObject(obj)
    set_shown(obj, True)


def is_shown(obj):
    target = display_object(obj)
    return target is not None and bool(target.Visibility)


def set_shown(obj, visible):
    """Show or hide the sheet in the 3D view."""
    target = display_object(obj)
    if target is not None:
        target.Visibility = bool(visible)


def update_image(obj, data):
    """Render the sheet and load the PNG into its image plane (the file is
    copied into the document, so it is saved inside the .FCStd)."""
    img = obj.ImagePlane
    if img is None:
        return
    from .render import compositor
    folder = tempfile.mkdtemp(prefix="croquis_")
    # FreeCAD keeps the first file name in the document and only replaces
    # its content (with a backup for undo), so the name can stay the same
    path = os.path.join(folder, "%s.png" % obj.Name)
    try:
        if not compositor.save_png(data, path):
            raise IOError(tr("Could not write {path}.").format(path=path))
        # detect a manual scaling BEFORE loading the picture: in the GUI the
        # image plane's view provider resizes the plane on a new image
        adopt_manual_scale(obj)
        img.ImageFile = path
        size_plane(obj, data.width, data.height)
        from . import techdraw
        techdraw.refresh_views(obj, path)       # TechDraw pages showing the sheet
        refresh_display(obj)
    finally:
        try:
            os.remove(path)
            os.rmdir(folder)
        except OSError:
            pass


def refresh_display(obj, picture=None):
    """Curved sheet: draw its surface again with `picture` (a QImage; by
    default the render held by its image plane)."""
    if not App.GuiUp or not is_curved(obj):
        return False
    vobj = obj.ViewObject
    root = getattr(getattr(vobj, "Proxy", None), "scene", None)
    if root is None:
        return False
    from . import curved
    from .qt import QtGui
    curved.build_scene(root, support_of(obj), _surface_shown(obj))
    if picture is None and obj.ImagePlane is not None and obj.ImagePlane.ImageFile:
        picture = QtGui.QImage(obj.ImagePlane.ImageFile)
    if picture is not None and not picture.isNull():
        curved.set_picture(root, picture)
    return True


_drawing = set()        # sheets being drawn on in the 3D view (_key)


def surface_visible(obj):
    """Curved sheet: is its surface (tint and grid) shown when nobody draws
    on it? None for a flat sheet."""
    return bool(getattr(obj, "ShowSurface", True)) if is_curved(obj) else None


def _surface_shown(obj):
    return _key(obj) in _drawing or surface_visible(obj)


def refresh_surface(obj):
    """Show or hide the surface of a curved sheet, its picture untouched."""
    root = getattr(getattr(obj.ViewObject, "Proxy", None), "scene", None) \
        if App.GuiUp and is_curved(obj) else None
    if root is None:
        return False
    from . import curved
    return curved.set_surface_shown(root, _surface_shown(obj))


def set_drawing(doc_name, name, drawing):
    """Drawing on a sheet in the 3D view starts or ends: meanwhile its
    surface is shown, whatever `ShowSurface` says. (By name: the sheet may
    be gone when the drawing ends.)"""
    (_drawing.add if drawing else _drawing.discard)((doc_name, name))
    doc = App.listDocuments().get(doc_name)
    obj = doc.getObject(name) if doc is not None else None
    if obj is not None:
        refresh_surface(obj)


def toggle_surface(obj):
    from . import api
    api.set_surface_visible(obj, not surface_visible(obj))


_refresh_queue = set()


def refresh_later(obj):
    """refresh_display() once the current FreeCAD operation is over."""
    from .qt import QtCore
    key = _key(obj)
    if key in _refresh_queue:
        return
    _refresh_queue.add(key)

    def run():
        _refresh_queue.discard(key)
        doc = App.listDocuments().get(key[0])
        target = doc.getObject(key[1]) if doc is not None else None
        if target is not None and is_sheet(target):
            try:
                refresh_display(target)
            except Exception as exc:
                App.Console.PrintWarning("Croquis: curved sheet not drawn (%s)\n" % exc)
    QtCore.QTimer.singleShot(0, run)


BELOW_MAX_PX = 1600       # long side of the pictures of the light table
MODEL_BELOW = 0.7         # the model is fainter than the sketches
_below_cache = {}         # (document, sheet) -> (what was drawn, QImage)


def _drawing_only(obj):
    """The drawing of a sheet without its paper, as it is now (its open
    board first)."""
    from .qt import QtGui
    from .render import compositor
    board = board_of(obj)
    if board is None and model.paper_color(obj.Paper) is None:
        return QtGui.QImage(obj.ImagePlane.ImageFile)
    data = board.sheet if board is not None else sheet_data(obj)
    state = (hash(data.to_json()), data.dpi, tuple(sorted(data.files.items())))
    key = _key(obj)
    if key not in _below_cache or _below_cache[key][0] != state:
        dpi = min(data.dpi, BELOW_MAX_PX * 25.4 / max(data.width, data.height))
        _below_cache[key] = (state, compositor.render_sheet(data, dpi=dpi, paper=False))
    return _below_cache[key][1]


def can_see_below(obj):
    """A flat sheet of the 3D view (not a notebook page)."""
    return obj.ImagePlane is not None and not is_curved(obj) and notebook_of(obj) is None


def sheets_below(obj, front=False):
    """[(support, QImage)] of the sheets shown in the 3D view that lie, at
    least partly, on or behind the plane of a flat sheet (`front`: or
    before it)."""
    from .render import below
    target = support_of(obj)
    out = []
    for o in obj.Document.Objects:
        if o is obj or not is_sheet(o) or o.ImagePlane is None \
                or notebook_of(o) is not None or not is_shown(o):
            continue
        lie = support_of(o)
        if below.under(target, lie, front):
            out.append((lie, _drawing_only(o)))
    return out


def _place_in_view(obj):
    """Placement in space of what holds an object (body, part...); None when
    it, or something holding it, is hidden in the 3D view."""
    place = App.Placement()
    holder = obj
    while holder is not None:
        if holder.ViewObject is None or not holder.ViewObject.Visibility:
            return None
        if holder is not obj:
            place = holder.Placement.multiply(place)
        holder = holder.getParentGeoFeatureGroup()
    return place


def sketch_lines(doc):
    """Polylines in space ([N x 3 points]) of the 2D objects shown in the 3D
    view: Sketcher sketches, Draft drawings."""
    out = []
    for o in doc.Objects:
        if not o.isDerivedFrom("Part::Part2DObject"):
            continue
        try:
            move = _place_in_view(o)
            if move is None:
                continue
            for edge in o.Shape.Edges:
                points = edge.discretize(Deflection=max(1e-4, edge.Length / 500.0))
                out.append([tuple(move.multVec(p)) for p in points])
        except Exception as exc:            # a broken sketch hides no other
            App.Console.PrintLog("Croquis: %s not shown below (%s)\n" % (o.Name, exc))
    return out


def picture_below(obj, data, sketches=True, scene=True, front=False):
    """Light table: what lies under a flat sheet (the other sheets, the
    Sketcher sketches, the model), as a QImage framed on the sheet; None when
    there is nothing. front: what lies before the sheet as well. The board
    shows it see-through. The document is not changed."""
    if not can_see_below(obj) or not (sketches or scene):
        return None
    from .render import below
    w, h = data.pixel_size()
    k = min(1.0, float(BELOW_MAX_PX) / max(w, h))
    w, h = max(1, int(round(w * k))), max(1, int(round(h * k)))
    layers = []
    if scene:
        from . import capture
        try:
            layers.append((capture.capture_below(obj, data, BELOW_MAX_PX, front),
                           MODEL_BELOW))
        except Exception as exc:            # no 3D view: the sketches still show
            App.Console.PrintWarning("Croquis: model below not shown (%s)\n" % exc)
    if sketches:
        lines = sketch_lines(obj.Document)
        if lines:
            layers.append((below.project_lines(support_of(obj), lines, w, h, front), 1.0))
        found = sheets_below(obj, front)
        if found:
            layers.append((below.project(support_of(obj), found, w, h, front), 1.0))
    return below.stack(w, h, layers) if layers else None


PREVIEW_MAX_PX = 2500     # long side of the live 3D preview texture


def preview_image(obj, data, hidden=()):
    """Live 3D: show `data` on the sheet's image plane by replacing its
    texture in the 3D view only. Nothing changes in the document (no undo
    step, no file): the next write() loads the real picture. hidden: id()
    of strokes and elements left out."""
    img = obj.ImagePlane
    if img is None or not App.GuiUp:
        return False
    from pivy import coin

    from .qt import QtGui
    from .render import compositor
    long_px = max(data.width, data.height) / 25.4 * data.dpi
    dpi = data.dpi if long_px <= PREVIEW_MAX_PX else data.dpi * PREVIEW_MAX_PX / long_px
    q = compositor.render_sheet(data, dpi=dpi, hidden=hidden)
    if is_curved(obj):
        from . import curved
        root = getattr(obj.ViewObject.Proxy, "scene", None)
        return root is not None and curved.set_picture(root, q)
    # Coin images start at the bottom row
    q = q.convertToFormat(QtGui.QImage.Format_RGBA8888).mirrored(False, True)
    bits = q.constBits()
    if hasattr(bits, "setsize"):
        bits.setsize(q.sizeInBytes())
    raw = bytes(bits)
    search = coin.SoSearchAction()
    search.setType(coin.SoTexture2.getClassTypeId())
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(img.ViewObject.RootNode)
    paths = search.getPaths()
    for i in range(paths.getLength()):
        paths[i].getTail().image.setValue(coin.SbVec2s(q.width(), q.height()), 4, raw)
    return paths.getLength() > 0


def adopt_manual_scale(obj):
    """The image plane was scaled by hand (XSize no longer matches the
    sheet width x Scale): keep that scale instead of resetting it."""
    img = obj.ImagePlane
    if img is None or not hasattr(obj, "Scale") or obj.SheetWidth.Value <= 0:
        return
    expected = obj.SheetWidth.Value * obj.Scale
    actual = img.XSize.Value
    if actual > 0 and abs(actual - expected) > 1e-6 * max(1.0, expected):
        global _storing
        _storing = True
        try:
            obj.Scale = actual / obj.SheetWidth.Value
        finally:
            _storing = False


def size_plane(obj, width=None, height=None):
    """Image plane size = sheet size x Scale."""
    img = obj.ImagePlane
    if img is None:
        return
    k = getattr(obj, "Scale", 1.0) or 1.0
    img.XSize = (width if width is not None else obj.SheetWidth.Value) * k
    img.YSize = (height if height is not None else obj.SheetHeight.Value) * k


_storing = False


def write(obj, data):
    """Write the strokes, paper and layers of `data` into the sheet object
    and refresh its image (inside the caller's transaction)."""
    global _storing
    _storing = True     # no re-render from onChanged: done once below
    try:
        if obj.Paper != data.paper:
            obj.Paper = data.paper
        if int(obj.Resolution) != int(data.dpi):
            obj.Resolution = int(data.dpi)
    finally:
        _storing = False
    adopt_manual_scale(obj)
    scale = getattr(data, "plane_scale", None)
    if scale is not None and scale != getattr(data, "plane_scale_read", None) and scale > 0 \
            and not is_curved(obj):     # a curved sheet has the size of its curves
        _storing = True
        try:
            obj.Scale = scale           # set on the board (scale tool) or the API
        finally:
            _storing = False
        size_plane(obj)
    if data.tables():                   # tables follow their spreadsheet
        from . import tables
        tables.refresh(data, obj.Document)
    sync_files(obj, data)
    obj.SheetData = data.to_json()
    # the size after the render: update_image compares the plane with the
    # former size to detect a manual scaling
    update_image(obj, data)
    obj.SheetWidth = data.width
    obj.SheetHeight = data.height


def store(obj, data):
    """write() as one FreeCAD undo step."""
    doc = obj.Document
    doc.openTransaction(tr("Edit sketch sheet"))
    try:
        write(obj, data)
    finally:
        doc.commitTransaction()


def plane_of(obj):
    """"XY", "XZ", "YZ" when the image plane lies on one of them, else
    "custom"."""
    img = obj.ImagePlane
    if img is None:
        return "custom"
    rot = img.Placement.Rotation
    for name in PLANES:
        ref = plane_rotation(name)
        if all((rot.multVec(v) - ref.multVec(v)).Length < 1e-6
               for v in (App.Vector(1, 0, 0), App.Vector(0, 1, 0))):
            return name
    return "custom"


# ----------------------------------------------------------------------
#  Drawing board (GUI)
# ----------------------------------------------------------------------
_boards = {}    # (document name, object name) -> QMdiSubWindow
WORKBENCH = "CroquisWorkbench"


def _key(obj):
    return (obj.Document.Name, obj.Name)


def open_board(obj):
    """Open (or bring forward) the drawing board of a sheet in a tab of
    FreeCAD's main window."""
    import FreeCADGui as Gui

    from .canvas.view import SheetBoard
    from .qt import QtCore, QtGui, QtWidgets

    # The board belongs to the Croquis workbench: leaving the workbench
    # closes it (init_gui.CroquisWorkbench.Deactivated)
    if Gui.activeWorkbench().name() != WORKBENCH:
        Gui.activateWorkbench(WORKBENCH)

    key = _key(obj)
    sub = _boards.get(key)
    if sub is not None:
        try:
            sub.mdiArea().setActiveSubWindow(sub)
            sub.widget().show_panel()       # editing again brings the panel back
            sub.widget().canvas.setFocus()
            return sub.widget()
        except RuntimeError:        # deleted on the C++ side
            _boards.pop(key, None)

    mdi = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    if mdi is None:
        raise RuntimeError("main window has no MDI area")

    doc_name, obj_name = key

    def apply(board):
        doc = App.getDocument(doc_name) if doc_name in App.listDocuments() else None
        target = doc.getObject(obj_name) if doc is not None else None
        if target is None:
            App.Console.PrintWarning(
                tr("Croquis: the sheet no longer exists, strokes not saved.") + "\n")
            return
        store(target, board.sheet)

    export_dir = os.path.dirname(obj.Document.FileName) if obj.Document.FileName \
        else os.path.expanduser("~")
    def preview(board):
        doc = App.getDocument(doc_name) if doc_name in App.listDocuments() else None
        target = doc.getObject(obj_name) if doc is not None else None
        if target is not None:
            preview_image(target, board.sheet)

    def see_below(board):
        doc = App.listDocuments().get(doc_name)
        target = doc.getObject(obj_name) if doc is not None else None
        if target is None:
            return None
        guide = board.sheet.underlay is not None \
            and board.sheet.layers["underlay"]["visible"]       # the model is there already
        return picture_below(target, board.sheet, bool(prefs.get("SeeSketches")),
                             bool(prefs.get("SeeModel")) and not guide,
                             bool(prefs.get("SeeFront")))

    from . import prefs
    _watch_saves()
    data = sheet_data(obj)
    if data.tables():                   # current spreadsheet values on the board
        from . import tables
        tables.refresh(data, obj.Document)
    board = SheetBoard(data, "%s - Croquis" % obj.Label, on_apply=apply,
                       export_path=os.path.join(export_dir, obj.Label + ".png"),
                       on_preview=preview if prefs.get("LiveUpdate") else None,
                       on_below=see_below if can_see_below(obj) else None)
    board.canvas.doc_name = doc_name
    board.sheet_name = obj_name
    sub = mdi.addSubWindow(board)
    sub.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
    sub.setWindowIcon(QtGui.QIcon(icon("Croquis.svg")))
    sub.destroyed.connect(lambda *_a: (_boards.pop(key, None), _below_cache.clear()))
    sub.aboutToActivate.connect(board.see_below_later)      # other sheets may have changed
    _boards[key] = sub
    sub.showMaximized()
    mdi.setActiveSubWindow(sub)
    board.canvas.setFocus()
    return board


class _SaveObserver(object):
    """Saving a document first writes its open boards into it: what the 3D
    view shows (live preview) is what goes into the file. A plain save
    writes them before; a Save As cannot (FreeCAD moves the document's
    files meanwhile): they are written right after and saved again."""

    def __init__(self):
        self.pending = set()

    @staticmethod
    def _modified_boards(doc_name):
        out = []
        for (name, _obj), sub in list(_boards.items()):
            try:
                if name == doc_name and sub.widget().is_modified():
                    out.append(sub.widget())
            except RuntimeError:
                pass
        return out

    def _apply(self, boards):
        for board in boards:
            try:
                board.apply()
            except Exception as exc:
                App.Console.PrintError("Croquis: sheet not saved (%s)\n" % exc)

    @staticmethod
    def _files_writable(doc, board):
        obj = doc.getObject(board.sheet_name)
        img = getattr(obj, "ImagePlane", None) if obj is not None else None
        path = getattr(img, "ImageFile", "") if img is not None else ""
        return not path or os.path.isdir(os.path.dirname(path))

    def slotStartSaveDocument(self, doc, filename):
        boards = self._modified_boards(doc.Name)
        if not boards:
            return
        # during a Save As the folder of the included files is being moved:
        # writing a picture would fail
        if all(self._files_writable(doc, b) for b in boards):
            self._apply(boards)
        else:
            self.pending.add(doc.Name)

    def slotFinishSaveDocument(self, doc, filename):
        if doc.Name not in self.pending:
            return
        self.pending.discard(doc.Name)
        name = doc.Name

        def later():
            if name not in App.listDocuments():
                return
            boards = self._modified_boards(name)
            if boards:
                self._apply(boards)
                App.getDocument(name).save()
        from .qt import QtCore
        QtCore.QTimer.singleShot(0, later)


_save_observer = None


def _watch_saves():
    global _save_observer
    if _save_observer is None:
        _save_observer = _SaveObserver()
        App.addDocumentObserver(_save_observer)


def active_board():
    """The board in the active MDI tab, or None."""
    import FreeCADGui as Gui

    from .qt import QtWidgets
    mdi = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    sub = mdi.activeSubWindow() if mdi is not None else None
    for s in _boards.values():
        if s is sub:
            return s.widget()
    return None


def show_panels():
    """'Show the Croquis panel': the side panel of the active board (or of
    every open board)."""
    board = active_board()
    boards = [board] if board is not None else \
        [s.widget() for s in list(_boards.values())]
    for b in boards:
        try:
            b.show_panel()
        except RuntimeError:
            pass
    return len(boards)


def board_of(obj):
    """The open board of a sheet, or None."""
    sub = _boards.get(_key(obj))
    try:
        return sub.widget() if sub is not None else None
    except RuntimeError:
        return None


def resize_from_board(doc, name, margins):
    """'Sheet size…' of a board: write and close the board, resize the
    sheet (api.resize_sheet), open the board again."""
    from . import api
    obj = doc.getObject(name) if doc is not None else None
    if obj is None:
        return None
    close_board(obj, save=True)
    try:
        api.resize_sheet(obj, doc=doc, **margins)
    finally:
        board = open_board(obj)
    return board


def close_board(obj, save=True):
    """Close the board of a sheet if it is open (without saving when the
    sheet is being deleted)."""
    _close(_key(obj), save)


def close_all_boards():
    """Close every board, saving the strokes, and come back to the 3D view:
    outside the Croquis workbench a sheet is just its image plane."""
    docs = set()
    for key in list(_boards):
        docs.add(key[0])
        _close(key, True)
    import FreeCADGui as Gui
    for name in docs:
        try:
            Gui.getDocument(name).activateView("Gui::View3DInventor")
        except Exception:
            pass


def _close(key, save):
    sub = _boards.pop(key, None)
    if sub is None:
        return
    try:
        if not save:
            sub.widget().on_apply = None
            sub.widget().mark_saved()
        sub.close()
    except RuntimeError:
        pass
