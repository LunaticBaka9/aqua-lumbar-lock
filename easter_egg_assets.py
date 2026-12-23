"""Downloader, Pillow preprocessor, and procedural pixel-art fallback for Evil Neuro easter eggs."""

from __future__ import annotations

import io
import logging
import math
import urllib.error
import urllib.request
from pathlib import Path

from platform_compat import resolve_resource

logger = logging.getLogger("aqua-lumbar-lock.easter-eggs")

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64; rv:132.0) Gecko/20100101 Firefox/132.0"
)

EASTER_EGG_SPECS: tuple[dict, ...] = (
    {
        "filename": "evil_poster.png",
        "url": "https://preview.redd.it/evil-posing-with-harpoon-commission-v0-ogyijqlo7r3f1.jpeg?auto=webp&s=81d3e9a2b1f55ea5276b312cf40afbe821e5bd8a",
        "max_dim": 256,
        "fallback": "poster",
    },
    {
        "filename": "vedal_turtle.png",
        "url": "https://static.wikia.nocookie.net/virtualyoutuber/images/1/11/Vedal.png/revision/latest?cb=20241206044347",
        "max_dim": 192,
        "fallback": "turtle",
    },
    {
        "filename": "evil_sprite.png",
        "url": "https://img.itch.zone/aW1hZ2UvMjM4NTE1Ny8xNDEyMDQwMy5naWY=/347x500/Ak2RJh.gif",
        "max_dim": 192,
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


def ensure_easter_egg_assets(
    *, force_download: bool = False
) -> dict[str, dict[str, str]]:
    """Download & convert easter egg assets to RGBA PNG, falling back to pixel art on failure."""
    out_dir = resolve_resource("assets", "easter_eggs")
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, dict[str, str]] = {}

    from PIL import Image

    for spec in EASTER_EGG_SPECS:
        filename = spec["filename"]
        dest = out_dir / filename
        if dest.is_file() and dest.stat().st_size > 0 and not force_download:
            with Image.open(dest) as im:
                report[filename] = {
                    "status": "cached",
                    "path": str(dest),
                    "size": f"{im.width}x{im.height}",
                    "mode": im.mode,
                }
            continue

        downloaded_ok = False
        err_msg = ""
        try:
            req = urllib.request.Request(
                spec["url"],
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                },
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read()
            with Image.open(io.BytesIO(raw)) as im:
                # For animated GIF/WEBP, explicitly extract frame 0
                try:
                    im.seek(0)
                except EOFError:
                    pass
                rgba = im.convert("RGBA")
                max_dim = int(spec["max_dim"])
                if rgba.width > max_dim or rgba.height > max_dim:
                    rgba.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
                rgba.save(dest, format="PNG")
                report[filename] = {
                    "status": "downloaded",
                    "path": str(dest),
                    "size": f"{rgba.width}x{rgba.height}",
                    "mode": rgba.mode,
                }
                downloaded_ok = True
                logger.info(
                    "Downloaded & converted %s (%dx%d RGBA)",
                    filename,
                    rgba.width,
                    rgba.height,
                )
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            err_msg = str(exc)
            logger.warning(
                "Failed to download %s (%s); generating retro pixel-art fallback.",
                filename,
                err_msg,
            )

        if not downloaded_ok:
            _FALLBACK_BUILDERS[spec["fallback"]](dest)
            with Image.open(dest) as im:
                report[filename] = {
                    "status": "fallback",
                    "reason": err_msg,
                    "path": str(dest),
                    "size": f"{im.width}x{im.height}",
                    "mode": im.mode,
                }

    return report


def get_easter_egg_path(filename: str) -> Path:
    return resolve_resource("assets", "easter_eggs", filename)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    res = ensure_easter_egg_assets(force_download=True)
    for name, info in res.items():
        print(f"{name}: {info}")
