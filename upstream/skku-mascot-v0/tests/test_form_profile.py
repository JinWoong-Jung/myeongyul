"""Arithmetic behind the head form: plane sections of an ellipsoid and stepped edge curves."""
from __future__ import annotations

import math

import pytest

from cad.solid import GeometryError
from cad.form_profile import (Band, Plane, chord_sagitta, on_ellipse, piecewise_edge, piecewise_value,
                                       polygon_area, section_edge, section_height)

ELLIPSE = (111.0, 98.0)
ELLIPSOID = (111.0, 98.0, 99.0)


def test_plane_through_the_axis_meets_the_ellipse_at_its_polar_radius() -> None:
    azimuth = 37.0
    angle = math.radians(azimuth)
    polar = 1.0 / math.hypot(math.cos(angle) / ELLIPSE[0], math.sin(angle) / ELLIPSE[1])

    edge = section_edge(ELLIPSE, azimuth)

    assert edge == pytest.approx(polar)
    assert section_edge(ELLIPSE, 0.0) == pytest.approx(ELLIPSE[0])
    assert section_edge(ELLIPSE, 90.0) == pytest.approx(ELLIPSE[1])


def test_offset_plane_edge_point_lies_on_the_ellipse() -> None:
    azimuth, offset = 26.8, -3.2
    angle = math.radians(azimuth)

    s = section_edge(ELLIPSE, azimuth, offset)
    x = s * math.cos(angle) - offset * math.sin(angle)
    y = s * math.sin(angle) + offset * math.cos(angle)

    assert (x / ELLIPSE[0]) ** 2 + (y / ELLIPSE[1]) ** 2 == pytest.approx(1.0)
    assert s > 0


def test_drop_shrinks_the_section_like_the_ellipsoid_does() -> None:
    height = 48.0
    scale = math.sqrt(1.0 - (height / ELLIPSOID[2]) ** 2)

    edge = section_edge(ELLIPSE, 0.0, 0.0, (height / ELLIPSOID[2]) ** 2)

    assert edge == pytest.approx(ELLIPSE[0] * scale)
    assert section_height(ELLIPSOID, 0.0, 0.0, edge) == pytest.approx(height)


def test_plane_that_misses_the_ellipse_is_an_error() -> None:
    with pytest.raises(GeometryError, match="misses"):
        section_edge(ELLIPSE, 0.0, ELLIPSE[1] + 1.0)
    with pytest.raises(GeometryError, match="outside"):
        section_height(ELLIPSOID, 0.0, 0.0, ELLIPSE[0] + 1.0)


def test_point_a_hair_outside_the_ellipsoid_counts_as_on_its_edge() -> None:
    height = section_height(ELLIPSOID, 0.0, 0.0, ELLIPSE[0] * (1.0 + 1e-12))

    assert height == 0.0


def test_plane_faces_lie_half_a_thickness_either_side_of_the_mid_plane() -> None:
    plane = Plane(30.0, -3.2)

    faces = plane.faces(1.6)

    assert faces == pytest.approx((-4.0, -2.4))


def test_stepped_edge_keeps_both_corners_of_a_step() -> None:
    bands = [Band((2.0, 4.0), lambda u: 10.0)]

    points = piecewise_edge((0.0, 6.0), lambda u: u, bands, step=1.0)

    assert (2.0, 2.0) in points and (2.0, 10.0) in points
    assert (4.0, 10.0) in points and (4.0, 4.0) in points
    assert points[0] == (0.0, 0.0) and points[-1] == (6.0, 6.0)
    assert [u for u, _ in points] == sorted(u for u, _ in points)


def test_first_matching_band_wins_and_the_base_rules_elsewhere() -> None:
    bands = [Band((1.0, 2.0), lambda u: 7.0), Band((0.0, 5.0), lambda u: 3.0)]

    inside_both = piecewise_value(1.5, lambda u: 0.0, bands)
    inside_second = piecewise_value(4.0, lambda u: 0.0, bands)
    outside = piecewise_value(6.0, lambda u: 0.5, bands)

    assert (inside_both, inside_second, outside) == (7.0, 3.0, 0.5)


def test_stepped_edge_rejects_an_empty_span_or_step() -> None:
    with pytest.raises(GeometryError):
        piecewise_edge((1.0, 1.0), lambda u: u, [], step=1.0)
    with pytest.raises(GeometryError):
        piecewise_edge((0.0, 1.0), lambda u: u, [], step=0.0)


def test_polygon_area_is_the_shoelace_area_either_way_round() -> None:
    square = [(0.0, 0.0), (3.0, 0.0), (3.0, 2.0), (0.0, 2.0)]

    assert polygon_area(square) == pytest.approx(6.0)
    assert polygon_area(square[::-1]) == pytest.approx(6.0)


def test_chord_sagitta_of_a_circle_matches_the_closed_form() -> None:
    radius, half_angle = 100.0, math.radians(15.0)
    first = (radius * math.cos(-half_angle), radius * math.sin(-half_angle))
    second = (radius * math.cos(half_angle), radius * math.sin(half_angle))

    depth = chord_sagitta((radius, radius), first, second)

    assert depth == pytest.approx(radius * (1.0 - math.cos(half_angle)), abs=1e-3)


def test_chord_sagitta_takes_the_short_way_round_across_the_seam() -> None:
    radius = 100.0
    first, second = on_ellipse((radius, radius), 170.0), on_ellipse((radius, radius), -170.0)

    depth = chord_sagitta((radius, radius), first, second)

    assert depth == pytest.approx(radius * (1.0 - math.cos(math.radians(10.0))), abs=1e-3)
