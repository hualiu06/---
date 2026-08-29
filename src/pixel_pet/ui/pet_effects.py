"""Small programmatic pixel effects layered over pet sprite frames."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter


class PetEffectsRenderer:
    def paint(
        self,
        painter: QPainter,
        effect: str | None,
        *,
        frame_index: int,
        target_size: int,
    ) -> None:
        if effect == "hearts":
            self._paint_hearts(painter, frame_index, target_size)
        elif effect == "sparkles":
            self._paint_sparkles(painter, frame_index, target_size)
        elif effect == "confetti":
            self._paint_confetti(painter, frame_index, target_size)

    @staticmethod
    def _scale(target_size: int) -> float:
        return target_size / 256

    def _paint_hearts(self, painter: QPainter, frame_index: int, target_size: int) -> None:
        scale = self._scale(target_size)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ff385c"))
        pulse = frame_index % 2
        for original_x, original_y in ((32, 66), (197, 56), (210, 117)):
            x = round(original_x * scale)
            y = round(original_y * scale)
            unit = max(2, round((4 + pulse) * scale))
            painter.drawRect(x, y, unit * 2, unit)
            painter.drawRect(x + unit * 3, y, unit * 2, unit)
            painter.drawRect(x, y + unit, unit * 5, unit)
            painter.drawRect(x + unit, y + unit * 2, unit * 3, unit)
            painter.drawRect(x + unit * 2, y + unit * 3, unit, unit)

    def _paint_sparkles(self, painter: QPainter, frame_index: int, target_size: int) -> None:
        scale = self._scale(target_size)
        painter.setPen(Qt.PenStyle.NoPen)
        colors = (QColor("#ffd166"), QColor("#fff3e8"))
        points = ((45, 62), (202, 72), (187, 132), (62, 139))
        unit = max(2, round((3 + frame_index % 2) * scale))
        for index, (original_x, original_y) in enumerate(points):
            x = round(original_x * scale)
            y = round(original_y * scale)
            painter.setBrush(colors[index % len(colors)])
            painter.drawRect(x + unit, y, unit, unit * 3)
            painter.drawRect(x, y + unit, unit * 3, unit)

    def _paint_confetti(self, painter: QPainter, frame_index: int, target_size: int) -> None:
        scale = self._scale(target_size)
        painter.setPen(Qt.PenStyle.NoPen)
        colors = (QColor("#ff5d73"), QColor("#55b59f"), QColor("#ffd166"), QColor("#8d7cff"))
        particles = ((28, 45), (66, 28), (113, 42), (165, 25), (215, 52), (48, 119), (207, 126))
        unit = max(2, round(4 * scale))
        fall = round((frame_index % 3) * 7 * scale)
        for index, (original_x, original_y) in enumerate(particles):
            x = round(original_x * scale)
            y = round(original_y * scale) + fall
            painter.setBrush(colors[index % len(colors)])
            if index % 2:
                painter.drawRect(x, y, unit, unit * 2)
            else:
                painter.drawRect(x, y, unit * 2, unit)


__all__ = ["PetEffectsRenderer"]
