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
  GridPicker   pick a plane or a cylinder of a 3D grid (grid.py);
  SheetPicker  click the sheet to draw on;
  Draw3D       draw on a sheet, flat or curved, directly in the 3D view;
  Moving       FreeCAD's Transform tool, then back to the drawing.

All filter the mouse, pen (with its pressure) and key events of the view's
widget. Draw3D turns the pen position into a point of the sheet
(support.hit) and hands it to the open board, so every drawing tool, its
settings and the undo stack are those of the board. Away from the sheet,
and with the other buttons and the wheel, the view navigates as usual.
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import capture, grid, icon, model, prefs, sheet, support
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
         "shape", "eraser", "edit")


def status(text):
    try:
        Gui.getMainWindow().statusBar().showMessage(text, 0 if text else 1)
    except Exception:
        pass


def camera_node(view):
    """Coin camera of a view (pivy must be loaded for it to be wrapped)."""
    from pivy import coin  # noqa: F401
    return view.getCameraNode()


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
            self._release()

    def _release(self):
        """Forget the widgets: a Python reference kept to those of a closed
        view would be handed out for the next view made at its address."""
        self.widget = self.viewport = None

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
        self._release()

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

    def sight(self, pos):
        """ray() from the eye, not from the near plane: that one is set when
        the view is drawn, what moved since may lie before it."""
        near, d = self.ray(pos)
        cam = camera_node(self.view)
        if hasattr(cam, "heightAngle"):
            return App.Vector(*cam.position.getValue().getValue()), d
        return near - d * 1e6, d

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
        if t == E.Wheel:
            return self.wheel(event)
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
                return bool(self.hover(pos, mods)) \
                    and event.buttons() == QtCore.Qt.NoButton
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
        """True: the view does not see the move (no preselection)."""
        return False

    def wheel(self, event):
        return False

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


# ----------------------------------------------------------------------
#  A plane or a cylinder of the 3D grid
# ----------------------------------------------------------------------
def model_box(doc):
    """(lo, hi) around what the document shows, the sheets left out; None
    when there is nothing."""
    box = App.BoundBox()

    def add(objs):
        for o in objs:
            vobj = o.ViewObject
            if vobj is None or not vobj.Visibility or sheet.is_sheet(o) \
                    or o.TypeId == "Image::ImagePlane" \
                    or o.isDerivedFrom("App::OriginFeature") or o.TypeId == "App::Origin":
                continue
            if o.TypeId == "App::DocumentObjectGroup":
                add(o.Group)
                continue
            try:
                b = vobj.getBoundingBox()
            except Exception:
                continue
            if b.isValid() and 0 < b.DiagonalLength < 1e7:
                box.add(b)
    add([o for o in doc.RootObjects])
    if not box.isValid():
        return None
    return (box.XMin, box.YMin, box.ZMin), (box.XMax, box.YMax, box.ZMax)


class GridView(object):
    """The grid and the highlighted surface in the scene: never picked, not
    part of the document."""

    LINE = (0.45, 0.52, 0.62)
    MAIN = (0.85, 0.45, 0.15)       # lines through the origin
    FILL = (0.20, 0.55, 0.95)

    def __init__(self, view):
        from pivy import coin
        self.view = view
        self.root = coin.SoSeparator()
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        self.root.addChild(light)
        self.thin = self._lines(self.LINE, 1, coin.SoSeparator())
        self.main = self._lines(self.MAIN, 2, coin.SoSeparator())
        fill = coin.SoSeparator()
        mat = coin.SoMaterial()
        mat.diffuseColor = self.FILL
        mat.transparency = 0.7
        fill.addChild(mat)
        self.fill_points = coin.SoCoordinate3()
        fill.addChild(self.fill_points)
        self.fill = coin.SoQuadMesh()
        fill.addChild(self.fill)
        self.fill_switch = self._switch(fill)
        self.edge = self._lines(self.FILL, 3, coin.SoAnnotation())      # over the model
        self.show(None)
        view.getSceneGraph().addChild(self.root)

    def _switch(self, node):
        """Empty shapes are switched off: Coin finds nonsense bounds in them."""
        from pivy import coin
        switch = coin.SoSwitch()
        switch.addChild(node)
        self.root.addChild(switch)
        return switch

    def _lines(self, color, width, sep):
        from pivy import coin
        base = coin.SoBaseColor()
        base.rgb = color
        style = coin.SoDrawStyle()
        style.lineWidth = width
        points, lines = coin.SoCoordinate3(), coin.SoLineSet()
        for node in (base, style, points, lines):
            sep.addChild(node)
        return points, lines, self._switch(sep)

    @staticmethod
    def _set(target, polylines):
        from pivy import coin
        points, lines, switch = target
        switch.whichChild = coin.SO_SWITCH_NONE
        pts = [tuple(float(c) for c in p) for line in polylines for p in line]
        counts = [len(line) for line in polylines]
        points.point.setNum(len(pts))
        lines.numVertices.setNum(len(counts))
        if pts:
            points.point.setValues(0, len(pts), pts)
            lines.numVertices.setValues(0, len(counts), counts)
            switch.whichChild = coin.SO_SWITCH_ALL

    def set_lines(self, lines):
        self._set(self.thin, [p for p, main in lines if not main])
        self._set(self.main, [p for p, main in lines if main])

    def show(self, choice):
        """Highlight a grid.Choice (None: nothing)."""
        from pivy import coin
        self.fill_switch.whichChild = coin.SO_SWITCH_NONE
        if choice is None:
            self._set(self.edge, [])
            return
        m = choice.mesh()
        pts = [tuple(float(c) for c in p) for p in m.reshape(-1, 3)]
        self.fill_points.point.setNum(len(pts))
        self.fill_points.point.setValues(0, len(pts), pts)
        self.fill.verticesPerColumn = m.shape[0]
        self.fill.verticesPerRow = m.shape[1]
        self.fill_switch.whichChild = coin.SO_SWITCH_ALL
        self._set(self.edge, choice.outline())

    def remove(self):
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:           # the view is gone
            pass


