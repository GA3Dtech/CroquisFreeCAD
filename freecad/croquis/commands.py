# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - GUI commands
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
commands.py (Croquis) - FreeCAD commands. Thin wrappers: the work is done
in sheet.py (document objects) and canvas/ (drawing board).
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import icon
from .i18n import tr


class _Command(object):
    """Generic command: calls `action`, reports errors in the report view
    instead of letting them escape into FreeCAD."""

    def __init__(self, action, icon_file, menu_text, tooltip,
                 needs_document=True, needs=None, accel=None, in_space=False):
        self._action = action
        self._icon = icon_file
        self._menu_text = menu_text
        self._tooltip = tooltip
        self._needs_document = needs_document
        self._needs = needs
        self._accel = accel
        self._in_space = in_space

    def GetResources(self):
        # (no extension: an icon of FreeCAD)
        res = {"Pixmap": icon(self._icon) if "." in self._icon else self._icon,
               "MenuText": self._menu_text,
               "ToolTip": self._tooltip}
        if self._accel:
            res["Accel"] = self._accel
        return res

    def Activated(self):
        try:
            self._action()
        except Exception as exc:  # surface the error, never crash FreeCAD
            import traceback
            App.Console.PrintError("Croquis: %s\n%s\n" % (exc, traceback.format_exc()))

    def IsActive(self):
        if self._needs_document and App.ActiveDocument is None:
            return False
        if self._in_space and not _space_enabled():
            return False
        if self._needs is not None:
            try:
                return bool(self._needs())
            except Exception:
                return False
        return True


# ----------------------------------------------------------------------
#  Selection helpers
# ----------------------------------------------------------------------
def selected_sheets():
    """Sheets in the selection; an image plane counts for its sheet."""
    from . import sheet
    out = []
    for obj in Gui.Selection.getSelection():
        if sheet.is_sheet(obj):
            target = obj
        else:
            target = next((o for o in obj.InList if sheet.is_sheet(o)), None)
        if target is not None and target not in out:
            out.append(target)
    return out


def _one_sheet():
    return len(selected_sheets()) == 1


def selected_notebook():
    """Notebook in the selection, or the notebook of a selected page."""
    from . import sheet
    for obj in Gui.Selection.getSelection():
        if sheet.is_notebook(obj):
            return obj
    for obj in selected_sheets():
        nb = sheet.notebook_of(obj)
        if nb is not None:
            return nb
    return None


def selected_sheets_and_pages():
    """Selected sheets, a selected notebook counting for its pages."""
    from . import sheet
    out = list(selected_sheets())
    for obj in Gui.Selection.getSelection():
        if sheet.is_notebook(obj):
            out += [p for p in sheet.notebook_pages(obj) if p not in out]
    return out


def _notebook_for_new_page(doc):
    """The selected notebook, else the document's first one, else a new one."""
    from . import api, sheet
    nb = selected_notebook()
    if nb is None:
        nb = next((o for o in doc.Objects if sheet.is_notebook(o)), None)
    if nb is None:
        nb = doc.getObject(api.create_notebook(doc)["name"])
    return nb


# ----------------------------------------------------------------------
#  New sheet
# ----------------------------------------------------------------------
def new_sheet():
    """The New sheet panel (generic panel model, QML or widgets)."""
    from . import panels, qml_host, sheet
    doc = App.ActiveDocument
    m = panels.new_sheet_model(doc)
    if not qml_host.run_dialog(m) or m.created is None:
        return
    obj = doc.getObject(m.created["name"])
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(obj)
    sheet.open_board(obj)


def insert_image():
    """Picture file on the selected sheet (its open board when there is one)."""
    import os

    from . import api, sheet
    from .canvas.view import image_filter
    from .qt import QtWidgets
    obj = selected_sheets()[0]
    board = sheet.board_of(obj)
    if board is not None:
        board.insert_image()
        return
    folder = os.path.dirname(obj.Document.FileName) if obj.Document.FileName \
        else os.path.expanduser("~")
    path, _flt = QtWidgets.QFileDialog.getOpenFileName(
        Gui.getMainWindow(), tr("Insert image"), folder, image_filter())
    if path:
        api.add_image(obj, path)


def insert_table():
    """Cells of a spreadsheet on the selected sheet (its open board when
    there is one)."""
    from . import panels, qml_host, sheet
    from .qt import QtWidgets
    obj = selected_sheets()[0]
    board = sheet.board_of(obj)
    if board is not None:
        board.insert_table()
        return
    m = panels.table_model(obj.Document, sheet_obj=obj)
    if not m.sheets:
        QtWidgets.QMessageBox.information(
            Gui.getMainWindow(), "Croquis",
            tr("The document has no spreadsheet. Create one with the Spreadsheet workbench "
               "first."))
        return
    qml_host.run_dialog(m)


