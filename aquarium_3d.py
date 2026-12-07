"""Procedural 3D aquarium geometries (QQuick3DGeometry) for Qt Quick 3D."""

from __future__ import annotations

import math
import struct

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QVector3D
from PySide6.QtQml import qmlRegisterType
from PySide6.QtQuick3D import QQuick3DGeometry


def _normalize(x: float, y: float, z: float) -> tuple[float, float, float]:
    length = math.sqrt(x * x + y * y + z * z)
    if length < 1e-6:
        return (0.0, 1.0, 0.0)
    return (x / length, y / length, z / length)


def _upload_mesh(
    geom: QQuick3DGeometry,
    verts: list[tuple[float, float, float, float, float, float, float, float]],
    indices: list[int],
) -> None:
    """Pack interleaved (pos3, norm3, uv2) float32 vertices + uint32 indices."""
    geom.clear()
    if not verts or not indices:
        geom.update()
        return

    min_x = min(v[0] for v in verts)
    min_y = min(v[1] for v in verts)
    min_z = min(v[2] for v in verts)
    max_x = max(v[0] for v in verts)
    max_y = max(v[1] for v in verts)
    max_z = max(v[2] for v in verts)

    vbuf = bytearray(len(verts) * 32)
    pack_v = struct.Struct("<8f").pack_into
    for i, v in enumerate(verts):
        pack_v(vbuf, i * 32, *v)

    ibuf = struct.pack(f"<{len(indices)}I", *indices)

    geom.setVertexData(QByteArray(bytes(vbuf)))
    geom.setIndexData(QByteArray(ibuf))
    geom.setStride(32)
    geom.setBounds(QVector3D(min_x, min_y, min_z), QVector3D(max_x, max_y, max_z))
    geom.setPrimitiveType(QQuick3DGeometry.PrimitiveType.Triangles)
    geom.addAttribute(
        QQuick3DGeometry.Attribute.Semantic.PositionSemantic,
        0,
        QQuick3DGeometry.Attribute.ComponentType.F32Type,
    )
    geom.addAttribute(
        QQuick3DGeometry.Attribute.Semantic.NormalSemantic,
        12,
        QQuick3DGeometry.Attribute.ComponentType.F32Type,
    )
    geom.addAttribute(
        QQuick3DGeometry.Attribute.Semantic.TexCoordSemantic,
        24,
        QQuick3DGeometry.Attribute.ComponentType.F32Type,
    )
    geom.addAttribute(
        QQuick3DGeometry.Attribute.Semantic.IndexSemantic,
        0,
        QQuick3DGeometry.Attribute.ComponentType.U32Type,
    )
    geom.update()


def _append_fin_quad(
    verts: list[tuple[float, float, float, float, float, float, float, float]],
    indices: list[int],
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    p2: tuple[float, float, float],
    p3: tuple[float, float, float],
    uv0: tuple[float, float],
    uv1: tuple[float, float],
    uv2: tuple[float, float],
    uv3: tuple[float, float],
    normal: tuple[float, float, float],
) -> None:
    """Append a double-sided fin quad so fins are visible from both sides."""
    nx, ny, nz = _normalize(*normal)
    base = len(verts)
    verts.append((*p0, nx, ny, nz, *uv0))
    verts.append((*p1, nx, ny, nz, *uv1))
    verts.append((*p2, nx, ny, nz, *uv2))
    verts.append((*p3, nx, ny, nz, *uv3))
    indices.extend([base, base + 1, base + 2, base, base + 2, base + 3])

    back = len(verts)
    verts.append((*p0, -nx, -ny, -nz, *uv0))
    verts.append((*p1, -nx, -ny, -nz, *uv1))
    verts.append((*p2, -nx, -ny, -nz, *uv2))
    verts.append((*p3, -nx, -ny, -nz, *uv3))
    indices.extend([back, back + 2, back + 1, back, back + 3, back + 2])