class Marks(GridView):
    """The selection of the edit tool: its outline and control points."""

    LINE = (0.18, 0.48, 0.90)
    SIZES = ((13, (1.0, 1.0, 1.0)), (9, LINE)), ((9, (1.0, 1.0, 1.0)), (6, LINE))

    def __init__(self, view):
        from pivy import coin
        GridView.__init__(self, view)
        self.over = self._lines(self.LINE, 1, coin.SoAnnotation())
        self.dots = [self._dots(sizes) for sizes in self.SIZES]

    def _dots(self, sizes):
        from pivy import coin
        sep = coin.SoAnnotation()
        points = coin.SoCoordinate3()
        sep.addChild(points)
        sets = []
        for size, color in sizes:               # a white rim under each point
            style, base, dots = coin.SoDrawStyle(), coin.SoBaseColor(), coin.SoPointSet()
            style.pointSize = size
            base.rgb = color
            for node in (style, base, dots):
                sep.addChild(node)
            sets.append(dots)
        return points, sets, self._switch(sep)

    def set(self, lines, main=(), second=()):
        """Polylines and two sizes of points, in space."""
        from pivy import coin
        self._set(self.over, lines)
        for (points, sets, switch), pts in zip(self.dots, (main, second)):
            pts = [tuple(float(c) for c in p) for p in pts]
            switch.whichChild = coin.SO_SWITCH_ALL if pts else coin.SO_SWITCH_NONE
            points.point.setNum(len(pts))
            if pts:
                points.point.setValues(0, len(pts), pts)
            for dots in sets:
                dots.numPoints = len(pts)


class Tag(QtWidgets.QLabel):
    """Name of what a click takes, beside the pointer."""

    def __init__(self, widget):
        QtWidgets.QLabel.__init__(self, widget)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self.setTextFormat(QtCore.Qt.PlainText)
        self.setStyleSheet("background: #205c9e; color: white; border-radius: 4px; "
                           "padding: 2px 6px;")
        self.hide()

    def show_at(self, pos, text):
        self.setText(text)
        self.adjustSize()
        x = min(int(pos.x()) + 16, self.parentWidget().width() - self.width())
        y = min(int(pos.y()) + 18, self.parentWidget().height() - self.height())
        self.move(max(0, x), max(0, y))
        self.show()
        self.raise_()


def frame_grid(view):
    """Isometric view of the grid of an empty document."""
    view.viewIsometric()
    capture.stop_animation(view)
    cam = camera_node(view)
    d = view.getViewDirection()
    size = 2.2 * grid.EMPTY_SIZE
    if hasattr(cam, "heightAngle"):
        import math
        dist = size / 2.0 / math.tan(cam.heightAngle.getValue() / 2.0)
    else:
        cam.height = size
        dist = 2.0 * size
    cam.position = (-d.x * dist, -d.y * dist, -d.z * dist)
    cam.focalDistance = dist


def grid_shapes():
    """[(preference value, label)] of the 3D grid."""
    return [("box", tr("Box")), ("X", tr("Cylinder along X")), ("Y", tr("Cylinder along Y")),
            ("Z", tr("Cylinder along Z"))]


