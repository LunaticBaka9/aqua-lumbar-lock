"""Procedural classic Windows 95/98/XP 3D Pipes screensaver backend for Qt Quick 3D.

Provides:
- 18x12x18 integer 3D grid with occupancy tracking & orthogonal pipe growth
- High-performance merged vertex-colored QQuick3DGeometry (1 draw call for all finalized
  cylinders + sphere elbows/caps) + smooth 30fps growing head cylinder
- Authentic classic glossy plastic/metallic color palette + ~8% Evil Neuro obsidian-metal/crimson pipe
- Procedural low-poly Utah Teapot (~2.5% corner easter egg)
- Evil Neuro corner easter eggs (~2%): Black-Red Harpoon or floating evil_sprite.png plaque
- Brief dark-red retro monospace "Filtered." corner flash (0.6s-1.0s)
- Smooth orbiting camera + unified-scale dual-screen off-axis FrustumCamera projection
- Debug hooks for F9 (Evil Neuro showcase) & F10 (instant Utah Teapot)
"""

from __future__ import annotations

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

GRID_X = 18
GRID_Y = 12
GRID_Z = 18
CELL_STEP = 28.0
PIPE_RADIUS = 5.4
JOINT_RADIUS = 6.9
MAX_SEGMENTS = 260
MAX_CONSECUTIVE_DEAD_ENDS = 14

_STEP_DURATION = 0.105
_HOLD_DURATION = 1.35
_FADE_OUT_DURATION = 0.85
_FADE_IN_DURATION = 0.70

_STATE_FADE_IN = 0
_STATE_GROW = 1
_STATE_HOLD = 2
_STATE_FADE_OUT = 3

# Stride = 48 bytes: pos3 (12) + norm3 (12) + uv2 (8) + color4 (16)
_PIPE_STRIDE = 48
_PACK_VERT = struct.Struct("<12f").pack_into

_ORTHO_DIRS: tuple[tuple[int, int, int], ...] = (
    (1, 0, 0),
    (-1, 0, 0),
    (0, 1, 0),
    (0, -1, 0),
    (0, 0, 1),
    (0, 0, -1),
)

# Classic Windows 95/98 3D Pipes glossy colors (linear-friendly vibrant RGB tuples + hex)
_CLASSIC_PIPE_COLORS: tuple[tuple[tuple[float, float, float], str], ...] = (
    ((0.12, 0.74, 0.92), "#1FBDEA"),  # Cyan
    ((0.16, 0.42, 0.94), "#296BF0"),  # Cobalt Blue
    ((0.16, 0.80, 0.36), "#29CC5C"),  # Emerald Green
    ((0.96, 0.76, 0.14), "#F5C224"),  # Golden Yellow
    ((0.94, 0.42, 0.14), "#F06B24"),  # Tangerine Orange
    ((0.76, 0.24, 0.88), "#C23DE0"),  # Violet Magenta
    ((0.88, 0.20, 0.24), "#E0333D"),  # Classic Red
    ((0.78, 0.82, 0.86), "#C7D1DB"),  # Chrome Silver
    ((0.20, 0.84, 0.68), "#33D6AD"),  # Mint Teal
)

# Evil Neuro exclusive dark obsidian metal shaft + glossy crimson joints
_EVIL_SHAFT_RGB = (0.09, 0.08, 0.11)
_EVIL_JOINT_RGB = (0.86, 0.07, 0.15)
_EVIL_JOINT_HEX = "#DB1226"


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


def _configure_colored_attributes(geom: QQuick3DGeometry) -> None:
    """Attach interleaved (pos3, norm3, uv2, color4) float32 + uint32 index layout."""
    geom.setStride(_PIPE_STRIDE)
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
        QQuick3DGeometry.Attribute.Semantic.ColorSemantic,
        32,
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
    rgb: tuple[float, float, float],
    *,
    sides: int = 12,
) -> int:
    """Append an axis-aligned or arbitrary smooth cylinder between p0 and p1."""
    dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    ax, ay, az = _normalize(dx, dy, dz)
    # Pick orthonormal basis (u, v) perpendicular to axis
    ref = (0.0, 1.0, 0.0) if abs(ay) < 0.9 else (1.0, 0.0, 0.0)
    ux, uy, uz = _normalize(*_cross(ref, (ax, ay, az)))
    vx, vy, vz = _normalize(*_cross((ax, ay, az), (ux, uy, uz)))

    r_c, g_c, b_c = rgb
    ring_verts = sides + 1
    new_verts = ring_verts * 2
    old_vlen = len(vbuf)
    vbuf.extend(b"\x00" * (new_verts * _PIPE_STRIDE))

    offset = old_vlen
    for end_idx, pt in enumerate((p0, p1)):
        v_coord = float(end_idx)
        for i in range(ring_verts):
            ang = (i / sides) * math.tau
            ca, sa = math.cos(ang), math.sin(ang)
            nx = ux * ca + vx * sa
            ny = uy * ca + vy * sa
            nz = uz * ca + vz * sa
            px = pt[0] + nx * radius
            py = pt[1] + ny * radius
            pz = pt[2] + nz * radius
            _PACK_VERT(
                vbuf,
                offset,
                px,
                py,
                pz,
                nx,
                ny,
                nz,
                i / sides,
                v_coord,
                r_c,
                g_c,
                b_c,
                1.0,
            )
            offset += _PIPE_STRIDE

    idx_list: list[int] = []
    for i in range(sides):
        a = vert_count + i
        b = a + 1
        c = vert_count + ring_verts + i
        d = c + 1
        # Check winding: (p1 - p0) x tangent points outward for (a, c, d), (a, d, b)
        idx_list.extend((a, b, d, a, d, c))
    ibuf.extend(struct.pack(f"<{len(idx_list)}I", *idx_list))
    return vert_count + new_verts


