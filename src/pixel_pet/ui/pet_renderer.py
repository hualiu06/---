"""Qt rendering boundary for pixel-perfect pet animation frames."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap, QTransform

from pixel_pet.pet.animation import AnimationFrame

from .pet_effects import PetEffectsRenderer


class PetRenderer:
    SOURCE_SIZE = 128

    def __init__(
        self,
        sprites: Mapping[str, QPixmap],
        fallback_sprite_name: str,
        effects: PetEffectsRenderer | None = None,
    ) -> None:
        if fallback_sprite_name not in sprites or sprites[fallback_sprite_name].isNull():
            raise RuntimeError("The fallback desktop-pet sprite is missing")
        self.sprites = dict(sprites)
        self.fallback_sprite_name = fallback_sprite_name
        self.effects = effects or PetEffectsRenderer()
        self._mirrored: dict[str, QPixmap] = {}

    @classmethod
    def from_directory(
        cls,
        directory: Path | str,
        sprite_names: Iterable[str],
        fallback_sprite_name: str,
    ) -> PetRenderer:
        sprite_dir = Path(directory)
        fallback = QPixmap(str(sprite_dir / f"{fallback_sprite_name}.png"))
        if fallback.isNull():
            raise RuntimeError(f"Missing desktop-pet fallback sprite: {fallback_sprite_name}")
        sprites: dict[str, QPixmap] = {fallback_sprite_name: fallback}
        for name in dict.fromkeys(sprite_names):
            if name == fallback_sprite_name:
                continue
            sprite = QPixmap(str(sprite_dir / f"{name}.png"))
            sprites[name] = fallback if sprite.isNull() else sprite
        return cls(sprites, fallback_sprite_name)

    def paint(
        self,
        painter: QPainter,
        frame: AnimationFrame,
        *,
        frame_index: int,
        target_size: int,
        facing: int,
    ) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        sprite = self._sprite(frame.sprite_name, facing)
        scale = target_size / self.SOURCE_SIZE
        offset_x = round(frame.offset_x * scale)
        offset_y = round(frame.offset_y * scale)
        painter.drawPixmap(offset_x, offset_y, target_size, target_size, sprite)
        self.effects.paint(
            painter,
            frame.effect,
            frame_index=frame_index,
            target_size=target_size,
        )

    def _sprite(self, name: str, facing: int) -> QPixmap:
        resolved_name = name if name in self.sprites else self.fallback_sprite_name
        sprite = self.sprites[resolved_name]
        if facing >= 0:
            return sprite
        if resolved_name not in self._mirrored:
            self._mirrored[resolved_name] = sprite.transformed(
                QTransform().scale(-1, 1),
                Qt.TransformationMode.FastTransformation,
            )
        return self._mirrored[resolved_name]


__all__ = ["PetRenderer"]
