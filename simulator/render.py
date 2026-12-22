"""CPU triangle renderer for the MuJoCo geoms when macOS has no GL context."""

import numpy as np
from numba import njit
from PIL import Image, ImageDraw


@njit
def raster(image, zbuf, points, faces, colors):
    height, width = zbuf.shape
    for i in range(len(faces)):
        a, b, c = points[faces[i, 0]], points[faces[i, 1]], points[faces[i, 2]]
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-7:
            continue
        xmin = max(0, int(np.floor(min(a[0], b[0], c[0]))))
        xmax = min(width - 1, int(np.ceil(max(a[0], b[0], c[0]))))
        ymin = max(0, int(np.floor(min(a[1], b[1], c[1]))))
        ymax = min(height - 1, int(np.ceil(max(a[1], b[1], c[1]))))
        for y in range(ymin, ymax + 1):
            for x in range(xmin, xmax + 1):
                u = (
                    (b[1] - c[1]) * (x + 0.5 - c[0]) + (c[0] - b[0]) * (y + 0.5 - c[1])
                ) / den
                v = (
                    (c[1] - a[1]) * (x + 0.5 - c[0]) + (a[0] - c[0]) * (y + 0.5 - c[1])
                ) / den
                w = 1 - u - v
                if min(u, v, w) < -1e-6:
                    continue
                z = u * a[2] + v * b[2] + w * c[2]
                if z < zbuf[y, x]:
                    zbuf[y, x] = z
                    for j in range(3):
                        image[y, x, j] = colors[i, j]


def rings(radii, heights, segments=16):
    angles = np.arange(segments) * 2 * np.pi / segments
    verts = np.stack(
        (
            np.asarray(radii)[:, None] * np.cos(angles),
            np.asarray(radii)[:, None] * np.sin(angles),
            np.broadcast_to(np.asarray(heights)[:, None], (len(heights), segments)),
        ),
        axis=-1,
    ).reshape(-1, 3)
    faces = []
    for j in range(len(heights) - 1):
        for k in range(segments):
            a = j * segments + k
            b = j * segments + (k + 1) % segments
            c = a + segments
            d = b + segments
            faces.extend(((a, b, c), (b, d, c)))
    return verts, np.asarray(faces, dtype=np.int32)


def primitive(kind, size):
    import mujoco as mj

    T = mj.mjtGeom
    kind = int(kind)
    if kind == T.mjGEOM_BOX:
        v = (
            np.array(
                [
                    [-1, -1, -1],
                    [1, -1, -1],
                    [1, 1, -1],
                    [-1, 1, -1],
                    [-1, -1, 1],
                    [1, -1, 1],
                    [1, 1, 1],
                    [-1, 1, 1],
                ],
                float,
            )
            * size
        )
        f = np.array(
            [
                [0, 1, 2],
                [0, 2, 3],
                [4, 6, 5],
                [4, 7, 6],
                [0, 4, 5],
                [0, 5, 1],
                [1, 5, 6],
                [1, 6, 2],
                [2, 6, 7],
                [2, 7, 3],
                [3, 7, 4],
                [3, 4, 0],
            ],
            np.int32,
        )
        return v, f
    if kind == T.mjGEOM_CYLINDER:
        return rings([0, size[0], size[0], 0], [-size[1], -size[1], size[1], size[1]])
    theta = np.linspace(-np.pi / 2, np.pi / 2, 13)
    if kind == T.mjGEOM_CAPSULE:
        return rings(
            size[0] * np.cos(theta),
            size[0] * np.sin(theta) + np.where(theta < 0, -size[1], size[1]),
        )
    if kind in (T.mjGEOM_SPHERE, T.mjGEOM_ELLIPSOID):
        v, f = rings(np.cos(theta), np.sin(theta))
        return v * (size if kind == T.mjGEOM_ELLIPSOID else size[0]), f
    return None


class SoftwareRenderer:
    def __init__(self, model, width=640, height=400):
        import mujoco as mj

        self.m = model
        self.width = width
        self.height = height
        self.geometry = []
        for i in range(model.ngeom):
            rgba = model.geom_rgba[i]
            if model.geom_type[i] == mj.mjtGeom.mjGEOM_PLANE:
                continue
            if rgba[3] < 0.05 and model.geom_group[i] != 4:
                continue
            color = (
                np.asarray(rgba[:3]) * 255
                if rgba[3] >= 0.05
                else np.array([172, 182, 188])
            )
            if model.geom_type[i] == mj.mjtGeom.mjGEOM_MESH:
                j = model.geom_dataid[i]
                va = model.mesh_vertadr[j]
                fa = model.mesh_faceadr[j]
                v = model.mesh_vert[va : va + model.mesh_vertnum[j]].copy()
                f = model.mesh_face[fa : fa + model.mesh_facenum[j]].copy()
                geo = v, f
            else:
                geo = primitive(model.geom_type[i], model.geom_size[i])
            if geo is not None:
                self.geometry.append((i, *geo, color))
        self.view = np.array([1.0, 1.35, 0.65])
        self.view /= np.linalg.norm(self.view)
        self.right = np.cross([0, 0, 1], self.view)
        self.right /= np.linalg.norm(self.right)
        self.up = np.cross(self.view, self.right)
        self.scale = 470.0

    def project(self, xyz, center):
        rel = xyz - center
        return np.column_stack(
            (
                self.width / 2 + self.scale * (np.einsum("ij,j->i", rel, self.right)),
                self.height / 2 - self.scale * (np.einsum("ij,j->i", rel, self.up)),
                -np.einsum("ij,j->i", rel, self.view),
            )
        )

    def render(self, data):
        center = np.array([0.0, data.qpos[1], 0.30])
        pic = Image.new("RGB", (self.width, self.height), "#eef1f3")
        draw = ImageDraw.Draw(pic)
        for x in np.arange(-1.5, 1.51, 0.15):
            points = self.project(
                np.array([[x, center[1] - 2, 0], [x, center[1] + 2, 0]]), center
            )
            draw.line(
                tuple(map(tuple, points[:, :2])),
                fill="#a1afb5" if abs(x) < 0.001 else "#d7dfe2",
                width=2 if abs(x) < 0.001 else 1,
            )
        for y in np.arange(np.floor(center[1] / 0.15) * 0.15 - 2, center[1] + 2, 0.15):
            points = self.project(np.array([[-1.5, y, 0], [1.5, y, 0]]), center)
            draw.line(tuple(map(tuple, points[:, :2])), fill="#d7dfe2")
        image = np.array(pic)
        depth = np.full((self.height, self.width), np.inf)
        for i, verts, faces, color in self.geometry:
            world = (
                np.einsum("ij,kj->ik", verts, data.geom_xmat[i].reshape(3, 3))
                + data.geom_xpos[i]
            )
            points = self.project(world, center)
            normal = np.cross(
                world[faces[:, 1]] - world[faces[:, 0]],
                world[faces[:, 2]] - world[faces[:, 0]],
            )
            length = np.maximum(np.linalg.norm(normal, axis=1), 1e-9)
            light = (
                np.abs(np.einsum("ij,j->i", normal, np.array([0.32, -0.25, 0.91])))
                / length
            )
            colors = np.clip(
                color[None, :] * (0.53 + 0.47 * light[:, None]), 0, 255
            ).astype(np.uint8)
            raster(
                image,
                depth,
                np.ascontiguousarray(points),
                np.ascontiguousarray(faces),
                colors,
            )
        return image
