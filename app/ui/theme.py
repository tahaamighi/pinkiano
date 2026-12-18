"""Theme color tokens, Qt stylesheet builder, vector icons, and glass background renderer."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from app.core.i18n import THEMES

BLACK = "#17181B"
WHITE = "#F2EEE4"


def _hex_rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _rgba(hex_color: str, alpha: int) -> str:
    r, g, b = _hex_rgb(hex_color)
    return f"rgba({r},{g},{b},{alpha})"


def contrast_text(hex_color: str) -> str:
    """Pick crisp dark or white text based on perceptual luminance."""
    r, g, b = _hex_rgb(hex_color)
    luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    return "#120E1B" if luminance > 0.56 else "#FFFFFF"


def mix_hex(hex_a: str, hex_b: str, t: float) -> str:
    ra, ga, ba = _hex_rgb(hex_a)
    rb, gb, bb = _hex_rgb(hex_b)
    r = round(ra + (rb - ra) * t)
    g = round(ga + (gb - ga) * t)
    b = round(ba + (bb - ba) * t)
    return f"#{r:02X}{g:02X}{b:02X}"


def theme_tokens(theme, glass_alpha: int = 168) -> dict[str, str]:
    win, panel, accent = theme[1], theme[2], theme[3]
    header_alpha = min(240, max(70, glass_alpha + 26))
    return {
        "win": win,
        "panel": panel,
        "accent": accent,
        "accent_text": contrast_text(accent),
        "header_bg": _rgba(win, header_alpha),
        "card_bg": _rgba(panel, glass_alpha),
        "card_alt": _rgba(mix_hex(win, panel, 0.5), min(240, glass_alpha + 20)),
        "input_bg": _rgba(win, 200),
        "surface": _rgba(mix_hex(panel, "#FFFFFF", 0.12), 205),
        "surface_hover": _rgba(mix_hex(panel, "#FFFFFF", 0.22), 225),
        "border": "rgba(255,255,255,34)",
        "border_strong": "rgba(255,255,255,58)",
        "popup_bg": mix_hex(win, panel, 0.72),
    }


def draw_vector_icon(
    painter: QPainter,
    kind: str,
    rect: QRectF,
    color: QColor,
    stroke: float = 1.8,
) -> None:
    """Draw sharp, uniform vector icons without relying on OS font glyphs."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(color, stroke, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    cx, cy = rect.center().x(), rect.center().y()
    s = min(rect.width(), rect.height()) * 0.5

    if kind == "prev":
        path = QPainterPath()
        path.moveTo(cx + s * 0.25, cy - s * 0.52)
        path.lineTo(cx - s * 0.30, cy)
        path.lineTo(cx + s * 0.25, cy + s * 0.52)
        painter.drawPath(path)
    elif kind == "next":
        path = QPainterPath()
        path.moveTo(cx - s * 0.25, cy - s * 0.52)
        path.lineTo(cx + s * 0.30, cy)
        path.lineTo(cx - s * 0.25, cy + s * 0.52)
        painter.drawPath(path)
    elif kind == "down":
        path = QPainterPath()
        path.moveTo(cx - s * 0.48, cy - s * 0.20)
        path.lineTo(cx, cy + s * 0.28)
        path.lineTo(cx + s * 0.48, cy - s * 0.20)
        painter.drawPath(path)
    elif kind in ("star", "star_filled"):
        pts = []
        for i in range(10):
            angle = -math.pi / 2 + i * math.pi / 5
            rad = s * (0.78 if i % 2 == 0 else 0.34)
            pts.append(QPointF(cx + rad * math.cos(angle), cy + rad * math.sin(angle)))
        if kind == "star_filled":
            painter.setBrush(color)
        painter.drawPolygon(QPolygonF(pts))
    elif kind == "save":
        box = QRectF(cx - s * 0.58, cy - s * 0.58, s * 1.16, s * 1.16)
        painter.drawRoundedRect(box, 2.0, 2.0)
        painter.drawRect(QRectF(cx - s * 0.32, cy - s * 0.58, s * 0.64, s * 0.36))
        painter.drawRect(QRectF(cx - s * 0.34, cy + s * 0.08, s * 0.68, s * 0.50))
    elif kind == "layout":
        outer = QRectF(cx - s * 0.64, cy - s * 0.54, s * 1.28, s * 1.08)
        painter.drawRoundedRect(outer, 2.2, 2.2)
        painter.drawLine(
            QPointF(cx - s * 0.16, outer.top()), QPointF(cx - s * 0.16, outer.bottom())
        )
        painter.drawLine(
            QPointF(cx - s * 0.16, cy), QPointF(outer.right(), cy)
        )
    elif kind == "settings":
        gear = QPainterPath()
        gear.setFillRule(Qt.OddEvenFill)
        r_in, r_out = s * 0.54, s * 0.80
        teeth = 8
        pts: list[QPointF] = []
        for i in range(teeth):
            ang = i * math.tau / teeth
            for offset, rad in ((-0.19, r_in), (-0.11, r_out), (0.11, r_out), (0.19, r_in)):
                a = ang + offset
                pts.append(QPointF(cx + rad * math.cos(a), cy + rad * math.sin(a)))
        gear.moveTo(pts[0])
        for p in pts[1:]:
            gear.lineTo(p)
        gear.closeSubpath()
        hole_r = s * 0.27
        gear.addEllipse(QPointF(cx, cy), hole_r, hole_r)
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawPath(gear)
    elif kind == "volume":
        painter.setBrush(color)
        cone = QPolygonF(
            [
                QPointF(cx - s * 0.60, cy - s * 0.20),
                QPointF(cx - s * 0.30, cy - s * 0.20),
                QPointF(cx + s * 0.05, cy - s * 0.50),
                QPointF(cx + s * 0.05, cy + s * 0.50),
                QPointF(cx - s * 0.30, cy + s * 0.20),
                QPointF(cx - s * 0.60, cy + s * 0.20),
            ]
        )
        painter.drawPolygon(cone)
        painter.setBrush(Qt.NoBrush)
        painter.drawArc(
            QRectF(cx - s * 0.05, cy - s * 0.36, s * 0.50, s * 0.72),
            -55 * 16,
            110 * 16,
        )
        painter.drawArc(
            QRectF(cx + s * 0.05, cy - s * 0.60, s * 0.72, s * 1.20),
            -55 * 16,
            110 * 16,
        )
    elif kind == "theory":
        left_page = QPainterPath()
        left_page.moveTo(cx, cy - s * 0.40)
        left_page.lineTo(cx - s * 0.66, cy - s * 0.56)
        left_page.lineTo(cx - s * 0.66, cy + s * 0.44)
        left_page.lineTo(cx, cy + s * 0.58)
        left_page.closeSubpath()
        right_page = QPainterPath()
        right_page.moveTo(cx, cy - s * 0.40)
        right_page.lineTo(cx + s * 0.66, cy - s * 0.56)
        right_page.lineTo(cx + s * 0.66, cy + s * 0.44)
        right_page.lineTo(cx, cy + s * 0.58)
        right_page.closeSubpath()
        painter.drawPath(left_page)
        painter.drawPath(right_page)
    elif kind == "beta":
        flask = QPainterPath()
        flask.moveTo(cx - s * 0.24, cy - s * 0.62)
        flask.lineTo(cx + s * 0.24, cy - s * 0.62)
        flask.moveTo(cx - s * 0.16, cy - s * 0.62)
        flask.lineTo(cx - s * 0.16, cy - s * 0.18)
        flask.lineTo(cx - s * 0.62, cy + s * 0.48)
        flask.lineTo(cx - s * 0.46, cy + s * 0.64)
        flask.lineTo(cx + s * 0.46, cy + s * 0.64)
        flask.lineTo(cx + s * 0.62, cy + s * 0.48)
        flask.lineTo(cx + s * 0.16, cy - s * 0.18)
        flask.lineTo(cx + s * 0.16, cy - s * 0.62)
        painter.drawPath(flask)

    elif kind == "layers":
        top_layer = QPolygonF(
            [
                QPointF(cx, cy - s * 0.60),
                QPointF(cx + s * 0.62, cy - s * 0.24),
                QPointF(cx, cy + s * 0.12),
                QPointF(cx - s * 0.62, cy - s * 0.24),
            ]
        )
        painter.drawPolygon(top_layer)
        mid = QPainterPath()
        mid.moveTo(cx - s * 0.62, cy + s * 0.08)
        mid.lineTo(cx, cy + s * 0.44)
        mid.lineTo(cx + s * 0.62, cy + s * 0.08)
        painter.drawPath(mid)
        bot = QPainterPath()
        bot.moveTo(cx - s * 0.62, cy + s * 0.36)
        bot.lineTo(cx, cy + s * 0.72)
        bot.lineTo(cx + s * 0.62, cy + s * 0.36)
        painter.drawPath(bot)

    painter.restore()


