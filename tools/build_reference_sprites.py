"""Build transparent pixel sprites from the supplied sticker sheet.

Usage: python tools/build_reference_sprites.py path/to/sticker-sheet.png
"""

from __future__ import annotations

import sys
from collections import deque
from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter

SPRITES = {
    # Use the second-row excited pose: its open eye and mouth are cleaner than
    # the exaggerated laughing face in the top-left sticker.
    "idle_happy": QRect(45, 345, 310, 295),
    "idle_cool": QRect(370, 985, 300, 225),
    "idle_sneeze": QRect(45, 995, 300, 220),
    "drag_angry": QRect(45, 670, 310, 270),
    # Use the pillow pose instead of the blue-cloud pose for a more restrained
    # and consistent sleeping palette.
    "sleep": QRect(675, 45, 325, 275),
    "click_cute": QRect(390, 665, 265, 285),
    "click_love": QRect(690, 1250, 305, 240),
}
OUTPUT_SIZE = 128
CONTENT_SIZE = 116


def is_coloured(pixel: QColor) -> bool:
    red, green, blue = pixel.red(), pixel.green(), pixel.blue()
    spread = max(red, green, blue) - min(red, green, blue)
    return min(red, green, blue) < 220 or (spread > 18 and min(red, green, blue) < 246)


def largest_component(image: QImage) -> set[tuple[int, int]]:
    width, height = image.width(), image.height()
    foreground = {
        (x, y)
        for y in range(height)
        for x in range(width)
        if is_coloured(image.pixelColor(x, y))
    }
    best: set[tuple[int, int]] = set()
    while foreground:
        start = foreground.pop()
        component = {start}
        queue = deque([start])
        while queue:
            x, y = queue.popleft()
            for neighbour in (
                (x - 1, y),
                (x + 1, y),
                (x, y - 1),
                (x, y + 1),
                (x - 1, y - 1),
                (x + 1, y - 1),
                (x - 1, y + 1),
                (x + 1, y + 1),
            ):
                if neighbour in foreground:
                    foreground.remove(neighbour)
                    component.add(neighbour)
                    queue.append(neighbour)
        if len(component) > len(best):
            best = component
    return best


def fill_enclosed_whites(
    component: set[tuple[int, int]], width: int, height: int
) -> set[tuple[int, int]]:
    outside: set[tuple[int, int]] = set()
    queue: deque[tuple[int, int]] = deque()
    for x in range(width):
        queue.extend(((x, 0), (x, height - 1)))
    for y in range(height):
        queue.extend(((0, y), (width - 1, y)))
    while queue:
        point = queue.popleft()
        x, y = point
        if point in outside or point in component or not (0 <= x < width and 0 <= y < height):
            continue
        outside.add(point)
        queue.extend(((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)))
    return component | {
        (x, y)
        for y in range(height)
        for x in range(width)
        if (x, y) not in component and (x, y) not in outside
    }


def extract(source: QImage, rect: QRect) -> QImage:
    crop = source.copy(rect).convertToFormat(QImage.Format.Format_ARGB32)
    selected = fill_enclosed_whites(
        largest_component(crop), crop.width(), crop.height()
    )
    result = QImage(crop.size(), QImage.Format.Format_ARGB32)
    result.fill(Qt.GlobalColor.transparent)
    for x, y in selected:
        colour = crop.pixelColor(x, y)
        colour.setAlpha(255)
        result.setPixelColor(x, y, colour)

    xs = [x for x, _ in selected]
    ys = [y for _, y in selected]
    bounds = QRect(min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)
    character = result.copy(bounds)
    scale = min(CONTENT_SIZE / character.width(), CONTENT_SIZE / character.height())
    character = character.scaled(
        max(1, round(character.width() * scale)),
        max(1, round(character.height() * scale)),
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.FastTransformation,
    )
    canvas = QImage(OUTPUT_SIZE, OUTPUT_SIZE, QImage.Format.Format_ARGB32)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.drawImage(
        (OUTPUT_SIZE - character.width()) // 2,
        OUTPUT_SIZE - character.height() - 2,
        character,
    )
    painter.end()
    return canvas


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("Pass the reference sticker-sheet path as the only argument.")
    source_path = Path(sys.argv[1])
    source = QImage(str(source_path))
    if source.isNull():
        raise SystemExit(f"Cannot load reference image: {source_path}")
    output_dir = Path(__file__).parents[1] / "src" / "pixel_pet" / "assets" / "sprites"
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, rect in SPRITES.items():
        output = output_dir / f"{name}.png"
        if not extract(source, rect).save(str(output), "PNG"):
            raise SystemExit(f"Cannot save sprite: {output}")
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
