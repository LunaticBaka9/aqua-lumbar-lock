#!/usr/bin/env python3
"""Extract 3D meshes (.X) and textures (.DDS -> .png) from Marine Aquarium 3.

Outputs into local gitignored directory: assets/extracted/
  - manifest.json
  - textures/*.png
  - meshes/*.bin   (interleaved float32 pos3+norm3+uv2, uint32 indices)
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_DIR / "assets" / "extracted"

# DirectX world unit -> Qt Quick 3D scene scale (1 MA3 unit = 10 Qt3D units)
WORLD_SCALE = 10.0

# Tank prop .X resources to assemble the authentic coral reef (excluding clock/tombstone/logo/dup clams)
TANK_PROPS = (
    "FLOOR15TOP.X",
    "FLOORFRONT.X",
    "CAVE.X",
    "CAVEBACK.X",
    "CAVEFLOOR.X",
    "DISTANCE.X",
    "ELKHORN.X",
    "ELKROCK.X",
    "FINGERCORAL.X",
    "FINGERCORALSURROUND.X",
    "GREENCARPET3.X",
    "GREENCARPETROCKT.X",
    "GREENLEATHER.X",
    "MIDMUSHROOMSFRONT.X",
    "MIDMUSHROOMSREAR.X",
    "BARNACLES.X",
    "FEATHERDUSTER.X",
    "ELEPHANTEAR6.X",
    "ROCKRIGHT.X",
    "ROCKRIGHTCAP.X",
    "TOUCHMENOT.X",
    "ANEMONE.X",
    "GORGONIA.X",
    "JELLYBLOB.X",
    "SEAFAN2.X",
    "TRANSLUCCORAL.X",
    "WHITECORAL.X",
    "CLAM1.X",
)

# Props whose textures rely on alpha cutout / transparency
ALPHA_CUTOUT_TEXTURES = {
    "anemone.png",
    "seafan2.png",
    "touchmenot.png",
    "corals.png",
    "barnacles3.png",
    "distance.png",
    "greencarpet3.png",
    "elkhorn.png",
}

# Tropical fish resources to extract (classic iconic Marine Aquarium 3 species)
FISH_SPECIES = (
    ("percula_clownfish", "PERCULA_CLOWNFISH"),
    ("regal_tang", "REGAL_TANG"),
    ("yellow_tang", "YELLOW_TANG"),
    ("emperor_angelfish", "EMPEROR_ANGELFISH"),
    ("flame_angelfish", "FLAME_ANGELFISH"),
    ("longfin_bannerfish", "LONGFIN_BANNERFISH"),
    ("copperband_butterflyfish", "COPPERBAND_BUTTERFLYFISH"),
    ("clown_triggerfish", "CLOWN_TRIGGERFISH"),
    ("powder_blue_tang", "POWDER_BLUE_TANG"),
    ("queen_angelfish", "QUEEN_ANGELFISH"),
    ("royal_gramma", "ROYAL_GRAMMA"),
    ("blue_damselfish", "BLUE_DAMSELFISH"),
    ("picasso_triggerfish", "PICASSO_TRIGGERFISH"),
    ("achilles_tang", "ACHILLES_TANG"),
    ("purple_tang", "PURPLE_TANG"),
    ("french_angelfish", "FRENCH_ANGELFISH"),
    ("regal_angelfish", "REGAL_ANGELFISH"),
    ("blue_ring_angelfish", "BLUE_RING_ANGELFISH"),
    ("threadfin_butterflyfish", "THREADFIN_BUTTERFLYFISH"),
    ("three_stripe_damselfish", "THREE-STRIPE_DAMSELFISH"),
)

STARFISH_RESOURCE = "STARFISH.X"


def decompress_xof(data: bytes) -> bytes:
    header = data[:16]
    if header == b"xof 0303bzip0032":
        pos = 20  # 16-byte header + 4-byte total uncompressed size
        out = bytearray()
        while pos + 4 <= len(data):
            _uncomp_len, comp_len = struct.unpack_from("<HH", data, pos)
            pos += 4
            block = data[pos : pos + comp_len]
            pos += comp_len
            if len(block) < 2 or block[:2] != b"CK":
                raise ValueError(f"Unexpected MSZIP block magic at offset {pos}")
            decomp = zlib.decompressobj(-15, zdict=bytes(out[-32768:]))
            out.extend(decomp.decompress(block[2:]))
        return bytes(out)
    if header.startswith(b"xof 0303bin "):
        return data[16:]
    raise ValueError(f"Unsupported .X header: {header!r}")


def tokenize_bin_x(buf: bytes) -> list[tuple[str, object]]:
    pos = 0
    n = len(buf)
    tokens: list[tuple[str, object]] = []
    while pos + 2 <= n:
        tok = struct.unpack_from("<H", buf, pos)[0]
        pos += 2
        if tok == 1:  # NAME
            ln = struct.unpack_from("<I", buf, pos)[0]
            pos += 4
            tokens.append(("NAME", buf[pos : pos + ln].decode("latin1")))
            pos += ln
        elif tok == 2:  # STRING (followed by 2-byte terminator token)
            ln = struct.unpack_from("<I", buf, pos)[0]
            pos += 4
            tokens.append(("STRING", buf[pos : pos + ln].decode("latin1")))
            pos += ln + 2
        elif tok == 3:  # INTEGER
            tokens.append(("INT", struct.unpack_from("<I", buf, pos)[0]))
            pos += 4
        elif tok == 5:  # GUID
            tokens.append(("GUID", buf[pos : pos + 16].hex()))
            pos += 16
        elif tok == 6:  # INTEGER_LIST
            cnt = struct.unpack_from("<I", buf, pos)[0]
            pos += 4
            tokens.append(("INT_LIST", struct.unpack_from(f"<{cnt}i", buf, pos)))
            pos += cnt * 4
        elif tok == 7:  # FLOAT_LIST
            cnt = struct.unpack_from("<I", buf, pos)[0]
            pos += 4
            tokens.append(("FLOAT_LIST", struct.unpack_from(f"<{cnt}f", buf, pos)))
            pos += cnt * 4
        elif tok == 10:
            tokens.append(("{", "{"))
        elif tok == 11:
            tokens.append(("}", "}"))
        else:
            tokens.append((f"KW_{tok}", tok))
    return tokens


def mat_mul(a: list[float], b: list[float]) -> list[float]:
    return [
        sum(a[r * 4 + k] * b[k * 4 + c] for k in range(4))
        for r in range(4)
        for c in range(4)
    ]


def xform_point(
    m: list[float], x: float, y: float, z: float
) -> tuple[float, float, float]:
    return (
        x * m[0] + y * m[4] + z * m[8] + m[12],
        x * m[1] + y * m[5] + z * m[9] + m[13],
        x * m[2] + y * m[6] + z * m[10] + m[14],
    )


def xform_normal(
    m: list[float], x: float, y: float, z: float
) -> tuple[float, float, float]:
    nx = x * m[0] + y * m[4] + z * m[8]
    ny = x * m[1] + y * m[5] + z * m[9]
    nz = x * m[2] + y * m[6] + z * m[10]
    ln = math.sqrt(nx * nx + ny * ny + nz * nz)
    if ln < 1e-6:
        return (0.0, 1.0, 0.0)
    return (nx / ln, ny / ln, nz / ln)


def _skip_braced(toks: list[tuple[str, object]], j: int) -> int:
    n = len(toks)
    while j < n and toks[j][0] != "{":
        j += 1
    if j >= n:
        return j
    depth = 1
    j += 1
    while j < n and depth > 0:
        if toks[j][0] == "{":
            depth += 1
        elif toks[j][0] == "}":
            depth -= 1
        j += 1
    return j


def _parse_faces(int_stream: list[int], expected_faces: int) -> list[list[int]]:
    faces: list[list[int]] = []
    idx = 0
    total = len(int_stream)
    while idx < total and len(faces) < expected_faces:
        cnt = int_stream[idx]
        idx += 1
        if cnt < 3 or idx + cnt > total:
            break
        faces.append(int_stream[idx : idx + cnt])
        idx += cnt
    return faces


def parse_x_file(
    raw_bytes: bytes, *, skip_frame_names: set[str] | None = None
) -> list[dict]:
    """Parse DirectX binary .X file into transformed per-material triangle groups."""
    toks = tokenize_bin_x(decompress_xof(raw_bytes))
    n = len(toks)
    skip = {s.lower() for s in (skip_frame_names or set())}
    ident = [
        1.0,
        0.0,
        0.0,
        0.0,
        0.0,
        1.0,
        0.0,
        0.0,
        0.0,
        0.0,
        1.0,
        0.0,
        0.0,
        0.0,
        0.0,
        1.0,
    ]
    parsed_meshes: list[dict] = []

    def parse_mesh_block(j: int, cmat: list[float], frame_name: str) -> int:
        # Advance into '{'
        while j < n and toks[j][0] != "{":
            j += 1
        j += 1

        ints_top: list[int] = []
        floats_top: list[float] = []
        normals: list[tuple[float, float, float]] = []
        face_normals: list[list[int]] = []
        uvs: list[tuple[float, float]] = []
        mat_face_ids: list[int] = []
        mat_textures: list[str] = []

        while j < n:
            tk, tv = toks[j]
            if tk == "}":
                j += 1
                break
            if tk == "INT":
                ints_top.append(int(tv))
                j += 1
                continue
            if tk == "INT_LIST":
                ints_top.extend(tv)
                j += 1
                continue
            if tk == "FLOAT_LIST":
                floats_top.extend(tv)
                j += 1
                continue
            if tk == "NAME" and tv == "MeshNormals":
                j += 1
                while j < n and toks[j][0] != "{":
                    j += 1
                j += 1
                n_ints: list[int] = []
                n_floats: list[float] = []
                while j < n and toks[j][0] != "}":
                    t2, v2 = toks[j]
                    if t2 == "INT":
                        n_ints.append(int(v2))
                    elif t2 == "INT_LIST":
                        n_ints.extend(v2)
                    elif t2 == "FLOAT_LIST":
                        n_floats.extend(v2)
                    elif t2 == "{":
                        j = _skip_braced(toks, j)
                        continue
                    j += 1
                j += 1
                if n_ints:
                    n_norm = n_ints[0]
                    for k in range(0, min(len(n_floats), n_norm * 3), 3):
                        normals.append((n_floats[k], n_floats[k + 1], n_floats[k + 2]))
                    if len(n_ints) > 1:
                        face_normals = _parse_faces(n_ints[2:], n_ints[1])
                continue
            if tk == "NAME" and tv == "MeshTextureCoords":
                j += 1
                while j < n and toks[j][0] != "{":
                    j += 1
                j += 1
                uv_floats: list[float] = []
                while j < n and toks[j][0] != "}":
                    t2, v2 = toks[j]
                    if t2 == "FLOAT_LIST":
                        uv_floats.extend(v2)
                    elif t2 == "{":
                        j = _skip_braced(toks, j)
                        continue
                    j += 1
                j += 1
                for k in range(0, len(uv_floats) - 1, 2):
                    uvs.append((uv_floats[k], uv_floats[k + 1]))
                continue
            if tk == "NAME" and tv == "MeshMaterialList":
                j += 1
                while j < n and toks[j][0] != "{":
                    j += 1
                j += 1
                ml_ints: list[int] = []
                depth = 1
                in_material = False
                cur_tex = ""
                while j < n and depth > 0:
                    t2, v2 = toks[j]
                    if t2 == "{":
                        depth += 1
                        j += 1
                        continue
                    if t2 == "}":
                        if depth == 2 and in_material:
                            mat_textures.append(cur_tex)
                            in_material = False
                            cur_tex = ""
                        depth -= 1
                        j += 1
                        continue
                    if depth == 1:
                        if t2 == "INT":
                            ml_ints.append(int(v2))
                        elif t2 == "INT_LIST":
                            ml_ints.extend(v2)
                        elif t2 == "NAME" and v2 == "Material":
                            in_material = True
                            cur_tex = ""
                    elif t2 == "NAME" and v2 == "TextureFilename":
                        j += 1
                        while j < n and toks[j][0] != "}":
                            if toks[j][0] == "STRING":
                                cur_tex = str(toks[j][1])
                            j += 1
                        j += 1
                        continue
                    j += 1
                if len(ml_ints) >= 2:
                    n_fidx = ml_ints[1]
                    mat_face_ids = ml_ints[2 : 2 + n_fidx]
                continue
            if tk == "NAME":
                # Skip unknown nested sub-object
                j = _skip_braced(toks, j + 1)
                continue
            j += 1

        if frame_name.lower() in skip or not ints_top or not floats_top:
            return j

        n_verts = ints_top[0]
        raw_verts = [
            xform_point(cmat, floats_top[k], floats_top[k + 1], floats_top[k + 2])
            for k in range(0, min(len(floats_top), n_verts * 3), 3)
        ]
        if len(ints_top) < 2:
            return j
        n_faces = ints_top[1]
        faces = _parse_faces(ints_top[2:], n_faces)
        x_normals = [xform_normal(cmat, *nm) for nm in normals]

        # Split triangles by material texture
        by_tex: dict[
            str,
            list[
                tuple[
                    tuple[float, float, float],
                    tuple[float, float, float],
                    tuple[float, float],
                ]
            ],
        ] = {}
        for f_idx, face in enumerate(faces):
            mat_i = mat_face_ids[f_idx] if f_idx < len(mat_face_ids) else 0
            tex_raw = mat_textures[mat_i] if mat_i < len(mat_textures) else ""
            tex_key = (
                Path(tex_raw.replace("\\", "/")).stem.lower() + ".png"
                if tex_raw
                else ""
            )

            fnorm = face_normals[f_idx] if f_idx < len(face_normals) else []
            # Fan-triangulate polygons (triangles or quads)
            for t in range(1, len(face) - 1):
                tri_vi = (face[0], face[t], face[t + 1])
                tri_ni = (
                    (fnorm[0], fnorm[t], fnorm[t + 1])
                    if len(fnorm) == len(face)
                    else (-1, -1, -1)
                )
                # Compute fallback geometric normal if missing
                p0 = raw_verts[tri_vi[0]]
                p1 = raw_verts[tri_vi[1]]
                p2 = raw_verts[tri_vi[2]]
                e1 = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
                e2 = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])
                cx = e1[1] * e2[2] - e1[2] * e2[1]
                cy = e1[2] * e2[0] - e1[0] * e2[2]
                cz = e1[0] * e2[1] - e1[1] * e2[0]
                cl = math.sqrt(cx * cx + cy * cy + cz * cz)
                fallback_n = (
                    (cx / cl, cy / cl, cz / cl) if cl > 1e-6 else (0.0, 1.0, 0.0)
                )

                bucket = by_tex.setdefault(tex_key, [])
                for corner in range(3):
                    vi = tri_vi[corner]
                    ni = tri_ni[corner]
                    pos = raw_verts[vi]
                    nrm = x_normals[ni] if 0 <= ni < len(x_normals) else fallback_n
                    uv = uvs[vi] if vi < len(uvs) else (0.0, 0.0)
                    bucket.append((pos, nrm, uv))

        for tex_name, tri_verts in by_tex.items():
            if tri_verts:
                parsed_meshes.append(
                    {"frame": frame_name, "texture": tex_name, "tri_verts": tri_verts}
                )
        return j

    def walk(pmat: list[float], j: int, frame_name: str = "root") -> int:
        cmat = list(pmat)
        while j < n:
            tk, tv = toks[j]
            if tk == "}":
                return j + 1
            if tk == "KW_31":  # template
                j = _skip_braced(toks, j + 1)
                continue
            if tk == "NAME" and tv == "Frame":
                j += 1
                sub_name = frame_name
                if j < n and toks[j][0] == "NAME":
                    sub_name = str(toks[j][1])
                    j += 1
                if j < n and toks[j][0] == "{":
                    j = walk(cmat, j + 1, sub_name)
                continue
            if tk == "NAME" and tv == "FrameTransformMatrix":
                j += 1
                if j < n and toks[j][0] == "{":
                    j += 1
                if j < n and toks[j][0] == "FLOAT_LIST" and len(toks[j][1]) >= 16:
                    cmat = mat_mul(list(toks[j][1][:16]), pmat)
                    j += 1
                while j < n and toks[j][0] != "}":
                    j += 1
                j += 1
                continue
            if tk == "NAME" and tv == "Mesh":
                j += 1
                if j < n and toks[j][0] == "NAME":
                    j += 1
                j = parse_mesh_block(j, cmat, frame_name)
                continue
            j += 1
        return j

    walk(ident, 0)
    return parsed_meshes


def write_ma3mesh(
    out_path: Path,
    tri_verts: list[
        tuple[
            tuple[float, float, float], tuple[float, float, float], tuple[float, float]
        ]
    ],
    *,
    transform_fn,
    reverse_winding: bool = True,
) -> dict:
    """Write binary interleaved mesh (magic 'MA3M' + counts + bounds + verts + indices)."""
    verts: list[tuple[float, float, float, float, float, float, float, float]] = []
    indices: list[int] = []

    for i in range(0, len(tri_verts) - 2, 3):
        tri = (
            (tri_verts[i], tri_verts[i + 2], tri_verts[i + 1])
            if reverse_winding
            else (
                tri_verts[i],
                tri_verts[i + 1],
                tri_verts[i + 2],
            )
        )
        base = len(verts)
        for pos, nrm, uv in tri:
            px, py, pz, nx, ny, nz = transform_fn(pos, nrm)
            # Flip DirectX top-left V -> OpenGL/Qt Quick 3D bottom-left V
            verts.append((px, py, pz, nx, ny, nz, uv[0], 1.0 - uv[1]))
        indices.extend([base, base + 1, base + 2])

    min_x = min(v[0] for v in verts)
    min_y = min(v[1] for v in verts)
    min_z = min(v[2] for v in verts)
    max_x = max(v[0] for v in verts)
    max_y = max(v[1] for v in verts)
    max_z = max(v[2] for v in verts)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    header = struct.pack(
        "<4sII6f",
        b"MA3M",
        len(verts),
        len(indices),
        min_x,
        min_y,
        min_z,
        max_x,
        max_y,
        max_z,
    )
    vbuf = bytearray(len(verts) * 32)
    pack_v = struct.Struct("<8f").pack_into
    for idx, v in enumerate(verts):
        pack_v(vbuf, idx * 32, *v)
    ibuf = struct.pack(f"<{len(indices)}I", *indices)
    out_path.write_bytes(header + bytes(vbuf) + ibuf)

    return {
        "file": f"meshes/{out_path.name}",
        "verts": len(verts),
        "tris": len(indices) // 3,
        "bounds_min": [round(min_x, 2), round(min_y, 2), round(min_z, 2)],
        "bounds_max": [round(max_x, 2), round(max_y, 2), round(max_z, 2)],
    }


def locate_scr(source: Path, tmp_dir: Path) -> Path:
    if source.is_file() and source.suffix.lower() == ".scr":
        return source
    if source.is_dir():
        direct = source / "marineaquarium3.scr"
        if direct.is_file():
            return direct
        cab = source / "Aquarium" / "Data1.cab"
        if cab.is_file():
            cab_out = tmp_dir / "cab"
            cab_out.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                ["cabextract", "-q", "-d", str(cab_out), str(cab)],
                check=True,
            )
            found = list(cab_out.rglob("*.scr"))
            if found:
                return found[0]
    raise FileNotFoundError(f"Could not locate marineaquarium3.scr in {source}")


def convert_textures(rcdata_dir: Path, tex_out_dir: Path) -> list[str]:
    tex_out_dir.mkdir(parents=True, exist_ok=True)
    converted: list[str] = []
    for src in sorted(rcdata_dir.iterdir()):
        ext = src.suffix.lower()
        dst = tex_out_dir / (src.stem.lower() + ".png")
        if ext == ".dds":
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loglevel",
                    "error",
                    "-i",
                    str(src),
                    "-pix_fmt",
                    "rgba",
                    str(dst),
                ],
                check=True,
            )
            converted.append(dst.name)
        elif ext == ".png":
            shutil.copy2(src, dst)
            converted.append(dst.name)
    return converted


def extract_all(source: Path, out_dir: Path) -> None:
    if not shutil.which("7z") or not shutil.which("ffmpeg"):
        raise RuntimeError("Both 7z and ffmpeg are required for asset extraction.")

    with tempfile.TemporaryDirectory(prefix="ma3_extract_") as tmp_str:
        tmp_dir = Path(tmp_str)
        scr_path = locate_scr(source, tmp_dir)
        rsrc_tmp = tmp_dir / "rsrc"
        subprocess.run(
            [
                "7z",
                "x",
                "-y",
                f"-o{rsrc_tmp}",
                str(scr_path),
                ".rsrc/RC_DATA/*",
                ".rsrc/RCDATA/*",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )

        rc_mesh_dir = rsrc_tmp / ".rsrc" / "RC_DATA"
        rc_tex_dir = rsrc_tmp / ".rsrc" / "RCDATA"

        tex_out_dir = out_dir / "textures"
        mesh_out_dir = out_dir / "meshes"
        if mesh_out_dir.exists():
            shutil.rmtree(mesh_out_dir)
        mesh_out_dir.mkdir(parents=True, exist_ok=True)

        textures = convert_textures(rc_tex_dir, tex_out_dir)
        tex_set = set(textures)

        # 1. Extract Tank Reef Props (DirectX LH -> Qt3D RH: (x*S, y*S, -z*S))
        def dx_to_qt3d(pos, nrm):
            return (
                pos[0] * WORLD_SCALE,
                pos[1] * WORLD_SCALE,
                -pos[2] * WORLD_SCALE,
                nrm[0],
                nrm[1],
                -nrm[2],
            )

        tank_entries: list[dict] = []
        for prop_name in TANK_PROPS:
            p = rc_mesh_dir / prop_name
            if not p.is_file():
                continue
            groups = parse_x_file(p.read_bytes())
            # Merge groups that share the same texture within one prop
            merged: dict[str, list] = {}
            for g in groups:
                merged.setdefault(g["texture"], []).extend(g["tri_verts"])
            for idx, (tex_name, tri_verts) in enumerate(sorted(merged.items())):
                if tex_name not in tex_set:
                    continue
                stem = prop_name.lower().replace(".x", "")
                mesh_file = mesh_out_dir / f"tank_{stem}_{idx}.bin"
                info = write_ma3mesh(mesh_file, tri_verts, transform_fn=dx_to_qt3d)
                info["prop"] = stem
                info["texture"] = f"textures/{tex_name}"
                info["alpha_cutout"] = tex_name in ALPHA_CUTOUT_TEXTURES
                tank_entries.append(info)

        # 2. Extract Starfish (centered local coordinates, scaled nicely)
        starfish_entry = None
        sf_path = rc_mesh_dir / STARFISH_RESOURCE
        if sf_path.is_file():
            groups = parse_x_file(sf_path.read_bytes())
            sf_verts = [tv for g in groups for tv in g["tri_verts"]]
            if sf_verts and "starskin.png" in tex_set:
                info = write_ma3mesh(
                    mesh_out_dir / "prop_starfish.bin",
                    sf_verts,
                    transform_fn=lambda p, n: (
                        p[0] * 14.0,
                        p[1] * 14.0,
                        -p[2] * 14.0,
                        n[0],
                        n[1],
                        -n[2],
                    ),
                )
                info["texture"] = "textures/starskin.png"
                starfish_entry = info

        # 3. Extract Tropical Fish (skip Frame_fishbend morph duplicate!
        #    Rotate MA3 fish nose (-X) -> Qt3D forward (+Z), tail (+X) -> (-Z),
        #    and right (+Z in DX) -> (+X in Qt3D): (dx_z, dx_y, -dx_x) -> preserves handedness!)
        fish_scale = 20.0

        def fish_to_qt3d(pos, nrm):
            # Determinant of [[0,0,1],[0,1,0],[-1,0,0]] is +1, wait: DX is LH, Qt3D is RH,
            # so let's negate X as well: x_qt = -dx_z, y_qt = dx_y, z_qt = -dx_x (det = -1, LH->RH!)
            # Reverse winding flips triangles cleanly back to outward CCW!
            return (
                -pos[2] * fish_scale,
                pos[1] * fish_scale,
                -pos[0] * fish_scale,
                -nrm[2],
                nrm[1],
                -nrm[0],
            )

        fish_entries: dict[str, dict] = {}
        for key, res_name in FISH_SPECIES:
            fp = rc_mesh_dir / res_name
            if not fp.is_file():
                continue
            groups = parse_x_file(fp.read_bytes(), skip_frame_names={"Frame_fishbend"})
            all_tv = [tv for g in groups for tv in g["tri_verts"]]
            tex_name = next(
                (g["texture"] for g in groups if g["texture"] in tex_set), ""
            )
            if not all_tv or not tex_name:
                continue
            info = write_ma3mesh(
                mesh_out_dir / f"fish_{key}.bin",
                all_tv,
                transform_fn=fish_to_qt3d,
                reverse_winding=True,
            )
            info["species"] = key
            info["texture"] = f"textures/{tex_name}"
            fish_entries[key] = info

        manifest = {
            "source": scr_path.name,
            "world_scale": WORLD_SCALE,
            "caustics_texture": "textures/lightplay.png"
            if "lightplay.png" in tex_set
            else "",
            "bubbles_texture": "textures/bubbles.png"
            if "bubbles.png" in tex_set
            else "",
            "tank_meshes": tank_entries,
            "starfish": starfish_entry,
            "fish": fish_entries,
        }
        (out_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(
            f"Extracted {len(textures)} textures, {len(tank_entries)} tank reef sub-meshes, "
            f"{len(fish_entries)} tropical fish species -> {out_dir}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract Marine Aquarium 3 3D assets.")
    parser.add_argument(
        "source",
        nargs="?",
        default="/tmp/ma3_cab/marineaquarium3.scr",
        help="Path to marineaquarium3.scr or MA3 installer directory",
    )
    parser.add_argument(
        "--out",
        default=str(OUT_DIR),
        help="Output directory (default: assets/extracted)",
    )
    args = parser.parse_args()
    extract_all(Path(args.source), Path(args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