class GridPicker(ViewInput):
    """A grid around the model, there only until a click on one of its
    planes or cylinders: done(choice, eye). face: (point, axis, radius) of
    a round face to centre a cylinder on."""

    CLICK_PX = 6

    def __init__(self, doc, done, closed=None, face=None, cancelled=None):
        ViewInput.__init__(self, doc)
        self.done, self.closed, self.face = done, closed, face
        self.cancelled = cancelled
        self.box = model_box(doc)
        self.choice = None
        self.shift = 0                  # lines away from what the pen shows
        self.pos = self.start = None
        self.seen = None                # eye the walls were chosen for
        self.shape = "face" if face is not None else prefs.get("GridShape")
        self.scene = GridView(self.view)
        self.bar = self._toolbar()
        self.tag = Tag(self.widget)
        self.rebuild()
        self.timer = QtCore.QTimer(self)        # the walls follow the camera
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.follow)
        self.timer.start()
        self.viewport.setCursor(QtCore.Qt.PointingHandCursor)
        status(tr("Croquis: click a line of the grid for the plane through it, a cell for the "
                  "plane along that wall, a circle for the cylinder. Up / Down or Shift + "
                  "wheel: next plane. Esc cancels."))

    def _toolbar(self):
        bar = QtWidgets.QToolBar(self.widget)
        bar.setObjectName("CroquisGridBar")
        style_bar(bar)
        self.shapes = QtWidgets.QComboBox()
        if self.face is not None:
            self.shapes.addItem(tr("Selected cylinder"), "face")
        for key, label in grid_shapes():
            self.shapes.addItem(label, key)
        self.shapes.setCurrentIndex(max(0, self.shapes.findData(self.shape)))
        self.shapes.currentIndexChanged.connect(self._settings)
        bar.addWidget(self.shapes)
        self.step, self.size = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
        for spin, key, prefix, tip in (
                (self.step, "GridStep", tr("Step:"), tr("Distance between the lines")),
                (self.size, "GridSize", tr("Size:"), tr("Size of the grid; automatic: around "
                                                        "the model"))):
            grid_spin(spin)
            spin.setValue(prefs.get(key))
            spin.setPrefix(prefix + " ")
            spin.setSpecialValueText(prefix + " auto")
            spin.setMaximumWidth(120)
            spin.setToolTip(tip)
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(self._settings)
            bar.addWidget(spin)
        a = QAction("✕", bar)
        a.setToolTip(tr("Cancel") + " (Esc)")
        a.triggered.connect(lambda _c=False: self.cancel())
        bar.addAction(a)
        self.bar = bar
        bar.show()
        place_bar(self.widget, bar)
        QtCore.QTimer.singleShot(0, self.resized)
        return bar

    def _settings(self, *_a):
        self.shape = self.shapes.currentData()
        if self.shape != "face":
            prefs.put("GridShape", self.shape)
        prefs.put("GridStep", self.step.value())
        prefs.put("GridSize", self.size.value())
        self.rebuild()

    def resized(self):
        if self.active:
            place_bar(self.widget, self.bar)

    # --- the grid
    def eye(self):
        """The camera (far away when it is orthographic)."""
        cam = camera_node(self.view)
        p = App.Vector(*cam.position.getValue().getValue())
        if not hasattr(cam, "heightAngle"):
            p = p - self.view.getViewDirection() * 1e7
        return p.x, p.y, p.z

    def rebuild(self):
        lo, hi = self.box if self.box is not None else (None, None)
        self.grid = grid.make(self.shape, lo, hi, self.step.value(), self.size.value(), self.face)
        self.seen = None
        self.choice, self.shift = None, 0
        self.follow()
        self._highlight()

    def follow(self):
        if not self.active:
            return
        eye = self.eye()
        if eye != self.seen:
            self.seen = eye
            self.scene.set_lines(self.grid.lines(eye))

    def _pick(self, pos):
        o, d = self.ray(pos)
        found = self.grid.pick(tuple(o), tuple(d))
        if found is None or self.choice is None or found.key != self.choice.key:
            self.shift = 0
        self.choice, self.pos = found, QtCore.QPointF(pos)
        self._highlight()

    def target(self):
        """The surface a click takes."""
        return self.choice.shifted(self.shift) if self.choice is not None else None

    def label(self, choice):
        value = "%g" % round(choice.value, 3)
        if choice.family in "XYZ":
            return "%s = %s mm" % (choice.family, value)
        return {"height": tr("Height {value} mm"), "angle": tr("Angle {value}°"),
                "radius": tr("Cylinder, radius {value} mm")}[choice.family].format(value=value)

    def _highlight(self):
        t = self.target()
        self.scene.show(t)
        if t is not None and self.pos is not None:
            self.tag.show_at(self.pos, self.label(t))
        else:
            self.tag.hide()

    # --- input
    def hover(self, pos, mods):
        self._pick(pos)
        return self.choice is not None

    def press(self, pos, pressure, mods):
        self._pick(pos)
        self.start = QtCore.QPointF(pos)
        return self.choice is not None          # beside the grid: the view's

    def move(self, pos, pressure, mods):
        self._pick(pos)

    def release(self, pos, pressure, mods):
        d = QtCore.QPointF(pos) - self.start
        if abs(d.x()) + abs(d.y()) > self.CLICK_PX or self.choice is None:
            return                              # dragged: only looked around
        target, eye = self.target(), self.eye()
        self.stop()
        self.done(target, eye)

    def _shift(self, n):
        if self.choice is not None and self.choice.shifted(self.shift + n).index \
                != self.target().index:
            self.shift += n
            self._highlight()

    def wheel(self, event):
        if not event.modifiers() & QtCore.Qt.ShiftModifier or self.choice is None:
            return False
        d = event.angleDelta()
        n = d.y() or d.x()
        if n:
            self._shift(1 if n > 0 else -1)
        return True

    def wants_key(self, event):
        return int(event.key()) in [int(k) for k in (
            QtCore.Qt.Key_Escape, QtCore.Qt.Key_Up, QtCore.Qt.Key_Down)]

    def key(self, event):
        k = int(event.key())
        if k == int(QtCore.Qt.Key_Escape):
            self.cancel()
        else:
            self._shift(1 if k == int(QtCore.Qt.Key_Up) else -1)

    def cancel(self):
        self.stop()
        if self.cancelled is not None:
            self.cancelled()

    def stopped(self):
        self.scene.remove()
        status("")
        for run in (self.timer.stop, self.viewport.unsetCursor, self.bar.hide,
                    self.bar.deleteLater, self.tag.hide, self.tag.deleteLater):
            try:
                run()
            except RuntimeError:            # the view is closed
                pass
        if self.closed is not None:
            self.closed()


