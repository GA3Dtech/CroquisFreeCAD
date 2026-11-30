# SPDX-License-Identifier: LGPL-2.1-or-later
"""Table elements (spreadsheet ranges): model, ranges, reading through a
fake spreadsheet (pure Python)."""

import pytest

from freecad.croquis import model, tables


class FakeQuantity(object):
    def __init__(self, value, unit_mm=1.0):
        self.value = value
        self.UserString = "%g mm" % value

    def getValueAs(self, unit):
        return self.value / {"cm": 10.0, "mm": 1.0}[unit]


class FakeSheet(object):
    """What tables.read needs from a Spreadsheet::Sheet."""

    Name, Label = "Spreadsheet", "Parts"

    def __init__(self, cells):
        self.cells = cells          # addr -> (contents, value, extras dict)

    def getContents(self, a):
        return self.cells.get(a, ("", None, {}))[0]

    def get(self, a):
        c = self.cells.get(a)
        if c is None or c[1] is ValueError:
            raise ValueError("no value")
        return c[1]

    def _x(self, a, k):
        return self.cells.get(a, ("", None, {}))[2].get(k)

    def getDisplayUnit(self, a):
        return self._x(a, "unit")

    def getStyle(self, a):
        return self._x(a, "style")

    def getForeground(self, a):
        return self._x(a, "fg")

    def getBackground(self, a):
        return self._x(a, "bg")

    def getAlignment(self, a):
        return self._x(a, "align")

    def getColumnWidth(self, c):
        return {"A": 150}.get(c, 100)

    def getRowHeight(self, r):
        return 30

    def getNonEmptyCells(self):
        return [a for a, c in self.cells.items() if c[0]]


def test_ranges():
    assert tables.col_index("A") == 0 and tables.col_index("Z") == 25
    assert tables.col_index("AA") == 26 and tables.col_name(27) == "AB"
    assert tables.parse_range("a1:c4") == (0, 0, 2, 3)
    assert tables.parse_range("C4:A1") == (0, 0, 2, 3)
    assert tables.parse_range("B2") == (1, 1, 1, 1)
    assert tables.range_text(0, 0, 2, 3) == "A1:C4"
    for bad in ("", "A", "1:2", "A1:B2:C3", "A0x"):
        with pytest.raises(ValueError):
            tables.parse_range(bad)
    with pytest.raises(ValueError):
        tables.parse_range("A1:ZZ999")                    # too many cells


def test_element_round_trip():
    e = model.TableElement("tbl1", "Spreadsheet", "A1:B2", x=10, y=20, cols=[30, 20],
                           rows=[8, 8], cells=[[{"t": "a"}, {}], [{}, {"t": "b", "b": True}]])
    e.fit_size(100)
    assert (e.w, e.h) == (pytest.approx(100), pytest.approx(32))
    d = e.to_dict()
    back = model.element_from_dict(d)
    assert isinstance(back, model.TableElement) and back.to_dict() == d
    assert back.contains(50, 30) and not back.contains(5, 30)
    data = model.SheetData(200, 150, 72, "white")
    data.elements.append(back)
    again = model.SheetData.from_json(data.to_json())
    assert [t.id for t in again.tables()] == ["tbl1"]


def test_read_values_styles_and_units():
    ss = FakeSheet({
        "A1": ("'Length", "Length", {"style": {"bold"}}),
        "B1": ("=12.5mm*2", FakeQuantity(25.0), {"unit": "cm", "bg": (1, 1, 0, 1)}),
        "A2": ("'Mass", "Mass", {"fg": (1, 0, 0, 1), "align": {"center", "vcenter"}}),
        "B2": ("3.14159", 3.14159, {}),
        "A3": ("=1/0", ValueError, {}),
        "B3": ("12", 12, {}),
    })
    assert tables.used_range(ss) == "A1:B3"
    e = model.TableElement("t", "", "A1:B3")
    tables.read(e, ss)
    k = 25.4 / 96
    assert e.cols == [pytest.approx(150 * k), pytest.approx(100 * k)]
    assert e.rows == [pytest.approx(30 * k)] * 3
    assert (e.w, e.h) == (pytest.approx(250 * k), pytest.approx(90 * k))   # natural size
    (a1, b1), (a2, b2), (a3, b3) = e.cells
    assert a1 == {"t": "Length", "b": True}
    assert b1 == {"t": "2.5 cm", "bg": "#ffff00", "a": "right"}         # display unit
    assert a2 == {"t": "Mass", "fg": "#ff0000", "a": "center"}
    assert b2 == {"t": "3.14159", "a": "right"} and b3["t"] == "12"
    assert a3["t"] == "#ERR"
    assert e.source == "Spreadsheet" and e.label == "Parts" and e.error is None
    # read again at another scale: the scale is kept
    e.fit_size(e.w / 2)
    tables.read(e, ss)
    assert e.w == pytest.approx(125 * k)


def test_refresh_reports_a_missing_spreadsheet():
    data = model.SheetData(200, 150, 72, "white")
    e = model.TableElement("t", "Gone", "A1:A1", cols=[10], rows=[5], cells=[[{"t": "x"}]])
    e.fit_size()
    data.elements.append(e)

    class Doc(object):
        def getObject(self, name):
            return None
    assert tables.refresh(data, Doc()) == [e]
    assert "not found" in e.error and e.cells == [[{"t": "x"}]]   # last values kept
