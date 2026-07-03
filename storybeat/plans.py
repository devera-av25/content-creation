from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from .io import load_json
from .references import validate_reference_images


REQUIRED_PLAN_KEYS = (
    "schema_version",
    "video",
    "image_generation",
    "tts_generation",
    "narration_segments",
    "visual_beats",
)

ALLOWED_VIDEO_FORMATS = {
    "youtube_long_form",
    "youtube_short",
}

PLACEHOLDER_PATTERN = re.compile(r"\b[a-z][a-z0-9]*_\d+\b", re.IGNORECASE)
MARKER_LEAK_PATTERN = PLACEHOLDER_PATTERN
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
    r"\b(?:walking|walk)\s+(?:to|toward|from|back|across|through|into|out of)\b",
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
NEGATIVE_LIST_PREFIX_PATTERN = re.compile(r"\b(?:do not|don't|no|without)\b", re.IGNORECASE)
TEXT_POLICIES = {"forbid", "allow", "require"}
TEXT_POLICY_TRIGGER_PATTERN = re.compile(
    r"\b(?:reading|says|sign reading|large text|hand-lettered|lettering|title text|write the words|written phrase)\b",
    re.IGNORECASE,
)

NON_EMPTY_STRING_FIELDS = (
    ("image_generation", "system_instruction"),
)


def _strict_motion_validation_enabled() -> bool:
    value = os.environ.get("STORYBEAT_STRICT_MOTION_VALIDATION", "")
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _reject_compound_visual_prompt(prompt: str, field_name: str) -> None:
    match = ALTERNATIVE_LIST_PATTERN.search(prompt)
    if match:
        sentence_start = max(prompt.rfind(".", 0, match.start()), prompt.rfind("!", 0, match.start()), prompt.rfind("?", 0, match.start()))
        sentence_fragment = prompt[sentence_start + 1 : match.start()]
        if NEGATIVE_LIST_PREFIX_PATTERN.search(sentence_fragment):
            return
        snippet = match.group(0).strip()
        raise SystemExit(
            f"{field_name} contains multiple alternative visual targets: {snippet!r}. "
            "Split them into separate beats or choose one dominant subject."
        )


def _reject_risky_visual_prompt(prompt: str, field_name: str) -> None:
    normalized = prompt.lower()
    for phrase in VAGUE_VISUAL_PHRASES:
        if phrase in normalized:
            raise SystemExit(
                f"{field_name} contains vague visual phrase: {phrase!r}. "
                "Replace it with exact visible objects and one frozen action."
            )

    if _strict_motion_validation_enabled() and MOTION_SEQUENCE_PATTERN.search(prompt) and not (
        "single figure only" in normalized
        or "no duplicate" in normalized
        or "no duplicates" in normalized
        or "one frozen moment" in normalized
    ):
        raise SystemExit(
            f"{field_name} describes motion that can create duplicate figures: {prompt!r}. "
            "Describe one frozen moment and add 'single figure only' or 'no duplicate bodies'."
        )

    if CLOSE_SCENE_PATTERN.search(prompt) and not any(
        anchor in normalized for anchor in CONCRETE_CLOSE_ANCHORS
    ):
        raise SystemExit(
            f"{field_name} is a close scene without a concrete visual anchor: {prompt!r}. "
            "Name the exact visible object and surface."
        )

    if READABLE_RISK_OBJECT_PATTERN.search(prompt) and not NO_READABLE_PATTERN.search(prompt):
        raise SystemExit(
            f"{field_name} includes objects that often generate readable text: {prompt!r}. "
            "Require blank shapes, no readable marks, or no text."
        )


def _normalize_text_policy(value: Any, field_name: str) -> str:
    if value is None or value == "":
        return "forbid"
    if not isinstance(value, str):
        raise SystemExit(f"{field_name} must be one of: forbid, allow, require.")
    normalized = value.strip().lower()
    if normalized not in TEXT_POLICIES:
        raise SystemExit(f"{field_name} must be one of: forbid, allow, require.")
    return normalized


