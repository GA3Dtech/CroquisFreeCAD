# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - screen capture of a region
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
screen.py (Croquis) - screen capture of a region, from inside FreeCAD:
the screen is frozen into a picture, the user drags a rectangle over it
(Escape or right click cancels), the cropped picture goes to the caller.

The whole desktop is grabbed through Qt (X11, Windows, macOS with the
screen recording permission). Where the system refuses it (Wayland: the
grab comes back empty or black), only FreeCAD's own window is offered,
which still covers TechDraw pages, spreadsheets and dialogs of FreeCAD.
Nothing leaves the computer: the picture only goes to the board or a
notebook page.
"""

from .qt import QtCore, QtGui, QtWidgets

MIN_SIZE = 4          # smaller drags are clicks: nothing captured


def _main_window():
    try:
        import FreeCADGui as Gui
        return Gui.getMainWindow()
    except Exception:
        return None


def grab_desktop():
    """(picture, geometry): every screen side by side in the virtual
    desktop, picture in device pixels, geometry in logical pixels; (None,
    None) when nothing can be grabbed."""
    screens = QtGui.QGuiApplication.screens()
    if not screens:
        return None, None
    geom = QtCore.QRect()
    for sc in screens:
        geom = geom.united(sc.geometry())
    ratio = max(sc.devicePixelRatio() for sc in screens)
    img = QtGui.QImage(int(geom.width() * ratio), int(geom.height() * ratio),
                       QtGui.QImage.Format_RGB32)
    img.fill(QtGui.QColor(0, 0, 0))
    p = QtGui.QPainter(img)
    try:
        for sc in screens:
            pix = sc.grabWindow(0)
            if pix.isNull():
                continue
            g = sc.geometry()
            target = QtCore.QRectF((g.x() - geom.x()) * ratio, (g.y() - geom.y()) * ratio,
                                   g.width() * ratio, g.height() * ratio)
            p.drawPixmap(target, pix, QtCore.QRectF(pix.rect()))
    finally:
        p.end()
    return img, geom


def looks_empty(img):
    """True when a grab holds a single colour (refused by the system)."""
    if img is None or img.isNull():
        return True
    small = img.scaled(32, 32, QtCore.Qt.IgnoreAspectRatio, QtCore.Qt.FastTransformation)
    first = small.pixel(0, 0)
    return all(small.pixel(x, y) == first for y in range(32) for x in range(32))


def grab_freecad():
    """(picture, geometry) of FreeCAD's main window."""
    mw = _main_window()
    if mw is None:
        return None, None
    pix = mw.grab()
    top_left = mw.mapToGlobal(QtCore.QPoint(0, 0))
    return pix.toImage(), QtCore.QRect(top_left, mw.size())


def grab():
    """(picture, geometry, whole desktop?): the desktop, else FreeCAD."""
    img, geom = grab_desktop()
    if not looks_empty(img):
        return img, geom, True
    img, geom = grab_freecad()
    return img, geom, False


