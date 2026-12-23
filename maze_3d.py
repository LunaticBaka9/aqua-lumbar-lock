"""Procedural classic Windows 95/98/XP 3D Maze backend for Qt Quick 3D.

Provides:
- Recursive-backtracker solvable 15x15 maze generation
- Merged lightweight QQuick3DGeometry buffers for walls, floor, and ceiling (3 draw calls)
  with baked per-vertex wall-contact fake AO in UV1.x
- 5 procedural 64x64 retro pixel-grain themes with independent per-theme lighting, fog, fake
  contrast, AO, and 4x4 Bayer dithering/quantization parameters, rotating each floor:
    0. Win95 经典红砖层 (默认第 1 层：暖红陶土砖 + 浅灰水泥缝 + 蜂蜜暖棕木地板 + 灰白 2x2 吊顶格栅)
    1. 苔藓石砖层 (苔藓石砖墙 + 青石板地 + 暗石天花板)
    2. 复古大理石层 (复古大理石墙 + 棋盘格/浅石地 + 雕花格栅顶)
    3. 工业金属层 (工业金属板墙 + 金属网格地 + 暗钢结构顶)
    4. 暗红地狱堡垒 (Nether Fortress：保留原偏暗红砖/黑砖缝/暗木/暗灰顶与 DOOM 式压暗抖动)
- Multi-screen independent racing architecture (MazeFleetManager): each display runs its own
  isolated MazeWorldState instance with independent RNG seed, topology, floor/theme/lighting/AO/
  fog/Bayer dithering, 180-deg flip state, fade transitions, posters & Vedal turtle patrol, all
  starting on Floor 1 (Win95 经典红砖层) at identical cruise speed with independent centered cameras
- Low-resolution offscreen Nearest upscaling (NoAA) with F8 divisor cycling (÷4 / ÷2 / ÷8 / ÷1),
  F9 per-screen easter eggs, F10 all-screen next floor, Shift+F10 secondary-only next floor
"""

from __future__ import annotations

import math
import random
import secrets
import struct
import time

from PySide6.QtCore import (
    Property,
    QByteArray,
    QObject,
    QSize,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QMatrix4x4, QVector3D
from PySide6.QtQml import qmlRegisterType
from PySide6.QtQuick3D import QQuick3DGeometry, QQuick3DTextureData

from easter_egg_assets import ensure_easter_egg_assets, get_easter_egg_path

CELL_SIZE = 100.0
WALL_HEIGHT = 100.0
EYE_HEIGHT = 50.0
MAZE_ROWS = 15
MAZE_COLS = 15

# Wall bitmasks per cell
WALL_N = 1
WALL_W = 2
WALL_S = 4
WALL_E = 8
WALL_ALL = WALL_N | WALL_W | WALL_S | WALL_E

# Cardinal directions ordered counter-clockwise (+90 deg yaw each step)
DIR_NORTH = 0
DIR_WEST = 1
DIR_SOUTH = 2
DIR_EAST = 3

_DIR_DELTAS: tuple[tuple[int, int], ...] = (
    (-1, 0),  # North (-Z)
    (0, -1),  # West  (-X)
    (1, 0),   # South (+Z)
    (0, 1),   # East  (+X)
)
_DIR_WALL_BIT: tuple[int, ...] = (WALL_N, WALL_W, WALL_S, WALL_E)
_DIR_OPP_BIT: tuple[int, ...] = (WALL_S, WALL_E, WALL_N, WALL_W)
_DIR_YAW_DEG: tuple[float, ...] = (0.0, 90.0, 180.0, -90.0)

_STATE_FADE_IN = 0
_STATE_NAVIGATE = 1
_STATE_CELEBRATE = 2
_STATE_FADE_OUT = 3

_FADE_IN_DURATION = 0.85
_CELEBRATE_DURATION = 1.45
_FADE_OUT_DURATION = 0.85
_TURN_90_DURATION = 0.44
_TURN_180_DURATION = 0.76
_MOVE_CRUISE_CELLS_PER_SEC = 1.80
_ROLL_FLIP_DURATION = 0.95
_EGG_TRIGGER_DIST = 26.0
_EGG_DISSOLVE_DURATION = 0.38

_VERTEX_STRIDE = 40  # pos3 (12) + norm3 (12) + uv0_2 (8) + uv1_2 (8)
_PIXEL_DIVISOR_STEPS: tuple[int, ...] = (4, 2, 8, 1)


def _hex_to_vec3(hex_color: str) -> QVector3D:
    s = hex_color.strip().lstrip("#")
    if len(s) != 6:
        return QVector3D(0.03, 0.02, 0.04)
    return QVector3D(
        int(s[0:2], 16) / 255.0,
        int(s[2:4], 16) / 255.0,
        int(s[4:6], 16) / 255.0,
    )


# 5 retro material themes with independent per-theme lighting, fog, AO & Bayer dithering profiles
MAZE_THEMES: tuple[dict, ...] = (
    {
        "id": "win95_classic_brick",
        "name": "Win95 经典红砖层",
        # Bright even Win95 lighting: warm terracotta bricks & clean gray-white acoustic ceiling
        "ambientLight": 0.90,
        "mainLight": 0.14,
        "sceneMainLight": 0.55,
        "sceneAmbientColor": "#5C5854",
        "lanternLight": 0.28,
        "fakeContrast": 0.10,  # Gentle 10% N/S vs E/W corner distinction
        "floorShade": 0.96,
        "ceilingShade": 0.96,
        "aoStrength": 0.08,  # Minimal contact darkening so bright mortar & ceiling stay clean
        "depthDarken": 0.12,  # Clear visibility to far corners & dead-end walls
        "fogColor": "#282628",
        "fogStrength": 0.08,
        "fogNear": 560.0,
        "fogFar": 2100.0,
        "envFogEnabled": True,
        "envFogNear": 680.0,
        "envFogFar": 2400.0,
        "envFogCurve": 1.0,
        "ditherStrength": 0.0,
        "quantizeLevels": 0.0,
        "sceneLightMix": 0.04,
        "goalGlowStrength": 0.24,
        "wallRoughness": 1.0,
        "floorRoughness": 1.0,
        "ceilingRoughness": 1.0,
        "wallMetalness": 0.0,
        "floorMetalness": 0.0,
        "ceilingMetalness": 0.0,
        "wallSpecular": 0.0,
        "floorSpecular": 0.0,
        "ceilingSpecular": 0.0,
    },
    {
        "id": "mossy_stone",
        "name": "苔藓石砖层",
        "ambientLight": 0.54,
        "mainLight": 0.26,
        "sceneMainLight": 0.42,
        "sceneAmbientColor": "#222E29",
        "lanternLight": 0.65,
        "fakeContrast": 0.22,
        "floorShade": 0.90,
        "ceilingShade": 0.84,
        "aoStrength": 0.56,
        "depthDarken": 0.44,
        "fogColor": "#0D1613",
        "fogStrength": 0.34,
        "fogNear": 260.0,
        "fogFar": 1350.0,
        "envFogEnabled": True,
        "envFogNear": 300.0,
        "envFogFar": 1450.0,
        "envFogCurve": 1.20,
        "ditherStrength": 0.30,
        "quantizeLevels": 42.0,
        "sceneLightMix": 0.16,
        "goalGlowStrength": 0.34,
        "wallRoughness": 1.0,
        "floorRoughness": 0.96,
        "ceilingRoughness": 1.0,
        "wallMetalness": 0.0,
        "floorMetalness": 0.0,
        "ceilingMetalness": 0.0,
        "wallSpecular": 0.0,
        "floorSpecular": 0.06,
        "ceilingSpecular": 0.0,
    },
    {
        "id": "retro_marble",
        "name": "复古大理石层",
        "ambientLight": 0.70,
        "mainLight": 0.24,
        "sceneMainLight": 0.52,
        "sceneAmbientColor": "#363642",
        "lanternLight": 0.48,
        "fakeContrast": 0.16,
        "floorShade": 0.93,
        "ceilingShade": 0.90,
        "aoStrength": 0.30,
        "depthDarken": 0.24,
        "fogColor": "#171720",
        "fogStrength": 0.20,
        "fogNear": 380.0,
        "fogFar": 1650.0,
        "envFogEnabled": True,
        "envFogNear": 440.0,
        "envFogFar": 1800.0,
        "envFogCurve": 1.10,
        "ditherStrength": 0.14,
        "quantizeLevels": 56.0,
        "sceneLightMix": 0.22,
        "goalGlowStrength": 0.30,
        "wallRoughness": 0.74,
        "floorRoughness": 0.68,
        "ceilingRoughness": 0.90,
        "wallMetalness": 0.04,
        "floorMetalness": 0.04,
        "ceilingMetalness": 0.0,
        "wallSpecular": 0.18,
        "floorSpecular": 0.22,
        "ceilingSpecular": 0.08,
    },
    {
        "id": "industrial_metal",
        "name": "工业金属层",
        "ambientLight": 0.58,
        "mainLight": 0.28,
        "sceneMainLight": 0.46,
        "sceneAmbientColor": "#242B36",
        "lanternLight": 0.62,
        "fakeContrast": 0.24,
        "floorShade": 0.90,
        "ceilingShade": 0.85,
        "aoStrength": 0.48,
        "depthDarken": 0.38,
        "fogColor": "#0E141B",
        "fogStrength": 0.30,
        "fogNear": 280.0,
        "fogFar": 1400.0,
        "envFogEnabled": True,
        "envFogNear": 320.0,
        "envFogFar": 1500.0,
        "envFogCurve": 1.20,
        "ditherStrength": 0.26,
        "quantizeLevels": 44.0,
        "sceneLightMix": 0.28,
        "goalGlowStrength": 0.34,
        "wallRoughness": 0.58,
        "floorRoughness": 0.54,
        "ceilingRoughness": 0.70,
        "wallMetalness": 0.24,
        "floorMetalness": 0.28,
        "ceilingMetalness": 0.20,
        "wallSpecular": 0.30,
        "floorSpecular": 0.32,
        "ceilingSpecular": 0.20,
    },
    {
        "id": "nether_fortress",
        "name": "暗红地狱堡垒 (Nether Fortress)",
        # Preserved moody dark crimson DOOM-style rendering (strong falloff, AO, contrast & Bayer)
        "ambientLight": 0.22,
        "mainLight": 0.20,
        "sceneMainLight": 0.24,
        "sceneAmbientColor": "#141118",
        "lanternLight": 1.05,
        "fakeContrast": 0.34,  # Strong N/S vs E/W corner pop (~0.40 linear ratio)
        "floorShade": 0.87,
        "ceilingShade": 0.78,
        "aoStrength": 1.00,  # Full heavy wall-floor/ceiling contact AO
        "depthDarken": 0.96,  # Full DOOM COLORMAP torchlight falloff
        "fogColor": "#08060A",
        "fogStrength": 0.55,
        "fogNear": 155.0,
        "fogFar": 860.0,
        "envFogEnabled": True,
        "envFogNear": 155.0,
        "envFogFar": 860.0,
        "envFogCurve": 1.45,
        "ditherStrength": 0.70,
        "quantizeLevels": 26.0,
        "sceneLightMix": 0.34,
        "goalGlowStrength": 0.40,
        "wallRoughness": 1.0,
        "floorRoughness": 0.92,
        "ceilingRoughness": 1.0,
        "wallMetalness": 0.0,
        "floorMetalness": 0.0,
        "ceilingMetalness": 0.0,
        "wallSpecular": 0.0,
        "floorSpecular": 0.04,
        "ceilingSpecular": 0.0,
    },
)

_THEME_TEXTURE_CACHE: dict[tuple[int, str], QByteArray] = {}
_POSTER_TEX_CACHE: tuple[int, int, QByteArray] | None = None


def _clamp_u8(val: float) -> int:
    return max(0, min(255, round(val)))


def _normalize(x: float, y: float, z: float) -> tuple[float, float, float]:
    length = math.sqrt(x * x + y * y + z * z)
    if length < 1e-6:
        return (0.0, 1.0, 0.0)
    return (x / length, y / length, z / length)


def _smootherstep(t: float) -> float:
    u = max(0.0, min(1.0, t))
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def _trapezoid_progress(s: float, ramp_frac: float) -> float:
    """C1-smooth ease-in, constant-speed cruise, ease-out curve on s in [0, 1]."""
    u = max(0.0, min(1.0, s))
    f = max(0.05, min(0.45, ramp_frac))
    denom = 1.0 - f
    if u < f:
        return (u * u) / (2.0 * f * denom)
    if u <= 1.0 - f:
        return (u - 0.5 * f) / denom
    rem = 1.0 - u
    return 1.0 - (rem * rem) / (2.0 * f * denom)


def _configure_maze_attributes(geom: QQuick3DGeometry) -> None:
    """Attach interleaved (pos3, norm3, uv0_2, uv1_2) float32 + uint32 index layout."""
    geom.setStride(_VERTEX_STRIDE)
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
        QQuick3DGeometry.Attribute.Semantic.TexCoord1Semantic,
        32,
        QQuick3DGeometry.Attribute.ComponentType.F32Type,
    )
    geom.addAttribute(
        QQuick3DGeometry.Attribute.Semantic.IndexSemantic,
        0,
        QQuick3DGeometry.Attribute.ComponentType.U32Type,
    )


def _pack_mesh_payload(
    verts: list[
        tuple[float, float, float, float, float, float, float, float, float, float]
    ],
    indices: list[int],
) -> tuple[QByteArray, QByteArray, QVector3D, QVector3D]:
    """Pack interleaved 10-float vertices + uint32 indices and AABB bounds."""
    if not verts or not indices:
        return (
            QByteArray(),
            QByteArray(),
            QVector3D(0.0, 0.0, 0.0),
            QVector3D(0.0, 0.0, 0.0),
        )

    min_x = min(v[0] for v in verts)
    min_y = min(v[1] for v in verts)
    min_z = min(v[2] for v in verts)
    max_x = max(v[0] for v in verts)
    max_y = max(v[1] for v in verts)
    max_z = max(v[2] for v in verts)

    vbuf = bytearray(len(verts) * _VERTEX_STRIDE)
    pack_v = struct.Struct("<10f").pack_into
    for i, v in enumerate(verts):
        pack_v(vbuf, i * _VERTEX_STRIDE, *v)

    ibuf = struct.pack(f"<{len(indices)}I", *indices)
    return (
        QByteArray(bytes(vbuf)),
        QByteArray(ibuf),
        QVector3D(min_x, min_y, min_z),
        QVector3D(max_x, max_y, max_z),
    )


def _append_quad(
    verts: list[
        tuple[float, float, float, float, float, float, float, float, float, float]
    ],
    indices: list[int],
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    p2: tuple[float, float, float],
    p3: tuple[float, float, float],
    normal: tuple[float, float, float],
    ao: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
) -> None:
    """Append a single-sided CCW quad with standard 0..1 UVs and per-vertex AO in UV1.x."""
    nx, ny, nz = normal
    base = len(verts)
    verts.append((*p0, nx, ny, nz, 0.0, 0.0, ao[0], 0.0))
    verts.append((*p1, nx, ny, nz, 1.0, 0.0, ao[1], 0.0))
    verts.append((*p2, nx, ny, nz, 1.0, 1.0, ao[2], 0.0))
    verts.append((*p3, nx, ny, nz, 0.0, 1.0, ao[3], 0.0))
    indices.extend((base, base + 1, base + 2, base, base + 2, base + 3))


