"""3D aquarium geometries (extracted MA3 meshes + procedural fallback) for Qt Quick 3D."""

from __future__ import annotations

import json
import math
import random
import struct
from pathlib import Path

from PySide6.QtCore import Property, QByteArray, QObject, QSize, QUrl, Signal
from PySide6.QtGui import QVector3D
from PySide6.QtQml import qmlRegisterType
from PySide6.QtQuick3D import QQuick3DGeometry, QQuick3DTextureData

from platform_compat import resolve_resource

_MA3_HEADER_STRUCT = struct.Struct("<4sII6f")

# Curated showcase of 12 iconic Marine Aquarium 3 tropical fish species.
# All fish start in the open foreground/upper water directly in front of the camera
# (X in [-92, 92], Y in [0, 52], Z in [-12, 34]) so every species is immediately visible.
_FISH_PRESETS: tuple[dict, ...] = (
    {
        "species": "emperor_angelfish",
        "scale": 0.78,
        "pos": (-48.0, 26.0, 12.0),
        "vel": (16.5, 1.2, -2.0),
        "tailSpeed": 4.8,
        "tailAmp": 1.15,
        "phase": 0.2,
    },
    {
        "species": "regal_tang",
        "scale": 0.76,
        "pos": (46.0, 34.0, 8.0),
        "vel": (-18.5, -1.3, 2.4),
        "tailSpeed": 5.6,
        "tailAmp": 1.25,
        "phase": 1.1,
    },
    {
        "species": "yellow_tang",
        "scale": 0.80,
        "pos": (-76.0, 14.0, 22.0),
        "vel": (19.0, 1.5, -2.6),
        "tailSpeed": 5.9,
        "tailAmp": 1.30,
        "phase": 2.0,
    },
    {
        "species": "percula_clownfish",
        "scale": 0.84,
        "pos": (68.0, 6.0, 22.0),
        "vel": (-14.5, 1.3, -1.6),
        "tailSpeed": 6.6,
        "tailAmp": 1.35,
        "phase": 2.9,
    },
    {
        "species": "percula_clownfish",
        "scale": 0.72,
        "pos": (84.0, 0.0, 16.0),
        "vel": (-13.8, 1.0, 1.8),
        "tailSpeed": 7.0,
        "tailAmp": 1.38,
        "phase": 3.7,
    },
    {
        "species": "longfin_bannerfish",
        "scale": 0.80,
        "pos": (8.0, 44.0, -4.0),
        "vel": (-15.5, -1.1, 2.2),
        "tailSpeed": 4.6,
        "tailAmp": 1.10,
        "phase": 4.4,
    },
    {
        "species": "flame_angelfish",
        "scale": 0.82,
        "pos": (-16.0, 8.0, 28.0),
        "vel": (16.5, 1.3, -1.8),
        "tailSpeed": 6.3,
        "tailAmp": 1.30,
        "phase": 5.1,
    },
    {
        "species": "copperband_butterflyfish",
        "scale": 0.76,
        "pos": (62.0, 20.0, -2.0),
        "vel": (-16.0, 0.9, 2.5),
        "tailSpeed": 5.2,
        "tailAmp": 1.18,
        "phase": 0.7,
    },
    {
        "species": "clown_triggerfish",
        "scale": 0.74,
        "pos": (-82.0, 42.0, -8.0),
        "vel": (17.5, -1.2, 2.0),
        "tailSpeed": 4.8,
        "tailAmp": 1.10,
        "phase": 1.6,
    },
    {
        "species": "powder_blue_tang",
        "scale": 0.76,
        "pos": (18.0, 16.0, -8.0),
        "vel": (18.5, 1.1, 1.8),
        "tailSpeed": 5.7,
        "tailAmp": 1.22,
        "phase": 2.5,
    },
    {
        "species": "royal_gramma",
        "scale": 0.80,
        "pos": (-42.0, 2.0, 18.0),
        "vel": (15.0, 1.5, -1.4),
        "tailSpeed": 6.8,
        "tailAmp": 1.32,
        "phase": 4.1,
    },
    {
        "species": "blue_damselfish",
        "scale": 0.76,
        "pos": (32.0, 50.0, 16.0),
        "vel": (-20.0, -1.0, -1.8),
        "tailSpeed": 7.2,
        "tailAmp": 1.35,
        "phase": 4.9,
    },
)


