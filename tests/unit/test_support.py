# SPDX-License-Identifier: LGPL-2.1-or-later
"""Supports of the sheets: plane, curved surface from two crossing curves,
plane standing on a line. Pure geometry."""

import math

import pytest

np = pytest.importorskip("numpy")

from freecad.croquis import support as sp  # noqa: E402


def arc(radius=100.0, a0=180.0, a1=360.0, n=200):
    """Half circle in the XY plane, bulging to -Y."""
    return [(radius * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             radius * math.sin(math.radians(a0 + (a1 - a0) * i / n)), 0.0)
            for i in range(n + 1)]


CYL = (arc(), [(0, -100, -60), (0, -100, 60)])


def test_flat_round_trip():
    s = sp.FlatSupport((10, 20, 30), (1, 0, 0), (0, 0, 1), 2.0, 200, 100)
    corners = s.points([(0, 0), (200, 100), (100, 50)])
    assert np.allclose(corners, [(-190, 20, 130), (210, 20, -70), (10, 20, 30)])
    assert s.hit((-190 + 40, -500, 130 - 20), (0, 1, 0)) == pytest.approx((20, 10))
    assert s.hit((900, -500, 0), (0, 1, 0)) is None
    assert s.hit((410, -500, 30), (0, 1, 0), inside=False) == pytest.approx((300, 50))
    assert s.hit((0, 0, 0), (1, 0, 0)) is None               # along the plane


def test_cylinder_is_not_stretched():
    s = sp.CurvedSupport(*CYL)
    assert s.length_a == pytest.approx(math.pi * 100, rel=1e-3)
    assert s.width == pytest.approx(297) and s.height == pytest.approx(120 / s.scale, abs=0.02)
    pts = s.points([(x, y) for x in (0, 60, 148, 250, s.width) for y in (0, 30, s.height)])
    assert np.allclose(np.hypot(pts[:, 0], pts[:, 1]), 100, atol=0.02)
    # equal steps on the paper are equal arcs in space
    row = s.points([(s.width * i / 10.0, 40) for i in range(11)])
    steps = np.linalg.norm(np.diff(row, axis=0), axis=1)
    assert steps.max() - steps.min() < 0.05
    n = s.normal_at(s.width / 2, s.height / 2)
    assert np.allclose(np.abs(n), (0, 1, 0), atol=0.02)


def test_hit_is_the_inverse_of_points():
    b = [(0, -100 - 30 * math.sin(t / 20.0), t * 4 - 40) for t in range(21)]
    s = sp.CurvedSupport(arc(), b)                          # doubly curved
    for xy in ((80, 30), (150, 60), (220, 20)):
        p, n = s.points([xy])[0], s.normal_at(*xy)
        out = n if n[1] < 0 else -n
        hit = s.hit(p + out * 500, -out)
        assert hit == pytest.approx(xy, abs=0.3)
    assert s.hit((0, -500, 5000), (0, 1, 0)) is None
    # the nearest side wins: from the front, the bulge
    assert s.points([s.hit((0, -900, 0), (0, 1, 0))])[0][1] < -90


def test_curves_need_not_touch_exactly():
    s = sp.CurvedSupport(arc(), [(5, -103, -50), (5, -103, 50)])
    assert 0 < s.gap < 5
    assert np.allclose(s.at_uv(*s.cross_uv), s.crossing, atol=1.5)
    with pytest.raises(sp.SupportError, match="do not cross"):
        sp.CurvedSupport(arc(), [(0, -300, -50), (0, -300, 50)])
    with pytest.raises(sp.SupportError, match="parallel"):
        sp.CurvedSupport([(0, 0, 0), (100, 0, 0)], [(20, 0, 0), (90, 0, 1)])
    for bad in ([], [(0, 0, 0)], [(1, 1, 1), (1, 1, 1)], [(0, 0), (1, 1)]):
        with pytest.raises(sp.SupportError):
            sp.resample(bad)


def test_json_round_trip():
    s = sp.CurvedSupport(*CYL)
    t = sp.CurvedSupport.from_json(s.to_json())
    xy = [(10, 10), (200, 90)]
    assert np.allclose(s.points(xy), t.points(xy), atol=1e-3)
    assert (s.width, s.height) == (t.width, t.height)
    with pytest.raises(sp.SupportError):
        sp.CurvedSupport.from_json('{"kind": "later"}')


def test_curves_oriented_to_read_normally():
    a, b = CYL
    for ca, cb in ((a, b), (b, a), (a[::-1], b[::-1]), (b[::-1], a)):
        s = sp.CurvedSupport(*sp.oriented_curves(ca, cb))
        top, bottom = s.points([(s.width / 2, 0), (s.width / 2, s.height)])
        left, right = s.points([(0, 50), (s.width, 50)])
        assert top[2] > bottom[2]
        assert right[0] > left[0]                           # seen from the front


def test_sheets_under_a_ray():
    def level(z, x=0):
        return sp.FlatSupport((x, 0, z), (1, 0, 0), (0, 1, 0), 1.0, 100, 60)
    a, b = CYL
    lies = [level(0), level(50), level(20, x=500), level(200), sp.CurvedSupport(a, b)]
    down = sp.under_ray(lies[:4], (10, 0, 100), (0, 0, -3))
    assert [i for i, _xy in down] == [1, 0]                 # nearest first, none behind
    assert down[0][1] == pytest.approx((60, 30))
    assert [i for i, _xy in sp.under_ray(lies[:4], (10, 0, 100), (0, 0, 1))] == [3]
    middle = lies[4].points([(lies[4].width / 2, lies[4].height / 2)])[0]
    n = lies[4].normal_at(lies[4].width / 2, lies[4].height / 2)
    assert [i for i, _xy in sp.under_ray(lies[4:], middle + 900 * n, -n)] == [0]


def test_plane_standing_on_a_line():
    # front view (looking along +Y): a level line gives a level plane
    c, x, y, w, h = sp.frame_from_line((0, 0, 10), (100, 0, 10), (0, 1, 0))
    assert np.allclose(c, (50, 0, 10))
    assert np.allclose(x, (1, 0, 0)) and np.allclose(y, (0, 1, 0))
    assert (w, h) == pytest.approx((100, 100 * 210 / 297.0))
    # an upright line gives a side plane, drawn in either direction
    for p, q in (((0, 0, 0), (0, 0, 80)), ((0, 0, 80), (0, 0, 0))):
        _c, x, y, w, h = sp.frame_from_line(p, q, (0, 1, 0), depth=50)
        assert np.allclose(y, (0, 0, 1)) and np.allclose(np.cross(x, y), (1, 0, 0))
        assert (w, h) == pytest.approx((50, 80))
    # top view (looking down): the plane is upright, whatever the line
    for q in ((100, 0, 0), (0, 100, 0), (70, 70, 0)):
        _c, x, y, w, h = sp.frame_from_line((0, 0, 0), q, (0, 0, -1), depth=60)
        assert np.allclose(y, (0, 0, 1)) and h == pytest.approx(60)
        assert abs(float(np.dot(x, y))) < 1e-9
    # the slant of the line along the view does not matter
    _c, _x, _y, w, _h = sp.frame_from_line((0, 0, 0), (100, 900, 0), (0, 1, 0))
    assert w == pytest.approx(100)
    with pytest.raises(sp.SupportError):
        sp.frame_from_line((0, 0, 0), (0, 50, 0), (0, 1, 0))