def _append_oriented_quad(
    verts: list[
        tuple[float, float, float, float, float, float, float, float, float, float]
    ],
    indices: list[int],
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    p2: tuple[float, float, float],
    p3: tuple[float, float, float],
    normal: tuple[float, float, float],
) -> None:
    """Append a CCW quad guaranteed to face along `normal`."""
    nx, ny, nz = _normalize(*normal)
    ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
    cx = uy * vz - uz * vy
    cy = uz * vx - ux * vz
    cz = ux * vy - uy * vx
    if cx * nx + cy * ny + cz * nz < 0.0:
        _append_quad(verts, indices, p1, p0, p3, p2, (nx, ny, nz))
    else:
        _append_quad(verts, indices, p0, p1, p2, p3, (nx, ny, nz))


def generate_recursive_backtracker_maze(
    rows: int, cols: int, rng: random.Random
) -> list[list[int]]:
    """Generate a fully connected, solvable grid maze via recursive backtracking."""
    grid = [[WALL_ALL for _ in range(cols)] for _ in range(rows)]
    visited = [[False for _ in range(cols)] for _ in range(rows)]

    start_r = rng.randrange(rows)
    start_c = rng.randrange(cols)
    visited[start_r][start_c] = True
    stack: list[tuple[int, int]] = [(start_r, start_c)]
    dirs = [DIR_NORTH, DIR_WEST, DIR_SOUTH, DIR_EAST]

    while stack:
        r, c = stack[-1]
        rng.shuffle(dirs)
        carved = False
        for d in dirs:
            dr, dc = _DIR_DELTAS[d]
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not visited[nr][nc]:
                grid[r][c] &= ~_DIR_WALL_BIT[d]
                grid[nr][nc] &= ~_DIR_OPP_BIT[d]
                visited[nr][nc] = True
                stack.append((nr, nc))
                carved = True
                break
        if not carved:
            stack.pop()

    return grid


def _corner_ao(
    grid: list[list[int]],
    rows: int,
    cols: int,
    r: int,
    c: int,
    dr: int,
    dc: int,
) -> float:
    """Compute contact fake-AO for a floor/ceiling corner based on adjacent walls."""
    mask = grid[r][c]
    wall_v = bool(mask & (WALL_N if dr < 0 else WALL_S))
    wall_h = bool(mask & (WALL_W if dc < 0 else WALL_E))
    if wall_v and wall_h:
        return 0.34
    if wall_v or wall_h:
        return 0.44
    # Check convex pillar corner sticking in from orthogonal neighbor cells
    nr, nc = r + dr, c + dc
    pillar = False
    if 0 <= nr < rows and (grid[nr][c] & (WALL_W if dc < 0 else WALL_E)):
        pillar = True
    if 0 <= nc < cols and (grid[r][nc] & (WALL_N if dr < 0 else WALL_S)):
        pillar = True
    return 0.72 if pillar else 1.0


def _append_subdivided_plane_cell(
    verts: list[
        tuple[float, float, float, float, float, float, float, float, float, float]
    ],
    indices: list[int],
    *,
    x0: float,
    x1: float,
    z0: float,
    z1: float,
    y: float,
    is_ceiling: bool,
    ao_nw: float,
    ao_n: float,
    ao_ne: float,
    ao_w: float,
    ao_c: float,
    ao_e: float,
    ao_sw: float,
    ao_s: float,
    ao_se: float,
) -> None:
    """Append a 9-vertex (2x2) floor/ceiling cell so wall-contact fake-AO hugs wall edges cleanly."""
    xm = 0.5 * (x0 + x1)
    zm = 0.5 * (z0 + z1)
    ny = -1.0 if is_ceiling else 1.0

    # 3x3 grid indexed (row_z 0..2 = z0, zm, z1; col_x 0..2 = x0, xm, x1)
    # UV0 matches original full-cell orientation:
    #   Floor:   (x0,z1)=(0,0), (x1,z1)=(1,0), (x1,z0)=(1,1), (x0,z0)=(0,1)
    #   Ceiling: (x0,z0)=(0,0), (x1,z0)=(1,0), (x1,z1)=(1,1), (x0,z1)=(0,1)
    xs = (x0, xm, x1)
    zs = (z0, zm, z1)
    us = (0.0, 0.5, 1.0)
    vs = (0.0, 0.5, 1.0) if is_ceiling else (1.0, 0.5, 0.0)
    aos = (
        (ao_nw, ao_n, ao_ne),
        (ao_w, ao_c, ao_e),
        (ao_sw, ao_s, ao_se),
    )

    base = len(verts)
    for iz in range(3):
        for ix in range(3):
            verts.append(
                (xs[ix], y, zs[iz], 0.0, ny, 0.0, us[ix], vs[iz], aos[iz][ix], 0.0)
            )

    # 4 sub-quads -> 8 triangles with exact CCW winding
    for iz in range(2):
        for ix in range(2):
            tl = base + iz * 3 + ix
            tr = tl + 1
            bl = tl + 3
            br = bl + 1
            if is_ceiling:
                # Normal -Y: (tl, tr, br) and (tl, br, bl)
                indices.extend((tl, tr, br, tl, br, bl))
            else:
                # Normal +Y: (bl, br, tr) and (bl, tr, tl)
                indices.extend((bl, br, tr, bl, tr, tl))


def _build_merged_maze_meshes(
    grid: list[list[int]],
) -> dict[str, tuple[QByteArray, QByteArray, QVector3D, QVector3D]]:
    """Merge all walls, floor tiles, and ceiling tiles into 3 lightweight GPU buffers with AO."""
    rows = len(grid)
    cols = len(grid[0]) if rows else 0

    wall_verts: list[
        tuple[float, float, float, float, float, float, float, float, float, float]
    ] = []
    wall_indices: list[int] = []
    floor_verts: list[
        tuple[float, float, float, float, float, float, float, float, float, float]
    ] = []
    floor_indices: list[int] = []
    ceil_verts: list[
        tuple[float, float, float, float, float, float, float, float, float, float]
    ] = []
    ceil_indices: list[int] = []

    s = CELL_SIZE
    h = WALL_HEIGHT

    for r in range(rows):
        z0 = r * s
        z1 = (r + 1) * s
        for c in range(cols):
            x0 = c * s
            x1 = (c + 1) * s
            mask = grid[r][c]

            ao_n = 0.44 if (mask & WALL_N) else 1.0
            ao_s = 0.44 if (mask & WALL_S) else 1.0
            ao_w = 0.44 if (mask & WALL_W) else 1.0
            ao_e = 0.44 if (mask & WALL_E) else 1.0
            ao_nw = _corner_ao(grid, rows, cols, r, c, -1, -1)
            ao_ne = _corner_ao(grid, rows, cols, r, c, -1, 1)
            ao_sw = _corner_ao(grid, rows, cols, r, c, 1, -1)
            ao_se = _corner_ao(grid, rows, cols, r, c, 1, 1)

            # Subdivided floor cell (+Y normal) with exact wall-edge fake AO
            _append_subdivided_plane_cell(
                floor_verts,
                floor_indices,
                x0=x0,
                x1=x1,
                z0=z0,
                z1=z1,
                y=0.0,
                is_ceiling=False,
                ao_nw=ao_nw,
                ao_n=ao_n,
                ao_ne=ao_ne,
                ao_w=ao_w,
                ao_c=1.0,
                ao_e=ao_e,
                ao_sw=ao_sw,
                ao_s=ao_s,
                ao_se=ao_se,
            )
            # Subdivided ceiling cell (-Y normal) with exact wall-edge fake AO
            _append_subdivided_plane_cell(
                ceil_verts,
                ceil_indices,
                x0=x0,
                x1=x1,
                z0=z0,
                z1=z1,
                y=h,
                is_ceiling=True,
                ao_nw=ao_nw,
                ao_n=ao_n,
                ao_ne=ao_ne,
                ao_w=ao_w,
                ao_c=1.0,
                ao_e=ao_e,
                ao_sw=ao_sw,
                ao_s=ao_s,
                ao_se=ao_se,
            )

            # Inward-facing wall quads with CCW winding + concave corner vertical crease AO
            if mask & WALL_N:
                ao_l = 0.62 if (mask & WALL_W) else 0.96
                ao_r = 0.62 if (mask & WALL_E) else 0.96
                _append_quad(
                    wall_verts,
                    wall_indices,
                    (x0, 0.0, z0),
                    (x1, 0.0, z0),
                    (x1, h, z0),
                    (x0, h, z0),
                    (0.0, 0.0, 1.0),
                    (ao_l, ao_r, ao_r, ao_l),
                )
            if mask & WALL_S:
                ao_l = 0.62 if (mask & WALL_E) else 0.96
                ao_r = 0.62 if (mask & WALL_W) else 0.96
                _append_quad(
                    wall_verts,
                    wall_indices,
                    (x1, 0.0, z1),
                    (x0, 0.0, z1),
                    (x0, h, z1),
                    (x1, h, z1),
                    (0.0, 0.0, -1.0),
                    (ao_l, ao_r, ao_r, ao_l),
                )
            if mask & WALL_W:
                ao_l = 0.62 if (mask & WALL_S) else 0.96
                ao_r = 0.62 if (mask & WALL_N) else 0.96
                _append_quad(
                    wall_verts,
                    wall_indices,
                    (x0, 0.0, z1),
                    (x0, 0.0, z0),
                    (x0, h, z0),
                    (x0, h, z1),
                    (1.0, 0.0, 0.0),
                    (ao_l, ao_r, ao_r, ao_l),
                )
            if mask & WALL_E:
                ao_l = 0.62 if (mask & WALL_N) else 0.96
                ao_r = 0.62 if (mask & WALL_S) else 0.96
                _append_quad(
                    wall_verts,
                    wall_indices,
                    (x1, 0.0, z0),
                    (x1, 0.0, z1),
                    (x1, h, z1),
                    (x1, h, z0),
                    (-1.0, 0.0, 0.0),
                    (ao_l, ao_r, ao_r, ao_l),
                )

    return {
        "walls": _pack_mesh_payload(wall_verts, wall_indices),
        "floor": _pack_mesh_payload(floor_verts, floor_indices),
        "ceiling": _pack_mesh_payload(ceil_verts, ceil_indices),
    }


def _plan_wall_follower_route(
    grid: list[list[int]],
    rng: random.Random,
    *,
    follow_left: bool,
) -> tuple[tuple[int, int], int, tuple[int, int], list[dict], list[tuple[int, int]]]:
    """Plan a classic 3D Maze wall-following route, exit goal, and 1-2 corridor flip eggs."""
    rows = len(grid)
    cols = len(grid[0])

    dead_ends: list[tuple[int, int]] = []
    for r in range(rows):
        for c in range(cols):
            open_dirs = [d for d in range(4) if not (grid[r][c] & _DIR_WALL_BIT[d])]
            if len(open_dirs) == 1:
                dead_ends.append((r, c))

    start = rng.choice(dead_ends) if dead_ends else (0, 0)
    open_from_start = [
        d for d in range(4) if not (grid[start[0]][start[1]] & _DIR_WALL_BIT[d])
    ]
    start_dir = rng.choice(open_from_start) if open_from_start else DIR_NORTH

    cur_r, cur_c = start
    cur_dir = start_dir
    cell_sequence: list[tuple[int, int]] = [start]
    first_visit_idx: dict[tuple[int, int], int] = {start: 0}

    max_steps = rows * cols * 2
    for step_idx in range(1, max_steps + 1):
        if follow_left:
            priority = (
                (cur_dir + 1) % 4,
                cur_dir,
                (cur_dir - 1) % 4,
                (cur_dir + 2) % 4,
            )
        else:
            priority = (
                (cur_dir - 1) % 4,
                cur_dir,
                (cur_dir + 1) % 4,
                (cur_dir + 2) % 4,
            )
        moved = False
        for d in priority:
            if not (grid[cur_r][cur_c] & _DIR_WALL_BIT[d]):
                dr, dc = _DIR_DELTAS[d]
                cur_r += dr
                cur_c += dc
                cur_dir = d
                pos = (cur_r, cur_c)
                cell_sequence.append(pos)
                if pos not in first_visit_idx:
                    first_visit_idx[pos] = step_idx
                moved = True
                break
        if not moved or len(first_visit_idx) >= rows * cols:
            break

    dead_end_set = set(dead_ends)
    dead_end_set.discard(start)
    target_step = rng.randint(42, 62)

    candidates: list[tuple[int, tuple[int, int]]] = []
    for cell, idx in first_visit_idx.items():
        if cell in dead_end_set and idx >= 18:
            candidates.append((idx, cell))

    if candidates:
        in_window = [item for item in candidates if 34 <= item[0] <= 76]
        pool = in_window if in_window else candidates
        goal_idx, goal_cell = min(pool, key=lambda item: abs(item[0] - target_step))
    else:
        goal_idx = min(len(cell_sequence) - 1, max(1, target_step))
        goal_cell = cell_sequence[goal_idx]

    trimmed_cells = cell_sequence[: goal_idx + 1]

    # Pick 1-2 well-spaced corridor cells along the journey for classic 180-deg flip polyhedrons
    egg_cells: list[tuple[int, int]] = []
    if len(trimmed_cells) >= 12:
        forbidden = {start, goal_cell, trimmed_cells[-2]}
        # Prefer interior corridor cells (not at the very start or right next to goal)
        eligible: list[tuple[int, tuple[int, int]]] = []
        seen_egg: set[tuple[int, int]] = set()
        for idx in range(4, len(trimmed_cells) - 3):
            cell = trimmed_cells[idx]
            if cell in forbidden or cell in seen_egg:
                continue
            seen_egg.add(cell)
            eligible.append((idx, cell))

        if eligible:
            want_count = 2 if (len(eligible) >= 10 and rng.random() < 0.45) else 1
            if want_count == 1:
                mid_pool = [
                    c
                    for idx, c in eligible
                    if len(trimmed_cells) * 0.22 <= idx <= len(trimmed_cells) * 0.72
                ]
                egg_cells.append(rng.choice(mid_pool if mid_pool else [c for _, c in eligible]))
            else:
                first_pool = [
                    c
                    for idx, c in eligible
                    if len(trimmed_cells) * 0.16 <= idx <= len(trimmed_cells) * 0.42
                ]
                second_pool = [
                    c
                    for idx, c in eligible
                    if len(trimmed_cells) * 0.56 <= idx <= len(trimmed_cells) * 0.82
                ]
                if first_pool:
                    egg_cells.append(rng.choice(first_pool))
                if second_pool:
                    c2 = rng.choice(second_pool)
                    if c2 not in egg_cells:
                        egg_cells.append(c2)

    actions: list[dict] = []
    facing = start_dir
    yaw = _DIR_YAW_DEG[facing]
    i = 0
    n_steps = len(trimmed_cells) - 1

    while i < n_steps:
        r0, c0 = trimmed_cells[i]
        r1, c1 = trimmed_cells[i + 1]
        dr, dc = r1 - r0, c1 - c0
        next_dir = _DIR_DELTAS.index((dr, dc))

        if next_dir != facing:
            diff = (next_dir - facing) % 4
            if diff == 1:
                delta_yaw = 90.0
                turn_dur = _TURN_90_DURATION
            elif diff == 3:
                delta_yaw = -90.0
                turn_dur = _TURN_90_DURATION
            else:
                delta_yaw = 180.0 if follow_left else -180.0
                turn_dur = _TURN_180_DURATION

            cx = (c0 + 0.5) * CELL_SIZE
            cz = (r0 + 0.5) * CELL_SIZE
            actions.append(
                {
                    "kind": "turn",
                    "x": cx,
                    "z": cz,
                    "start_yaw": yaw,
                    "delta_yaw": delta_yaw,
                    "duration": turn_dur,
                }
            )
            yaw += delta_yaw
            facing = next_dir

        run_start = i
        while i < n_steps:
            ar, ac = trimmed_cells[i]
            br, bc = trimmed_cells[i + 1]
            if (br - ar, bc - ac) != _DIR_DELTAS[facing]:
                break
            i += 1

        sr, sc = trimmed_cells[run_start]
        er, ec = trimmed_cells[i]
        start_x = (sc + 0.5) * CELL_SIZE
        start_z = (sr + 0.5) * CELL_SIZE
        end_x = (ec + 0.5) * CELL_SIZE
        end_z = (er + 0.5) * CELL_SIZE
        dist_cells = float(i - run_start)

        if i == n_steps:
            f_dr, f_dc = _DIR_DELTAS[facing]
            stop_back = 0.64
            end_x -= f_dc * stop_back * CELL_SIZE
            end_z -= f_dr * stop_back * CELL_SIZE
            dist_cells = max(0.28, dist_cells - stop_back)

        ramp_frac = min(0.36, 0.28 / max(0.28, dist_cells))
        duration = dist_cells / (_MOVE_CRUISE_CELLS_PER_SEC * (1.0 - ramp_frac))
        actions.append(
            {
                "kind": "move",
                "x0": start_x,
                "z0": start_z,
                "x1": end_x,
                "z1": end_z,
                "yaw": yaw,
                "ramp": ramp_frac,
                "duration": max(0.20, duration),
            }
        )

    return start, start_dir, goal_cell, actions, egg_cells


