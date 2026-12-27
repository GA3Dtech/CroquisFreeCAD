# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - pen and mouse in the 3D view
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
view3d.py (Croquis) - input taken from the 3D view:

  LinePicker   drag a line on the screen (sheet standing on that line);
  Draw3D       draw on a sheet, flat or curved, directly in the 3D view.

Both filter the mouse, pen (with its pressure) and key events of the view's
widget. Draw3D turns the pen position into a point of the sheet
(support.hit) and hands it to the open board, so every drawing tool, its
settings and the undo stack are those of the board. Away from the sheet,
and with the other buttons and the wheel, the view navigates as usual.
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import capture, icon, sheet
from .i18n import tr
from .qt import QAction, QtCore, QtGui, QtWidgets, event_pos

E = QtCore.QEvent
PRESS = (E.MouseButtonPress, E.MouseButtonDblClick, E.TabletPress)
MOVE = (E.MouseMove, E.TabletMove)
RELEASE = (E.MouseButtonRelease, E.TabletRelease)
TABLET = (E.TabletPress, E.TabletMove, E.TabletRelease)

# Board tools that make sense in the 3D view (text needs its editor, the
# scale tool a dialog on the sheet)
TOOLS = ("pencil", "grease", "marker", "highlight", "line", "spline", "arrow", "fill",
         "shape", "eraser")


def status(text):
    try:
        Gui.getMainWindow().statusBar().showMessage(text, 0 if text else 1)
    except Exception:
        pass


class Overlay(object):
    """Lines drawn over everything in a 3D view."""

    def __init__(self, view, color=(0.12, 0.45, 0.9), width=2):
        from pivy import coin
        self.view = view
        self.root = coin.SoAnnotation()
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        self.root.addChild(light)
        self.color = coin.SoBaseColor()
        self.color.rgb = color
        self.root.addChild(self.color)
        self.style = coin.SoDrawStyle()
        self.style.lineWidth = width
        self.root.addChild(self.style)
        self.coords = coin.SoCoordinate3()
        self.root.addChild(self.coords)
        self.lines = coin.SoLineSet()
        self.root.addChild(self.lines)
        self.set([])
        view.getSceneGraph().addChild(self.root)

    def set(self, points, color=None):
        pts = [tuple(float(c) for c in p) for p in points]
        if len(pts) < 2:
            pts = []
        self.coords.point.setNum(len(pts))
        if pts:
            self.coords.point.setValues(0, len(pts), pts)
        self.lines.numVertices.setValues(0, 1, [len(pts)])
        if color is not None:
            self.color.rgb = color

    def remove(self):
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:           # the view is gone
            pass


class ViewInput(QtCore.QObject):
    """Base: events of the 3D view of a document. Subclasses return True
    from press() to take the drag that starts there."""

    def __init__(self, doc):
        QtCore.QObject.__init__(self)
        self.doc_name = doc.Name
        self.view = capture.view_3d(doc)
        self.widget = self.view.graphicsView()
        self.viewport = self.widget.viewport()
        self.dragging = None            # "mouse" / "tablet"
        self.active = True
        self.viewport.installEventFilter(self)
        self.widget.installEventFilter(self)
        self.viewport.destroyed.connect(self._gone)

    def _gone(self, *_a):
        if self.active:
            self.active = False
            self.stopped()

    def stop(self):
        if not self.active:
            return
        self.active = False
        for w in (self.viewport, self.widget):
            try:
                w.removeEventFilter(self)
            except RuntimeError:
                pass
        self.stopped()

    # --- geometry
    def pixel(self, pos):
        """Widget position -> pixel of the view (origin bottom left)."""
        w, h = capture.view_size(self.view)
        kx = w / float(max(1, self.viewport.width()))
        ky = h / float(max(1, self.viewport.height()))
        return int(round(pos.x() * kx)), int(round(h - 1 - pos.y() * ky))

    def ray(self, pos):
        """(origin, unit direction) of the line of sight under a position."""
        near, far = self.view.projectPointToLine(*self.pixel(pos))
        d = far - near
        d.normalize()
        return near, d

    # --- events
    def eventFilter(self, obj, event):
        if not self.active:
            return False
        try:
            return bool(self._filter(obj, event))
        except Exception as exc:
            import traceback
            App.Console.PrintError("Croquis: %s\n%s\n" % (exc, traceback.format_exc()))
            self.dragging = None
            return False

    def _filter(self, obj, event):
        t = event.type()
        if t in (E.ShortcutOverride, E.KeyPress):
            if self.wants_key(event):
                event.accept()
                if t == E.KeyPress:
                    self.key(event)
                return True
            return False
        if obj is not self.viewport:
            if t == E.Resize:
                QtCore.QTimer.singleShot(0, self.resized)
            return False
        if t not in PRESS and t not in MOVE and t not in RELEASE:
            return False
        tablet = t in TABLET
        source = "tablet" if tablet else "mouse"
        pos, mods = event_pos(event), event.modifiers()
        pressure = event.pressure() if tablet else None
        if self.dragging is not None and self.dragging != source:
            return True                 # mouse events made up from the pen
        if t in PRESS:
            if self.dragging is not None:
                return True
            if event.button() != QtCore.Qt.LeftButton \
                    or mods & (QtCore.Qt.ControlModifier | QtCore.Qt.AltModifier):
                return False
            if not self.press(pos, pressure, mods):
                return False
            self.dragging = source
        elif t in MOVE:
            if self.dragging is None:
                self.hover(pos, mods)
                return False
            self.move(pos, pressure, mods)
        else:
            if self.dragging is None or event.button() != QtCore.Qt.LeftButton:
                return False
            self.dragging = None
            self.release(pos, pressure, mods)
        event.accept()
        return True

    # --- for the subclasses
    def press(self, pos, pressure, mods):
        return False

    def move(self, pos, pressure, mods):
        pass

    def release(self, pos, pressure, mods):
        pass

    def hover(self, pos, mods):
        pass

    def resized(self):
        pass

    def wants_key(self, event):
        return int(event.key()) == int(QtCore.Qt.Key_Escape)

    def key(self, event):
        self.stop()

    def stopped(self):
        pass


