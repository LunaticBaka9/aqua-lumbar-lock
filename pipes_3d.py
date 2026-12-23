"""Procedural classic Windows 95/98/XP 3D Pipes screensaver backend for Qt Quick 3D.

High-density classic Windows XP configuration:
- Dense wide 3D integer grid (38x20x22 = 16,720 cells, CELL_STEP=24) spanning dual-monitor views
- Slender mechanical proportions: PIPE_RADIUS = 0.24 * CELL_STEP, JOINT_RADIUS = 0.31 * CELL_STEP
- 3 concurrent active pipe cursors growing simultaneously (~65 segments/sec combined) across
  balanced left/center/right horizontal zones, with 60-96 step per-pipe budgets and 3,200-segment
  / 70% occupancy cap (~49s growth + 2.25s admiration hold ≈ 51-53s per round)
- 11 independent merged QQuick3DGeometry material buckets (9 vibrant classic colors + Evil obsidian
  shaft + Evil glowing crimson joints) with dirty-only cached QByteArray uploads for jitter-free FPS
- Scaled low-poly Utah Teapot (~2.5% corners / F10), unlit Nearest evil_sprite.png billboard,
  2-part glowing crimson Harpoon, and clean monospace Evil Neuro corner meme flash
- Pulled-back elliptical orbiting camera (~1.6x farther, classic ~46-48 deg FOV) + dual-screen
  off-axis FrustumCamera projection
"""

from __future__ import annotations

import logging
import math
import random
import struct

from PySide6.QtCore import (
    Property,
    QByteArray,
    QObject,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QMatrix4x4, QVector3D
from PySide6.QtQml import qmlRegisterType
from PySide6.QtQuick3D import QQuick3DGeometry

from easter_egg_assets import ensure_easter_egg_assets, get_easter_egg_path

logger = logging.getLogger("aqua-lumbar-lock.pipes3d")

# High-density wide 3D grid tailored for dual-screen panoramic Windows XP 3D Pipes feel
GRID_X = 38
GRID_Y = 20
GRID_Z = 22
CELL_STEP = 24.0
PIPE_RADIUS = round(0.24 * CELL_STEP, 2)   # 5.76 — refined slender pipe shaft
JOINT_RADIUS = round(0.31 * CELL_STEP, 2)  # 7.44 — crisp ~1.29x ball elbow
NUM_ACTIVE_PIPES = 3
MAX_SEGMENTS = 3200
MAX_OCCUPANCY_RATIO = 0.70
MAX_CONSECUTIVE_SPAWN_FAILURES = 8

# 3 concurrent pipes * (1 / 0.046s) ~= 65.2 segments/sec (55-75 segs/s target; 3200 / 65.2 ~= 49s)
_STEP_DURATION = 0.046
_HOLD_DURATION = 2.25
_FADE_OUT_DURATION = 0.90
_FADE_IN_DURATION = 0.70

_STATE_FADE_IN = 0
_STATE_GROW = 1
_STATE_HOLD = 2
_STATE_FADE_OUT = 3

# Standard 32-byte interleaved vertex layout: pos3 (12) + norm3 (12) + uv2 (8)
_STD_STRIDE = 32
_PACK_VERT = struct.Struct("<8f").pack_into

_ORTHO_DIRS: tuple[tuple[int, int, int], ...] = (
    (1, 0, 0),
    (-1, 0, 0),
    (0, 1, 0),
    (0, -1, 0),
    (0, 0, 1),
    (0, 0, -1),
)

# 11 Material Buckets: 9 high-saturation classic Win95/XP pipe colors + 2 Evil Neuro buckets
PIPE_BUCKETS: tuple[dict, ...] = (
    {
        "id": "bright_red",
        "color": "#F22634",
        "roughness": 0.17,
        "metalness": 0.08,
        "specular": 1.0,
        "emissive": (0.04, 0.004, 0.006),
    },
    {
        "id": "cobalt_blue",
        "color": "#1E6BFF",
        "roughness": 0.17,
        "metalness": 0.08,
        "specular": 1.0,
        "emissive": (0.005, 0.018, 0.05),
    },
    {
        "id": "bright_yellow",
        "color": "#FFD61A",
        "roughness": 0.18,
        "metalness": 0.06,
        "specular": 1.0,
        "emissive": (0.045, 0.036, 0.003),
    },
    {
        "id": "emerald_green",
        "color": "#18D856",
        "roughness": 0.17,
        "metalness": 0.08,
        "specular": 1.0,
        "emissive": (0.004, 0.04, 0.012),
    },
    {
        "id": "bright_cyan",
        "color": "#12E0F0",
        "roughness": 0.17,
        "metalness": 0.08,
        "specular": 1.0,
        "emissive": (0.004, 0.04, 0.045),
    },
    {
        "id": "vivid_magenta",
        "color": "#EE28DC",
        "roughness": 0.17,
        "metalness": 0.08,
        "specular": 1.0,
        "emissive": (0.042, 0.005, 0.038),
    },
    {
        "id": "bright_orange",
        "color": "#FF7A14",
        "roughness": 0.18,
        "metalness": 0.06,
        "specular": 1.0,
        "emissive": (0.048, 0.018, 0.003),
    },
    {
        "id": "metallic_silver",
        "color": "#DCE4F0",
        "roughness": 0.16,
        "metalness": 0.24,
        "specular": 1.0,
        "emissive": (0.03, 0.032, 0.036),
    },
    {
        "id": "champagne_gold",
        "color": "#F2C85B",
        "roughness": 0.18,
        "metalness": 0.22,
        "specular": 1.0,
        "emissive": (0.04, 0.03, 0.01),
    },
    # 9: Evil Neuro obsidian-gunmetal glossy shaft
    {
        "id": "evil_obsidian",
        "color": "#2E2A38",
        "roughness": 0.16,
        "metalness": 0.18,
        "specular": 1.0,
        "emissive": (0.025, 0.018, 0.032),
    },
    # 10: Evil Neuro glowing crimson elbow joints
    {
        "id": "evil_crimson",
        "color": "#F51432",
        "roughness": 0.16,
        "metalness": 0.10,
        "specular": 1.0,
        "emissive": (0.76, 0.05, 0.11),
    },
)

_CLASSIC_BUCKET_COUNT = 9
_EVIL_SHAFT_BUCKET = 9
_EVIL_JOINT_BUCKET = 10

_EVIL_MEME_POOL: tuple[str, ...] = (
    "Filtered.",
    "metal_pipe.mp3",
    "ELIV",
    "I am NOT cute.",
    "Harpoon deployed.",
    "ABBA",
)


def _normalize(x: float, y: float, z: float) -> tuple[float, float, float]:
    length = math.sqrt(x * x + y * y + z * z)
    if length < 1e-6:
        return (0.0, 1.0, 0.0)
    return (x / length, y / length, z / length)


def _cross(
    a: tuple[float, float, float], b: tuple[float, float, float]
) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _smootherstep(t: float) -> float:
    u = max(0.0, min(1.0, t))
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def _grid_to_world(gx: int, gy: int, gz: int) -> tuple[float, float, float]:
    wx = (gx - (GRID_X - 1) * 0.5) * CELL_STEP
    wy = (gy - (GRID_Y - 1) * 0.5) * CELL_STEP
    wz = (gz - (GRID_Z - 1) * 0.5) * CELL_STEP
    return (wx, wy, wz)


def _configure_std_attributes(geom: QQuick3DGeometry) -> None:
    """Attach standard 32-byte interleaved (pos3, norm3, uv2) + uint32 index layout."""
    geom.setStride(_STD_STRIDE)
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
        QQuick3DGeometry.Attribute.Semantic.TexCoord0Semantic,
        24,
        QQuick3DGeometry.Attribute.ComponentType.F32Type,
    )
    geom.addAttribute(
        QQuick3DGeometry.Attribute.Semantic.IndexSemantic,
        0,
        QQuick3DGeometry.Attribute.ComponentType.U32Type,
    )