def new_sheet_from_clipboard():
    """New sheet shaped like the picture of the clipboard, picture on it,
    board open."""
    from . import api, images, prefs, sheet
    from .qt import QtWidgets
    img, paths = images.from_mime(QtWidgets.QApplication.clipboard().mimeData())
    nb = selected_notebook()
    tmp = None
    if paths:
        path = paths[0]
    elif img is not None:
        path = tmp = images.save_temp(img, "croquis_clipboard")
    else:
        QtWidgets.QMessageBox.information(
            Gui.getMainWindow(), "Croquis",
            tr("The clipboard holds no picture. Copy a screenshot or an image first."))
        return
    try:
        res = api.new_sheet_from_image(App.ActiveDocument, path, plane=prefs.get("SheetPlane"),
                                       dpi=prefs.get("SheetDpi"), label=tr("Sketch"))
    finally:
        if tmp:
            import os
            os.remove(tmp)
    obj = App.ActiveDocument.getObject(res["sheet"]["name"])
    if nb is not None:                   # a notebook selected: the sheet is a new page
        api.move_to_notebook(obj, nb)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(obj)
    sheet.open_board(obj)


# ----------------------------------------------------------------------
#  Notebook
# ----------------------------------------------------------------------
def new_notebook_page():
    """New page (A4 portrait, white) in the selected notebook, else in the
    document's first one, else in a new notebook; board open."""
    from . import api, prefs, sheet
    doc = App.ActiveDocument
    nb = _notebook_for_new_page(doc)
    res = api.add_notebook_page(nb, dpi=int(prefs.get("SheetDpi")))
    obj = doc.getObject(res["name"])
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(obj)
    sheet.open_board(obj)


def _sheets_off_notebook():
    from . import sheet
    return [o for o in selected_sheets() if sheet.notebook_of(o) is None]


def _pages():
    from . import sheet
    return [o for o in selected_sheets() if sheet.notebook_of(o) is not None]


def move_to_notebook():
    """Selected sheets become pages of the notebook (the first one of the
    document, else a new one): off the 3D view."""
    from . import api, sheet
    objs = _sheets_off_notebook()
    doc = objs[0].Document
    nb = next((o for o in doc.Objects if sheet.is_notebook(o)), None)
    if nb is None:
        nb = doc.getObject(api.create_notebook(doc)["name"])
    for obj in objs:
        api.move_to_notebook(obj, nb)


def show_in_3d():
    """Selected pages leave their notebook: sheets of the 3D view again."""
    from . import api
    for obj in _pages():
        api.remove_from_notebook(obj)


# ----------------------------------------------------------------------
#  Screen capture
# ----------------------------------------------------------------------
def deliver_capture(img, board=None, doc=None, notebook=None):
    """A captured picture: on the board when one was active, else on a new
    notebook page (the given notebook, else the first, else a new one),
    at its size on screen (96 pixels per inch, at most the sheet / A4).
    Returns the image element (board) or the page object."""
    import os

    from . import api, images, prefs, sheet
    ratio = img.devicePixelRatio() or 1.0
    w_px, h_px = img.width() / ratio, img.height() / ratio
    if board is not None:
        c = board.canvas
        w_mm = w_px / api.SCREEN_PX_PER_MM
        h_mm = h_px / api.SCREEN_PX_PER_MM
        fits = w_mm <= 0.9 * c.sheet.width and h_mm <= 0.9 * c.sheet.height
        return c.add_picture(img, width_mm=w_mm if fits else None)
    doc = doc or App.ActiveDocument
    nb = notebook
    if nb is None:
        nb = next((o for o in doc.Objects if sheet.is_notebook(o)), None)
    if nb is None:
        nb = doc.getObject(api.create_notebook(doc)["name"])
    path = images.save_temp(img, "croquis_screen")
    try:
        long_mm = min(297.0, max(50.0, max(w_px, h_px) / api.SCREEN_PX_PER_MM))
        res = api.add_notebook_page_from_image(nb, path, dpi=int(prefs.get("SheetDpi")),
                                               long_side_mm=long_mm,
                                               label=tr("Screen capture"))
    finally:
        os.remove(path)
    obj = doc.getObject(res["sheet"]["name"])
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(obj)
    sheet.open_board(obj)
    return obj


def screen_capture():
    """Freeze the screen, drag a rectangle: the picture goes to the open
    board, else to a new notebook page."""
    from . import prefs, screen, sheet
    board = sheet.active_board()
    if board is None and _one_sheet():          # the open board of the selected sheet
        board = sheet.board_of(selected_sheets()[0])
    doc = App.ActiveDocument
    nb = selected_notebook()

    def done(img, whole):
        if img is None or img.isNull():
            return
        if not whole:
            App.Console.PrintWarning(tr("Croquis: the system refused a capture of the "
                                        "whole screen; only FreeCAD's window was "
                                        "captured.") + "\n")
        try:
            deliver_capture(img, board, doc, nb)
        except Exception as exc:
            import traceback
            App.Console.PrintError("Croquis: %s\n%s\n" % (exc, traceback.format_exc()))
    screen.pick_region(done, hide_freecad=bool(prefs.get("ScreenCaptureHideFreeCAD")),
                       hint=tr("Drag over the area to capture. Esc or right click: cancel."))


