"""3D aquarium geometries (extracted MA3 meshes + procedural fallback) for Qt Quick 3D."""

from __future__ import annotations

import json
import math
import random
import struct
from pathlib import Path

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

# 8 additional MA3 species unlocked in multi-monitor panoramic mode so fish populate
# left/right extended reef wings and swim continuously across monitor seams.
_PANORAMA_EXTRA_FISH: tuple[dict, ...] = (
    {
        "species": "queen_angelfish",
        "scale": 0.80,
        "pos": (-168.0, 32.0, 14.0),
        "vel": (17.5, -1.2, -1.8),
        "tailSpeed": 5.0,
        "tailAmp": 1.12,
        "phase": 0.6,
    },
    {
        "species": "picasso_triggerfish",
        "scale": 0.74,
        "pos": (174.0, 26.0, 8.0),
        "vel": (-18.0, 1.1, 2.0),
        "tailSpeed": 4.9,
        "tailAmp": 1.08,
        "phase": 1.5,
    },
    {
        "species": "achilles_tang",
        "scale": 0.74,
        "pos": (-215.0, 14.0, 20.0),
        "vel": (19.5, 1.4, -2.2),
        "tailSpeed": 5.8,
        "tailAmp": 1.24,
        "phase": 2.4,
    },
    {
        "species": "purple_tang",
        "scale": 0.78,
        "pos": (212.0, 42.0, 10.0),
        "vel": (-19.0, -1.3, 1.6),
        "tailSpeed": 5.7,
        "tailAmp": 1.22,
        "phase": 3.2,
    },
    {
        "species": "french_angelfish",
        "scale": 0.76,
        "pos": (-132.0, 48.0, -4.0),
        "vel": (16.0, -0.9, 2.1),
        "tailSpeed": 4.7,
        "tailAmp": 1.06,
        "phase": 4.0,
    },
    {
        "species": "regal_angelfish",
        "scale": 0.78,
        "pos": (136.0, 10.0, 24.0),
        "vel": (-16.5, 1.2, -1.9),
        "tailSpeed": 5.1,
        "tailAmp": 1.14,
        "phase": 4.8,
    },
    {
        "species": "blue_ring_angelfish",
        "scale": 0.76,
        "pos": (-245.0, 38.0, 4.0),
        "vel": (17.0, -1.0, 1.8),
        "tailSpeed": 4.8,
        "tailAmp": 1.10,
        "phase": 5.5,
    },
    {
        "species": "threadfin_butterflyfish",
        "scale": 0.76,
        "pos": (244.0, 18.0, 16.0),
        "vel": (-17.5, 1.1, -2.0),
        "tailSpeed": 5.4,
        "tailAmp": 1.18,
        "phase": 0.9,
    },
)

# Lateral reef & sand extension wings activated ONLY in multi-monitor panoramic mode.
# Format: (source_prop_name, offset_x, offset_y, offset_z, scale_x, scale_y, scale_z)
_PANORAMA_WING_PLACEMENTS: tuple[
    tuple[str, float, float, float, float, float, float], ...
] = (
    # Seamless mirrored coral-sand seabed & front gravel strip spanning X in [-620, +620]
    ("floorfront", -398.0, 0.0, 0.0, -1.0, 1.0, 1.0),
    ("floorfront", 398.0, 0.0, 0.0, -1.0, 1.0, 1.0),
    ("floor15top", -460.0, 0.0, 0.0, -1.0, 1.0, 1.0),
    ("floor15top", 460.0, 0.0, 0.0, -1.0, 1.0, 1.0),
    # Left panoramic reef wing (X ~ [-430, -195]) — organic asymmetric arrangement
    ("rockright", -395.0, 0.0, -4.0, 1.0, 1.0, 1.0),
    ("rockrightcap", -395.0, 0.0, -4.0, 1.0, 1.0, 1.0),
    ("anemone", -405.0, 0.0, -6.0, 1.0, 1.0, 1.0),
    ("gorgonia", -425.0, -2.0, -4.0, 1.0, 1.0, 1.0),
    ("touchmenot", -460.0, 0.0, -8.0, 1.0, 1.0, 1.0),
    ("elkhorn", -365.0, -4.0, -10.0, 1.0, 0.92, 1.0),
    ("barnacles", -345.0, 0.0, -10.0, 1.0, 1.0, 1.0),
    ("clam1", -315.0, 0.0, -4.0, 1.0, 1.0, 1.0),
    ("elephantear6", -505.0, -2.0, -6.0, 1.0, 0.95, 1.0),
    # Right panoramic reef wing (X ~ [+195, +430]) — distinct coral grouping from left wing
    ("cave", 335.0, 0.0, -8.0, 1.0, 0.96, 1.0),
    ("caveback", 335.0, 0.0, -8.0, 1.0, 0.96, 1.0),
    ("whitecoral", 340.0, 0.0, -6.0, 1.0, 1.0, 1.0),
    ("greencarpet3", 340.0, 0.0, -6.0, 1.0, 1.0, 1.0),
    ("seafan2", 415.0, 0.0, -4.0, 1.0, 1.0, 1.0),
    ("distance", 510.0, 0.0, -4.0, 1.0, 1.0, 1.0),
    ("transluccoral", 265.0, 0.0, -6.0, 1.0, 1.0, 1.0),
    ("fingercoral", 195.0, 0.0, -4.0, 1.0, 1.0, 1.0),
)