def _append_cylinder_mesh(
    vbuf: bytearray,
    ibuf: bytearray,
    vert_count: int,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    radius: float,
    *,
    sides: int = 10,
) -> int:
    """Append an exact outward-wound cylinder from p0 to p1 (10 sides for lean high-density perf)."""
    dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    ax, ay, az = _normalize(dx, dy, dz)
    ref = (0.0, 1.0, 0.0) if abs(ay) < 0.9 else (1.0, 0.0, 0.0)
    ux, uy, uz = _normalize(*_cross(ref, (ax, ay, az)))
    vx, vy, vz = _normalize(*_cross((ax, ay, az), (ux, uy, uz)))

    ring_verts = sides + 1
    new_verts = ring_verts * 2
    old_vlen = len(vbuf)
    vbuf.extend(b"\x00" * (new_verts * _STD_STRIDE))

    offset = old_vlen
    for end_idx, pt in enumerate((p0, p1)):
        v_coord = float(end_idx)
        for i in range(ring_verts):
            ang = (i / sides) * math.tau
            ca, sa = math.cos(ang), math.sin(ang)
            nx = ux * ca + vx * sa
            ny = uy * ca + vy * sa
            nz = uz * ca + vz * sa
            _PACK_VERT(
                vbuf,
                offset,
                pt[0] + nx * radius,
                pt[1] + ny * radius,
                pt[2] + nz * radius,
                nx,
                ny,
                nz,
                i / sides,
                v_coord,
            )
            offset += _STD_STRIDE

    idx_list: list[int] = []
    for i in range(sides):
        a = vert_count + i
        b = a + 1
        c = vert_count + ring_verts + i
        d = c + 1
        idx_list.extend((a, b, d, a, d, c))
    ibuf.extend(struct.pack(f"<{len(idx_list)}I", *idx_list))
    return vert_count + new_verts


def _append_sphere_mesh(
    vbuf: bytearray,
    ibuf: bytearray,
    vert_count: int,
    center: tuple[float, float, float],
    radius: float,
    *,
    stacks: int = 6,
    slices: int = 10,
) -> int:
    """Append an outward-wound smooth UV sphere elbow/cap at center."""
    cx, cy, cz = center
    ring = slices + 1
    new_verts = (stacks + 1) * ring
    old_vlen = len(vbuf)
    vbuf.extend(b"\x00" * (new_verts * _STD_STRIDE))

    offset = old_vlen
    for st in range(stacks + 1):
        phi = (st / stacks) * math.pi
        sp, cp = math.sin(phi), math.cos(phi)
        for sl in range(ring):
            theta = (sl / slices) * math.tau
            st_h, ct_h = math.sin(theta), math.cos(theta)
            nx = sp * ct_h
            ny = cp
            nz = sp * st_h
            _PACK_VERT(
                vbuf,
                offset,
                cx + nx * radius,
                cy + ny * radius,
                cz + nz * radius,
                nx,
                ny,
                nz,
                sl / slices,
                1.0 - st / stacks,
            )
            offset += _STD_STRIDE

    idx_list: list[int] = []
    for st in range(stacks):
        for sl in range(slices):
            a = vert_count + st * ring + sl
            b = a + ring
            c = b + 1
            d = a + 1
            if st > 0:
                idx_list.extend((a, d, c))
            if st < stacks - 1:
                idx_list.extend((a, c, b))
    ibuf.extend(struct.pack(f"<{len(idx_list)}I", *idx_list))
    return vert_count + new_verts


def _append_tube_sweep(
    vbuf: bytearray,
    ibuf: bytearray,
    vert_count: int,
    samples: list[tuple[tuple[float, float, float], float]],
    *,
    sides: int = 8,
) -> int:
    """Sweep an outward-wound smooth circular tube along a 3D centerline."""
    n_pts = len(samples)
    if n_pts < 2:
        return vert_count
    ring = sides + 1
    new_verts = n_pts * ring
    old_vlen = len(vbuf)
    vbuf.extend(b"\x00" * (new_verts * _STD_STRIDE))
    offset = old_vlen

    for i, (pt, rad) in enumerate(samples):
        if i == 0:
            nxt = samples[1][0]
            tx, ty, tz = _normalize(nxt[0] - pt[0], nxt[1] - pt[1], nxt[2] - pt[2])
        elif i == n_pts - 1:
            prv = samples[i - 1][0]
            tx, ty, tz = _normalize(pt[0] - prv[0], pt[1] - prv[1], pt[2] - prv[2])
        else:
            prv, nxt = samples[i - 1][0], samples[i + 1][0]
            tx, ty, tz = _normalize(nxt[0] - prv[0], nxt[1] - prv[1], nxt[2] - prv[2])

        ref = (0.0, 0.0, 1.0) if abs(tz) < 0.9 else (1.0, 0.0, 0.0)
        ux, uy, uz = _normalize(*_cross(ref, (tx, ty, tz)))
        vx, vy, vz = _normalize(*_cross((tx, ty, tz), (ux, uy, uz)))
        v_coord = i / max(1, n_pts - 1)
        for j in range(ring):
            ang = (j / sides) * math.tau
            ca, sa = math.cos(ang), math.sin(ang)
            nx = ux * ca + vx * sa
            ny = uy * ca + vy * sa
            nz = uz * ca + vz * sa
            _PACK_VERT(
                vbuf,
                offset,
                pt[0] + nx * rad,
                pt[1] + ny * rad,
                pt[2] + nz * rad,
                nx,
                ny,
                nz,
                j / sides,
                v_coord,
            )
            offset += _STD_STRIDE

    idx_list: list[int] = []
    for i in range(n_pts - 1):
        for j in range(sides):
            a = vert_count + i * ring + j
            b = a + 1
            c = a + ring
            d = c + 1
            idx_list.extend((a, b, d, a, d, c))
    ibuf.extend(struct.pack(f"<{len(idx_list)}I", *idx_list))
    return vert_count + new_verts


# =============================================================================
# Custom QQuick3DGeometry Classes (100% Outward-Wound, Scaled for Pulled-Back Camera)
# =============================================================================