# ----------------------------------------------------------------------
#  TechDraw
# ----------------------------------------------------------------------
def _selected_page():
    from . import techdraw
    return next((o for o in Gui.Selection.getSelection() if techdraw.is_page(o)), None)


def send_to_techdraw():
    """Selected sheet on the selected TechDraw page, else on a new page,
    fitted on it; kept up to date when the sheet changes."""
    from . import api, sheet
    obj = selected_sheets()[0]
    board = sheet.board_of(obj)
    if board is not None:
        sheet.close_board(obj)                  # its strokes written first
    page = _selected_page()
    res = api.send_to_techdraw(obj, page=page)
    doc = obj.Document
    target = doc.getObject(res["page"])
    App.Console.PrintMessage(tr("Croquis: {sheet} sent to the TechDraw page {page}").format(
        sheet=obj.Label, page=target.Label) + "\n")
    show_page(target)


def show_page(page):
    """Open the TechDraw page in its tab (the TechDraw GUI module draws it)."""
    try:
        import TechDrawGui  # noqa: F401  (view providers of the pages)
        vobj = page.ViewObject
        if not vobj.doubleClicked():           # as a double-click in the tree
            vobj.show()
    except Exception as exc:
        App.Console.PrintWarning("Croquis: TechDraw page not shown (%s)\n" % exc)


def _techdraw_ready():
    from . import techdraw
    return _one_sheet() and techdraw.available()


def capture_3d_view():
    """With a board open: put a capture of the 3D view on it. Otherwise:
    the New sheet dialog with the capture as background (same defaults:
    size of the view, camera plane, scale)."""
    from . import panels, qml_host, sheet
    doc = App.ActiveDocument
    board = sheet.active_board()
    if board is None:
        m = panels.NewSheetModel(doc, background="picture")
        if not qml_host.run_dialog(m) or m.created is None:
            return
        obj = doc.getObject(m.created["name"])
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(obj)
        sheet.open_board(obj)
        return
    m = panels.capture_model(doc, board)
    if not qml_host.run_dialog(m) or not m.result or "sheet" not in m.result:
        return
    obj = doc.getObject(m.result["sheet"]["name"])
    sheet.open_board(obj)


# ----------------------------------------------------------------------
#  Sketch on a face
# ----------------------------------------------------------------------
def _picked_faces():
    """(object, full sub-name, picked point or None) of the faces in the
    selection, through containers (top-level objects)."""
    out = []
    for sel in Gui.Selection.getSelectionEx("", 0):
        pts = list(getattr(sel, "PickedPoints", []) or [])
        for i, sub in enumerate(sel.SubElementNames):
            if sub.split(".")[-1].startswith("Face"):
                pt = pts[i] if i < len(pts) else None
                out.append((sel.Object, sub, pt))
    return out


def _camera_up(doc):
    try:
        view = Gui.getDocument(doc.Name).ActiveView
        return view.getCameraOrientation().multVec(App.Vector(0, 1, 0))
    except Exception:
        return None


def sheet_on_face_of(obj, sub, point=None):
    """New sheet on a face (api.create_sheet_on_face), board open."""
    from . import api, prefs, sheet
    doc = obj.Document
    up = _camera_up(doc)
    res = api.create_sheet_on_face(
        obj, sub, point=None if point is None else [point.x, point.y, point.z],
        up=None if up is None else [up.x, up.y, up.z], dpi=int(prefs.get("SheetDpi")), doc=doc)
    target = doc.getObject(res["name"])
    style = prefs.get("FaceGuide")
    if style and style != "none":        # the face under the strokes, to trace over it
        try:
            api.capture_underlay(target, style=style)
        except Exception as exc:
            App.Console.PrintWarning("Croquis: 3D guide not captured (%s)\n" % exc)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(target)
    return sheet.open_board(target)


class _FacePicker(object):
    """Waits for a click on a face of the 3D view, then lays a sheet on it.
    Running the command again cancels."""

    def __init__(self):
        self.active = False

    def start(self):
        Gui.Selection.clearSelection()
        Gui.Selection.addObserver(self)
        self.active = True
        _status(tr("Croquis: click a face to sketch on it (the command again cancels)"))

    def stop(self, message=""):
        if self.active:
            Gui.Selection.removeObserver(self)
            self.active = False
        _status(message)

    def addSelection(self, doc, obj, sub, pnt):
        if sub and sub.split(".")[-1].startswith("Face"):
            from .qt import QtCore
            QtCore.QTimer.singleShot(0, self.take)     # not inside the observer call

    def take(self):
        faces = _picked_faces()
        if not self.active or not faces:
            return
        self.stop()
        try:
            sheet_on_face_of(*faces[0])
        except Exception as exc:
            App.Console.PrintError("Croquis: %s\n" % exc)


_picker = _FacePicker()


def _status(text):
    try:
        Gui.getMainWindow().statusBar().showMessage(text, 0 if text else 1)
    except Exception:
        pass


