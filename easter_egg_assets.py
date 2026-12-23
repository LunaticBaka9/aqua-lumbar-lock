"""Downloader, Pillow preprocessor, and procedural pixel-art fallback for Evil Neuro easter eggs."""

from __future__ import annotations

import collections
import io
import json
import logging
import math
import urllib.error
import urllib.request
from pathlib import Path

from platform_compat import get_user_cache_dir, resolve_resource

logger = logging.getLogger("aqua-lumbar-lock.easter-eggs")

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

EASTER_EGG_SPECS: tuple[dict, ...] = (
    {
        "filename": "evil_poster.png",
        "sources": (
            {
                "url": "https://preview.redd.it/evil-posing-with-harpoon-commission-v0-ogyijqlo7r3f1.jpeg?auto=webp&s=81d3e9a2b1f55ea5276b312cf40afbe821e5bd8a",
            },
        ),
        "max_dim": 256,
        "remove_white_bg": False,
        "fallback": "poster",
    },
    {
        "filename": "vedal_turtle.png",
        "sources": (
            {
                "url": "https://aws-cdn.dereproject.com/wp-content/uploads/2026/07/02213457/vedal-vtuber-turtle-avatar.jpg",
            },
            {
                "url": "https://static.wikia.nocookie.net/virtualyoutuber/images/1/11/Vedal.png/revision/latest?cb=20241206044347",
                "headers": {"Referer": "https://virtualyoutuber.fandom.com/"},
            },
        ),
        "seventv_queries": ("tutel", "vedal"),
        "max_dim": 192,
        "remove_white_bg": True,
        "fallback": "turtle",
    },
    {
        "filename": "evil_sprite.png",
        "sources": (
            {
                "url": "https://img.itch.zone/aW1hZ2UvMjM4NTE1Ny8xNDEyMDQwMy5naWY=/347x500/Ak2RJh.gif",
            },
        ),
        "max_dim": 192,
        "remove_white_bg": False,
        "fallback": "sprite",
    },
)


def _generate_fallback_poster(dest: Path) -> None:
    """Generate a retro pixel-art Evil Neuro + Harpoon poster RGBA PNG."""
    from PIL import Image, ImageDraw

    w, h = 96, 112
    img = Image.new("RGBA", (w, h), (22, 16, 20, 255))
    draw = ImageDraw.Draw(img)

    # Dark crimson radial-like backdrop bands
    for y in range(h):
        for x in range(w):
            dx = (x - w * 0.5) / (w * 0.5)
            dy = (y - h * 0.45) / (h * 0.55)
            d = math.hypot(dx, dy)
            r = max(14, min(255, int(74 - d * 48)))
            g = max(8, min(255, int(14 - d * 8)))
            b = max(12, min(255, int(24 - d * 14)))
            img.putpixel((x, y), (r, g, b, 255))

    # Diagonal metallic harpoon across background
    draw.line([(16, 94), (80, 18)], fill=(185, 192, 205, 255), width=3)
    draw.polygon([(82, 14), (72, 20), (80, 28)], fill=(220, 42, 60, 255))
    draw.polygon([(74, 24), (66, 26), (72, 32)], fill=(160, 28, 42, 255))

    # Stylized retro pixel silhouette (twintails + red hairbow + glowing crimson eyes)
    draw.rectangle([34, 34, 62, 60], fill=(235, 214, 204, 255))  # face
    draw.rectangle([30, 24, 66, 40], fill=(154, 118, 102, 255))  # bangs/hair
    draw.rectangle([22, 32, 32, 72], fill=(138, 102, 88, 255))  # left twin-tail
    draw.rectangle([64, 32, 74, 72], fill=(138, 102, 88, 255))  # right twin-tail
    # Crimson hair clips & ribbon
    draw.rectangle([28, 30, 35, 35], fill=(216, 28, 48, 255))
    draw.rectangle([61, 30, 68, 35], fill=(216, 28, 48, 255))
    # Glowing crimson eyes
    draw.rectangle([38, 44, 44, 50], fill=(230, 26, 44, 255))
    draw.rectangle([52, 44, 58, 50], fill=(230, 26, 44, 255))
    draw.point((40, 46), fill=(255, 210, 215, 255))
    draw.point((54, 46), fill=(255, 210, 215, 255))
    # Dark gothic outfit + crimson bow
    draw.polygon([(34, 62), (62, 62), (70, 96), (26, 96)], fill=(28, 24, 32, 255))
    draw.polygon([(44, 63), (52, 63), (48, 72)], fill=(215, 28, 46, 255))

    # Distressed border frame
    draw.rectangle([2, 2, w - 3, h - 3], outline=(168, 36, 48, 255), width=2)
    draw.rectangle([5, 5, w - 6, h - 6], outline=(78, 24, 32, 255), width=1)
    img.save(dest, format="PNG")