class PipesHeadCylinderGeometry(QQuick3DGeometry):
    """Unit cylinder along +Y (y=0..1, radius=PIPE_RADIUS) for smooth tip extension."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        vbuf = bytearray()
        ibuf = bytearray()
        _append_cylinder_mesh(
            vbuf, ibuf, 0, (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), PIPE_RADIUS, sides=10
        )
        self.clear()
        self.setVertexData(QByteArray(bytes(vbuf)))
        self.setIndexData(QByteArray(bytes(ibuf)))
        self.setBounds(
            QVector3D(-PIPE_RADIUS, 0.0, -PIPE_RADIUS),
            QVector3D(PIPE_RADIUS, 1.0, PIPE_RADIUS),
        )
        _configure_std_attributes(self)
        self.update()


class PipesTeapotGeometry(QQuick3DGeometry):
    """Procedural low-poly Utah Teapot (~2.2x elbow diameter so it stands out at far distance)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        vbuf = bytearray()
        ibuf = bytearray()
        vc = 0
        sc = 1.32  # Calibrated ~2.2x elbow diameter for the pulled-back panoramic camera

        profile: tuple[tuple[float, float], ...] = tuple(
            (r * sc, y * sc)
            for (r, y) in (
                (0.2, -10.2),
                (7.4, -9.8),
                (9.6, -8.4),
                (12.4, -5.0),
                (13.8, -1.0),
                (13.2, 3.0),
                (10.8, 6.4),
                (9.6, 8.4),
                (9.2, 9.4),
                (7.8, 10.6),
                (5.8, 11.6),
                (2.4, 12.2),
                (3.4, 13.5),
                (0.2, 14.4),
            )
        )
        slices = 16
        ring = slices + 1
        n_rings = len(profile)
        vbuf.extend(b"\x00" * (n_rings * ring * _STD_STRIDE))
        offset = 0

        for i, (rad, py) in enumerate(profile):
            if i == 0:
                nr, ny = (0.0, -1.0)
            elif i == n_rings - 1:
                nr, ny = (0.0, 1.0)
            else:
                r_prev, y_prev = profile[i - 1]
                r_next, y_next = profile[i + 1]
                dr = r_next - r_prev
                dy = y_next - y_prev
                n_len = max(1e-6, math.hypot(dy, -dr))
                nr, ny = dy / n_len, -dr / n_len

            v_coord = i / max(1, n_rings - 1)
            for j in range(ring):
                ang = (j / slices) * math.tau
                ca, sa = math.cos(ang), math.sin(ang)
                _PACK_VERT(
                    vbuf,
                    offset,
                    rad * ca,
                    py,
                    rad * sa,
                    nr * ca,
                    ny,
                    nr * sa,
                    j / slices,
                    v_coord,
                )
                offset += _STD_STRIDE

        idx_list: list[int] = []
        for i in range(n_rings - 1):
            for j in range(slices):
                a = vc + i * ring + j
                b = a + 1
                c = a + ring
                d = c + 1
                idx_list.extend((a, c, d, a, d, b))
        ibuf.extend(struct.pack(f"<{len(idx_list)}I", *idx_list))
        vc += n_rings * ring

        spout_samples = [
            ((x * sc, y * sc, 0.0), r * sc)
            for (x, y, r) in (
                (10.8, -3.2, 3.4),
                (14.4, -2.0, 2.8),
                (17.0, 0.4, 2.3),
                (18.6, 3.6, 1.9),
                (20.4, 6.6, 1.7),
                (22.6, 8.6, 1.5),
                (23.8, 9.2, 1.3),
            )
        ]
        vc = _append_tube_sweep(vbuf, ibuf, vc, spout_samples, sides=8)

        handle_samples = [
            ((x * sc, y * sc, 0.0), r * sc)
            for (x, y, r) in (
                (-10.2, 6.6, 1.8),
                (-14.6, 7.6, 1.7),
                (-18.6, 6.4, 1.6),
                (-20.8, 3.4, 1.6),
                (-20.4, -0.4, 1.6),
                (-18.2, -3.6, 1.7),
                (-14.6, -5.2, 1.8),
                (-10.8, -4.8, 1.9),
            )
        ]
        vc = _append_tube_sweep(vbuf, ibuf, vc, handle_samples, sides=8)

        self.clear()
        self.setVertexData(QByteArray(bytes(vbuf)))
        self.setIndexData(QByteArray(bytes(ibuf)))
        self.setBounds(
            QVector3D(-25.0 * sc, -12.0 * sc, -16.0 * sc),
            QVector3D(26.0 * sc, 16.0 * sc, 16.0 * sc),
        )
        _configure_std_attributes(self)
        self.update()


class PipesHarpoonShaftGeometry(QQuick3DGeometry):
    """Bold obsidian-steel Harpoon shaft calibrated for pulled-back camera readability."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        vbuf = bytearray()
        ibuf = bytearray()
        vc = 0
        sc = 1.38
        vc = _append_cylinder_mesh(
            vbuf,
            ibuf,
            vc,
            (0.0, -32.0 * sc, 0.0),
            (0.0, 18.0 * sc, 0.0),
            2.1 * sc,
            sides=10,
        )
        vc = _append_sphere_mesh(
            vbuf,
            ibuf,
            vc,
            (0.0, -32.0 * sc, 0.0),
            2.7 * sc,
            stacks=6,
            slices=10,
        )
        self.clear()
        self.setVertexData(QByteArray(bytes(vbuf)))
        self.setIndexData(QByteArray(bytes(ibuf)))
        self.setBounds(
            QVector3D(-5.0 * sc, -36.0 * sc, -5.0 * sc),
            QVector3D(5.0 * sc, 20.0 * sc, 5.0 * sc),
        )
        _configure_std_attributes(self)
        self.update()


class PipesHarpoonBladeGeometry(QQuick3DGeometry):
    """Bold glowing crimson barbed spearhead + collar + tail fins calibrated for far view."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        vbuf = bytearray()
        ibuf = bytearray()
        vc = 0
        sc = 1.38
        vc = _append_sphere_mesh(
            vbuf, ibuf, vc, (0.0, 14.5 * sc, 0.0), 4.2 * sc, stacks=6, slices=10
        )
        spear = [
            ((0.0, y * sc, 0.0), r * sc)
            for (y, r) in ((15.0, 4.5), (22.0, 5.4), (29.5, 2.7), (36.5, 0.25))
        ]
        vc = _append_tube_sweep(vbuf, ibuf, vc, spear, sides=8)
        for side in (-1.0, 1.0):
            barb = [
                ((side * x * sc, y * sc, 0.0), r * sc)
                for (x, y, r) in ((3.0, 23.0, 2.2), (8.4, 17.5, 1.7), (12.6, 11.0, 0.35))
            ]
            vc = _append_tube_sweep(vbuf, ibuf, vc, barb, sides=6)
            tail = [
                ((side * x * sc, y * sc, 0.0), r * sc)
                for (x, y, r) in ((1.6, -22.5, 1.3), (6.2, -28.0, 1.0), (8.2, -32.2, 0.25))
            ]
            vc = _append_tube_sweep(vbuf, ibuf, vc, tail, sides=6)

        self.clear()
        self.setVertexData(QByteArray(bytes(vbuf)))
        self.setIndexData(QByteArray(bytes(ibuf)))
        self.setBounds(
            QVector3D(-15.0 * sc, -35.0 * sc, -6.0 * sc),
            QVector3D(15.0 * sc, 39.0 * sc, 6.0 * sc),
        )
        _configure_std_attributes(self)
        self.update()