def sheet_on_face():
    """A face selected: sheet on it at once. Otherwise wait for a click on
    a face (again: cancel)."""
    if _picker.active:
        _picker.stop()
        return
    faces = _picked_faces()
    if faces:
        sheet_on_face_of(*faces[0])
    else:
        _picker.start()


# ----------------------------------------------------------------------
#  Sheet from a line, curved sheet, drawing in the 3D view
# ----------------------------------------------------------------------
_line_picker = [None]
_grid_picker = [None]


def stop_picking():
    """End whatever waits for a click or a line in the 3D view."""
    for holder in (_line_picker, _grid_picker):
        if holder[0] is not None:
            holder[0].stop()
    from . import view3d
    if view3d.picking() is not None:
        view3d.picking().stop()
    view3d.end_move()
    _picker.stop()


def _picked_cylinder():
    """(point, axis, radius) of a round face in the selection, or None."""
    import Part

    from . import face
    for obj, name, _pt in _picked_faces():
        try:
            surf = face.face_shape(obj, name).Surface
        except face.FaceError:
            continue
        if isinstance(surf, Part.Cylinder):
            return tuple(surf.Center), tuple(surf.Axis), float(surf.Radius)
    return None


def sheet_on_grid():
    """A 3D grid shows around the model until one of its planes or
    cylinders is clicked: the sheet is laid there and drawn on in the 3D
    view. Again: cancel (back to the sheet drawn on until now)."""
    from . import view3d
    if _grid_picker[0] is not None:
        _grid_picker[0].cancel()
        return
    stop_picking()
    doc = App.ActiveDocument
    mode, tools, back = view3d.current(), None, None
    if mode is not None:
        if mode.doc_name == doc.Name:
            tools, back = mode.canvas, mode.obj_name
        mode.stop()
    face = _picked_cylinder()

    def closed():
        _grid_picker[0] = None

    def cancelled():
        obj = doc.getObject(back) if back is not None else None
        if obj is not None:
            view3d.draw(obj)

    view = view3d.capture.view_3d(doc)
    view3d.show_view(view)
    if view3d.model_box(doc) is None:           # empty document: frame the grid
        view3d.frame_grid(view)
    _grid_picker[0] = view3d.GridPicker(
        doc, lambda choice, eye: sheet_on_choice(doc, choice, eye, tools), closed, face,
        cancelled)
    view.graphicsView().setFocus()


EDGE_ON = 0.2           # a plane tilted more than about 80° cannot be drawn on


def sheet_on_choice(doc, choice, eye, tools=None):
    """New sheet on a surface of the 3D grid (grid.Choice), drawn on in the
    3D view, which stays as it is unless the plane is seen from its edge.
    tools: canvas whose tool and colour go on."""
    from . import api, prefs, view3d
    dpi = int(prefs.get("SheetDpi"))

    def floats(v):
        return [float(c) for c in v]
    if not choice.curved:
        centre, normal, up, w, h = choice.frame(eye)
        res = api.create_sheet_on_plane(floats(centre), floats(normal), floats(up), w, h,
                                        dpi=dpi, doc=doc)
        look = view3d.capture.view_3d(doc).getViewDirection()
        if abs(look.dot(App.Vector(*floats(normal)))) < EDGE_ON:
            view3d.face_sheet(doc.getObject(res["name"]))
    else:
        g = choice.grid
        res = api.create_sheet_on_cylinder(
            floats(g.centre), floats(g.axis), choice.value, g.heights[-1] - g.heights[0],
            toward=[float(a - b) for a, b in zip(eye, g.centre)], dpi=dpi, doc=doc)
    Gui.Selection.clearSelection()
    return view3d.draw(doc.getObject(res["name"]), tools)


def sheet_from_line():
    """Drag a line in the 3D view: a sheet stands on it, perpendicular to
    the screen; the view turns to it and the board opens. Again: cancel."""
    from . import view3d
    if _line_picker[0] is not None:
        _line_picker[0].stop()
        return
    doc = App.ActiveDocument

    def closed():
        _line_picker[0] = None

    stop_picking()
    view3d.show_view(view3d.capture.view_3d(doc))
    _line_picker[0] = view3d.LinePicker(
        doc, lambda p, q, d: sheet_on_line(doc, p, q, d), closed)


def sheet_on_line(doc, start, end, direction):
    from . import api, prefs
    res = api.create_sheet_from_line(list(start), list(end), list(direction),
                                     dpi=int(prefs.get("SheetDpi")), doc=doc)
    return _open_in_space(doc.getObject(res["name"]))


def _open_in_space(obj):
    """A flat sheet just placed: 3D guide of the preferences, view turned to
    it, board open."""
    from . import api, prefs, sheet, view3d
    background = prefs.get("SheetBackground")
    if background.startswith("guide_"):         # the model under the strokes
        try:
            api.capture_underlay(obj, style=background[6:])
        except Exception as exc:
            App.Console.PrintWarning("Croquis: 3D guide not captured (%s)\n" % exc)
    view3d.face_sheet(obj)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(obj)
    return sheet.open_board(obj)