def _append_sphere_mesh(
    vbuf: bytearray,
    ibuf: bytearray,
    vert_count: int,
    center: tuple[float, float, float],
    radius: float,
    rgb: tuple[float, float, float],
    *,
    stacks: int = 8,
    slices: int = 12,
) -> int:
    """Append a glossy UV sphere joint/cap at center."""
    cx, cy, cz = center
    r_c, g_c, b_c = rgb
    ring = slices + 1
    new_verts = (stacks + 1) * ring
    old_vlen = len(vbuf)
    vbuf.extend(b"\x00" * (new_verts * _PIPE_STRIDE))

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
                r_c,
                g_c,
                b_c,
                1.0,
            )
            offset += _PIPE_STRIDE

    idx_list: list[int] = []
    for st in range(stacks):
        for sl in range(slices):
            a = vert_count + st * ring + sl
            b = a + ring
            c = b + 1
            d = a + 1
            idx_list.extend((a, d, c, a, c, b))
    ibuf.extend(struct.pack(f"<{len(idx_list)}I", *idx_list))
    return vert_count + new_verts


def _append_tube_sweep(
    vbuf: bytearray,
    ibuf: bytearray,
    vert_count: int,
    samples: list[tuple[tuple[float, float, float], float]],
    rgb: tuple[float, float, float],
    *,
    sides: int = 8,
) -> int:
    """Sweep a circular tube along a 3D centerline with varying radii (for teapot spout/handle)."""
    n_pts = len(samples)
    if n_pts < 2:
        return vert_count
    r_c, g_c, b_c = rgb
    ring = sides + 1
    new_verts = n_pts * ring
    old_vlen = len(vbuf)
    vbuf.extend(b"\x00" * (new_verts * _PIPE_STRIDE))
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

        # Reference Z vector keeps spout/handle frames twist-free in the XY plane
        ux, uy, uz = _normalize(*_cross((0.0, 0.0, 1.0), (tx, ty, tz)))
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
                r_c,
                g_c,
                b_c,
                1.0,
            )
            offset += _PIPE_STRIDE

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