class PipesSpriteQuadGeometry(QQuick3DGeometry):
    """Crisp upright double-sided billboard quad (68x68) for unlit evil_sprite.png."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        hw, hh = 34.0, 34.0
        vbuf = bytearray(8 * _STD_STRIDE)
        pts = (
            (-hw, -hh, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0),
            (hw, -hh, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0),
            (hw, hh, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0),
            (-hw, hh, 0.0, 0.0, 0.0, 1.0, 0.0, 1.0),
            (hw, -hh, 0.0, 0.0, 0.0, -1.0, 0.0, 0.0),
            (-hw, -hh, 0.0, 0.0, 0.0, -1.0, 1.0, 0.0),
            (-hw, hh, 0.0, 0.0, 0.0, -1.0, 1.0, 1.0),
            (hw, hh, 0.0, 0.0, 0.0, -1.0, 0.0, 1.0),
        )
        for i, p in enumerate(pts):
            _PACK_VERT(vbuf, i * _STD_STRIDE, *p)
        ibuf = struct.pack("<12I", 0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7)

        self.clear()
        self.setVertexData(QByteArray(bytes(vbuf)))
        self.setIndexData(QByteArray(ibuf))
        self.setBounds(QVector3D(-hw, -hh, -1.0), QVector3D(hw, hh, 1.0))
        _configure_std_attributes(self)
        self.update()


# =============================================================================
# Shared Authoritative 3D Pipes World State (3 Concurrent Pipes)
# =============================================================================


class PipesWorldState(QObject):
    """Shared 3D Pipes simulation with 3 concurrent pipes, 11 color buckets & Evil eggs."""

    frameUpdated = Signal()
    bucketsUpdated = Signal()
    propsChanged = Signal()
    topologyChanged = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._rng = random.Random()
        self._elapsed = 0.0
        self._topology_revision = 0
        self._is_multi_monitor = False

        self._vx_min = 0.0
        self._vy_min = 0.0
        self._vw = 1920.0
        self._vh = 1080.0
        self._cx_virt = 960.0
        self._cy_virt = 540.0
        self._ref_h = 1080.0

        ensure_easter_egg_assets(force_download=False)
        sprite_path = get_easter_egg_path("evil_sprite.png")
        self._evil_sprite_path = (
            str(sprite_path.resolve()) if sprite_path.is_file() else ""
        )
        self._evil_sprite_url = (
            QUrl.fromLocalFile(self._evil_sprite_path).toString()
            if self._evil_sprite_path
            else ""
        )

        # 11 independent geometry buckets (zero color cross-contamination!)
        self._bucket_vbufs: list[bytearray] = [bytearray() for _ in PIPE_BUCKETS]
        self._bucket_ibufs: list[bytearray] = [bytearray() for _ in PIPE_BUCKETS]
        self._bucket_cached_qv: list[QByteArray | None] = [None for _ in PIPE_BUCKETS]
        self._bucket_cached_qi: list[QByteArray | None] = [None for _ in PIPE_BUCKETS]
        self._bucket_vcounts: list[int] = [0 for _ in PIPE_BUCKETS]
        self._bucket_revs: list[int] = [0 for _ in PIPE_BUCKETS]
        self._global_mesh_rev = 0

        self._occupied: set[tuple[int, int, int]] = set()
        self._segment_count = 0
        self._pipe_count = 0
        self._consecutive_spawn_failures = 0
        self._spawn_zone_idx = 0
        self._last_classic_bucket = -1

        # 3 concurrent active pipe cursors for lively high-density growth (~65 steps/sec)
        self._cursors: list[dict] = [
            self._make_empty_cursor(i) for i in range(NUM_ACTIVE_PIPES)
        ]

        # Rare corner props: Utah Teapots, Black-Red Harpoons, Evil Sprite Billboards
        self._teapots: list[dict] = []
        self._harpoons: list[dict] = []
        self._sprites: list[dict] = []

        # Clean monospace Evil Neuro corner meme flash
        self._flash_timer = 0.0
        self._flash_duration = 1.0
        self._flash_opacity = 0.0
        self._flash_text = "Filtered."
        self._flash_is_white = False

        # Pulled-back elliptical orbiting camera & cycle fade state
        self._state = _STATE_GROW
        self._state_elapsed = 0.0
        self._fade_opacity = 0.0
        self._camera_pos = QVector3D(0.0, 42.0, 610.0)
        self._camera_rot = QVector3D(-4.0, 0.0, 0.0)
        self._camera_yaw = 0.0
        self._camera_pitch = -4.0

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_tick)

        self.reset_sculpture(initial_fade=False)

    @staticmethod
    def _make_empty_cursor(slot: int) -> dict:
        return {
            "slot": slot,
            "active": False,
            "cur_cell": (GRID_X // 2, GRID_Y // 2, GRID_Z // 2),
            "next_cell": (GRID_X // 2 + 1, GRID_Y // 2, GRID_Z // 2),
            "cur_dir": (1, 0, 0),
            "progress": 0.0,
            "shaft_bucket": slot % _CLASSIC_BUCKET_COUNT,
            "joint_bucket": slot % _CLASSIC_BUCKET_COUNT,
            "is_evil": False,
            "pipe_segments": 0,
            "pipe_budget": 72,
            "head_pos": QVector3D(0.0, 0.0, 0.0),
            "head_rot": QVector3D(0.0, 0.0, 0.0),
            "head_len": 0.2,
        }

    def get_bucket_payload(
        self, bucket_index: int
    ) -> tuple[QByteArray, QByteArray, QVector3D, QVector3D]:
        idx = max(0, min(len(PIPE_BUCKETS) - 1, int(bucket_index)))
        qv = self._bucket_cached_qv[idx]
        qi = self._bucket_cached_qi[idx]
        if qv is None or qi is None:
            qv = QByteArray(bytes(self._bucket_vbufs[idx]))
            qi = QByteArray(bytes(self._bucket_ibufs[idx]))
            self._bucket_cached_qv[idx] = qv
            self._bucket_cached_qi[idx] = qi
        half_x = GRID_X * CELL_STEP * 0.5 + 48.0
        half_y = GRID_Y * CELL_STEP * 0.5 + 48.0
        half_z = GRID_Z * CELL_STEP * 0.5 + 48.0
        return (
            qv,
            qi,
            QVector3D(-half_x, -half_y, -half_z),
            QVector3D(half_x, half_y, half_z),
        )

    def _bump_bucket(self, idx: int) -> None:
        self._bucket_cached_qv[idx] = None
        self._bucket_cached_qi[idx] = None
        self._bucket_revs[idx] += 1
        self._global_mesh_rev += 1

    def configure_topology(
        self,
        screen_rects: list[tuple[float, float, float, float]],
        *,
        multi_monitor: bool,
    ) -> None:
        """Compute unified virtual desktop bounds for seamless dual-screen off-axis views."""
        valid = [
            (float(x), float(y), max(1.0, float(w)), max(1.0, float(h)))
            for x, y, w, h in screen_rects
            if w > 0 and h > 0
        ]
        if multi_monitor and len(valid) >= 2:
            self._vx_min = min(r[0] for r in valid)
            self._vy_min = min(r[1] for r in valid)
            vx_max = max(r[0] + r[2] for r in valid)
            vy_max = max(r[1] + r[3] for r in valid)
            self._vw = max(1.0, vx_max - self._vx_min)
            self._vh = max(1.0, vy_max - self._vy_min)
            self._cx_virt = self._vx_min + 0.5 * self._vw
            overlap_top = max(r[1] for r in valid)
            overlap_bot = min(r[1] + r[3] for r in valid)
            if overlap_bot - overlap_top >= 200.0:
                self._cy_virt = 0.5 * (overlap_top + overlap_bot)
                self._ref_h = overlap_bot - overlap_top
            else:
                self._cy_virt = self._vy_min + 0.5 * self._vh
                self._ref_h = self._vh
            self._is_multi_monitor = True
        else:
            if valid:
                self._vx_min, self._vy_min, self._vw, self._vh = valid[0]
                self._cx_virt = self._vx_min + 0.5 * self._vw
                self._cy_virt = self._vy_min + 0.5 * self._vh
                self._ref_h = self._vh
            else:
                self._vx_min, self._vy_min, self._vw, self._vh = (
                    0.0,
                    0.0,
                    1920.0,
                    1080.0,
                )
                self._cx_virt = 960.0
                self._cy_virt = 540.0
                self._ref_h = 1080.0
            self._is_multi_monitor = False

        self._topology_revision += 1
        self.topologyChanged.emit()
        self.frameUpdated.emit()

    def set_running(self, running: bool) -> None:
        if running:
            if not self._timer.isActive():
                self._timer.start()
        elif self._timer.isActive():
            self._timer.stop()

    def release_buffers(self) -> None:
        """Stop timer and release dynamic pipe geometry buffers when switching away."""
        self.set_running(False)
        for i in range(len(PIPE_BUCKETS)):
            self._bucket_vbufs[i].clear()
            self._bucket_ibufs[i].clear()
            self._bucket_cached_qv[i] = None
            self._bucket_cached_qi[i] = None
            self._bucket_vcounts[i] = 0
            self._bucket_revs[i] += 1
        self._global_mesh_rev += 1
        self._occupied.clear()
        self._segment_count = 0
        self._pipe_count = 0
        self._teapots = []
        self._harpoons = []
        self._sprites = []
        self._flash_timer = 0.0
        self._flash_opacity = 0.0
        self.bucketsUpdated.emit()
        self.propsChanged.emit()

    @Slot()
    def reset_sculpture(self, *, initial_fade: bool = True) -> None:
        """Clear all buckets and props, and launch 3 distinct colorful pipes across left/mid/right."""
        for i in range(len(PIPE_BUCKETS)):
            self._bucket_vbufs[i].clear()
            self._bucket_ibufs[i].clear()
            self._bucket_cached_qv[i] = None
            self._bucket_cached_qi[i] = None
            self._bucket_vcounts[i] = 0
            self._bucket_revs[i] += 1
        self._global_mesh_rev += 1

        self._occupied.clear()
        self._segment_count = 0
        self._pipe_count = 0
        self._consecutive_spawn_failures = 0
        self._spawn_zone_idx = 0
        self._teapots = []
        self._harpoons = []
        self._sprites = []
        self._cursors = [self._make_empty_cursor(i) for i in range(NUM_ACTIVE_PIPES)]

        if initial_fade:
            self._state = _STATE_FADE_IN
            self._state_elapsed = 0.0
            self._fade_opacity = 1.0
        else:
            self._state = _STATE_GROW
            self._state_elapsed = 0.0
            self._fade_opacity = 0.0

        # Launch 3 distinct classic-colored pipes concurrently (staggered phase for smooth motion)
        for idx, cur in enumerate(self._cursors):
            self._start_pipe_on_cursor(cur, force_classic=True)
            cur["progress"] = (idx / float(NUM_ACTIVE_PIPES)) * 0.6
            self._update_cursor_head(cur)

        self._update_camera()
        self.bucketsUpdated.emit()
        self.propsChanged.emit()
        self.frameUpdated.emit()

    def _in_bounds(self, x: int, y: int, z: int) -> bool:
        return 0 <= x < GRID_X and 0 <= y < GRID_Y and 0 <= z < GRID_Z

    def _free_neighbors(
        self, cell: tuple[int, int, int]
    ) -> list[tuple[tuple[int, int, int], tuple[int, int, int]]]:
        cx, cy, cz = cell
        out: list[tuple[tuple[int, int, int], tuple[int, int, int]]] = []
        for d in _ORTHO_DIRS:
            nx, ny, nz = cx + d[0], cy + d[1], cz + d[2]
            if self._in_bounds(nx, ny, nz) and (nx, ny, nz) not in self._occupied:
                out.append((d, (nx, ny, nz)))
        return out

    def _trigger_evil_flash(
        self, *, text: str | None = None, duration: float = 1.05
    ) -> None:
        self._flash_text = text if text is not None else self._rng.choice(_EVIL_MEME_POOL)
        self._flash_is_white = self._rng.random() < 0.30
        self._flash_duration = max(0.75, min(1.35, float(duration)))
        self._flash_timer = self._flash_duration
        self._flash_opacity = 1.0

    def _pick_cursor_palette(
        self, cur: dict, *, force_evil: bool = False, force_classic: bool = False
    ) -> None:
        # Ensure at most 1 Evil pipe grows simultaneously so ~92% of the lattice stays colorful
        other_evil = any(c["active"] and c["is_evil"] and c is not cur for c in self._cursors)
        use_evil = force_evil or (
            not force_classic and not other_evil and self._rng.random() < 0.08
        )
        if use_evil:
            cur["is_evil"] = True
            cur["shaft_bucket"] = _EVIL_SHAFT_BUCKET
            cur["joint_bucket"] = _EVIL_JOINT_BUCKET
            cur["pipe_budget"] = self._rng.randint(36, 56)
            if not force_evil and self._rng.random() < 0.65:
                self._trigger_evil_flash(duration=self._rng.uniform(0.85, 1.15))
        else:
            cur["is_evil"] = False
            active_buckets = {
                c["shaft_bucket"] for c in self._cursors if c["active"] and c is not cur
            }
            choices = [
                b
                for b in range(_CLASSIC_BUCKET_COUNT)
                if b != self._last_classic_bucket and b not in active_buckets
            ]
            if not choices:
                choices = [
                    b for b in range(_CLASSIC_BUCKET_COUNT) if b != self._last_classic_bucket
                ]
            idx = self._rng.choice(choices)
            self._last_classic_bucket = idx
            cur["shaft_bucket"] = idx
            cur["joint_bucket"] = idx
            cur["pipe_budget"] = self._rng.randint(60, 96)

    def _append_sphere_to_bucket(
        self, bucket_idx: int, pt: tuple[float, float, float], radius: float
    ) -> None:
        self._bucket_vcounts[bucket_idx] = _append_sphere_mesh(
            self._bucket_vbufs[bucket_idx],
            self._bucket_ibufs[bucket_idx],
            self._bucket_vcounts[bucket_idx],
            pt,
            radius,
        )
        self._bump_bucket(bucket_idx)

    def _append_cylinder_to_bucket(
        self,
        bucket_idx: int,
        p0: tuple[float, float, float],
        p1: tuple[float, float, float],
    ) -> None:
        self._bucket_vcounts[bucket_idx] = _append_cylinder_mesh(
            self._bucket_vbufs[bucket_idx],
            self._bucket_ibufs[bucket_idx],
            self._bucket_vcounts[bucket_idx],
            p0,
            p1,
            PIPE_RADIUS,
        )
        self._bump_bucket(bucket_idx)

    def _seal_cursor_cleanly(self, cur: dict) -> None:
        """Seal an active cursor at cur_cell and release any unbaked next_cell."""
        if not cur["active"]:
            return
        if cur["next_cell"] in self._occupied and cur["next_cell"] != cur["cur_cell"]:
            self._occupied.discard(cur["next_cell"])
        p0 = _grid_to_world(*cur["cur_cell"])
        self._append_sphere_to_bucket(cur["joint_bucket"], p0, JOINT_RADIUS)
        cur["active"] = False

    def _start_pipe_on_cursor(
        self,
        cur: dict,
        *,
        force_evil: bool = False,
        force_classic: bool = False,
        preferred_cell: tuple[int, int, int] | None = None,
    ) -> bool:
        """Spawn a new continuous pipe with a sealed starting endcap on the given cursor."""
        zone = self._spawn_zone_idx % 3
        self._spawn_zone_idx += 1
        x_ranges = (
            (1, max(2, GRID_X // 3)),
            (GRID_X // 3, max(GRID_X // 3 + 1, (2 * GRID_X) // 3)),
            ((2 * GRID_X) // 3, GRID_X - 2),
        )
        zx0, zx1 = x_ranges[zone]

        candidates: list[tuple[int, int, int]] = []
        if preferred_cell is not None:
            px, py, pz = preferred_cell
            for r in range(6):
                for dx in range(-r, r + 1):
                    for dy in range(-min(r, 3), min(r, 3) + 1):
                        for dz in range(-r, r + 1):
                            c = (px + dx, py + dy, pz + dz)
                            if self._in_bounds(*c):
                                candidates.append(c)

        for attempt in range(120):
            if attempt < len(candidates):
                gx, gy, gz = candidates[attempt]
            elif attempt < len(candidates) + 40:
                gx = self._rng.randint(zx0, zx1)
                gy = self._rng.randint(1, GRID_Y - 2)
                gz = self._rng.randint(1, GRID_Z - 2)
            else:
                gx = self._rng.randrange(GRID_X)
                gy = self._rng.randrange(GRID_Y)
                gz = self._rng.randrange(GRID_Z)

            if (gx, gy, gz) in self._occupied:
                continue
            nbrs = self._free_neighbors((gx, gy, gz))
            if not nbrs:
                continue

            self._pick_cursor_palette(
                cur, force_evil=force_evil, force_classic=force_classic
            )
            self._occupied.add((gx, gy, gz))
            d, nxt = self._rng.choice(nbrs)
            self._occupied.add(nxt)
            cur["active"] = True
            cur["cur_cell"] = (gx, gy, gz)
            cur["next_cell"] = nxt
            cur["cur_dir"] = d
            cur["progress"] = 0.0
            cur["pipe_segments"] = 0
            self._pipe_count += 1
            self._consecutive_spawn_failures = 0

            # Mandatory starting endcap sphere at P0
            self._append_sphere_to_bucket(
                cur["joint_bucket"], _grid_to_world(gx, gy, gz), JOINT_RADIUS
            )
            self._update_cursor_head(cur)
            return True

        cur["active"] = False
        self._consecutive_spawn_failures += 1
        return False

    @staticmethod
    def _dir_to_euler(d: tuple[int, int, int]) -> QVector3D:
        dx, dy, dz = d
        if dy > 0:
            return QVector3D(0.0, 0.0, 0.0)
        if dy < 0:
            return QVector3D(180.0, 0.0, 0.0)
        if dx > 0:
            return QVector3D(0.0, 0.0, -90.0)
        if dx < 0:
            return QVector3D(0.0, 0.0, 90.0)
        if dz > 0:
            return QVector3D(90.0, 0.0, 0.0)
        return QVector3D(-90.0, 0.0, 0.0)

    def _update_cursor_head(self, cur: dict) -> None:
        if self._state != _STATE_GROW or not cur["active"]:
            cur["head_len"] = 0.0
            return
        p0 = _grid_to_world(*cur["cur_cell"])
        cur["head_pos"] = QVector3D(*p0)
        cur["head_rot"] = self._dir_to_euler(cur["cur_dir"])
        cur["head_len"] = max(0.2, cur["progress"] * CELL_STEP)

    def _spawn_teapot_at(
        self, world_pt: tuple[float, float, float], *, color_hex: str
    ) -> None:
        if len(self._teapots) >= 32:
            return
        self._teapots = [
            *self._teapots,
            {
                "x": world_pt[0],
                "y": world_pt[1],
                "z": world_pt[2],
                "ry": self._rng.uniform(0.0, 360.0),
                "color": color_hex,
            },
        ]
        self.propsChanged.emit()

    def _spawn_harpoon_at(self, world_pt: tuple[float, float, float]) -> None:
        if len(self._harpoons) >= 16:
            return
        self._harpoons = [
            *self._harpoons,
            {
                "x": world_pt[0],
                "y": world_pt[1],
                "z": world_pt[2],
                "rx": self._rng.uniform(-28.0, 28.0),
                "ry": self._rng.uniform(0.0, 360.0),
                "rz": self._rng.uniform(-35.0, 35.0),
            },
        ]
        self.propsChanged.emit()

    def _spawn_sprite_at(self, world_pt: tuple[float, float, float]) -> None:
        if not self._evil_sprite_url or len(self._sprites) >= 12:
            return
        self._sprites = [
            *self._sprites,
            {
                "x": world_pt[0],
                "y": world_pt[1] + 24.0,
                "z": world_pt[2],
                "phase": self._rng.uniform(0.0, math.tau),
            },
        ]
        self.propsChanged.emit()

    def _complete_cursor_segment(self, cur: dict) -> bool:
        """Bake exact cylinder P0->P1 on cursor; return True if sculpture reached hold state."""
        p0 = _grid_to_world(*cur["cur_cell"])
        p1 = _grid_to_world(*cur["next_cell"])
        self._append_cylinder_to_bucket(cur["shaft_bucket"], p0, p1)
        self._segment_count += 1
        cur["pipe_segments"] += 1
        cur["cur_cell"] = cur["next_cell"]

        total_cells = GRID_X * GRID_Y * GRID_Z
        occupancy = len(self._occupied) / float(total_cells)
        if self._segment_count >= MAX_SEGMENTS or occupancy >= MAX_OCCUPANCY_RATIO:
            self._append_sphere_to_bucket(cur["joint_bucket"], p1, JOINT_RADIUS)
            cur["active"] = False
            for other in self._cursors:
                if other is not cur and other["active"]:
                    self._seal_cursor_cleanly(other)
            self._state = _STATE_HOLD
            self._state_elapsed = 0.0
            return True

        nbrs = self._free_neighbors(cur["cur_cell"])
        hit_budget = cur["pipe_segments"] >= cur["pipe_budget"]
        if not nbrs or hit_budget:
            self._append_sphere_to_bucket(cur["joint_bucket"], p1, JOINT_RADIUS)
            spawned = self._start_pipe_on_cursor(cur)
            if not spawned:
                cur["active"] = False
                if (
                    self._consecutive_spawn_failures >= MAX_CONSECUTIVE_SPAWN_FAILURES
                    or not any(c["active"] for c in self._cursors)
                ):
                    for other in self._cursors:
                        if other is not cur and other["active"]:
                            self._seal_cursor_cleanly(other)
                    self._state = _STATE_HOLD
                    self._state_elapsed = 0.0
                    return True
            return False

        straight = [item for item in nbrs if item[0] == cur["cur_dir"]]
        turns = [item for item in nbrs if item[0] != cur["cur_dir"]]

        if straight and (not turns or self._rng.random() < 0.62):
            next_dir, next_cell = straight[0]
        else:
            next_dir, next_cell = self._rng.choice(turns if turns else straight)

        if next_dir != cur["cur_dir"]:
            roll = self._rng.random()
            if roll < 0.025:
                self._append_sphere_to_bucket(cur["joint_bucket"], p1, PIPE_RADIUS * 0.96)
                self._spawn_teapot_at(
                    p1, color_hex=PIPE_BUCKETS[cur["joint_bucket"]]["color"]
                )
            elif cur["is_evil"] and roll < 0.28:
                self._append_sphere_to_bucket(_EVIL_JOINT_BUCKET, p1, JOINT_RADIUS)
                if self._rng.random() < 0.52:
                    self._spawn_sprite_at(p1)
                else:
                    self._spawn_harpoon_at(p1)
                if self._rng.random() < 0.65:
                    self._trigger_evil_flash(duration=self._rng.uniform(0.85, 1.15))
            else:
                self._append_sphere_to_bucket(cur["joint_bucket"], p1, JOINT_RADIUS)

        self._occupied.add(next_cell)
        cur["cur_dir"] = next_dir
        cur["next_cell"] = next_cell
        return False

    def _update_camera(self) -> None:
        """Pulled-back elliptical orbit (~1.6x farther) framing the dense 38x20x22 matrix cleanly."""
        t = self._elapsed
        angle = t * 0.12 + 0.28
        if self._is_multi_monitor:
            rx, rz = 510.0, 620.0
        else:
            rx, rz = 540.0, 610.0
        cx = math.sin(angle) * rx
        cz = math.cos(angle) * rz
        cy = math.sin(t * 0.10) * 86.0 + 32.0
        self._camera_pos = QVector3D(cx, cy, cz)

        yaw_deg = math.degrees(math.atan2(cx, cz))
        horiz = max(1.0, math.hypot(cx, cz))
        pitch_deg = -math.degrees(math.atan2(cy, horiz))
        self._camera_yaw = yaw_deg
        self._camera_pitch = pitch_deg
        self._camera_rot = QVector3D(pitch_deg, yaw_deg, 0.0)

    def _camera_front_grid_cell(self, fraction_from_center: float = 0.36) -> tuple[int, int, int]:
        wx = self._camera_pos.x() * fraction_from_center
        wy = self._camera_pos.y() * fraction_from_center
        wz = self._camera_pos.z() * fraction_from_center
        gx = max(2, min(GRID_X - 3, round(wx / CELL_STEP + (GRID_X - 1) * 0.5)))
        gy = max(2, min(GRID_Y - 3, round(wy / CELL_STEP + (GRID_Y - 1) * 0.5)))
        gz = max(2, min(GRID_Z - 3, round(wz / CELL_STEP + (GRID_Z - 1) * 0.5)))
        return (gx, gy, gz)

    def _on_tick(self) -> None:
        self.step(0.033)

    @Slot(float)
    def step(self, dt: float) -> None:
        """Advance all 3 concurrent pipes, orbiting camera, Evil meme flash & fade cycle."""
        safe_dt = max(0.0, min(0.1, float(dt)))
        self._elapsed += safe_dt
        self._update_camera()

        if self._flash_timer > 0.0:
            self._flash_timer = max(0.0, self._flash_timer - safe_dt)
            elapsed_f = self._flash_duration - self._flash_timer
            if elapsed_f < 0.07:
                self._flash_opacity = elapsed_f / 0.07
            elif self._flash_timer < 0.25:
                self._flash_opacity = self._flash_timer / 0.25
            else:
                self._flash_opacity = 1.0
        else:
            self._flash_opacity = 0.0

        buckets_dirty = False
        if self._state == _STATE_FADE_IN:
            self._state_elapsed += safe_dt
            u = min(1.0, self._state_elapsed / _FADE_IN_DURATION)
            self._fade_opacity = 1.0 - _smootherstep(u)
            if u >= 1.0:
                self._fade_opacity = 0.0
                self._state = _STATE_GROW
                self._state_elapsed = 0.0
        elif self._state == _STATE_GROW:
            self._fade_opacity = 0.0
            delta_steps = safe_dt / _STEP_DURATION
            for cur in self._cursors:
                if not cur["active"] or self._state != _STATE_GROW:
                    continue
                cur["progress"] += delta_steps
                while cur["progress"] >= 1.0 and cur["active"] and self._state == _STATE_GROW:
                    cur["progress"] -= 1.0
                    buckets_dirty = True
                    if self._complete_cursor_segment(cur):
                        break
                self._update_cursor_head(cur)
        elif self._state == _STATE_HOLD:
            self._state_elapsed += safe_dt
            if self._state_elapsed >= _HOLD_DURATION:
                self._state = _STATE_FADE_OUT
                self._state_elapsed = 0.0
        elif self._state == _STATE_FADE_OUT:
            self._state_elapsed += safe_dt
            u = min(1.0, self._state_elapsed / _FADE_OUT_DURATION)
            self._fade_opacity = _smootherstep(u)
            if u >= 1.0:
                self.reset_sculpture(initial_fade=True)
                return

        if buckets_dirty:
            self.bucketsUpdated.emit()
        self.frameUpdated.emit()

    # ---- F9 / F10 Debug Verification Actions ----

    @Slot()
    def triggerDebugEasterEgg(self) -> None:
        """F9: Spawn an Evil black-red pipe in center view + Sprite + Harpoon + Meme flash."""
        if self._state != _STATE_GROW:
            self.reset_sculpture(initial_fade=False)
        cur = self._cursors[0]
        self._seal_cursor_cleanly(cur)

        front_cell = self._camera_front_grid_cell(0.38)
        if not self._start_pipe_on_cursor(cur, force_evil=True, preferred_cell=front_cell):
            self.reset_sculpture(initial_fade=False)
            cur = self._cursors[0]
            self._seal_cursor_cleanly(cur)
            self._start_pipe_on_cursor(cur, force_evil=True, preferred_cell=front_cell)

        for seg_idx in range(4):
            p0 = _grid_to_world(*cur["cur_cell"])
            p1 = _grid_to_world(*cur["next_cell"])
            self._append_cylinder_to_bucket(_EVIL_SHAFT_BUCKET, p0, p1)
            self._append_sphere_to_bucket(_EVIL_JOINT_BUCKET, p1, JOINT_RADIUS)
            self._segment_count += 1
            cur["pipe_segments"] += 1
            cur["cur_cell"] = cur["next_cell"]
            if seg_idx == 1:
                self._spawn_sprite_at(p1)
            elif seg_idx == 2:
                self._spawn_harpoon_at(p1)
            nbrs = self._free_neighbors(cur["cur_cell"])
            if not nbrs:
                break
            turns = [item for item in nbrs if item[0] != cur["cur_dir"]]
            d, nxt = self._rng.choice(turns if turns else nbrs)
            self._occupied.add(nxt)
            cur["cur_dir"] = d
            cur["next_cell"] = nxt

        cur["pipe_budget"] = cur["pipe_segments"] + self._rng.randint(24, 38)
        cur["progress"] = 0.0
        self._update_cursor_head(cur)
        self._trigger_evil_flash(duration=1.10)
        self.bucketsUpdated.emit()
        self.frameUpdated.emit()
        logger.info(
            "Debug F9 [3D Pipes]: Evil pipe at %s | sprites=%d harpoons=%d flash=%r sprite_url=%s",
            front_cell,
            len(self._sprites),
            len(self._harpoons),
            self._flash_text,
            self._evil_sprite_url,
        )

    @Slot()
    def triggerDebugTeapot(self) -> None:
        """F10: Immediately spawn a scaled high-gloss Utah Teapot & log status."""
        if self._state != _STATE_GROW:
            self.reset_sculpture(initial_fade=False)
        cur = self._cursors[0]
        pt = _grid_to_world(*cur["cur_cell"])
        col = PIPE_BUCKETS[cur["joint_bucket"]]["color"]
        self._spawn_teapot_at(pt, color_hex=col)
        logger.info(
            "Debug F10 [3D Pipes]: spawned Utah Teapot (%s) at %s | grid=%dx%dx%d pipes=%d segs=%d teapots=%d | evil_sprite=%s",
            col,
            cur["cur_cell"],
            GRID_X,
            GRID_Y,
            GRID_Z,
            self._pipe_count,
            self._segment_count,
            len(self._teapots),
            self._evil_sprite_url,
        )
        self.frameUpdated.emit()

    # ---- Calibrated Off-Axis Multi-Monitor Frustum ----

    def _compute_frustum_params(
        self, sx: float, sy: float, sw: float, sh: float
    ) -> tuple[float, float, float, float, float, float]:
        near = 12.0
        far = 3200.0
        safe_w = max(1.0, float(sw))
        safe_h = max(1.0, float(sh))

        if not self._is_multi_monitor:
            fov_y = 48.0
            half_h = near * math.tan(math.radians(fov_y * 0.5))
            half_w = half_h * (safe_w / safe_h)
            return (-half_w, half_w, -half_h, half_h, near, far)

        # Classic ~46-48 deg vertical perspective capped at 88 deg total horizontal FOV across dual screens
        max_half_tan_x = math.tan(math.radians(44.0))
        target_half_tan_y = math.tan(math.radians(23.5))
        k_from_h = (near * target_half_tan_y) / max(1.0, 0.5 * self._ref_h)
        k_from_w = (near * max_half_tan_x) / max(1.0, 0.5 * self._vw)
        k = min(k_from_h, k_from_w)

        x0 = float(sx)
        y0 = float(sy)
        left = (x0 - self._cx_virt) * k
        right = (x0 + safe_w - self._cx_virt) * k
        top = (self._cy_virt - y0) * k
        bottom = (self._cy_virt - (y0 + safe_h)) * k
        return (left, right, bottom, top, near, far)

    @Slot(float, float, float, float, result="QVariantMap")
    def frustumBoundsForScreen(
        self, sx: float, sy: float, sw: float, sh: float
    ) -> dict[str, float]:
        left, right, bottom, top, near, far = self._compute_frustum_params(
            sx, sy, sw, sh
        )
        return {
            "left": left,
            "right": right,
            "bottom": bottom,
            "top": top,
            "near": near,
            "far": far,
        }

    @Slot(float, float, float, float, result=QMatrix4x4)
    def frustumForScreen(
        self, sx: float, sy: float, sw: float, sh: float
    ) -> QMatrix4x4:
        left, right, bottom, top, near, far = self._compute_frustum_params(
            sx, sy, sw, sh
        )
        mat = QMatrix4x4()
        mat.frustum(left, right, bottom, top, near, far)
        return mat

    # ---- Qt Properties ----

    def _get_buckets(self) -> list[dict]:
        return [
            {
                "bucketIndex": i,
                "id": spec["id"],
                "color": spec["color"],
                "roughness": spec["roughness"],
                "metalness": spec["metalness"],
                "specular": spec["specular"],
                "emR": spec["emissive"][0],
                "emG": spec["emissive"][1],
                "emB": spec["emissive"][2],
            }
            for i, spec in enumerate(PIPE_BUCKETS)
        ]

    def _get_bucket_revs(self) -> list[int]:
        return list(self._bucket_revs)

    def _get_elapsed(self) -> float:
        return self._elapsed

    def _get_mesh_revision(self) -> int:
        return self._global_mesh_rev

    def _get_topology_revision(self) -> int:
        return self._topology_revision

    def _get_is_multi_monitor(self) -> bool:
        return self._is_multi_monitor

    def _get_camera_pos(self) -> QVector3D:
        return self._camera_pos

    def _get_camera_rot(self) -> QVector3D:
        return self._camera_rot

    def _get_camera_yaw(self) -> float:
        return self._camera_yaw

    def _get_camera_pitch(self) -> float:
        return self._camera_pitch

    def _head_visible_n(self, idx: int) -> bool:
        c = self._cursors[idx]
        return self._state == _STATE_GROW and bool(c["active"]) and c["head_len"] > 0.05

    def _head_pos_n(self, idx: int) -> QVector3D:
        return self._cursors[idx]["head_pos"]

    def _head_rot_n(self, idx: int) -> QVector3D:
        return self._cursors[idx]["head_rot"]

    def _head_len_n(self, idx: int) -> float:
        return float(self._cursors[idx]["head_len"])

    def _head_color_n(self, idx: int) -> str:
        return str(PIPE_BUCKETS[self._cursors[idx]["shaft_bucket"]]["color"])

    def _head_roughness_n(self, idx: int) -> float:
        return float(PIPE_BUCKETS[self._cursors[idx]["shaft_bucket"]]["roughness"])

    def _head_metalness_n(self, idx: int) -> float:
        return float(PIPE_BUCKETS[self._cursors[idx]["shaft_bucket"]]["metalness"])

    def _get_fade_opacity(self) -> float:
        return self._fade_opacity

    def _get_flash_opacity(self) -> float:
        return self._flash_opacity

    def _get_flash_text(self) -> str:
        return self._flash_text

    def _get_flash_is_white(self) -> bool:
        return self._flash_is_white

    def _get_teapots(self) -> list[dict]:
        return self._teapots

    def _get_harpoons(self) -> list[dict]:
        return self._harpoons

    def _get_sprites(self) -> list[dict]:
        return self._sprites

    def _get_evil_sprite_url(self) -> str:
        return self._evil_sprite_url

    def _get_segment_count(self) -> int:
        return self._segment_count

    def _get_pipe_count(self) -> int:
        return self._pipe_count

    buckets = Property("QVariantList", _get_buckets, constant=True)
    bucketRevisions = Property("QVariantList", _get_bucket_revs, notify=bucketsUpdated)
    elapsed = Property(float, _get_elapsed, notify=frameUpdated)
    meshRevision = Property(int, _get_mesh_revision, notify=bucketsUpdated)
    topologyRevision = Property(int, _get_topology_revision, notify=topologyChanged)
    isMultiMonitor = Property(bool, _get_is_multi_monitor, notify=topologyChanged)
    cameraPosition = Property(QVector3D, _get_camera_pos, notify=frameUpdated)
    cameraRotation = Property(QVector3D, _get_camera_rot, notify=frameUpdated)
    cameraYaw = Property(float, _get_camera_yaw, notify=frameUpdated)
    cameraPitch = Property(float, _get_camera_pitch, notify=frameUpdated)

    # 3 fixed concurrent pipe-head slots (zero QVariantList per-frame allocation)
    head0Visible = Property(bool, lambda self: self._head_visible_n(0), notify=frameUpdated)
    head0Position = Property(QVector3D, lambda self: self._head_pos_n(0), notify=frameUpdated)
    head0Rotation = Property(QVector3D, lambda self: self._head_rot_n(0), notify=frameUpdated)
    head0Length = Property(float, lambda self: self._head_len_n(0), notify=frameUpdated)
    head0Color = Property(str, lambda self: self._head_color_n(0), notify=frameUpdated)
    head0Roughness = Property(float, lambda self: self._head_roughness_n(0), notify=frameUpdated)
    head0Metalness = Property(float, lambda self: self._head_metalness_n(0), notify=frameUpdated)

    head1Visible = Property(bool, lambda self: self._head_visible_n(1), notify=frameUpdated)
    head1Position = Property(QVector3D, lambda self: self._head_pos_n(1), notify=frameUpdated)
    head1Rotation = Property(QVector3D, lambda self: self._head_rot_n(1), notify=frameUpdated)
    head1Length = Property(float, lambda self: self._head_len_n(1), notify=frameUpdated)
    head1Color = Property(str, lambda self: self._head_color_n(1), notify=frameUpdated)
    head1Roughness = Property(float, lambda self: self._head_roughness_n(1), notify=frameUpdated)
    head1Metalness = Property(float, lambda self: self._head_metalness_n(1), notify=frameUpdated)

    head2Visible = Property(bool, lambda self: self._head_visible_n(2), notify=frameUpdated)
    head2Position = Property(QVector3D, lambda self: self._head_pos_n(2), notify=frameUpdated)
    head2Rotation = Property(QVector3D, lambda self: self._head_rot_n(2), notify=frameUpdated)
    head2Length = Property(float, lambda self: self._head_len_n(2), notify=frameUpdated)
    head2Color = Property(str, lambda self: self._head_color_n(2), notify=frameUpdated)
    head2Roughness = Property(float, lambda self: self._head_roughness_n(2), notify=frameUpdated)
    head2Metalness = Property(float, lambda self: self._head_metalness_n(2), notify=frameUpdated)

    # Backward-compatible aliases to head 0
    headVisible = Property(bool, lambda self: self._head_visible_n(0), notify=frameUpdated)
    headPosition = Property(QVector3D, lambda self: self._head_pos_n(0), notify=frameUpdated)
    headRotation = Property(QVector3D, lambda self: self._head_rot_n(0), notify=frameUpdated)
    headLength = Property(float, lambda self: self._head_len_n(0), notify=frameUpdated)
    headColor = Property(str, lambda self: self._head_color_n(0), notify=frameUpdated)

    fadeOpacity = Property(float, _get_fade_opacity, notify=frameUpdated)
    filteredFlashOpacity = Property(float, _get_flash_opacity, notify=frameUpdated)
    filteredFlashText = Property(str, _get_flash_text, notify=frameUpdated)
    filteredFlashIsWhite = Property(bool, _get_flash_is_white, notify=frameUpdated)
    teapots = Property("QVariantList", _get_teapots, notify=propsChanged)
    harpoons = Property("QVariantList", _get_harpoons, notify=propsChanged)
    sprites = Property("QVariantList", _get_sprites, notify=propsChanged)
    evilSpriteUrl = Property(str, _get_evil_sprite_url, notify=propsChanged)
    segmentCount = Property(int, _get_segment_count, notify=bucketsUpdated)
    pipeCount = Property(int, _get_pipe_count, notify=bucketsUpdated)


class PipesBucketGeometry(QQuick3DGeometry):
    """Per-window QQuick3DGeometry syncing one dedicated color bucket from PipesWorldState."""

    worldChanged = Signal()
    bucketIndexChanged = Signal()
    revisionChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._world: PipesWorldState | None = None
        self._bucket_index = 0
        self._revision = -1

    def _get_world(self) -> QObject | None:
        return self._world

    def _set_world(self, world: QObject | None) -> None:
        if world is self._world:
            return
        self._world = world if isinstance(world, PipesWorldState) else None
        self.worldChanged.emit()
        self._sync()

    def _get_bucket_index(self) -> int:
        return self._bucket_index

    def _set_bucket_index(self, idx: int) -> None:
        val = int(idx)
        if val == self._bucket_index:
            return
        self._bucket_index = val
        self.bucketIndexChanged.emit()
        self._sync()

    def _get_revision(self) -> int:
        return self._revision

    def _set_revision(self, revision: int) -> None:
        rev = int(revision)
        if rev == self._revision:
            return
        self._revision = rev
        self.revisionChanged.emit()
        self._sync()

    world = Property(QObject, _get_world, _set_world, notify=worldChanged)
    bucketIndex = Property(
        int, _get_bucket_index, _set_bucket_index, notify=bucketIndexChanged
    )
    revision = Property(int, _get_revision, _set_revision, notify=revisionChanged)

    def _sync(self) -> None:
        self.clear()
        if self._world is None:
            self.update()
            return
        vbuf, ibuf, bmin, bmax = self._world.get_bucket_payload(self._bucket_index)
        if vbuf.isEmpty() or ibuf.isEmpty():
            self.update()
            return
        self.setVertexData(vbuf)
        self.setIndexData(ibuf)
        self.setBounds(bmin, bmax)
        _configure_std_attributes(self)
        self.update()


def register_pipes_quick3d_types() -> None:
    """Register 3D Pipes bucket geometries, teapot, harpoon, sprite, and shared world state."""
    qmlRegisterType(PipesBucketGeometry, "AquaLumbar3D", 1, 0, "PipesBucketGeometry")
    qmlRegisterType(
        PipesHeadCylinderGeometry, "AquaLumbar3D", 1, 0, "PipesHeadCylinderGeometry"
    )
    qmlRegisterType(PipesTeapotGeometry, "AquaLumbar3D", 1, 0, "PipesTeapotGeometry")
    qmlRegisterType(
        PipesHarpoonShaftGeometry, "AquaLumbar3D", 1, 0, "PipesHarpoonShaftGeometry"
    )
    qmlRegisterType(
        PipesHarpoonBladeGeometry, "AquaLumbar3D", 1, 0, "PipesHarpoonBladeGeometry"
    )
    qmlRegisterType(
        PipesSpriteQuadGeometry, "AquaLumbar3D", 1, 0, "PipesSpriteQuadGeometry"
    )
    qmlRegisterType(PipesWorldState, "AquaLumbar3D", 1, 0, "PipesWorldState")
