"""Procedural Windows 95/98/XP 'Retro 3D' extruded 3D logo screensaver for Qt Quick 3D.

Converts transparent RGBA PNG logos (Evil Neuro & Neuro-sama) into true watertight 3D
extruded solid meshes with:
- Multi-component alpha silhouette extraction (retaining floating stars & gears while filtering
  1-2px dust) via padded Marching Squares sub-pixel contour tracing
- Adaptive Douglas-Peucker simplification + gentle Laplacian smoothing
- Hole-bridging + Ear-Clipping triangulation for front/back caps with pixel-accurate UVs
- Thick extruded metallic sidewalls (~17% of logo height) + 45-degree chamfered front/back
  bevels split into an independent Chrome/Silver sub-mesh with angle-split smooth/hard normals
- Local .npz binary cache under assets/logos/.cache/ keyed by source mtime, size & version
- Classic Windows 95/98 3D Text centered pure Y-axis 360° Spin (~5.3s/rev default) plus
  See-Saw / Wobble / Tumble (F10), permanently locked at screen center (0, 0, 0) with zero drift
- Independent per-screen centered PerspectiveCamera (48° FOV, ~58-60% screen width) with
  dual-screen Neuro-sama + Evil Neuro sister pairing and staggered Y-axis phase (+105°)
- F9 (dual-screen: swap Neuro/Evil; single-screen: toggle), F10 (cycle rotation style), F8 (Native / VGA 640x480)
"""

from __future__ import annotations

import collections
import logging
import math
import random
import struct
import sys
from pathlib import Path

import numpy as np
from PySide6.QtCore import (
    Property,
    QByteArray,
    QObject,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QVector3D
from PySide6.QtQml import qmlRegisterType
from PySide6.QtQuick3D import QQuick3DGeometry

from platform_compat import get_user_cache_dir, resolve_resource

logger = logging.getLogger("aqua-lumbar-lock.retro3d")

_MESH_CACHE_VERSION = 4
_WORK_MAX_DIM = 384
_MIN_COMPONENT_AREA = 12  # Filters 1-3px dust while keeping all floating stars & gears
_ALPHA_THRESHOLD = 96

# World geometry scale: logo height = 150 units, solid extrusion depth = 26 (~17.3% of height)
_LOGO_WORLD_HEIGHT = 150.0
_EXTRUDE_DEPTH = 26.0
_BEVEL_SIZE = 2.6

# Standard 32-byte interleaved vertex layout: pos3 (12) + norm3 (12) + uv2 (8)
_STD_STRIDE = 32
_PACK_VERT = struct.Struct("<8f").pack_into

LOGO_SPECS: tuple[dict, ...] = (
    {
        "id": "evil_neuro",
        "name": "Evil Neuro",
        "filename": "Evil_Neuro_logo_V3.png",
        # Gleaming bright silver-chrome with a hint of rose-crimson reflection
        "chromeColor": "#ECDCE2",
        "chromeEmissive": (0.15, 0.10, 0.12),
        "rimWarm": "#FF7A94",
        "rimCool": "#A8C8FF",
    },
    {
        "id": "neuro_sama",
        "name": "Neuro-sama",
        "filename": "Neuro-sama_logo_V3_official.png",
        # Gleaming bright silver-chrome with a hint of pastel-lavender/pink reflection
        "chromeColor": "#ECE4F2",
        "chromeEmissive": (0.14, 0.12, 0.16),
        "rimWarm": "#FFB3DF",
        "rimCool": "#9CE8FF",
    },
)

MOTION_MODES: tuple[dict[str, str], ...] = (
    {"id": "spin", "name": "Spin (经典原地自转)"},
    {"id": "seesaw", "name": "See-Saw (经典摇摆)"},
    {"id": "wobble", "name": "Wobble (立体扭动)"},
    {"id": "tumble", "name": "Tumble (全轴翻滚)"},
)

# Constant upright Y-axis angular speed for classic 3D Text Spin: 360° / 68°/s ~= 5.29s per rev
_SPIN_DEG_PER_SEC = 68.0
_SECONDARY_PHASE_OFFSET_DEG = 105.0
_CAMERA_FOV_Y_DEG = 48.0


# =============================================================================
# PNG Alpha -> Multi-Component Contours -> Triangulated Watertight 3D Extrusion
# =============================================================================


def _polygon_signed_area(pts: list[tuple[float, float]]) -> float:
    n = len(pts)
    if n < 3:
        return 0.0
    area2 = 0.0
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        area2 += x0 * y1 - x1 * y0
    return 0.5 * area2


def _point_in_polygon(
    px: float, py: float, poly: list[tuple[float, float]]
) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and (
            px < (xj - xi) * (py - yi) / (yj - yi + 1e-12) + xi
        ):
            inside = not inside
        j = i
    return inside


def _extract_marching_squares_loops(
    field: np.ndarray, iso: float = 0.45
) -> list[list[tuple[float, float]]]:
    """Extract strictly closed sub-pixel contours from padded 2D float field (Y-up coords).

    Input `field` has shape (H, W) with zero padding on all 4 borders.
    Returned vertices use Y-up image coordinates `(x, H - 1 - y)` where:
    - Outer boundaries have CCW winding (positive signed area)
    - Interior holes have CW winding (negative signed area)
    """
    h, w = field.shape

    def _interp(v0: float, v1: float) -> float:
        denom = v1 - v0
        if abs(denom) < 1e-7:
            return 0.5
        return max(0.02, min(0.98, (iso - v0) / denom))

    # Quantize endpoint keys on half-grid integer lattice to stitch segments reliably
    def _pt_key(pt: tuple[float, float]) -> tuple[int, int]:
        return (round(pt[0] * 1024.0), round(pt[1] * 1024.0))

    # Map start_key -> list of (end_key, end_pt)
    adj: dict[tuple[int, int], list[tuple[tuple[int, int], tuple[float, float]]]] = (
        collections.defaultdict(list)
    )
    key_to_pt: dict[tuple[int, int], tuple[float, float]] = {}

    def _add_seg(p0: tuple[float, float], p1: tuple[float, float]) -> None:
        # Reverse segment direction so interior (>= iso) sits on LEFT -> CCW outer, CW hole
        k0 = _pt_key(p1)
        k1 = _pt_key(p0)
        if k0 == k1:
            return
        key_to_pt[k0] = p1
        key_to_pt[k1] = p0
        adj[k0].append((k1, p0))

    # In Y-up coords, cell (x, y) has:
    #   bl = (x, y_up-1) -> field[y+1, x]     (bit 0)
    #   br = (x+1, y_up-1) -> field[y+1, x+1] (bit 1)
    #   tr = (x+1, y_up) -> field[y, x+1]     (bit 2)
    #   tl = (x, y_up) -> field[y, x]         (bit 3)
    # Every directed segment keeps interior (>= iso) on its LEFT (CCW outer / CW hole).
    for y in range(h - 1):
        y_top = float(h - 1 - y)
        y_bot = y_top - 1.0
        row_t = field[y]
        row_b = field[y + 1]
        for x in range(w - 1):
            v_tl = float(row_t[x])
            v_tr = float(row_t[x + 1])
            v_br = float(row_b[x + 1])
            v_bl = float(row_b[x])

            case = (
                (1 if v_bl >= iso else 0)
                | (2 if v_br >= iso else 0)
                | (4 if v_tr >= iso else 0)
                | (8 if v_tl >= iso else 0)
            )
            if case == 0 or case == 15:
                continue

            xf = float(x)
            # Edge midpoints:
            # e_bot (0): bl -> br, e_right (1): br -> tr, e_top (2): tl -> tr, e_left (3): bl -> tl
            e_bot = (xf + _interp(v_bl, v_br), y_bot)
            e_right = (xf + 1.0, y_bot + _interp(v_br, v_tr))
            e_top = (xf + _interp(v_tl, v_tr), y_top)
            e_left = (xf, y_bot + _interp(v_bl, v_tl))

            if case == 1:
                _add_seg(e_left, e_bot)
            elif case == 2:
                _add_seg(e_bot, e_right)
            elif case == 3:
                _add_seg(e_left, e_right)
            elif case == 4:
                _add_seg(e_right, e_top)
            elif case == 5:
                # Saddle: bl & tr inside
                center = 0.25 * (v_bl + v_br + v_tr + v_tl)
                if center >= iso:
                    _add_seg(e_left, e_top)
                    _add_seg(e_right, e_bot)
                else:
                    _add_seg(e_left, e_bot)
                    _add_seg(e_right, e_top)
            elif case == 6:
                _add_seg(e_bot, e_top)
            elif case == 7:
                _add_seg(e_left, e_top)
            elif case == 8:
                _add_seg(e_top, e_left)
            elif case == 9:
                _add_seg(e_top, e_bot)
            elif case == 10:
                # Saddle: br & tl inside
                center = 0.25 * (v_bl + v_br + v_tr + v_tl)
                if center >= iso:
                    _add_seg(e_top, e_right)
                    _add_seg(e_bot, e_left)
                else:
                    _add_seg(e_bot, e_right)
                    _add_seg(e_top, e_left)
            elif case == 11:
                _add_seg(e_top, e_right)
            elif case == 12:
                _add_seg(e_right, e_left)
            elif case == 13:
                _add_seg(e_right, e_bot)
            elif case == 14:
                _add_seg(e_bot, e_left)

    loops: list[list[tuple[float, float]]] = []
    while adj:
        start_k = next(iter(adj))
        chain: list[tuple[float, float]] = [key_to_pt[start_k]]
        cur_k = start_k
        guard = 0
        while guard < 100000:
            guard += 1
            outs = adj.get(cur_k)
            if not outs:
                break
            nxt_k, nxt_pt = outs.pop()
            if not outs:
                del adj[cur_k]
            if nxt_k == start_k:
                break
            chain.append(nxt_pt)
            cur_k = nxt_k
        if len(chain) >= 3:
            loops.append(chain)
    return loops


def _smooth_closed_loop(
    pts: list[tuple[float, float]], *, weight: float = 0.22, iterations: int = 1
) -> list[tuple[float, float]]:
    cur = list(pts)
    n = len(cur)
    if n < 4:
        return cur
    w_self = 1.0 - 2.0 * weight
    for _ in range(iterations):
        nxt: list[tuple[float, float]] = []
        for i in range(n):
            px, py = cur[(i - 1) % n]
            cx, cy = cur[i]
            nx, ny = cur[(i + 1) % n]
            nxt.append(
                (
                    px * weight + cx * w_self + nx * weight,
                    py * weight + cy * w_self + ny * weight,
                )
            )
        cur = nxt
    return cur


def _dp_open(
    pts: list[tuple[float, float]], eps: float
) -> list[tuple[float, float]]:
    if len(pts) <= 2:
        return pts
    ax, ay = pts[0]
    bx, by = pts[-1]
    abx, aby = bx - ax, by - ay
    ab_len = math.hypot(abx, aby)

    max_dist = -1.0
    split_idx = 0
    for i in range(1, len(pts) - 1):
        px, py = pts[i]
        if ab_len < 1e-9:
            d = math.hypot(px - ax, py - ay)
        else:
            d = abs(abx * (py - ay) - aby * (px - ax)) / ab_len
        if d > max_dist:
            max_dist = d
            split_idx = i

    if max_dist > eps and split_idx > 0:
        left = _dp_open(pts[: split_idx + 1], eps)
        right = _dp_open(pts[split_idx:], eps)
        return left[:-1] + right
    return [pts[0], pts[-1]]


def _simplify_closed_loop(
    pts: list[tuple[float, float]], eps: float
) -> list[tuple[float, float]]:
    n = len(pts)
    if n <= 4:
        return pts
    # Split at the two farthest vertices along X/Y diameter so closed DP stays balanced
    i0 = min(range(n), key=lambda i: (pts[i][0], pts[i][1]))
    x0, y0 = pts[i0]
    i1 = max(range(n), key=lambda i: (pts[i][0] - x0) ** 2 + (pts[i][1] - y0) ** 2)
    if i1 == i0:
        return pts

    if i0 < i1:
        half1 = pts[i0 : i1 + 1]
        half2 = pts[i1:] + pts[: i0 + 1]
    else:
        half1 = pts[i0:] + pts[: i1 + 1]
        half2 = pts[i1 : i0 + 1]

    s1 = _dp_open(half1, eps)
    s2 = _dp_open(half2, eps)
    merged = s1[:-1] + s2[:-1]

    # Deduplicate near-identical consecutive vertices
    clean: list[tuple[float, float]] = []
    for pt in merged:
        if not clean or math.hypot(pt[0] - clean[-1][0], pt[1] - clean[-1][1]) > 0.15:
            clean.append(pt)
    if (
        len(clean) > 2
        and math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) <= 0.15
    ):
        clean.pop()
    return clean if len(clean) >= 3 else pts


