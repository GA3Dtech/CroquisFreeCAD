# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - settings and preference page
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
prefs.py (Croquis) - every setting of the workbench in one place
(parameter group Mod/Croquis), plus the "Croquis" page of Edit > Preferences.

Modules read settings through get() / put() with the keys defined in
DEFAULTS, never with their own ParamGet calls, so the preference page always
shows every setting.
"""

import FreeCAD as App

from .i18n import LANGUAGES, tr, tr_data

PARAM_PATH = "User parameter:BaseApp/Preferences/Mod/Croquis"

# key -> default value (its type selects the parameter accessor)
DEFAULTS = {
    "Language": "auto",
    "SheetFormat": "view",          # "view" (3D view proportions) or a model.FORMATS key
    "SheetDpi": 150,
    "SheetPaper": "transparent",    # key of model.PAPERS
    "SheetPlane": "camera",         # camera / XY / XZ / YZ
    "SheetBackground": "guide_edges",  # none / guide_edges / guide_wireframe /
                                       # guide_shaded (3D guide, not exported) / picture
    "SheetWidth": 300.0,            # custom size, mm
    "SheetHeight": 200.0,
    "PressureCurve": 1.0,           # exponent applied to tablet pressure
    "MouseSpeedPressure": True,     # mouse: fast stroke = thinner, lighter
    "Smoothing": 4,                 # input stabilizer, 0 = raw input
    "UseQmlPanels": True,           # QML panels (else classic widgets)
    "CaptureFactor": "1",           # 3D view capture: view size x factor
    "CaptureBackground": "current",  # current / white / transparent
    "CaptureHideSheets": True,
    "LiveUpdate": True,             # the 3D view follows the board after each change
    "FaceGuide": "shaded",          # Sketch on a face: none / edges / wireframe / shaded
    "ScreenCaptureHideFreeCAD": False,  # Screen capture: FreeCAD minimized during the grab
    "DrawInSpace": False,           # experimental: sheet from a line, curved sheets
    "SeeBelow": True,               # light table of the board: on
    "SeeSketches": True,            # ... shows the sheets under the sheet
    "SeeModel": True,               # ... and the model
    "SeeFront": False,              # ... also what lies before the sheet
    "SeeStrength": 70,              # ... this clearly, %
    "GridShape": "box",             # Sheet on the 3D grid: box, or X / Y / Z (cylinder)
    "GridStep": 0.0,                # mm between its lines, 0 = automatic
    "GridSize": 0.0,                # mm, 0 = around the model
}

SEE_MIN = 20            # %, fainter than that the light table shows nothing


def _grp():
    return App.ParamGet(PARAM_PATH)


def get(key):
    default = DEFAULTS[key]
    g = _grp()
    try:
        if isinstance(default, bool):
            return g.GetBool(key, default)
        if isinstance(default, int):
            return g.GetInt(key, default)
        if isinstance(default, float):
            return g.GetFloat(key, default)
        return g.GetString(key, default)
    except Exception:
        return default


def put(key, value):
    default = DEFAULTS[key]
    g = _grp()
    if isinstance(default, bool):
        g.SetBool(key, bool(value))
    elif isinstance(default, int):
        g.SetInt(key, int(value))
    elif isinstance(default, float):
        g.SetFloat(key, float(value))
    else:
        g.SetString(key, value or "")


# ----------------------------------------------------------------------
#  Preference page (Edit > Preferences > Croquis)
# ----------------------------------------------------------------------
def _qt():
    try:
        from PySide import QtWidgets
    except ImportError:
        from PySide6 import QtWidgets
    return QtWidgets


def fill_sheet_combos(fmt, dpi, paper, plane):
    """Fill the combo boxes shared by the preference page and the
    "New sheet" dialog (data = stored key)."""
    from . import model
    fmt.addItem(tr("Size of the 3D view"), "view")
    for key, label, _w, _h in model.FORMATS:
        fmt.addItem(tr_data(label), key)
    for value in model.DPIS:
        dpi.addItem(tr("{dpi} dpi").format(dpi=value), value)
    for key, label, _color in model.PAPERS:
        paper.addItem(tr_data(label), key)
    plane.addItem(tr("Camera orientation"), "camera")
    plane.addItem(tr("XY (top)"), "XY")
    plane.addItem(tr("XZ (front)"), "XZ")
    plane.addItem(tr("YZ (side)"), "YZ")


def select_data(combo, value):
    i = combo.findData(value)
    combo.setCurrentIndex(i if i >= 0 else 0)


class PreferencePage(object):
    """FreeCAD Python preference page: `form` + loadSettings / saveSettings."""

    def __init__(self, parent=None):
        QtWidgets = _qt()
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(tr("General"))
        lay = QtWidgets.QVBoxLayout(self.form)

        # --- interface
        g = QtWidgets.QGroupBox(tr("Interface"))
        f = QtWidgets.QFormLayout(g)
        self.language = QtWidgets.QComboBox()
        self.language.addItem(tr("Same as FreeCAD"), "auto")
        for code, name in LANGUAGES:
            self.language.addItem(name, code)
        f.addRow(tr("Language:"), self.language)
        self.use_qml = QtWidgets.QCheckBox(tr("Use QML panels"))
        self.use_qml.setToolTip(
            tr("Off: every panel uses classic widgets (same functions). Useful when "
               "Qt Quick is missing or draws badly on this system."))
        f.addRow(self.use_qml)
        note = QtWidgets.QLabel(tr("Language changes apply after restarting FreeCAD."))
        note.setWordWrap(True)
        note.setStyleSheet("color: gray;")
        f.addRow(note)
        lay.addWidget(g)

        # --- new sheets
        g = QtWidgets.QGroupBox(tr("New sheets"))
        f = QtWidgets.QFormLayout(g)
        self.fmt = QtWidgets.QComboBox()
        self.dpi = QtWidgets.QComboBox()
        self.paper = QtWidgets.QComboBox()
        self.plane = QtWidgets.QComboBox()
        fill_sheet_combos(self.fmt, self.dpi, self.paper, self.plane)
        f.addRow(tr("Format:"), self.fmt)
        f.addRow(tr("Resolution:"), self.dpi)
        f.addRow(tr("Paper:"), self.paper)
        f.addRow(tr("Image plane:"), self.plane)
        lay.addWidget(g)

        # --- 3D view
        g = QtWidgets.QGroupBox(tr("3D view"))
        f = QtWidgets.QFormLayout(g)
        self.live = QtWidgets.QCheckBox(tr("Update the 3D view after each change on the board"))
        self.live.setToolTip(tr("The image plane follows the drawing a moment after each "
                                "stroke; the document is written when the board closes, on "
                                "Update 3D and when the document is saved."))
        f.addRow(self.live)
        self.face_guide = QtWidgets.QComboBox()
        for key, label in (("shaded", tr("Shaded")), ("wireframe", tr("Wireframe")),
                           ("edges", tr("Edges (black on white)")), ("none", tr("None"))):
            self.face_guide.addItem(label, key)
        f.addRow(tr("Sketch on a face, 3D guide:"), self.face_guide)
        lay.addWidget(g)

        # --- light table
        g = QtWidgets.QGroupBox(tr("See what is below"))
        f = QtWidgets.QFormLayout(g)
        self.see_below = QtWidgets.QCheckBox(tr("See through the sheet on the drawing board"))
        self.see_sketches = QtWidgets.QCheckBox(tr("Sketches below"))
        self.see_model = QtWidgets.QCheckBox(tr("Model below"))
        self.see_front = QtWidgets.QCheckBox(tr("In front of the sheet too"))
        self.see_strength = QtWidgets.QSpinBox()
        self.see_strength.setRange(SEE_MIN, 100)
        self.see_strength.setSuffix(" %")
        for w in (self.see_below, self.see_sketches, self.see_model, self.see_front):
            f.addRow(w)
        f.addRow(tr("Strength:"), self.see_strength)
        lay.addWidget(g)

        # --- 3D grid
        from . import view3d
        g = QtWidgets.QGroupBox(tr("Sheet on the 3D grid"))
        f = QtWidgets.QFormLayout(g)
        self.grid_shape = QtWidgets.QComboBox()
        for key, label in view3d.grid_shapes():
            self.grid_shape.addItem(label, key)
        f.addRow(tr("Shape:"), self.grid_shape)
        self.grid_step, self.grid_size = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
        for spin in (self.grid_step, self.grid_size):
            view3d.grid_spin(spin)
        f.addRow(tr("Step:"), self.grid_step)
        f.addRow(tr("Size:"), self.grid_size)
        lay.addWidget(g)

        # --- screen capture
        g = QtWidgets.QGroupBox(tr("Screen capture"))
        f = QtWidgets.QFormLayout(g)
        self.hide_freecad = QtWidgets.QCheckBox(tr("Hide FreeCAD while capturing the screen"))
        self.hide_freecad.setToolTip(tr("To capture another application behind FreeCAD's "
                                        "window. Off: FreeCAD stays visible (TechDraw pages, "
                                        "spreadsheets, 3D view)."))
        f.addRow(self.hide_freecad)
        lay.addWidget(g)

        # --- experimental functions
        g = QtWidgets.QGroupBox(tr("Experimental"))
        f = QtWidgets.QFormLayout(g)
        self.space = QtWidgets.QCheckBox(tr("Drawing in space (experimental)"))
        self.space.setToolTip(tr(
            "Adds the commands Sheet from a line, Curved sheet, "
            "Strokes to 3D curves and Curved sheet to surface."))
        f.addRow(self.space)
        note = QtWidgets.QLabel(tr(
            "Still being tested: these functions may change or misbehave. Turning them off "
            "hides their commands; existing sheets stay as they are."))
        note.setWordWrap(True)
        note.setStyleSheet("color: gray;")
        f.addRow(note)
        lay.addWidget(g)

        # --- input
        g = QtWidgets.QGroupBox(tr("Pen input"))
        f = QtWidgets.QFormLayout(g)
        self.curve = QtWidgets.QDoubleSpinBox()
        self.curve.setRange(0.2, 5.0)
        self.curve.setSingleStep(0.1)
        self.curve.setDecimals(1)
        self.curve.setToolTip(
            tr("Exponent applied to the tablet pressure: above 1 a harder press is "
               "needed, below 1 a light touch already gives a dark stroke."))
        f.addRow(tr("Pressure curve:"), self.curve)
        self.speed = QtWidgets.QCheckBox(
            tr("With a mouse, simulate pressure from speed (fast stroke = thinner)"))
        f.addRow(self.speed)
        self.smoothing = QtWidgets.QSpinBox()
        self.smoothing.setRange(0, 10)
        self.smoothing.setToolTip(tr("Steadies the hand: 0 keeps the raw input."))
        f.addRow(tr("Stroke smoothing:"), self.smoothing)
        lay.addWidget(g)
        lay.addStretch(1)
        self._keep_wheel()

    def _keep_wheel(self):
        """Scrolling the page must not change the values under the pointer."""
        from .qt import QtCore
        QtWidgets = _qt()

        class Guard(QtCore.QObject):
            def eventFilter(self, w, event):
                if event.type() != QtCore.QEvent.Wheel or w.hasFocus():
                    return False
                event.ignore()                  # the page scrolls instead
                return True

        self._wheel = Guard(self.form)
        for kind in (QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox):
            for w in self.form.findChildren(kind):
                w.setFocusPolicy(QtCore.Qt.StrongFocus)
                w.installEventFilter(self._wheel)

    def loadSettings(self):
        select_data(self.language, get("Language"))
        self.use_qml.setChecked(get("UseQmlPanels"))
        select_data(self.fmt, get("SheetFormat"))
        select_data(self.dpi, get("SheetDpi"))
        select_data(self.paper, get("SheetPaper"))
        select_data(self.plane, get("SheetPlane"))
        self.curve.setValue(get("PressureCurve"))
        self.speed.setChecked(get("MouseSpeedPressure"))
        self.smoothing.setValue(get("Smoothing"))
        self.live.setChecked(get("LiveUpdate"))
        select_data(self.face_guide, get("FaceGuide"))
        self.hide_freecad.setChecked(get("ScreenCaptureHideFreeCAD"))
        self.space.setChecked(get("DrawInSpace"))
        self.see_below.setChecked(get("SeeBelow"))
        self.see_sketches.setChecked(get("SeeSketches"))
        self.see_model.setChecked(get("SeeModel"))
        self.see_front.setChecked(get("SeeFront"))
        self.see_strength.setValue(get("SeeStrength"))
        select_data(self.grid_shape, get("GridShape"))
        self.grid_step.setValue(get("GridStep"))
        self.grid_size.setValue(get("GridSize"))

    def saveSettings(self):
        put("Language", self.language.currentData())
        put("UseQmlPanels", self.use_qml.isChecked())
        put("SheetFormat", self.fmt.currentData())
        put("SheetDpi", self.dpi.currentData())
        put("SheetPaper", self.paper.currentData())
        put("SheetPlane", self.plane.currentData())
        put("PressureCurve", self.curve.value())
        put("MouseSpeedPressure", self.speed.isChecked())
        put("Smoothing", self.smoothing.value())
        put("LiveUpdate", self.live.isChecked())
        put("FaceGuide", self.face_guide.currentData())
        put("ScreenCaptureHideFreeCAD", self.hide_freecad.isChecked())
        put("SeeBelow", self.see_below.isChecked())
        put("SeeSketches", self.see_sketches.isChecked())
        put("SeeModel", self.see_model.isChecked())
        put("SeeFront", self.see_front.isChecked())
        put("SeeStrength", self.see_strength.value())
        put("GridShape", self.grid_shape.currentData())
        put("GridStep", self.grid_step.value())
        put("GridSize", self.grid_size.value())
        if self.space.isChecked() != get("DrawInSpace"):
            put("DrawInSpace", self.space.isChecked())
            from . import commands
            commands.refresh_workbench()


def register():
    import FreeCADGui as Gui
    Gui.addPreferencePage(PreferencePage, "Croquis")
