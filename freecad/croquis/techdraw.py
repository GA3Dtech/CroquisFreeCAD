# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Croquis - sheets on TechDraw pages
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
techdraw.py (Croquis) - a sheet shown on a TechDraw page, kept up to date.

The view is a plain TechDraw::DrawViewImage: its picture is a copy of the
sheet's render held in ImageIncluded (a file included in the document), so
the page shows it in a FreeCAD without the addon and after the file is
moved. Two dynamic properties tie it to the sheet: CroquisSheet (link) and
CroquisScale (size on the page / size of the sheet). Every time the sheet
writes its image plane, its views get the new picture (sheet.update_image).

TechDraw draws a bitmap at one scene unit per pixel times Scale, with ten
scene units per millimetre and no regard for the picture's DPI: Scale is
computed from the pixel width so the sheet has its size in mm x
CroquisScale on the page.
"""

import os
import shutil
import tempfile

import FreeCAD as App

SHEET_PROP = "CroquisSheet"
SCALE_PROP = "CroquisScale"
UNITS_PER_MM = 10.0       # TechDraw scene units per millimetre (Rez factor)

# Default page template, first found (FreeCAD 1.1 / 26.3, then 27.1 layout)
TEMPLATE_CANDIDATES = [
    "Default_Template_A4_Landscape.svg",
    "A4_Landscape_ISO5457_minimal.svg",
    "A4_Landscape_ISO5457_advanced.svg",
    "A4_blank_landscape.svg",
]


def available():
    try:
        import TechDraw  # noqa: F401
    except ImportError:
        return False
    return True


def is_view(obj):
    return getattr(obj, "TypeId", "") == "TechDraw::DrawViewImage" \
        and hasattr(obj, SHEET_PROP)


def is_page(obj):
    return getattr(obj, "TypeId", "") == "TechDraw::DrawPage"


def views_of(sheet):
    """TechDraw views showing the sheet."""
    return [o for o in getattr(sheet, "InList", [])
            if is_view(o) and getattr(o, SHEET_PROP) is sheet]


def page_of(view):
    for o in getattr(view, "InList", []):
        if is_page(o):
            return o
    return None


def default_template():
    """Path of the page template: the TechDraw preference when set, else
    an A4 landscape template shipped with FreeCAD, else None."""
    g = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Files")
    pref = g.GetString("TemplateFile", "")
    if pref and os.path.isfile(pref):
        return pref
    root = os.path.join(App.getResourceDir(), "Mod", "TechDraw", "Templates")
    found = {}
    for folder, _dirs, files in os.walk(root):
        for name in files:
            if name in TEMPLATE_CANDIDATES and name not in found:
                found[name] = os.path.join(folder, name)
    for name in TEMPLATE_CANDIDATES:
        if name in found:
            return found[name]
    return None


def new_page(doc, template=None, label=None):
    """New TechDraw page with a template (inside the caller's transaction)."""
    import TechDraw  # noqa: F401  (registers the TechDraw types)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    if label:
        page.Label = label
    path = template or default_template()
    if path:
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = path
        page.Template = tmpl
    return page


def page_size(page):
    """(width, height) of the page in mm (A4 landscape without template)."""
    tmpl = getattr(page, "Template", None)
    try:
        return float(tmpl.Width.Value), float(tmpl.Height.Value)
    except AttributeError:
        return 297.0, 210.0


FIT_MARGIN = 0.85         # share of the page a fitted sheet may cover


def fit_scale(sheet, page):
    """Largest scale up to 1 at which the sheet fits on the page."""
    w, h = page_size(page)
    sw, sh = float(sheet.SheetWidth.Value), float(sheet.SheetHeight.Value)
    return min(1.0, FIT_MARGIN * w / sw, FIT_MARGIN * h / sh)


def add_view(sheet, page, scale=None, x=None, y=None, label=None):
    """Show the sheet on the page (inside the caller's transaction) at
    `scale` (None: fitted on the page, at most 1), its centre at (x, y) mm
    from the page's bottom left corner, the page centre by default."""
    import TechDraw  # noqa: F401
    doc = sheet.Document
    view = doc.addObject("TechDraw::DrawViewImage", "Croquis_View")
    view.Label = label or sheet.Label
    view.addProperty("App::PropertyLink", SHEET_PROP, "Croquis",
                     "Croquis sheet shown by this view (updated with it)")
    view.addProperty("App::PropertyFloat", SCALE_PROP, "Croquis",
                     "Size on the page of one millimetre of the sheet")
    setattr(view, SHEET_PROP, sheet)
    setattr(view, SCALE_PROP, float(fit_scale(sheet, page) if scale is None else scale))
    page.addView(view)
    refresh(view)
    w, h = page_size(page)
    view.X = w / 2.0 if x is None else float(x)
    view.Y = h / 2.0 if y is None else float(y)
    return view


def _image_size(path):
    from .qt import QtGui
    size = QtGui.QImageReader(path).size()
    return size.width(), size.height()


def refresh(view, path=None):
    """Give the view the sheet's current picture (`path`, by default the
    file of its image plane) at its scale."""
    sheet = getattr(view, SHEET_PROP)
    if sheet is None:
        return
    if path is None:
        plane = getattr(sheet, "ImagePlane", None)
        path = getattr(plane, "ImageFile", "") if plane is not None else ""
    if not path or not os.path.isfile(path):
        return
    px_w, _px_h = _image_size(path)
    if px_w <= 0:
        return
    scale = float(getattr(view, SCALE_PROP) or 1.0)
    w_mm = float(sheet.SheetWidth.Value) * scale
    h_mm = float(sheet.SheetHeight.Value) * scale
    # a fresh file name each time, so TechDraw always takes the new picture;
    # ImageIncluded keeps its own copy inside the document
    folder = tempfile.mkdtemp(prefix="croquis_td_")
    copy = os.path.join(folder, "%s.png" % sheet.Name)
    try:
        shutil.copyfile(path, copy)
        view.ImageFile = copy
        view.Scale = w_mm * UNITS_PER_MM / px_w
        view.Width = w_mm
        view.Height = h_mm
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def refresh_views(sheet, path=None):
    """Update every view of the sheet; never fails the caller."""
    for view in views_of(sheet):
        try:
            refresh(view, path)
        except Exception as exc:
            App.Console.PrintError("Croquis: TechDraw view %s not updated (%s)\n"
                                   % (view.Name, exc))