def _cross2(
    ax: float, ay: float, bx: float, by: float, cx: float, cy: float
) -> float:
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def _point_in_tri(
    px: float,
    py: float,
    ax: float,
    ay: float,
    bx: float,
    by: float,
    cx: float,
    cy: float,
) -> bool:
    c1 = _cross2(ax, ay, bx, by, px, py)
    c2 = _cross2(bx, by, cx, cy, px, py)
    c3 = _cross2(cx, cy, ax, ay, px, py)
    return c1 >= -1e-7 and c2 >= -1e-7 and c3 >= -1e-7


def _bridge_holes_into_outer(
    outer: list[tuple[float, float]], holes: list[list[tuple[float, float]]]
) -> list[tuple[float, float]]:
    """Splice CW hole loops into CCW outer polygon via standard Eberly horizontal-ray bridges."""
    poly = list(outer)
    # Sort holes descending by rightmost X coordinate
    ordered_holes = sorted(
        holes, key=lambda h: max(p[0] for p in h), reverse=True
    )
    for hole in ordered_holes:
        if len(hole) < 3:
            continue
        # Rightmost vertex M of hole
        m_idx = max(range(len(hole)), key=lambda i: (hole[i][0], -hole[i][1]))
        mx, my = hole[m_idx]

        # Cast ray +X from M to find closest intersection I on current outer polygon
        best_x = float("inf")
        best_edge = -1
        n = len(poly)
        for i in range(n):
            ax, ay = poly[i]
            bx, by = poly[(i + 1) % n]
            # Edge must cross my strictly or end on my while going downward/upward
            if (ay <= my <= by) or (by <= my <= ay):
                if abs(by - ay) < 1e-9:
                    if max(ax, bx) >= mx:
                        ix = max(mx, min(ax, bx))
                        if ix < best_x:
                            best_x = ix
                            best_edge = i
                else:
                    t = (my - ay) / (by - ay)
                    ix = ax + t * (bx - ax)
                    if ix >= mx - 1e-7 and ix < best_x:
                        best_x = ix
                        best_edge = i

        if best_edge < 0:
            continue

        e0 = poly[best_edge]
        e1 = poly[(best_edge + 1) % n]
        # Candidate visible vertex P on the intersected edge: endpoint with larger X
        p_idx = best_edge if e0[0] >= e1[0] else (best_edge + 1) % n
        px, py = poly[p_idx]

        # Check if any reflex vertex of poly lies inside triangle (M, I, P)
        ix_pt, iy_pt = best_x, my
        tri_area = _cross2(mx, my, ix_pt, iy_pt, px, py)
        if abs(tri_area) > 1e-7:
            best_angle = float("inf")
            chosen_idx = p_idx
            for i in range(n):
                if i == p_idx:
                    continue
                vx, vy = poly[i]
                # Check inside triangle regardless of winding
                if tri_area > 0:
                    in_t = _point_in_tri(vx, vy, mx, my, ix_pt, iy_pt, px, py)
                else:
                    in_t = _point_in_tri(vx, vy, mx, my, px, py, ix_pt, iy_pt)
                if in_t:
                    # Prefer reflex vertex with smallest angle to +X ray from M
                    ang = abs(math.atan2(vy - my, max(1e-7, vx - mx)))
                    if ang < best_angle:
                        best_angle = ang
                        chosen_idx = i
            p_idx = chosen_idx

        # Splice hole (rotated to start at m_idx) into poly at p_idx
        rotated_hole = hole[m_idx:] + hole[:m_idx]
        poly = (
            poly[: p_idx + 1]
            + rotated_hole
            + [rotated_hole[0], poly[p_idx]]
            + poly[p_idx + 1 :]
        )
    return poly