def selected_curves():
    """Curves in the selection, in order: edges of the model, objects made
    of one curve, sheets (their last stroke)."""
    from . import sheet
    out = []
    for sel in Gui.Selection.getSelectionEx("", 0):
        # one entry per top-level object: things picked in the same group
        # are its sub-names
        for sub in list(sel.SubElementNames) or [""]:
            if sub.split(".")[-1].startswith("Edge"):
                out.append({"object": sel.Object, "sub": sub})
                continue
            target = sel.Object
            if sub:
                target = sel.Object.getSubObject(sub, retType=1) or target
            owner = target if sheet.is_sheet(target) else \
                next((o for o in target.InList if sheet.is_sheet(o)), None)
            if owner is not None:
                out.append({"sheet": owner})
            elif getattr(target, "Shape", None) is not None and target.Shape.Edges \
                    and not target.Shape.Faces:
                out.append({"object": target})
    return out


def curved_sheet():
    """Two crossing curves selected: one slides along the other. One: it is
    extruded across its plane."""
    from . import api, prefs, sheet, view3d
    from .qt import QtWidgets
    doc = App.ActiveDocument
    curves = selected_curves()
    if len(curves) not in (1, 2):
        QtWidgets.QMessageBox.information(
            Gui.getMainWindow(), "Croquis",
            tr("Select one or two curves first: edges of the model, or sheets (their last "
               "stroke is used). Two crossing curves: one slides along the other. One "
               "curve: it is extruded on both sides."))
        return
    for ref in curves:                          # strokes still on an open board
        board = sheet.board_of(ref["sheet"]) if "sheet" in ref else None
        if board is not None:
            board.apply()
    direction = None
    if len(curves) == 1:
        # a straight or 3D curve has no plane: extruded towards the viewer
        d = view3d.capture.view_3d(doc).getViewDirection()
        direction = [d.x, d.y, d.z]
        try:
            res = api.create_curved_sheet(curves[0], dpi=int(prefs.get("SheetDpi")), doc=doc)
        except ValueError as exc:
            if "needs a direction" not in str(exc):
                raise
            res = api.create_curved_sheet(curves[0], direction=direction,
                                          dpi=int(prefs.get("SheetDpi")), doc=doc)
    else:
        res = api.create_curved_sheet(curves[0], curves[1], dpi=int(prefs.get("SheetDpi")),
                                      doc=doc)
    obj = doc.getObject(res["name"])
    Gui.Selection.clearSelection()
    return view3d.draw(obj)


def draw_in_3d():
    """Draw in the 3D view on the selected sheet, the one of the active
    board or the only one; else on the one clicked. Again: finish."""
    from . import view3d
    if view3d.current() is not None:
        view3d.current().stop()
        return
    if view3d.picking() is not None:
        view3d.picking().stop()
        return
    stop_picking()
    obj = _drawable_sheet()
    Gui.Selection.clearSelection()
    if obj is not None:
        view3d.draw(obj)
    else:
        view3d.pick_sheet(App.ActiveDocument)


def _drawable_sheet():
    from . import sheet
    objs = selected_sheets()
    if len(objs) == 1:
        return objs[0]
    board = sheet.active_board()
    if board is not None:
        return board.canvas.document().getObject(board.sheet_name)
    from . import view3d
    shown = view3d.drawable_sheets(App.ActiveDocument)
    return shown[0] if len(shown) == 1 else None


def _can_draw_in_3d():
    from . import view3d
    return view3d.current() is not None or bool(selected_sheets()) \
        or bool(view3d.drawable_sheets(App.ActiveDocument)) or _drawable_sheet() is not None


def _movable():
    """What *Move or rotate* takes: "sheet" (see _sheet_to_move), "other" (an
    object of the model, FreeCAD's own command), "pick", or None."""
    from . import view3d
    if Gui.Control.activeDialog():
        return None
    if len(selected_sheets()) == 1:
        return "sheet"
    if Gui.Selection.getSelection():
        return "other" if Gui.isCommandActive("Std_TransformManip") else None
    if _sheet_to_move() is not None:
        return "sheet"
    return "pick" if view3d.drawable_sheets(App.ActiveDocument) else None


def _sheet_to_move():
    """The selected sheet, else the one drawn on in the 3D view, else the one
    of the active board or the only one."""
    from . import view3d
    mode = view3d.current()
    if mode is not None and not selected_sheets():
        return mode.obj()
    return _drawable_sheet()


def _can_move():
    from . import view3d
    return view3d.moving() is not None or _movable() is not None


def move_selection():
    """FreeCAD's Transform tool on the selection; a sheet moves by its image
    plane, without looking for it in the tree. Nothing selected: the sheet
    drawn on, else the one clicked. Again: finish."""
    from . import view3d
    if view3d.moving() is not None:
        view3d.moving().finish()
        return
    if view3d.picking() is not None:
        view3d.picking().stop()
        return
    kind, doc = _movable(), App.ActiveDocument
    if kind == "sheet":
        move_sheet(_sheet_to_move())
    elif kind == "pick":
        stop_picking()
        view3d.pick_sheet(doc, done=move_sheet, prompt=tr("Click the sheet to move"))
    elif kind == "other" and not view3d.move(doc):
        _cannot(tr("this object cannot be moved"))


