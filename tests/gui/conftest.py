# SPDX-License-Identifier: LGPL-2.1-or-later
"""GUI smoke tests: run with the FreeCAD GUI binary (tests/run_all.sh gui),
offscreen locally, under xvfb in the CI."""

import time

import pytest

App = pytest.importorskip("FreeCAD", reason="runs inside FreeCAD (tests/run_in_freecad.py)")
if not App.GuiUp:
    pytest.skip("needs the FreeCAD GUI", allow_module_level=True)

import FreeCADGui as Gui  # noqa: E402

# Camera animations (standard views, fit all) run on a timer with a real
# display and would move the camera behind the tests' back: off in the
# isolated test profile
App.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("UseNavigationAnimations",
                                                                 False)


def qt():
    from PySide import QtCore, QtGui, QtWidgets
    try:
        from PySide6 import QtTest
    except ImportError:
        from PySide2 import QtTest
    return QtCore, QtGui, QtWidgets, QtTest


@pytest.fixture
def doc():
    d = App.newDocument("CroquisGui")
    name = d.Name
    yield d
    from freecad.croquis import sheet
    sheet.close_all_boards()
    if name in App.listDocuments():
        App.closeDocument(name)


@pytest.fixture
def croquis_wb():
    Gui.activateWorkbench("CroquisWorkbench")
    yield
    Gui.activateWorkbench("CroquisWorkbench")


def process(n=3):
    QtCore, _g, QtWidgets, _t = qt()
    for _ in range(n):
        QtWidgets.QApplication.processEvents()


def settle(seconds=0.25):
    """Let FreeCAD's own delayed reactions to a selection happen: about
    100 ms later FreeCAD 1.1 brings the 3D view before an open board."""
    end = time.time() + seconds
    while time.time() < end:
        process(1)
        time.sleep(0.005)