class PipesHeadCylinderGeometry(QQuick3DGeometry):
    """Unit cylinder along +Y from y=0..1 with radius PIPE_RADIUS for the smooth growing tip."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        vbuf = bytearray()
        ibuf = bytearray()
        _append_cylinder_mesh(
            vbuf,
            ibuf,
            0,
            (0.0, 0.0, 0.0),
            (0.0, 1.0, 0.0),
            PIPE_RADIUS,
            (1.0, 1.0, 1.0),
            sides=14,
        )
        self.clear()
        self.setVertexData(QByteArray(bytes(vbuf)))
        self.setIndexData(QByteArray(bytes(ibuf)))
        self.setBounds(
            QVector3D(-PIPE_RADIUS, 0.0, -PIPE_RADIUS),
            QVector3D(PIPE_RADIUS, 1.0, PIPE_RADIUS),
        )
        _configure_colored_attributes(self)
        self.update()


class PipesTeapotGeometry(QQuick3DGeometry):
    """Procedural lightweight low-poly Utah Teapot (lathed body + lid knob + spout + handle)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        vbuf = bytearray()
        ibuf = bytearray()
        vc = 0
        white = (1.0, 1.0, 1.0)

        # 1. Classic Newell Utah Teapot lathe profile: (radius, y) from base to finial knob
        profile: tuple[tuple[float, float], ...] = (
            (0.01, -9.8),
            (7.4, -9.8),
            (9.2, -8.5),
            (12.2, -5.2),
            (13.6, -1.2),
            (13.0, 2.8),
            (10.8, 6.2),
            (9.4, 8.2),
            (10.4, 9.2),  # flared rim
            (8.2, 9.6),   # lid seat
            (6.4, 11.4),  # domed lid
            (2.2, 12.2),  # knob neck
            (3.4, 13.6),  # finial knob
            (0.01, 14.4),
        )
        slices = 16
        ring = slices + 1
        n_rings = len(profile)
        old_vlen = len(vbuf)
        vbuf.extend(b"\x00" * (n_rings * ring * _PIPE_STRIDE))
        offset = old_vlen

        for i, (rad, py) in enumerate(profile):
            # Profile tangent for smooth outward lathe normal
            r_prev, y_prev = profile[max(0, i - 1)]
            r_next, y_next = profile[min(n_rings - 1, i + 1)]
            dr = r_next - r_prev
            dy = y_next - y_prev
            # Outward normal in (r, y) plane is (dy, -dr)
            nr, ny = (0.0, -1.0) if i == 0 else ((0.0, 1.0) if i == n_rings - 1 else (dy, -dr))
            n_len = math.hypot(nr, ny)
            if n_len > 1e-6:
                nr /= n_len
                ny /= n_len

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
                    1.0,
                    1.0,
                    1.0,
                    1.0,
                )
                offset += _PIPE_STRIDE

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

        # 2. Iconic S-curved spout emerging from +X belly
        spout_samples = [
            ((10.8, -3.2, 0.0), 3.4),
            ((14.2, -2.0, 0.0), 2.8),
            ((16.8, 0.4, 0.0), 2.3),
            ((18.4, 3.6, 0.0), 1.9),
            ((20.0, 6.6, 0.0), 1.7),
            ((22.2, 8.6, 0.0), 1.5),
            ((23.4, 9.2, 0.0), 1.3),
        ]
        vc = _append_tube_sweep(vbuf, ibuf, vc, spout_samples, white, sides=8)

        # 3. Classic C-curved handle arching on -X side
        handle_samples = [
            ((-10.2, 6.6, 0.0), 1.8),
            ((-14.6, 7.6, 0.0), 1.7),
            ((-18.6, 6.4, 0.0), 1.6),
            ((-20.8, 3.4, 0.0), 1.6),
            ((-20.4, -0.4, 0.0), 1.6),
            ((-18.2, -3.6, 0.0), 1.7),
            ((-14.6, -5.2, 0.0), 1.8),
            ((-10.8, -4.8, 0.0), 1.9),
        ]
        vc = _append_tube_sweep(vbuf, ibuf, vc, handle_samples, white, sides=8)

        self.clear()
        self.setVertexData(QByteArray(bytes(vbuf)))
        self.setIndexData(QByteArray(bytes(ibuf)))
        self.setBounds(QVector3D(-24.0, -11.0, -15.0), QVector3D(25.0, 16.0, 15.0))
        _configure_colored_attributes(self)
        self.update()


class PipesHarpoonGeometry(QQuick3DGeometry):
    """Evil Neuro black-red Harpoon easter egg geometry (obsidian shaft + crimson barbs)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        vbuf = bytearray()
        ibuf = bytearray()
        vc = 0
        shaft_rgb = (0.14, 0.13, 0.17)
        blade_rgb = (0.88, 0.09, 0.18)
        collar_rgb = (0.64, 0.06, 0.12)

        # Obsidian-steel spear shaft
        vc = _append_cylinder_mesh(
            vbuf, ibuf, vc, (0.0, -24.0, 0.0), (0.0, 14.0, 0.0), 1.45, shaft_rgb, sides=10
        )
        # Crimson decorative collar ring
        vc = _append_sphere_mesh(
            vbuf, ibuf, vc, (0.0, 11.5, 0.0), 2.8, collar_rgb, stacks=6, slices=10
        )
        # Tapered crimson harpoon spearhead cone
        spear_samples = [
            ((0.0, 12.0, 0.0), 3.0),
            ((0.0, 17.5, 0.0), 3.6),
            ((0.0, 23.0, 0.0), 1.9),
            ((0.0, 28.5, 0.0), 0.15),
        ]
        vc = _append_tube_sweep(vbuf, ibuf, vc, spear_samples, blade_rgb, sides=6)

        # Twin swept-back harpoon barbs (+X and -X)
        for side in (-1.0, 1.0):
            barb = [
                ((side * 2.2, 18.0, 0.0), 1.4),
                ((side * 5.8, 14.2, 0.0), 1.15),
                ((side * 8.4, 9.6, 0.0), 0.25),
            ]
            vc = _append_tube_sweep(vbuf, ibuf, vc, barb, blade_rgb, sides=6)
            # Tail stabilizer fins at bottom
            tail = [
                ((side * 1.1, -18.5, 0.0), 0.9),
                ((side * 4.4, -22.5, 0.0), 0.7),
                ((side * 5.6, -25.2, 0.0), 0.2),
            ]
            vc = _append_tube_sweep(vbuf, ibuf, vc, tail, collar_rgb, sides=5)

        self.clear()
        self.setVertexData(QByteArray(bytes(vbuf)))
        self.setIndexData(QByteArray(bytes(ibuf)))
        self.setBounds(QVector3D(-10.0, -26.0, -5.0), QVector3D(10.0, 30.0, 5.0))
        _configure_colored_attributes(self)
        self.update()


class PipesSpriteQuadGeometry(QQuick3DGeometry):
    """Double-sided upright quad for the floating evil_sprite.png corner plaque."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        hw, hh = 15.0, 15.0
        vbuf = bytearray(8 * _PIPE_STRIDE)
        # Front face (+Z)
        pts = (
            (-hw, -hh, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0),
            (hw, -hh, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0),
            (hw, hh, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0),
            (-hw, hh, 0.0, 0.0, 0.0, 1.0, 0.0, 1.0),
            # Back face (-Z)
            (hw, -hh, 0.0, 0.0, 0.0, -1.0, 0.0, 0.0),
            (-hw, -hh, 0.0, 0.0, 0.0, -1.0, 1.0, 0.0),
            (-hw, hh, 0.0, 0.0, 0.0, -1.0, 1.0, 1.0),
            (hw, hh, 0.0, 0.0, 0.0, -1.0, 0.0, 1.0),
        )
        for i, p in enumerate(pts):
            _PACK_VERT(vbuf, i * _PIPE_STRIDE, *p, 1.0, 1.0, 1.0, 1.0)
        ibuf = struct.pack("<12I", 0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7)

        self.clear()
        self.setVertexData(QByteArray(bytes(vbuf)))
        self.setIndexData(QByteArray(ibuf))
        self.setBounds(QVector3D(-hw, -hh, -1.0), QVector3D(hw, hh, 1.0))
        _configure_colored_attributes(self)
        self.update()