class FishGeometry(QQuick3DGeometry):
    """Procedural 3D tropical fish mesh (nose at +Z, forked tail at -Z)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        verts: list[tuple[float, float, float, float, float, float, float, float]] = []
        indices: list[int] = []

        # Spine profile along u in [0, 1] (0 = tail peduncle end, 1 = nose tip)
        z_tail_tip = -22.0
        z_peduncle = -13.0
        z_nose = 18.0
        slices = 18
        radials = 14

        def body_radii(t: float) -> tuple[float, float]:
            # t in [0, 1]: 0 at peduncle, 1 at nose
            rx = 4.6 * math.sin(math.pi * (t**0.72)) + 0.35 * (1.0 - t)
            ry = 11.2 * math.sin(math.pi * (t**0.68)) + 1.4 * (1.0 - t)
            if t > 0.96:
                rx *= (1.0 - t) / 0.04
                ry *= (1.0 - t) / 0.04
            return max(0.08, rx), max(0.08, ry)

        for i in range(slices + 1):
            t = i / slices
            z = z_peduncle + (z_nose - z_peduncle) * t
            rx, ry = body_radii(t)
            u = (z - z_tail_tip) / (z_nose - z_tail_tip)
            for j in range(radials + 1):
                ang = (j / radials) * math.tau
                ca = math.cos(ang)
                sa = math.sin(ang)
                x = rx * ca
                y = ry * sa
                nx, ny, nz = _normalize(
                    ca / max(rx, 0.2), sa / max(ry, 0.2), 0.18 * (t - 0.5)
                )
                v = 0.5 + 0.5 * sa
                verts.append((x, y, z, nx, ny, nz, u, v))

        ring = radials + 1
        for i in range(slices):
            for j in range(radials):
                a = i * ring + j
                b = (i + 1) * ring + j
                c = b + 1
                d = a + 1
                indices.extend([a, b, c, a, c, d])

        # Forked caudal (tail) fin from z_peduncle to z_tail_tip
        _append_fin_quad(
            verts,
            indices,
            (0.0, 2.2, z_peduncle + 1.0),
            (0.0, 10.8, z_tail_tip),
            (0.0, 1.2, z_tail_tip + 3.2),
            (0.0, 0.0, z_peduncle + 1.0),
            (0.24, 0.62),
            (0.0, 0.96),
            (0.08, 0.55),
            (0.24, 0.50),
            (1.0, 0.0, 0.0),
        )
        _append_fin_quad(
            verts,
            indices,
            (0.0, 0.0, z_peduncle + 1.0),
            (0.0, -1.2, z_tail_tip + 3.2),
            (0.0, -10.4, z_tail_tip),
            (0.0, -2.2, z_peduncle + 1.0),
            (0.24, 0.50),
            (0.08, 0.45),
            (0.0, 0.04),
            (0.24, 0.38),
            (1.0, 0.0, 0.0),
        )

        # Dorsal fin along top ridge
        _append_fin_quad(
            verts,
            indices,
            (0.0, 8.8, 7.5),
            (0.0, 15.2, -1.5),
            (0.0, 11.4, -10.5),
            (0.0, 4.2, -9.5),
            (0.73, 0.90),
            (0.51, 1.00),
            (0.29, 0.94),
            (0.31, 0.72),
            (1.0, 0.0, 0.0),
        )

        # Anal / ventral fin along lower belly
        _append_fin_quad(
            verts,
            indices,
            (0.0, -7.8, 3.0),
            (0.0, -13.0, -5.5),
            (0.0, -8.8, -11.0),
            (0.0, -3.5, -10.0),
            (0.62, 0.14),
            (0.41, 0.02),
            (0.28, 0.12),
            (0.30, 0.30),
            (1.0, 0.0, 0.0),
        )

        # Left and right pectoral fins
        for side in (-1.0, 1.0):
            _append_fin_quad(
                verts,
                indices,
                (side * 3.8, -1.2, 6.0),
                (side * 9.5, -3.4, 0.5),
                (side * 8.2, -6.0, -2.5),
                (side * 3.4, -4.0, 2.2),
                (0.70, 0.42),
                (0.56, 0.34),
                (0.48, 0.24),
                (0.60, 0.32),
                (0.2 * side, 0.9, 0.3),
            )

        _upload_mesh(self, verts, indices)


class SeabedGeometry(QQuick3DGeometry):
    """Undulating 3D coral-sand aquarium floor with dunes and raised back shelf."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        nx_grid = 44
        nz_grid = 30
        x_min, x_max = -540.0, 540.0
        z_min, z_max = -420.0, 260.0

        def height_at(x: float, z: float) -> float:
            back_slope = max(0.0, (-z - 60.0) * 0.14)
            dunes = (
                12.0 * math.sin(x * 0.014 + 0.5) * math.cos(z * 0.016)
                + 6.5 * math.sin(x * 0.032 - z * 0.025)
                + 4.0 * math.cos(x * 0.055 + z * 0.042)
            )
            return -126.0 + back_slope + dunes

        verts: list[tuple[float, float, float, float, float, float, float, float]] = []
        indices: list[int] = []
        eps = 4.0

        for iz in range(nz_grid + 1):
            vz = iz / nz_grid
            z = z_min + (z_max - z_min) * vz
            for ix in range(nx_grid + 1):
                ux = ix / nx_grid
                x = x_min + (x_max - x_min) * ux
                y = height_at(x, z)
                dhdx = (height_at(x + eps, z) - height_at(x - eps, z)) / (2.0 * eps)
                dhdz = (height_at(x, z + eps) - height_at(x, z - eps)) / (2.0 * eps)
                nx, ny, nz = _normalize(-dhdx, 1.0, -dhdz)
                verts.append((x, y, z, nx, ny, nz, ux * 4.0, vz * 4.0))

        stride = nx_grid + 1
        for iz in range(nz_grid):
            for ix in range(nx_grid):
                a = iz * stride + ix
                b = a + 1
                c = (iz + 1) * stride + ix
                d = c + 1
                indices.extend([a, c, b, b, c, d])

        _upload_mesh(self, verts, indices)