# ----------------------------------------------------------------------
#  A line on the screen
# ----------------------------------------------------------------------
class LinePicker(ViewInput):
    """Drag a line in the 3D view; done(start, end, direction) gets its
    ends in space, at the depth of the model under the line (else at the
    camera's focal distance), and the line of sight. Shift: 15° steps."""

    MIN_PX = 8

    def __init__(self, doc, done, closed=None):
        ViewInput.__init__(self, doc)
        self.done = done
        self.closed = closed
        self.start = None
        self.overlay = Overlay(self.view, width=3)
        self.viewport.setCursor(QtCore.Qt.CrossCursor)
        status(tr("Croquis: drag a line in the 3D view, the sheet stands on it "
                  "(Shift: 15° steps, Esc cancels)"))

    def _depth(self, positions):
        for p in positions:
            info = self.view.getObjectInfo(self.pixel(p))
            if info and "x" in info:
                return App.Vector(info["x"], info["y"], info["z"])
        w, h = capture.view_size(self.view)
        return capture.camera_frame(self.view.getCamera(), w, h)[0].Base

    def _on_plane(self, pos, base, normal):
        o, d = self.ray(pos)
        den = d.dot(normal)
        return o + d * ((base - o).dot(normal) / den)

    def _snap(self, pos, mods):
        if not mods & QtCore.Qt.ShiftModifier:
            return QtCore.QPointF(pos)
        from .render import stroke_geom as geom
        x, y = geom.snap_angle(self.start.x(), self.start.y(), pos.x(), pos.y())
        return QtCore.QPointF(x, y)

    def _line(self, end):
        a = self.start
        mid = (a + end) / 2.0
        normal = self.ray(mid)[1]
        base = self._depth((mid, a, end))
        return (self._on_plane(a, base, normal), self._on_plane(end, base, normal), normal)

    def press(self, pos, pressure, mods):
        self.start = QtCore.QPointF(pos)
        return True

    def move(self, pos, pressure, mods):
        p, q, _d = self._line(self._snap(pos, mods))
        self.overlay.set([p, q])

    def release(self, pos, pressure, mods):
        end = self._snap(pos, mods)
        d = end - self.start
        if (d.x() ** 2 + d.y() ** 2) ** 0.5 < self.MIN_PX:      # a click: try again
            self.overlay.set([])
            return
        p, q, direction = self._line(end)
        self.stop()
        self.done(p, q, direction)

    def stopped(self):
        self.overlay.remove()
        status("")
        try:
            self.viewport.unsetCursor()
        except RuntimeError:
            pass
        if self.closed is not None:
            self.closed()


def face_sheet(obj):
    """Turn the 3D view of the document to look straight at a sheet, framed."""
    view = capture.view_3d(obj.Document)
    capture.stop_animation(view)
    lie = sheet.support_of(obj)
    middle = [(lie.width / 2.0, lie.height / 2.0)]
    centre = App.Vector(*[float(c) for c in lie.points(middle)[0]])
    if lie.curved:
        from .face import _axes
        n = lie.normal_at(*middle[0])
        x, y, n = _axes(App.Vector(*[float(c) for c in n]), None)
        rot = App.Rotation(x, y, n, "ZYX")
    else:
        rot = obj.ImagePlane.Placement.Rotation
        n = rot.multVec(App.Vector(0, 0, 1))
    view.setCameraOrientation(rot)
    capture.stop_animation(view)
    cam = view.getCameraNode()
    w, h = capture.view_size(view)
    need = 1.25 * max(lie.height, lie.width * h / float(max(1, w))) * lie.scale
    import math
    if hasattr(cam, "heightAngle"):
        dist = need / 2.0 / math.tan(cam.heightAngle.getValue() / 2.0)
    else:
        cam.height = need
        dist = max(need, float(cam.focalDistance.getValue()))
    pos = centre + n * dist
    cam.position = (pos.x, pos.y, pos.z)
    cam.focalDistance = dist