class PipesWorldState(QObject):
    """Shared authoritative 3D Pipes simulation, merged vertex buffers, easter eggs & frustum."""

    frameUpdated = Signal()
    meshChanged = Signal()
    propsChanged = Signal()
    topologyChanged = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._rng = random.Random()
        self._elapsed = 0.0
        self._mesh_revision = 0
        self._topology_revision = 0
        self._is_multi_monitor = False

        self._vx_min = 0.0
        self._vy_min = 0.0
        self._vw = 1920.0
        self._vh = 1080.0
        self._cx_virt = 960.0
        self._cy_virt = 540.0
        self._ref_h = 1080.0

        # Ensure Evil Neuro sprite asset exists (cached or fallback)
        ensure_easter_egg_assets(force_download=False)
        sprite_path = get_easter_egg_path("evil_sprite.png")
        self._evil_sprite_url = (
            QUrl.fromLocalFile(str(sprite_path.resolve())).toString()
            if sprite_path.is_file()
            else ""
        )

        # Merged GPU buffers for all finalized pipe cylinders + sphere elbows/caps
        self._vbuf = bytearray()
        self._ibuf = bytearray()
        self._vert_count = 0
        self._occupied: set[tuple[int, int, int]] = set()
        self._segment_count = 0
        self._dead_ends = 0

        # Active pipe cursor state
        self._cur_cell: tuple[int, int, int] = (GRID_X // 2, GRID_Y // 2, GRID_Z // 2)
        self._next_cell: tuple[int, int, int] = (GRID_X // 2 + 1, GRID_Y // 2, GRID_Z // 2)
        self._cur_dir: tuple[int, int, int] = (1, 0, 0)
        self._step_progress = 0.0
        self._shaft_rgb = _CLASSIC_PIPE_COLORS[0][0]
        self._joint_rgb = _CLASSIC_PIPE_COLORS[0][0]
        self._joint_hex = _CLASSIC_PIPE_COLORS[0][1]
        self._shaft_hex = _CLASSIC_PIPE_COLORS[0][1]
        self._is_evil_pipe = False
        self._last_color_idx = -1

        # Growing front cylinder tip properties
        self._head_visible = False
        self._head_pos = QVector3D(0.0, 0.0, 0.0)
        self._head_rot = QVector3D(0.0, 0.0, 0.0)
        self._head_len = 0.01

        # Rare corner props: Utah Teapots, Black-Red Harpoons, Evil Sprite Plaques
        self._teapots: list[dict] = []
        self._harpoons: list[dict] = []
        self._sprites: list[dict] = []

        # Brief dark-red "Filtered." corner flash (0.6s-1.0s)
        self._flash_timer = 0.0
        self._flash_duration = 0.85
        self._flash_opacity = 0.0

        # Orbit camera & cycle fade state
        self._state = _STATE_GROW
        self._state_elapsed = 0.0
        self._fade_opacity = 0.0
        self._camera_pos = QVector3D(0.0, 60.0, 520.0)
        self._camera_rot = QVector3D(-6.0, 0.0, 0.0)
        self._camera_yaw = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_tick)

        self.reset_sculpture(initial_fade=False)

    def get_merged_payload(self) -> tuple[QByteArray, QByteArray, QVector3D, QVector3D]:
        half_x = GRID_X * CELL_STEP * 0.5 + 30.0
        half_y = GRID_Y * CELL_STEP * 0.5 + 30.0
        half_z = GRID_Z * CELL_STEP * 0.5 + 30.0
        return (
            QByteArray(bytes(self._vbuf)),
            QByteArray(bytes(self._ibuf)),
            QVector3D(-half_x, -half_y, -half_z),
            QVector3D(half_x, half_y, half_z),
        )

    def configure_topology(
        self,
        screen_rects: list[tuple[float, float, float, float]],
        *,
        multi_monitor: bool,
    ) -> None:
        """Compute unified virtual desktop bounds for seamless multi-screen off-axis views."""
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

    @Slot()
    def reset_sculpture(self, *, initial_fade: bool = True) -> None:
        """Clear grid, buffers, and easter egg props and begin growing a new 3D Pipes run."""
        self._vbuf.clear()
        self._ibuf.clear()
        self._vert_count = 0
        self._occupied.clear()
        self._segment_count = 0
        self._dead_ends = 0
        self._teapots = []
        self._harpoons = []
        self._sprites = []
        self._step_progress = 0.0
        self._head_visible = False

        self._start_new_pipe(force_evil=False)

        if initial_fade:
            self._state = _STATE_FADE_IN
            self._state_elapsed = 0.0
            self._fade_opacity = 1.0
        else:
            self._state = _STATE_GROW
            self._state_elapsed = 0.0
            self._fade_opacity = 0.0

        self._update_camera()
        self._mesh_revision += 1
        self.meshChanged.emit()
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

    def _trigger_filtered_flash(self, duration: float = 0.82) -> None:
        self._flash_duration = max(0.60, min(1.0, float(duration)))
        self._flash_timer = self._flash_duration
        self._flash_opacity = 1.0

    def _pick_pipe_palette(self, *, force_evil: bool = False) -> None:
        if force_evil or self._rng.random() < 0.08:
            self._is_evil_pipe = True
            self._shaft_rgb = _EVIL_SHAFT_RGB
            self._joint_rgb = _EVIL_JOINT_RGB
            self._shaft_hex = "#18151E"
            self._joint_hex = _EVIL_JOINT_HEX
            if not force_evil and self._rng.random() < 0.35:
                self._trigger_filtered_flash(self._rng.uniform(0.65, 0.92))
        else:
            self._is_evil_pipe = False
            idx = self._rng.randrange(len(_CLASSIC_PIPE_COLORS))
            if idx == self._last_color_idx:
                idx = (idx + 1) % len(_CLASSIC_PIPE_COLORS)
            self._last_color_idx = idx
            rgb, hex_col = _CLASSIC_PIPE_COLORS[idx]
            self._shaft_rgb = rgb
            self._joint_rgb = rgb
            self._shaft_hex = hex_col
            self._joint_hex = hex_col

    def _start_new_pipe(
        self, *, force_evil: bool = False, prefer_center: bool = False
    ) -> bool:
        """Spawn a new pipe in an unoccupied cell that has at least one free neighbor."""
        for attempt in range(80):
            if prefer_center and attempt < 30:
                gx = self._rng.randint(GRID_X // 2 - 4, GRID_X // 2 + 4)
                gy = self._rng.randint(GRID_Y // 2 - 2, GRID_Y // 2 + 2)
                gz = self._rng.randint(GRID_Z // 2 - 4, GRID_Z // 2 + 4)
            else:
                gx = self._rng.randrange(GRID_X)
                gy = self._rng.randrange(GRID_Y)
                gz = self._rng.randrange(GRID_Z)
            if (gx, gy, gz) in self._occupied:
                continue
            nbrs = self._free_neighbors((gx, gy, gz))
            if not nbrs:
                continue

            self._pick_pipe_palette(force_evil=force_evil)
            self._occupied.add((gx, gy, gz))
            d, nxt = self._rng.choice(nbrs)
            self._occupied.add(nxt)
            self._cur_cell = (gx, gy, gz)
            self._next_cell = nxt
            self._cur_dir = d
            self._step_progress = 0.0

            # Rounded starting cap sphere
            self._vert_count = _append_sphere_mesh(
                self._vbuf,
                self._ibuf,
                self._vert_count,
                _grid_to_world(gx, gy, gz),
                JOINT_RADIUS * 0.92,
                self._joint_rgb,
            )
            self._update_head_transform()
            return True
        return False

    def _dir_to_euler(self, d: tuple[int, int, int]) -> QVector3D:
        """Return Euler rotation mapping +Y unit cylinder onto orthogonal direction d."""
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

    def _update_head_transform(self) -> None:
        if self._state != _STATE_GROW:
            self._head_visible = False
            return
        p0 = _grid_to_world(*self._cur_cell)
        self._head_pos = QVector3D(*p0)
        self._head_rot = self._dir_to_euler(self._cur_dir)
        self._head_len = max(0.2, self._step_progress * CELL_STEP)
        self._head_visible = True

    def _spawn_teapot_at(self, world_pt: tuple[float, float, float]) -> None:
        if len(self._teapots) >= 12:
            return
        self._teapots = [
            *self._teapots,
            {
                "x": world_pt[0],
                "y": world_pt[1],
                "z": world_pt[2],
                "ry": self._rng.uniform(0.0, 360.0),
                "color": self._joint_hex,
            },
        ]
        self.propsChanged.emit()

    def _spawn_harpoon_at(self, world_pt: tuple[float, float, float]) -> None:
        if len(self._harpoons) >= 10:
            return
        self._harpoons = [
            *self._harpoons,
            {
                "x": world_pt[0],
                "y": world_pt[1],
                "z": world_pt[2],
                "rx": self._rng.uniform(-35.0, 35.0),
                "ry": self._rng.uniform(0.0, 360.0),
                "rz": self._rng.uniform(-40.0, 40.0),
            },
        ]
        self.propsChanged.emit()

    def _spawn_sprite_at(self, world_pt: tuple[float, float, float]) -> None:
        if not self._evil_sprite_url or len(self._sprites) >= 8:
            return
        self._sprites = [
            *self._sprites,
            {
                "x": world_pt[0],
                "y": world_pt[1] + 4.0,
                "z": world_pt[2],
            },
        ]
        self.propsChanged.emit()

    def _complete_current_segment(self) -> None:
        """Bake the finished segment cylinder into the merged buffer & pick next corner/direction."""
        p0 = _grid_to_world(*self._cur_cell)
        p1 = _grid_to_world(*self._next_cell)
        self._vert_count = _append_cylinder_mesh(
            self._vbuf,
            self._ibuf,
            self._vert_count,
            p0,
            p1,
            PIPE_RADIUS,
            self._shaft_rgb,
        )
        self._segment_count += 1
        self._cur_cell = self._next_cell

        if self._segment_count >= MAX_SEGMENTS:
            self._vert_count = _append_sphere_mesh(
                self._vbuf,
                self._ibuf,
                self._vert_count,
                p1,
                JOINT_RADIUS * 0.92,
                self._joint_rgb,
            )
            self._mesh_revision += 1
            self.meshChanged.emit()
            self._state = _STATE_HOLD
            self._state_elapsed = 0.0
            self._head_visible = False
            return

        nbrs = self._free_neighbors(self._cur_cell)
        if not nbrs:
            # Dead-end endcap + start a fresh pipe elsewhere
            self._vert_count = _append_sphere_mesh(
                self._vbuf,
                self._ibuf,
                self._vert_count,
                p1,
                JOINT_RADIUS * 0.92,
                self._joint_rgb,
            )
            self._dead_ends += 1
            if self._dead_ends >= MAX_CONSECUTIVE_DEAD_ENDS or not self._start_new_pipe():
                self._state = _STATE_HOLD
                self._state_elapsed = 0.0
                self._head_visible = False
            self._mesh_revision += 1
            self.meshChanged.emit()
            return

        straight = [item for item in nbrs if item[0] == self._cur_dir]
        turns = [item for item in nbrs if item[0] != self._cur_dir]

        if straight and (not turns or self._rng.random() < 0.62):
            next_dir, next_cell = straight[0]
        else:
            next_dir, next_cell = self._rng.choice(turns if turns else straight)

        if next_dir != self._cur_dir:
            # Corner! Roll for Utah Teapot (~2.5%), Evil Harpoon/Sprite (~2%), or glossy elbow sphere
            roll = self._rng.random()
            evil_corner_prob = 0.14 if self._is_evil_pipe else 0.02
            if roll < 0.025:
                self._spawn_teapot_at(p1)
                if self._rng.random() < 0.30:
                    self._trigger_filtered_flash(self._rng.uniform(0.65, 0.90))
            elif roll < 0.025 + evil_corner_prob:
                # Place a crimson elbow hub + either Harpoon or floating Evil Sprite plaque
                self._vert_count = _append_sphere_mesh(
                    self._vbuf,
                    self._ibuf,
                    self._vert_count,
                    p1,
                    JOINT_RADIUS,
                    _EVIL_JOINT_RGB if self._is_evil_pipe else self._joint_rgb,
                )
                if self._rng.random() < 0.55:
                    self._spawn_harpoon_at(p1)
                else:
                    self._spawn_sprite_at(p1)
                if self._rng.random() < 0.45:
                    self._trigger_filtered_flash(self._rng.uniform(0.68, 0.95))
            else:
                self._vert_count = _append_sphere_mesh(
                    self._vbuf,
                    self._ibuf,
                    self._vert_count,
                    p1,
                    JOINT_RADIUS,
                    self._joint_rgb,
                )

        self._occupied.add(next_cell)
        self._cur_dir = next_dir
        self._next_cell = next_cell
        self._step_progress = 0.0
        self._mesh_revision += 1
        self.meshChanged.emit()

    def _update_camera(self) -> None:
        t = self._elapsed
        orbit_r = 515.0 if self._is_multi_monitor else 480.0
        angle = t * 0.17 + 0.45
        cx = math.sin(angle) * orbit_r
        cz = math.cos(angle) * orbit_r
        cy = math.sin(t * 0.11) * 72.0 + 18.0
        self._camera_pos = QVector3D(cx, cy, cz)

        # Look directly toward the grid center (0, 0, 0)
        yaw_deg = math.degrees(math.atan2(cx, cz))
        horiz = max(1.0, math.hypot(cx, cz))
        pitch_deg = -math.degrees(math.atan2(cy, horiz))
        self._camera_yaw = yaw_deg
        self._camera_rot = QVector3D(pitch_deg, yaw_deg, 0.0)

    def _on_tick(self) -> None:
        self.step(0.033)

    @Slot(float)
    def step(self, dt: float) -> None:
        """Advance pipe growth, orbiting camera, filtered flash, and reset fade loop."""
        safe_dt = max(0.0, min(0.1, float(dt)))
        self._elapsed += safe_dt
        self._update_camera()

        # Update brief dark-red "Filtered." flash envelope
        if self._flash_timer > 0.0:
            self._flash_timer = max(0.0, self._flash_timer - safe_dt)
            elapsed_f = self._flash_duration - self._flash_timer
            if elapsed_f < 0.08:
                self._flash_opacity = elapsed_f / 0.08
            elif self._flash_timer < 0.24:
                self._flash_opacity = self._flash_timer / 0.24
            else:
                self._flash_opacity = 1.0
        else:
            self._flash_opacity = 0.0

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
            self._step_progress += safe_dt / _STEP_DURATION
            while self._step_progress >= 1.0 and self._state == _STATE_GROW:
                self._step_progress -= 1.0
                self._complete_current_segment()
            self._update_head_transform()
        elif self._state == _STATE_HOLD:
            self._head_visible = False
            self._state_elapsed += safe_dt
            if self._state_elapsed >= _HOLD_DURATION:
                self._state = _STATE_FADE_OUT
                self._state_elapsed = 0.0
        elif self._state == _STATE_FADE_OUT:
            self._head_visible = False
            self._state_elapsed += safe_dt
            u = min(1.0, self._state_elapsed / _FADE_OUT_DURATION)
            self._fade_opacity = _smootherstep(u)
            if u >= 1.0:
                self.reset_sculpture(initial_fade=True)
                return

        self.frameUpdated.emit()

    # ---- F9 / F10 Debug Verification Actions ----

    @Slot()
    def triggerDebugEasterEgg(self) -> None:
        """F9: Immediately spawn an Evil Neuro black-red pipe + Harpoon/Sprite + Filtered. flash."""
        if self._state != _STATE_GROW:
            self.reset_sculpture(initial_fade=False)
        # Spawn a fresh black-red exclusive pipe near center & build 3 visible segments + corner eggs
        self._start_new_pipe(force_evil=True, prefer_center=True)
        for seg_idx in range(3):
            p0 = _grid_to_world(*self._cur_cell)
            p1 = _grid_to_world(*self._next_cell)
            self._vert_count = _append_cylinder_mesh(
                self._vbuf,
                self._ibuf,
                self._vert_count,
                p0,
                p1,
                PIPE_RADIUS,
                _EVIL_SHAFT_RGB,
            )
            self._vert_count = _append_sphere_mesh(
                self._vbuf,
                self._ibuf,
                self._vert_count,
                p1,
                JOINT_RADIUS,
                _EVIL_JOINT_RGB,
            )
            self._segment_count += 1
            self._cur_cell = self._next_cell
            if seg_idx == 1:
                self._spawn_harpoon_at(p1)
            elif seg_idx == 2:
                self._spawn_sprite_at(p1)
            nbrs = self._free_neighbors(self._cur_cell)
            if not nbrs:
                break
            turns = [item for item in nbrs if item[0] != self._cur_dir]
            d, nxt = self._rng.choice(turns if turns else nbrs)
            self._occupied.add(nxt)
            self._cur_dir = d
            self._next_cell = nxt

        self._step_progress = 0.0
        self._update_head_transform()
        self._trigger_filtered_flash(0.90)
        self._mesh_revision += 1
        self.meshChanged.emit()
        self.frameUpdated.emit()

    @Slot()
    def triggerDebugTeapot(self) -> None:
        """F10: Immediately spawn a glossy Utah Teapot at the current active pipe corner."""
        if self._state != _STATE_GROW:
            self.reset_sculpture(initial_fade=False)
        pt = _grid_to_world(*self._cur_cell)
        self._spawn_teapot_at(pt)
        self.frameUpdated.emit()

    # ---- Calibrated Off-Axis Multi-Monitor Frustum ----

    def _compute_frustum_params(
        self, sx: float, sy: float, sw: float, sh: float
    ) -> tuple[float, float, float, float, float, float]:
        near = 10.0
        far = 2600.0
        safe_w = max(1.0, float(sw))
        safe_h = max(1.0, float(sh))

        if not self._is_multi_monitor:
            fov_y = 46.0
            half_h = near * math.tan(math.radians(fov_y * 0.5))
            half_w = half_h * (safe_w / safe_h)
            return (-half_w, half_w, -half_h, half_h, near, far)

        max_half_tan_x = math.tan(math.radians(46.0))
        target_half_tan_y = math.tan(math.radians(20.0))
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

    def _get_elapsed(self) -> float:
        return self._elapsed

    def _get_mesh_revision(self) -> int:
        return self._mesh_revision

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

    def _get_head_visible(self) -> bool:
        return self._head_visible

    def _get_head_pos(self) -> QVector3D:
        return self._head_pos

    def _get_head_rot(self) -> QVector3D:
        return self._head_rot

    def _get_head_len(self) -> float:
        return self._head_len

    def _get_head_color(self) -> str:
        return self._shaft_hex

    def _get_fade_opacity(self) -> float:
        return self._fade_opacity

    def _get_flash_opacity(self) -> float:
        return self._flash_opacity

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

    elapsed = Property(float, _get_elapsed, notify=frameUpdated)
    meshRevision = Property(int, _get_mesh_revision, notify=meshChanged)
    topologyRevision = Property(int, _get_topology_revision, notify=topologyChanged)
    isMultiMonitor = Property(bool, _get_is_multi_monitor, notify=topologyChanged)
    cameraPosition = Property(QVector3D, _get_camera_pos, notify=frameUpdated)
    cameraRotation = Property(QVector3D, _get_camera_rot, notify=frameUpdated)
    cameraYaw = Property(float, _get_camera_yaw, notify=frameUpdated)
    headVisible = Property(bool, _get_head_visible, notify=frameUpdated)
    headPosition = Property(QVector3D, _get_head_pos, notify=frameUpdated)
    headRotation = Property(QVector3D, _get_head_rot, notify=frameUpdated)
    headLength = Property(float, _get_head_len, notify=frameUpdated)
    headColor = Property(str, _get_head_color, notify=frameUpdated)
    fadeOpacity = Property(float, _get_fade_opacity, notify=frameUpdated)
    filteredFlashOpacity = Property(float, _get_flash_opacity, notify=frameUpdated)
    teapots = Property("QVariantList", _get_teapots, notify=propsChanged)
    harpoons = Property("QVariantList", _get_harpoons, notify=propsChanged)
    sprites = Property("QVariantList", _get_sprites, notify=propsChanged)
    evilSpriteUrl = Property(str, _get_evil_sprite_url, notify=propsChanged)
    segmentCount = Property(int, _get_segment_count, notify=meshChanged)


class PipesMergedGeometry(QQuick3DGeometry):
    """Per-window QQuick3DGeometry syncing the merged vertex-colored pipe buffer."""

    worldChanged = Signal()
    revisionChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._world: PipesWorldState | None = None
        self._revision = -1

    def _get_world(self) -> QObject | None:
        return self._world

    def _set_world(self, world: QObject | None) -> None:
        if world is self._world:
            return
        self._world = world if isinstance(world, PipesWorldState) else None
        self.worldChanged.emit()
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
    revision = Property(int, _get_revision, _set_revision, notify=revisionChanged)

    def _sync(self) -> None:
        self.clear()
        if self._world is None:
            self.update()
            return
        vbuf, ibuf, bmin, bmax = self._world.get_merged_payload()
        if vbuf.isEmpty() or ibuf.isEmpty():
            self.update()
            return
        self.setVertexData(vbuf)
        self.setIndexData(ibuf)
        self.setBounds(bmin, bmax)
        _configure_colored_attributes(self)
        self.update()


def register_pipes_quick3d_types() -> None:
    """Register 3D Pipes geometries and shared world state to QML."""
    qmlRegisterType(PipesMergedGeometry, "AquaLumbar3D", 1, 0, "PipesMergedGeometry")
    qmlRegisterType(
        PipesHeadCylinderGeometry, "AquaLumbar3D", 1, 0, "PipesHeadCylinderGeometry"
    )
    qmlRegisterType(PipesTeapotGeometry, "AquaLumbar3D", 1, 0, "PipesTeapotGeometry")
    qmlRegisterType(PipesHarpoonGeometry, "AquaLumbar3D", 1, 0, "PipesHarpoonGeometry")
    qmlRegisterType(
        PipesSpriteQuadGeometry, "AquaLumbar3D", 1, 0, "PipesSpriteQuadGeometry"
    )
    qmlRegisterType(PipesWorldState, "AquaLumbar3D", 1, 0, "PipesWorldState")
