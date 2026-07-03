from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any


MASCOT_VISUAL_TREATMENT = "hand_drawn_mascot_storytelling"

REFERENCE_IMAGE_MIME_TYPE = "image/png"

ALLOWED_REFERENCE_ROLES = (
    "character_identity",
    "pose_expression_interaction",
    "visual_grammar",
)

FIXED_PACK_PREAMBLE = (
    "Use all three attached images together as one permanent visual-brand reference pack. "
    "Preserve the mascot identity, handmade ink-and-paper illustration language, readable "
    "pose and expression logic, prop grammar, portrait composition, and text presentation "
    "guidance. Do not copy a reference sheet's board layout, grid, labels, notes, sample "
    "phrases, sample poses, or sample mini-scenes. Create one new story-specific frame for "
    "this beat. Exact readable scene text, when required, comes only from this beat's text "
    "field and prompt."
)


@dataclass(frozen=True)
class ReferenceImage:
    path: str
    mime_type: str
    role: str

    def to_dict(self) -> dict[str, str]:
        return {
            "path": self.path,
            "mime_type": self.mime_type,
            "role": self.role,
        }


@dataclass(frozen=True)
class NormalizedReferenceImages:
    visual_treatment: str | None
    reference_images: tuple[ReferenceImage, ...]


MASCOT_REFERENCE_IMAGES: tuple[ReferenceImage, ...] = (
    ReferenceImage(
        path="references/mascot/brand_identity_sheet_for_mascot.png",
        mime_type=REFERENCE_IMAGE_MIME_TYPE,
        role="character_identity",
    ),
    ReferenceImage(
        path="references/mascot/expressions_actions_and_interactions_guide.png",
        mime_type=REFERENCE_IMAGE_MIME_TYPE,
        role="pose_expression_interaction",
    ),
    ReferenceImage(
        path="references/mascot/visual_language_composition_guide.png",
        mime_type=REFERENCE_IMAGE_MIME_TYPE,
        role="visual_grammar",
    ),
)


def normalize_reference_images(image_generation_config: dict[str, Any]) -> NormalizedReferenceImages:
    if image_generation_config.get("reference_image_path") or image_generation_config.get("reference_image_mime_type"):
        raise SystemExit(
            "Legacy reference_image_path/reference_image_mime_type fields are no longer supported. "
            "Use image_generation.reference_images with the fixed three-image mascot pack."
        )

    visual_treatment = _normalize_visual_treatment(image_generation_config.get("visual_treatment"))
    raw_references = image_generation_config.get("reference_images")

    if raw_references is None:
        raise SystemExit("image_generation.reference_images must contain exactly 3 mascot reference images in the required order.")

    return NormalizedReferenceImages(
        visual_treatment=visual_treatment,
        reference_images=_normalize_new_reference_list(raw_references),
    )


def validate_reference_images(
    image_generation_config: dict[str, Any],
    plan_path: Path | None = None,
) -> NormalizedReferenceImages:
    normalized = normalize_reference_images(image_generation_config)

    if normalized.reference_images != MASCOT_REFERENCE_IMAGES:
        _raise_fixed_pack_mismatch(normalized.reference_images)

    if plan_path is not None:
        for reference in normalized.reference_images:
            resolve_reference_image_path(plan_path, reference.path)

    return normalized


def resolve_reference_image_path(
    plan_path: Path,
    reference_value: str,
) -> Path:
    reference_text = _require_non_empty_string(reference_value, "reference image path")
    pure = PurePosixPath(reference_text)
    if pure.is_absolute():
        raise SystemExit("Reference image paths must be relative paths under approved reference directories.")
    if ".." in pure.parts:
        raise SystemExit("Reference image paths must not contain path traversal.")

    project_root = Path(__file__).resolve().parents[1]
    approved_roots = [
        (project_root / "references").resolve(),
        (plan_path.parent / "references").resolve(),
    ]

    candidates = [
        (project_root / reference_text).resolve(),
        (plan_path.parent / reference_text).resolve(),
    ]
    for candidate in candidates:
        if not _is_under_any(candidate, approved_roots):
            continue
        if candidate.is_file():
            return candidate

    if any(_is_under_any(candidate, approved_roots) for candidate in candidates):
        checked = "\n".join(str(candidate) for candidate in candidates)
        raise SystemExit(f"Reference image not found or is not a regular file: {reference_text}\nChecked:\n{checked}")

    raise SystemExit(
        f"Reference image path must resolve under approved reference directories: {reference_text}"
    )


def _normalize_new_reference_list(raw_references: Any) -> tuple[ReferenceImage, ...]:
    if not isinstance(raw_references, list):
        raise SystemExit("image_generation.reference_images must be a list.")
    if len(raw_references) != 3:
        raise SystemExit("image_generation.reference_images must contain exactly 3 mascot reference images in the required order.")

    references: list[ReferenceImage] = []
    seen_paths: set[str] = set()
    for index, raw in enumerate(raw_references):
        field_name = f"image_generation.reference_images[{index}]"
        if not isinstance(raw, dict):
            raise SystemExit(f"{field_name} must be an object.")
        reference = ReferenceImage(
            path=_require_non_empty_string(raw.get("path"), f"{field_name}.path"),
            mime_type=_normalize_mime_type(raw.get("mime_type"), f"{field_name}.mime_type"),
            role=_normalize_role(raw.get("role"), f"{field_name}.role"),
        )
        if reference.path in seen_paths:
            raise SystemExit(f"Duplicate reference image path: {reference.path}")
        seen_paths.add(reference.path)
        references.append(reference)
    return tuple(references)


def _normalize_visual_treatment(value: Any) -> str | None:
    if value is None or value == "":
        raise SystemExit("image_generation.visual_treatment must be hand_drawn_mascot_storytelling.")
    if not isinstance(value, str):
        raise SystemExit("image_generation.visual_treatment must be a string.")
    normalized = value.strip()
    if normalized != MASCOT_VISUAL_TREATMENT:
        raise SystemExit("image_generation.visual_treatment must be hand_drawn_mascot_storytelling.")
    return normalized


def _normalize_role(value: Any, field_name: str) -> str:
    role = _require_non_empty_string(value, field_name)
    if role not in ALLOWED_REFERENCE_ROLES:
        raise SystemExit(f"{field_name} role must be one of: {', '.join(ALLOWED_REFERENCE_ROLES)}.")
    return role


def _normalize_mime_type(value: Any, field_name: str) -> str:
    mime_type = _require_non_empty_string(value, field_name)
    if mime_type != REFERENCE_IMAGE_MIME_TYPE:
        raise SystemExit(f"{field_name} must be {REFERENCE_IMAGE_MIME_TYPE}.")
    return mime_type


def _raise_fixed_pack_mismatch(references: tuple[ReferenceImage, ...]) -> None:
    if len(references) != 3:
        raise SystemExit("image_generation.reference_images must contain exactly 3 mascot reference images in the required order.")
    seen_paths: set[str] = set()
    for reference in references:
        if reference.path in seen_paths:
            raise SystemExit(f"Duplicate reference image path: {reference.path}")
        seen_paths.add(reference.path)
    for index, expected in enumerate(MASCOT_REFERENCE_IMAGES):
        actual = references[index]
        if actual != expected:
            raise SystemExit(
                f'reference_images[{index}] must be role "{expected.role}" with path "{expected.path}" '
                f'and mime_type "{expected.mime_type}".'
            )


def _require_non_empty_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SystemExit(f"{field_name} must be a non-empty string.")
    return value.strip()


def _is_under_any(path: Path, roots: list[Path]) -> bool:
    return any(path == root or root in path.parents for root in roots)