def _ear_clip_triangulate(
    poly: list[tuple[float, float]]
) -> list[tuple[int, int, int]]:
    """Triangulate a simple CCW 2D polygon into CCW index triples using Ear-Clipping."""
    n = len(poly)
    if n < 3:
        return []
    if n == 3:
        return [(0, 1, 2)]

    # Ensure CCW winding
    idx_ring = list(range(n))
    if _polygon_signed_area(poly) < 0.0:
        idx_ring.reverse()

    tris: list[tuple[int, int, int]] = []
    guard = 0
    max_guard = n * n + 64

    while len(idx_ring) > 3 and guard < max_guard:
        guard += 1
        m = len(idx_ring)
        ear_found = False

        for k in range(m):
            i_prev = idx_ring[(k - 1) % m]
            i_curr = idx_ring[k]
            i_next = idx_ring[(k + 1) % m]
            ax, ay = poly[i_prev]
            bx, by = poly[i_curr]
            cx, cy = poly[i_next]

            if _cross2(ax, ay, bx, by, cx, cy) <= 1e-7:
                continue

            # Ensure no other vertex lies inside triangle (A, B, C)
            contains_other = False
            for j in range(m):
                ij = idx_ring[j]
                if ij in (i_prev, i_curr, i_next):
                    continue
                qx, qy = poly[ij]
                # Skip duplicate bridge coordinates identical to triangle corners
                if (
                    (abs(qx - ax) < 1e-7 and abs(qy - ay) < 1e-7)
                    or (abs(qx - bx) < 1e-7 and abs(qy - by) < 1e-7)
                    or (abs(qx - cx) < 1e-7 and abs(qy - cy) < 1e-7)
                ):
                    continue
                if _point_in_tri(qx, qy, ax, ay, bx, by, cx, cy):
                    contains_other = True
                    break

            if not contains_other:
                tris.append((i_prev, i_curr, i_next))
                del idx_ring[k]
                ear_found = True
                break

        if not ear_found:
            # Relaxed fallback for near-collinear corners: clip smallest positive area ear
            best_k = -1
            best_area = float("inf")
            for k in range(m):
                i_prev = idx_ring[(k - 1) % m]
                i_curr = idx_ring[k]
                i_next = idx_ring[(k + 1) % m]
                area = _cross2(*poly[i_prev], *poly[i_curr], *poly[i_next])
                if area > 0.0 and area < best_area:
                    best_area = area
                    best_k = k
            if best_k < 0:
                # Clip first degenerate collinear vertex
                del idx_ring[0]
            else:
                i_prev = idx_ring[(best_k - 1) % m]
                i_curr = idx_ring[best_k]
                i_next = idx_ring[(best_k + 1) % m]
                tris.append((i_prev, i_curr, i_next))
                del idx_ring[best_k]

    if len(idx_ring) == 3:
        tris.append((idx_ring[0], idx_ring[1], idx_ring[2]))
    return tris


def _normalize3(x: float, y: float, z: float) -> tuple[float, float, float]:
    length = math.sqrt(x * x + y * y + z * z)
    if length < 1e-7:
        return (0.0, 0.0, 1.0)
    return (x / length, y / length, z / length)