def _normalize(x: float, y: float, z: float) -> tuple[float, float, float]:
    length = math.sqrt(x * x + y * y + z * z)
    if length < 1e-6:
        return (0.0, 1.0, 0.0)
    return (x / length, y / length, z / length)


def _configure_standard_attributes(geom: QQuick3DGeometry) -> None:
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
    geom.setBounds(QVector3D(min_x, min_y, min_z), QVector3D(max_x, max_y, max_z))
    _configure_standard_attributes(geom)
    geom.update()


class MA3MeshGeometry(QQuick3DGeometry):
    """Fast binary loader for extracted Marine Aquarium 3 ('MA3M') meshes."""

    meshSourceChanged = Signal()
    geometryStatsChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._mesh_source = ""
        self._vertex_count = 0
        self._triangle_count = 0

    def _get_mesh_source(self) -> str:
        return self._mesh_source

    def _set_mesh_source(self, source: str) -> None:
        normalized = str(source or "").strip()
        if normalized == self._mesh_source:
            return
        self._mesh_source = normalized
        self.meshSourceChanged.emit()
        self._load_binary_mesh()

    meshSource = Property(
        str, _get_mesh_source, _set_mesh_source, notify=meshSourceChanged
    )

    def _get_vertex_count(self) -> int:
        return self._vertex_count

    def _get_triangle_count(self) -> int:
        return self._triangle_count

    vertexCount = Property(int, _get_vertex_count, notify=geometryStatsChanged)
    triangleCount = Property(int, _get_triangle_count, notify=geometryStatsChanged)

    def _resolve_path(self) -> Path | None:
        if not self._mesh_source:
            return None
        if self._mesh_source.startswith("file://"):
            local = QUrl(self._mesh_source).toLocalFile()
            return Path(local) if local else None
        return Path(self._mesh_source)

    def _load_binary_mesh(self) -> None:
        self.clear()
        self._vertex_count = 0
        self._triangle_count = 0

        path = self._resolve_path()
        if path is None or not path.is_file():
            self.geometryStatsChanged.emit()
            self.update()
            return

        try:
            raw = path.read_bytes()
        except OSError:
            self.geometryStatsChanged.emit()
            self.update()
            return

        if len(raw) < _MA3_HEADER_STRUCT.size:
            self.geometryStatsChanged.emit()
            self.update()
            return

        magic, n_verts, n_indices, min_x, min_y, min_z, max_x, max_y, max_z = (
            _MA3_HEADER_STRUCT.unpack_from(raw, 0)
        )
        v_bytes = n_verts * 32
        i_bytes = n_indices * 4
        if (
            magic != b"MA3M"
            or n_verts == 0
            or n_indices == 0
            or len(raw) < _MA3_HEADER_STRUCT.size + v_bytes + i_bytes
        ):
            self.geometryStatsChanged.emit()
            self.update()
            return

        v_start = _MA3_HEADER_STRUCT.size
        i_start = v_start + v_bytes
        self.setVertexData(QByteArray(raw[v_start:i_start]))
        self.setIndexData(QByteArray(raw[i_start : i_start + i_bytes]))
        self.setBounds(QVector3D(min_x, min_y, min_z), QVector3D(max_x, max_y, max_z))
        _configure_standard_attributes(self)
        self._vertex_count = n_verts
        self._triangle_count = n_indices // 3
        self.geometryStatsChanged.emit()
        self.update()