class CoralReefGeometry(QQuick3DGeometry):
    """Procedural 3D reef mound with branching tubular staghorn coral arms."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    @staticmethod
    def _add_branch(
        verts: list[tuple[float, float, float, float, float, float, float, float]],
        indices: list[int],
        dx: float,
        dy: float,
        dz: float,
        r_base: float,
        r_tip: float,
        curve_x: float,
        curve_z: float,
        segs: int = 8,
        sides: int = 8,
    ) -> None:
        base_idx = len(verts)
        for s in range(segs + 1):
            t = s / segs
            cx = dx * t + curve_x * (t * t)
            cy = dy * t
            cz = dz * t + curve_z * (t * t)
            r = r_base * (1.0 - t) + r_tip * t
            for j in range(sides + 1):
                ang = (j / sides) * math.tau
                ca = math.cos(ang)
                sa = math.sin(ang)
                x = cx + r * ca
                y = cy
                z = cz + r * sa
                nx, ny, nz = _normalize(ca, 0.35 + 0.4 * t, sa)
                verts.append((x, y, z, nx, ny, nz, j / sides, t))

        ring = sides + 1
        for s in range(segs):
            for j in range(sides):
                a = base_idx + s * ring + j
                b = base_idx + (s + 1) * ring + j
                c = b + 1
                d = a + 1
                indices.extend([a, b, c, a, c, d])

    def _build(self) -> None:
        verts: list[tuple[float, float, float, float, float, float, float, float]] = []
        indices: list[int] = []

        # Organic rocky base dome
        lat_segs = 8
        lon_segs = 14
        for i in range(lat_segs + 1):
            phi = (i / lat_segs) * (math.pi * 0.55)
            sp = math.sin(phi)
            cp = math.cos(phi)
            for j in range(lon_segs + 1):
                theta = (j / lon_segs) * math.tau
                bump = 1.0 + 0.16 * math.sin(theta * 3.0 + phi * 2.0)
                rx = 34.0 * bump
                ry = 22.0 * bump
                rz = 28.0 * bump
                x = rx * sp * math.cos(theta)
                y = ry * cp - 4.0
                z = rz * sp * math.sin(theta)
                nx, ny, nz = _normalize(
                    sp * math.cos(theta), max(0.15, cp), sp * math.sin(theta)
                )
                verts.append((x, y, z, nx, ny, nz, j / lon_segs, i / lat_segs))

        ring = lon_segs + 1
        for i in range(lat_segs):
            for j in range(lon_segs):
                a = i * ring + j
                b = (i + 1) * ring + j
                c = b + 1
                d = a + 1
                indices.extend([a, c, b, a, d, c])

        # Five branching coral arms
        branches = (
            (-16.0, 62.0, 8.0, 7.5, 2.2, -12.0, 6.0),
            (18.0, 72.0, -6.0, 8.2, 2.4, 14.0, -5.0),
            (2.0, 84.0, 4.0, 7.0, 2.0, -4.0, 10.0),
            (-22.0, 48.0, -14.0, 6.5, 1.9, -10.0, -12.0),
            (24.0, 52.0, 16.0, 6.2, 1.8, 12.0, 10.0),
        )
        for spec in branches:
            self._add_branch(verts, indices, *spec)

        _upload_mesh(self, verts, indices)


class StoneMonumentGeometry(QQuick3DGeometry):
    """Carved 3D arched aquarium centerpiece stone tablet."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        verts: list[tuple[float, float, float, float, float, float, float, float]] = []
        indices: list[int] = []

        w = 72.0
        h = 56.0
        d = 14.0

        # Build front/back arched profile + perimeter extrusion
        profile: list[tuple[float, float]] = [(-w, -h), (w, -h), (w, h * 0.45)]
        arch_steps = 12
        for i in range(arch_steps + 1):
            ang = (i / arch_steps) * math.pi
            profile.append((w * math.cos(ang), h * 0.45 + h * 0.55 * math.sin(ang)))
        profile.append((-w, h * 0.45))

        n = len(profile)
        # Front face (z = +d)
        f_center = len(verts)
        verts.append((0.0, 0.0, d, 0.0, 0.0, 1.0, 0.5, 0.5))
        for px, py in profile:
            verts.append(
                (px, py, d, 0.0, 0.0, 1.0, (px / (2 * w)) + 0.5, (py / (2 * h)) + 0.5)
            )
        for i in range(n):
            nxt = (i + 1) % n
            indices.extend([f_center, f_center + 1 + i, f_center + 1 + nxt])

        # Back face (z = -d)
        b_center = len(verts)
        verts.append((0.0, 0.0, -d, 0.0, 0.0, -1.0, 0.5, 0.5))
        for px, py in profile:
            verts.append(
                (px, py, -d, 0.0, 0.0, -1.0, (px / (2 * w)) + 0.5, (py / (2 * h)) + 0.5)
            )
        for i in range(n):
            nxt = (i + 1) % n
            indices.extend([b_center, b_center + 1 + nxt, b_center + 1 + i])

        # Side walls around perimeter
        for i in range(n):
            x0, y0 = profile[i]
            x1, y1 = profile[(i + 1) % n]
            nx, ny, nz = _normalize(y1 - y0, -(x1 - x0), 0.0)
            s = len(verts)
            verts.append((x0, y0, d, nx, ny, nz, 0.0, 0.0))
            verts.append((x1, y1, d, nx, ny, nz, 1.0, 0.0))
            verts.append((x1, y1, -d, nx, ny, nz, 1.0, 1.0))
            verts.append((x0, y0, -d, nx, ny, nz, 0.0, 1.0))
            indices.extend([s, s + 1, s + 2, s, s + 2, s + 3])

        _upload_mesh(self, verts, indices)