class RegionPicker(QtWidgets.QWidget):
    """Frameless window over `geometry` showing the frozen `picture`,
    dimmed outside the rectangle being dragged. `done(image or None)` is
    called once: the crop at the picture's resolution, or None when
    cancelled."""

    def __init__(self, picture, geometry, done, hint=""):
        QtWidgets.QWidget.__init__(self, None, QtCore.Qt.FramelessWindowHint
                                   | QtCore.Qt.WindowStaysOnTopHint | QtCore.Qt.Tool)
        self.picture = picture
        self.done = done
        self.hint = hint
        self.start = None
        self.rect = QtCore.QRect()
        self.finished = False
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.setCursor(QtCore.Qt.CrossCursor)
        self.setMouseTracking(True)
        self.setGeometry(geometry)

    def _ratio(self):
        return self.picture.width() / float(max(1, self.width()))

    def _rect(self, a, b):
        """Rectangle between two points, b excluded (a drag of 80 px is 80
        px wide)."""
        return QtCore.QRect(min(a.x(), b.x()), min(a.y(), b.y()),
                            abs(b.x() - a.x()), abs(b.y() - a.y()))

    def crop(self, rect):
        """Part of the picture under a widget rectangle."""
        k = self._ratio()
        r = QtCore.QRect(int(round(rect.x() * k)), int(round(rect.y() * k)),
                         int(round(rect.width() * k)), int(round(rect.height() * k)))
        return self.picture.copy(r.intersected(self.picture.rect()))

    def _finish(self, img):
        if self.finished:
            return
        self.finished = True
        self.close()
        self.done(img)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.drawImage(QtCore.QRectF(self.rect_all()), self.picture,
                    QtCore.QRectF(self.picture.rect()))
        shade = QtGui.QColor(0, 0, 0, 110)
        for r in self._outside():
            p.fillRect(r, shade)
        if not self.rect.isEmpty():
            p.setPen(QtGui.QPen(QtGui.QColor(60, 140, 230), 2))
            p.drawRect(self.rect.adjusted(0, 0, -1, -1))
            k = self._ratio()
            label = "%d x %d" % (round(self.rect.width() * k), round(self.rect.height() * k))
            self._label(p, label, self.rect.bottomLeft() + QtCore.QPoint(4, 18))
        elif self.hint:
            self._label(p, self.hint, QtCore.QPoint(16, 28))
        p.end()

    def _label(self, p, text, pos):
        fm = p.fontMetrics()
        box = QtCore.QRect(pos.x() - 4, pos.y() - fm.ascent() - 3,
                           fm.horizontalAdvance(text) + 8 if hasattr(fm, "horizontalAdvance")
                           else fm.width(text) + 8, fm.height() + 6)
        p.fillRect(box, QtGui.QColor(30, 30, 30, 200))
        p.setPen(QtGui.QColor(255, 255, 255))
        p.drawText(pos, text)

    def _outside(self):
        """Up to four rectangles around the selection (all when none)."""
        w, h, r = self.width(), self.height(), self.rect
        if r.isEmpty():
            return [self.rect_all()]
        return [QtCore.QRect(0, 0, w, r.top()),
                QtCore.QRect(0, r.bottom() + 1, w, h - r.bottom() - 1),
                QtCore.QRect(0, r.top(), r.left(), r.height()),
                QtCore.QRect(r.right() + 1, r.top(), w - r.right() - 1, r.height())]

    def rect_all(self):
        return QtCore.QRect(0, 0, self.width(), self.height())

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.RightButton:
            self._finish(None)
            return
        if event.button() == QtCore.Qt.LeftButton:
            self.start = _pos(event)
            self.rect = QtCore.QRect(self.start, self.start)
            self.update()

    def mouseMoveEvent(self, event):
        if self.start is not None:
            self.rect = self._rect(self.start, _pos(event))
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != QtCore.Qt.LeftButton or self.start is None:
            return
        self.rect = self._rect(self.start, _pos(event))
        self.start = None
        if self.rect.width() < MIN_SIZE or self.rect.height() < MIN_SIZE:
            self.rect = QtCore.QRect()
            self.update()
            return
        crop = self.crop(self.rect)
        crop.setDevicePixelRatio(self._ratio())        # its size on screen
        self._finish(crop)

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key_Escape:
            self._finish(None)

    def closeEvent(self, event):
        if not self.finished:           # closed by the window manager
            self.finished = True
            self.done(None)
        QtWidgets.QWidget.closeEvent(self, event)


def _pos(event):
    p = event.position() if hasattr(event, "position") else event.pos()
    return QtCore.QPoint(int(p.x()), int(p.y()))


def pick_region(done, hide_freecad=False, hint=""):
    """Grab the screen, let the user drag a rectangle, then call
    done(image or None, whole_desktop). hide_freecad: FreeCAD's window is
    minimized during the grab, to capture what is behind it."""
    mw = _main_window()

    def go():
        img, geom, whole = grab()
        if hide_freecad and mw is not None:           # FreeCAD back as it was
            if getattr(pick_region, "was_maximized", False):
                mw.showMaximized()
            else:
                mw.showNormal()
        if img is None:
            done(None, False)
            return
        picker = RegionPicker(img, geom, lambda crop: done(crop, whole), hint)
        picker.show()
        picker.raise_()
        picker.activateWindow()
        picker.setFocus()
        pick_region.picker = picker            # kept alive while shown

    if hide_freecad and mw is not None:
        pick_region.was_maximized = mw.isMaximized()
        mw.showMinimized()
        QtCore.QTimer.singleShot(400, go)      # let the window manager hide it
    else:
        go()