class MA3AssetCatalog(QObject):
    """Exposes extracted MA3 coral reef meshes, textures, and curated fish roster."""

    catalogChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._has_extracted_assets = False
        self._tank_meshes: list[dict] = []
        self._fish_list: list[dict] = []
        self._starfish: dict = {}
        self._caustics_texture_url = ""
        self._bubbles_texture_url = ""
        self._load_manifest()

    @staticmethod
    def _file_url(path: Path) -> str:
        return QUrl.fromLocalFile(str(path.resolve())).toString()

    def _load_manifest(self) -> None:
        manifest_path = resolve_resource("assets", "extracted", "manifest.json")
        if not manifest_path.is_file():
            return

        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return

        base_dir = manifest_path.parent
        caustics_rel = str(data.get("caustics_texture", "")).strip()
        bubbles_rel = str(data.get("bubbles_texture", "")).strip()
        caustics_path = base_dir / caustics_rel if caustics_rel else Path()
        bubbles_path = base_dir / bubbles_rel if bubbles_rel else Path()
        if caustics_path.is_file():
            self._caustics_texture_url = self._file_url(caustics_path)
        if bubbles_path.is_file():
            self._bubbles_texture_url = self._file_url(bubbles_path)

        tank_items: list[dict] = []
        for entry in data.get("tank_meshes", []):
            mesh_path = base_dir / str(entry.get("file", ""))
            tex_rel = str(entry.get("texture", ""))
            tex_path = base_dir / tex_rel if tex_rel else Path()
            if not mesh_path.is_file() or not tex_path.is_file():
                continue
            tank_items.append(
                {
                    "prop": str(entry.get("prop", "")),
                    "meshPath": str(mesh_path.resolve()),
                    "textureUrl": self._file_url(tex_path),
                    "alphaCutout": bool(entry.get("alpha_cutout", True)),
                }
            )

        star_raw = data.get("starfish")
        if isinstance(star_raw, dict):
            star_mesh = base_dir / str(star_raw.get("file", ""))
            star_tex = base_dir / str(star_raw.get("texture", ""))
            if star_mesh.is_file() and star_tex.is_file():
                self._starfish = {
                    "available": True,
                    "meshPath": str(star_mesh.resolve()),
                    "textureUrl": self._file_url(star_tex),
                }

        fish_dict = data.get("fish", {})
        fish_items: list[dict] = []
        if isinstance(fish_dict, dict):
            for preset in _FISH_PRESETS:
                species = preset["species"]
                info = fish_dict.get(species)
                if not isinstance(info, dict):
                    continue
                mesh_path = base_dir / str(info.get("file", ""))
                tex_path = base_dir / str(info.get("texture", ""))
                if not mesh_path.is_file() or not tex_path.is_file():
                    continue
                bmin = info.get("bounds_min", [0.0, 0.0, -14.0])
                bmax = info.get("bounds_max", [0.0, 0.0, 14.0])
                half_len = max(8.0, 0.5 * (float(bmax[2]) - float(bmin[2])))
                px, py, pz = preset["pos"]
                vx, vy, vz = preset["vel"]
                fish_items.append(
                    {
                        "species": species,
                        "meshPath": str(mesh_path.resolve()),
                        "textureUrl": self._file_url(tex_path),
                        "scale": float(preset["scale"]),
                        "x": float(px),
                        "y": float(py),
                        "z": float(pz),
                        "vx": float(vx),
                        "vy": float(vy),
                        "vz": float(vz),
                        "tailSpeed": float(preset["tailSpeed"]),
                        "tailAmp": float(preset["tailAmp"]),
                        "phase": float(preset["phase"]),
                        "bodyHalfLen": half_len,
                    }
                )

        if tank_items and fish_items and self._caustics_texture_url:
            self._tank_meshes = tank_items
            self._fish_list = fish_items
            self._has_extracted_assets = True

    def _get_has_extracted_assets(self) -> bool:
        return self._has_extracted_assets

    def _get_tank_meshes(self) -> list[dict]:
        return self._tank_meshes

    def _get_fish_list(self) -> list[dict]:
        return self._fish_list

    def _get_starfish(self) -> dict:
        return self._starfish

    def _get_caustics_texture_url(self) -> str:
        return self._caustics_texture_url

    def _get_bubbles_texture_url(self) -> str:
        return self._bubbles_texture_url

    hasExtractedAssets = Property(
        bool, _get_has_extracted_assets, notify=catalogChanged
    )
    tankMeshes = Property("QVariantList", _get_tank_meshes, notify=catalogChanged)
    fishList = Property("QVariantList", _get_fish_list, notify=catalogChanged)
    starfish = Property("QVariantMap", _get_starfish, notify=catalogChanged)
    causticsTextureUrl = Property(str, _get_caustics_texture_url, notify=catalogChanged)
    bubblesTextureUrl = Property(str, _get_bubbles_texture_url, notify=catalogChanged)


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
    """Procedural 3D tropical fish mesh fallback (nose at +Z, forked tail at -Z)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        verts: list[tuple[float, float, float, float, float, float, float, float]] = []
        indices: list[int] = []

        z_tail_tip = -22.0
        z_peduncle = -13.0
        z_nose = 18.0
        slices = 18
        radials = 14

        def body_radii(t: float) -> tuple[float, float]:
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
    """Procedural coral-sand floor fallback when extracted assets are absent."""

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
    """Procedural reef mound fallback when extracted assets are absent."""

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


class BubbleQuadGeometry(QQuick3DGeometry):
    """Unit camera-facing billboard quad for instanced aerator bubble plume."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        verts = [
            (-1.0, -1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0),
            (1.0, -1.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0),
            (1.0, 1.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0),
            (-1.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 1.0),
        ]
        indices = [0, 1, 2, 0, 2, 3]
        _upload_mesh(self, verts, indices)
        # Wide bounds covering the entire rising aerator plume so QtQuick3D never culls it
        self.setBounds(QVector3D(-48.0, -12.0, -48.0), QVector3D(48.0, 300.0, 48.0))
        self.update()