# Per-prop linear albedo & caustic weighting so pale corals/sand never turn chalky white
# while dark rocks, crevices, elkhorn, anemones, and clams keep rich MA3 color depth.
# Format: prop_name -> (albedo_gain, caustic_scale)
_REEF_PROP_TUNING: dict[str, tuple[float, float]] = {
    # Pale/high-value corals: restrain highlight lift so sculptural folds stay clear
    "whitecoral": (0.84, 0.60),
    "elephantear6": (0.84, 0.62),
    "jellyblob": (0.86, 0.65),
    "transluccoral": (0.88, 0.68),
    # Foreground & top coral-gravel bed: crisp warm pebbles with lively dappled caustics
    "floor15top": (0.88, 1.05),
    "floorfront": (0.88, 0.95),
    # Rocks & cave recesses: deep sculptural contrast with restrained dappled caustics
    "cave": (0.96, 0.85),
    "caveback": (0.94, 0.70),
    "cavefloor": (0.94, 0.85),
    "elkrock": (0.96, 0.82),
    "rockright": (0.96, 0.82),
    "rockrightcap": (0.94, 0.80),
    "distance": (0.92, 0.75),
    "barnacles": (0.94, 0.80),
    # Vivid centerpiece corals, anemones, sea fans & giant clam
    "elkhorn": (1.06, 0.78),
    "anemone": (1.04, 0.78),
    "touchmenot": (1.00, 0.78),
    "greencarpet3": (1.04, 0.82),
    "greencarpetrockt": (0.98, 0.80),
    "greenleather": (1.00, 0.80),
    "clam1": (1.06, 0.82),
    "gorgonia": (1.04, 0.75),
    "seafan2": (1.02, 0.75),
    "fingercoral": (1.04, 0.78),
    "fingercoralsurround": (0.98, 0.78),
    "midmushroomsfront": (1.02, 0.80),
    "midmushroomsrear": (0.98, 0.75),
    "featherduster": (1.02, 0.78),
}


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
        self._panorama_wing_meshes: list[dict] = []
        self._fish_list: list[dict] = []
        self._panorama_fish_list: list[dict] = []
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
            prop_name = str(entry.get("prop", ""))
            albedo_gain, caustic_scale = _REEF_PROP_TUNING.get(prop_name, (0.96, 0.80))
            tank_items.append(
                {
                    "prop": prop_name,
                    "meshPath": str(mesh_path.resolve()),
                    "textureUrl": self._file_url(tex_path),
                    "alphaCutout": bool(entry.get("alpha_cutout", True)),
                    "albedoGain": albedo_gain,
                    "causticScale": caustic_scale,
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

        def _build_fish_entries(presets: tuple[dict, ...]) -> list[dict]:
            built: list[dict] = []
            if not isinstance(fish_dict, dict):
                return built
            for preset in presets:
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
                built.append(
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
            return built

        fish_items = _build_fish_entries(_FISH_PRESETS)
        panorama_fish = fish_items + _build_fish_entries(_PANORAMA_EXTRA_FISH)

        # Build lateral panorama wing meshes from extracted props (only loaded in multi-monitor mode)
        by_prop: dict[str, list[dict]] = {}
        for item in tank_items:
            by_prop.setdefault(item["prop"], []).append(item)

        wing_items: list[dict] = []
        for prop_name, ox, oy, oz, sx, sy, sz in _PANORAMA_WING_PLACEMENTS:
            for src in by_prop.get(prop_name, ()):
                wing_items.append(
                    {
                        "prop": prop_name,
                        "meshPath": src["meshPath"],
                        "textureUrl": src["textureUrl"],
                        "alphaCutout": src["alphaCutout"],
                        "albedoGain": src["albedoGain"],
                        "causticScale": src["causticScale"],
                        "px": ox,
                        "py": oy,
                        "pz": oz,
                        "sx": sx,
                        "sy": sy,
                        "sz": sz,
                    }
                )

        if tank_items and fish_items and self._caustics_texture_url:
            self._tank_meshes = tank_items
            self._panorama_wing_meshes = wing_items
            self._fish_list = fish_items
            self._panorama_fish_list = panorama_fish
            self._has_extracted_assets = True

    def _get_has_extracted_assets(self) -> bool:
        return self._has_extracted_assets

    def _get_tank_meshes(self) -> list[dict]:
        return self._tank_meshes

    def _get_panorama_wing_meshes(self) -> list[dict]:
        return self._panorama_wing_meshes

    def _get_fish_list(self) -> list[dict]:
        return self._fish_list

    def _get_panorama_fish_list(self) -> list[dict]:
        return self._panorama_fish_list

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
    panoramaWingMeshes = Property(
        "QVariantList", _get_panorama_wing_meshes, notify=catalogChanged
    )
    fishList = Property("QVariantList", _get_fish_list, notify=catalogChanged)
    panoramaFishList = Property(
        "QVariantList", _get_panorama_fish_list, notify=catalogChanged
    )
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
        # Spans width 21 (-10.5..+10.5) and height 128 (0..128) in local nozzle space
        verts = [
            (-10.5, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0),
            (10.5, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0),
            (10.5, 128.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0),
            (-10.5, 128.0, 0.0, 0.0, 0.0, 1.0, 0.0, 1.0),
        ]
        indices = [0, 1, 2, 0, 2, 3]
        _upload_mesh(self, verts, indices)
        self.setBounds(QVector3D(-24.0, -4.0, -24.0), QVector3D(24.0, 140.0, 24.0))
        self.update()


class BubbleTextureData(QQuick3DTextureData):
    """Procedural 64x64 RGBA8 soft-edged translucent glass bubble sprite texture."""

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

                # Smoothstep outer feathering prevents harsh dark/white rings on small bubbles
                t_edge = max(0.0, min(1.0, (1.0 - r) / 0.26))
                edge = t_edge * t_edge * (3.0 - 2.0 * t_edge)

                # Soft curved glass rim + diffused overhead specular catchlight
                rim = max(0.0, min(1.0, (r - 0.44) / 0.44)) ** 2.10
                d_spec = math.hypot(nx + 0.30, ny - 0.32)
                spec = math.exp(-((d_spec / 0.26) ** 2.0))
                d_pin = math.hypot(nx + 0.32, ny - 0.34)
                pin = math.exp(-((d_pin / 0.11) ** 2.0))
                d_ref = math.hypot(nx - 0.22, ny + 0.30)
                refract = math.exp(-((d_ref / 0.34) ** 2.0)) * 0.32

                # Soft sky-aqua translucent bead that blends organically into bright water
                lum_r = min(
                    1.0, 0.62 + 0.26 * rim + 0.36 * spec + 0.24 * pin + 0.14 * refract
                )
                lum_g = min(
                    1.0, 0.86 + 0.12 * rim + 0.16 * spec + 0.14 * pin + 0.10 * refract
                )
                lum_b = 1.0
                alpha = min(
                    1.0,
                    (0.11 + 0.42 * rim + 0.66 * spec + 0.24 * pin + 0.18 * refract)
                    * edge,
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
            # Inverted-cone sigma grows smoothly from tight jet (0.10) to airy upper plume (0.38)
            sigma = 0.10 + 0.28 * (v**0.82)
            # Soft emergence at bottom rock crevice, tapering smoothly near the bright surface
            v_env = min(1.0, v / 0.08) * (1.0 - 0.34 * v)
            for px in range(w):
                u = ((px + 0.5) / w) * 2.0 - 1.0
                gauss = math.exp(-0.5 * ((u / sigma) ** 2.0))
                alpha = min(1.0, gauss * v_env * 0.12)
                buf[idx] = 186
                buf[idx + 1] = 232
                buf[idx + 2] = 255
                buf[idx + 3] = int(alpha * 255)
                idx += 4

        self.setSize(QSize(w, h))
        self.setFormat(QQuick3DTextureData.Format.RGBA8)
        self.setHasTransparency(True)
        self.setTextureData(QByteArray(bytes(buf)))


class BubblePlumeCatalog(QObject):
    """Deterministic 300-bubble fine aerator plume dataset for QQuick3DInstancing."""

    instancesChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._instances = self._generate_instances(300)

    @staticmethod
    def _generate_instances(count: int) -> list[dict]:
        rng = random.Random(20090324)
        items: list[dict] = []
        for i in range(count):
            # Evenly stratified vertical phases so the fine bubble column stays continuous
            phase = (i / count + rng.uniform(-0.35, 0.35) / count) % 1.0
            angle = rng.uniform(0.0, math.tau)
            wobble_freq = rng.uniform(2.2, 5.8)
            tier_roll = rng.random()

            if tier_roll < 0.70:
                # Abundant fine aerated micro-bubbles clustered densely along the central stream
                radius = rng.uniform(0.20, 0.40)
                speed = rng.uniform(24.0, 35.0)
                radial_frac = rng.random() ** 1.45
                wobble_amp = rng.uniform(0.30, 0.70)
                alpha = rng.uniform(0.34, 0.56)
                tint = (0.80, 0.94, 1.0)
            elif tier_roll < 0.94:
                # Delicate small shimmering bubbles weaving through the mid-column
                radius = rng.uniform(0.40, 0.64)
                speed = rng.uniform(31.0, 43.0)
                radial_frac = rng.random() ** 1.05
                wobble_amp = rng.uniform(0.48, 0.98)
                alpha = rng.uniform(0.52, 0.72)
                tint = (0.88, 0.97, 1.0)
            else:
                # Occasional soft translucent medium bubbles rising faster via buoyancy
                radius = rng.uniform(0.64, 0.88)
                speed = rng.uniform(38.0, 50.0)
                radial_frac = rng.random() ** 0.85
                wobble_amp = rng.uniform(0.65, 1.25)
                alpha = rng.uniform(0.64, 0.82)
                tint = (0.95, 0.99, 1.0)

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


_FALLBACK_FISH_PRESETS: tuple[dict, ...] = (
    {
        "x": -120.0,
        "y": 24.0,
        "z": 18.0,
        "vx": 54.0,
        "vy": 3.0,
        "vz": -8.0,
        "phase": 0.2,
        "isSmall": False,
    },
    {
        "x": 140.0,
        "y": 42.0,
        "z": 5.0,
        "vx": -62.0,
        "vy": -4.0,
        "vz": 10.0,
        "phase": 1.1,
        "isSmall": False,
    },
    {
        "x": -45.0,
        "y": -8.0,
        "z": 48.0,
        "vx": 46.0,
        "vy": 5.0,
        "vz": -6.0,
        "phase": 2.3,
        "isSmall": False,
    },
    {
        "x": -82.0,
        "y": -22.0,
        "z": 32.0,
        "vx": 44.0,
        "vy": -3.0,
        "vz": 8.0,
        "phase": 3.1,
        "isSmall": False,
    },
    {
        "x": 175.0,
        "y": 8.0,
        "z": -24.0,
        "vx": -55.0,
        "vy": 4.0,
        "vz": 12.0,
        "phase": 4.0,
        "isSmall": False,
    },
    {
        "x": -165.0,
        "y": -32.0,
        "z": -10.0,
        "vx": 50.0,
        "vy": 6.0,
        "vz": -10.0,
        "phase": 4.9,
        "isSmall": False,
    },
    {
        "x": 55.0,
        "y": 66.0,
        "z": -85.0,
        "vx": -48.0,
        "vy": -2.0,
        "vz": -14.0,
        "phase": 5.4,
        "isSmall": False,
    },
    {
        "x": -195.0,
        "y": 58.0,
        "z": -115.0,
        "vx": 45.0,
        "vy": -5.0,
        "vz": 14.0,
        "phase": 0.8,
        "isSmall": False,
    },
    {
        "x": 95.0,
        "y": 12.0,
        "z": -145.0,
        "vx": -42.0,
        "vy": 4.0,
        "vz": 11.0,
        "phase": 1.9,
        "isSmall": False,
    },
    {
        "x": 180.0,
        "y": -28.0,
        "z": -90.0,
        "vx": -48.0,
        "vy": 3.0,
        "vz": -9.0,
        "phase": 2.7,
        "isSmall": False,
    },
    {
        "x": -20.0,
        "y": 52.0,
        "z": -42.0,
        "vx": 66.0,
        "vy": 2.0,
        "vz": 5.0,
        "phase": 0.4,
        "isSmall": True,
    },
    {
        "x": -42.0,
        "y": 44.0,
        "z": -56.0,
        "vx": 68.0,
        "vy": -2.0,
        "vz": 6.0,
        "phase": 1.4,
        "isSmall": True,
    },
)

_MA3_OBSTACLES: tuple[tuple[float, float, float, float], ...] = (
    (-42.0, -12.0, -32.0, 34.0),
    (28.0, 26.0, -52.0, 34.0),
    (118.0, -10.0, -42.0, 36.0),
    (-148.0, -6.0, -56.0, 34.0),
    (-280.0, -8.0, -44.0, 36.0),
    (295.0, -6.0, -44.0, 36.0),
)

_FALLBACK_OBSTACLES: tuple[tuple[float, float, float, float], ...] = (
    (-215.0, -90.0, -115.0, 78.0),
    (225.0, -88.0, -100.0, 80.0),
    (-135.0, -95.0, -215.0, 72.0),
    (145.0, -95.0, -205.0, 72.0),
)


class AquariumWorldState(QObject):
    """Single shared 3D aquarium world clock, fish/bubble simulation, and off-axis frustum solver.

    Shared across all display View3D instances so fish swim seamlessly across monitor borders
    and all screens remain phase-locked in animation time, caustics, camera motion, and bubbles.
    """

    frameUpdated = Signal()
    topologyChanged = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._elapsed = 0.0
        self._is_multi_monitor = False
        self._topology_revision = 0
        self._vx_min = 0.0
        self._vy_min = 0.0
        self._vw = 1920.0
        self._vh = 1080.0
        self._ref_h = 1080.0
        self._fish_x_bound = 116.0

        self._catalog = MA3AssetCatalog(self)
        self._use_extracted = self._catalog.hasExtractedAssets
        self._bubble_catalog = BubblePlumeCatalog(self)

        self._fish_sim: list[dict] = []
        self._bubble_sim: list[dict] = []
        self._fish_transforms: list[float] = []
        self._bubble_transforms: list[float] = []
        self._camera_pos = QVector3D(0.0, 20.0, 248.0)
        self._camera_yaw = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_tick)

        self._rebuild_simulation()

    def configure_topology(
        self,
        screen_rects: list[tuple[float, float, float, float]],
        *,
        multi_monitor: bool,
    ) -> None:
        """Compute virtual desktop bounding box from active QScreen logical geometries."""
        valid = [
            (float(x), float(y), max(1.0, float(w)), max(1.0, float(h)))
            for x, y, w, h in screen_rects
            if w > 0 and h > 0
        ]
        prev_multi = self._is_multi_monitor
        if multi_monitor and len(valid) >= 2:
            self._vx_min = min(r[0] for r in valid)
            self._vy_min = min(r[1] for r in valid)
            vx_max = max(r[0] + r[2] for r in valid)
            vy_max = max(r[1] + r[3] for r in valid)
            self._vw = max(1.0, vx_max - self._vx_min)
            self._vh = max(1.0, vy_max - self._vy_min)
            # Reference single-screen height keeps vertical reef scale identical to single-screen
            self._ref_h = max(r[3] for r in valid)
            self._is_multi_monitor = True

            # Derive panoramic horizontal swimming span from total virtual aspect ratio.
            # Pull panoramic camera slightly farther back (Z=274, fov_y=25 deg) to keep
            # identical vertical framing while reducing edge magnification on low-res props.
            fov_y = 25.0 if self._use_extracted else 46.0
            cam_z = 274.0 if self._use_extracted else 365.0
            half_h_at_zero = (
                cam_z
                * math.tan(math.radians(fov_y * 0.5))
                * (self._vh / max(1.0, self._ref_h))
            )
            half_w_at_zero = half_h_at_zero * (self._vw / max(1.0, self._vh))
            self._fish_x_bound = (
                max(150.0, min(360.0, half_w_at_zero * 1.05))
                if self._use_extracted
                else max(240.0, min(520.0, half_w_at_zero * 0.95))
            )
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
            self._fish_x_bound = 116.0 if self._use_extracted else 235.0

        if prev_multi != self._is_multi_monitor or not self._fish_sim:
            self._rebuild_simulation()
        else:
            self._update_camera()
            self._pack_transforms()
        self._topology_revision += 1
        self.topologyChanged.emit()
        self.frameUpdated.emit()

    def set_running(self, running: bool) -> None:
        if running:
            if not self._timer.isActive():
                self._timer.start()
        elif self._timer.isActive():
            self._timer.stop()

    def _rebuild_simulation(self) -> None:
        if self._use_extracted:
            presets = (
                self._catalog.panoramaFishList
                if self._is_multi_monitor
                else self._catalog.fishList
            )
            self._fish_sim = [
                {
                    "x": float(s["x"]),
                    "y": float(s["y"]),
                    "z": float(s["z"]),
                    "vx": float(s["vx"]),
                    "vy": float(s["vy"]),
                    "vz": float(s["vz"]),
                    "phase": float(s["phase"]),
                    "isSmall": s["species"] in ("blue_damselfish", "royal_gramma"),
                    "yaw": math.degrees(math.atan2(float(s["vx"]), float(s["vz"]))),
                    "pitch": 0.0,
                    "roll": 0.0,
                }
                for s in presets
            ]
        else:
            self._fish_sim = [
                {
                    "x": float(s["x"]),
                    "y": float(s["y"]),
                    "z": float(s["z"]),
                    "vx": float(s["vx"]),
                    "vy": float(s["vy"]),
                    "vz": float(s["vz"]),
                    "phase": float(s["phase"]),
                    "isSmall": bool(s["isSmall"]),
                    "yaw": math.degrees(math.atan2(float(s["vx"]), float(s["vz"]))),
                    "pitch": 0.0,
                    "roll": 0.0,
                }
                for s in _FALLBACK_FISH_PRESETS
            ]

        self._bubble_sim = [
            {
                "h": float(item["phase"]),
                "speed": float(item["speed"]),
                "radius": float(item["radius"]),
                "angle": float(item["angle"]),
                "radialFrac": float(item["radialFrac"]),
                "wobbleFreq": float(item["wobbleFreq"]),
                "wobbleAmp": float(item["wobbleAmp"]),
            }
            for item in self._bubble_catalog.instances
        ]
        self._update_camera()
        self._pack_transforms()

    def _update_camera(self) -> None:
        t = self._elapsed
        if self._use_extracted:
            if self._is_multi_monitor:
                # Pure coplanar horizontal drift (yaw=0) preserves pixel-exact off-axis seam alignment;
                # slightly deeper camera Z (274) avoids over-magnifying foreground textures across wide displays
                pan_x = math.sin(t * 0.065) * 24.0
                bob_y = 20.0 + math.cos(t * 0.12) * 1.2
                self._camera_pos = QVector3D(pan_x, bob_y, 274.0)
                self._camera_yaw = 0.0
            else:
                pan_x = math.sin(t * 0.085) * 38.0
                bob_y = 20.0 + math.cos(t * 0.14) * 1.4
                self._camera_pos = QVector3D(pan_x, bob_y, 248.0)
                self._camera_yaw = math.sin(t * 0.085) * -1.6
        else:
            pan_x = math.sin(t * 0.14) * (10.0 if self._is_multi_monitor else 14.0)
            bob_y = 14.0 + math.cos(t * 0.18) * 3.0
            self._camera_pos = QVector3D(
                pan_x, bob_y, 365.0 if self._is_multi_monitor else 345.0
            )
            self._camera_yaw = (
                0.0 if self._is_multi_monitor else math.sin(t * 0.10) * 1.4
            )

    def _pack_transforms(self) -> None:
        f_flat: list[float] = []
        for f in self._fish_sim:
            f_flat.extend((f["x"], f["y"], f["z"], f["pitch"], f["yaw"], f["roll"]))
        self._fish_transforms = f_flat

        plume_h = 128.0 if self._use_extracted else 280.0
        base_r = 1.4 if self._use_extracted else 3.6
        top_r = 8.4 if self._use_extracted else 20.0
        sz_scale = 1.0 if self._use_extracted else 1.85
        t = self._elapsed

        b_flat: list[float] = []
        for bs in self._bubble_sim:
            h = bs["h"]
            cone_r = base_r + (top_r - base_r) * (h**0.82)
            rad_dist = bs["radialFrac"] * cone_r
            ang = bs["angle"] + h * 1.15
            sway_scale = 0.30 + 0.85 * h
            wob_x = (
                math.sin(t * bs["wobbleFreq"] + bs["angle"] * 3.1 + h * 7.0)
                * bs["wobbleAmp"]
                * sway_scale
            )
            wob_z = (
                math.cos(t * (bs["wobbleFreq"] * 0.82) + bs["angle"] * 2.3 + h * 5.8)
                * bs["wobbleAmp"]
                * sway_scale
                * 0.6
            )
            sc = bs["radius"] * sz_scale * (0.86 + 0.18 * h)
            b_flat.extend(
                (
                    math.cos(ang) * rad_dist + wob_x,
                    h * plume_h,
                    math.sin(ang) * rad_dist * 0.65 + wob_z,
                    sc,
                )
            )
        self._bubble_transforms = b_flat

    def _on_tick(self) -> None:
        self.step(0.033)

    @Slot(float)
    def step(self, dt: float) -> None:
        """Advance shared clock, fish school, and single global bubble plume by dt seconds."""
        self._elapsed += dt
        t = self._elapsed

        obstacles = _MA3_OBSTACLES if self._use_extracted else _FALLBACK_OBSTACLES
        x_bound = self._fish_x_bound
        y_top = 56.0 if self._use_extracted else 96.0
        y_bot = -4.0 if self._use_extracted else -68.0
        z_front = 38.0 if self._use_extracted else 78.0
        z_back = -18.0 if self._use_extracted else -205.0
        wander = 4.6 if self._use_extracted else 10.0
        sep_r = 22.0 if self._use_extracted else 42.0
        max_vy = 7.5 if self._use_extracted else 18.0

        fs = self._fish_sim
        n_fish = len(fs)
        for i in range(n_fish):
            f = fs[i]
            ph = f["phase"]
            ax = math.sin(t * 0.42 + ph * 2.1) * wander
            ay = math.cos(t * 0.58 + ph * 1.7) * (wander * 0.65)
            az = math.sin(t * 0.36 + ph * 1.3) * (wander * 0.75)

            if f["x"] > x_bound:
                ax -= (f["x"] - x_bound) * 1.35
            elif f["x"] < -x_bound:
                ax += (-x_bound - f["x"]) * 1.35
            if f["y"] > y_top:
                ay -= (f["y"] - y_top) * 1.55
            elif f["y"] < y_bot:
                ay += (y_bot - f["y"]) * 1.85
            if f["z"] > z_front:
                az -= (f["z"] - z_front) * 1.75
            elif f["z"] < z_back:
                az += (z_back - f["z"]) * 1.65

            for ox, oy, oz, orad in obstacles:
                dx = f["x"] - ox
                dy = f["y"] - oy
                dz = f["z"] - oz
                dist = math.sqrt(dx * dx + dy * dy + dz * dz)
                if 0.5 < dist < orad:
                    push = (orad - dist) * 1.8 / dist
                    ax += dx * push
                    ay += max(0.0, dy) * push * 0.7 + 6.0
                    az += dz * push

            for j in range(n_fish):
                if i == j:
                    continue
                other = fs[j]
                sdx = f["x"] - other["x"]
                sdy = f["y"] - other["y"]
                sdz = f["z"] - other["z"]
                sdist = math.sqrt(sdx * sdx + sdy * sdy + sdz * sdz)
                if 0.5 < sdist < sep_r:
                    spush = (sep_r - sdist) * 0.85 / sdist
                    ax += sdx * spush
                    ay += sdy * spush * 0.6
                    az += sdz * spush

            f["vx"] += ax * dt
            f["vy"] = max(-max_vy, min(max_vy, f["vy"] + ay * dt))
            f["vz"] += az * dt

            speed = math.sqrt(f["vx"] * f["vx"] + f["vy"] * f["vy"] + f["vz"] * f["vz"])
            min_spd = (
                (18.0 if f["isSmall"] else 13.5)
                if self._use_extracted
                else (52.0 if f["isSmall"] else 34.0)
            )
            max_spd = (
                (28.0 if f["isSmall"] else 23.5)
                if self._use_extracted
                else (78.0 if f["isSmall"] else 66.0)
            )
            if 0.01 < speed < min_spd:
                scale = min_spd / speed
                f["vx"] *= scale
                f["vy"] *= scale
                f["vz"] *= scale
            elif speed > max_spd:
                scale = max_spd / speed
                f["vx"] *= scale
                f["vy"] *= scale
                f["vz"] *= scale

            f["x"] += f["vx"] * dt
            f["y"] += f["vy"] * dt
            f["z"] += f["vz"] * dt

            target_yaw = math.degrees(math.atan2(f["vx"], f["vz"]))
            yaw_delta = (target_yaw - f["yaw"] + 180.0) % 360.0 - 180.0
            f["yaw"] += yaw_delta * min(1.0, dt * 3.8)

            horiz = max(1.0, math.hypot(f["vx"], f["vz"]))
            target_pitch = -math.degrees(math.atan2(f["vy"], horiz))
            f["pitch"] += (target_pitch - f["pitch"]) * min(1.0, dt * 3.5)
            target_roll = max(-14.0, min(14.0, -yaw_delta * 0.35))
            f["roll"] += (target_roll - f["roll"]) * min(1.0, dt * 4.5)

        plume_h = 128.0 if self._use_extracted else 280.0
        for bs in self._bubble_sim:
            bs["h"] = (bs["h"] + (bs["speed"] * dt) / plume_h) % 1.0

        self._update_camera()
        self._pack_transforms()
        self.frameUpdated.emit()

    @Slot(float, float, float, float, bool, result=QMatrix4x4)
    def frustumForScreen(
        self, sx: float, sy: float, sw: float, sh: float, use_extracted: bool
    ) -> QMatrix4x4:
        """Compute exact asymmetric off-axis projection matrix for a screen's virtual-desktop slice."""
        # Tighter [near, far] range improves depth-buffer precision on overlapping corals & fins
        near = 40.0 if use_extracted else 15.0
        far = 900.0 if use_extracted else 1800.0
        if use_extracted:
            fov_y = 25.0 if self._is_multi_monitor else 27.0
        else:
            fov_y = 46.0 if self._is_multi_monitor else 48.0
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

    @Slot(float, float, float, float, result="QVariantMap")
    def horizontalSpanForScreen(
        self, sx: float, sy: float, sw: float, sh: float
    ) -> dict:
        """Return normalized [offset, scale] and panoramic aspect for continuous 2D sunbeam overlay."""
        safe_w = max(1.0, float(sw))
        safe_h = max(1.0, float(sh))
        if not self._is_multi_monitor:
            return {"offset": 0.0, "scale": 1.0, "fullAspect": safe_w / safe_h}
        u0 = (float(sx) - self._vx_min) / max(1.0, self._vw)
        u1 = (float(sx) + safe_w - self._vx_min) / max(1.0, self._vw)
        return {
            "offset": u0,
            "scale": max(0.01, u1 - u0),
            "fullAspect": self._vw / max(1.0, self._vh),
        }

    def _get_elapsed(self) -> float:
        return self._elapsed

    def _get_is_multi_monitor(self) -> bool:
        return self._is_multi_monitor

    def _get_topology_revision(self) -> int:
        return self._topology_revision

    def _get_camera_pos(self) -> QVector3D:
        return self._camera_pos

    def _get_camera_yaw(self) -> float:
        return self._camera_yaw

    def _get_fish_transforms(self) -> list[float]:
        return self._fish_transforms

    def _get_bubble_transforms(self) -> list[float]:
        return self._bubble_transforms

    elapsed = Property(float, _get_elapsed, notify=frameUpdated)
    isMultiMonitor = Property(bool, _get_is_multi_monitor, notify=topologyChanged)
    topologyRevision = Property(int, _get_topology_revision, notify=topologyChanged)
    cameraPosition = Property(QVector3D, _get_camera_pos, notify=frameUpdated)
    cameraYaw = Property(float, _get_camera_yaw, notify=frameUpdated)
    fishTransforms = Property("QVariantList", _get_fish_transforms, notify=frameUpdated)
    bubbleTransforms = Property(
        "QVariantList", _get_bubble_transforms, notify=frameUpdated
    )


def register_quick3d_types() -> None:
    """Register MA3 mesh loader, asset catalog, bubble plume, shared world, and fallback 3D types."""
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
    qmlRegisterType(AquariumWorldState, "AquaLumbar3D", 1, 0, "AquariumWorldState")
