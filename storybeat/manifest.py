from __future__ import annotations

from pathlib import Path
from typing import Any

from .io import load_json


def default_assets_manifest() -> dict[str, Any]:
    return {
        "schema_version": "5.0",
        "image_assets": [],
        "audio_assets": [],
        "thumbnail_asset": None,
    }


def load_assets_manifest(path: Path) -> dict[str, Any]:
    if not path.exists():
        return default_assets_manifest()

    data = load_json(path)
    data.setdefault("schema_version", "5.0")
    data.setdefault("image_assets", [])
    data.setdefault("audio_assets", [])
    data.setdefault("thumbnail_asset", None)
    return data


def set_image_asset(manifest: dict[str, Any], beat_id: str, file_path: str) -> None:
    assets = [item for item in manifest["image_assets"] if item["beat_id"] != beat_id]
    assets.append({"beat_id": beat_id, "file_path": file_path})
    manifest["image_assets"] = sorted(assets, key=lambda item: item["beat_id"])


def set_audio_asset(
    manifest: dict[str, Any],
    *,
    segment_id: str,
    file_path: str,
    sample_rate_hz: int,
    channels: int,
    duration_samples: int,
) -> None:
    assets = [
        item for item in manifest["audio_assets"] if item["segment_id"] != segment_id
    ]
    assets.append(
        {
            "segment_id": segment_id,
            "file_path": file_path,
            "sample_rate_hz": sample_rate_hz,
            "channels": channels,
            "duration_samples": duration_samples,
        }
    )
    manifest["audio_assets"] = sorted(assets, key=lambda item: item["segment_id"])
