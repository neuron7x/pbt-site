"""Крихка математика: геодезична відстань WGS84 (Вінсенті) проти еталонів, які не залежать від нашого коду."""
import math

import pytest

import server.geodesy as G


def dms(d, m, s):
    return math.copysign(abs(d) + m / 60 + s / 3600, d)


def test_one_degree_along_the_equator_is_a_times_pi_over_180():
    assert G.inverse(0, 0, 0, 1) == pytest.approx(G.A * math.pi / 180, abs=1e-6)


def test_meridian_quadrant_matches_the_wgs84_constant():
    """Чверть меридіана WGS84 = 10 001 965,729 м (еліптичний інтеграл; NGA TR8350.2 / GeographicLib)."""
    assert G.inverse(0, 30, 90, 30) == pytest.approx(10001965.729, abs=2e-3)


def test_flinders_peak_to_buninyong_reference_line():
    """Еталонна лінія геодезичної служби Австралії (GDA Technical Manual): 54 972,271 м."""
    d = G.inverse(dms(-37, 57, 3.72030), dms(144, 25, 29.52440), dms(-37, 39, 10.15610), dms(143, 55, 35.38390))
    assert d == pytest.approx(54972.271, abs=2e-3)


def test_same_point_symmetry_and_sphere_error_inside_ukraine():
    kyiv, lviv = (50.4501, 30.5234), (49.8397, 24.0297)
    assert G.inverse(*kyiv, *kyiv) == 0.0
    d = G.inverse(*kyiv, *lviv)
    assert d == pytest.approx(G.inverse(*lviv, *kyiv), abs=1e-6)
    r, (p1, l1), (p2, l2) = 6371008.8, map(math.radians, kyiv), map(math.radians, lviv)
    hav = 2 * r * math.asin(math.sqrt(math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin((l2 - l1) / 2) ** 2))
    assert 468_000 < d < 470_500 and 500 < abs(d - hav) < 3000          # сфера помиляється на сотні метрів — тому еліпсоїд


def test_near_antipodal_non_convergence_is_none_not_a_guess():
    assert G.inverse(0, 0, 0.5, 179.7) is None