def style_sheet(theme, glass_alpha: int = 168) -> str:
    t = theme_tokens(theme, glass_alpha)
    accent = t["accent"]
    return f"""
        QWidget {{ color: #F7F5FC; background: transparent; font-family: 'Segoe UI'; font-size: 10pt; }}
        QToolTip {{ color: #FFFFFF; background: {t['popup_bg']}; border: 1px solid {accent}; padding: 6px 9px; border-radius: 7px; }}
        QFrame#header {{ background: {t['header_bg']}; border: 1px solid {t['border']}; border-top: 1px solid {t['border_strong']}; border-radius: 15px; }}
        QFrame#card, QFrame#pianoCard, QFrame#sidebar {{ background: {t['card_bg']}; border: 1px solid {t['border']}; border-top: 1px solid {t['border_strong']}; border-radius: 15px; }}
        QFrame#vSep {{ background: {t['border']}; border: none; }}
        QFrame#hSep {{ background: {t['border']}; border: none; }}
        QLabel#eyebrow {{ color: {accent}; font-size: 8pt; font-weight: 700; letter-spacing: 0.7px; }}
        QLabel#brand {{ color: #FFFFFF; font-size: 18pt; font-weight: 800; }}
        QLabel#subtitle, QLabel#muted {{ color: rgba(235,232,248,155); font-size: 8.5pt; font-weight: 600; }}
        QLabel#chordName {{ color: {accent}; font-size: 25pt; font-weight: 800; letter-spacing: 0.4px; }}
        QLabel#chordEmpty {{ color: rgba(235,232,248,145); font-size: 12pt; font-weight: 600; }}
        QLabel#noteChip {{ color: #F8F7FC; background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 7px; padding: 4px 10px; font-size: 10.5pt; font-weight: 700; }}
        QLabel#volLabel {{ color: rgba(247,245,252,205); font-size: 9pt; font-weight: 700; min-width: 34px; }}
        QPushButton {{ color: #F7F5FC; background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 9px; padding: 7px 13px; min-height: 20px; font-weight: 600; }}
        QPushButton:hover {{ background: {t['surface_hover']}; border-color: {accent}; }}
        QPushButton:pressed, QPushButton:checked {{ color: {t['accent_text']}; background: {accent}; border-color: {accent}; }}
        QComboBox, QLineEdit {{ color: #F7F5FC; background: {t['input_bg']}; border: 1px solid {t['border']}; border-radius: 9px; padding: 6px 10px; min-height: 20px; selection-background-color: {accent}; selection-color: {t['accent_text']}; }}
        QComboBox {{ padding-right: 24px; }}
        QComboBox:hover, QLineEdit:hover, QLineEdit:focus {{ border-color: {accent}; }}
        QComboBox::drop-down {{ border: 0; width: 22px; background: transparent; }}
        QComboBox::down-arrow {{ image: none; width: 0px; height: 0px; }}
        QComboBox QAbstractItemView {{ color: #F7F5FC; background: {t['popup_bg']}; border: 1px solid {t['border_strong']}; selection-background-color: {accent}; selection-color: {t['accent_text']}; padding: 5px; outline: 0; }}
        QSlider::groove:horizontal {{ height: 8px; border-radius: 4px; background: rgba(255,255,255,48); }}
        QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 4px; }}
        QSlider::handle:horizontal {{ width: 18px; height: 18px; margin: -6px 0; border-radius: 9px; background: #FFFFFF; border: 3px solid {accent}; }}
        QSlider#masterVolumeSlider::groove:horizontal {{ height: 10px; border-radius: 5px; background: rgba(255,255,255,42); border: 1px solid rgba(255,255,255,42); }}
        QSlider#masterVolumeSlider::sub-page:horizontal {{ background: {accent}; border-radius: 5px; }}
        QSlider#masterVolumeSlider::handle:horizontal {{ width: 20px; height: 20px; margin: -6px 0; border-radius: 10px; background: #FFFFFF; border: 3px solid {accent}; }}
        QSlider#masterVolumeSlider::handle:horizontal:hover {{ background: {accent}; border-color: #FFFFFF; }}
        QCheckBox {{ spacing: 9px; }}
        QCheckBox::indicator {{ width: 17px; height: 17px; border-radius: 5px; border: 1px solid {t['border_strong']}; background: {t['input_bg']}; }}
        QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; }}
        QTabWidget::pane {{ background: {t['card_alt']}; border: 1px solid {t['border']}; border-radius: 12px; top: -1px; }}
        QTabBar::tab {{ color: rgba(235,232,248,165); background: {t['input_bg']}; border: 1px solid {t['border']}; padding: 8px 16px; margin-right: 6px; border-top-left-radius: 9px; border-top-right-radius: 9px; font-weight: 600; }}
        QTabBar::tab:selected {{ color: #FFFFFF; background: {t['card_alt']}; border-bottom: 2px solid {accent}; }}
        QScrollArea {{ background: transparent; border: none; }}
        QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
        QScrollBar::handle:vertical {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 5px; min-height: 28px; }}
        QScrollBar::handle:vertical:hover {{ background: {t['surface_hover']}; border-color: {accent}; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical, QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; height: 0px; }}
        QMessageBox {{ background: {t['win']}; }}
    """