class BubbleMistQuadGeometry(QQuick3DGeometry):
    """Vertical billboard quad for the soft aerated mist core inside the bubble plume."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        # Spans width 24 (-12..+12) and height 128 (0..128) in local nozzle space
        verts = [
            (-12.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0),
            (12.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0),
            (12.0, 128.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0),
            (-12.0, 128.0, 0.0, 0.0, 0.0, 1.0, 0.0, 1.0),
        ]
        indices = [0, 1, 2, 0, 2, 3]
        _upload_mesh(self, verts, indices)
        self.setBounds(QVector3D(-24.0, -4.0, -24.0), QVector3D(24.0, 140.0, 24.0))
        self.update()


class BubbleTextureData(QQuick3DTextureData):
    """Procedural 64x64 RGBA8 high-contrast glossy glass bubble sprite texture."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        size = 64
        buf = bytearray(size * size * 4)
        idx = 0
        for py in range(size):
            # Bottom-up (row 0 = bottom, row size-1 = top) matching QtQuick3D UV0
            ny = ((py + 0.5) / size) * 2.0 - 1.0
            for px in range(size):
                nx = ((px + 0.5) / size) * 2.0 - 1.0
                r = math.hypot(nx, ny)
                if r >= 1.0:
                    idx += 4
                    continue

                edge = max(0.0, min(1.0, (1.0 - r) / 0.14))
                rim = max(0.0, min(1.0, (r - 0.50) / 0.40)) ** 1.85
                d_spec = math.hypot(nx + 0.32, ny - 0.34)
                spec = math.exp(-((d_spec / 0.21) ** 2.0))
                d_pin = math.hypot(nx + 0.34, ny - 0.36)
                pin = math.exp(-((d_pin / 0.09) ** 2.0))
                d_ref = math.hypot(nx - 0.24, ny + 0.32)
                refract = math.exp(-((d_ref / 0.30) ** 2.0)) * 0.45

                # Luminous cyan-white glass bubble that pops crisply against cobalt water
                lum_r = min(
                    1.0, 0.55 + 0.40 * rim + 0.50 * spec + 0.35 * pin + 0.22 * refract
                )
                lum_g = min(
                    1.0, 0.84 + 0.16 * rim + 0.20 * spec + 0.20 * pin + 0.14 * refract
                )
                lum_b = 1.0
                alpha = min(
                    1.0,
                    (0.20 + 0.72 * rim + 0.92 * spec + 0.28 * refract) * edge,
                )

                buf[idx] = int(lum_r * 255)
                buf[idx + 1] = int(lum_g * 255)
                buf[idx + 2] = int(lum_b * 255)
                buf[idx + 3] = int(alpha * 255)
                idx += 4

        self.setSize(QSize(size, size))
        self.setFormat(QQuick3DTextureData.Format.RGBA8)
        self.setHasTransparency(True)
        self.setTextureData(QByteArray(bytes(buf)))