# ----------------------------------------------------------------------
#  Drawing in the 3D view
# ----------------------------------------------------------------------
class Draw3D(ViewInput):
    """Draw on the sheet of an open board from the 3D view."""

    def __init__(self, board, obj):
        ViewInput.__init__(self, obj.Document)
        self.board = board
        self.canvas = board.canvas
        self.obj_name = obj.Name
        self.path = []                  # sheet points of the stroke in progress
        self.last = None
        self._set_support(obj)
        self.overlay = Overlay(self.view)
        if self.canvas.tool not in TOOLS:
            self.canvas.set_tool("pencil")
        self.canvas.undo_stack.indexChanged.connect(self._edited)
        self.bar = self._toolbar()
        board.closing.connect(self.stop)
        sheet.set_drawing(self.doc_name, self.obj_name, True)    # a transparent surface can be seen
        self.viewport.setCursor(QtCore.Qt.CrossCursor)
        status(tr("Croquis: draw on the sheet in the 3D view; the view turns as usual away "
                  "from the sheet and with the other buttons (Esc: finish)"))

    def _set_support(self, obj):
        self.support = sheet.support_of(obj)

    def _toolbar(self):
        """Small bar over the 3D view: the board's own tool actions."""
        bar = QtWidgets.QToolBar(self.widget)
        bar.setIconSize(QtCore.QSize(20, 20))
        bar.setObjectName("CroquisDraw3DBar")
        pal = Gui.getMainWindow().palette()     # (the 3D view has its own, black)
        bar.setStyleSheet("#CroquisDraw3DBar { background: %s; border: 1px solid %s; "
                          "border-radius: 6px; padding: 2px; }"
                          % (pal.color(QtGui.QPalette.Window).name(),
                             pal.color(QtGui.QPalette.Mid).name()))
        for key in TOOLS:
            bar.addAction(self.board.tool_actions[key])
        bar.addSeparator()
        for text, tip, run in (
                ("↶", tr("Undo") + " (Ctrl+Z)", self.canvas.undo_stack.undo),
                ("↷", tr("Redo") + " (Ctrl+Y)", self.canvas.undo_stack.redo)):
            a = QAction(text, bar)
            a.setToolTip(tip)
            a.triggered.connect(lambda _c=False, f=run: f())
            bar.addAction(a)
        a = QAction(QtGui.QIcon(icon("ColorWheel.svg")), tr("Colour"), bar)
        a.triggered.connect(lambda _c=False: self.board.pick_color())
        bar.addAction(a)
        a = QAction(QtGui.QIcon(icon("FaceSheet.svg")), tr("Look straight at the sheet"), bar)
        a.triggered.connect(lambda _c=False: self.face())
        bar.addAction(a)
        a = QAction(tr("Finish"), bar)
        a.setToolTip(tr("Stop drawing in the 3D view") + " (Esc)")
        a.triggered.connect(lambda _c=False: self.stop())
        bar.addAction(a)
        self.bar = bar
        bar.show()
        self._place_bar()
        QtCore.QTimer.singleShot(0, self._place_bar)    # its buttons are laid out by now
        return bar

    def _place_bar(self):
        """Top centre: docks laid over the view sit on its sides."""
        try:
            size = self.bar.sizeHint()
            width = min(size.width(), self.widget.width())
            self.bar.setGeometry(max(0, (self.widget.width() - width) // 2), 6, width,
                                 size.height())
            self.bar.raise_()
        except RuntimeError:            # already deleted
            pass

    def resized(self):
        self._place_bar()

    def obj(self):
        doc = App.listDocuments().get(self.doc_name)
        return doc.getObject(self.obj_name) if doc is not None else None

    def face(self):
        obj = self.obj()
        if obj is not None:
            face_sheet(obj)

    # --- pen -> sheet
    def _sheet_point(self, pos, inside=True):
        obj = self.obj()
        if obj is None:
            return None
        if not self.support.curved:
            self.support = sheet.support_of(obj)        # the plane may have moved
        o, d = self.ray(pos)
        return self.support.hit(tuple(o), tuple(d), inside)

    def _widget(self, xy):
        return self.canvas.to_widget(xy)

    def _curve_pressure(self, pressure):
        if pressure is None:
            return None
        from . import prefs
        from .render import stroke_geom as geom
        return geom.pressure_curve(pressure, prefs.get("PressureCurve"))

    def press(self, pos, pressure, mods):
        xy = self._sheet_point(pos)
        if xy is None or self.canvas.tool not in TOOLS:
            return False
        self.path = [xy]
        self.last = xy
        self.canvas.handler.press(self._widget(xy), self._curve_pressure(pressure), mods)
        self._show()
        return True

    def move(self, pos, pressure, mods):
        xy = self._sheet_point(pos, inside=False)
        if xy is None:                  # off a curved sheet: wait for the pen
            return
        self.last = xy
        self.path.append(xy)
        self.canvas.handler.move(self._widget(xy), self._curve_pressure(pressure), mods)
        self._show()

    def release(self, pos, pressure, mods):
        xy = self._sheet_point(pos, inside=False) or self.last
        self.canvas.handler.release(self._widget(xy), self._curve_pressure(pressure), mods)
        self.path = []
        self._show()

    def hover(self, pos, mods):
        """Tools drawn click by click (spline points) follow the pen."""
        if getattr(self.canvas.handler, "busy", False):
            xy = self._sheet_point(pos, inside=False)
            if xy is not None:
                self.canvas.handler.move(self._widget(xy), None, mods)
                self._show()

    # --- what is being drawn
    def _color(self):
        q = QtGui.QColor(self.canvas.current().get("color", "#1b1b1d"))
        if self.canvas.tool == "eraser":
            q = QtGui.QColor("#d6453d")
        return q.redF(), q.greenF(), q.blueF()

    def _show(self):
        from .render import stroke_geom as geom
        flat = self.path
        preview = getattr(self.canvas.handler, "preview", None)
        stroke = getattr(preview, "stroke", None)
        if stroke is not None:
            flat = [(p[0], p[1]) for p in stroke.points]
            if stroke.kind == "vector" and len(flat) >= 4:
                flat = [(p[0], p[1]) for p in geom.sample_chain(flat, 1.0)]
        self.overlay.set(self.support.points(flat) if len(flat) > 1 else [], self._color())

    def _edited(self, *_a):
        """A stroke added, undone...: at once in the 3D view."""
        if not self.active:
            return
        obj = self.obj()
        if obj is not None:
            self.board.stop_pending_preview()
            sheet.preview_image(obj, self.board.sheet)

    # --- keys
    def wants_key(self, event):
        from .canvas.view import _TOOL_KEYS
        k, mods = int(event.key()), event.modifiers()
        if mods & QtCore.Qt.ControlModifier:
            return k in (int(QtCore.Qt.Key_Z), int(QtCore.Qt.Key_Y))
        if mods & QtCore.Qt.AltModifier:
            return False
        if k in (int(QtCore.Qt.Key_Escape), int(QtCore.Qt.Key_BracketLeft),
                 int(QtCore.Qt.Key_BracketRight)):
            return True
        if k in (int(QtCore.Qt.Key_Return), int(QtCore.Qt.Key_Enter),
                 int(QtCore.Qt.Key_Backspace)):
            return bool(getattr(self.canvas.handler, "busy", False))
        return _TOOL_KEYS.get(k) in TOOLS

    def key(self, event):
        if int(event.key()) == int(QtCore.Qt.Key_Escape) \
                and not getattr(self.canvas.handler, "busy", False):
            self.stop()
            return
        self.canvas.keyPressEvent(event)
        self._show()

    def stopped(self):
        global _current
        if _current is self:
            _current = None
        sheet.set_drawing(self.doc_name, self.obj_name, False)
        self.overlay.remove()
        status("")
        for run in (lambda: self.canvas.undo_stack.indexChanged.disconnect(self._edited),
                    lambda: self.canvas.handler.cancel(),
                    lambda: self.viewport.unsetCursor(),
                    lambda: self.bar.hide(),
                    lambda: self.bar.deleteLater()):
            try:
                run()
            except (RuntimeError, TypeError):   # board or view already closed
                pass


_current = None


def current():
    """The drawing in progress in a 3D view, or None."""
    return _current


def draw(obj):
    """Draw on a sheet in the 3D view (its board opens in its tab)."""
    global _current
    if _current is not None:
        _current.stop()
    if not sheet.is_shown(obj):
        sheet.set_shown(obj, True)
    board = sheet.open_board(obj)
    view = capture.view_3d(obj.Document)
    show_view(view)
    _current = Draw3D(board, obj)
    view.graphicsView().setFocus()
    return _current


def show_view(view):
    """Bring the tab of a 3D view to the front."""
    w = view.graphicsView()
    while w is not None and not isinstance(w, QtWidgets.QMdiSubWindow):
        w = w.parentWidget()
    mdi = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    if w is not None and mdi is not None:
        mdi.setActiveSubWindow(w)