_BACKGROUNDS: dict[tuple, QPixmap] = {}  # static cache when gradient animation is OFF


def _draw_glows_and_base(
    painter: QPainter, w: int, h: int, theme: tuple, phase: float = 0.0, animated: bool = False
) -> None:
    area = QRectF(0, 0, w, h)
    if animated:
        # Keep the geometry and glows nearly stationary; only a subtle shift is visible.
        shift = 0.5 + 0.12 * math.sin(phase)
        grad = QLinearGradient(w * 0.15 * shift, 0, w * (1.0 - 0.15 * shift), h)
        grad.setColorAt(0.0, QColor(theme[2]))
        grad.setColorAt(0.55, QColor(mix_hex(theme[2], theme[1], 0.55)))
        grad.setColorAt(1.0, QColor(theme[1]))
    else:
        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0, QColor(theme[2]))
        grad.setColorAt(1, QColor(theme[1]))
    painter.fillRect(area, grad)

    if animated:
        glows = (
            (0.16 + 0.10 * math.sin(phase), 0.08 + 0.08 * math.cos(phase * 0.8), theme[3], 170),
            (0.55 + 0.14 * math.cos(phase * 0.65), 0.90 - 0.10 * math.sin(phase * 0.9), theme[6], 165),
            (0.88 - 0.08 * math.sin(phase * 0.75), 0.18 + 0.12 * math.cos(phase * 0.55), theme[3], 150),
        )
    else:
        glows = (
            (0.12, 0.0, theme[3], 155),
            (0.55, 1.0, theme[6], 155),
            (0.92, 0.1, theme[3], 155),
        )

    radius = max(w, h) * 0.44
    for x, y, color, alpha in glows:
        glow = QRadialGradient(QPointF(w * x, h * y), radius)
        inner, outer = QColor(color), QColor(color)
        inner.setAlpha(alpha)
        outer.setAlpha(0)
        glow.setColorAt(0, inner)
        glow.setColorAt(1, outer)
        painter.fillRect(area, glow)


def paint_glass_background(widget: QWidget, settings: dict, phase: float = 0.0) -> None:
    """Gradient and atmospheric glows seen through the translucent glass panels."""
    theme = THEMES[settings["theme"]]
    w, h = widget.width(), widget.height()
    if w <= 0 or h <= 0:
        return
    if settings.get("gradient_animation", True):
        painter = QPainter(widget)
        painter.setRenderHint(QPainter.Antialiasing)
        _draw_glows_and_base(painter, w, h, theme, phase=phase, animated=True)
        painter.end()
        return

    ratio = widget.devicePixelRatioF()
    key = (w, h, ratio, settings["theme"])
    pixmap = _BACKGROUNDS.get(key)
    if pixmap is None:
        pixmap = QPixmap(round(w * ratio), round(h * ratio))
        pixmap.setDevicePixelRatio(ratio)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        _draw_glows_and_base(painter, w, h, theme, phase=0.0, animated=False)
        painter.end()
        if len(_BACKGROUNDS) > 8:
            _BACKGROUNDS.clear()
        _BACKGROUNDS[key] = pixmap
    QPainter(widget).drawPixmap(0, 0, pixmap)
