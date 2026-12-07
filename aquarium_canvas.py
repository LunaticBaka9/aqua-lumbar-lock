"""Pure-code Windows XP classic aquarium canvas with real-time stone tablet LCD clock."""

from __future__ import annotations

import math
import random
import sys
from dataclasses import dataclass
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtQuick import QQuickPaintedItem

WEEKDAYS_ZH = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")


@dataclass
class Fish:
    species: str
    x: float  # normalized 0..1
    y: float  # normalized 0.08..0.82
    vx: float  # normalized units per second
    vy_amp: float
    vy_freq: float
    scale: float
    depth: float  # 0.35 (far) .. 1.0 (near)
    phase: float
    tail_speed: float


@dataclass
class Bubble:
    x: float
    y: float
    radius: float
    speed: float
    wobble_amp: float
    wobble_freq: float
    phase: float


@dataclass
class SeagrassBlade:
    x: float
    height: float
    width: float
    color: QColor
    phase: float
    speed: float


class AquariumCanvas(QQuickPaintedItem):
    """Animated underwater Windows XP aquarium fallback with integrated stone clock."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAntialiasing(True)
        self.setOpaquePainting(True)

        self._rng = random.Random(20011025)  # Windows XP release date seed
        self._elapsed = 0.0
        self._cached_bg: QPixmap | None = None
        self._cached_size: tuple[int, int, float] = (0, 0, 1.0)
        self._stone_rect = QRectF()

        self._fish: list[Fish] = self._init_fish()
        self._bubbles: list[Bubble] = self._init_bubbles()
        self._seagrass: list[SeagrassBlade] = self._init_seagrass()

        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 FPS for smooth low-CPU animation
        self._timer.timeout.connect(self._tick)

        self.visibleChanged.connect(self._sync_timer)
        self._sync_timer()

    def _sync_timer(self) -> None:
        if self.isVisible():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()

    def _init_fish(self) -> list[Fish]:
        fish_specs = [
            ("moorish", 0.18, 0.28, 0.058, 1.15, 0.92),
            ("regal_tang", 0.72, 0.24, -0.068, 1.05, 0.95),
            ("clown", 0.34, 0.42, 0.052, 0.92, 0.90),
            ("clown", 0.41, 0.46, 0.048, 0.75, 0.85),
            ("yellow_tang", 0.82, 0.38, -0.060, 0.98, 0.88),
            ("flame_angel", 0.22, 0.62, 0.055, 0.88, 0.86),
            ("regal_tang", 0.58, 0.18, -0.045, 0.74, 0.58),
            ("yellow_tang", 0.14, 0.21, 0.042, 0.70, 0.54),
            ("moorish", 0.65, 0.34, -0.040, 0.78, 0.52),
            ("flame_angel", 0.86, 0.56, -0.049, 0.76, 0.65),
            ("clown", 0.68, 0.68, -0.044, 0.72, 0.78),
            ("yellow_tang", 0.29, 0.74, 0.046, 0.80, 0.82),
        ]
        items: list[Fish] = []
        for idx, (sp, x, y, vx, sc, depth) in enumerate(fish_specs):
            items.append(
                Fish(
                    species=sp,
                    x=x,
                    y=y,
                    vx=vx,
                    vy_amp=0.014 + (idx % 3) * 0.005,
                    vy_freq=0.9 + (idx % 4) * 0.35,
                    scale=sc,
                    depth=depth,
                    phase=idx * 0.9,
                    tail_speed=7.0 + (idx % 3) * 1.4,
                )
            )
        # School of neon tetras
        for idx in range(6):
            items.append(
                Fish(
                    species="neon_tetra",
                    x=0.45 + idx * 0.032,
                    y=0.22 + (idx % 3) * 0.035,
                    vx=0.072,
                    vy_amp=0.009,
                    vy_freq=1.6,
                    scale=0.52,
                    depth=0.48 + (idx % 2) * 0.12,
                    phase=idx * 0.6,
                    tail_speed=11.0,
                )
            )
        items.sort(key=lambda f: f.depth)
        return items

    def _init_bubbles(self) -> list[Bubble]:
        bubbles: list[Bubble] = []
        vent_xs = (0.14, 0.27, 0.49, 0.74, 0.88)
        for idx in range(38):
            base_x = vent_xs[idx % len(vent_xs)] + self._rng.uniform(-0.045, 0.045)
            bubbles.append(
                Bubble(
                    x=base_x,
                    y=self._rng.uniform(0.05, 0.94),
                    radius=self._rng.uniform(2.2, 7.5),
                    speed=self._rng.uniform(0.055, 0.135),
                    wobble_amp=self._rng.uniform(0.003, 0.010),
                    wobble_freq=self._rng.uniform(1.8, 3.8),
                    phase=self._rng.uniform(0.0, math.tau),
                )
            )
        return bubbles

    def _init_seagrass(self) -> list[SeagrassBlade]:
        blades: list[SeagrassBlade] = []
        clusters = [
            (0.04, 7, QColor(20, 138, 88, 220)),
            (0.11, 6, QColor(28, 160, 102, 210)),
            (0.24, 5, QColor(18, 125, 82, 195)),
            (0.76, 5, QColor(22, 132, 86, 195)),
            (0.87, 7, QColor(26, 154, 98, 215)),
            (0.95, 6, QColor(16, 118, 76, 220)),
        ]
        for cx, count, color in clusters:
            for idx in range(count):
                blades.append(
                    SeagrassBlade(
                        x=cx + (idx - count / 2) * 0.011,
                        height=self._rng.uniform(0.16, 0.34),
                        width=self._rng.uniform(7.0, 13.0),
                        color=color,
                        phase=self._rng.uniform(0.0, math.tau),
                        speed=self._rng.uniform(1.1, 1.9),
                    )
                )
        return blades

    def _tick(self) -> None:
        dt = 0.033
        self._elapsed += dt

        for fish in self._fish:
            fish.x += fish.vx * dt
            if fish.x > 1.08:
                fish.x = 1.08
                fish.vx = -abs(fish.vx)
            elif fish.x < -0.08:
                fish.x = -0.08
                fish.vx = abs(fish.vx)

        for bubble in self._bubbles:
            bubble.y -= bubble.speed * dt
            if bubble.y < -0.04:
                bubble.y = 0.92 + self._rng.uniform(0.0, 0.06)

        self.update()

    def _ensure_static_background(self, w: float, h: float, dpr: float) -> None:
        iw = max(1, round(w))
        ih = max(1, round(h))
        key = (iw, ih, round(dpr, 2))
        if self._cached_bg is not None and self._cached_size == key:
            return

        pm = QPixmap(max(1, round(iw * dpr)), max(1, round(ih * dpr)))
        pm.setDevicePixelRatio(dpr)
        pm.fill(QColor("#001638"))

        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # 1. Deep underwater gradient
        water = QLinearGradient(0, 0, 0, h)
        water.setColorAt(0.0, QColor("#128CD4"))
        water.setColorAt(0.18, QColor("#085DA6"))
        water.setColorAt(0.58, QColor("#033770"))
        water.setColorAt(0.88, QColor("#011F4B"))
        water.setColorAt(1.0, QColor("#00122E"))
        p.fillRect(QRectF(0, 0, w, h), water)

        # Soft surface glow
        surf_glow = QRadialGradient(w * 0.42, 0, w * 0.65)
        surf_glow.setColorAt(0.0, QColor(125, 228, 255, 95))
        surf_glow.setColorAt(0.55, QColor(42, 165, 228, 35))
        surf_glow.setColorAt(1.0, QColor(0, 60, 125, 0))
        p.fillRect(QRectF(0, 0, w, h * 0.65), surf_glow)

        # 2. Distant reef silhouettes (2 parallax ridges)
        self._draw_reef_ridge(p, w, h, 0.72, QColor(4, 42, 90, 170), seed_offset=1)
        self._draw_reef_ridge(p, w, h, 0.79, QColor(5, 34, 76, 215), seed_offset=2)

        # 3. Sandy seabed
        sand_path = QPainterPath()
        sand_path.moveTo(0, h)
        sand_path.lineTo(0, h * 0.85)
        steps = 24
        for i in range(steps + 1):
            tx = (i / steps) * w
            ty = (
                h * 0.86
                + math.sin(i * 0.65) * h * 0.022
                + math.cos(i * 1.15) * h * 0.012
            )
            sand_path.lineTo(tx, ty)
        sand_path.lineTo(w, h)
        sand_path.closeSubpath()

        sand_grad = QLinearGradient(0, h * 0.83, 0, h)
        sand_grad.setColorAt(0.0, QColor("#6C7A72"))
        sand_grad.setColorAt(0.35, QColor("#4A585A"))
        sand_grad.setColorAt(1.0, QColor("#253342"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sand_grad)
        p.drawPath(sand_path)

        # 4. Coral clusters & reef rocks
        self._draw_coral_clusters(p, w, h)

        # 5. Submerged stone tablet / monument in center-lower foreground
        self._stone_rect = self._draw_stone_monument(p, w, h)

        p.end()
        self._cached_bg = pm
        self._cached_size = key

    def _draw_reef_ridge(
        self,
        p: QPainter,
        w: float,
        h: float,
        base_y_ratio: float,
        color: QColor,
        seed_offset: int,
    ) -> None:
        path = QPainterPath()
        path.moveTo(0, h)
        path.lineTo(0, h * base_y_ratio)
        segs = 28
        for i in range(segs + 1):
            x = (i / segs) * w
            y = (
                h * base_y_ratio
                - abs(math.sin(i * 0.55 + seed_offset)) * h * 0.11
                - abs(math.cos(i * 1.3 + seed_offset * 2)) * h * 0.05
            )
            path.lineTo(x, y)
        path.lineTo(w, h)
        path.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawPath(path)

    def _draw_coral_clusters(self, p: QPainter, w: float, h: float) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        # Rocks on left and right
        rocks = [
            (0.08, 0.89, 0.14, 0.10, QColor("#2C3B4D")),
            (0.20, 0.90, 0.11, 0.08, QColor("#36485C")),
            (0.78, 0.89, 0.15, 0.11, QColor("#29394B")),
            (0.91, 0.88, 0.13, 0.12, QColor("#354759")),
        ]
        for rx, ry, rw, rh, col in rocks:
            p.setBrush(col)
            p.drawEllipse(QPointF(w * rx, h * ry), w * rw * 0.5, h * rh * 0.5)

        # Staghorn corals (branching)
        self._draw_staghorn(p, w * 0.14, h * 0.86, h * 0.13, QColor("#E2685A"))
        self._draw_staghorn(p, w * 0.85, h * 0.85, h * 0.15, QColor("#C95BE0"))
        self._draw_staghorn(p, w * 0.29, h * 0.88, h * 0.09, QColor("#F0933C"))
        self._draw_staghorn(p, w * 0.72, h * 0.88, h * 0.10, QColor("#44C2A6"))

        # Brain coral domes
        for cx, cy, r, col in (
            (0.22, 0.88, min(w, h) * 0.036, QColor("#D97B48")),
            (0.76, 0.89, min(w, h) * 0.042, QColor("#B965C9")),
        ):
            p.setBrush(col)
            p.drawChord(
                QRectF(w * cx - r, h * cy - r, r * 2, r * 2),
                0,
                180 * 16,
            )

    def _draw_staghorn(
        self, p: QPainter, x: float, base_y: float, height: float, color: QColor
    ) -> None:
        pen = QPen(color, max(4.0, height * 0.075))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)

        branches = [
            ((0, 0), (-0.18, -0.45), (-0.42, -0.82)),
            ((0, -0.35), (0.04, -0.72), (-0.08, -1.0)),
            ((0, -0.25), (0.28, -0.60), (0.45, -0.86)),
            ((-0.18, -0.45), (-0.06, -0.76), None),
            ((0.28, -0.60), (0.16, -0.88), None),
        ]
        for pts in branches:
            path = QPainterPath()
            p0 = pts[0]
            path.moveTo(x + p0[0] * height, base_y + p0[1] * height)
            for pt in pts[1:]:
                if pt is not None:
                    path.lineTo(x + pt[0] * height, base_y + pt[1] * height)
            p.drawPath(path)

    def _draw_stone_monument(self, p: QPainter, w: float, h: float) -> QRectF:
        """Draw an ancient carved stone tablet with a recessed retro LCD bezel."""
        mon_w = min(w * 0.34, 460.0)
        mon_h = min(h * 0.30, 235.0)
        mon_x = (w - mon_w) * 0.5
        mon_y = h * 0.87 - mon_h

        # Soft underwater shadow behind stone
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 8, 24, 130))
        p.drawRoundedRect(QRectF(mon_x + 8, mon_y + 10, mon_w, mon_h + 12), 18, 18)

        # Carved arch/tablet silhouette
        tablet = QPainterPath()
        r = 22.0
        tablet.moveTo(mon_x - 10, mon_y + mon_h + 12)
        tablet.lineTo(mon_x - 4, mon_y + mon_h * 0.35)
        tablet.quadTo(mon_x + 4, mon_y, mon_x + mon_w * 0.14, mon_y)
        tablet.lineTo(mon_x + mon_w * 0.86, mon_y)
        tablet.quadTo(mon_x + mon_w - 4, mon_y, mon_x + mon_w + 4, mon_y + mon_h * 0.35)
        tablet.lineTo(mon_x + mon_w + 10, mon_y + mon_h + 12)
        tablet.closeSubpath()

        stone_grad = QLinearGradient(mon_x, mon_y, mon_x, mon_y + mon_h)
        stone_grad.setColorAt(0.0, QColor("#536878"))
        stone_grad.setColorAt(0.45, QColor("#3D4F5E"))
        stone_grad.setColorAt(1.0, QColor("#253340"))
        p.setBrush(stone_grad)
        p.setPen(QPen(QColor("#7890A2"), 2.0))
        p.drawPath(tablet)

        # Subtle moss accents on top stone shoulders
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(46, 122, 86, 145))
        p.drawEllipse(QRectF(mon_x + 14, mon_y - 4, mon_w * 0.24, 12))
        p.drawEllipse(QRectF(mon_x + mon_w * 0.68, mon_y - 3, mon_w * 0.18, 10))

        # Carved inner stone frame
        inner = QRectF(mon_x + 22, mon_y + 22, mon_w - 44, mon_h - 40)
        p.setBrush(QColor("#1A2632"))
        p.setPen(QPen(QColor("#607688"), 2.0))
        p.drawRoundedRect(inner, r * 0.45, r * 0.45)

        # Recessed LCD glass screen inside stone
        lcd = inner.adjusted(10, 10, -10, -10)
        lcd_grad = QLinearGradient(lcd.left(), lcd.top(), lcd.left(), lcd.bottom())
        lcd_grad.setColorAt(0.0, QColor("#081C24"))
        lcd_grad.setColorAt(1.0, QColor("#0D2832"))
        p.setBrush(lcd_grad)
        p.setPen(QPen(QColor("#2F5563"), 1.5))
        p.drawRoundedRect(lcd, 8, 8)

        return lcd

    def paint(self, painter: QPainter) -> None:
        w = float(self.width())
        h = float(self.height())
        if w <= 2 or h <= 2:
            return

        win = self.window()
        dpr = win.effectiveDevicePixelRatio() if win is not None else 1.0
        self._ensure_static_background(w, h, dpr)

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        if self._cached_bg is not None:
            painter.drawPixmap(
                QRectF(0, 0, w, h), self._cached_bg, QRectF(self._cached_bg.rect())
            )

        # Animated volumetric light shafts
        self._draw_light_shafts(painter, w, h)

        # Far fish (depth < 0.72, behind stone monument & foreground kelp)
        for fish in self._fish:
            if fish.depth < 0.72:
                self._draw_fish(painter, w, h, fish)

        # Stone monument real-time LCD clock readout
        self._draw_stone_clock(painter)

        # Swaying seagrass
        self._draw_seagrass(painter, w, h)

        # Near fish (depth >= 0.72)
        for fish in self._fish:
            if fish.depth >= 0.72:
                self._draw_fish(painter, w, h, fish)

        # Rising bubbles
        self._draw_bubbles(painter, w, h)

        # Gentle underwater vignette near top surface ripples
        self._draw_surface_ripples(painter, w, h)

    def _draw_light_shafts(self, p: QPainter, w: float, h: float) -> None:
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        rays = (
            (0.14, 0.08, 0.24, 52),
            (0.33, 0.11, 0.28, 66),
            (0.54, 0.09, 0.22, 48),
            (0.75, 0.12, 0.26, 40),
        )
        for idx, (rx, top_w, bot_w, alpha) in enumerate(rays):
            sway = math.sin(self._elapsed * 0.45 + idx * 1.4) * w * 0.025
            pulse = 0.82 + 0.18 * math.sin(self._elapsed * 0.7 + idx * 2.1)
            tx = w * rx + sway
            bx = tx + w * 0.11
            poly = QPolygonF(
                [
                    QPointF(tx - w * top_w * 0.5, 0),
                    QPointF(tx + w * top_w * 0.5, 0),
                    QPointF(bx + w * bot_w * 0.5, h * 0.88),
                    QPointF(bx - w * bot_w * 0.5, h * 0.88),
                ]
            )
            grad = QLinearGradient(tx, 0, bx, h * 0.88)
            grad.setColorAt(0.0, QColor(168, 238, 255, int(alpha * pulse)))
            grad.setColorAt(0.65, QColor(85, 198, 245, int(alpha * 0.35 * pulse)))
            grad.setColorAt(1.0, QColor(30, 120, 190, 0))
            p.setBrush(grad)
            p.drawPolygon(poly)
        p.restore()

    def _draw_surface_ripples(self, p: QPainter, w: float, h: float) -> None:
        p.save()
        pen = QPen(QColor(175, 242, 255, 70), 2.0)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for row in range(2):
            path = QPainterPath()
            y_base = 8.0 + row * 12.0
            for i in range(41):
                x = (i / 40.0) * w
                y = (
                    y_base
                    + math.sin(i * 0.45 + self._elapsed * (1.8 + row * 0.4)) * 3.5
                )
                if i == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            p.drawPath(path)
        p.restore()

    def _draw_seagrass(self, p: QPainter, w: float, h: float) -> None:
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        base_y = h * 0.89
        for blade in self._seagrass:
            bx = blade.x * w
            bh = blade.height * h
            sway1 = math.sin(self._elapsed * blade.speed + blade.phase) * 18.0
            sway2 = math.cos(self._elapsed * blade.speed * 0.8 + blade.phase) * 26.0

            path = QPainterPath()
            path.moveTo(bx - blade.width * 0.5, base_y)
            path.cubicTo(
                bx - blade.width * 0.3 + sway1 * 0.5,
                base_y - bh * 0.4,
                bx + sway2 * 0.7,
                base_y - bh * 0.75,
                bx + sway2,
                base_y - bh,
            )
            path.cubicTo(
                bx + sway2 * 0.7 + blade.width * 0.35,
                base_y - bh * 0.72,
                bx + blade.width * 0.45 + sway1 * 0.5,
                base_y - bh * 0.38,
                bx + blade.width * 0.5,
                base_y,
            )
            path.closeSubpath()
            p.setBrush(blade.color)
            p.drawPath(path)
        p.restore()

    def _draw_bubbles(self, p: QPainter, w: float, h: float) -> None:
        p.save()
        for b in self._bubbles:
            bx = (
                b.x + math.sin(self._elapsed * b.wobble_freq + b.phase) * b.wobble_amp
            ) * w
            by = b.y * h
            r = b.radius
            p.setPen(QPen(QColor(210, 246, 255, 195), 1.2))
            p.setBrush(QColor(150, 228, 255, 48))
            p.drawEllipse(QPointF(bx, by), r, r)

            # Specular crescent dot
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 210))
            p.drawEllipse(QPointF(bx - r * 0.32, by - r * 0.32), r * 0.26, r * 0.26)
        p.restore()

    def _draw_stone_clock(self, p: QPainter) -> None:
        lcd = self._stone_rect
        if lcd.isEmpty():
            return
        now = datetime.now()
        time_str = now.strftime("%H:%M:%S")
        date_str = f"{now.strftime('%Y-%m-%d')}  {WEEKDAYS_ZH[now.weekday()]}"

        p.save()
        # Faint background 88:88:88 LCD ghost segments for authentic retro feel
        header_rect = QRectF(
            lcd.left(), lcd.top() + 8, lcd.width(), lcd.height() * 0.18
        )
        time_rect = QRectF(
            lcd.left(),
            lcd.top() + lcd.height() * 0.24,
            lcd.width(),
            lcd.height() * 0.46,
        )
        date_rect = QRectF(
            lcd.left(),
            lcd.top() + lcd.height() * 0.72,
            lcd.width(),
            lcd.height() * 0.22,
        )

        hdr_font = QFont("Consolas", max(8, int(lcd.height() * 0.09)))
        hdr_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
        p.setFont(hdr_font)
        p.setPen(QColor("#5FA8A0"))
        p.drawText(
            header_rect, Qt.AlignmentFlag.AlignCenter, "AQUA LUMBAR · SYSTEM CLOCK"
        )

        # Main digital time
        dig_font = QFont("Consolas", max(18, int(lcd.height() * 0.33)))
        dig_font.setStyleHint(QFont.StyleHint.Monospace)
        dig_font.setBold(True)
        p.setFont(dig_font)

        # Ghost digits
        p.setPen(QColor(110, 255, 216, 22))
        p.drawText(time_rect, Qt.AlignmentFlag.AlignCenter, "88:88:88")

        # Glow + crisp digits
        p.setPen(QColor(110, 255, 216, 70))
        p.drawText(time_rect.translated(0, 1.5), Qt.AlignmentFlag.AlignCenter, time_str)
        p.setPen(QColor("#74FFE0"))
        p.drawText(time_rect, Qt.AlignmentFlag.AlignCenter, time_str)

        # Date string (no bold for CJK clarity)
        cjk_family = (
            "Microsoft YaHei UI" if sys.platform == "win32" else "Noto Sans CJK SC"
        )
        date_font = QFont(cjk_family, max(10, int(lcd.height() * 0.125)))
        p.setFont(date_font)
        p.setPen(QColor("#B6F5E8"))
        p.drawText(date_rect, Qt.AlignmentFlag.AlignCenter, date_str)
        p.restore()

    def _draw_fish(self, p: QPainter, w: float, h: float, fish: Fish) -> None:
        fx = fish.x * w
        fy = (
            fish.y + math.sin(self._elapsed * fish.vy_freq + fish.phase) * fish.vy_amp
        ) * h
        size = min(w, h) * 0.048 * fish.scale * (0.55 + 0.45 * fish.depth)
        wag = math.sin(self._elapsed * fish.tail_speed + fish.phase) * 0.28
        facing = 1.0 if fish.vx >= 0 else -1.0

        p.save()
        p.translate(fx, fy)
        p.scale(facing, 1.0)
        p.setOpacity(0.55 + 0.45 * fish.depth)

        if fish.species == "clown":
            self._paint_clownfish(p, size, wag)
        elif fish.species == "regal_tang":
            self._paint_regal_tang(p, size, wag)
        elif fish.species == "yellow_tang":
            self._paint_yellow_tang(p, size, wag)
        elif fish.species == "moorish":
            self._paint_moorish_idol(p, size, wag)
        elif fish.species == "flame_angel":
            self._paint_flame_angel(p, size, wag)
        else:
            self._paint_neon_tetra(p, size, wag)

        p.restore()

    def _paint_clownfish(self, p: QPainter, s: float, wag: float) -> None:
        # Tail
        tail = QPolygonF(
            [
                QPointF(-s * 0.68, 0),
                QPointF(-s * 1.15, -s * (0.34 + wag * 0.3)),
                QPointF(-s * 1.15, s * (0.34 - wag * 0.3)),
            ]
        )
        p.setPen(QPen(QColor("#1A1A1A"), 1.3))
        p.setBrush(QColor("#FF6D1A"))
        p.drawPolygon(tail)

        # Dorsal & ventral fins
        p.drawEllipse(QRectF(-s * 0.35, -s * 0.48, s * 0.55, s * 0.25))
        p.drawEllipse(QRectF(-s * 0.25, s * 0.24, s * 0.40, s * 0.20))

        # Body
        p.drawEllipse(QRectF(-s * 0.72, -s * 0.38, s * 1.44, s * 0.76))

        # White bands
        p.setBrush(QColor("#FFF8F0"))
        p.drawRoundedRect(QRectF(-s * 0.42, -s * 0.32, s * 0.16, s * 0.64), 3, 3)
        p.drawRoundedRect(QRectF(s * 0.08, -s * 0.36, s * 0.18, s * 0.72), 3, 3)

        # Eye
        self._paint_eye(p, s * 0.48, -s * 0.06, s * 0.09)

    def _paint_regal_tang(self, p: QPainter, s: float, wag: float) -> None:
        # Yellow wedge tail
        tail = QPolygonF(
            [
                QPointF(-s * 0.65, 0),
                QPointF(-s * 1.12, -s * (0.36 + wag * 0.3)),
                QPointF(-s * 1.12, s * (0.36 - wag * 0.3)),
            ]
        )
        p.setPen(QPen(QColor("#0A1530"), 1.2))
        p.setBrush(QColor("#FFD41A"))
        p.drawPolygon(tail)

        # Royal blue oval body
        p.setBrush(QColor("#1664E0"))
        p.drawEllipse(QRectF(-s * 0.72, -s * 0.44, s * 1.48, s * 0.88))

        # Black palette marking
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#0F1D3A"))
        p.drawEllipse(QRectF(-s * 0.36, -s * 0.36, s * 0.76, s * 0.44))
        p.setBrush(QColor("#1664E0"))
        p.drawEllipse(QRectF(-s * 0.16, -s * 0.22, s * 0.38, s * 0.24))

        self._paint_eye(p, s * 0.48, -s * 0.08, s * 0.085)

    def _paint_yellow_tang(self, p: QPainter, s: float, wag: float) -> None:
        tail = QPolygonF(
            [
                QPointF(-s * 0.52, 0),
                QPointF(-s * 0.96, -s * (0.35 + wag * 0.3)),
                QPointF(-s * 0.96, s * (0.35 - wag * 0.3)),
            ]
        )
        p.setPen(QPen(QColor("#997A00"), 1.2))
        p.setBrush(QColor("#FFE629"))
        p.drawPolygon(tail)

        # Tall disc body + pointy snout
        body = QPolygonF(
            [
                QPointF(s * 0.78, 0.04 * s),
                QPointF(s * 0.22, -s * 0.55),
                QPointF(-s * 0.36, -s * 0.46),
                QPointF(-s * 0.62, 0),
                QPointF(-s * 0.36, s * 0.48),
                QPointF(s * 0.22, s * 0.52),
            ]
        )
        p.drawPolygon(body)
        self._paint_eye(p, s * 0.38, -s * 0.08, s * 0.08)

    def _paint_moorish_idol(self, p: QPainter, s: float, wag: float) -> None:
        # Trailing dorsal streamer
        pennant = QPainterPath()
        pennant.moveTo(s * 0.08, -s * 0.48)
        pennant.cubicTo(
            -s * 0.25,
            -s * 1.12,
            -s * 0.85,
            -s * (1.22 + wag * 0.35),
            -s * 1.35,
            -s * (0.92 + wag * 0.45),
        )
        pennant.cubicTo(
            -s * 0.75,
            -s * (0.98 + wag * 0.3),
            -s * 0.32,
            -s * 0.82,
            -s * 0.14,
            -s * 0.42,
        )
        pennant.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#F7F9FC"))
        p.drawPath(pennant)

        # Black tail
        tail = QPolygonF(
            [
                QPointF(-s * 0.48, 0),
                QPointF(-s * 0.92, -s * (0.34 + wag * 0.28)),
                QPointF(-s * 0.92, s * (0.34 - wag * 0.28)),
            ]
        )
        p.setBrush(QColor("#1A1F28"))
        p.drawPolygon(tail)

        # Disc body
        body = QPolygonF(
            [
                QPointF(s * 0.84, s * 0.08),
                QPointF(s * 0.24, -s * 0.56),
                QPointF(-s * 0.32, -s * 0.44),
                QPointF(-s * 0.56, 0),
                QPointF(-s * 0.32, s * 0.54),
                QPointF(s * 0.28, s * 0.46),
            ]
        )
        p.setBrush(QColor("#F5F7FA"))
        p.setPen(QPen(QColor("#1C222B"), 1.2))
        p.drawPolygon(body)

        # Gold rear tint & bold black bands
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#F7C824"))
        p.drawPolygon(
            QPolygonF(
                [
                    QPointF(-s * 0.04, -s * 0.45),
                    QPointF(-s * 0.32, -s * 0.40),
                    QPointF(-s * 0.50, 0),
                    QPointF(-s * 0.30, s * 0.48),
                    QPointF(-s * 0.04, s * 0.44),
                ]
            )
        )
        p.setBrush(QColor("#181D26"))
        p.drawRect(QRectF(s * 0.08, -s * 0.42, s * 0.18, s * 0.82))
        p.drawRect(QRectF(-s * 0.36, -s * 0.36, s * 0.14, s * 0.72))

        self._paint_eye(p, s * 0.36, -s * 0.10, s * 0.08)

    def _paint_flame_angel(self, p: QPainter, s: float, wag: float) -> None:
        tail = QPolygonF(
            [
                QPointF(-s * 0.58, 0),
                QPointF(-s * 1.0, -s * (0.34 + wag * 0.3)),
                QPointF(-s * 1.0, s * (0.34 - wag * 0.3)),
            ]
        )
        p.setPen(QPen(QColor("#331122"), 1.2))
        p.setBrush(QColor("#FF3C20"))
        p.drawPolygon(tail)

        grad = QLinearGradient(-s * 0.6, 0, s * 0.7, 0)
        grad.setColorAt(0.0, QColor("#FF2A18"))
        grad.setColorAt(0.6, QColor("#FF6E1A"))
        grad.setColorAt(1.0, QColor("#FF421A"))
        p.setBrush(grad)
        p.drawEllipse(QRectF(-s * 0.64, -s * 0.44, s * 1.32, s * 0.88))

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1A1320"))
        for bx in (-s * 0.28, -s * 0.04, s * 0.18):
            p.drawRoundedRect(QRectF(bx, -s * 0.34, s * 0.08, s * 0.68), 2, 2)

        self._paint_eye(p, s * 0.44, -s * 0.08, s * 0.08)

    def _paint_neon_tetra(self, p: QPainter, s: float, wag: float) -> None:
        tail = QPolygonF(
            [
                QPointF(-s * 0.55, 0),
                QPointF(-s * 0.96, -s * (0.28 + wag * 0.25)),
                QPointF(-s * 0.96, s * (0.28 - wag * 0.25)),
            ]
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FF304F"))
        p.drawPolygon(tail)

        p.setBrush(QColor("#D8ECFF"))
        p.drawEllipse(QRectF(-s * 0.62, -s * 0.25, s * 1.24, s * 0.50))

        # Iridescent cyan neon streak
        p.setBrush(QColor("#00F2FF"))
        p.drawRoundedRect(QRectF(-s * 0.48, -s * 0.11, s * 0.96, s * 0.13), 2, 2)

        # Red lower tail section
        p.setBrush(QColor("#FF2848"))
        p.drawRoundedRect(QRectF(-s * 0.56, 0.0, s * 0.52, s * 0.18), 2, 2)

        self._paint_eye(p, s * 0.40, -s * 0.04, s * 0.07)

    @staticmethod
    def _paint_eye(p: QPainter, x: float, y: float, r: float) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(x, y), r, r)
        p.setBrush(QColor("#0B0E14"))
        p.drawEllipse(QPointF(x + r * 0.15, y), r * 0.58, r * 0.58)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(x + r * 0.28, y - r * 0.22), r * 0.22, r * 0.22)