def _generate_fallback_turtle(dest: Path) -> None:
    """Generate a retro transparent pixel-art green turtle (Vedal) RGBA PNG."""
    from PIL import Image, ImageDraw

    w, h = 64, 64
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Soft ground shadow
    draw.ellipse([10, 50, 54, 58], fill=(0, 0, 0, 90))
    # Legs
    draw.rectangle([16, 44, 24, 53], fill=(78, 166, 78, 255))
    draw.rectangle([38, 44, 46, 53], fill=(78, 166, 78, 255))
    # Shell dome (layered green pixel shading)
    draw.ellipse([12, 20, 48, 48], fill=(42, 128, 56, 255), outline=(22, 68, 30, 255), width=2)
    draw.ellipse([18, 24, 42, 42], fill=(64, 158, 72, 255))
    draw.line([(20, 34), (40, 34)], fill=(30, 92, 42, 255), width=2)
    draw.line([(30, 22), (30, 44)], fill=(30, 92, 42, 255), width=2)
    # Yellowish belly rim
    draw.rectangle([14, 42, 46, 46], fill=(182, 198, 108, 255))
    # Cute turtle head sticking right
    draw.ellipse([42, 26, 58, 42], fill=(96, 192, 92, 255), outline=(26, 76, 34, 255), width=2)
    # Eyes (unimpressed retro expression)
    draw.rectangle([49, 30, 53, 34], fill=(18, 24, 18, 255))
    draw.point((50, 31), fill=(255, 255, 255, 255))
    draw.line([(48, 37), (55, 37)], fill=(28, 70, 32, 255), width=1)
    # Tiny tail on left
    draw.polygon([(12, 40), (6, 42), (12, 45)], fill=(78, 166, 78, 255))
    img.save(dest, format="PNG")


def _generate_fallback_sprite(dest: Path) -> None:
    """Generate a retro transparent pixel-art Evil Neuro chibi sprite RGBA PNG."""
    from PIL import Image, ImageDraw

    w, h = 64, 80
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Hair & twintails
    draw.rectangle([18, 10, 46, 34], fill=(146, 112, 98, 255))
    draw.rectangle([10, 18, 18, 52], fill=(128, 96, 84, 255))
    draw.rectangle([46, 18, 54, 52], fill=(128, 96, 84, 255))
    # Face
    draw.rectangle([20, 18, 44, 38], fill=(238, 218, 206, 255))
    # Crimson hair clips
    draw.rectangle([15, 16, 21, 21], fill=(220, 26, 48, 255))
    draw.rectangle([43, 16, 49, 21], fill=(220, 26, 48, 255))
    # Crimson eyes
    draw.rectangle([24, 26, 29, 32], fill=(226, 22, 42, 255))
    draw.rectangle([35, 26, 40, 32], fill=(226, 22, 42, 255))
    draw.point((25, 27), fill=(255, 224, 228, 255))
    draw.point((36, 27), fill=(255, 224, 228, 255))
    # Dark gothic dress + red ribbon + tiny harpoon
    draw.polygon([(20, 40), (44, 40), (50, 68), (14, 68)], fill=(26, 22, 30, 255))
    draw.rectangle([28, 41, 36, 47], fill=(214, 26, 44, 255))
    draw.line([(52, 72), (56, 14)], fill=(195, 202, 214, 255), width=2)
    draw.polygon([(56, 8), (50, 18), (62, 18)], fill=(222, 30, 48, 255))
    # Shoes
    draw.rectangle([21, 68, 28, 75], fill=(38, 32, 40, 255))
    draw.rectangle([36, 68, 43, 75], fill=(38, 32, 40, 255))
    img.save(dest, format="PNG")


_FALLBACK_BUILDERS = {
    "poster": _generate_fallback_poster,
    "turtle": _generate_fallback_turtle,
    "sprite": _generate_fallback_sprite,
}