class BubbleMistTextureData(QQuick3DTextureData):
    """Procedural 64x128 RGBA8 inverted-cone aerated mist veil behind the bubbles."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        w, h = 64, 128
        buf = bytearray(w * h * 4)
        idx = 0
        for py in range(h):
            # v = 0 at nozzle bottom, v = 1 at water surface top
            v = (py + 0.5) / h
            # Inverted-cone sigma grows smoothly from tight jet (0.12) to soft upper plume (0.44)
            sigma = 0.12 + 0.32 * (v**0.82)
            # Soft emergence at bottom rock crevice
            v_env = min(1.0, v / 0.08) * (1.0 - 0.18 * v)
            for px in range(w):
                u = ((px + 0.5) / w) * 2.0 - 1.0
                gauss = math.exp(-0.5 * ((u / sigma) ** 2.0))
                alpha = min(1.0, gauss * v_env * 0.20)
                buf[idx] = 178
                buf[idx + 1] = 232
                buf[idx + 2] = 255
                buf[idx + 3] = int(alpha * 255)
                idx += 4

        self.setSize(QSize(w, h))
        self.setFormat(QQuick3DTextureData.Format.RGBA8)
        self.setHasTransparency(True)
        self.setTextureData(QByteArray(bytes(buf)))


class BubblePlumeCatalog(QObject):
    """Deterministic 240-bubble aerator plume dataset for QQuick3DInstancing."""

    instancesChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._instances = self._generate_instances(240)

    @staticmethod
    def _generate_instances(count: int) -> list[dict]:
        rng = random.Random(20090324)
        items: list[dict] = []
        for i in range(count):
            # Evenly stratified vertical phases so the jet has zero gaps
            phase = (i / count + rng.uniform(-0.35, 0.35) / count) % 1.0
            angle = rng.uniform(0.0, math.tau)
            wobble_freq = rng.uniform(2.2, 5.6)
            tier_roll = rng.random()

            if tier_roll < 0.60:
                # Fine aerated micro-bubbles clustered tightly along the central jet
                radius = rng.uniform(0.36, 0.62)
                speed = rng.uniform(24.0, 36.0)
                radial_frac = rng.random() ** 1.30
                wobble_amp = rng.uniform(0.35, 0.80)
                alpha = rng.uniform(0.46, 0.68)
                tint = (0.76, 0.94, 1.0)
            elif tier_roll < 0.88:
                # Crisp sparkling small bubbles
                radius = rng.uniform(0.62, 0.94)
                speed = rng.uniform(32.0, 44.0)
                radial_frac = rng.random() ** 0.95
                wobble_amp = rng.uniform(0.55, 1.15)
                alpha = rng.uniform(0.72, 0.88)
                tint = (0.88, 0.98, 1.0)
            else:
                # Bright medium glossy highlight bubbles rising faster via buoyancy
                radius = rng.uniform(0.96, 1.36)
                speed = rng.uniform(38.0, 52.0)
                radial_frac = rng.random() ** 0.78
                wobble_amp = rng.uniform(0.75, 1.45)
                alpha = rng.uniform(0.88, 0.98)
                tint = (1.0, 1.0, 1.0)

            items.append(
                {
                    "phase": round(phase, 5),
                    "speed": round(speed, 3),
                    "radius": round(radius, 4),
                    "angle": round(angle, 4),
                    "radialFrac": round(radial_frac, 4),
                    "wobbleFreq": round(wobble_freq, 4),
                    "wobbleAmp": round(wobble_amp, 4),
                    "r": tint[0],
                    "g": tint[1],
                    "b": tint[2],
                    "alpha": round(alpha, 4),
                }
            )
        return items

    def _get_instances(self) -> list[dict]:
        return self._instances

    instances = Property("QVariantList", _get_instances, notify=instancesChanged)


def register_quick3d_types() -> None:
    """Register MA3 mesh loader, asset catalog, bubble plume, and fallback 3D types."""
    qmlRegisterType(MA3MeshGeometry, "AquaLumbar3D", 1, 0, "MA3MeshGeometry")
    qmlRegisterType(MA3AssetCatalog, "AquaLumbar3D", 1, 0, "MA3AssetCatalog")
    qmlRegisterType(FishGeometry, "AquaLumbar3D", 1, 0, "FishGeometry")
    qmlRegisterType(SeabedGeometry, "AquaLumbar3D", 1, 0, "SeabedGeometry")
    qmlRegisterType(CoralReefGeometry, "AquaLumbar3D", 1, 0, "CoralReefGeometry")
    qmlRegisterType(BubbleQuadGeometry, "AquaLumbar3D", 1, 0, "BubbleQuadGeometry")
    qmlRegisterType(
        BubbleMistQuadGeometry, "AquaLumbar3D", 1, 0, "BubbleMistQuadGeometry"
    )
    qmlRegisterType(BubbleTextureData, "AquaLumbar3D", 1, 0, "BubbleTextureData")
    qmlRegisterType(
        BubbleMistTextureData, "AquaLumbar3D", 1, 0, "BubbleMistTextureData"
    )
    qmlRegisterType(BubblePlumeCatalog, "AquaLumbar3D", 1, 0, "BubblePlumeCatalog")
