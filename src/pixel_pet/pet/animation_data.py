"""Load the pet animation manifest with a minimal safe fallback."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .animation import AnimationCatalog, AnimationClip, AnimationFrame


def default_animation_manifest_path() -> Path:
    return Path(__file__).parents[1] / "assets" / "animations" / "manifest.json"


def load_animation_catalog(path: Path | str | None = None) -> AnimationCatalog:
    """Return validated animation data; damaged manifests degrade to idle safely."""

    manifest_path = Path(path) if path is not None else default_animation_manifest_path()
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        return _parse_catalog(payload)
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError, KeyError):
        return _fallback_catalog()


def _parse_catalog(payload: object) -> AnimationCatalog:
    if not isinstance(payload, dict) or payload.get("version") != 1:
        raise ValueError("unsupported animation manifest")
    raw_clips = payload["clips"]
    if not isinstance(raw_clips, dict):
        raise TypeError("animation clips must be an object")
    clips: dict[str, AnimationClip] = {}
    for name, raw_clip in raw_clips.items():
        if not isinstance(name, str) or not isinstance(raw_clip, dict):
            raise TypeError("invalid animation clip")
        clips[name] = _parse_clip(name, raw_clip)
    fallback_name = payload["fallback"]
    if not isinstance(fallback_name, str):
        raise TypeError("animation fallback must be a string")
    return AnimationCatalog(clips=clips, fallback_name=fallback_name)


def _parse_clip(name: str, payload: dict[str, Any]) -> AnimationClip:
    raw_frames = payload["frames"]
    if not isinstance(raw_frames, list):
        raise TypeError("animation frames must be a list")
    frames = tuple(_parse_frame(frame) for frame in raw_frames)
    next_clip = payload.get("next_clip")
    group = payload.get("group")
    if next_clip is not None and not isinstance(next_clip, str):
        raise TypeError("animation next_clip must be a string")
    if group is not None and not isinstance(group, str):
        raise TypeError("animation group must be a string")
    return AnimationClip(
        name=name,
        frames=frames,
        priority=int(payload.get("priority", 10)),
        loop=bool(payload.get("loop", False)),
        interruptible=bool(payload.get("interruptible", True)),
        next_clip=next_clip,
        group=group,
    )


def _parse_frame(payload: object) -> AnimationFrame:
    if not isinstance(payload, dict):
        raise TypeError("invalid animation frame")
    effect = payload.get("effect")
    if effect is not None and not isinstance(effect, str):
        raise TypeError("animation effect must be a string")
    return AnimationFrame(
        sprite_name=str(payload["sprite"]),
        duration_ms=int(payload["duration_ms"]),
        offset_x=int(payload.get("offset_x", 0)),
        offset_y=int(payload.get("offset_y", 0)),
        effect=effect,
    )


def _fallback_catalog() -> AnimationCatalog:
    frame = AnimationFrame("idle_happy", 500)
    clip = AnimationClip("idle_happy", (frame,), loop=True)
    return AnimationCatalog({clip.name: clip}, clip.name)


__all__ = ["default_animation_manifest_path", "load_animation_catalog"]
