"""Procedural classic Windows 95/98/XP 3D Maze backend for Qt Quick 3D.

Provides:
- Recursive-backtracker solvable 15x15 maze generation
- Merged lightweight QQuick3DGeometry buffers for walls, floor, and ceiling (3 draw calls total)
- Procedural 64x64 retro pixel-grain textures (red brick, wood planks, acoustic ceiling)
- Faceted retro glowing polyhedron goal marker geometry
- Smooth first-person auto-navigation AI (trapezoidal glide + smooth 90°/180° turns + fade loop)
- Shared multi-monitor off-axis frustum projection for seamless panoramic dual-screen stitching
"""

from __future__ import annotations

import math
import random
import struct

from PySide6.QtCore import (
    Property,
    QByteArray,
    QObject,
    QSize,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import QMatrix4x4, QVector3D
from PySide6.QtQml import qmlRegisterType
from PySide6.QtQuick3D import QQuick3DGeometry, QQuick3DTextureData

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
# Default QtQuick3D camera looks down -Z (North = yaw 0 deg).
# Rotating +90 deg around +Y maps (0, 0, -1) -> (-1, 0, 0) (West).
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

_FADE_IN_DURATION = 0.80
_CELEBRATE_DURATION = 1.45
_FADE_OUT_DURATION = 0.85
_TURN_90_DURATION = 0.42
_TURN_180_DURATION = 0.74
_MOVE_CRUISE_CELLS_PER_SEC = 1.85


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
    """Attach standard interleaved (pos3, norm3, uv2) float32 + uint32 index layout."""
    geom.setStride(32)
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


def _pack_mesh_payload(
    verts: list[tuple[float, float, float, float, float, float, float, float]],
    indices: list[int],
) -> tuple[QByteArray, QByteArray, QVector3D, QVector3D]:
    """Pack interleaved float32 vertices + uint32 indices and AABB bounds."""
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

    vbuf = bytearray(len(verts) * 32)
    pack_v = struct.Struct("<8f").pack_into
    for i, v in enumerate(verts):
        pack_v(vbuf, i * 32, *v)

    ibuf = struct.pack(f"<{len(indices)}I", *indices)
    return (
        QByteArray(bytes(vbuf)),
        QByteArray(ibuf),
        QVector3D(min_x, min_y, min_z),
        QVector3D(max_x, max_y, max_z),
    )


def _append_quad(
    verts: list[tuple[float, float, float, float, float, float, float, float]],
    indices: list[int],
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    p2: tuple[float, float, float],
    p3: tuple[float, float, float],
    normal: tuple[float, float, float],
) -> None:
    """Append a single-sided CCW quad with standard 0..1 UVs."""
    nx, ny, nz = normal
    base = len(verts)
    verts.append((*p0, nx, ny, nz, 0.0, 0.0))
    verts.append((*p1, nx, ny, nz, 1.0, 0.0))
    verts.append((*p2, nx, ny, nz, 1.0, 1.0))
    verts.append((*p3, nx, ny, nz, 0.0, 1.0))
    indices.extend((base, base + 1, base + 2, base, base + 2, base + 3))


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


def _build_merged_maze_meshes(
    grid: list[list[int]],
) -> dict[str, tuple[QByteArray, QByteArray, QVector3D, QVector3D]]:
    """Merge all walls, floor tiles, and ceiling tiles into 3 lightweight GPU buffers."""
    rows = len(grid)
    cols = len(grid[0]) if rows else 0

    wall_verts: list[tuple[float, float, float, float, float, float, float, float]] = []
    wall_indices: list[int] = []
    floor_verts: list[tuple[float, float, float, float, float, float, float, float]] = []
    floor_indices: list[int] = []
    ceil_verts: list[tuple[float, float, float, float, float, float, float, float]] = []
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

            # Floor quad (+Y normal)
            _append_quad(
                floor_verts,
                floor_indices,
                (x0, 0.0, z1),
                (x1, 0.0, z1),
                (x1, 0.0, z0),
                (x0, 0.0, z0),
                (0.0, 1.0, 0.0),
            )
            # Ceiling quad (-Y normal)
            _append_quad(
                ceil_verts,
                ceil_indices,
                (x0, h, z0),
                (x1, h, z0),
                (x1, h, z1),
                (x0, h, z1),
                (0.0, -1.0, 0.0),
            )

            # Inward-facing wall quads with exact CCW winding so back-face culling eliminates Z-fighting
            if mask & WALL_N:
                _append_quad(
                    wall_verts,
                    wall_indices,
                    (x0, 0.0, z0),
                    (x1, 0.0, z0),
                    (x1, h, z0),
                    (x0, h, z0),
                    (0.0, 0.0, 1.0),
                )
            if mask & WALL_S:
                _append_quad(
                    wall_verts,
                    wall_indices,
                    (x1, 0.0, z1),
                    (x0, 0.0, z1),
                    (x0, h, z1),
                    (x1, h, z1),
                    (0.0, 0.0, -1.0),
                )
            if mask & WALL_W:
                _append_quad(
                    wall_verts,
                    wall_indices,
                    (x0, 0.0, z1),
                    (x0, 0.0, z0),
                    (x0, h, z0),
                    (x0, h, z1),
                    (1.0, 0.0, 0.0),
                )
            if mask & WALL_E:
                _append_quad(
                    wall_verts,
                    wall_indices,
                    (x1, 0.0, z0),
                    (x1, 0.0, z1),
                    (x1, h, z1),
                    (x1, h, z0),
                    (-1.0, 0.0, 0.0),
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
) -> tuple[tuple[int, int], int, tuple[int, int], list[dict]]:
    """Plan an authentic classic 3D Maze wall-following route ending at a dramatic dead-end trophy."""
    rows = len(grid)
    cols = len(grid[0])

    # Prefer starting in a dead-end or corner corridor so the first view is framed cleanly
    dead_ends: list[tuple[int, int]] = []
    for r in range(rows):
        for c in range(cols):
            open_dirs = [d for d in range(4) if not (grid[r][c] & _DIR_WALL_BIT[d])]
            if len(open_dirs) == 1:
                dead_ends.append((r, c))

    if dead_ends:
        start = rng.choice(dead_ends)
    else:
        start = (0, 0)

    open_from_start = [
        d for d in range(4) if not (grid[start[0]][start[1]] & _DIR_WALL_BIT[d])
    ]
    start_dir = rng.choice(open_from_start) if open_from_start else DIR_NORTH

    # Simulate classic left-hand / right-hand wall follower (naturally includes 90° & 180° turns)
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

    # Pick a dead-end goal reached around step 36..70 (~35-55s per maze level)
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

    # Convert step sequence into coalesced straight move runs + smooth 90°/180° turns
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

        # Coalesce consecutive straight cells along the same direction into one smooth glide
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

        # On the final run into the goal cell, stop 0.64 cells before the polyhedron so it frames cleanly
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

    return start, start_dir, goal_cell, actions


class MazeBrickTextureData(QQuick3DTextureData):
    """Procedural 64x64 retro pixel-grain red brick wall texture (Win95 3D Maze style)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        size = 64
        buf = bytearray(size * size * 4)
        rng = random.Random(19950824)

        brick_h = 8
        brick_w = 16
        rows = size // brick_h
        cols = size // brick_w

        # Deterministic per-brick terracotta/crimson palette variation
        brick_tones: list[list[tuple[float, float, float]]] = []
        for br in range(rows):
            row_tones: list[tuple[float, float, float]] = []
            for _bc in range(cols):
                base_r = rng.uniform(146.0, 186.0)
                base_g = rng.uniform(46.0, 68.0)
                base_b = rng.uniform(32.0, 48.0)
                row_tones.append((base_r, base_g, base_b))
            brick_tones.append(row_tones)

        idx = 0
        for py in range(size):
            row = py // brick_h
            ly = py % brick_h
            stagger = (brick_w // 2) if (row % 2 == 1) else 0
            for px in range(size):
                sx = (px + stagger) % size
                col = sx // brick_w
                lx = sx % brick_w

                grain = rng.uniform(-13.0, 13.0)
                speckle = rng.uniform(-22.0, 14.0) if rng.random() < 0.14 else 0.0

                if ly == 0 or lx == 0:
                    # Recessed warm-gray mortar seam
                    m = 120.0 + grain * 0.75 + speckle * 0.4
                    r_c = m + 4.0
                    g_c = m - 2.0
                    b_c = m - 10.0
                else:
                    br_r, br_g, br_b = brick_tones[row][col]
                    shade = 1.0
                    if ly == brick_h - 1 or lx == 1:
                        # Classic crisp pixel-art top/left bevel highlight
                        shade = 1.13
                    elif ly == 1 or lx == brick_w - 1:
                        # Subtle bottom/right edge shadow
                        shade = 0.84
                    r_c = br_r * shade + grain + speckle
                    g_c = br_g * shade + grain * 0.65 + speckle * 0.5
                    b_c = br_b * shade + grain * 0.55 + speckle * 0.4

                buf[idx] = _clamp_u8(r_c)
                buf[idx + 1] = _clamp_u8(g_c)
                buf[idx + 2] = _clamp_u8(b_c)
                buf[idx + 3] = 255
                idx += 4

        self.setSize(QSize(size, size))
        self.setFormat(QQuick3DTextureData.Format.RGBA8)
        self.setHasTransparency(False)
        self.setTextureData(QByteArray(bytes(buf)))


class MazeFloorTextureData(QQuick3DTextureData):
    """Procedural 64x64 retro pixel-grain warm oak wood plank floor texture."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        size = 64
        buf = bytearray(size * size * 4)
        rng = random.Random(19980625)

        plank_h = 16
        planks = size // plank_h
        plank_base = [
            (
                rng.uniform(132.0, 158.0),
                rng.uniform(92.0, 114.0),
                rng.uniform(54.0, 70.0),
            )
            for _ in range(planks)
        ]
        joint_x = [8, 38, 22, 52]

        idx = 0
        for py in range(size):
            plank = py // plank_h
            ly = py % plank_h
            pr, pg, pb = plank_base[plank]
            jx = joint_x[plank % len(joint_x)]
            for px in range(size):
                grain_wave = (
                    math.sin((py + plank * 3.7) * 0.82 + math.sin(px * 0.14) * 1.4) * 9.5
                    + math.cos((py * 1.75) + px * 0.07) * 4.5
                )
                pixel_noise = rng.uniform(-9.0, 9.0)

                if ly == 0 or px == jx:
                    # Dark plank seam groove
                    r_c = 54.0 + pixel_noise * 0.5
                    g_c = 36.0 + pixel_noise * 0.4
                    b_c = 22.0 + pixel_noise * 0.3
                elif (
                    ly in (3, plank_h - 3)
                    and abs((px - jx) % size) in (2, size - 2)
                ):
                    # Tiny retro brass/iron plank nail dot
                    r_c = 66.0
                    g_c = 48.0
                    b_c = 34.0
                else:
                    bevel = 1.07 if ly == 1 else (0.91 if ly == plank_h - 1 else 1.0)
                    r_c = pr * bevel + grain_wave + pixel_noise
                    g_c = pg * bevel + grain_wave * 0.78 + pixel_noise * 0.8
                    b_c = pb * bevel + grain_wave * 0.52 + pixel_noise * 0.6

                buf[idx] = _clamp_u8(r_c)
                buf[idx + 1] = _clamp_u8(g_c)
                buf[idx + 2] = _clamp_u8(b_c)
                buf[idx + 3] = 255
                idx += 4

        self.setSize(QSize(size, size))
        self.setFormat(QQuick3DTextureData.Format.RGBA8)
        self.setHasTransparency(False)
        self.setTextureData(QByteArray(bytes(buf)))


class MazeCeilingTextureData(QQuick3DTextureData):
    """Procedural 64x64 retro pixel-grain gray-white acoustic tile ceiling texture."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        size = 64
        buf = bytearray(size * size * 4)
        rng = random.Random(20011025)

        tile = 32
        idx = 0
        for py in range(size):
            ty = py % tile
            for px in range(size):
                tx = px % tile
                grain = rng.uniform(-10.0, 10.0)
                pinhole = -28.0 if rng.random() < 0.085 else 0.0

                if tx == 0 or ty == 0:
                    # Recessed T-bar ceiling grid line
                    base = 136.0 + grain * 0.5
                elif tx == 1 or ty == 1:
                    # Subtle grid highlight bevel
                    base = 212.0 + grain * 0.5
                elif tx == tile - 1 or ty == tile - 1:
                    base = 168.0 + grain * 0.5
                else:
                    base = 194.0 + grain + pinhole

                buf[idx] = _clamp_u8(base + 2.0)
                buf[idx + 1] = _clamp_u8(base + 1.0)
                buf[idx + 2] = _clamp_u8(base - 3.0)
                buf[idx + 3] = 255
                idx += 4

        self.setSize(QSize(size, size))
        self.setFormat(QQuick3DTextureData.Format.RGBA8)
        self.setHasTransparency(False)
        self.setTextureData(QByteArray(bytes(buf)))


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
        pts = [
            tuple(c * radius for c in _normalize(x, y, z)) for (x, y, z) in raw_pts
        ]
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

        verts: list[tuple[float, float, float, float, float, float, float, float]] = []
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
            verts.append((*pa, nx, ny, nz, 0.5, 1.0))
            verts.append((*pb, nx, ny, nz, 0.0, 0.0))
            verts.append((*pc, nx, ny, nz, 1.0, 0.0))
            indices.extend((base, base + 1, base + 2))

        vbuf, ibuf, bmin, bmax = _pack_mesh_payload(verts, indices)
        self.clear()
        self.setVertexData(vbuf)
        self.setIndexData(ibuf)
        self.setBounds(bmin, bmax)
        _configure_maze_attributes(self)
        self.update()


def _append_oriented_quad(
    verts: list[tuple[float, float, float, float, float, float, float, float]],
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
        verts: list[tuple[float, float, float, float, float, float, float, float]] = []
        indices: list[int] = []

        for i in range(segments):
            a0 = (i / segments) * math.tau
            a1 = ((i + 1) / segments) * math.tau
            c0, s0 = math.cos(a0), math.sin(a0)
            c1, s1 = math.cos(a1), math.sin(a1)

            # Outer face
            p0 = (c0 * r_outer, -half_h, s0 * r_outer)
            p1 = (c1 * r_outer, -half_h, s1 * r_outer)
            p2 = (c1 * r_outer, half_h, s1 * r_outer)
            p3 = (c0 * r_outer, half_h, s0 * r_outer)
            n_out = _normalize(c0 + c1, 0.0, s0 + s1)
            _append_oriented_quad(verts, indices, p0, p1, p2, p3, n_out)

            # Inner face
            q0 = (c1 * r_inner, -half_h, s1 * r_inner)
            q1 = (c0 * r_inner, -half_h, s0 * r_inner)
            q2 = (c0 * r_inner, half_h, s0 * r_inner)
            q3 = (c1 * r_inner, half_h, s1 * r_inner)
            n_in = (-n_out[0], 0.0, -n_out[2])
            _append_oriented_quad(verts, indices, q0, q1, q2, q3, n_in)

            # Top cap
            _append_oriented_quad(
                verts,
                indices,
                (c0 * r_outer, half_h, s0 * r_outer),
                (c1 * r_outer, half_h, s1 * r_outer),
                (c1 * r_inner, half_h, s1 * r_inner),
                (c0 * r_inner, half_h, s0 * r_inner),
                (0.0, 1.0, 0.0),
            )
            # Bottom cap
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


class MazeWorldState(QObject):
    """Shared authoritative 3D Maze world state, merged geometry payloads, AI cruise & frustum."""

    frameUpdated = Signal()
    mazeChanged = Signal()
    topologyChanged = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._rng = random.Random()
        self._elapsed = 0.0
        self._level = 0
        self._maze_revision = 0
        self._topology_revision = 0
        self._is_multi_monitor = False

        self._vx_min = 0.0
        self._vy_min = 0.0
        self._vw = 1920.0
        self._vh = 1080.0
        self._ref_h = 1080.0

        self._meshes: dict[str, tuple[QByteArray, QByteArray, QVector3D, QVector3D]] = {}
        self._actions: list[dict] = []
        self._action_idx = 0
        self._action_elapsed = 0.0
        self._state = _STATE_FADE_IN
        self._state_elapsed = 0.0

        self._camera_pos = QVector3D(50.0, EYE_HEIGHT, 50.0)
        self._camera_yaw = 0.0
        self._goal_base_pos = QVector3D(50.0, EYE_HEIGHT, 50.0)
        self._goal_pos = QVector3D(50.0, EYE_HEIGHT, 50.0)
        self._goal_rot = QVector3D(0.0, 0.0, 0.0)
        self._halo_rot = QVector3D(24.0, 0.0, 15.0)
        self._fade_opacity = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_tick)

        self.regenerate_maze(initial_fade=False)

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
        """Compute virtual desktop bounding box for seamless dual/multi-screen frustums."""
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
            self._ref_h = max(r[3] for r in valid)
            self._is_multi_monitor = True
        else:
            if valid:
                self._vx_min, self._vy_min, self._vw, self._vh = valid[0]
                self._ref_h = self._vh
            else:
                self._vx_min, self._vy_min, self._vw, self._vh = (
                    0.0,
                    0.0,
                    1920.0,
                    1080.0,
                )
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
    def regenerate_maze(self, *, initial_fade: bool = True) -> None:
        """Generate a new 15x15 solvable maze, rebuild merged meshes, and reset AI."""
        self._level += 1
        grid = generate_recursive_backtracker_maze(MAZE_ROWS, MAZE_COLS, self._rng)
        self._meshes = _build_merged_maze_meshes(grid)

        follow_left = (self._level % 2) == 1
        start_cell, start_dir, goal_cell, actions = _plan_wall_follower_route(
            grid, self._rng, follow_left=follow_left
        )

        self._actions = actions
        self._action_idx = 0
        self._action_elapsed = 0.0

        sx = (start_cell[1] + 0.5) * CELL_SIZE
        sz = (start_cell[0] + 0.5) * CELL_SIZE
        self._camera_pos = QVector3D(sx, EYE_HEIGHT, sz)
        self._camera_yaw = _DIR_YAW_DEG[start_dir]

        gx = (goal_cell[1] + 0.5) * CELL_SIZE
        gz = (goal_cell[0] + 0.5) * CELL_SIZE
        self._goal_base_pos = QVector3D(gx, EYE_HEIGHT, gz)
        self._goal_pos = QVector3D(gx, EYE_HEIGHT, gz)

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

    def _on_tick(self) -> None:
        self.step(0.033)

    @Slot(float)
    def step(self, dt: float) -> None:
        """Advance first-person maze cruiser, rotating goal polyhedron, and level fades."""
        safe_dt = max(0.0, min(0.1, float(dt)))
        self._elapsed += safe_dt

        # Continuous retro polyhedron rotation + gentle hover bob
        spin_boost = 2.6 if self._state == _STATE_CELEBRATE else 1.0
        t = self._elapsed
        self._goal_pos = QVector3D(
            self._goal_base_pos.x(),
            self._goal_base_pos.y() + math.sin(t * 2.6) * 5.2,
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

    @Slot(float, float, float, float, result=QMatrix4x4)
    def frustumForScreen(
        self, sx: float, sy: float, sw: float, sh: float
    ) -> QMatrix4x4:
        """Compute exact asymmetric off-axis projection matrix for seamless multi-screen views."""
        near = 4.0
        far = 2600.0
        fov_y = 48.0 if self._is_multi_monitor else 62.0
        base_half_h = near * math.tan(math.radians(fov_y * 0.5))

        mat = QMatrix4x4()
        safe_w = max(1.0, float(sw))
        safe_h = max(1.0, float(sh))

        if not self._is_multi_monitor:
            half_w = base_half_h * (safe_w / safe_h)
            mat.frustum(-half_w, half_w, -base_half_h, base_half_h, near, far)
            return mat

        full_half_h = base_half_h * (self._vh / max(1.0, self._ref_h))
        full_half_w = full_half_h * (self._vw / max(1.0, self._vh))

        u0 = (float(sx) - self._vx_min) / max(1.0, self._vw)
        u1 = (float(sx) + safe_w - self._vx_min) / max(1.0, self._vw)
        t0 = (float(sy) - self._vy_min) / max(1.0, self._vh)
        t1 = (float(sy) + safe_h - self._vy_min) / max(1.0, self._vh)

        left = -full_half_w + u0 * (2.0 * full_half_w)
        right = -full_half_w + u1 * (2.0 * full_half_w)
        top = full_half_h - t0 * (2.0 * full_half_h)
        bottom = full_half_h - t1 * (2.0 * full_half_h)

        mat.frustum(left, right, bottom, top, near, far)
        return mat

    def _get_elapsed(self) -> float:
        return self._elapsed

    def _get_level(self) -> int:
        return self._level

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

    def _get_goal_pos(self) -> QVector3D:
        return self._goal_pos

    def _get_goal_rot(self) -> QVector3D:
        return self._goal_rot

    def _get_halo_rot(self) -> QVector3D:
        return self._halo_rot

    def _get_fade_opacity(self) -> float:
        return self._fade_opacity

    elapsed = Property(float, _get_elapsed, notify=frameUpdated)
    level = Property(int, _get_level, notify=mazeChanged)
    mazeRevision = Property(int, _get_maze_revision, notify=mazeChanged)
    topologyRevision = Property(int, _get_topology_revision, notify=topologyChanged)
    isMultiMonitor = Property(bool, _get_is_multi_monitor, notify=topologyChanged)
    cameraPosition = Property(QVector3D, _get_camera_pos, notify=frameUpdated)
    cameraYaw = Property(float, _get_camera_yaw, notify=frameUpdated)
    goalPosition = Property(QVector3D, _get_goal_pos, notify=frameUpdated)
    goalRotation = Property(QVector3D, _get_goal_rot, notify=frameUpdated)
    haloRotation = Property(QVector3D, _get_halo_rot, notify=frameUpdated)
    fadeOpacity = Property(float, _get_fade_opacity, notify=frameUpdated)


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


def register_maze_quick3d_types() -> None:
    """Register 3D Maze geometries, retro textures, and shared world state to QML."""
    qmlRegisterType(MazeLayerGeometry, "AquaLumbar3D", 1, 0, "MazeLayerGeometry")
    qmlRegisterType(MazeGoalGeometry, "AquaLumbar3D", 1, 0, "MazeGoalGeometry")
    qmlRegisterType(MazeHaloGeometry, "AquaLumbar3D", 1, 0, "MazeHaloGeometry")
    qmlRegisterType(MazeBrickTextureData, "AquaLumbar3D", 1, 0, "MazeBrickTextureData")
    qmlRegisterType(MazeFloorTextureData, "AquaLumbar3D", 1, 0, "MazeFloorTextureData")
    qmlRegisterType(
        MazeCeilingTextureData, "AquaLumbar3D", 1, 0, "MazeCeilingTextureData"
    )
    qmlRegisterType(MazeWorldState, "AquaLumbar3D", 1, 0, "MazeWorldState")