class BubbleGeometry(QQuick3DGeometry):
    """Low-poly smooth 3D sphere mesh for instanced rising bubbles."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        verts: list[tuple[float, float, float, float, float, float, float, float]] = []
        indices: list[int] = []
        lats = 10
        lons = 12
        for i in range(lats + 1):
            v = i / lats
            phi = v * math.pi
            sp = math.sin(phi)
            cp = math.cos(phi)
            for j in range(lons + 1):
                u = j / lons
                theta = u * math.tau
                x = sp * math.cos(theta)
                y = cp
                z = sp * math.sin(theta)
                verts.append((x, y, z, x, y, z, u, v))

        ring = lons + 1
        for i in range(lats):
            for j in range(lons):
                a = i * ring + j
                b = (i + 1) * ring + j
                c = b + 1
                d = a + 1
                indices.extend([a, c, b, a, d, c])

        _upload_mesh(self, verts, indices)


def register_quick3d_types() -> None:
    """Register procedural 3D geometry types under AquaLumbar3D 1.0."""
    qmlRegisterType(FishGeometry, "AquaLumbar3D", 1, 0, "FishGeometry")
    qmlRegisterType(SeabedGeometry, "AquaLumbar3D", 1, 0, "SeabedGeometry")
    qmlRegisterType(CoralReefGeometry, "AquaLumbar3D", 1, 0, "CoralReefGeometry")
    qmlRegisterType(
        StoneMonumentGeometry, "AquaLumbar3D", 1, 0, "StoneMonumentGeometry"
    )
    qmlRegisterType(BubbleGeometry, "AquaLumbar3D", 1, 0, "BubbleGeometry")