def _query_seventv_image_urls(queries: tuple[str, ...]) -> list[str]:
    """Query 7TV public GraphQL API as a fallback source for Vedal/tutel emote artwork."""
    gql = (
        "query EmoteSearch($query: String!) { "
        "emotes(query: $query, limit: 6, page: 1) { items { id name animated host { url files { name format } } } } }"
    )
    urls: list[str] = []
    for q in queries:
        try:
            payload = json.dumps({"query": gql, "variables": {"query": q}}).encode("utf-8")
            req = urllib.request.Request(
                "https://7tv.io/v3/gql",
                data=payload,
                headers={
                    "User-Agent": USER_AGENT,
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            items = data.get("data", {}).get("emotes", {}).get("items", [])
            for item in items:
                host = item.get("host", {})
                base = str(host.get("url", ""))
                if base.startswith("//"):
                    base = "https:" + base
                files = host.get("files", [])
                chosen = None
                for preferred in ("4x.webp", "4x.png", "3x.webp", "3x.png", "2x.webp", "2x.png"):
                    for f in files:
                        if f.get("name") == preferred:
                            chosen = preferred
                            break
                    if chosen:
                        break
                if base and chosen:
                    urls.append(f"{base}/{chosen}")
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError):
            continue
    return urls


def _remove_white_background_floodfill(rgba):
    """Strip exterior near-white background via 4-edge BFS flood-fill without piercing eye highlights."""
    w, h = rgba.size
    if w < 4 or h < 4:
        return rgba, False

    px = rgba.load()
    corners = (px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1])
    # Already natively transparent at all 4 corners -> only trim transparent padding
    if all(c[3] < 16 for c in corners):
        # Zero RGB on fully transparent pixels so downscaling never bleeds white halo
        for y in range(h):
            for x in range(w):
                if px[x, y][3] == 0:
                    px[x, y] = (0, 0, 0, 0)
        bbox = rgba.getbbox()
        return (rgba.crop(bbox) if bbox else rgba), False

    near_white_corners = sum(
        1 for r, g, b, a in corners if a >= 240 and r > 240 and g > 240 and b > 240
    )
    if near_white_corners < 2:
        return rgba, False

    # Edge-seeded BFS flood-fill removing exterior near-white background (threshold tolerates JPEG halo)
    visited = bytearray(w * h)
    removed = bytearray(w * h)
    queue: collections.deque[tuple[int, int]] = collections.deque()

    def _is_exterior_white(x: int, y: int) -> bool:
        r, g, b, a = px[x, y]
        if a < 16:
            return True
        return r >= 228 and g >= 228 and b >= 228 and (max(r, g, b) - min(r, g, b)) <= 24

    for x in range(w):
        for y in (0, h - 1):
            idx = y * w + x
            if not visited[idx] and _is_exterior_white(x, y):
                visited[idx] = 1
                queue.append((x, y))
    for y in range(1, h - 1):
        for x in (0, w - 1):
            idx = y * w + x
            if not visited[idx] and _is_exterior_white(x, y):
                visited[idx] = 1
                queue.append((x, y))

    while queue:
        cx, cy = queue.popleft()
        removed[cy * w + cx] = 1
        px[cx, cy] = (0, 0, 0, 0)
        if cx > 0:
            ni = cy * w + (cx - 1)
            if not visited[ni] and _is_exterior_white(cx - 1, cy):
                visited[ni] = 1
                queue.append((cx - 1, cy))
        if cx + 1 < w:
            ni = cy * w + (cx + 1)
            if not visited[ni] and _is_exterior_white(cx + 1, cy):
                visited[ni] = 1
                queue.append((cx + 1, cy))
        if cy > 0:
            ni = (cy - 1) * w + cx
            if not visited[ni] and _is_exterior_white(cx, cy - 1):
                visited[ni] = 1
                queue.append((cx, cy - 1))
        if cy + 1 < h:
            ni = (cy + 1) * w + cx
            if not visited[ni] and _is_exterior_white(cx, cy + 1):
                visited[ni] = 1
                queue.append((cx, cy + 1))

    # 1px fringe cleanup: strip light gray/white anti-aliased halo pixels directly touching removed bg
    for y in range(h):
        row_off = y * w
        for x in range(w):
            if removed[row_off + x]:
                continue
            r, g, b, a = px[x, y]
            if a == 0 or (r + g + b) < 510 or (max(r, g, b) - min(r, g, b)) > 32:
                continue
            touches_bg = (
                (x > 0 and removed[row_off + x - 1])
                or (x + 1 < w and removed[row_off + x + 1])
                or (y > 0 and removed[row_off - w + x])
                or (y + 1 < h and removed[row_off + w + x])
            )
            if touches_bg:
                px[x, y] = (0, 0, 0, 0)

    bbox = rgba.getbbox()
    return (rgba.crop(bbox) if bbox else rgba), True


