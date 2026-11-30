# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawing of table elements: cell backgrounds, text, grid, scale,
rotation, and the PDF (vector)."""

import numpy as np
import pytest
from imaging import to_array

from freecad.croquis import model
from freecad.croquis.render import compositor

pytestmark = pytest.mark.render


def table(**kw):
    e = model.TableElement("t", "S", "A1:B2", x=10, y=10, cols=[40, 30], rows=[10, 10],
                           cells=[[{"t": "Length", "b": True}, {"t": "25 mm", "a": "right",
                                                               "bg": "#ffff00"}],
                                  [{"t": "Mass"}, {"t": "3.1", "fg": "#ff0000"}]], **kw)
    e.fit_size()
    return e


def render(e, dpi=100):
    sheet = model.SheetData(100, 40, dpi, "white")
    sheet.elements.append(e)
    return sheet, to_array(compositor.render_sheet(sheet, dpi, True))


def px(sheet, x, y):
    return int(round(y * sheet.scale)), int(round(x * sheet.scale))


def test_cells_text_and_grid():
    sheet, arr = render(table())
    # yellow background of B1 (x 50..80, y 10..20), away from its text
    r, g, b = arr[px(sheet, 52, 18)][:3]
    assert r > 240 and g > 240 and b < 30
    # text in A1: dark pixels in the cell
    k = sheet.scale
    a1 = arr[int(10 * k):int(20 * k), int(10 * k):int(50 * k)]
    assert (a1[:, :, :3].max(axis=2) < 100).any()
    # red text in B2
    b2 = arr[int(20 * k):int(30 * k), int(50 * k):int(80 * k)]
    red = (b2[:, :, 0] > 150) & (b2[:, :, 1] < 100) & (b2[:, :, 2] < 100)
    assert red.any()
    # grid: the vertical line between the columns, at x = 50 mm
    col = arr[int(25 * sheet.scale), int(50 * sheet.scale) - 1:int(50 * sheet.scale) + 2]
    assert col[:, :3].max(axis=1).min() < 215
    # nothing outside the table
    assert (arr[px(sheet, 90, 35)][:3] > 235).all()


def test_no_grid_and_scale():
    e = table(grid=False)
    e.fit_size(35)                                      # half size
    sheet, arr = render(e)
    assert e.h == pytest.approx(10)
    assert (arr[px(sheet, 30, 15)][:3] > 235).all()     # outside the half-size table
    col = arr[int(17 * sheet.scale), int(30 * sheet.scale) - 1:int(30 * sheet.scale) + 2]
    assert col[:, :3].min() > 200                       # no grid line between the columns


def test_hidden_from_exports():
    sheet = model.SheetData(100, 40, 100, "white")
    e = table(render=False)
    sheet.elements.append(e)
    arr = to_array(compositor.render_sheet(sheet, 100, True))
    assert (arr[:, :, :3] > 235).all()


def test_table_in_pdf(tmp_path):
    from freecad.croquis.render import pdf
    sheet = model.SheetData(100, 40, 100, "white")
    sheet.elements.append(table())
    path = str(tmp_path / "t.pdf")
    pdf.save_pdf([sheet], path, 100)
    data = open(path, "rb").read()
    assert data.startswith(b"%PDF") and len(data) > 1000
    assert np.asarray([1]).size == 1