def move_sheet(obj):
    from . import sheet, view3d
    if sheet.is_curved(obj):
        _cannot(tr("a curved sheet stays on its curves: it cannot be moved"))
    elif sheet.notebook_of(obj) is not None:
        _cannot(tr("a notebook page is not in the 3D view: it cannot be moved"))
    else:
        view3d.move(obj.Document, obj)


def _cannot(text):
    App.Console.PrintWarning("Croquis: %s\n" % text)
    _status("Croquis: " + text)


def sketch_on_selection():
    """Sketcher sketch: in the plane of the selected Croquis sheet, in the
    active body when there is one; for anything else (face, plane, nothing)
    PartDesign's own command."""
    from . import api
    objs = selected_sheets()
    if len(objs) != 1:
        Gui.runCommand("PartDesign_NewSketch")
        return
    doc = objs[0].Document
    gdoc = Gui.getDocument(doc.Name)
    from . import capture
    body = capture.view_3d(doc).getActiveObject("pdbody")
    if body is not None and body.Document != doc:
        body = None
    res = api.create_sketch_on_sheet(objs[0], body=body)
    Gui.Selection.clearSelection()
    if body is not None:
        gdoc.setEdit(body, 0, res["object"] + ".")
    else:
        gdoc.setEdit(res["object"])


def strokes_to_curves():
    from . import api, sheet
    for obj in selected_sheets():
        board = sheet.board_of(obj)
        if board is not None:
            board.apply()
        api.strokes_to_curves(obj)


def _curved_selected():
    from . import sheet
    objs = selected_sheets()
    return bool(objs) and all(sheet.is_curved(o) for o in objs)


def sheet_to_surface():
    from . import api
    for obj in selected_sheets():
        api.sheet_to_surface(obj)


def edit_sheet():
    from . import sheet
    for obj in selected_sheets():
        sheet.open_board(obj)


def export_png():
    import os

    from . import api
    from .qt import QtWidgets
    obj = selected_sheets()[0]
    folder = os.path.dirname(obj.Document.FileName) if obj.Document.FileName \
        else os.path.expanduser("~")
    path, _flt = QtWidgets.QFileDialog.getSaveFileName(
        Gui.getMainWindow(), tr("Export sheet as PNG"),
        os.path.join(folder, obj.Label + ".png"), tr("PNG image (*.png)"))
    if not path:
        return
    if not path.lower().endswith(".png"):
        path += ".png"
    path = api.export_png(obj, path)
    if path:
        App.Console.PrintMessage(tr("Croquis: sheet exported to {path}").format(path=path)
                                 + "\n")


class _ToggleSheets(object):
    """Show / hide every sketch of the active document at once. Checkable:
    the button stays pressed while the sketches are shown."""

    def GetResources(self):
        return {"Pixmap": icon("ToggleSheets.svg"), "MenuText": tr("Show / hide the sketches"),
                "ToolTip": tr("Show or hide every sketch sheet of the document at once (C, V)"),
                "Accel": "C, V", "Checkable": True}

    def Activated(self, checked=None):
        from . import api
        try:
            api.set_sheets_visible(App.ActiveDocument)
        except Exception as exc:
            App.Console.PrintError("Croquis: %s\n" % exc)
        self._sync()

    def _sync(self):
        """Pressed while the sketches are shown."""
        from . import api
        try:
            state = api.sheets_visible(App.ActiveDocument) is True
            action = Gui.Command.get("Croquis_ToggleSheets").getAction()
            for a in action:
                if a.isChecked() != state:
                    a.blockSignals(True)
                    a.setChecked(state)
                    a.blockSignals(False)
        except Exception:
            pass

    def IsActive(self):
        if App.ActiveDocument is None:
            return False
        self._sync()
        return True


def export_pdf():
    """Selected sheets to one PDF, a page per sheet."""
    import os

    from . import sheet
    from .canvas.view import export_pdf_dialog
    objs = selected_sheets_and_pages()
    folder = os.path.dirname(objs[0].Document.FileName) if objs[0].Document.FileName \
        else os.path.expanduser("~")
    path = export_pdf_dialog(Gui.getMainWindow(), [sheet.sheet_data(o) for o in objs],
                             os.path.join(folder, objs[0].Label + ".pdf"))
    if path:
        App.Console.PrintMessage(tr("Croquis: sheet exported to {path}").format(path=path)
                                 + "\n")


