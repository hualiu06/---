"""Generate deterministic placeholder pixel-art sprites for animation testing.

The generator intentionally uses a tiny 32x32 working canvas and nearest-neighbour
scaling so the result stays crisp at the application's 128x128 sprite size. It is
not intended to replace the final art direction; it makes animation timing and
state transitions easy to test without external image services.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter

WORK_SIZE = 32
OUTPUT_SIZE = 128
OUTPUT_DIR = Path(__file__).parents[1] / "src" / "pixel_pet" / "assets" / "sprites"

OUTLINE = QColor("#2b2032")
RED = QColor("#e84f38")
ORANGE = QColor("#ff7849")
LIGHT_RED = QColor("#ff9a62")
CREAM = QColor("#fff3e8")
BLUE = QColor("#3d79a7")
BLUE_LIGHT = QColor("#67b6c4")
BODY = QColor("#24334f")
BODY_LIGHT = QColor("#38506c")
YELLOW = QColor("#ffd166")
PINK = QColor("#ff6b7a")


def rect(painter: QPainter, x: int, y: int, width: int, height: int, colour: QColor) -> None:
    painter.fillRect(x, y, width, height, colour)


def draw_heart(painter: QPainter, x: int, y: int, colour: QColor) -> None:
    rect(painter, x + 1, y, 2, 1, colour)
    rect(painter, x + 4, y, 2, 1, colour)
    rect(painter, x, y + 1, 7, 2, colour)
    rect(painter, x + 1, y + 3, 5, 1, colour)
    rect(painter, x + 2, y + 4, 3, 1, colour)


def draw_sparkle(painter: QPainter, x: int, y: int, colour: QColor) -> None:
    rect(painter, x + 1, y, 1, 4, colour)
    rect(painter, x, y + 1, 3, 1, colour)


def draw_base(
    painter: QPainter,
    *,
    bob: int = 0,
    eye: str = "open",
    glasses: bool = False,
    angry: bool = False,
    sleep: bool = False,
    head_shift: int = 0,
    leg_shift: int = 0,
) -> None:
    """Draw one compact red dragon-horse pose on the 32x32 canvas."""

    y = bob
    # Ground shadow and dark hind body.
    rect(painter, 8, 29 + y, 18, 1, QColor("#151d31"))
    rect(painter, 14, 17 + y, 12, 9, OUTLINE)
    rect(painter, 15, 18 + y, 11, 7, BODY)
    rect(painter, 18, 19 + y, 7, 4, BODY_LIGHT)
    rect(painter, 24, 20 + y, 5, 2, OUTLINE)
    rect(painter, 27, 18 + y, 3, 2, BLUE)
    rect(painter, 29, 16 + y, 2, 3, BLUE_LIGHT)

    # Legs, with a small alternating stride for the test frames.
    rect(painter, 16, 24 + y + leg_shift, 3, 6 - leg_shift, OUTLINE)
    rect(painter, 17, 25 + y + leg_shift, 2, 5 - leg_shift, BLUE)
    rect(painter, 23, 24 + y - leg_shift, 3, 6 + leg_shift, OUTLINE)
    rect(painter, 24, 25 + y - leg_shift, 2, 5 + leg_shift, BLUE_LIGHT)

    # Neck, mane and bright red head.
    rect(painter, 9, 14 + y, 8, 11, OUTLINE)
    rect(painter, 11, 14 + y, 5, 10, RED)
    rect(painter, 14, 15 + y, 3, 8, ORANGE)
    rect(painter, 8, 7 + y + head_shift, 9, 10, OUTLINE)
    rect(painter, 9, 7 + y + head_shift, 8, 8, RED)
    rect(painter, 7, 10 + y + head_shift, 4, 5, OUTLINE)
    rect(painter, 6, 11 + y + head_shift, 6, 3, ORANGE)
    rect(painter, 8, 14 + y + head_shift, 4, 2, LIGHT_RED)

    # Ears / horns.
    rect(painter, 9, 4 + y + head_shift, 3, 4, OUTLINE)
    rect(painter, 10, 4 + y + head_shift, 1, 3, ORANGE)
    rect(painter, 14, 4 + y + head_shift, 3, 4, OUTLINE)
    rect(painter, 15, 4 + y + head_shift, 1, 3, YELLOW)

    # Blue mane blocks give the silhouette a recognizable pixel edge.
    rect(painter, 16, 8 + y + head_shift, 3, 3, BLUE)
    rect(painter, 17, 11 + y + head_shift, 3, 3, BLUE_LIGHT)
    rect(painter, 16, 14 + y, 3, 4, BLUE)
    rect(painter, 17, 18 + y, 3, 4, BLUE_LIGHT)

    # Eye and face expression.
    if sleep or eye == "closed":
        rect(painter, 11, 10 + y + head_shift, 3, 1, OUTLINE)
    else:
        rect(painter, 10, 9 + y + head_shift, 4, 4, CREAM)
        rect(painter, 12, 10 + y + head_shift, 2, 2, OUTLINE)
        rect(painter, 13, 10 + y + head_shift, 1, 1, CREAM)
    if glasses:
        rect(painter, 9, 9 + y + head_shift, 5, 2, OUTLINE)
        rect(painter, 14, 9 + y + head_shift, 4, 2, OUTLINE)
        rect(painter, 13, 9 + y + head_shift, 2, 1, BLUE_LIGHT)
    if angry:
        rect(painter, 10, 8 + y + head_shift, 4, 1, OUTLINE)
        rect(painter, 14, 9 + y + head_shift, 3, 1, OUTLINE)
    rect(painter, 9, 15 + y + head_shift, 4, 1, PINK if not angry else OUTLINE)
    if sleep:
        rect(painter, 20, 7 + y, 2, 1, BLUE_LIGHT)
        rect(painter, 22, 5 + y, 2, 1, BLUE_LIGHT)


def make_sprite(name: str) -> QImage:
    image = QImage(WORK_SIZE, WORK_SIZE, QImage.Format.Format_RGBA8888)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

    if name in {"idle_happy", "idle_happy_0"}:
        draw_base(painter)
    elif name == "idle_happy_1":
        draw_base(painter, bob=-1, leg_shift=1)
    elif name == "idle_happy_2":
        draw_base(painter, eye="closed", bob=0)
    elif name in {"idle_cool", "idle_cool_0"}:
        draw_base(painter, glasses=True)
    elif name == "idle_cool_1":
        draw_base(painter, glasses=True, bob=-1, leg_shift=1)
    elif name in {"idle_sneeze", "idle_sneeze_0"}:
        draw_base(painter, head_shift=1, eye="closed")
        rect(painter, 3, 10, 2, 2, CREAM)
        rect(painter, 1, 12, 2, 1, CREAM)
    elif name == "idle_sneeze_1":
        draw_base(painter, head_shift=2, eye="closed", bob=1)
        rect(painter, 3, 11, 2, 2, CREAM)
        rect(painter, 1, 13, 2, 1, CREAM)
    elif name in {"click_cute", "click_cute_0"}:
        draw_base(painter, bob=0, eye="open")
        rect(painter, 8, 5, 1, 2, YELLOW)
        rect(painter, 18, 6, 1, 2, YELLOW)
    elif name == "click_cute_1":
        draw_base(painter, bob=-2, eye="open", leg_shift=1)
        draw_sparkle(painter, 5, 7, YELLOW)
        draw_sparkle(painter, 21, 6, YELLOW)
    elif name == "click_cute_2":
        draw_base(painter, bob=-1, eye="closed")
        draw_sparkle(painter, 4, 9, YELLOW)
        draw_sparkle(painter, 22, 8, YELLOW)
    elif name in {"click_love", "click_love_0"}:
        draw_base(painter, bob=0)
        draw_heart(painter, 22, 3, PINK)
    elif name == "click_love_1":
        draw_base(painter, bob=-2, leg_shift=1)
        draw_heart(painter, 23, 2, PINK)
        draw_heart(painter, 3, 5, PINK)
    elif name == "click_love_2":
        draw_base(painter, bob=-1, eye="closed")
        draw_heart(painter, 24, 4, PINK)
    elif name in {"drag_angry", "drag_angry_0"}:
        draw_base(painter, angry=True, bob=0)
        rect(painter, 4, 5, 2, 1, BLUE_LIGHT)
        rect(painter, 3, 6, 1, 2, BLUE_LIGHT)
    elif name == "drag_angry_1":
        draw_base(painter, angry=True, bob=-1, leg_shift=1)
        rect(painter, 4, 4, 2, 1, BLUE_LIGHT)
        rect(painter, 3, 5, 1, 2, BLUE_LIGHT)
    elif name in {"sleep", "sleep_0"}:
        draw_base(painter, sleep=True, bob=0)
    elif name == "sleep_1":
        draw_base(painter, sleep=True, bob=1)
        rect(painter, 21, 4, 2, 1, BLUE_LIGHT)
        rect(painter, 23, 2, 2, 1, BLUE_LIGHT)
    else:
        draw_base(painter)

    painter.end()
    return image.scaled(
        OUTPUT_SIZE,
        OUTPUT_SIZE,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.FastTransformation,
    )


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    names = (
        "idle_happy",
        "idle_happy_0",
        "idle_happy_1",
        "idle_happy_2",
        "idle_cool",
        "idle_cool_0",
        "idle_cool_1",
        "idle_sneeze",
        "idle_sneeze_0",
        "idle_sneeze_1",
        "click_cute",
        "click_cute_0",
        "click_cute_1",
        "click_cute_2",
        "click_love",
        "click_love_0",
        "click_love_1",
        "click_love_2",
        "drag_angry",
        "drag_angry_0",
        "drag_angry_1",
        "sleep",
        "sleep_0",
        "sleep_1",
    )
    for name in names:
        output = OUTPUT_DIR / f"{name}.png"
        if not make_sprite(name).save(str(output), "PNG"):
            raise SystemExit(f"Could not save sprite: {output}")
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