def _append_beveled_loop_walls(
    vbuf: bytearray,
    ibuf: bytearray,
    vert_count: int,
    loop_world: list[tuple[float, float]],
    *,
    half_depth: float,
    bevel: float,
    is_hole: bool,
) -> int:
    """Append front 45-deg bevel + vertical sidewall + back 45-deg bevel for one closed loop.

    Guaranteed outward-wound triangles and angle-split smooth/hard normals (cutoff ~44 deg).
    """
    n = len(loop_world)
    if n < 3:
        return vert_count

    # For both CCW outer and CW hole loops in XY plane, outward normal of edge (p_i -> p_{i+1}) is (dy, -dx)
    seg_normals: list[tuple[float, float]] = []
    seg_lengths: list[float] = []
    for i in range(n):
        x0, y0 = loop_world[i]
        x1, y1 = loop_world[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        sl = math.hypot(dx, dy)
        seg_lengths.append(sl)
        if sl < 1e-7:
            seg_normals.append((0.0, 1.0))
        else:
            seg_normals.append((dy / sl, -dx / sl))

    # Clamp bevel on tiny holes or tiny floating stars so bevel shoulders never self-intersect
    xs = [p[0] for p in loop_world]
    ys = [p[1] for p in loop_world]
    span = min(max(xs) - min(xs), max(ys) - min(ys))
    local_bevel = min(bevel, max(0.35, span * (0.14 if is_hole else 0.18)))

    # Miter-clamped outward shoulder position per loop vertex (also clamped in tight concave valleys)
    outer_pts: list[tuple[float, float]] = []
    for i in range(n):
        nx0, ny0 = seg_normals[(i - 1) % n]
        nx1, ny1 = seg_normals[i]
        mx, my = nx0 + nx1, ny0 + ny1
        ml = math.hypot(mx, my)
        if ml < 1e-5:
            ux, uy = nx1, ny1
            scale = 1.0
        else:
            ux, uy = mx / ml, my / ml
            cos_half = max(0.45, ux * nx1 + uy * ny1)
            scale = min(1.38, 1.0 / cos_half)
        # Detect concave turn: outward normals converge -> clamp offset so shoulders never cross
        turn_cross = nx0 * ny1 - ny0 * nx1
        min_adj_len = min(seg_lengths[(i - 1) % n], seg_lengths[i])
        if turn_cross < -0.05:
            max_safe = max(0.15, min_adj_len * 0.34)
            step_len = min(local_bevel * scale, max_safe)
        else:
            step_len = local_bevel * scale
        px, py = loop_world[i]
        outer_pts.append((px + ux * step_len, py + uy * step_len))

    z_f0 = half_depth
    z_f1 = half_depth - local_bevel
    z_b1 = -half_depth + local_bevel
    z_b0 = -half_depth

    smooth_cos_cutoff = 0.72  # ~44 degrees: smooth curves on gears/letters, sharp creases on tips
    total_perim = max(1e-5, sum(seg_lengths))
    u_acc = 0.0

    # 3 strips per segment (front bevel, main sidewall, back bevel) -> 12 verts, 6 tris per segment
    idx_list: list[int] = []
    old_vlen = len(vbuf)
    vbuf.extend(b"\x00" * (n * 12 * _STD_STRIDE))
    offset = old_vlen

    def _emit_quad_verts(
        p00: tuple[float, float, float],
        p10: tuple[float, float, float],
        p11: tuple[float, float, float],
        p01: tuple[float, float, float],
        n0: tuple[float, float, float],
        n1: tuple[float, float, float],
        u0: float,
        u1: float,
        v0: float,
        v1: float,
    ) -> None:
        nonlocal offset, vert_count
        _PACK_VERT(vbuf, offset, *p00, *n0, u0, v0)
        offset += _STD_STRIDE
        _PACK_VERT(vbuf, offset, *p10, *n1, u1, v0)
        offset += _STD_STRIDE
        _PACK_VERT(vbuf, offset, *p11, *n1, u1, v1)
        offset += _STD_STRIDE
        _PACK_VERT(vbuf, offset, *p01, *n0, u0, v1)
        offset += _STD_STRIDE
        base = vert_count
        # Verify outward CCW winding on each triangle against its average normal
        avg_n = (n0[0] + n1[0], n0[1] + n1[1], n0[2] + n1[2])
        for tri in ((base, base + 3, base + 2), (base, base + 2, base + 1)):
            pts_q = (p00, p10, p11, p01)
            a, b, c = pts_q[tri[0] - base], pts_q[tri[1] - base], pts_q[tri[2] - base]
            e1 = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
            e2 = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
            fn = (
                e1[1] * e2[2] - e1[2] * e2[1],
                e1[2] * e2[0] - e1[0] * e2[2],
                e1[0] * e2[1] - e1[1] * e2[0],
            )
            if fn[0] * avg_n[0] + fn[1] * avg_n[1] + fn[2] * avg_n[2] < 0.0:
                idx_list.extend((tri[0], tri[2], tri[1]))
            else:
                idx_list.extend(tri)
        vert_count += 4

    for i in range(n):
        j = (i + 1) % n
        nx_seg, ny_seg = seg_normals[i]
        nx_prev, ny_prev = seg_normals[(i - 1) % n]
        nx_next, ny_next = seg_normals[j]

        if nx_prev * nx_seg + ny_prev * ny_seg >= smooth_cos_cutoff:
            sx0, sy0, _ = _normalize3(nx_prev + nx_seg, ny_prev + ny_seg, 0.0)
        else:
            sx0, sy0 = nx_seg, ny_seg

        if nx_seg * nx_next + ny_seg * ny_next >= smooth_cos_cutoff:
            sx1, sy1, _ = _normalize3(nx_seg + nx_next, ny_seg + ny_next, 0.0)
        else:
            sx1, sy1 = nx_seg, ny_seg

        u0 = u_acc / total_perim
        u_acc += seg_lengths[i]
        u1 = u_acc / total_perim

        x0, y0 = loop_world[i]
        x1, y1 = loop_world[j]
        ox0, oy0 = outer_pts[i]
        ox1, oy1 = outer_pts[j]

        # 1. Front 45-deg chamfered bevel (R0 -> R1)
        nf0 = _normalize3(sx0, sy0, 0.92)
        nf1 = _normalize3(sx1, sy1, 0.92)
        _emit_quad_verts(
            (x0, y0, z_f0),
            (x1, y1, z_f0),
            (ox1, oy1, z_f1),
            (ox0, oy0, z_f1),
            nf0,
            nf1,
            u0,
            u1,
            0.0,
            0.15,
        )

        # 2. Thick solid vertical sidewall (R1 -> R2)
        ns0 = (sx0, sy0, 0.0)
        ns1 = (sx1, sy1, 0.0)
        _emit_quad_verts(
            (ox0, oy0, z_f1),
            (ox1, oy1, z_f1),
            (ox1, oy1, z_b1),
            (ox0, oy0, z_b1),
            ns0,
            ns1,
            u0,
            u1,
            0.15,
            0.85,
        )

        # 3. Back 45-deg chamfered bevel (R2 -> R3)
        nb0 = _normalize3(sx0, sy0, -0.92)
        nb1 = _normalize3(sx1, sy1, -0.92)
        _emit_quad_verts(
            (ox0, oy0, z_b1),
            (ox1, oy1, z_b1),
            (x1, y1, z_b0),
            (x0, y0, z_b0),
            nb0,
            nb1,
            u0,
            u1,
            0.85,
            1.0,
        )

    ibuf.extend(struct.pack(f"<{len(idx_list)}I", *idx_list))
    return vert_count


def _build_extruded_logo_meshes_uncached(png_path: Path) -> dict[str, object]:
    """Convert a transparent RGBA PNG into watertight 3D caps + chrome bevel/sidewall meshes."""
    from PIL import Image

    with Image.open(png_path) as raw_im:
        im = raw_im.convert("RGBA")
        orig_w, orig_h = im.size
        scale = _WORK_MAX_DIM / float(max(orig_w, orig_h))
        nw = max(16, round(orig_w * scale))
        nh = max(16, round(orig_h * scale))
        work_im = im.resize((nw, nh), Image.Resampling.LANCZOS)
        alpha = np.asarray(work_im, dtype=np.uint8)[:, :, 3]

    # 1. Connected-component extraction on binarized alpha to filter tiny dust while keeping stars/gears
    binary = alpha >= _ALPHA_THRESHOLD
    visited = np.zeros((nh, nw), dtype=bool)
    kept_mask = np.zeros((nh, nw), dtype=bool)
    kept_components = 0

    for y in range(nh):
        for x in range(nw):
            if binary[y, x] and not visited[y, x]:
                queue = collections.deque([(x, y)])
                visited[y, x] = True
                pixels: list[tuple[int, int]] = []
                while queue:
                    cx, cy = queue.popleft()
                    pixels.append((cx, cy))
                    if cx > 0 and binary[cy, cx - 1] and not visited[cy, cx - 1]:
                        visited[cy, cx - 1] = True
                        queue.append((cx - 1, cy))
                    if cx + 1 < nw and binary[cy, cx + 1] and not visited[cy, cx + 1]:
                        visited[cy, cx + 1] = True
                        queue.append((cx + 1, cy))
                    if cy > 0 and binary[cy - 1, cx] and not visited[cy - 1, cx]:
                        visited[cy - 1, cx] = True
                        queue.append((cx, cy - 1))
                    if cy + 1 < nh and binary[cy + 1, cx] and not visited[cy + 1, cx]:
                        visited[cy + 1, cx] = True
                        queue.append((cx, cy + 1))

                if len(pixels) >= _MIN_COMPONENT_AREA:
                    kept_components += 1
                    for px, py in pixels:
                        kept_mask[py, px] = True

    # 2. Build zero-padded soft alpha field & extract exact closed Marching Squares contours
    padded = np.zeros((nh + 4, nw + 4), dtype=np.float32)
    alpha_f = (alpha.astype(np.float32) / 255.0) * kept_mask.astype(np.float32)
    padded[2 : nh + 2, 2 : nw + 2] = alpha_f

    # Subtle 1-pass separable [0.22, 0.56, 0.22] blur removes pixel staircases while keeping star tips crisp
    tmp = padded.copy()
    tmp[:, 1:-1] = 0.22 * padded[:, :-2] + 0.56 * padded[:, 1:-1] + 0.22 * padded[:, 2:]
    smooth_field = tmp.copy()
    smooth_field[1:-1, :] = 0.22 * tmp[:-2, :] + 0.56 * tmp[1:-1, :] + 0.22 * tmp[2:, :]

    raw_loops = _extract_marching_squares_loops(smooth_field, iso=0.45)

    # Shift from padded coords (offset by 2) to working pixel Y-up coords [0..nw] x [0..nh]
    # Note: in padded grid of height H_p = nh + 4, y_up = H_p - 1 - y_img_p,
    # and image pixel center (x_img, y_img) sits at padded index (x_img + 2, y_img + 2),
    # so y_up_img = y_up - 1.5 -> let's map precisely to normalized [0..1] UVs!
    outer_loops: list[list[tuple[float, float]]] = []
    hole_loops: list[list[tuple[float, float]]] = []

    for loop in raw_loops:
        # Remove 2-pixel padding offset: padded x=2..nw+1 -> img x=0..nw-1;
        # padded y_up: padded row 2 has y_up = (nh+3)-2 = nh+1; padded row nh+1 has y_up = 2 -> subtract 1.5
        shifted = [(px - 2.0 + 0.5, py - 2.0 + 0.5) for px, py in loop]
        area = _polygon_signed_area(shifted)
        if abs(area) < 6.0:
            continue
        is_outer = area > 0.0
        smoothed = _smooth_closed_loop(shifted, weight=0.22, iterations=1)
        eps = 0.72 if len(smoothed) > 120 else 0.40
        simplified = _simplify_closed_loop(smoothed, eps=eps)
        if len(simplified) < 3 or abs(_polygon_signed_area(simplified)) < 4.0:
            continue
        if is_outer:
            if _polygon_signed_area(simplified) < 0.0:
                simplified.reverse()
            outer_loops.append(simplified)
        else:
            if _polygon_signed_area(simplified) > 0.0:
                simplified.reverse()
            hole_loops.append(simplified)

    # Assign each hole to the smallest enclosing outer loop
    outer_holes: list[list[list[tuple[float, float]]]] = [[] for _ in outer_loops]
    outer_areas = [_polygon_signed_area(ol) for ol in outer_loops]
    for hole in hole_loops:
        hx, hy = hole[0]
        enclosing = [
            idx
            for idx, ol in enumerate(outer_loops)
            if _point_in_polygon(hx, hy, ol)
        ]
        if enclosing:
            parent_idx = min(enclosing, key=lambda idx: outer_areas[idx])
            outer_holes[parent_idx].append(hole)

    # Exact geometric AABB centering so rotation around (0, 0, 0) has zero eccentric wobble
    all_outer_pts = [pt for ol in outer_loops for pt in ol]
    if all_outer_pts:
        px_min = min(p[0] for p in all_outer_pts)
        px_max = max(p[0] for p in all_outer_pts)
        py_min = min(p[1] for p in all_outer_pts)
        py_max = max(p[1] for p in all_outer_pts)
        cx_px = 0.5 * (px_min + px_max)
        cy_px = 0.5 * (py_min + py_max)
        span_w_px = max(1.0, px_max - px_min)
        span_h_px = max(1.0, py_max - py_min)
    else:
        cx_px = nw * 0.5
        cy_px = nh * 0.5
        span_w_px = float(nw)
        span_h_px = float(nh)

    # Coordinate normalization: fit exact silhouette height = _LOGO_WORLD_HEIGHT, centered at (0, 0, 0)
    world_scale = _LOGO_WORLD_HEIGHT / span_h_px
    half_depth = _EXTRUDE_DEPTH * 0.5

    def _px_to_world(px: float, py: float) -> tuple[float, float]:
        return ((px - cx_px) * world_scale, (py - cy_px) * world_scale)

    def _px_to_uv(px: float, py: float) -> tuple[float, float]:
        # py is Y-up in [0..nh]; QtQuick3D Texture v=0 is image bottom, v=1 is image top -> direct py/nh!
        return (
            max(0.0, min(1.0, px / float(nw))),
            max(0.0, min(1.0, py / float(nh))),
        )

    # 3. Build Sub-mesh A: Front & Back Caps (exact PNG UVs, flat +Z / -Z normals)
    cap_vbuf = bytearray()
    cap_ibuf = bytearray()
    cap_vcount = 0

    for ol_idx, outer in enumerate(outer_loops):
        holes = outer_holes[ol_idx]
        simple_poly = (
            _bridge_holes_into_outer(outer, holes) if holes else list(outer)
        )
        tris = _ear_clip_triangulate(simple_poly)
        if not tris:
            continue

        n_pts = len(simple_poly)
        old_len = len(cap_vbuf)
        cap_vbuf.extend(b"\x00" * (n_pts * 2 * _STD_STRIDE))
        off = old_len

        front_base = cap_vcount
        for px, py in simple_poly:
            wx, wy = _px_to_world(px, py)
            u, v = _px_to_uv(px, py)
            _PACK_VERT(cap_vbuf, off, wx, wy, half_depth, 0.0, 0.0, 1.0, u, v)
            off += _STD_STRIDE
        cap_vcount += n_pts

        back_base = cap_vcount
        for px, py in simple_poly:
            wx, wy = _px_to_world(px, py)
            u, v = _px_to_uv(px, py)
            _PACK_VERT(cap_vbuf, off, wx, wy, -half_depth, 0.0, 0.0, -1.0, u, v)
            off += _STD_STRIDE
        cap_vcount += n_pts

        idx_chunk: list[int] = []
        for a, b, c in tris:
            # Front (+Z): CCW (a, b, c)
            idx_chunk.extend((front_base + a, front_base + b, front_base + c))
            # Back (-Z): reversed CW (a, c, b) so normal faces -Z outward
            idx_chunk.extend((back_base + a, back_base + c, back_base + b))
        cap_ibuf.extend(struct.pack(f"<{len(idx_chunk)}I", *idx_chunk))

    # 4. Build Sub-mesh B: Gleaming Chrome Metallic Sidewalls + 45-deg Chamfered Bevels
    side_vbuf = bytearray()
    side_ibuf = bytearray()
    side_vcount = 0

    for ol_idx, outer in enumerate(outer_loops):
        outer_w = [_px_to_world(px, py) for px, py in outer]
        side_vcount = _append_beveled_loop_walls(
            side_vbuf,
            side_ibuf,
            side_vcount,
            outer_w,
            half_depth=half_depth,
            bevel=_BEVEL_SIZE,
            is_hole=False,
        )
        for hole in outer_holes[ol_idx]:
            hole_w = [_px_to_world(px, py) for px, py in hole]
            side_vcount = _append_beveled_loop_walls(
                side_vbuf,
                side_ibuf,
                side_vcount,
                hole_w,
                half_depth=half_depth,
                bevel=_BEVEL_SIZE,
                is_hole=True,
            )

    world_w = span_w_px * world_scale + _BEVEL_SIZE * 2.0
    world_h = _LOGO_WORLD_HEIGHT + _BEVEL_SIZE * 2.0
    world_half_w = world_w * 0.5
    world_half_h = world_h * 0.5
    world_half_d = half_depth + 1.0
    bmin = (-world_half_w, -world_half_h, -world_half_d)
    bmax = (world_half_w, world_half_h, world_half_d)

    cap_tris = len(cap_ibuf) // 12
    side_tris = len(side_ibuf) // 12
    return {
        "cap_vbytes": bytes(cap_vbuf),
        "cap_ibytes": bytes(cap_ibuf),
        "side_vbytes": bytes(side_vbuf),
        "side_ibytes": bytes(side_ibuf),
        "bmin": bmin,
        "bmax": bmax,
        "component_count": kept_components,
        "outer_loops": len(outer_loops),
        "hole_loops": len(hole_loops),
        "cap_tris": cap_tris,
        "side_tris": side_tris,
        "total_tris": cap_tris + side_tris,
        "world_width": world_w,
        "world_height": world_h,
    }


def load_or_build_logo_mesh(png_path: Path) -> dict[str, object]:
    """Load extruded 3D logo mesh from bundled/user .npz cache, or build & cache it."""
    stat = png_path.stat()
    cache_name = (
        f"{png_path.stem}_v{_MESH_CACHE_VERSION}_{stat.st_mtime_ns}_{stat.st_size}.npz"
    )
    user_cache_dir = get_user_cache_dir("retro3d")
    bundled_cache_dir = resolve_resource("assets", "logos", ".cache")
    read_candidates = (
        user_cache_dir / cache_name,
        bundled_cache_dir / cache_name,
    )

    for cache_path in read_candidates:
        if not cache_path.is_file():
            continue
        try:
            with np.load(cache_path, allow_pickle=False) as z:
                meta = z["meta"]
                bmin = tuple(float(v) for v in z["bmin"])
                bmax = tuple(float(v) for v in z["bmax"])
                return {
                    "cap_vbytes": z["cap_v"].tobytes(),
                    "cap_ibytes": z["cap_i"].tobytes(),
                    "side_vbytes": z["side_v"].tobytes(),
                    "side_ibytes": z["side_i"].tobytes(),
                    "bmin": bmin,
                    "bmax": bmax,
                    "component_count": int(meta[0]),
                    "outer_loops": int(meta[1]),
                    "hole_loops": int(meta[2]),
                    "cap_tris": int(meta[3]),
                    "side_tris": int(meta[4]),
                    "total_tris": int(meta[5]),
                    "world_width": float(meta[6]),
                    "world_height": float(meta[7]),
                    "cache_path": str(cache_path),
                    "cache_hit": True,
                }
        except (OSError, ValueError, KeyError) as exc:
            logger.warning("Failed reading Retro 3D cache %s (%s); rebuilding.", cache_path, exc)

    built = _build_extruded_logo_meshes_uncached(png_path)
    meta = np.array(
        [
            built["component_count"],
            built["outer_loops"],
            built["hole_loops"],
            built["cap_tris"],
            built["side_tris"],
            built["total_tris"],
            built["world_width"],
            built["world_height"],
        ],
        dtype=np.float64,
    )
    write_dir = user_cache_dir if getattr(sys, "frozen", False) else bundled_cache_dir
    cache_path = write_dir / cache_name
    try:
        write_dir.mkdir(parents=True, exist_ok=True)
        np.savez(
            cache_path,
            cap_v=np.frombuffer(built["cap_vbytes"], dtype=np.uint8),
            cap_i=np.frombuffer(built["cap_ibytes"], dtype=np.uint8),
            side_v=np.frombuffer(built["side_vbytes"], dtype=np.uint8),
            side_i=np.frombuffer(built["side_ibytes"], dtype=np.uint8),
            bmin=np.array(built["bmin"], dtype=np.float32),
            bmax=np.array(built["bmax"], dtype=np.float32),
            meta=meta,
        )
    except OSError:
        try:
            user_cache_dir.mkdir(parents=True, exist_ok=True)
            cache_path = user_cache_dir / cache_name
            np.savez(
                cache_path,
                cap_v=np.frombuffer(built["cap_vbytes"], dtype=np.uint8),
                cap_i=np.frombuffer(built["cap_ibytes"], dtype=np.uint8),
                side_v=np.frombuffer(built["side_vbytes"], dtype=np.uint8),
                side_i=np.frombuffer(built["side_ibytes"], dtype=np.uint8),
                bmin=np.array(built["bmin"], dtype=np.float32),
                bmax=np.array(built["bmax"], dtype=np.float32),
                meta=meta,
            )
        except OSError as exc:
            logger.warning("Could not write Retro 3D mesh cache %s: %s", cache_path, exc)

    built["cache_path"] = str(cache_path)
    built["cache_hit"] = False
    logger.info(
        "Built 3D extruded logo %s: components=%d (outer=%d holes=%d) tris=%d (caps=%d chrome=%d) -> %s",
        png_path.name,
        built["component_count"],
        built["outer_loops"],
        built["hole_loops"],
        built["total_tris"],
        built["cap_tris"],
        built["side_tris"],
        cache_path.name,
    )
    return built


def _configure_std_attributes(geom: QQuick3DGeometry) -> None:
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


# =============================================================================
# Shared Authoritative Retro 3D World State (Multi-Monitor Seamless Drift)
# =============================================================================


class Retro3DWorldState(QObject):
    """Shared Retro 3D mesh store & dual-screen centered sister-paired rotation controller.

    - Dual-screen mode: Primary & Secondary screens run independent centered PerspectiveCameras
      aimed strictly at (0, 0, 0), paired as (Neuro-sama <-> Evil Neuro) with staggered Y phase.
    - Single-screen mode: Randomly chooses Evil Neuro or Neuro-sama on startup.
    - Default motion: Classic Windows 95/98 3D Text pure Y-axis constant 360° Spin (~5.3s/rev),
      permanently locked at screen center (0, 0, 0) with zero translation or wall bounce.
    """

    frameUpdated = Signal()
    logoChanged = Signal()
    modeChanged = Signal()
    topologyChanged = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._rng = random.Random()
        self._elapsed = 0.0
        self._mesh_revision = 0
        self._topology_revision = 0
        self._is_multi_monitor = False

        # Independent screen aspect ratios & calibrated camera distances for slot 0 & slot 1
        self._screen_aspects: list[float] = [16.0 / 10.0, 16.0 / 9.0]
        self._slot_cam_z: list[float] = [312.0, 290.0]

        # Sister pairing: slot 0 gets random logo, slot 1 gets the opposite sister
        first_idx = self._rng.randrange(len(LOGO_SPECS))
        self._slot_logo_indices: list[int] = [first_idx, 1 - first_idx]
        self._motion_index = 0  # Default: Spin (pure upright Y-axis 360° constant rotation)
        self._vga_mode = False  # F8 toggles Native Sharp <-> Classic VGA 640x480

        # Shared logo mesh & GPU buffer cache (parsed/loaded once across both screens)
        self._logo_meshes: dict[int, dict[str, object]] = {}
        self._logo_qbufs: dict[int, dict[str, QByteArray]] = {}
        self._logo_urls: list[str] = []
        for spec in LOGO_SPECS:
            p = resolve_resource("assets", "logos", spec["filename"])
            self._logo_urls.append(
                QUrl.fromLocalFile(str(p.resolve())).toString() if p.is_file() else ""
            )

        # Strictly centered origin (0, 0, 0) for both slots; slot 1 offset by +105° Y phase
        self._origin = QVector3D(0.0, 0.0, 0.0)
        self._slot_phase_deg: list[float] = [0.0, _SECONDARY_PHASE_OFFSET_DEG]
        self._slot_rots: list[QVector3D] = [
            QVector3D(0.0, 0.0, 0.0),
            QVector3D(0.0, _SECONDARY_PHASE_OFFSET_DEG, 0.0),
        ]

        # Brief unobtrusive corner toast on F9 / F10 / F8
        self._toast_text = ""
        self._toast_timer = 0.0
        self._toast_duration = 1.30
        self._toast_opacity = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_tick)

        # Pre-load both logos from cache (or build once) so F9 swaps & dual screens are instant
        for i in range(len(LOGO_SPECS)):
            self._ensure_logo_loaded(i)
        self._recompute_camera_distances()
        self._update_slot_rotations()

    def _ensure_logo_loaded(self, idx: int) -> dict[str, object] | None:
        i = int(idx) % len(LOGO_SPECS)
        if i in self._logo_meshes:
            return self._logo_meshes[i]
        p = resolve_resource("assets", "logos", LOGO_SPECS[i]["filename"])
        if not p.is_file():
            logger.error("Retro 3D logo file missing: %s", p)
            return None
        mesh = load_or_build_logo_mesh(p)
        self._logo_meshes[i] = mesh
        self._logo_qbufs[i] = {
            "caps_v": QByteArray(mesh["cap_vbytes"]),
            "caps_i": QByteArray(mesh["cap_ibytes"]),
            "chrome_v": QByteArray(mesh["side_vbytes"]),
            "chrome_i": QByteArray(mesh["side_ibytes"]),
        }
        return mesh

    def get_part_payload(
        self, part: str, *, logo_index: int | None = None
    ) -> tuple[QByteArray, QByteArray, QVector3D, QVector3D] | None:
        idx = (
            self._slot_logo_indices[0]
            if logo_index is None
            else (int(logo_index) % len(LOGO_SPECS))
        )
        mesh = self._ensure_logo_loaded(idx)
        if mesh is None:
            return None
        qbufs = self._logo_qbufs[idx]
        bmin = mesh["bmin"]
        bmax = mesh["bmax"]
        if part == "chrome":
            return (
                qbufs["chrome_v"],
                qbufs["chrome_i"],
                QVector3D(*bmin),
                QVector3D(*bmax),
            )
        return (
            qbufs["caps_v"],
            qbufs["caps_i"],
            QVector3D(*bmin),
            QVector3D(*bmax),
        )

    def get_logo_stats(self, idx: int | None = None) -> dict[str, object]:
        target = (
            self._slot_logo_indices[0]
            if idx is None
            else (int(idx) % len(LOGO_SPECS))
        )
        mesh = self._ensure_logo_loaded(target)
        if mesh is None:
            return {}
        return {
            "id": LOGO_SPECS[target]["id"],
            "name": LOGO_SPECS[target]["name"],
            "component_count": mesh["component_count"],
            "outer_loops": mesh["outer_loops"],
            "hole_loops": mesh["hole_loops"],
            "cap_tris": mesh["cap_tris"],
            "side_tris": mesh["side_tris"],
            "total_tris": mesh["total_tris"],
            "cache_path": mesh["cache_path"],
            "cache_hit": mesh["cache_hit"],
        }

    def configure_topology(
        self,
        screen_rects: list[tuple[float, float, float, float]],
        *,
        multi_monitor: bool,
    ) -> None:
        """Record per-screen aspect ratios for independent centered cameras (no bezel split)."""
        valid = [
            (float(x), float(y), max(1.0, float(w)), max(1.0, float(h)))
            for x, y, w, h in screen_rects
            if w > 0 and h > 0
        ]
        if valid:
            self._screen_aspects[0] = max(0.5, min(3.5, valid[0][2] / valid[0][3]))
        else:
            self._screen_aspects[0] = 16.0 / 9.0

        if multi_monitor and len(valid) >= 2:
            self._screen_aspects[1] = max(0.5, min(3.5, valid[1][2] / valid[1][3]))
            self._is_multi_monitor = True
        else:
            self._screen_aspects[1] = self._screen_aspects[0]
            self._is_multi_monitor = False

        self._recompute_camera_distances()
        self._topology_revision += 1
        self.topologyChanged.emit()
        self.frameUpdated.emit()

    def _recompute_camera_distances(self) -> None:
        """Calibrate each screen's PerspectiveCamera Z so frontal logo spans ~58-60% of screen width.

        Guarantees strong 48° perspective depth while keeping near corners & floating stars
        comfortably inside the viewport at all rotation angles (never clipped).
        """
        tan_half_y = math.tan(math.radians(_CAMERA_FOV_Y_DEG * 0.5))
        target_width_frac = 0.60
        for slot_idx in range(2):
            logo_idx = self._slot_logo_indices[slot_idx]
            mesh = self._ensure_logo_loaded(logo_idx)
            w_logo = float(mesh["world_width"]) if mesh else 264.0
            h_logo = float(mesh["world_height"]) if mesh else 155.0
            aspect = self._screen_aspects[slot_idx]

            # Distance for logo frontal width == ~60% of screen width at z=0
            d_width = w_logo / (target_width_frac * 2.0 * tan_half_y * aspect)
            # Safety floor so near-edge perspective during 45° Spin never clips top/bottom
            d_height_safe = (h_logo * 0.5 + 12.0) / tan_half_y + w_logo * 0.30
            self._slot_cam_z[slot_idx] = max(d_width, d_height_safe)

    def _update_slot_rotations(self) -> None:
        for slot_idx in range(2):
            self._slot_rots[slot_idx] = self._compute_rotation(
                self._elapsed, self._slot_phase_deg[slot_idx]
            )

    def _show_toast(self, text: str, duration: float = 1.35) -> None:
        self._toast_text = text
        self._toast_duration = max(0.8, duration)
        self._toast_timer = self._toast_duration
        self._toast_opacity = 1.0

    def set_running(self, running: bool) -> None:
        if running:
            if not self._timer.isActive():
                self._timer.start()
        elif self._timer.isActive():
            self._timer.stop()

    @Slot()
    def start_session(self, *, randomize_logo: bool = True) -> None:
        """Start Retro 3D: pair Neuro-sama & Evil Neuro centered at (0,0,0) in default Spin mode."""
        if randomize_logo:
            first_idx = self._rng.randrange(len(LOGO_SPECS))
            self._slot_logo_indices = [first_idx, 1 - first_idx]
        for idx in self._slot_logo_indices:
            self._ensure_logo_loaded(idx)
        self._recompute_camera_distances()
        self._elapsed = 0.0
        self._toast_timer = 0.0
        self._toast_opacity = 0.0
        self._update_slot_rotations()
        self._mesh_revision += 1
        self.logoChanged.emit()
        self.topologyChanged.emit()
        self.frameUpdated.emit()
        logger.info(
            "Retro 3D session started: primary=%s (camZ=%.1f), secondary=%s (camZ=%.1f), multi=%s, motion=%s",
            self._logo_name_for(0),
            self._slot_cam_z[0],
            self._logo_name_for(1),
            self._slot_cam_z[1],
            self._is_multi_monitor,
            self.motionModeName,
        )

    @Slot()
    def toggleLogo(self) -> None:
        """F9: Swap primary/secondary sisters in dual-screen mode, or toggle logo in single-screen."""
        new_primary = (self._slot_logo_indices[0] + 1) % len(LOGO_SPECS)
        self._slot_logo_indices = [new_primary, 1 - new_primary]
        self._recompute_camera_distances()
        self._mesh_revision += 1
        if self._is_multi_monitor:
            self._show_toast(
                f"Retro 3D · 主: {self._logo_name_for(0)} | 副: {self._logo_name_for(1)}"
            )
        else:
            self._show_toast(f"Retro 3D · {self._logo_name_for(0)}")
        self.logoChanged.emit()
        self.topologyChanged.emit()
        self.frameUpdated.emit()

    @Slot()
    def cycleMotionMode(self) -> None:
        """F10: Sync-cycle centered rotation styles (Spin -> See-Saw -> Wobble -> Tumble)."""
        self._motion_index = (self._motion_index + 1) % len(MOTION_MODES)
        self._update_slot_rotations()
        self._show_toast(f"Motion · {self.motionModeName}")
        self.modeChanged.emit()
        self.frameUpdated.emit()

    @Slot(result=bool)
    def toggleVgaMode(self) -> bool:
        """F8: Sync-toggle Native Sharp (NoAA) <-> Classic VGA 640x480 Nearest on both screens."""
        self._vga_mode = not self._vga_mode
        label = (
            "Classic VGA 640×480 (Nearest)" if self._vga_mode else "Native Sharp (NoAA)"
        )
        self._show_toast(f"Display · {label}")
        self.modeChanged.emit()
        self.frameUpdated.emit()
        return self._vga_mode

    def _compute_rotation(self, t: float, phase_deg: float) -> QVector3D:
        mode_id = MOTION_MODES[self._motion_index]["id"]
        phase_rad = math.radians(phase_deg)
        if mode_id == "spin":
            # Classic Windows 95/98 3D Text: pure upright constant-speed 360° Y-axis rotation
            yaw = (t * _SPIN_DEG_PER_SEC + phase_deg) % 360.0
            return QVector3D(0.0, yaw, 0.0)
        if mode_id == "seesaw":
            yaw = math.sin(t * 0.90 + phase_rad) * 48.0
            pitch = math.sin(t * 0.58 + phase_rad + 0.55) * 12.0
            roll = math.sin(t * 0.42 + phase_rad) * 4.0
            return QVector3D(pitch, yaw, roll)
        if mode_id == "wobble":
            yaw = math.sin(t * 0.95 + phase_rad) * 42.0
            pitch = math.sin(t * 1.90 + phase_rad * 2.0) * 22.0
            roll = math.cos(t * 0.95 + phase_rad) * 14.0
            return QVector3D(pitch, yaw, roll)
        # Tumble: centered smooth multi-axis tumbling
        yaw = (t * 42.0 + phase_deg) % 360.0
        pitch = (t * 28.0 + phase_deg * 0.65) % 360.0
        roll = (t * 19.0 + phase_deg * 0.40) % 360.0
        return QVector3D(pitch, yaw, roll)

    def _on_tick(self) -> None:
        self.step(0.033)

    @Slot(float)
    def step(self, dt: float) -> None:
        """Advance pure centered 3D rotation for both screen slots & corner toast fade."""
        safe_dt = max(0.0, min(0.1, float(dt)))
        self._elapsed += safe_dt

        if self._toast_timer > 0.0:
            self._toast_timer = max(0.0, self._toast_timer - safe_dt)
            elapsed_t = self._toast_duration - self._toast_timer
            if elapsed_t < 0.08:
                self._toast_opacity = elapsed_t / 0.08
            elif self._toast_timer < 0.30:
                self._toast_opacity = self._toast_timer / 0.30
            else:
                self._toast_opacity = 1.0
        else:
            self._toast_opacity = 0.0

        self._update_slot_rotations()
        self.frameUpdated.emit()

    # ---- Qt Properties (Per-Slot 0=Primary / 1=Secondary) ----

    def _spec_for(self, slot: int) -> dict:
        return LOGO_SPECS[self._slot_logo_indices[slot] % len(LOGO_SPECS)]

    def _logo_idx_for(self, slot: int) -> int:
        return int(self._slot_logo_indices[slot])

    def _logo_name_for(self, slot: int) -> str:
        return str(self._spec_for(slot)["name"])

    def _logo_url_for(self, slot: int) -> str:
        return self._logo_urls[self._slot_logo_indices[slot] % len(self._logo_urls)]

    def _chrome_color_for(self, slot: int) -> str:
        return str(self._spec_for(slot)["chromeColor"])

    def _chrome_emissive_for(self, slot: int) -> QVector3D:
        em = self._spec_for(slot)["chromeEmissive"]
        return QVector3D(float(em[0]), float(em[1]), float(em[2]))

    def _rim_warm_for(self, slot: int) -> str:
        return str(self._spec_for(slot)["rimWarm"])

    def _rim_cool_for(self, slot: int) -> str:
        return str(self._spec_for(slot)["rimCool"])

    def _pos_for(self, _slot: int) -> QVector3D:
        return self._origin

    def _rot_for(self, slot: int) -> QVector3D:
        return self._slot_rots[slot]

    def _cam_pos_for(self, slot: int) -> QVector3D:
        return QVector3D(0.0, 0.0, self._slot_cam_z[slot])

    def _get_elapsed(self) -> float:
        return self._elapsed

    def _get_mesh_revision(self) -> int:
        return self._mesh_revision

    def _get_topology_revision(self) -> int:
        return self._topology_revision

    def _get_is_multi_monitor(self) -> bool:
        return self._is_multi_monitor

    def _get_motion_mode_name(self) -> str:
        return str(MOTION_MODES[self._motion_index]["name"])

    def _get_vga_mode(self) -> bool:
        return self._vga_mode

    def _get_camera_fov(self) -> float:
        return _CAMERA_FOV_Y_DEG

    def _get_toast_text(self) -> str:
        return self._toast_text

    def _get_toast_opacity(self) -> float:
        return self._toast_opacity

    elapsed = Property(float, _get_elapsed, notify=frameUpdated)
    meshRevision = Property(int, _get_mesh_revision, notify=logoChanged)
    topologyRevision = Property(int, _get_topology_revision, notify=topologyChanged)
    isMultiMonitor = Property(bool, _get_is_multi_monitor, notify=topologyChanged)
    motionModeName = Property(str, _get_motion_mode_name, notify=modeChanged)
    vgaMode = Property(bool, _get_vga_mode, notify=modeChanged)
    cameraFov = Property(float, _get_camera_fov, constant=True)
    camera0Position = Property(QVector3D, lambda self: self._cam_pos_for(0), notify=topologyChanged)
    camera1Position = Property(QVector3D, lambda self: self._cam_pos_for(1), notify=topologyChanged)
    cameraPosition = Property(QVector3D, lambda self: self._cam_pos_for(0), notify=topologyChanged)
    toastText = Property(str, _get_toast_text, notify=frameUpdated)
    toastOpacity = Property(float, _get_toast_opacity, notify=frameUpdated)

    # Slot 0 (Primary monitor)
    logo0Index = Property(int, lambda self: self._logo_idx_for(0), notify=logoChanged)
    logo0Name = Property(str, lambda self: self._logo_name_for(0), notify=logoChanged)
    logo0TextureUrl = Property(str, lambda self: self._logo_url_for(0), notify=logoChanged)
    logo0ChromeColor = Property(str, lambda self: self._chrome_color_for(0), notify=logoChanged)
    logo0ChromeEmissive = Property(QVector3D, lambda self: self._chrome_emissive_for(0), notify=logoChanged)
    logo0RimWarmColor = Property(str, lambda self: self._rim_warm_for(0), notify=logoChanged)
    logo0RimCoolColor = Property(str, lambda self: self._rim_cool_for(0), notify=logoChanged)
    logo0Position = Property(QVector3D, lambda self: self._pos_for(0), notify=frameUpdated)
    logo0Rotation = Property(QVector3D, lambda self: self._rot_for(0), notify=frameUpdated)

    # Slot 1 (Secondary monitor — paired sister)
    logo1Index = Property(int, lambda self: self._logo_idx_for(1), notify=logoChanged)
    logo1Name = Property(str, lambda self: self._logo_name_for(1), notify=logoChanged)
    logo1TextureUrl = Property(str, lambda self: self._logo_url_for(1), notify=logoChanged)
    logo1ChromeColor = Property(str, lambda self: self._chrome_color_for(1), notify=logoChanged)
    logo1ChromeEmissive = Property(QVector3D, lambda self: self._chrome_emissive_for(1), notify=logoChanged)
    logo1RimWarmColor = Property(str, lambda self: self._rim_warm_for(1), notify=logoChanged)
    logo1RimCoolColor = Property(str, lambda self: self._rim_cool_for(1), notify=logoChanged)
    logo1Position = Property(QVector3D, lambda self: self._pos_for(1), notify=frameUpdated)
    logo1Rotation = Property(QVector3D, lambda self: self._rot_for(1), notify=frameUpdated)

    # Backward-compatible aliases to primary slot 0
    logoIndex = Property(int, lambda self: self._logo_idx_for(0), notify=logoChanged)
    logoName = Property(str, lambda self: self._logo_name_for(0), notify=logoChanged)
    logoTextureUrl = Property(str, lambda self: self._logo_url_for(0), notify=logoChanged)
    logoPosition = Property(QVector3D, lambda self: self._pos_for(0), notify=frameUpdated)
    logoRotation = Property(QVector3D, lambda self: self._rot_for(0), notify=frameUpdated)