def _download_and_process_source(
    src: dict, spec: dict, dest: Path
) -> dict[str, str]:
    """Download one candidate URL, validate >=64x64, apply optional flood-fill & save RGBA PNG."""
    from PIL import Image

    filename = str(spec["filename"])
    url = str(src["url"])
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        **dict(src.get("headers", {})),
    }
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read()
    with Image.open(io.BytesIO(raw)) as im:
        try:
            im.seek(0)
        except EOFError:
            pass
        orig_w, orig_h = im.size
        if orig_w < 64 or orig_h < 64:
            raise ValueError(f"image too small ({orig_w}x{orig_h})")
        rgba = im.convert("RGBA")

    did_floodfill = False
    if spec.get("remove_white_bg"):
        rgba, did_floodfill = _remove_white_background_floodfill(rgba)
    max_dim = int(spec["max_dim"])
    if rgba.width > max_dim or rgba.height > max_dim:
        rgba.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    if spec.get("remove_white_bg"):
        px_out = rgba.load()
        for yy in range(rgba.height):
            for xx in range(rgba.width):
                if px_out[xx, yy][3] < 96:
                    px_out[xx, yy] = (0, 0, 0, 0)
    rgba.save(dest, format="PNG")
    logger.info(
        "Downloaded & converted %s from %s (%dx%d -> %dx%d RGBA, floodfill=%s)",
        filename,
        url,
        orig_w,
        orig_h,
        rgba.width,
        rgba.height,
        did_floodfill,
    )
    return {
        "status": "downloaded",
        "source_url": url,
        "orig_size": f"{orig_w}x{orig_h}",
        "floodfill_cutout": str(did_floodfill),
        "path": str(dest),
        "size": f"{rgba.width}x{rgba.height}",
        "mode": rgba.mode,
    }


def ensure_easter_egg_assets(
    *, force_download: bool = False, only_filenames: set[str] | None = None
) -> dict[str, dict[str, str]]:
    """Download & convert easter egg assets to RGBA PNG, falling back to pixel art on failure."""
    bundled_dir = resolve_resource("assets", "easter_eggs")
    user_dir = get_user_cache_dir("easter_eggs")
    out_dir = bundled_dir
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        out_dir = user_dir
        out_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, dict[str, str]] = {}

    from PIL import Image

    for spec in EASTER_EGG_SPECS:
        filename = spec["filename"]
        if only_filenames is not None and filename not in only_filenames:
            continue
        bundled_dest = bundled_dir / filename
        user_dest = user_dir / filename
        if not force_download:
            for existing in (bundled_dest, user_dest):
                if existing.is_file() and existing.stat().st_size > 0:
                    with Image.open(existing) as im:
                        report[filename] = {
                            "status": "cached",
                            "path": str(existing),
                            "size": f"{im.width}x{im.height}",
                            "mode": im.mode,
                        }
                    break
            if filename in report:
                continue
        dest = out_dir / filename

        downloaded_ok = False
        err_msgs: list[str] = []
        candidate_sources: list[dict] = list(spec.get("sources", ()))
        seventv_queries = spec.get("seventv_queries")

        for src in candidate_sources:
            try:
                report[filename] = _download_and_process_source(src, spec, dest)
                downloaded_ok = True
                break
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                err_msgs.append(f"{src['url']}: {exc}")

        if not downloaded_ok and seventv_queries:
            for url in _query_seventv_image_urls(tuple(seventv_queries)):
                try:
                    report[filename] = _download_and_process_source(
                        {"url": url}, spec, dest
                    )
                    downloaded_ok = True
                    break
                except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                    err_msgs.append(f"{url}: {exc}")

        if not downloaded_ok:
            err_summary = "; ".join(err_msgs)
            logger.warning(
                "Failed to download %s (%s); generating retro pixel-art fallback.",
                filename,
                err_summary,
            )
            _FALLBACK_BUILDERS[spec["fallback"]](dest)
            with Image.open(dest) as im:
                report[filename] = {
                    "status": "fallback",
                    "reason": err_summary,
                    "path": str(dest),
                    "size": f"{im.width}x{im.height}",
                    "mode": im.mode,
                }

    return report


def get_easter_egg_path(filename: str) -> Path:
    bundled = resolve_resource("assets", "easter_eggs", filename)
    if bundled.is_file():
        return bundled
    return get_user_cache_dir("easter_eggs", filename)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    res = ensure_easter_egg_assets(force_download=True)
    for name, info in res.items():
        print(f"{name}: {info}")
