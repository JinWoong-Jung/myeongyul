"""Unit tests of the costume's plain geometry and flattening (no CAD model needed)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from costume import body as bm, flatten as fl
from costume.geom import (convex_hull, distance_to_polyline, ellipse_perimeter, interior_point, offset_convex,
                          offset_outline, points_in_polygon, polygon_area, polyline_length, signed_area)

SQUARE = np.array([(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)])


def test_convex_hull_drops_inner_points_and_runs_counter_clockwise() -> None:
    # Arrange
    points = np.vstack([SQUARE, [(5.0, 5.0), (2.0, 3.0)]])
    # Act
    hull = convex_hull(points)
    # Assert
    assert len(hull) == 4
    assert signed_area(hull) == pytest.approx(100.0)


def test_offset_convex_perimeter_is_at_least_hull_plus_two_pi_d_and_close_to_it() -> None:
    # Arrange
    distance = 2.0
    # Act
    offset = offset_convex(SQUARE, distance)
    # Assert
    exact = 40.0 + 2 * math.pi * distance
    assert exact <= polyline_length(offset, closed=True) <= exact * 1.002
    assert distance_to_polyline(SQUARE, offset).min() >= distance - 1e-9


def test_ellipse_perimeter_matches_circle_and_numeric_integration() -> None:
    # Arrange
    t = np.linspace(0, 2 * math.pi, 200001)
    numeric = polyline_length(np.column_stack([116 * np.cos(t), 103 * np.sin(t)]))
    # Act / Assert
    assert ellipse_perimeter(10.0, 10.0) == pytest.approx(2 * math.pi * 10.0)
    assert ellipse_perimeter(116.0, 103.0) == pytest.approx(numeric, abs=0.01)


def test_offset_outline_moves_each_edge_by_its_own_allowance() -> None:
    # Arrange
    edges = [SQUARE[[0, 1]], SQUARE[[1, 2]], SQUARE[[2, 3]], np.array([SQUARE[3], SQUARE[0]])]
    # Act
    cut = offset_outline(edges, [10.0, 5.0, 0.0, 5.0])
    # Assert
    assert cut.min(axis=0) == pytest.approx([-5.0, -10.0])
    assert cut.max(axis=0) == pytest.approx([15.0, 10.0])
    assert polygon_area(cut) == pytest.approx(20.0 * 20.0)


def test_points_in_polygon_and_interior_point_avoid_holes() -> None:
    # Arrange
    hole = np.array([(4.0, 4.0), (6.0, 4.0), (6.0, 6.0), (4.0, 6.0)])
    # Act
    inside = points_in_polygon(np.array([(5.0, 5.0), (11.0, 5.0)]), SQUARE)
    x, y, room = interior_point(SQUARE, [hole])
    # Assert
    assert inside.tolist() == [True, False]
    assert not points_in_polygon(np.array([(x, y)]), hole)[0]
    assert room > 1.0


def _cylinder(radius: float = 50.0, sweep: float = math.pi / 2) -> np.ndarray:
    t = np.linspace(0, sweep, 15)
    z = np.linspace(0, 80, 9)
    return np.array([[(radius * math.cos(a), radius * math.sin(a), h) for a in t] for h in z])


def test_relaxed_flattening_of_a_cylinder_keeps_every_length() -> None:
    # Arrange
    grid = _cylinder()
    # Act
    mesh = fl.flatten(grid)
    # Assert
    assert mesh.max_strain < 1e-6
    assert polyline_length(mesh.flat[0]) == pytest.approx(polyline_length(grid[0]), abs=1e-6)


def test_flattening_a_mirrored_grid_is_refused() -> None:
    # Arrange
    grid = _cylinder()[:, ::-1]
    flat = fl.station_layout(grid)
    flat[..., 0] *= -1
    # Act / Assert
    with pytest.raises(ValueError, match="mirrored"):
        fl.flatten(grid, flat)


def test_flat_and_body_mapping_are_inverse_on_a_panel() -> None:
    # Arrange
    mesh = fl.flatten(_cylinder())
    target = (50 * math.cos(0.4), 50 * math.sin(0.4), 33.0)
    # Act
    flat = fl.to_flat(mesh.flat, mesh.points3, target)
    back = fl.to_body(mesh.flat, mesh.points3, tuple(flat))
    # Assert
    assert np.linalg.norm(back - np.array(target)) < 0.2


def test_hip_guard_module_is_the_one_in_cad() -> None:
    # Act
    module = bm.hip_guard_module()
    # Assert
    assert hasattr(module, "HIP_GUARD_RING_R")
    assert module.__name__ == "cad.hip_guard"