class Retro3DLayerGeometry(QQuick3DGeometry):
    """Per-window QQuick3DGeometry syncing 'caps' or 'chrome' for a specific logoIndex."""

    worldChanged = Signal()
    partChanged = Signal()
    logoIndexChanged = Signal()
    revisionChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._world: Retro3DWorldState | None = None
        self._part = "caps"
        self._logo_index = 0
        self._revision = -1

    def _get_world(self) -> QObject | None:
        return self._world

    def _set_world(self, world: QObject | None) -> None:
        if world is self._world:
            return
        self._world = world if isinstance(world, Retro3DWorldState) else None
        self.worldChanged.emit()
        self._sync()

    def _get_part(self) -> str:
        return self._part

    def _set_part(self, part: str) -> None:
        norm = "chrome" if str(part).strip().lower() == "chrome" else "caps"
        if norm == self._part:
            return
        self._part = norm
        self.partChanged.emit()
        self._sync()

    def _get_logo_index(self) -> int:
        return self._logo_index

    def _set_logo_index(self, idx: int) -> None:
        val = int(idx) % len(LOGO_SPECS)
        if val == self._logo_index:
            return
        self._logo_index = val
        self.logoIndexChanged.emit()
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
    part = Property(str, _get_part, _set_part, notify=partChanged)
    logoIndex = Property(int, _get_logo_index, _set_logo_index, notify=logoIndexChanged)
    revision = Property(int, _get_revision, _set_revision, notify=revisionChanged)

    def _sync(self) -> None:
        self.clear()
        if self._world is None:
            self.update()
            return
        payload = self._world.get_part_payload(self._part, logo_index=self._logo_index)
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
        _configure_std_attributes(self)
        self.update()


def register_retro3d_quick3d_types() -> None:
    """Register Retro 3D extruded logo geometry & shared world state to QML."""
    qmlRegisterType(Retro3DLayerGeometry, "AquaLumbar3D", 1, 0, "Retro3DLayerGeometry")
    qmlRegisterType(Retro3DWorldState, "AquaLumbar3D", 1, 0, "Retro3DWorldState")
