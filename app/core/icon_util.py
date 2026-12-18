"""Automatic PNG-to-ICO converter and Windows taskbar/window icon loader."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

from .paths import ROOT, resource

ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)


def _qimage_to_bmp_ico_entry(image) -> bytes:
    """Encode a scaled QImage into a 32-bit BGRA DIB + 1bpp AND mask entry for Windows ICO."""
    from PySide6.QtGui import QImage

    rgba = image.convertToFormat(QImage.Format_RGBA8888)
    w, h = rgba.width(), rgba.height()
    bpl = rgba.bytesPerLine()
    raw = bytes(rgba.constBits())[: bpl * h]

    # Flip vertically (bottom-up DIB) and convert RGBA -> BGRA
    xor_rows = bytearray()
    for y in range(h - 1, -1, -1):
        row = raw[y * bpl : y * bpl + w * 4]
        bgra = bytearray(w * 4)
        bgra[0::4] = row[2::4]
        bgra[1::4] = row[1::4]
        bgra[2::4] = row[0::4]
        bgra[3::4] = row[3::4]
        xor_rows.extend(bgra)

    and_stride = ((w + 31) // 32) * 4
    and_mask = bytes(and_stride * h)
    header = struct.pack(
        "<IiiHHIIiiII",
        40,
        w,
        h * 2,
        1,
        32,
        0,
        len(xor_rows),
        0,
        0,
        0,
        0,
    )
    return header + bytes(xor_rows) + and_mask


def _qimage_to_png_bytes(image) -> bytes:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    buf_data = QByteArray()
    buf = QBuffer(buf_data)
    buf.open(QIODevice.WriteOnly)
    image.save(buf, "PNG")
    buf.close()
    return bytes(buf_data)


def png_to_ico(png_path: Path, ico_path: Path) -> bool:
    """Convert a PNG image into a standard multi-resolution Windows .ico file using PySide6."""
    if not png_path.is_file():
        return False
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    src = QImage(str(png_path))
    if src.isNull():
        return False

    frames: list[tuple[int, int, bytes]] = []
    for size in ICON_SIZES:
        scaled = src.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        # Pad onto transparent square canvas if non-square
        if scaled.width() != size or scaled.height() != size:
            canvas = QImage(size, size, QImage.Format_RGBA8888)
            canvas.fill(0)
            from PySide6.QtGui import QPainter

            painter = QPainter(canvas)
            painter.drawImage((size - scaled.width()) // 2, (size - scaled.height()) // 2, scaled)
            painter.end()
            scaled = canvas
        payload = _qimage_to_png_bytes(scaled) if size >= 256 else _qimage_to_bmp_ico_entry(scaled)
        frames.append((size, size, payload))

    count = len(frames)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    entries = bytearray()
    data = bytearray()
    for w, h, payload in frames:
        entries.extend(
            struct.pack(
                "<BBBBHHII",
                0 if w >= 256 else w,
                0 if h >= 256 else h,
                0,
                0,
                1,
                32,
                len(payload),
                offset,
            )
        )
        data.extend(payload)
        offset += len(payload)

    ico_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = ico_path.with_suffix(".ico.tmp")
    tmp.write_bytes(header + bytes(entries) + bytes(data))
    tmp.replace(ico_path)
    return True


def ensure_ico_from_png(
    png_path: Path | None = None, ico_path: Path | None = None, force: bool = False
) -> Path | None:
    """Create or refresh icon.ico from icon.png if missing or older than icon.png."""
    src = png_path or (ROOT / "icon.png")
    dst = ico_path or (ROOT / "icon.ico")
    if not src.is_file():
        return dst if dst.is_file() else None
    try:
        needs_build = force or (not dst.is_file()) or (src.stat().st_mtime > dst.stat().st_mtime)
    except OSError:
        needs_build = True
    if needs_build:
        if not png_to_ico(src, dst):
            return dst if dst.is_file() else None
    return dst


def load_app_icon():
    """Build a crisp QIcon from icon.ico / icon.png in ROOT or bundled resources."""
    from PySide6.QtGui import QIcon

    icon = QIcon()
    seen: set[str] = set()
    for name in ("icon.ico", "icon.png", "assets/icon.ico", "assets/icon.png"):
        path = resource(name)
        if path.is_file():
            key = str(path).lower()
            if key not in seen:
                seen.add(key)
                if path.suffix.lower() == ".ico":
                    ico = QIcon(str(path))
                    if not ico.isNull():
                        return ico
                icon.addFile(str(path))
    return icon


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    src = Path(args[0]) if len(args) >= 1 else ROOT / "icon.png"
    dst = Path(args[1]) if len(args) >= 2 else ROOT / "icon.ico"
    if not src.is_file():
        if dst.is_file():
            print(f"[INFO] Using existing {dst.name} (icon.png not found).")
            return 0
        print("[INFO] No icon.png found; skipping ICO generation.")
        return 0
    if ensure_ico_from_png(src, dst):
        print(f"[OK] Icon ready: {dst}")
        return 0
    print(f"[WARNING] Failed to convert {src} to {dst}.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