def _has_non_empty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _validate_text_policy_fields(
    *,
    policy: str,
    text_value: Any,
    prompt: str,
    field_name: str,
) -> None:
    has_text = _has_non_empty_text(text_value)
    prompt_mentions_text = bool(TEXT_POLICY_TRIGGER_PATTERN.search(prompt))
    if policy == "forbid" and (has_text or prompt_mentions_text):
        raise SystemExit(f"{field_name} includes text but text_policy is forbid.")
    if policy == "require" and not has_text:
        raise SystemExit(f"{field_name} text is required when text_policy is require.")
    if has_text and MARKER_LEAK_PATTERN.search(text_value):
        raise SystemExit(
            f"{field_name} text contains internal marker-like text. "
            "Use natural viewer-facing text instead."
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

    for section, field in NON_EMPTY_STRING_FIELDS:
        value = plan.get(section, {}).get(field)
        if not isinstance(value, str) or not value.strip():
            raise SystemExit(f"Plan {section}.{field} must be a non-empty string.")

    validate_reference_images(plan.get("image_generation", {}), path)

    video_format = plan.get("video", {}).get("video_format")
    if not isinstance(video_format, str) or not video_format.strip():
        raise SystemExit("Plan video.video_format must be a non-empty string.")
    if video_format not in ALLOWED_VIDEO_FORMATS:
        raise SystemExit(
            "Plan video.video_format must be one of: youtube_long_form, youtube_short."
        )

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

    prompt_errors: list[str] = []

    for beat in plan["visual_beats"]:
        if "reference_roles" in beat:
            raise SystemExit(
                "Unsupported beat-level reference selection: visual_beats[].reference_roles "
                "is not part of the Storybeat schema."
            )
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
        if MARKER_LEAK_PATTERN.search(prompt):
            prompt_errors.append(
                f"Visual beat {beat['beat_id']} prompt contains internal marker-like text. "
                "Use natural recurring-character descriptions instead."
            )
            continue
        policy = _normalize_text_policy(
            beat.get("text_policy") or plan.get("image_generation", {}).get("text_policy"),
            f"Visual beat {beat['beat_id']} text_policy",
        )
        try:
            _validate_text_policy_fields(
                policy=policy,
                text_value=beat.get("text"),
                prompt=prompt,
                field_name=f"Visual beat {beat['beat_id']}",
            )
            _reject_compound_visual_prompt(prompt, f"Visual beat {beat['beat_id']} prompt")
            if policy == "forbid":
                _reject_risky_visual_prompt(prompt, f"Visual beat {beat['beat_id']} prompt")
        except SystemExit as exc:
            prompt_errors.append(str(exc))

    thumbnail_prompt = plan.get("video", {}).get("thumbnail_prompt")
    if isinstance(thumbnail_prompt, str) and thumbnail_prompt.strip():
        thumbnail_text = plan.get("video", {}).get("thumbnail_text")
        if not _has_non_empty_text(thumbnail_text):
            prompt_errors.append("video.thumbnail_text is required when video.thumbnail_prompt is set.")
        thumbnail_text_policy = plan.get("video", {}).get("thumbnail_text_policy")
        if thumbnail_text_policy is not None:
            try:
                normalized_thumbnail_policy = _normalize_text_policy(
                    thumbnail_text_policy,
                    "video.thumbnail_text_policy",
                )
                if normalized_thumbnail_policy != "require":
                    raise SystemExit("video.thumbnail_text_policy must be require when provided.")
            except SystemExit as exc:
                prompt_errors.append(str(exc))
        if MARKER_LEAK_PATTERN.search(thumbnail_prompt):
            prompt_errors.append(
                "video.thumbnail_prompt contains internal marker-like text. "
                "Use natural recurring-character descriptions instead."
            )
        else:
            try:
                if _has_non_empty_text(thumbnail_text) and MARKER_LEAK_PATTERN.search(thumbnail_text):
                    raise SystemExit(
                        "video.thumbnail_text contains internal marker-like text. "
                        "Use natural viewer-facing text instead."
                    )
                _reject_compound_visual_prompt(thumbnail_prompt, "video.thumbnail_prompt")
            except SystemExit as exc:
                prompt_errors.append(str(exc))

    if prompt_errors:
        raise SystemExit("\n".join(prompt_errors))
