"""Off-screen CAD renders (VTK): shaded faces with true B-rep edges.

A scene is a list of Layer objects. Views are orthographic unless stated, so
millimetre positions map linearly to pixels (see `Projection`), which lets
other modules draw dimension lines on top of a render.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

import cadquery as cq
import numpy as np
import vtk

MESH_TOLERANCE_MM = 0.08
MESH_ANGLE_RAD = 0.25
SKIN_TOLERANCE_MM = 0.02
SKIN_ANGLE_RAD = 0.06
SMOOTH_FEATURE_ANGLE = 150.0
EDGE_COLOR = (0.13, 0.14, 0.16)
BACKGROUND = (1.0, 1.0, 1.0)
VIEW_MARGIN = 1.08
DEPTH_PEELS = 8                      # layers of transparency resolved when a scene has see-through parts
SURFACE_AMBIENT, SURFACE_DIFFUSE, SURFACE_SPECULAR = 0.32, 0.68, 0.08
EDGE_OPACITY_BOOST = 0.25            # edges of a see-through part stay a little stronger than its faces
CAMERA_DISTANCE_FACTOR = 4.0         # camera stands this many scene radii away (orthographic, so only clipping cares)
CAMERA_DISTANCE_PAD_MM = 100.0
# (direction the light travels, intensity): key from the upper front-left, fill from the right, a weak one from below.
LIGHTS = (((-0.35, 0.55, -0.75), 0.85), ((0.6, 0.3, -0.2), 0.35), ((0.0, -0.4, 0.9), 0.2))

# name -> (direction the camera looks along, up vector); robot front is -Y.
VIEWS = MappingProxyType({
    "front": ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
    "back": ((0.0, -1.0, 0.0), (0.0, 0.0, 1.0)),
    "left": ((-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
    "right": ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
    "iso": ((0.62, 0.70, -0.36), (0.0, 0.0, 1.0)),
    "iso_back": ((0.62, -0.70, -0.36), (0.0, 0.0, 1.0)),      # from behind, on the robot's right
    "front_right": ((0.34, 0.88, -0.33), (0.0, 0.0, 1.0)),    # nearly from the front, a little from the robot's right
    "front_left": ((-0.34, 0.88, -0.33), (0.0, 0.0, 1.0)),    # the same from the robot's left
    "top": ((0.0, 0.0, -1.0), (0.0, -1.0, 0.0)),
})


@dataclass(frozen=True)
class Layer:
    """One coloured group of geometry in a scene."""
    shape: cq.Shape
    color: tuple[float, float, float]
    opacity: float = 1.0
    edges: bool = True
    shading: Shading | None = None       # own look for this layer; None uses the scene's


@dataclass(frozen=True)
class Shading:
    """How surfaces and edges are drawn; the defaults give the shaded CAD look."""
    ambient: float = SURFACE_AMBIENT
    diffuse: float = SURFACE_DIFFUSE
    specular: float = SURFACE_SPECULAR
    edge_width: float = 1.0


@dataclass(frozen=True)
class Projection:
    """Orthographic world(mm) -> pixel mapping of a finished render."""
    center: np.ndarray
    right: np.ndarray
    up: np.ndarray
    mm_per_px: float
    size: tuple[int, int]

    def to_px(self, point: Sequence[float]) -> tuple[float, float]:
        rel = np.asarray(point, dtype=float) - self.center
        u = float(rel @ self.right) / self.mm_per_px
        v = float(rel @ self.up) / self.mm_per_px
        return self.size[0] / 2 + u, self.size[1] / 2 - v


def _split(poly: vtk.vtkPolyData, cell_types: tuple[int, ...]) -> vtk.vtkPolyData:
    extract = vtk.vtkExtractCellsByType()
    extract.SetInputData(poly)
    for cell_type in cell_types:
        extract.AddCellType(cell_type)
    extract.Update()
    return extract.GetOutput()


def _actors(layer: Layer, shading: Shading) -> list[vtk.vtkActor]:
    fine = not layer.edges
    poly = layer.shape.toVtkPolyData(SKIN_TOLERANCE_MM if fine else MESH_TOLERANCE_MM,
                                     SKIN_ANGLE_RAD if fine else MESH_ANGLE_RAD, normals=True)
    faces = _split(poly, (vtk.VTK_TRIANGLE, vtk.VTK_TRIANGLE_STRIP, vtk.VTK_POLYGON))
    if not layer.edges:                      # edge-less layers are smooth skins: blend the facets
        smooth = vtk.vtkPolyDataNormals()
        smooth.SetInputData(faces)
        smooth.SetFeatureAngle(SMOOTH_FEATURE_ANGLE)
        smooth.SplittingOff()
        smooth.Update()
        faces = smooth.GetOutput()
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputData(faces)
    mapper.ScalarVisibilityOff()
    face_actor = vtk.vtkActor()
    face_actor.SetMapper(mapper)
    prop = face_actor.GetProperty()
    prop.SetColor(*layer.color)
    prop.SetOpacity(layer.opacity)
    look = layer.shading or shading
    prop.SetAmbient(look.ambient)
    prop.SetDiffuse(look.diffuse)
    prop.SetSpecular(look.specular)
    actors = [face_actor]
    if layer.edges:
        lines = _split(poly, (vtk.VTK_LINE, vtk.VTK_POLY_LINE))
        edge_mapper = vtk.vtkPolyDataMapper()
        edge_mapper.SetInputData(lines)
        edge_mapper.ScalarVisibilityOff()
        edge_mapper.SetResolveCoincidentTopologyToPolygonOffset()
        edge_actor = vtk.vtkActor()
        edge_actor.SetMapper(edge_mapper)
        edge_actor.GetProperty().SetColor(*EDGE_COLOR)
        edge_actor.GetProperty().SetLineWidth(look.edge_width)
        edge_actor.GetProperty().SetOpacity(min(1.0, layer.opacity + EDGE_OPACITY_BOOST))
        edge_actor.GetProperty().LightingOff()
        actors.append(edge_actor)
    return actors


def _scene(layers: list[Layer], size: tuple[int, int],
           shading: Shading) -> tuple[vtk.vtkRenderer, vtk.vtkRenderWindow]:
    """Renderer and off-screen window holding every layer."""
    renderer = vtk.vtkRenderer()
    renderer.SetBackground(*BACKGROUND)
    renderer.SetUseFXAA(True)
    if any(layer.opacity < 1.0 for layer in layers):
        renderer.SetUseDepthPeeling(True)
        renderer.SetMaximumNumberOfPeels(DEPTH_PEELS)
        renderer.SetOcclusionRatio(0.0)
    for layer in layers:
        for actor in _actors(layer, shading):
            renderer.AddActor(actor)
    window = vtk.vtkRenderWindow()
    window.SetOffScreenRendering(1)
    window.SetMultiSamples(0)
    window.SetAlphaBitPlanes(1)
    window.SetSize(*size)
    window.AddRenderer(renderer)
    return renderer, window


def _frame(view: str, size: tuple[int, int], bounds: Sequence[float]) -> tuple[Projection, np.ndarray, float]:
    """Fit a bounding box into the image for a named view: projection, look direction, camera distance."""
    look, up = (np.array(v, dtype=float) for v in VIEWS[view])
    look /= np.linalg.norm(look)
    xmin, xmax, ymin, ymax, zmin, zmax = bounds
    center = np.array([(xmin + xmax) / 2, (ymin + ymax) / 2, (zmin + zmax) / 2])
    corners = np.array([[x, y, z] for x in (xmin, xmax) for y in (ymin, ymax) for z in (zmin, zmax)])
    right = np.cross(look, up)
    right /= np.linalg.norm(right)
    true_up = np.cross(right, look)
    half_w = np.abs((corners - center) @ right).max()
    half_h = np.abs((corners - center) @ true_up).max()
    half_height_mm = max(half_h, half_w * size[1] / size[0]) * VIEW_MARGIN
    distance = np.linalg.norm(corners - center, axis=1).max() * CAMERA_DISTANCE_FACTOR + CAMERA_DISTANCE_PAD_MM
    return Projection(center, right, true_up, 2 * half_height_mm / size[1], size), look, float(distance)


def _aim_camera(renderer: vtk.vtkRenderer, proj: Projection, look: np.ndarray, distance: float) -> None:
    camera = renderer.GetActiveCamera()
    camera.ParallelProjectionOn()
    camera.SetFocalPoint(*proj.center)
    camera.SetPosition(*(proj.center - look * distance))
    camera.SetViewUp(*proj.up)
    camera.SetParallelScale(proj.mm_per_px * proj.size[1] / 2)
    renderer.ResetCameraClippingRange()


def _light_scene(renderer: vtk.vtkRenderer, center: np.ndarray, distance: float) -> None:
    renderer.RemoveAllLights()
    for direction, intensity in LIGHTS:
        light = vtk.vtkLight()
        light.SetLightTypeToSceneLight()
        light.SetPositional(False)
        light.SetPosition(*(center - np.array(direction) * distance))
        light.SetFocalPoint(*center)
        light.SetIntensity(intensity)
        renderer.AddLight(light)


def _write_png(window: vtk.vtkRenderWindow, out_path: Path) -> None:
    window.Render()
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(window)
    grab.Update()
    writer = vtk.vtkPNGWriter()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    writer.SetFileName(str(out_path))
    writer.SetInputConnection(grab.GetOutputPort())
    writer.Write()


def render(layers: list[Layer], view: str, out_path: Path, size: tuple[int, int] = (1500, 1900),
           bounds: Sequence[float] | None = None, shading: Shading = Shading()) -> Projection:
    """Render `layers` from a named view to a PNG and return the projection."""
    renderer, window = _scene(layers, size, shading)
    proj, look, distance = _frame(view, size, bounds or renderer.ComputeVisiblePropBounds())
    _aim_camera(renderer, proj, look, distance)
    _light_scene(renderer, proj.center, distance)
    _write_png(window, out_path)
    return proj