# The toolbar and the menu, group by group, in the order of the work. The
# experimental group comes last: showing it does not move the other buttons.
GROUPS = [
    # structure of the model (FreeCAD's own commands), sketch to model with
    ["Std_Part", "PartDesign_Body", "Croquis_SketchOnSelection", "Croquis_Move"],
    # sheets of the 3D scene: place, then draw
    ["Croquis_SheetOnGrid", "Croquis_NewSheet", "Croquis_SheetOnFace",
     "Croquis_EditSheet", "Croquis_Draw3D"],
    # taking notes
    ["Croquis_NewNotebookPage", "Croquis_ScreenCapture", "Croquis_InsertTable",
     "Croquis_InsertImage", "Croquis_NewSheetFromClipboard",
     "Croquis_MoveToNotebook", "Croquis_ShowIn3D"],
    # the 3D view, output
    ["Croquis_ToggleSheets", "Croquis_Capture3D", "Croquis_ShowPanel"],
    ["Croquis_SendToTechDraw", "Croquis_ExportPdf", "Croquis_ExportPng"],
    # experimental: offered when the preference DrawInSpace is on
    ["Croquis_SheetFromLine", "Croquis_CurvedSheet", "Croquis_StrokesToCurves",
     "Croquis_SheetToSurface"],
]
IN_SPACE = tuple(GROUPS[-1])
MENU_ONLY = ("Croquis_ShowPanel", "Croquis_MoveToNotebook", "Croquis_ShowIn3D",
             "Croquis_SheetToSurface")
CONTEXT = ["Croquis_EditSheet", "Croquis_Draw3D", "Croquis_Move",
           "Croquis_SketchOnSelection", "Croquis_InsertImage", "Croquis_InsertTable",
           "Croquis_MoveToNotebook", "Croquis_ShowIn3D",
           "Croquis_SendToTechDraw", "Croquis_ExportPdf", "Croquis_ExportPng",
           "Croquis_CurvedSheet", "Croquis_StrokesToCurves", "Croquis_SheetToSurface"]


def _space_enabled():
    from . import prefs
    return bool(prefs.get("DrawInSpace"))


def offered(names):
    """The commands shown to the user, with the current preferences."""
    return [n for n in names if n not in IN_SPACE or _space_enabled()]


def _layout(left_out=()):
    """The groups as FreeCAD wants them, with separators between."""
    out = []
    for group in GROUPS:
        names = offered([n for n in group if n not in left_out])
        if names:
            out += (["Separator"] if out else []) + names
    return out


def toolbar():
    return _layout(MENU_ONLY)


def menu():
    return _layout()


def fill_workbench(wb):
    if "PartDesign_Body" not in Gui.listCommands():
        try:
            import PartDesignGui  # noqa: F401  (registers its commands)
        except ImportError:
            pass
    wb.appendToolbar("Croquis", toolbar())
    wb.appendMenu("Croquis", menu())


def refresh_workbench():
    """Toolbar and menu again after a change of preference, without a
    restart; ends what a hidden command had started."""
    if not _space_enabled():
        if _line_picker[0] is not None:
            _line_picker[0].stop()
    wb = Gui.listWorkbenches().get("CroquisWorkbench")
    try:
        ready = "Croquis" in wb.listToolbars()
    except AttributeError:          # never activated: Initialize will do it
        ready = False
    if ready:
        wb.removeToolbar("Croquis")
        wb.removeMenu("Croquis")
        fill_workbench(wb)
        if Gui.activeWorkbench().name() == "CroquisWorkbench":
            wb.reloadActive()


