from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .io import load_json


REQUIRED_PLAN_KEYS = (
    "schema_version",
    "video",
    "image_generation",
    "tts_generation",
    "narration_segments",
    "visual_beats",
)

PLACEHOLDER_PATTERN = re.compile(r"\b[a-z][a-z0-9]*_\d+\b", re.IGNORECASE)
ALTERNATIVE_LIST_PATTERN = re.compile(
    r"\b(?:a|an|the)?\s*[a-z][a-z0-9_-]*\b(?:\s*,\s*\b(?:a|an|the)?\s*[a-z][a-z0-9_-]*\b){1,}\s*,?\s+or\s+\b(?:a|an|the)?\s*[a-z][a-z0-9_-]*\b",
    re.IGNORECASE,
)
VAGUE_VISUAL_PHRASES = (
    "next tool",
    "simple setup",
    "small work step",
    "brief walk",
    "easy defined task",
    "small detour",
)
MOTION_SEQUENCE_PATTERN = re.compile(
    r"\b(?:walking|walk|moving|move|returning|return|going|go)\s+(?:to|toward|from|back)\b",
    re.IGNORECASE,
)
CLOSE_SCENE_PATTERN = re.compile(r"\bclose(?:\s+16:9)?\s+scene\b", re.IGNORECASE)
CONCRETE_CLOSE_ANCHORS = (
    "desk",
    "table",
    "counter",
    "sink",
    "faucet",
    "keyboard",
    "laptop",
    "notebook",
    "page",
    "paper",
    "document",
    "form",
    "pencil",
    "pen",
    "hand",
    "phone",
    "shoe",
    "dish",
    "mug",
    "glass",
    "microphone",
    "window",
)
READABLE_RISK_OBJECT_PATTERN = re.compile(
    r"\b(?:book|books|form|forms|document|documents|paper|papers|page|pages|card|cards|notebook|workbook|laptop|screen)\b",
    re.IGNORECASE,
)
NO_READABLE_PATTERN = re.compile(
    r"\b(?:blank|no readable|no words|no text|no visible ui|no visible interface|no readable marks|no readable content)\b",
    re.IGNORECASE,
)


def _reject_compound_visual_prompt(prompt: str, field_name: str) -> None:
    if ALTERNATIVE_LIST_PATTERN.search(prompt):
        raise SystemExit(
            f"{field_name} contains multiple alternative visual targets. "
            "Split them into separate beats or choose one dominant subject."
        )


def _reject_risky_visual_prompt(prompt: str, field_name: str) -> None:
    normalized = prompt.lower()
    for phrase in VAGUE_VISUAL_PHRASES:
        if phrase in normalized:
            raise SystemExit(
                f"{field_name} contains vague visual phrase: {phrase}. "
                "Replace it with exact visible objects and one frozen action."
            )

    if MOTION_SEQUENCE_PATTERN.search(prompt) and not (
        "single figure only" in normalized
        or "no duplicate" in normalized
        or "no duplicates" in normalized
        or "one frozen moment" in normalized
    ):
        raise SystemExit(
            f"{field_name} describes motion that can create duplicate figures. "
            "Describe one frozen moment and add 'single figure only' or 'no duplicate bodies'."
        )

    if CLOSE_SCENE_PATTERN.search(prompt) and not any(
        anchor in normalized for anchor in CONCRETE_CLOSE_ANCHORS
    ):
        raise SystemExit(
            f"{field_name} is a close scene without a concrete visual anchor. "
            "Name the exact visible object and surface."
        )

    if READABLE_RISK_OBJECT_PATTERN.search(prompt) and not NO_READABLE_PATTERN.search(prompt):
        raise SystemExit(
            f"{field_name} includes objects that often generate readable text. "
            "Require blank shapes, no readable marks, or no text."
        )


def load_plan(path: Path) -> dict[str, Any]:
    plan = load_json(path)
    validate_plan(plan, path)
    return plan


def validate_plan(plan: dict[str, Any], path: Path | None = None) -> None:
    missing = [key for key in REQUIRED_PLAN_KEYS if key not in plan]
    if missing:
        location = f" in {path}" if path else ""
        raise SystemExit(
            f"Plan{location} is missing required section(s): {', '.join(missing)}"
        )

    if not isinstance(plan["narration_segments"], list):
        raise SystemExit("Plan narration_segments must be a list.")
    if not isinstance(plan["visual_beats"], list):
        raise SystemExit("Plan visual_beats must be a list.")

    for segment in plan["narration_segments"]:
        for key in ("segment_id", "narration"):
            if key not in segment:
                raise SystemExit(f"Narration segment is missing required field: {key}")
        narration = segment["narration"]
        if not isinstance(narration, str):
            raise SystemExit("Narration segment narration must be a string.")
        if PLACEHOLDER_PATTERN.search(narration):
            raise SystemExit(
                "Narration segment contains placeholder-like text. "
                "Replace internal markers such as worker_1 with natural spoken narration."
            )

    for beat in plan["visual_beats"]:
        for key in (
            "beat_id",
            "segment_id",
            "prompt",
            "minimum_duration_frames",
            "timing_weight",
        ):
            if key not in beat:
                raise SystemExit(f"Visual beat is missing required field: {key}")
        prompt = beat["prompt"]
        if not isinstance(prompt, str):
            raise SystemExit("Visual beat prompt must be a string.")
        _reject_compound_visual_prompt(prompt, f"Visual beat {beat['beat_id']} prompt")
        _reject_risky_visual_prompt(prompt, f"Visual beat {beat['beat_id']} prompt")

    thumbnail_prompt = plan.get("video", {}).get("thumbnail_prompt")
    if isinstance(thumbnail_prompt, str) and thumbnail_prompt.strip():
        _reject_compound_visual_prompt(thumbnail_prompt, "video.thumbnail_prompt")
        _reject_risky_visual_prompt(thumbnail_prompt, "video.thumbnail_prompt")