# =============================================================================
# 5 Retro 64x64 Procedural Pixel-Art Texture Themes (Nearest-Filtered)
# =============================================================================


def _gen_win95_brick_wall() -> bytes:
    """Theme 0 Wall (Win95 Classic): Warm terracotta bricks (#A83824-#C04A34) + light gray mortar."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(19950825)
    brick_h, brick_w = 8, 16  # 8 rows high x 4 bricks wide (Running Bond)
    rows, cols = size // brick_h, size // brick_w

    brick_tones: list[list[tuple[float, float, float]]] = []
    for _r in range(rows):
        row_t: list[tuple[float, float, float]] = []
        for _c in range(cols):
            variant = rng.random()
            if variant < 0.18:
                # Occasional slightly deeper warm terracotta brick (~#8F2E1E)
                tone = (rng.uniform(142, 158), rng.uniform(45, 55), rng.uniform(29, 36))
            elif variant < 0.74:
                # Core bright Win95 terracotta red (#A83824 - #B8422C)
                tone = (rng.uniform(168, 186), rng.uniform(56, 68), rng.uniform(36, 46))
            else:
                # Warm sun-kissed clay brick (#B84530 - #C04A34)
                tone = (rng.uniform(184, 195), rng.uniform(68, 78), rng.uniform(46, 55))
            row_t.append(tone)
        brick_tones.append(row_t)

    idx = 0
    for py in range(size):
        row = py // brick_h
        ly = py % brick_h
        stagger = (brick_w // 2) if (row % 2 == 1) else 0
        for px in range(size):
            sx = (px + stagger) % size
            col = sx // brick_w
            lx = sx % brick_w

            if ly == 0 or lx == 0:
                # Crisp light/medium cement-gray mortar (#8F8F8F - #A6A6A6) with fine neutral grain
                m = 154.0 + rng.uniform(-9.0, 10.0)
                r_c, g_c, b_c = m + 1.0, m, m - 1.0
            else:
                br_r, br_g, br_b = brick_tones[row][col]
                # Restrained top/left highlight pixel & 1px bottom/right dark red-brown shadow edge
                if ly == brick_h - 1 or lx == 1:
                    bevel = 1.11
                elif ly == 1 or lx == brick_w - 1:
                    bevel = 0.78
                else:
                    bevel = 1.0
                grain = rng.uniform(-7.0, 7.0)
                speckle = rng.uniform(-16.0, 12.0) if rng.random() < 0.11 else 0.0
                r_c = br_r * bevel + grain + speckle
                g_c = br_g * bevel + grain * 0.65 + speckle * 0.55
                b_c = br_b * bevel + grain * 0.50 + speckle * 0.45

            buf[idx] = _clamp_u8(r_c)
            buf[idx + 1] = _clamp_u8(g_c)
            buf[idx + 2] = _clamp_u8(b_c)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


def _gen_win95_honey_wood_floor() -> bytes:
    """Theme 0 Floor (Win95 Classic): Warm honey/oak planks (#8C6130-#A6753E) laid longitudinally."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(19950901)
    plank_w = 8  # 8 crisp longitudinal boards across 64px
    n_planks = size // plank_w
    plank_base = [
        (rng.uniform(140, 166), rng.uniform(97, 117), rng.uniform(48, 62))
        for _ in range(n_planks)
    ]
    # Staggered transverse end-joints per board
    end_joints = (12, 44, 26, 56, 8, 38, 20, 50)

    idx = 0
    for py in range(size):
        for px in range(size):
            plank = px // plank_w
            lx = px % plank_w
            pr, pg, pb = plank_base[plank]
            jy = end_joints[plank % len(end_joints)]
            dy_j = (py - jy) % size

            # Subtle longitudinal wood grain: light amber streaks (#B88649) & dark oak lines (#5C3B1A)
            wave = math.sin((px + plank * 2.3) * 1.15 + math.sin(py * 0.14) * 1.4)
            fine = math.cos(px * 2.4 + py * 0.07)
            noise = rng.uniform(-6.0, 6.0)

            if lx == 0 or dy_j == 0:
                # Thin crisp dark-brown plank seam (#5C3B1A)
                r_c = 92.0 + noise * 0.6
                g_c = 59.0 + noise * 0.45
                b_c = 26.0 + noise * 0.35
            else:
                if lx == 1 or dy_j == 1:
                    bevel = 1.07
                elif lx == plank_w - 1 or dy_j == size - 1:
                    bevel = 0.90
                else:
                    bevel = 1.0
                if wave > 0.62:
                    # Warm amber highlight streak toward #B88649
                    r_c = pr * bevel + 16.0 + fine * 3.0 + noise
                    g_c = pg * bevel + 13.0 + fine * 2.4 + noise * 0.8
                    b_c = pb * bevel + 8.0 + fine * 1.6 + noise * 0.6
                elif wave < -0.68:
                    # Subtle dark oak grain fiber toward #5C3B1A
                    r_c = pr * bevel - 28.0 + noise
                    g_c = pg * bevel - 21.0 + noise * 0.8
                    b_c = pb * bevel - 13.0 + noise * 0.6
                else:
                    r_c = pr * bevel + wave * 9.0 + fine * 3.5 + noise
                    g_c = pg * bevel + wave * 7.0 + fine * 2.6 + noise * 0.8
                    b_c = pb * bevel + wave * 4.2 + fine * 1.6 + noise * 0.6

            buf[idx] = _clamp_u8(r_c)
            buf[idx + 1] = _clamp_u8(g_c)
            buf[idx + 2] = _clamp_u8(b_c)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


def _gen_win95_ceiling_grid() -> bytes:
    """Theme 0 Ceiling (Win95 Classic): Bright gray-white (#C8C8C8-#D6D6D6) 2x2 acoustic drop grid."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(19950915)
    tile = 32  # Clean 2x2 suspended ceiling grid
    tile_shift = [[rng.uniform(-4.0, 4.0) for _ in range(2)] for _ in range(2)]

    idx = 0
    for py in range(size):
        ry, ty = py // tile, py % tile
        for px in range(size):
            rx, tx = px // tile, px % tile
            t_off = tile_shift[ry][rx]

            if tx == 0 or ty == 0:
                # Crisp medium-gray T-bar grid line (#8C8C8C - #9A9A9A)
                base = 146.0 + rng.uniform(-5.0, 6.0)
            elif tx == 1 or ty == tile - 1:
                # Subtle clean light tile edge
                base = 214.0 + t_off + rng.uniform(-3.0, 3.0)
            else:
                # Bright clean neutral light gray (#C8C8C8 - #D6D6D6) + sparse 1px acoustic speckles
                base = 207.0 + t_off + rng.uniform(-4.0, 4.0)
                roll = rng.random()
                if roll < 0.065:
                    base -= rng.uniform(22.0, 36.0)
                elif roll < 0.105:
                    base += rng.uniform(6.0, 12.0)

            buf[idx] = _clamp_u8(base)
            buf[idx + 1] = _clamp_u8(base)
            buf[idx + 2] = _clamp_u8(base + 1.0)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


def _gen_nether_brick_wall() -> bytes:
    """Theme 4 Wall (Nether Fortress): Preserved aged dark crimson bricks, bevels & dark mortar."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(19950824)
    brick_h, brick_w = 8, 16
    rows, cols = size // brick_h, size // brick_w

    brick_tones: list[list[tuple[float, float, float]]] = []
    for _r in range(rows):
        row_t: list[tuple[float, float, float]] = []
        for _c in range(cols):
            # Strong per-brick variation: some darker burnt bricks, some warmer clay bricks
            variant = rng.random()
            if variant < 0.22:
                tone = (rng.uniform(118, 138), rng.uniform(36, 48), rng.uniform(26, 36))
            elif variant < 0.78:
                tone = (rng.uniform(140, 174), rng.uniform(44, 62), rng.uniform(30, 44))
            else:
                tone = (rng.uniform(164, 188), rng.uniform(60, 78), rng.uniform(36, 52))
            row_t.append(tone)
        brick_tones.append(row_t)

    # Slight organic mortar thickness jitter per brick edge
    idx = 0
    for py in range(size):
        row = py // brick_h
        ly = py % brick_h
        stagger = (brick_w // 2) if (row % 2 == 1) else 0
        for px in range(size):
            sx = (px + stagger) % size
            col = sx // brick_w
            lx = sx % brick_w

            grain = rng.uniform(-16.0, 16.0)
            grit = rng.uniform(-28.0, 12.0) if rng.random() < 0.18 else 0.0
            uneven_mortar = (ly == 1 and rng.random() < 0.14) or (
                lx == 1 and rng.random() < 0.12
            )

            if ly == 0 or lx == 0 or uneven_mortar:
                # Deep, uneven charcoal-taupe mortar joint
                m = 66.0 + grain * 0.7 + grit * 0.35
                r_c, g_c, b_c = m + 3.0, m - 2.0, m - 7.0
            else:
                br_r, br_g, br_b = brick_tones[row][col]
                # Crisp top (ly=brick_h-1) / left (lx=1) highlight; bottom (ly=1) / right (lx=brick_w-1) shadow
                if ly == brick_h - 1 or lx == 1:
                    bevel = 1.18
                elif ly == 1 or lx == brick_w - 1:
                    bevel = 0.72
                elif ly == brick_h - 2 and lx == 2:
                    bevel = 1.07
                else:
                    bevel = 1.0
                r_c = br_r * bevel + grain + grit
                g_c = br_g * bevel + grain * 0.65 + grit * 0.55
                b_c = br_b * bevel + grain * 0.55 + grit * 0.45

            buf[idx] = _clamp_u8(r_c)
            buf[idx + 1] = _clamp_u8(g_c)
            buf[idx + 2] = _clamp_u8(b_c)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


def _gen_nether_dark_wood_floor() -> bytes:
    """Theme 4 Floor (Nether Fortress): Preserved rich dark aged walnut/oak planks & iron nails."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(19980625)
    plank_h = 16
    planks = size // plank_h
    plank_base = [
        (rng.uniform(86, 114), rng.uniform(56, 76), rng.uniform(32, 46))
        for _ in range(planks)
    ]
    joints = (10, 42, 24, 54)

    idx = 0
    for py in range(size):
        plank = py // plank_h
        ly = py % plank_h
        pr, pg, pb = plank_base[plank]
        jx = joints[plank % len(joints)]
        for px in range(size):
            knot = math.exp(
                -(((px - ((jx + 22) % size)) ** 2) / 28.0 + ((ly - 8) ** 2) / 10.0)
            )
            grain = (
                math.sin((py + plank * 3.1) * 0.90 + math.sin(px * 0.16) * 1.6) * 10.0
                + math.cos(py * 1.9 + px * 0.08) * 5.0
                - knot * 22.0
            )
            noise = rng.uniform(-11.0, 11.0)
            dx_j = (px - jx) % size

            if ly == 0 or dx_j == 0 or (ly == plank_h - 1 and rng.random() < 0.12):
                r_c = 30.0 + noise * 0.45
                g_c = 20.0 + noise * 0.35
                b_c = 13.0 + noise * 0.25
            elif ly in (3, plank_h - 4) and dx_j in (2, size - 2):
                r_c, g_c, b_c = 38.0, 30.0, 24.0
            else:
                if ly == plank_h - 1 or dx_j == 1:
                    bevel = 1.14
                elif ly == 1 or dx_j == size - 1:
                    bevel = 0.78
                else:
                    bevel = 1.0
                r_c = pr * bevel + grain + noise
                g_c = pg * bevel + grain * 0.74 + noise * 0.8
                b_c = pb * bevel + grain * 0.50 + noise * 0.6

            buf[idx] = _clamp_u8(r_c)
            buf[idx + 1] = _clamp_u8(g_c)
            buf[idx + 2] = _clamp_u8(b_c)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


def _gen_nether_plaster_ceiling() -> bytes:
    """Theme 4 Ceiling (Nether Fortress): Preserved muted dark gray plaster tiles & stipple."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(20011025)
    tile = 32
    tile_shift = [[rng.uniform(-9.0, 9.0) for _ in range(2)] for _ in range(2)]

    idx = 0
    for py in range(size):
        ty = py % tile
        ry = py // tile
        for px in range(size):
            tx = px % tile
            rx = px // tile
            mottle = math.sin(px * 0.19) * math.cos(py * 0.17) * 7.0
            grain = rng.uniform(-12.0, 12.0)
            pinhole = -34.0 if rng.random() < 0.095 else 0.0
            t_off = tile_shift[ry][rx]

            if tx == 0 or ty == 0:
                base = 84.0 + grain * 0.45
            elif tx == 1 or ty == tile - 1:
                base = 166.0 + t_off + grain * 0.5
            elif tx == tile - 1 or ty == 1:
                base = 114.0 + t_off + grain * 0.5
            else:
                base = 144.0 + t_off + mottle + grain + pinhole

            buf[idx] = _clamp_u8(base + 2.0)
            buf[idx + 1] = _clamp_u8(base + 1.0)
            buf[idx + 2] = _clamp_u8(base - 4.0)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


def _gen_theme1_mossy_stone_wall() -> bytes:
    """Theme 1 Wall: Ashlar dungeon stone blocks with crevices, chiseled bevels & emerald moss."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(19960315)
    row_h = 16
    col_w = 16
    rows, cols = size // row_h, size // col_w

    stone_tones = [
        [
            (rng.uniform(76, 114), rng.uniform(82, 118), rng.uniform(78, 112))
            for _ in range(cols)
        ]
        for _ in range(rows)
    ]
    moss_seed = [[rng.random() for _ in range(cols)] for _ in range(rows)]

    idx = 0
    for py in range(size):
        row = py // row_h
        ly = py % row_h
        stagger = 8 if (row % 2 == 1) else 0
        for px in range(size):
            sx = (px + stagger) % size
            col = sx // col_w
            lx = sx % col_w

            grain = rng.uniform(-15.0, 15.0)
            pit = rng.uniform(-30.0, -10.0) if rng.random() < 0.14 else 0.0
            moss_wave = (
                math.sin(px * 0.24 + py * 0.16) * 0.5
                + math.cos(px * 0.13 - py * 0.29) * 0.5
            )
            near_joint = ly <= 2 or ly >= row_h - 3 or lx <= 2 or lx >= col_w - 2
            is_moss = (
                (near_joint and moss_wave > 0.12 and rng.random() < 0.72)
                or (moss_seed[row][col] > 0.62 and moss_wave > 0.35 and rng.random() < 0.65)
            )
            uneven_seam = (ly == 1 and rng.random() < 0.18) or (
                lx == 1 and rng.random() < 0.16
            )

            if ly == 0 or lx == 0 or uneven_seam:
                if is_moss:
                    r_c, g_c, b_c = 28.0 + grain * 0.4, 56.0 + grain * 0.6, 24.0 + grain * 0.4
                else:
                    m = 36.0 + grain * 0.5
                    r_c, g_c, b_c = m, m + 3.0, m + 1.0
            else:
                sr, sg, sb = stone_tones[row][col]
                if ly == row_h - 1 or lx == 1:
                    bevel = 1.20
                elif ly == 1 or lx == col_w - 1:
                    bevel = 0.68
                else:
                    bevel = 1.0
                r_c = sr * bevel + grain + pit
                g_c = sg * bevel + grain + pit
                b_c = sb * bevel + grain + pit
                if is_moss:
                    blend = rng.uniform(0.55, 0.85)
                    mr = 42.0 + rng.uniform(-8, 12)
                    mg = 88.0 + rng.uniform(-14, 18)
                    mb = 34.0 + rng.uniform(-8, 10)
                    r_c = r_c * (1.0 - blend) + mr * blend
                    g_c = g_c * (1.0 - blend) + mg * blend
                    b_c = b_c * (1.0 - blend) + mb * blend

            buf[idx] = _clamp_u8(r_c)
            buf[idx + 1] = _clamp_u8(g_c)
            buf[idx + 2] = _clamp_u8(b_c)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


def _gen_theme1_bluestone_floor() -> bytes:
    """Theme 1 Floor: Damp bluestone flagstone slabs with mossy dark joints & bevels."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(19960910)
    slab_h, slab_w = 16, 32
    slabs = [
        [
            (rng.uniform(56, 78), rng.uniform(68, 92), rng.uniform(76, 102))
            for _ in range(size // slab_w)
        ]
        for _ in range(size // slab_h)
    ]

    idx = 0
    for py in range(size):
        row = py // slab_h
        ly = py % slab_h
        stagger = 14 if (row % 2 == 1) else 0
        for px in range(size):
            sx = (px + stagger) % size
            col = sx // slab_w
            lx = sx % slab_w

            grain = rng.uniform(-12.0, 12.0)
            damp = math.sin(px * 0.21 + py * 0.17) * 7.0
            if ly == 0 or lx == 0 or (ly == 1 and rng.random() < 0.14):
                moss_seam = rng.random() < 0.30
                r_c = (26.0 if moss_seam else 28.0) + grain * 0.4
                g_c = (44.0 if moss_seam else 32.0) + grain * 0.4
                b_c = (24.0 if moss_seam else 36.0) + grain * 0.4
            else:
                sr, sg, sb = slabs[row][col]
                if ly == slab_h - 1 or lx == 1:
                    bevel = 1.17
                elif ly == 1 or lx == slab_w - 1:
                    bevel = 0.72
                else:
                    bevel = 1.0
                r_c = sr * bevel + grain + damp * 0.7
                g_c = sg * bevel + grain + damp
                b_c = sb * bevel + grain + damp * 1.1

            buf[idx] = _clamp_u8(r_c)
            buf[idx + 1] = _clamp_u8(g_c)
            buf[idx + 2] = _clamp_u8(b_c)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


def _gen_theme1_dark_stone_ceiling() -> bytes:
    """Theme 1 Ceiling: Heavy dark carved stone vault slabs with gritty speckles."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(19961201)
    tile = 16
    tones = [
        [rng.uniform(54.0, 76.0) for _ in range(size // tile)]
        for _ in range(size // tile)
    ]

    idx = 0
    for py in range(size):
        row = py // tile
        ly = py % tile
        for px in range(size):
            col = px // tile
            lx = px % tile
            grain = rng.uniform(-11.0, 11.0)
            if lx == 0 or ly == 0:
                base = 24.0 + grain * 0.4
            else:
                b0 = tones[row][col]
                if ly == tile - 1 or lx == 1:
                    bevel = 1.16
                elif ly == 1 or lx == tile - 1:
                    bevel = 0.70
                else:
                    bevel = 1.0
                base = b0 * bevel + grain
            buf[idx] = _clamp_u8(base - 2.0)
            buf[idx + 1] = _clamp_u8(base + 1.0)
            buf[idx + 2] = _clamp_u8(base + 3.0)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


def _gen_theme2_marble_wall() -> bytes:
    """Theme 2 Wall: Classic 90s veined marble slabs with carved panel bevels & dark seams."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(19970420)
    panel = 32
    panel_tint = [
        [(rng.uniform(-8, 8), rng.uniform(-8, 6), rng.uniform(-6, 8)) for _ in range(2)]
        for _ in range(2)
    ]

    idx = 0
    for py in range(size):
        ry, ly = py // panel, py % panel
        for px in range(size):
            rx, lx = px // panel, px % panel
            tr, tg, tb = panel_tint[ry][rx]

            # Diagonal organic marble veins
            warp = math.sin(px * 0.22 + ry * 2.1) * 2.4 + math.cos(py * 0.19 - rx * 1.7) * 2.0
            vein_a = abs(math.sin((px * 0.16 + py * 0.13) + warp))
            vein_b = abs(math.sin((px * 0.09 - py * 0.18) + warp * 0.7))
            vein_dark = pow(max(0.0, 1.0 - vein_a), 6.0) * 52.0
            vein_warm = pow(max(0.0, 1.0 - vein_b), 8.0) * 28.0
            grain = rng.uniform(-7.0, 7.0)

            if lx == 0 or ly == 0:
                r_c, g_c, b_c = 44.0 + grain * 0.5, 42.0 + grain * 0.5, 46.0 + grain * 0.5
            else:
                if ly == panel - 1 or lx == 1:
                    bevel = 1.15
                elif ly == 1 or lx == panel - 1:
                    bevel = 0.76
                elif lx in (4, panel - 5) or ly in (4, panel - 5):
                    # Subtle classical inset molding groove
                    bevel = 0.88
                else:
                    bevel = 1.0
                r_c = (152.0 + tr) * bevel - vein_dark * 0.92 - vein_warm * 0.55 + grain
                g_c = (146.0 + tg) * bevel - vein_dark * 0.96 - vein_warm * 0.70 + grain
                b_c = (142.0 + tb) * bevel - vein_dark * 0.85 - vein_warm * 0.95 + grain

            buf[idx] = _clamp_u8(r_c)
            buf[idx + 1] = _clamp_u8(g_c)
            buf[idx + 2] = _clamp_u8(b_c)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


def _gen_theme2_checker_floor() -> bytes:
    """Theme 2 Floor: Iconic retro marble checkerboard tiles with dark grout & bevels."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(19970811)
    tile = 16

    idx = 0
    for py in range(size):
        ry, ly = py // tile, py % tile
        for px in range(size):
            rx, lx = px // tile, px % tile
            is_light = ((rx + ry) % 2) == 0
            grain = rng.uniform(-8.0, 8.0)
            vein = math.sin(px * 0.25 + py * 0.21 + math.sin(px * 0.14)) * 7.0

            if lx == 0 or ly == 0:
                r_c, g_c, b_c = 32.0 + grain * 0.4, 32.0 + grain * 0.4, 36.0 + grain * 0.4
            else:
                if ly == tile - 1 or lx == 1:
                    bevel = 1.14
                elif ly == 1 or lx == tile - 1:
                    bevel = 0.78
                else:
                    bevel = 1.0
                if is_light:
                    r_c = 158.0 * bevel + vein + grain
                    g_c = 152.0 * bevel + vein * 0.9 + grain
                    b_c = 142.0 * bevel + vein * 0.8 + grain
                else:
                    r_c = 48.0 * bevel + vein * 0.5 + grain * 0.7
                    g_c = 52.0 * bevel + vein * 0.5 + grain * 0.7
                    b_c = 60.0 * bevel + vein * 0.6 + grain * 0.7

            buf[idx] = _clamp_u8(r_c)
            buf[idx + 1] = _clamp_u8(g_c)
            buf[idx + 2] = _clamp_u8(b_c)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


def _gen_theme2_coffered_ceiling() -> bytes:
    """Theme 2 Ceiling: Ornate carved classical coffered lattice ceiling."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(19971103)
    tile = 32

    idx = 0
    for py in range(size):
        ly = py % tile
        for px in range(size):
            lx = px % tile
            grain = rng.uniform(-8.0, 8.0)
            dx = abs(lx - 15.5)
            dy = abs(ly - 15.5)
            ring = max(dx, dy)

            if lx == 0 or ly == 0:
                base = 44.0
            elif ring > 13.5:
                base = 148.0 if (lx == 1 or ly == tile - 1) else 124.0
            elif ring > 11.0:
                base = 76.0
            elif ring > 8.5:
                base = 136.0 if (lx < 16 or ly > 16) else 102.0
            elif ring < 3.2 or abs(dx - dy) < 1.2:
                # Carved central rosette / diagonal filigree
                base = 138.0
            else:
                base = 94.0

            buf[idx] = _clamp_u8(base + 4.0 + grain)
            buf[idx + 1] = _clamp_u8(base + 1.0 + grain)
            buf[idx + 2] = _clamp_u8(base - 4.0 + grain)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


def _gen_theme3_metal_wall() -> bytes:
    """Theme 3 Wall: Riveted industrial steel bulkhead plates with rust streaks & bevels."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(19990115)
    plate_h, plate_w = 32, 32
    plate_base = [
        [
            (rng.uniform(72, 92), rng.uniform(78, 100), rng.uniform(86, 110))
            for _ in range(2)
        ]
        for _ in range(2)
    ]

    idx = 0
    for py in range(size):
        ry, ly = py // plate_h, py % plate_h
        for px in range(size):
            rx, lx = px // plate_w, px % plate_w
            pr, pg, pb = plate_base[ry][rx]

            # Brushed horizontal metal streaks + retro grain
            brush = math.sin(py * 1.45 + rx * 2.0) * 5.0
            grain = rng.uniform(-9.0, 9.0)
            rivet = (lx in (3, plate_w - 4) and ly in (3, plate_h - 4)) or (
                lx == plate_w // 2 and ly in (3, plate_h - 4)
            )
            rivet_hi = (lx in (2, plate_w - 5) and ly in (4, plate_h - 3))
            rust_wave = math.sin(px * 0.27 + ry * 1.3) * math.cos(py * 0.12)
            rust = max(0.0, rust_wave - 0.52) * (1.4 if ly < 10 else 0.5)

            if lx == 0 or ly == 0:
                r_c, g_c, b_c = 28.0 + grain * 0.4, 32.0 + grain * 0.4, 36.0 + grain * 0.4
            elif rivet:
                r_c, g_c, b_c = 44.0, 48.0, 54.0
            elif rivet_hi:
                r_c, g_c, b_c = 136.0, 144.0, 154.0
            else:
                if ly == plate_h - 1 or lx == 1:
                    bevel = 1.24
                elif ly == 1 or lx == plate_w - 1:
                    bevel = 0.66
                elif ly == plate_h // 2:
                    bevel = 0.84
                else:
                    bevel = 1.0
                r_c = pr * bevel + brush + grain + rust * 58.0
                g_c = pg * bevel + brush + grain + rust * 18.0
                b_c = pb * bevel + brush + grain - rust * 24.0

            buf[idx] = _clamp_u8(r_c)
            buf[idx + 1] = _clamp_u8(g_c)
            buf[idx + 2] = _clamp_u8(b_c)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


def _gen_theme3_metal_grid_floor() -> bytes:
    """Theme 3 Floor: Industrial steel grating & diamond tread plate over dark subfloor."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(19990707)
    cell = 8

    idx = 0
    for py in range(size):
        ly = py % cell
        for px in range(size):
            lx = px % cell
            grain = rng.uniform(-7.0, 7.0)
            is_frame = (px % 32 == 0) or (py % 32 == 0)
            is_bar = lx in (0, 1) or ly in (0, 1)
            is_diag = abs(lx - ly) <= 1 and (lx in (3, 4))

            if is_frame:
                r_c, g_c, b_c = 104.0 + grain, 112.0 + grain, 122.0 + grain
            elif is_bar:
                hi = 1.16 if (lx == 1 or ly == 1) else 0.78
                r_c = 74.0 * hi + grain
                g_c = 82.0 * hi + grain
                b_c = 92.0 * hi + grain
            elif is_diag:
                r_c, g_c, b_c = 86.0 + grain, 94.0 + grain, 104.0 + grain
            else:
                # Deep dark recess beneath the steel grating
                r_c, g_c, b_c = 20.0 + grain * 0.4, 24.0 + grain * 0.4, 28.0 + grain * 0.4

            buf[idx] = _clamp_u8(r_c)
            buf[idx + 1] = _clamp_u8(g_c)
            buf[idx + 2] = _clamp_u8(b_c)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


def _gen_theme3_steel_ceiling() -> bytes:
    """Theme 3 Ceiling: Dark structural steel I-beams & ribbed industrial decking."""
    size = 64
    buf = bytearray(size * size * 4)
    rng = random.Random(19991231)

    idx = 0
    for py in range(size):
        for px in range(size):
            grain = rng.uniform(-7.0, 7.0)
            beam_x = px % 32
            beam_y = py % 32
            on_girder = beam_x < 4 or beam_y < 4
            if on_girder:
                bolt = (beam_x == 2 and py % 8 == 4) or (beam_y == 2 and px % 8 == 4)
                if bolt:
                    r_c, g_c, b_c = 96.0, 104.0, 114.0
                elif beam_x == 1 or beam_y == 1:
                    r_c, g_c, b_c = 74.0 + grain, 82.0 + grain, 92.0 + grain
                else:
                    r_c, g_c, b_c = 42.0 + grain, 48.0 + grain, 56.0 + grain
            else:
                # Corrugated dark steel decking ribs
                rib = 1.14 if (px % 8 in (1, 2)) else (0.76 if (px % 8 == 0) else 0.94)
                r_c = 50.0 * rib + grain
                g_c = 56.0 * rib + grain
                b_c = 64.0 * rib + grain

            buf[idx] = _clamp_u8(r_c)
            buf[idx + 1] = _clamp_u8(g_c)
            buf[idx + 2] = _clamp_u8(b_c)
            buf[idx + 3] = 255
            idx += 4
    return bytes(buf)


_THEME_GENERATORS: tuple[dict[str, object], ...] = (
    {
        "wall": _gen_win95_brick_wall,
        "floor": _gen_win95_honey_wood_floor,
        "ceiling": _gen_win95_ceiling_grid,
    },
    {
        "wall": _gen_theme1_mossy_stone_wall,
        "floor": _gen_theme1_bluestone_floor,
        "ceiling": _gen_theme1_dark_stone_ceiling,
    },
    {
        "wall": _gen_theme2_marble_wall,
        "floor": _gen_theme2_checker_floor,
        "ceiling": _gen_theme2_coffered_ceiling,
    },
    {
        "wall": _gen_theme3_metal_wall,
        "floor": _gen_theme3_metal_grid_floor,
        "ceiling": _gen_theme3_steel_ceiling,
    },
    {
        "wall": _gen_nether_brick_wall,
        "floor": _gen_nether_dark_wood_floor,
        "ceiling": _gen_nether_plaster_ceiling,
    },
)


def get_theme_texture_bytes(theme_index: int, layer: str) -> QByteArray:
    """Return cached 64x64 RGBA8 pixel buffer for the given theme index and layer."""
    idx = int(theme_index) % len(_THEME_GENERATORS)
    norm_layer = layer if layer in ("wall", "floor", "ceiling") else "wall"
    key = (idx, norm_layer)
    cached = _THEME_TEXTURE_CACHE.get(key)
    if cached is None:
        gen_fn = _THEME_GENERATORS[idx][norm_layer]
        cached = QByteArray(gen_fn())
        _THEME_TEXTURE_CACHE[key] = cached
    return cached


class MazeThemeTextureData(QQuick3DTextureData):
    """Dynamic 64x64 RGBA8 procedural texture data switching across the 4 retro themes."""

    layerChanged = Signal()
    themeIndexChanged = Signal()

    def __init__(
        self, parent=None, *, default_layer: str = "wall", default_theme: int = 0
    ) -> None:
        super().__init__(parent)
        self._layer = default_layer
        self._theme_index = int(default_theme) % len(MAZE_THEMES)
        self._upload()

    def _get_layer(self) -> str:
        return self._layer

    def _set_layer(self, layer: str) -> None:
        norm = str(layer or "wall").strip().lower()
        if norm == "walls":
            norm = "wall"
        if norm not in ("wall", "floor", "ceiling"):
            norm = "wall"
        if norm == self._layer:
            return
        self._layer = norm
        self.layerChanged.emit()
        self._upload()

    def _get_theme_index(self) -> int:
        return self._theme_index

    def _set_theme_index(self, index: int) -> None:
        idx = int(index) % len(MAZE_THEMES)
        if idx == self._theme_index:
            return
        self._theme_index = idx
        self.themeIndexChanged.emit()
        self._upload()

    layer = Property(str, _get_layer, _set_layer, notify=layerChanged)
    themeIndex = Property(
        int, _get_theme_index, _set_theme_index, notify=themeIndexChanged
    )

    def _upload(self) -> None:
        self.setSize(QSize(64, 64))
        self.setFormat(QQuick3DTextureData.Format.RGBA8)
        self.setHasTransparency(False)
        self.setTextureData(get_theme_texture_bytes(self._theme_index, self._layer))


class MazeBrickTextureData(MazeThemeTextureData):
    """Backward-compatible Theme 0 brick wall texture data."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent, default_layer="wall", default_theme=0)


class MazeFloorTextureData(MazeThemeTextureData):
    """Backward-compatible Theme 0 dark wood floor texture data."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent, default_layer="floor", default_theme=0)


class MazeCeilingTextureData(MazeThemeTextureData):
    """Backward-compatible Theme 0 plaster ceiling texture data."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent, default_layer="ceiling", default_theme=0)


def _load_aged_poster_texture() -> tuple[int, int, QByteArray]:
    """Load evil_poster.png, downscale to retro pixel size, and add aged frame + vignette."""
    global _POSTER_TEX_CACHE
    if _POSTER_TEX_CACHE is not None:
        return _POSTER_TEX_CACHE

    ensure_easter_egg_assets(force_download=False)
    poster_path = get_easter_egg_path("evil_poster.png")
    tw, th = 96, 128

    from PIL import Image

    if poster_path.is_file():
        with Image.open(poster_path) as im:
            src = im.convert("RGBA").resize((tw - 8, th - 8), Image.Resampling.BILINEAR)
    else:
        src = Image.new("RGBA", (tw - 8, th - 8), (64, 24, 28, 255))

    canvas = Image.new("RGBA", (tw, th), (28, 22, 20, 255))
    canvas.paste(src, (4, 4))
    px = canvas.load()
    rng = random.Random(20240529)

    for y in range(th):
        ny = (y / max(1, th - 1)) * 2.0 - 1.0
        for x in range(tw):
            nx = (x / max(1, tw - 1)) * 2.0 - 1.0
            r_c, g_c, b_c, a_c = px[x, y]

            # Aged distressed wooden/paper frame around the 4px border
            if x == 0 or y == 0 or x == tw - 1 or y == th - 1:
                r_c, g_c, b_c = 22, 18, 17
            elif x < 4 or y < 4 or x >= tw - 4 or y >= th - 4:
                bevel = 1.18 if (x == 1 or y == 1) else (0.72 if (x == tw - 2 or y == th - 2) else 1.0)
                n_val = rng.uniform(-10.0, 10.0)
                r_c = _clamp_u8(58.0 * bevel + n_val)
                g_c = _clamp_u8(42.0 * bevel + n_val * 0.8)
                b_c = _clamp_u8(36.0 * bevel + n_val * 0.7)
            else:
                # Subtle dark vignette + vintage muted toning + retro grain so it sits naturally on dark walls
                vign = max(0.46, 1.0 - 0.42 * (nx * nx * 0.65 + ny * ny * 0.65))
                luma = 0.299 * r_c + 0.587 * g_c + 0.114 * b_c
                grain = rng.uniform(-9.0, 9.0)
                r_c = _clamp_u8((r_c * 0.86 + luma * 0.14) * vign * 0.90 + grain)
                g_c = _clamp_u8((g_c * 0.84 + luma * 0.14) * vign * 0.86 + grain * 0.8)
                b_c = _clamp_u8((b_c * 0.82 + luma * 0.14) * vign * 0.84 + grain * 0.75)

            px[x, y] = (r_c, g_c, b_c, a_c)

    # Flip vertically so row 0 = bottom matching QtQuick3D UV0
    flipped = canvas.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    _POSTER_TEX_CACHE = (tw, th, QByteArray(flipped.tobytes("raw", "RGBA")))
    return _POSTER_TEX_CACHE


class MazePosterTextureData(QQuick3DTextureData):
    """Retro aged & vignetted Evil Neuro wall poster texture data."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        w, h, data = _load_aged_poster_texture()
        self.setSize(QSize(w, h))
        self.setFormat(QQuick3DTextureData.Format.RGBA8)
        self.setHasTransparency(False)
        self.setTextureData(data)


class MazePosterGeometry(QQuick3DGeometry):
    """Vertical retro wall poster quad (44x58) mounted slightly proud of maze brick walls."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        hw, hh = 22.0, 29.0
        verts: list[
            tuple[float, float, float, float, float, float, float, float, float, float]
        ] = []
        indices: list[int] = []
        _append_quad(
            verts,
            indices,
            (-hw, -hh, 0.0),
            (hw, -hh, 0.0),
            (hw, hh, 0.0),
            (-hw, hh, 0.0),
            (0.0, 0.0, 1.0),
            (0.86, 0.86, 0.86, 0.86),
        )
        vbuf, ibuf, bmin, bmax = _pack_mesh_payload(verts, indices)
        self.clear()
        self.setVertexData(vbuf)
        self.setIndexData(ibuf)
        self.setBounds(bmin, bmax)
        _configure_maze_attributes(self)
        self.update()


class MazeBillboardQuadGeometry(QQuick3DGeometry):
    """Floor-anchored single vertical quad (32x22) for Y-axis cylindrical billboard sprite.

    Uses a single quad with Material.NoCulling (never two mirrored back-to-back quads)
    so the sprite renders cleanly once without overlapping mirrored silhouettes.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        hw, h = 16.0, 22.0
        verts: list[
            tuple[float, float, float, float, float, float, float, float, float, float]
        ] = []
        indices: list[int] = []
        _append_quad(
            verts,
            indices,
            (-hw, 0.0, 0.0),
            (hw, 0.0, 0.0),
            (hw, h, 0.0),
            (-hw, h, 0.0),
            (0.0, 0.0, 1.0),
        )
        vbuf, ibuf, bmin, bmax = _pack_mesh_payload(verts, indices)
        self.clear()
        self.setVertexData(vbuf)
        self.setIndexData(ibuf)
        self.setBounds(bmin, bmax)
        _configure_maze_attributes(self)
        self.update()


# =============================================================================
# Retro Flat-Shaded Polyhedron Geometries (Exit Trophy + Ceiling-Flip Egg)
# =============================================================================


class MazeGoalGeometry(QQuick3DGeometry):
    """Flat-shaded faceted icosahedron trophy marker placed at the maze exit."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        phi = (1.0 + math.sqrt(5.0)) * 0.5
        radius = 18.0
        raw_pts = [
            (-1.0, phi, 0.0),
            (1.0, phi, 0.0),
            (-1.0, -phi, 0.0),
            (1.0, -phi, 0.0),
            (0.0, -1.0, phi),
            (0.0, 1.0, phi),
            (0.0, -1.0, -phi),
            (0.0, 1.0, -phi),
            (phi, 0.0, -1.0),
            (phi, 0.0, 1.0),
            (-phi, 0.0, -1.0),
            (-phi, 0.0, 1.0),
        ]
        pts = [tuple(c * radius for c in _normalize(x, y, z)) for (x, y, z) in raw_pts]
        faces = (
            (0, 11, 5),
            (0, 5, 1),
            (0, 1, 7),
            (0, 7, 10),
            (0, 10, 11),
            (1, 5, 9),
            (5, 11, 4),
            (11, 10, 2),
            (10, 7, 6),
            (7, 1, 8),
            (3, 9, 4),
            (3, 4, 2),
            (3, 2, 6),
            (3, 6, 8),
            (3, 8, 9),
            (4, 9, 5),
            (2, 4, 11),
            (6, 2, 10),
            (8, 6, 7),
            (9, 8, 1),
        )

        verts: list[
            tuple[float, float, float, float, float, float, float, float, float, float]
        ] = []
        indices: list[int] = []
        for a, b, c in faces:
            pa, pb, pc = pts[a], pts[b], pts[c]
            ux, uy, uz = pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]
            vx, vy, vz = pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2]
            nx, ny, nz = _normalize(
                uy * vz - uz * vy,
                uz * vx - ux * vz,
                ux * vy - uy * vx,
            )
            base = len(verts)
            verts.append((*pa, nx, ny, nz, 0.5, 1.0, 1.0, 0.0))
            verts.append((*pb, nx, ny, nz, 0.0, 0.0, 1.0, 0.0))
            verts.append((*pc, nx, ny, nz, 1.0, 0.0, 1.0, 0.0))
            indices.extend((base, base + 1, base + 2))

        vbuf, ibuf, bmin, bmax = _pack_mesh_payload(verts, indices)
        self.clear()
        self.setVertexData(vbuf)
        self.setIndexData(ibuf)
        self.setBounds(bmin, bmax)
        _configure_maze_attributes(self)
        self.update()


class MazeFlipPolyGeometry(QQuick3DGeometry):
    """Flat-shaded classic Win95 octahedron polyhedron easter egg (triggers 180-deg flip)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        r = 14.5
        pts = (
            (0.0, r, 0.0),   # 0 top
            (0.0, -r, 0.0),  # 1 bottom
            (r, 0.0, 0.0),   # 2 +X
            (-r, 0.0, 0.0),  # 3 -X
            (0.0, 0.0, r),   # 4 +Z
            (0.0, 0.0, -r),  # 5 -Z
        )
        faces = (
            (0, 4, 2),
            (0, 2, 5),
            (0, 5, 3),
            (0, 3, 4),
            (1, 2, 4),
            (1, 5, 2),
            (1, 3, 5),
            (1, 4, 3),
        )
        verts: list[
            tuple[float, float, float, float, float, float, float, float, float, float]
        ] = []
        indices: list[int] = []
        for a, b, c in faces:
            pa, pb, pc = pts[a], pts[b], pts[c]
            ux, uy, uz = pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]
            vx, vy, vz = pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2]
            nx, ny, nz = _normalize(
                uy * vz - uz * vy,
                uz * vx - ux * vz,
                ux * vy - uy * vx,
            )
            base = len(verts)
            verts.append((*pa, nx, ny, nz, 0.5, 1.0, 1.0, 0.0))
            verts.append((*pb, nx, ny, nz, 0.0, 0.0, 1.0, 0.0))
            verts.append((*pc, nx, ny, nz, 1.0, 0.0, 1.0, 0.0))
            indices.extend((base, base + 1, base + 2))

        vbuf, ibuf, bmin, bmax = _pack_mesh_payload(verts, indices)
        self.clear()
        self.setVertexData(vbuf)
        self.setIndexData(ibuf)
        self.setBounds(bmin, bmax)
        _configure_maze_attributes(self)
        self.update()


class MazeHaloGeometry(QQuick3DGeometry):
    """Flat-shaded floating retro faceted crown ring orbiting the maze goal."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        r_outer = 27.5
        r_inner = 23.0
        half_h = 2.6
        segments = 12
        verts: list[
            tuple[float, float, float, float, float, float, float, float, float, float]
        ] = []
        indices: list[int] = []

        for i in range(segments):
            a0 = (i / segments) * math.tau
            a1 = ((i + 1) / segments) * math.tau
            c0, s0 = math.cos(a0), math.sin(a0)
            c1, s1 = math.cos(a1), math.sin(a1)

            p0 = (c0 * r_outer, -half_h, s0 * r_outer)
            p1 = (c1 * r_outer, -half_h, s1 * r_outer)
            p2 = (c1 * r_outer, half_h, s1 * r_outer)
            p3 = (c0 * r_outer, half_h, s0 * r_outer)
            n_out = _normalize(c0 + c1, 0.0, s0 + s1)
            _append_oriented_quad(verts, indices, p0, p1, p2, p3, n_out)

            q0 = (c1 * r_inner, -half_h, s1 * r_inner)
            q1 = (c0 * r_inner, -half_h, s0 * r_inner)
            q2 = (c0 * r_inner, half_h, s0 * r_inner)
            q3 = (c1 * r_inner, half_h, s1 * r_inner)
            n_in = (-n_out[0], 0.0, -n_out[2])
            _append_oriented_quad(verts, indices, q0, q1, q2, q3, n_in)

            _append_oriented_quad(
                verts,
                indices,
                (c0 * r_outer, half_h, s0 * r_outer),
                (c1 * r_outer, half_h, s1 * r_outer),
                (c1 * r_inner, half_h, s1 * r_inner),
                (c0 * r_inner, half_h, s0 * r_inner),
                (0.0, 1.0, 0.0),
            )
            _append_oriented_quad(
                verts,
                indices,
                (c0 * r_inner, -half_h, s0 * r_inner),
                (c1 * r_inner, -half_h, s1 * r_inner),
                (c1 * r_outer, -half_h, s1 * r_outer),
                (c0 * r_outer, -half_h, s0 * r_outer),
                (0.0, -1.0, 0.0),
            )

        vbuf, ibuf, bmin, bmax = _pack_mesh_payload(verts, indices)
        self.clear()
        self.setVertexData(vbuf)
        self.setIndexData(ibuf)
        self.setBounds(bmin, bmax)
        _configure_maze_attributes(self)
        self.update()


# =============================================================================
# Shared Authoritative World State & Multi-Monitor Off-Axis Frustum Solver
# =============================================================================


class MazeWorldState(QObject):
    """Per-screen isolated 3D Maze engine: own seed, meshes, AI cruise, flip eggs, theme & fade."""

    frameUpdated = Signal()
    mazeChanged = Signal()
    topologyChanged = Signal()
    renderSettingsChanged = Signal()

    def __init__(
        self, parent: QObject | None = None, *, screen_index: int = 0
    ) -> None:
        super().__init__(parent)
        self._screen_index = max(0, int(screen_index))
        seed = (
            secrets.randbits(64)
            ^ time.time_ns()
            ^ ((self._screen_index + 1) * 0x9E3779B97F4A7C15)
        )
        self._rng = random.Random(seed)
        self._elapsed = 0.0
        self._level = 0
        self._theme_index = 0
        self._pixel_divisor_idx = 0  # Default ÷4 (classic crisp Win95 VGA resolution)
        self._maze_revision = 0
        self._topology_revision = 0
        self._is_multi_monitor = False

        # Virtual desktop topology & calibrated optical center for seamless multi-screen stitching
        self._vx_min = 0.0
        self._vy_min = 0.0
        self._vw = 1920.0
        self._vh = 1080.0
        self._cx_virt = 960.0
        self._cy_virt = 540.0
        self._ref_h = 1080.0

        self._meshes: dict[str, tuple[QByteArray, QByteArray, QVector3D, QVector3D]] = {}
        self._grid: list[list[int]] = []
        self._actions: list[dict] = []
        self._action_idx = 0
        self._action_elapsed = 0.0
        self._state = _STATE_FADE_IN
        self._state_elapsed = 0.0

        # Ensure Evil Neuro easter egg textures exist & resolve Vedal sprite URL
        ensure_easter_egg_assets(force_download=False)
        vedal_path = get_easter_egg_path("vedal_turtle.png")
        self._vedal_texture_url = (
            QUrl.fromLocalFile(str(vedal_path.resolve())).toString()
            if vedal_path.is_file()
            else ""
        )
        self._posters: list[dict] = []
        self._vedal_active = False
        self._vedal_path: list[tuple[float, float]] = []
        self._vedal_seg_idx = 0
        self._vedal_seg_t = 0.0
        self._vedal_pos = QVector3D(0.0, -500.0, 0.0)
        self._vedal_yaw = 0.0
        self._vedal_roll = 0.0

        self._camera_pos = QVector3D(50.0, EYE_HEIGHT, 50.0)
        self._camera_yaw = 0.0
        self._camera_roll = 0.0
        self._upside_down = False
        self._roll_anim_active = False
        self._roll_start = 0.0
        self._roll_target = 0.0
        self._roll_elapsed = 0.0

        self._goal_base_pos = QVector3D(50.0, EYE_HEIGHT, 50.0)
        self._goal_pos = QVector3D(50.0, EYE_HEIGHT, 50.0)
        self._goal_rot = QVector3D(0.0, 0.0, 0.0)
        self._halo_rot = QVector3D(24.0, 0.0, 15.0)
        self._fade_opacity = 0.0

        # Up to 2 classic floating flip-polyhedron easter eggs per floor
        self._eggs: list[dict] = [self._make_empty_egg(), self._make_empty_egg()]

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_tick)

        self.regenerate_maze(initial_fade=False)

    @staticmethod
    def _make_empty_egg() -> dict:
        return {
            "active": False,
            "triggered": False,
            "dissolve": 0.0,
            "base_x": 0.0,
            "base_z": 0.0,
            "pos": QVector3D(0.0, -500.0, 0.0),
            "rot": QVector3D(0.0, 0.0, 0.0),
            "scale": 0.0,
            "phase": 0.0,
        }

    def get_layer_payload(
        self, layer: str
    ) -> tuple[QByteArray, QByteArray, QVector3D, QVector3D] | None:
        return self._meshes.get(layer)

    def configure_topology(
        self,
        screen_rects: list[tuple[float, float, float, float]],
        *,
        multi_monitor: bool,
    ) -> None:
        """Compute virtual desktop bounds & vertical-overlap optical center for seamless seams."""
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

            # Center the horizon inside the shared vertical overlap band when monitors differ
            # in height (e.g. 1707x1067 + 1536x864), while preserving exact 1:1 row alignment!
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
    def regenerate_maze(
        self, *, initial_fade: bool = True, reset_level: bool = False
    ) -> None:
        """Generate a new 15x15 maze floor, rotate to the next retro theme, and reset AI/roll."""
        if reset_level:
            self._level = 1
        else:
            self._level += 1
        self._theme_index = (self._level - 1) % len(MAZE_THEMES)
        grid = generate_recursive_backtracker_maze(MAZE_ROWS, MAZE_COLS, self._rng)
        self._grid = grid
        self._meshes = _build_merged_maze_meshes(grid)

        follow_left = (self._level % 2) == 1
        start_cell, start_dir, goal_cell, actions, egg_cells = (
            _plan_wall_follower_route(grid, self._rng, follow_left=follow_left)
        )

        self._actions = actions
        self._action_idx = 0
        self._action_elapsed = 0.0

        sx = (start_cell[1] + 0.5) * CELL_SIZE
        sz = (start_cell[0] + 0.5) * CELL_SIZE
        self._camera_pos = QVector3D(sx, EYE_HEIGHT, sz)
        self._camera_yaw = _DIR_YAW_DEG[start_dir]

        # Entering a new floor restores upright perspective
        self._upside_down = False
        self._camera_roll = 0.0
        self._roll_anim_active = False
        self._roll_start = 0.0
        self._roll_target = 0.0
        self._roll_elapsed = 0.0

        gx = (goal_cell[1] + 0.5) * CELL_SIZE
        gz = (goal_cell[0] + 0.5) * CELL_SIZE
        self._goal_base_pos = QVector3D(gx, EYE_HEIGHT, gz)
        self._goal_pos = QVector3D(gx, EYE_HEIGHT, gz)

        # Populate corridor floating flip-polyhedron easter eggs
        self._eggs = [self._make_empty_egg(), self._make_empty_egg()]
        for slot_idx, cell in enumerate(egg_cells[:2]):
            ex = (cell[1] + 0.5) * CELL_SIZE
            ez = (cell[0] + 0.5) * CELL_SIZE
            self._eggs[slot_idx] = {
                "active": True,
                "triggered": False,
                "dissolve": 0.0,
                "base_x": ex,
                "base_z": ez,
                "pos": QVector3D(ex, EYE_HEIGHT, ez),
                "rot": QVector3D(18.0 * slot_idx, 45.0 * slot_idx, 12.0),
                "scale": 1.0,
                "phase": slot_idx * 2.1,
            }

        # Populate 1-2 retro Evil Neuro wall posters along corridor / dead-end walls
        self._posters = self._pick_floor_posters(grid, start_cell, goal_cell, actions)

        # Low-probability patrolling Vedal green turtle along a corridor loop (~40% per floor)
        self._vedal_active = False
        self._vedal_path = []
        self._vedal_pos = QVector3D(0.0, -500.0, 0.0)
        self._vedal_yaw = 0.0
        self._vedal_roll = 0.0
        if self._vedal_texture_url and self._rng.random() < 0.42:
            patrol_seed = self._pick_vedal_seed_cell(start_cell, goal_cell, actions)
            if patrol_seed is not None:
                self._spawn_vedal_patrol(patrol_seed)

        if initial_fade:
            self._state = _STATE_FADE_IN
            self._state_elapsed = 0.0
            self._fade_opacity = 1.0
        else:
            self._state = _STATE_NAVIGATE
            self._state_elapsed = 0.0
            self._fade_opacity = 0.0

        self._maze_revision += 1
        self.mazeChanged.emit()
        self.frameUpdated.emit()

    @staticmethod
    def _make_poster_spec(cell: tuple[int, int], wall_dir: int) -> dict:
        r, c = cell
        cx = (c + 0.5) * CELL_SIZE
        cz = (r + 0.5) * CELL_SIZE
        eps = 1.4
        y = 53.0
        if wall_dir == DIR_NORTH:
            return {"x": cx, "y": y, "z": r * CELL_SIZE + eps, "ry": 0.0}
        if wall_dir == DIR_SOUTH:
            return {"x": cx, "y": y, "z": (r + 1) * CELL_SIZE - eps, "ry": 180.0}
        if wall_dir == DIR_WEST:
            return {"x": c * CELL_SIZE + eps, "y": y, "z": cz, "ry": 90.0}
        return {"x": (c + 1) * CELL_SIZE - eps, "y": y, "z": cz, "ry": -90.0}

    def _pick_floor_posters(
        self,
        grid: list[list[int]],
        start_cell: tuple[int, int],
        goal_cell: tuple[int, int],
        actions: list[dict],
    ) -> list[dict]:
        """Select 1-2 corridor or dead-end walls along the route to hang retro pixel posters."""
        route_cells: list[tuple[int, int]] = []
        seen: set[tuple[int, int]] = {start_cell, goal_cell}
        for act in actions:
            if act["kind"] == "move":
                er = max(0, min(MAZE_ROWS - 1, int(act["z1"] // CELL_SIZE)))
                ec = max(0, min(MAZE_COLS - 1, int(act["x1"] // CELL_SIZE)))
                if (er, ec) not in seen:
                    seen.add((er, ec))
                    route_cells.append((er, ec))

        candidates: list[tuple[tuple[int, int], int]] = []
        for cell in route_cells:
            r, c = cell
            walls = [d for d in range(4) if (grid[r][c] & _DIR_WALL_BIT[d])]
            if walls:
                candidates.append((cell, self._rng.choice(walls)))

        if not candidates:
            return []
        self._rng.shuffle(candidates)
        count = 2 if (len(candidates) >= 2 and self._rng.random() < 0.72) else 1
        return [
            self._make_poster_spec(cell, wdir) for cell, wdir in candidates[:count]
        ]

    def _pick_vedal_seed_cell(
        self,
        start_cell: tuple[int, int],
        goal_cell: tuple[int, int],
        actions: list[dict],
    ) -> tuple[int, int] | None:
        moves = [act for act in actions if act["kind"] == "move"]
        if len(moves) < 2:
            return None
        pick = moves[min(len(moves) - 1, self._rng.randint(1, min(6, len(moves) - 1)))]
        r = max(0, min(MAZE_ROWS - 1, int(pick["z1"] // CELL_SIZE)))
        c = max(0, min(MAZE_COLS - 1, int(pick["x1"] // CELL_SIZE)))
        if (r, c) in (start_cell, goal_cell):
            return None
        return (r, c)

    def _update_vedal_yaw(self) -> None:
        """Align single-quad Vedal billboard around the upright Y axis toward camera XZ."""
        if not self._vedal_active:
            return
        dx = self._camera_pos.x() - self._vedal_pos.x()
        dz = self._camera_pos.z() - self._vedal_pos.z()
        if dx * dx + dz * dz > 1e-4:
            self._vedal_yaw = math.degrees(math.atan2(dx, dz))

    def _spawn_vedal_patrol(
        self, start_cell: tuple[int, int], *, preferred_dir: int | None = None
    ) -> None:
        """Replace any existing Vedal turtle with a single fresh corridor patrol loop."""
        self._vedal_active = False
        self._vedal_path = []
        self._vedal_seg_idx = 0
        self._vedal_seg_t = 0.0
        self._vedal_pos = QVector3D(0.0, -500.0, 0.0)
        self._vedal_roll = 0.0
        if not self._grid or not self._vedal_texture_url:
            return
        walk: list[tuple[int, int]] = [start_cell]
        cur = start_cell
        prev: tuple[int, int] | None = None
        for step_i in range(10):
            r, c = cur
            open_dirs = [
                d for d in range(4) if not (self._grid[r][c] & _DIR_WALL_BIT[d])
            ]
            if not open_dirs:
                break
            if step_i == 0 and preferred_dir in open_dirs:
                chosen = preferred_dir
            else:
                non_back = [
                    d
                    for d in open_dirs
                    if (r + _DIR_DELTAS[d][0], c + _DIR_DELTAS[d][1]) != prev
                ]
                chosen = self._rng.choice(non_back if non_back else open_dirs)
            dr, dc = _DIR_DELTAS[chosen]
            nxt = (r + dr, c + dc)
            prev = cur
            cur = nxt
            walk.append(cur)

        # Ping-pong back so Vedal continuously patrols along corridors without teleporting
        if len(walk) >= 2:
            loop_cells = walk + list(reversed(walk[1:-1]))
        else:
            loop_cells = walk
        self._vedal_path = [
            ((c + 0.5) * CELL_SIZE, (r + 0.5) * CELL_SIZE) for (r, c) in loop_cells
        ]
        self._vedal_seg_idx = 0
        self._vedal_seg_t = 0.0
        self._vedal_active = bool(self._vedal_path)
        if self._vedal_active:
            vx, vz = self._vedal_path[0]
            self._vedal_pos = QVector3D(vx, 1.0, vz)
            self._update_vedal_yaw()

    def _advance_vedal(self, dt: float) -> None:
        if not self._vedal_active or not self._vedal_path:
            return
        if len(self._vedal_path) == 1:
            vx, vz = self._vedal_path[0]
            hop = abs(math.sin(self._elapsed * 7.0)) * 1.6
            self._vedal_pos = QVector3D(vx, 1.0 + hop, vz)
            self._vedal_roll = math.sin(self._elapsed * 7.0) * 4.5
            self._update_vedal_yaw()
            return

        speed = 46.0  # ~0.46 cells/sec leisurely turtle cruise
        n_pts = len(self._vedal_path)
        rem = dt * speed
        while rem > 0.0:
            p0 = self._vedal_path[self._vedal_seg_idx]
            p1 = self._vedal_path[(self._vedal_seg_idx + 1) % n_pts]
            seg_len = max(1.0, math.hypot(p1[0] - p0[0], p1[1] - p0[1]))
            left_dist = (1.0 - self._vedal_seg_t) * seg_len
            if rem < left_dist:
                self._vedal_seg_t += rem / seg_len
                rem = 0.0
            else:
                rem -= left_dist
                self._vedal_seg_idx = (self._vedal_seg_idx + 1) % n_pts
                self._vedal_seg_t = 0.0

        p0 = self._vedal_path[self._vedal_seg_idx]
        p1 = self._vedal_path[(self._vedal_seg_idx + 1) % n_pts]
        vx = p0[0] + (p1[0] - p0[0]) * self._vedal_seg_t
        vz = p0[1] + (p1[1] - p0[1]) * self._vedal_seg_t
        hop = abs(math.sin(self._elapsed * 7.2)) * 1.8
        self._vedal_pos = QVector3D(vx, 1.0 + hop, vz)
        self._vedal_roll = math.sin(self._elapsed * 7.2) * 5.0
        self._update_vedal_yaw()

    def _trigger_ceiling_flip(self) -> None:
        """Start a smooth 180-degree camera roll transition (walking on ceiling <-> floor)."""
        self._upside_down = not self._upside_down
        self._roll_start = self._camera_roll
        self._roll_target = 180.0 if self._upside_down else 360.0
        if self._roll_target < self._roll_start:
            self._roll_target += 360.0
        self._roll_elapsed = 0.0
        self._roll_anim_active = True

    # ---- F9 / F10 Debug Verification Actions ----

    @Slot()
    def triggerDebugEasterEgg(self) -> None:
        """F9: Spawn Vedal turtle ahead, mount a visible poster ahead, and trigger 180° flip."""
        if not self._grid:
            return
        cur_r = max(0, min(MAZE_ROWS - 1, int(self._camera_pos.z() // CELL_SIZE)))
        cur_c = max(0, min(MAZE_COLS - 1, int(self._camera_pos.x() // CELL_SIZE)))
        # Snap current camera yaw to nearest cardinal direction (0=N, 1=W, 2=S, 3=E)
        yaw_norm = self._camera_yaw % 360.0
        facing = min(
            range(4),
            key=lambda d: abs(((yaw_norm - (_DIR_YAW_DEG[d] % 360.0) + 180.0) % 360.0) - 180.0),
        )

        # Look 1-2 open cells straight ahead along the visible corridor
        front = (cur_r, cur_c)
        for _ in range(2):
            r, c = front
            if not (self._grid[r][c] & _DIR_WALL_BIT[facing]):
                dr, dc = _DIR_DELTAS[facing]
                front = (r + dr, c + dc)
            else:
                break

        # 1. Spawn patrolling Vedal turtle right ahead in view
        self._spawn_vedal_patrol(front, preferred_dir=facing)

        # 2. Hang an Evil Neuro poster on a visible wall ahead (front wall preferred, else side wall)
        fr, fc = front
        wall_order = (facing, (facing + 1) % 4, (facing - 1) % 4, (facing + 2) % 4)
        for wdir in wall_order:
            if self._grid[fr][fc] & _DIR_WALL_BIT[wdir]:
                poster = self._make_poster_spec(front, wdir)
                self._posters = [*self._posters[:2], poster]
                break

        # 3. Trigger smooth 180-deg ceiling walk flip
        self._trigger_ceiling_flip()
        self.mazeChanged.emit()
        self.frameUpdated.emit()

    @Slot()
    def triggerDebugNextFloor(self) -> None:
        """F10: Immediately descend to the next maze floor and rotate material theme."""
        self.regenerate_maze(initial_fade=False)

    @Slot(result=int)
    def cyclePixelDivisor(self) -> int:
        """F8: Cycle low-resolution offscreen divisor (÷4 -> ÷2 -> ÷8 -> ÷1)."""
        self._pixel_divisor_idx = (self._pixel_divisor_idx + 1) % len(
            _PIXEL_DIVISOR_STEPS
        )
        self.renderSettingsChanged.emit()
        return self._get_pixel_divisor()

    def set_pixel_divisor_index(self, idx: int) -> None:
        norm = int(idx) % len(_PIXEL_DIVISOR_STEPS)
        if norm == self._pixel_divisor_idx:
            return
        self._pixel_divisor_idx = norm
        self.renderSettingsChanged.emit()

    def _on_tick(self) -> None:
        self.step(0.033)

    @Slot(float)
    def step(self, dt: float) -> None:
        """Advance first-person maze cruiser, exit trophy, flip easter eggs, and level fades."""
        safe_dt = max(0.0, min(0.1, float(dt)))
        self._elapsed += safe_dt
        t = self._elapsed

        # Continuous retro polyhedron rotation + gentle hover bob
        spin_boost = 2.6 if self._state == _STATE_CELEBRATE else 1.0
        self._goal_pos = QVector3D(
            self._goal_base_pos.x(),
            self._goal_base_pos.y() + math.sin(t * 2.6) * 5.0,
            self._goal_base_pos.z(),
        )
        self._goal_rot = QVector3D(
            (self._goal_rot.x() + 44.0 * spin_boost * safe_dt) % 360.0,
            (self._goal_rot.y() + 68.0 * spin_boost * safe_dt) % 360.0,
            (self._goal_rot.z() + 26.0 * spin_boost * safe_dt) % 360.0,
        )
        self._halo_rot = QVector3D(
            24.0 + math.sin(t * 1.4) * 14.0,
            (self._halo_rot.y() - 96.0 * spin_boost * safe_dt) % 360.0,
            18.0 + math.cos(t * 1.1) * 12.0,
        )

        # Advance 180-degree camera roll animation when active
        if self._roll_anim_active:
            self._roll_elapsed += safe_dt
            u_roll = min(1.0, self._roll_elapsed / _ROLL_FLIP_DURATION)
            eased_roll = _smootherstep(u_roll)
            self._camera_roll = (
                self._roll_start + (self._roll_target - self._roll_start) * eased_roll
            ) % 360.0
            if u_roll >= 1.0:
                self._roll_anim_active = False
                self._camera_roll = 180.0 if self._upside_down else 0.0

        # Update corridor floating flip-polyhedron easter eggs & proximity trigger
        cam_x = self._camera_pos.x()
        cam_z = self._camera_pos.z()
        for egg in self._eggs:
            if not egg["active"]:
                continue
            egg["pos"] = QVector3D(
                egg["base_x"],
                EYE_HEIGHT + math.sin(t * 3.1 + egg["phase"]) * 4.5,
                egg["base_z"],
            )
            rot = egg["rot"]
            egg["rot"] = QVector3D(
                (rot.x() + 58.0 * safe_dt) % 360.0,
                (rot.y() + 92.0 * safe_dt) % 360.0,
                (rot.z() + 34.0 * safe_dt) % 360.0,
            )
            if not egg["triggered"]:
                if self._state == _STATE_NAVIGATE:
                    dist = math.hypot(cam_x - egg["base_x"], cam_z - egg["base_z"])
                    if dist <= _EGG_TRIGGER_DIST:
                        egg["triggered"] = True
                        egg["dissolve"] = 0.0
                        self._trigger_ceiling_flip()
            else:
                egg["dissolve"] += safe_dt / _EGG_DISSOLVE_DURATION
                if egg["dissolve"] >= 1.0:
                    egg["active"] = False
                    egg["scale"] = 0.0
                else:
                    egg["scale"] = max(0.0, 1.0 - _smootherstep(egg["dissolve"]))

        # Advance patrolling Vedal turtle sprite (after navigation updates camera XZ for exact yaw)
        if self._state == _STATE_FADE_IN:
            self._state_elapsed += safe_dt
            u = min(1.0, self._state_elapsed / _FADE_IN_DURATION)
            self._fade_opacity = 1.0 - _smootherstep(u)
            if u >= 1.0:
                self._fade_opacity = 0.0
                self._state = _STATE_NAVIGATE
                self._state_elapsed = 0.0
        elif self._state == _STATE_NAVIGATE:
            self._fade_opacity = 0.0
            self._advance_navigation(safe_dt)
        elif self._state == _STATE_CELEBRATE:
            self._state_elapsed += safe_dt
            if self._state_elapsed >= _CELEBRATE_DURATION:
                self._state = _STATE_FADE_OUT
                self._state_elapsed = 0.0
        elif self._state == _STATE_FADE_OUT:
            self._state_elapsed += safe_dt
            u = min(1.0, self._state_elapsed / _FADE_OUT_DURATION)
            self._fade_opacity = _smootherstep(u)
            if u >= 1.0:
                self.regenerate_maze(initial_fade=True)
                return

        self._advance_vedal(safe_dt)
        self.frameUpdated.emit()

    def _advance_navigation(self, dt: float) -> None:
        if not self._actions:
            self._state = _STATE_CELEBRATE
            self._state_elapsed = 0.0
            return

        remaining = dt
        while remaining > 0.0 and self._action_idx < len(self._actions):
            act = self._actions[self._action_idx]
            dur = float(act["duration"])
            left_in_act = max(0.0, dur - self._action_elapsed)
            if remaining < left_in_act:
                self._action_elapsed += remaining
                remaining = 0.0
            else:
                remaining -= left_in_act
                self._action_idx += 1
                self._action_elapsed = 0.0

        if self._action_idx >= len(self._actions):
            last = self._actions[-1]
            if last["kind"] == "move":
                self._camera_pos = QVector3D(last["x1"], EYE_HEIGHT, last["z1"])
                self._camera_yaw = float(last["yaw"]) % 360.0
            else:
                self._camera_pos = QVector3D(last["x"], EYE_HEIGHT, last["z"])
                self._camera_yaw = (
                    float(last["start_yaw"]) + float(last["delta_yaw"])
                ) % 360.0
            self._state = _STATE_CELEBRATE
            self._state_elapsed = 0.0
            return

        act = self._actions[self._action_idx]
        u = max(0.0, min(1.0, self._action_elapsed / max(1e-4, float(act["duration"]))))
        if act["kind"] == "turn":
            eased = _smootherstep(u)
            self._camera_pos = QVector3D(act["x"], EYE_HEIGHT, act["z"])
            self._camera_yaw = (
                float(act["start_yaw"]) + float(act["delta_yaw"]) * eased
            ) % 360.0
        else:
            p = _trapezoid_progress(u, float(act["ramp"]))
            x = act["x0"] + (act["x1"] - act["x0"]) * p
            z = act["z0"] + (act["z1"] - act["z0"]) * p
            self._camera_pos = QVector3D(x, EYE_HEIGHT, z)
            self._camera_yaw = float(act["yaw"]) % 360.0

    def _compute_frustum_params(
        self, sx: float, sy: float, sw: float, sh: float
    ) -> tuple[float, float, float, float, float, float]:
        """Compute exact calibrated (left, right, bottom, top, near, far) for a screen rect.

        Uses a single isotropic pixel-to-near-plane scale `k` across all screens and a shared
        virtual optical center `(cx_virt, cy_virt)` so adjacent displays stitch with zero
        horizontal or vertical discontinuity, even across mismatched monitor heights/aspects.
        """
        near = 4.0
        far = 2200.0
        safe_w = max(1.0, float(sw))
        safe_h = max(1.0, float(sh))

        if not self._is_multi_monitor:
            fov_y = 60.0
            half_h = near * math.tan(math.radians(fov_y * 0.5))
            half_w = half_h * (safe_w / safe_h)
            return (-half_w, half_w, -half_h, half_h, near, far)

        # Cap total panoramic horizontal FOV around 100 deg (half-angle 50 deg) while keeping
        # comfortable vertical corridor framing on multi-monitor desktops.
        max_half_tan_x = math.tan(math.radians(50.0))
        target_half_tan_y = math.tan(math.radians(22.0))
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
        """Return exact off-axis frustum bounds dict for native QtQuick3D FrustumCamera."""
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
        """Return off-axis QMatrix4x4 frustum matching frustumBoundsForScreen."""
        left, right, bottom, top, near, far = self._compute_frustum_params(
            sx, sy, sw, sh
        )
        mat = QMatrix4x4()
        mat.frustum(left, right, bottom, top, near, far)
        return mat

    # ---- Qt Properties ----

    def _cur_theme(self) -> dict:
        return MAZE_THEMES[self._theme_index % len(MAZE_THEMES)]

    def _get_screen_index(self) -> int:
        return self._screen_index

    def _get_elapsed(self) -> float:
        return self._elapsed

    def _get_level(self) -> int:
        return self._level

    def _get_theme_index(self) -> int:
        return self._theme_index

    def _get_theme_name(self) -> str:
        return str(self._cur_theme()["name"])

    def _get_fog_color(self) -> str:
        return str(self._cur_theme()["fogColor"])

    def _get_fog_color_vec(self) -> QVector3D:
        return _hex_to_vec3(str(self._cur_theme()["fogColor"]))

    def _get_ambient_light(self) -> float:
        return float(self._cur_theme()["ambientLight"])

    def _get_main_light(self) -> float:
        return float(self._cur_theme()["mainLight"])

    def _get_scene_main_light(self) -> float:
        return float(self._cur_theme()["sceneMainLight"])

    def _get_scene_ambient_color(self) -> str:
        return str(self._cur_theme()["sceneAmbientColor"])

    def _get_lantern_light(self) -> float:
        return float(self._cur_theme()["lanternLight"])

    def _get_fake_contrast(self) -> float:
        return float(self._cur_theme()["fakeContrast"])

    def _get_floor_shade(self) -> float:
        return float(self._cur_theme()["floorShade"])

    def _get_ceiling_shade(self) -> float:
        return float(self._cur_theme()["ceilingShade"])

    def _get_ao_strength(self) -> float:
        return float(self._cur_theme()["aoStrength"])

    def _get_depth_darken(self) -> float:
        return float(self._cur_theme()["depthDarken"])

    def _get_fog_strength(self) -> float:
        return float(self._cur_theme()["fogStrength"])

    def _get_fog_near(self) -> float:
        return float(self._cur_theme()["fogNear"])

    def _get_fog_far(self) -> float:
        return float(self._cur_theme()["fogFar"])

    def _get_env_fog_enabled(self) -> bool:
        return bool(self._cur_theme()["envFogEnabled"])

    def _get_env_fog_near(self) -> float:
        return float(self._cur_theme()["envFogNear"])

    def _get_env_fog_far(self) -> float:
        return float(self._cur_theme()["envFogFar"])

    def _get_env_fog_curve(self) -> float:
        return float(self._cur_theme()["envFogCurve"])

    def _get_dither_strength(self) -> float:
        return float(self._cur_theme()["ditherStrength"])

    def _get_quantize_levels(self) -> float:
        return float(self._cur_theme()["quantizeLevels"])

    def _get_scene_light_mix(self) -> float:
        return float(self._cur_theme()["sceneLightMix"])

    def _get_goal_glow_strength(self) -> float:
        return float(self._cur_theme()["goalGlowStrength"])

    def _get_pixel_divisor(self) -> int:
        return int(_PIXEL_DIVISOR_STEPS[self._pixel_divisor_idx])

    def _get_wall_roughness(self) -> float:
        return float(self._cur_theme()["wallRoughness"])

    def _get_floor_roughness(self) -> float:
        return float(self._cur_theme()["floorRoughness"])

    def _get_ceiling_roughness(self) -> float:
        return float(self._cur_theme()["ceilingRoughness"])

    def _get_wall_metalness(self) -> float:
        return float(self._cur_theme()["wallMetalness"])

    def _get_floor_metalness(self) -> float:
        return float(self._cur_theme()["floorMetalness"])

    def _get_ceiling_metalness(self) -> float:
        return float(self._cur_theme()["ceilingMetalness"])

    def _get_wall_specular(self) -> float:
        return float(self._cur_theme()["wallSpecular"])

    def _get_floor_specular(self) -> float:
        return float(self._cur_theme()["floorSpecular"])

    def _get_ceiling_specular(self) -> float:
        return float(self._cur_theme()["ceilingSpecular"])

    def _get_maze_revision(self) -> int:
        return self._maze_revision

    def _get_topology_revision(self) -> int:
        return self._topology_revision

    def _get_is_multi_monitor(self) -> bool:
        return self._is_multi_monitor

    def _get_camera_pos(self) -> QVector3D:
        return self._camera_pos

    def _get_camera_yaw(self) -> float:
        return self._camera_yaw

    def _get_camera_roll(self) -> float:
        return self._camera_roll

    def _get_is_upside_down(self) -> bool:
        return self._upside_down

    def _get_goal_pos(self) -> QVector3D:
        return self._goal_pos

    def _get_goal_rot(self) -> QVector3D:
        return self._goal_rot

    def _get_halo_rot(self) -> QVector3D:
        return self._halo_rot

    def _get_fade_opacity(self) -> float:
        return self._fade_opacity

    def _get_egg0_visible(self) -> bool:
        return bool(self._eggs[0]["active"])

    def _get_egg0_pos(self) -> QVector3D:
        return self._eggs[0]["pos"]

    def _get_egg0_rot(self) -> QVector3D:
        return self._eggs[0]["rot"]

    def _get_egg0_scale(self) -> float:
        return float(self._eggs[0]["scale"])

    def _get_egg1_visible(self) -> bool:
        return bool(self._eggs[1]["active"])

    def _get_egg1_pos(self) -> QVector3D:
        return self._eggs[1]["pos"]

    def _get_egg1_rot(self) -> QVector3D:
        return self._eggs[1]["rot"]

    def _get_egg1_scale(self) -> float:
        return float(self._eggs[1]["scale"])

    def _get_posters(self) -> list[dict]:
        return self._posters

    def _get_vedal_visible(self) -> bool:
        return self._vedal_active

    def _get_vedal_pos(self) -> QVector3D:
        return self._vedal_pos

    def _get_vedal_yaw(self) -> float:
        return self._vedal_yaw

    def _get_vedal_roll(self) -> float:
        return self._vedal_roll

    def _get_vedal_texture_url(self) -> str:
        return self._vedal_texture_url

    screenIndex = Property(int, _get_screen_index, constant=True)
    elapsed = Property(float, _get_elapsed, notify=frameUpdated)
    level = Property(int, _get_level, notify=mazeChanged)
    themeIndex = Property(int, _get_theme_index, notify=mazeChanged)
    themeName = Property(str, _get_theme_name, notify=mazeChanged)
    fogColor = Property(str, _get_fog_color, notify=mazeChanged)
    fogColorVec = Property(QVector3D, _get_fog_color_vec, notify=mazeChanged)
    ambientLight = Property(float, _get_ambient_light, notify=mazeChanged)
    mainLight = Property(float, _get_main_light, notify=mazeChanged)
    sceneMainLight = Property(float, _get_scene_main_light, notify=mazeChanged)
    sceneAmbientColor = Property(str, _get_scene_ambient_color, notify=mazeChanged)
    lanternLight = Property(float, _get_lantern_light, notify=mazeChanged)
    fakeContrast = Property(float, _get_fake_contrast, notify=mazeChanged)
    floorShade = Property(float, _get_floor_shade, notify=mazeChanged)
    ceilingShade = Property(float, _get_ceiling_shade, notify=mazeChanged)
    aoStrength = Property(float, _get_ao_strength, notify=mazeChanged)
    depthDarken = Property(float, _get_depth_darken, notify=mazeChanged)
    fogStrength = Property(float, _get_fog_strength, notify=mazeChanged)
    fogNear = Property(float, _get_fog_near, notify=mazeChanged)
    fogFar = Property(float, _get_fog_far, notify=mazeChanged)
    envFogEnabled = Property(bool, _get_env_fog_enabled, notify=mazeChanged)
    envFogNear = Property(float, _get_env_fog_near, notify=mazeChanged)
    envFogFar = Property(float, _get_env_fog_far, notify=mazeChanged)
    envFogCurve = Property(float, _get_env_fog_curve, notify=mazeChanged)
    ditherStrength = Property(float, _get_dither_strength, notify=mazeChanged)
    quantizeLevels = Property(float, _get_quantize_levels, notify=mazeChanged)
    sceneLightMix = Property(float, _get_scene_light_mix, notify=mazeChanged)
    goalGlowStrength = Property(float, _get_goal_glow_strength, notify=mazeChanged)
    pixelDivisor = Property(int, _get_pixel_divisor, notify=renderSettingsChanged)
    wallRoughness = Property(float, _get_wall_roughness, notify=mazeChanged)
    floorRoughness = Property(float, _get_floor_roughness, notify=mazeChanged)
    ceilingRoughness = Property(float, _get_ceiling_roughness, notify=mazeChanged)
    wallMetalness = Property(float, _get_wall_metalness, notify=mazeChanged)
    floorMetalness = Property(float, _get_floor_metalness, notify=mazeChanged)
    ceilingMetalness = Property(float, _get_ceiling_metalness, notify=mazeChanged)
    wallSpecular = Property(float, _get_wall_specular, notify=mazeChanged)
    floorSpecular = Property(float, _get_floor_specular, notify=mazeChanged)
    ceilingSpecular = Property(float, _get_ceiling_specular, notify=mazeChanged)
    mazeRevision = Property(int, _get_maze_revision, notify=mazeChanged)
    topologyRevision = Property(int, _get_topology_revision, notify=topologyChanged)
    isMultiMonitor = Property(bool, _get_is_multi_monitor, notify=topologyChanged)
    cameraPosition = Property(QVector3D, _get_camera_pos, notify=frameUpdated)
    cameraYaw = Property(float, _get_camera_yaw, notify=frameUpdated)
    cameraRoll = Property(float, _get_camera_roll, notify=frameUpdated)
    isUpsideDown = Property(bool, _get_is_upside_down, notify=frameUpdated)
    goalPosition = Property(QVector3D, _get_goal_pos, notify=frameUpdated)
    goalRotation = Property(QVector3D, _get_goal_rot, notify=frameUpdated)
    haloRotation = Property(QVector3D, _get_halo_rot, notify=frameUpdated)
    fadeOpacity = Property(float, _get_fade_opacity, notify=frameUpdated)
    egg0Visible = Property(bool, _get_egg0_visible, notify=frameUpdated)
    egg0Position = Property(QVector3D, _get_egg0_pos, notify=frameUpdated)
    egg0Rotation = Property(QVector3D, _get_egg0_rot, notify=frameUpdated)
    egg0Scale = Property(float, _get_egg0_scale, notify=frameUpdated)
    egg1Visible = Property(bool, _get_egg1_visible, notify=frameUpdated)
    egg1Position = Property(QVector3D, _get_egg1_pos, notify=frameUpdated)
    egg1Rotation = Property(QVector3D, _get_egg1_rot, notify=frameUpdated)
    egg1Scale = Property(float, _get_egg1_scale, notify=frameUpdated)
    posters = Property("QVariantList", _get_posters, notify=mazeChanged)
    vedalVisible = Property(bool, _get_vedal_visible, notify=frameUpdated)
    vedalPosition = Property(QVector3D, _get_vedal_pos, notify=frameUpdated)
    vedalYaw = Property(float, _get_vedal_yaw, notify=frameUpdated)
    vedalRoll = Property(float, _get_vedal_roll, notify=frameUpdated)
    vedalTextureUrl = Property(str, _get_vedal_texture_url, notify=mazeChanged)


class MazeLayerGeometry(QQuick3DGeometry):
    """Per-window QQuick3DGeometry syncing merged walls/floor/ceiling buffers from MazeWorldState."""

    worldChanged = Signal()
    layerChanged = Signal()
    revisionChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._world: MazeWorldState | None = None
        self._layer = "walls"
        self._revision = -1

    def _get_world(self) -> QObject | None:
        return self._world

    def _set_world(self, world: QObject | None) -> None:
        if world is self._world:
            return
        self._world = world if isinstance(world, MazeWorldState) else None
        self.worldChanged.emit()
        self._sync_from_world()

    def _get_layer(self) -> str:
        return self._layer

    def _set_layer(self, layer: str) -> None:
        norm = str(layer or "walls").strip().lower()
        if norm == self._layer:
            return
        self._layer = norm
        self.layerChanged.emit()
        self._sync_from_world()

    def _get_revision(self) -> int:
        return self._revision

    def _set_revision(self, revision: int) -> None:
        rev = int(revision)
        if rev == self._revision:
            return
        self._revision = rev
        self.revisionChanged.emit()
        self._sync_from_world()

    world = Property(QObject, _get_world, _set_world, notify=worldChanged)
    layer = Property(str, _get_layer, _set_layer, notify=layerChanged)
    revision = Property(int, _get_revision, _set_revision, notify=revisionChanged)

    def _sync_from_world(self) -> None:
        self.clear()
        if self._world is None:
            self.update()
            return
        payload = self._world.get_layer_payload(self._layer)
        if payload is None:
            self.update()
            return
        vbuf, ibuf, bmin, bmax = payload
        if vbuf.isEmpty() or ibuf.isEmpty():
            self.update()
            return
        self.setVertexData(vbuf)
        self.setIndexData(ibuf)
        self.setBounds(bmin, bmax)
        _configure_maze_attributes(self)
        self.update()


class MazeFleetManager(QObject):
    """Per-screen 3D Maze instance manager for independent multi-monitor racing.

    Each display index (0 = primary, 1+ = secondary) receives its own isolated
    MazeWorldState (independent RNG, maze grid, AI cruiser, flip state, floor/theme,
    per-theme lighting/fog/AO/Bayer parameters, fade timer, posters & Vedal turtle),
    while sharing read-only textures, shaders, and a single synchronized 33ms tick clock.
    """

    toastUpdated = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pixel_divisor_idx = 0
        self._instances: dict[int, MazeWorldState] = {
            0: MazeWorldState(parent=self, screen_index=0)
        }
        self._toast_text = ""
        self._toast_timer = 0.0
        self._toast_duration = 1.25
        self._toast_opacity = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_tick)

    @property
    def primary_world(self) -> MazeWorldState:
        return self.worldForScreen(0)

    def ensure_screens(self, count: int) -> None:
        """Ensure isolated MazeWorldState instances exist for screens 0..count-1."""
        target = max(1, int(count))
        for idx in range(target):
            if idx not in self._instances:
                inst = MazeWorldState(parent=self, screen_index=idx)
                inst.set_pixel_divisor_index(self._pixel_divisor_idx)
                self._instances[idx] = inst
        for idx in [k for k in self._instances if k >= target]:
            old = self._instances.pop(idx)
            old.set_running(False)
            old.deleteLater()

    @Slot(int, result=QObject)
    def worldForScreen(self, screen_index: int) -> MazeWorldState:
        idx = max(0, int(screen_index))
        inst = self._instances.get(idx)
        if inst is None:
            inst = MazeWorldState(parent=self, screen_index=idx)
            inst.set_pixel_divisor_index(self._pixel_divisor_idx)
            self._instances[idx] = inst
        return inst

    def active_instances(self) -> list[MazeWorldState]:
        return [self._instances[k] for k in sorted(self._instances)]

    def set_running(self, running: bool) -> None:
        # Stop any individual instance timers so the fleet runs on one fair clock
        for inst in self._instances.values():
            inst.set_running(False)
        if running:
            if not self._timer.isActive():
                self._timer.start()
        elif self._timer.isActive():
            self._timer.stop()

    def start_race(self, screen_count: int = 1) -> None:
        """Start all screens together on Floor 1 (Win95 Classic Brick) with distinct mazes."""
        self.ensure_screens(screen_count)
        self._toast_timer = 0.0
        self._toast_opacity = 0.0
        for inst in self.active_instances():
            inst.set_pixel_divisor_index(self._pixel_divisor_idx)
            inst.regenerate_maze(initial_fade=False, reset_level=True)
        self.toastUpdated.emit()

    def _show_toast(self, text: str, duration: float = 1.25) -> None:
        self._toast_text = text
        self._toast_duration = max(0.75, float(duration))
        self._toast_timer = self._toast_duration
        self._toast_opacity = 1.0
        self.toastUpdated.emit()

    @Slot(result=int)
    def cycle_pixel_divisor(self) -> int:
        """F8: Synchronously cycle low-res pixel divisor (÷4 / ÷2 / ÷8 / ÷1) across all screens."""
        self._pixel_divisor_idx = (self._pixel_divisor_idx + 1) % len(
            _PIXEL_DIVISOR_STEPS
        )
        for inst in self._instances.values():
            inst.set_pixel_divisor_index(self._pixel_divisor_idx)
        div = int(_PIXEL_DIVISOR_STEPS[self._pixel_divisor_idx])
        self._show_toast(f"3D Maze · 像素档位 ÷{div}")
        return div

    @Slot()
    def trigger_debug_easter_egg_all(self) -> None:
        """F9: Trigger fresh Vedal turtle + wall poster + 180° flip independently on every screen."""
        for inst in self.active_instances():
            inst.triggerDebugEasterEgg()

    @Slot()
    def advance_all_floors(self) -> list[tuple[int, int, str]]:
        """F10: Advance every screen to its own next floor & theme."""
        summary: list[tuple[int, int, str]] = []
        for inst in self.active_instances():
            inst.triggerDebugNextFloor()
            summary.append((inst.screenIndex, inst.level, inst.themeName))
        return summary

    @Slot()
    def advance_secondary_floors(self) -> list[tuple[int, int, str]]:
        """Shift+F10: Advance ONLY secondary screens (index >= 1) to test theme/lighting isolation."""
        summary: list[tuple[int, int, str]] = []
        for inst in self.active_instances():
            if inst.screenIndex >= 1:
                inst.triggerDebugNextFloor()
                summary.append((inst.screenIndex, inst.level, inst.themeName))
        if summary:
            _, lvl, name = summary[0]
            self._show_toast(f"副屏切换 · 第 {lvl} 层 {name}")
        return summary

    def step_all(self, dt: float) -> None:
        """Advance every active screen instance by identical dt for a fair race."""
        safe_dt = max(0.0, min(0.1, float(dt)))
        for inst in list(self._instances.values()):
            inst.step(safe_dt)
        if self._toast_timer > 0.0:
            self._toast_timer = max(0.0, self._toast_timer - safe_dt)
            elapsed_t = self._toast_duration - self._toast_timer
            if elapsed_t < 0.08:
                self._toast_opacity = elapsed_t / 0.08
            elif self._toast_timer < 0.28:
                self._toast_opacity = self._toast_timer / 0.28
            else:
                self._toast_opacity = 1.0
            self.toastUpdated.emit()
        elif self._toast_opacity > 0.0:
            self._toast_opacity = 0.0
            self.toastUpdated.emit()

    def _on_tick(self) -> None:
        self.step_all(0.033)

    def _get_toast_text(self) -> str:
        return self._toast_text

    def _get_toast_opacity(self) -> float:
        return self._toast_opacity

    toastText = Property(str, _get_toast_text, notify=toastUpdated)
    toastOpacity = Property(float, _get_toast_opacity, notify=toastUpdated)


def register_maze_quick3d_types() -> None:
    """Register 3D Maze geometries, themed retro textures, world state, and fleet manager to QML."""
    qmlRegisterType(MazeLayerGeometry, "AquaLumbar3D", 1, 0, "MazeLayerGeometry")
    qmlRegisterType(MazeGoalGeometry, "AquaLumbar3D", 1, 0, "MazeGoalGeometry")
    qmlRegisterType(MazeFlipPolyGeometry, "AquaLumbar3D", 1, 0, "MazeFlipPolyGeometry")
    qmlRegisterType(MazeHaloGeometry, "AquaLumbar3D", 1, 0, "MazeHaloGeometry")
    qmlRegisterType(MazePosterGeometry, "AquaLumbar3D", 1, 0, "MazePosterGeometry")
    qmlRegisterType(
        MazeBillboardQuadGeometry, "AquaLumbar3D", 1, 0, "MazeBillboardQuadGeometry"
    )
    qmlRegisterType(MazePosterTextureData, "AquaLumbar3D", 1, 0, "MazePosterTextureData")
    qmlRegisterType(MazeThemeTextureData, "AquaLumbar3D", 1, 0, "MazeThemeTextureData")
    qmlRegisterType(MazeBrickTextureData, "AquaLumbar3D", 1, 0, "MazeBrickTextureData")
    qmlRegisterType(MazeFloorTextureData, "AquaLumbar3D", 1, 0, "MazeFloorTextureData")
    qmlRegisterType(
        MazeCeilingTextureData, "AquaLumbar3D", 1, 0, "MazeCeilingTextureData"
    )
    qmlRegisterType(MazeWorldState, "AquaLumbar3D", 1, 0, "MazeWorldState")
    qmlRegisterType(MazeFleetManager, "AquaLumbar3D", 1, 0, "MazeFleetManager")