def register():
    """Add every command to FreeCAD (their order in the toolbar: GROUPS)."""
    cmds = [
        ("Croquis_NewSheet", _Command(
            new_sheet, "NewSheet.svg", tr("New sketch sheet"),
            tr("Create a sketch sheet and its image plane, and open the drawing board"))),
        ("Croquis_EditSheet", _Command(
            edit_sheet, "EditSheet.svg", tr("Edit sketch sheet"),
            tr("Open the drawing board of the selected sheet (or double-click it)"),
            needs=lambda: bool(selected_sheets()))),
        ("Croquis_NewSheetFromClipboard", _Command(
            new_sheet_from_clipboard, "NewSheetClipboard.svg",
            tr("New sheet from clipboard"),
            tr("Create a sheet shaped like the picture of the clipboard (screenshot, "
               "copied image), with the picture on it, and open the drawing board"))),
        ("Croquis_Capture3D", _Command(
            capture_3d_view, "Capture3D.svg", tr("Capture 3D view"),
            tr("Picture of the 3D view on a sheet, to draw, arrow and write on it"))),
        ("Croquis_SheetOnFace", _Command(
            sheet_on_face, "SheetOnFace.svg", tr("Sketch on a face"),
            tr("Click a face of the model (or select it first): a transparent sheet is laid "
               "on it, framed and facing out, to annotate it"))),
        ("Croquis_InsertImage", _Command(
            insert_image, "InsertImage.svg", tr("Insert image…"),
            tr("Put a picture file on the selected sheet"), needs=_one_sheet)),
        ("Croquis_InsertTable", _Command(
            insert_table, "InsertTable.svg", tr("Insert table…"),
            tr("Put cells of a spreadsheet of the document on the selected sheet, as a "
               "table that follows the spreadsheet"), needs=_one_sheet)),
        ("Croquis_ExportPdf", _Command(
            export_pdf, "ExportPdf.svg", tr("Export sheets as PDF"),
            tr("Save the selected sheets (or the pages of a selected notebook) as one PDF, "
               "a page per sheet (lines, splines, arrows and texts as vectors)"),
            needs=lambda: bool(selected_sheets_and_pages()))),
        ("Croquis_ShowPanel", _Command(
            lambda: __import__("freecad.croquis.sheet", fromlist=["x"]).show_panels(),
            "Panel.svg", tr("Show the Croquis panel"),
            tr("Show the side panel of the drawing board (tool options, paper, layers)"),
            needs_document=False)),
        ("Croquis_ExportPng", _Command(
            export_png, "ExportPng.svg", tr("Export sheet as PNG"),
            tr("Save the selected sheet as a PNG image (transparent where the paper is)"),
            needs=_one_sheet)),
    ]
    cmds.append(("Croquis_ToggleSheets", _ToggleSheets()))
    cmds += [
        ("Croquis_NewNotebookPage", _Command(
            new_notebook_page, "NotebookPage.svg", tr("New notebook page"),
            tr("Add a page to the notebook (the selected one, else the first, else a new "
               "one): a sheet kept off the 3D view, for notes, catalogue scans, formulas"))),
        ("Croquis_MoveToNotebook", _Command(
            move_to_notebook, "MoveToNotebook.svg", tr("Move to notebook"),
            tr("Make the selected sheets pages of the notebook: they leave the 3D view"),
            needs=lambda: bool(_sheets_off_notebook()))),
        ("Croquis_ShowIn3D", _Command(
            show_in_3d, "ShowIn3D.svg", tr("Show in 3D"),
            tr("Take the selected notebook pages out of the notebook: their image plane "
               "shows in the 3D view again"), needs=lambda: bool(_pages()))),
        ("Croquis_ScreenCapture", _Command(
            screen_capture, "ScreenCapture.svg", tr("Screen capture"),
            tr("Drag over any part of the screen (a TechDraw view, a web page, a PDF...): "
               "the picture goes to the open drawing board, else to a new notebook page"))),
        ("Croquis_SendToTechDraw", _Command(
            send_to_techdraw, "SendToTechDraw.svg", tr("Send to TechDraw"),
            tr("Put the selected sheet on the selected TechDraw page (else a new page), "
               "fitted on it; the page follows the sheet when it changes"),
            needs=_techdraw_ready)),
    ]
    cmds += [
        ("Croquis_SheetFromLine", _Command(
            sheet_from_line, "SheetFromLine.svg", tr("Sheet from a line"),
            tr("Drag a line in the 3D view: a sheet stands on it, perpendicular to the "
               "screen, and the view turns to it"), in_space=True)),
        ("Croquis_CurvedSheet", _Command(
            curved_sheet, "CurvedSheet.svg", tr("Curved sheet"),
            tr("Sheet on the surface of a curve sliding along another: select two crossing "
               "curves (edges, or sheets with a stroke), or one curve to extrude, then "
               "draw on it in the 3D view"), in_space=True)),
        ("Croquis_Draw3D", _Command(
            draw_in_3d, "Draw3D.svg", tr("Draw in the 3D view"),
            tr("Draw directly in the 3D view, with the tools of the board: click the sheet to "
               "draw on, or select it first (again, or Esc: finish)"), needs=_can_draw_in_3d)),
        ("Croquis_StrokesToCurves", _Command(
            strokes_to_curves, "StrokesToCurves.svg", tr("Strokes to 3D curves"),
            tr("Turn the lines, splines, arrows and shapes of the selected sheets into real "
               "3D curves, to model with them"), needs=lambda: bool(selected_sheets()),
            in_space=True)),
        ("Croquis_SheetToSurface", _Command(
            sheet_to_surface, "SheetToSurface.svg", tr("Curved sheet to surface"),
            tr("Turn the surface of the selected curved sheet into a real face"),
            needs=_curved_selected, in_space=True)),
    ]
    cmds.append(("Croquis_SheetOnGrid", _Command(
        sheet_on_grid, "SheetOnGrid.svg", tr("Sheet on the 3D grid"),
        tr("Show a 3D grid (box or cylinder) around the model and click the plane or the "
           "cylinder the new sheet lies on, then draw on it in the 3D view (again, or "
           "Esc: cancel)"))))
    Gui.addCommand("Croquis_SketchOnSelection", _Command(
        sketch_on_selection, "Sketcher_NewSketch", tr("New sketch on the selection"),
        tr("Sketcher sketch on the selected face or plane, or in the plane of the selected "
           "Croquis sheet, to trace the drawing")))
    cmds.append(("Croquis_Move", _Command(
        move_selection, "Std_TransformManip", tr("Move or rotate"),
        tr("Move or rotate the selected sheet, body, part or object in space, with "
           "FreeCAD's Transform tool; nothing selected: click the sheet to move"),
        needs=_can_move)))
    for name, cmd in cmds:
        Gui.addCommand(name, cmd)