def grid_spin(spin):
    """Settings of a step / size field of the grid (0: automatic)."""
    spin.setRange(0.0, 100000.0)
    spin.setDecimals(2)
    spin.setSingleStep(5.0)
    spin.setSuffix(" mm")
    spin.setSpecialValueText(tr("automatic"))


def style_bar(bar):
    """Look of a small bar laid over the 3D view."""
    pal = Gui.getMainWindow().palette()     # (the 3D view has its own, black)
    bar.setStyleSheet("#%s { background: %s; border: 1px solid %s; border-radius: 6px; "
                      "padding: 2px; }" % (bar.objectName(),
                                           pal.color(QtGui.QPalette.Window).name(),
                                           pal.color(QtGui.QPalette.Mid).name()))


def place_bar(widget, bar):
    """Top centre: docks laid over the view sit on its sides."""
    if widget is None:              # the mode is over
        return
    try:
        size = bar.sizeHint()
        width = min(size.width(), widget.width())
        bar.setGeometry(max(0, (widget.width() - width) // 2), 6, width, size.height())
        bar.raise_()
    except RuntimeError:            # already deleted
        pass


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
    cam = camera_node(view)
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
#  The sheet to draw on
# ----------------------------------------------------------------------
class Outline(object):
    """What GridView.show() needs to light up a sheet."""

    def __init__(self, lie):
        self.lie = lie

    def mesh(self):
        w, h = self.lie.width, self.lie.height
        if self.lie.curved:
            return self.lie.grid()
        return self.lie.points([(0, h), (w, h), (0, 0), (w, 0)]).reshape(2, 2, 3)

    def outline(self):
        m = self.mesh()
        return [list(m[0]) + list(m[1:, -1]) + list(m[-1, ::-1][1:]) + list(m[::-1, 0][1:])]


class SheetsInView(object):
    """The sheets of a document that can be drawn on in its 3D view, and
    those under the pointer. Read once: made again for each mode."""

    REACH_PX = 8

    def __init__(self, doc, but=None):
        self.but = but
        self.objs = [o for o in drawable_sheets(doc) if o.Name != but]
        self.state = self._state(self.objs)
        self.names = [o.Name for o in self.objs]
        self.labels = [o.Label for o in self.objs]
        self.supports = [sheet.support_of(o) for o in self.objs]
        self.pictures = {}

    @staticmethod
    def _state(objs):
        return [(o.Name, o.ImagePlane.Placement.toMatrix().A) for o in objs]

    def current(self, doc):
        """Itself, or read again when sheets came, went or moved."""
        now = [o for o in drawable_sheets(doc) if o.Name != self.but]
        return self if self._state(now) == self.state else SheetsInView(doc, self.but)

    def under(self, mode, pos):
        """Indexes of the sheets under the pointer, the best guess first:
        the nearest one with something drawn there (as far as it can be
        seen: not behind an opaque paper), then from near to far."""
        o, d = mode.sight(pos)
        found = support.under_ray(self.supports, tuple(o), tuple(d))
        out = [i for i, _xy in found]
        if len(found) > 1:
            side = mode.sight(QtCore.QPointF(pos.x() + self.REACH_PX, pos.y()))
            for i, xy in found:
                if self._drawn(i, xy, side):
                    out.remove(i)
                    out.insert(0, i)
                    break
                if model.paper_color(self.objs[i].Paper) is not None:
                    break
        return out

    def _drawn(self, i, xy, side):
        """Is something drawn on a sheet within reach of a point?"""
        if i not in self.pictures:
            self.pictures[i] = sheet._drawing_only(self.objs[i])
        img, lie = self.pictures[i], self.supports[i]
        if img.isNull():
            return False
        near = lie.hit(tuple(side[0]), tuple(side[1]), False)
        reach = abs(near[0] - xy[0]) + abs(near[1] - xy[1]) if near else 0.0
        reach = min(max(reach, 0.5), 0.05 * lie.width)
        kx, ky = img.width() / lie.width, img.height() / lie.height
        x0, y0 = int((xy[0] - reach) * kx), int((xy[1] - reach) * ky)
        size = max(1, int(round(2 * reach * kx))), max(1, int(round(2 * reach * ky)))
        spot = img.copy(x0, y0, *size)
        spot = spot.convertToFormat(QtGui.QImage.Format_ARGB32_Premultiplied).scaled(
            min(4, size[0]), min(4, size[1]), QtCore.Qt.IgnoreAspectRatio,
            QtCore.Qt.SmoothTransformation)
        return any(spot.pixelColor(x, y).alpha() > 4
                   for x in range(spot.width()) for y in range(spot.height()))


def drawable_sheets(doc):
    """Sheets shown in the 3D view (notebook pages are not in space)."""
    return [o for o in doc.findObjects("App::FeaturePython")
            if sheet.is_sheet(o) and o.ImagePlane is not None
            and sheet.notebook_of(o) is None and sheet.is_shown(o)]


class SheetPicker(ViewInput):
    """The sheet under the pointer lights up, a click takes it: done(obj).
    Tab or Shift + wheel: the next one below. cancelled(): Esc."""

    CLICK_PX = 6

    def __init__(self, doc, done, cancelled=None, prompt=None):
        ViewInput.__init__(self, doc)
        self.done, self.cancelled = done, cancelled
        self.sheets = SheetsInView(doc)
        self.found, self.turn = [], 0
        self.pos = self.start = None
        self.scene = GridView(self.view)
        self.tag = Tag(self.widget)
        self.bar = QtWidgets.QToolBar(self.widget)
        self.bar.setObjectName("CroquisPickBar")
        style_bar(self.bar)
        prompt = prompt or tr("Click the sheet to draw on")
        self.bar.addWidget(QtWidgets.QLabel(" " + prompt + " "))
        a = QAction("✕", self.bar)
        a.setToolTip(tr("Cancel") + " (Esc)")
        a.triggered.connect(lambda _c=False: self.cancel())
        self.bar.addAction(a)
        self.bar.show()
        self.resized()
        QtCore.QTimer.singleShot(0, self.resized)
        self.viewport.setCursor(QtCore.Qt.PointingHandCursor)
        status("Croquis: " + prompt + ". " + tr("Tab or Shift + wheel: the next one under the "
                                               "pointer. Esc cancels."))

    def resized(self):
        place_bar(self.widget, self.bar)

    def target(self):
        """Index of the sheet a click takes, or None."""
        return self.found[self.turn % len(self.found)] if self.found else None

    def _pick(self, pos):
        found = self.sheets.under(self, pos)
        if found != self.found:
            self.turn = 0
        self.found, self.pos = found, QtCore.QPointF(pos)
        self._highlight()

    def _highlight(self):
        i = self.target()
        if i is None:
            self.scene.show(None)
            self.tag.hide()
            return
        self.scene.show(Outline(self.sheets.supports[i]))
        text = self.sheets.labels[i]
        if len(self.found) > 1:
            text += "  (%d/%d, Tab)" % (self.turn % len(self.found) + 1, len(self.found))
        self.tag.show_at(self.pos, text)

    def next(self, n=1):
        if self.found:
            self.turn = (self.turn + n) % len(self.found)
            self._highlight()

    # --- input
    def hover(self, pos, mods):
        self._pick(pos)
        return bool(self.found)

    def press(self, pos, pressure, mods):
        self._pick(pos)
        self.start = QtCore.QPointF(pos)
        return bool(self.found)                 # beside the sheets: the view's

    def release(self, pos, pressure, mods):
        d = QtCore.QPointF(pos) - self.start
        i = self.target()
        if i is None or abs(d.x()) + abs(d.y()) > self.CLICK_PX:
            return
        name = self.sheets.names[i]
        self.stop()
        doc = App.listDocuments().get(self.doc_name)
        obj = doc.getObject(name) if doc is not None else None
        if obj is not None:
            self.done(obj)

    def wheel(self, event):
        if not event.modifiers() & QtCore.Qt.ShiftModifier or not self.found:
            return False
        d = event.angleDelta()
        n = d.y() or d.x()
        if n:
            self.next(-1 if n > 0 else 1)
        return True

    def wants_key(self, event):
        return int(event.key()) in (int(QtCore.Qt.Key_Escape), int(QtCore.Qt.Key_Tab))

    def key(self, event):
        if int(event.key()) == int(QtCore.Qt.Key_Tab):
            self.next()
        else:
            self.cancel()

    def cancel(self):
        self.stop()
        if self.cancelled is not None:
            self.cancelled()

    def stopped(self):
        global _picking
        if _picking is self:
            _picking = None
        self.scene.remove()
        status("")
        for run in (self.viewport.unsetCursor, self.bar.hide, self.bar.deleteLater,
                    self.tag.hide, self.tag.deleteLater):
            try:
                run()
            except RuntimeError:            # the view is closed
                pass


_picking = None


def picking():
    """The choice of a sheet in progress, or None."""
    return _picking


def pick_sheet(doc, back=None, done=None, prompt=None):
    """Choose in the 3D view the sheet to draw on, or to give to done(obj)
    (prompt: what is asked then). back: name of the sheet drawn on until
    now, taken again when the choice is cancelled."""
    global _picking
    end_move()
    if _picking is not None:
        _picking.stop()
    tools = _current.canvas if _current is not None else None
    if _current is not None:
        _current.stop()

    def cancelled():
        obj = doc.getObject(back)
        if obj is not None:
            draw(obj, tools)
    view = capture.view_3d(doc)
    show_view(view)
    _picking = SheetPicker(doc, done or (lambda obj: draw(obj, tools)),
                           cancelled if back is not None else None, prompt)
    view.graphicsView().setFocus()
    return _picking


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
        self.others = SheetsInView(obj.Document, but=obj.Name)
        self.away = None                # (position, sheet name) of a press on another sheet
        self.lit = None                 # index of the other sheet lit up
        self.scene = GridView(self.view)
        self.scene.set_lines([(line, False) for line in Outline(self.support).outline()])
        self.tag = Tag(self.widget)
        self.marks = Marks(self.view)
        self.lifted = None              # stroke or element left out of the picture: dragged
        data = self.canvas.sheet
        if self.canvas.tool not in TOOLS:
            self.canvas.set_tool("pencil")
        elif self.canvas.tool == "edit" and not (data.strokes or data.elements):
            self.canvas.set_tool(self.canvas.last_brush)        # nothing to edit: draw
        self.canvas.undo_stack.indexChanged.connect(self._edited)
        self.canvas.settingsChanged.connect(self._show_marks)   # selection, tool
        self.bar = self._toolbar()
        board.closing.connect(self.stop)
        self._show_marks()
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
        style_bar(bar)
        name = self.obj().Label
        a = QAction(name if len(name) <= 20 else name[:19] + "…", bar)
        a.setToolTip(tr("Draw on another sheet: click it in the 3D view, or press Tab to "
                        "choose among sheets one over the other"))
        a.triggered.connect(lambda _c=False: self.change_sheet())
        bar.addAction(a)
        a = QAction(QtGui.QIcon(icon("SheetOnGrid.svg")), tr("Sheet on the 3D grid"), bar)
        a.setToolTip(tr("Add a sheet on the 3D grid and go on drawing on it"))
        a.triggered.connect(lambda _c=False: self.add_sheet())
        bar.addAction(a)
        bar.addSeparator()
        for key in TOOLS:
            if key == "shape":
                btn = self.board.new_shape_button(bar)      # the whole button opens the
                btn.setPopupMode(QtWidgets.QToolButton.InstantPopup)    # list: for a pen
                bar.addWidget(btn)
            else:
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
        a = QAction(Gui.getIcon("Std_TransformManip"), tr("Move or rotate"), bar)
        a.setToolTip(tr("Move or rotate this sheet in space, then go on drawing on it"))
        a.setEnabled(not self.support.curved)
        a.triggered.connect(lambda _c=False: self.move_sheet())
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
        place_bar(self.widget, self.bar)

    def resized(self):
        self._place_bar()

    def obj(self):
        doc = App.listDocuments().get(self.doc_name)
        return doc.getObject(self.obj_name) if doc is not None else None

    def face(self):
        obj = self.obj()
        if obj is not None:
            face_sheet(obj)

    # --- another sheet
    def busy(self):
        return bool(self.path or getattr(self.canvas.handler, "busy", False))

    def change_sheet(self):
        doc = App.listDocuments().get(self.doc_name)
        if doc is not None and not self.busy():
            pick_sheet(doc, back=self.obj_name)

    def add_sheet(self):
        from . import commands
        if not self.busy():
            commands.sheet_on_grid()

    def move_sheet(self):
        obj = self.obj()
        if obj is not None and not self.busy():
            move(obj.Document, obj)

    def _other(self, pos):
        """Index of the sheet a click beside this one takes, or None."""
        if self.busy():
            return None
        fresh = self.others.current(App.getDocument(self.doc_name))
        if fresh is not self.others:
            self._light(None)
            self.others = fresh
        found = self.others.under(self, pos)
        return found[0] if found else None

    def _light(self, i, pos=None):
        if i != self.lit:
            self.lit = i
            self.scene.show(None if i is None else Outline(self.others.supports[i]))
            self.viewport.setCursor(QtCore.Qt.CrossCursor if i is None
                                    else QtCore.Qt.PointingHandCursor)
        if i is None:
            self.tag.hide()
        else:
            self.tag.show_at(pos, self.others.labels[i])

    def _filter(self, obj, event):
        """A click on another sheet goes to the view too (a drag there may
        turn it): only followed here."""
        taken = ViewInput._filter(self, obj, event)
        if self.away is not None and not taken and obj is self.viewport \
                and event.type() in RELEASE and event.button() == QtCore.Qt.LeftButton:
            (start, name), self.away = self.away, None
            d = QtCore.QPointF(event_pos(event)) - start
            if abs(d.x()) + abs(d.y()) <= SheetPicker.CLICK_PX:
                QtCore.QTimer.singleShot(0, lambda: self._go_to(name))
        return taken

    def _go_to(self, name):
        obj = self.obj()
        target = obj.Document.getObject(name) if obj is not None else None
        if self.active and target is not None:
            Gui.Selection.clearSelection()      # the view selected it as well
            draw(target, self.canvas)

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

    def _taken(self, pos):
        """Sheet point a press takes: on the sheet, or on a control point of
        the edited stroke, which may lie beside it."""
        xy = self._sheet_point(pos)
        editing = self.canvas.tool == "edit" and self.canvas.selection() is not None
        if xy is None and editing:
            off = self._sheet_point(pos, inside=False)
            if off is not None:
                self._set_reach(pos, off)
                if self.canvas.handler.grabs(self._widget(off)):
                    return off
        return xy

    def _set_reach(self, pos, xy):
        """Pick distances are in pixels of this view, not of the board."""
        spans = []
        for dx, dy in ((8, 0), (0, 8)):
            p = self._sheet_point(QtCore.QPointF(pos.x() + dx, pos.y() + dy), inside=False)
            if p is not None:
                spans.append(((p[0] - xy[0]) ** 2 + (p[1] - xy[1]) ** 2) ** 0.5 / 8.0)
        if spans and min(spans) > 0:
            mm = (spans[0] * spans[-1]) ** 0.5
            self.canvas.reach = mm * self.canvas.scale * self.canvas.zoom

    def press(self, pos, pressure, mods):
        xy = self._taken(pos)
        self.away = None
        if xy is None:
            i = self._other(pos)
            if i is not None:
                self.away = QtCore.QPointF(pos), self.others.names[i]
        if xy is None or self.canvas.tool not in TOOLS:
            return False
        self._light(None)
        self.path = [xy]
        self.last = xy
        self._set_reach(pos, xy)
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
        elif self._taken(pos) is None:
            self._light(self._other(pos), pos)
        else:
            self._light(None)
        return False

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
        if self.canvas.tool == "edit":
            flat = []                       # not the way of the pen
            self._lift()
            self._show_marks()
        if stroke is not None:
            flat = [(p[0], p[1]) for p in stroke.points]
            if stroke.kind == "vector" and len(flat) >= 4:
                flat = [(p[0], p[1]) for p in geom.sample_chain(flat, 1.0)]
        self.overlay.set(self.support.points(flat) if len(flat) > 1 else [], self._color())

    def _lift(self):
        """What is dragged leaves its old place in the picture."""
        busy = self.canvas.handler.busy and len(self.path) > 1
        lifted = self.canvas.selection() if busy else None
        if lifted is not self.lifted:
            self.lifted = lifted
            obj = self.obj()
            if obj is not None:
                sheet.preview_image(obj, self.board.sheet,
                                    hidden=() if lifted is None else (id(lifted),))

    def _show_marks(self):
        """Outline and control points of the selected stroke."""
        if not self.active:
            return
        lines, main, second = [], [], []
        if self.canvas.tool == "edit" and self.canvas.selection() is not None:
            lines, main, second = self.canvas.handler.marks()
        if self.support.curved:             # they follow the surface
            lines = [[(a[0] + (b[0] - a[0]) * i / 16.0, a[1] + (b[1] - a[1]) * i / 16.0)
                      for a, b in zip(line, line[1:]) for i in range(17)] for line in lines]
        self.marks.set([self.support.points(line) for line in lines],
                       self.support.points(main) if main else (),
                       self.support.points(second) if second else ())

    def _edited(self, *_a):
        """A stroke added, undone...: at once in the 3D view."""
        if not self.active:
            return
        obj = self.obj()
        if obj is not None:
            self.board.stop_pending_preview()
            self.lifted = None
            sheet.preview_image(obj, self.board.sheet)
            self._show_marks()

    # --- keys
    def wants_key(self, event):
        from .canvas.view import _TOOL_KEYS
        k, mods = int(event.key()), event.modifiers()
        if mods & QtCore.Qt.ControlModifier:
            return k in (int(QtCore.Qt.Key_Z), int(QtCore.Qt.Key_Y))
        if mods & QtCore.Qt.AltModifier:
            return False
        if k in (int(QtCore.Qt.Key_Escape), int(QtCore.Qt.Key_Tab),
                 int(QtCore.Qt.Key_BracketLeft),
                 int(QtCore.Qt.Key_BracketRight)):
            return True
        if k in (int(QtCore.Qt.Key_Return), int(QtCore.Qt.Key_Enter),
                 int(QtCore.Qt.Key_Backspace)):
            if self.canvas.tool != "edit":
                return bool(getattr(self.canvas.handler, "busy", False))
        if k in (int(QtCore.Qt.Key_Delete), int(QtCore.Qt.Key_Backspace)):
            return self.canvas.tool == "edit"       # never the objects of the document
        return _TOOL_KEYS.get(k) in TOOLS

    def key(self, event):
        if int(event.key()) == int(QtCore.Qt.Key_Escape) \
                and not getattr(self.canvas.handler, "busy", False) \
                and self.canvas.selection() is None:
            self.stop()
            return
        if int(event.key()) == int(QtCore.Qt.Key_Tab):
            self.change_sheet()
            return
        self.canvas.keyPressEvent(event)
        self._show()

    def stopped(self):
        global _current
        if _current is self:
            _current = None
        sheet.set_drawing(self.doc_name, self.obj_name, False)
        self.overlay.remove()
        self.scene.remove()
        self.marks.remove()
        self.canvas.reach = 1.0
        status("")
        for run in (self.tag.hide, self.tag.deleteLater,
                    lambda: self.canvas.settingsChanged.disconnect(self._show_marks),
                    lambda: self.canvas.undo_stack.indexChanged.disconnect(self._edited),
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


def draw(obj, tools=None):
    """Draw on a sheet in the 3D view (its board opens in its tab). tools:
    canvas whose tool, colour and settings go on, from sheet to sheet."""
    global _current
    end_move()
    if _picking is not None:
        _picking.stop()
    if _current is not None:
        _current.stop()
    if not sheet.is_shown(obj):
        sheet.set_shown(obj, True)
    view = capture.view_3d(obj.Document)
    board = sheet.board_of(obj)
    if board is None:
        mdi = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
        mdi.setUpdatesEnabled(False)            # its tab does not flash over the view
        try:
            board = sheet.open_board(obj)
            show_view(view)
        finally:
            mdi.setUpdatesEnabled(True)
    else:
        show_view(view)
    if tools is not None and tools is not board.canvas:
        try:
            board.canvas.take_tool_from(tools)
        except RuntimeError:                    # its board was closed meanwhile
            pass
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


# ----------------------------------------------------------------------
#  Moving a sheet, or any object
# ----------------------------------------------------------------------
class Moving(object):
    """FreeCAD's Transform tool at work. When it ends (OK, Cancel, Esc), the
    drawing it interrupted goes on. back: (sheet name, canvas) or None."""

    def __init__(self, doc, back):
        self.doc_name, self.back = doc.Name, back
        Gui.addDocumentObserver(self)

    def slotResetEdit(self, vobj):
        if vobj.Object.Document.Name == self.doc_name:
            QtCore.QTimer.singleShot(0, self._ended)    # once FreeCAD is done with it

    def slotDeletedDocument(self, gdoc):
        if gdoc.Document.Name == self.doc_name:
            self.forget()

    def _ended(self):
        if _moving is not self:
            return
        self.forget()
        doc = App.ActiveDocument
        if self.back is None or doc is None or doc.Name != self.doc_name:
            return
        obj = doc.getObject(self.back[0])
        if obj is not None:
            draw(obj, self.back[1])

    def forget(self):
        """Leave the Transform tool alone: nothing follows it."""
        global _moving
        if _moving is self:
            _moving = None
            Gui.removeDocumentObserver(self)

    def finish(self):
        """End the tool, what was moved stays there."""
        if self.doc_name in App.listDocuments():
            Gui.getDocument(self.doc_name).resetEdit()


_moving = None


def moving():
    """The Transform tool started from Croquis, or None."""
    return _moving


def end_move():
    """End a move in progress without going back to the drawing."""
    if _moving is not None:
        mode = _moving
        mode.forget()
        mode.finish()


def move(doc, obj=None):
    """FreeCAD's Transform tool on a flat sheet (its image plane), or on the
    selection when obj is None. False: that cannot be moved."""
    global _moving
    end_move()
    if _picking is not None:
        _picking.stop()
    back = None
    if _current is not None:
        if _current.doc_name == doc.Name:
            back = _current.obj_name, _current.canvas
        _current.stop()                 # it takes the mouse
    show_view(capture.view_3d(doc))
    gdoc = Gui.getDocument(doc.Name)
    _moving = Moving(doc, back)
    if obj is None:
        Gui.runCommand("Std_TransformManip")
    else:
        if not sheet.is_shown(obj):
            sheet.set_shown(obj, True)
        Gui.Selection.clearSelection()          # its highlight would hide the drawing
        gdoc.setEdit(obj.ImagePlane, 1)         # 1: Transform
    if gdoc.getInEdit() is None:
        _moving._ended()
        return False
    return True
