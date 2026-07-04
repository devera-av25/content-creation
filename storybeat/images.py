from __future__ import annotations

import argparse
import base64
import hashlib
import json
import mimetypes
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

from .manifest import set_image_asset
from .references import FIXED_PACK_PREAMBLE, MASCOT_REFERENCE_IMAGES, normalize_reference_images

_aiplatform = None
_storage = None


def _lazy_imports():
    global _aiplatform, _storage
    if _aiplatform is None:
        from google.cloud import aiplatform
        from google.cloud import storage

        _aiplatform = aiplatform
        _storage = storage


BASE_STYLE_LOCK_PROMPT = (
    "Use the attached reference images only as visual style references. Match the "
    "handmade 2D ink-and-paper mascot illustration style: thick slightly imperfect "
    "black outlines, muted marker-like fills, subtle paper texture, sparse readable "
    "props, and clean portrait-first composition. Do not create photorealistic, "
    "cinematic, 3D, or realistic images. "
)

TEXT_POLICY_FORBID = "forbid"
TEXT_POLICY_ALLOW = "allow"
TEXT_POLICY_REQUIRE = "require"
TEXT_POLICIES = {TEXT_POLICY_FORBID, TEXT_POLICY_ALLOW, TEXT_POLICY_REQUIRE}


def normalize_text_policy(value: str | None) -> str:
    if not value:
        return TEXT_POLICY_FORBID
    normalized = value.strip().lower()
    if normalized not in TEXT_POLICIES:
        raise SystemExit(
            "Text policy must be one of: forbid, allow, require."
        )
    return normalized


def resolve_beat_text_policy(plan: dict[str, Any], beat: dict[str, Any]) -> str:
    image_generation = plan.get("image_generation", {})
    return normalize_text_policy(
        beat.get("text_policy") or image_generation.get("text_policy")
    )


def thumbnail_text_policy(video: dict[str, Any]) -> str:
    policy = video.get("thumbnail_text_policy")
    if policy is None:
        return TEXT_POLICY_REQUIRE
    normalized = normalize_text_policy(policy)
    if normalized != TEXT_POLICY_REQUIRE:
        raise SystemExit("video.thumbnail_text_policy must be require when provided.")
    return normalized


def text_policy_instruction(text_policy: str, exact_text: str | None = None) -> str:
    normalized = normalize_text_policy(text_policy)
    if normalized == TEXT_POLICY_FORBID:
        return "Do not include written text, captions, timestamps, labels, logos, watermarks, or UI."
    if normalized == TEXT_POLICY_ALLOW:
        return (
            "Intentional short readable text is allowed only when requested by the scene. "
            "Keep any text large, simple, high contrast, and easy to read on a phone. "
            "Avoid accidental labels, UI, watermarks, tiny filler text, or misspelled words."
        )
    if not exact_text:
        raise SystemExit("Exact text is required when text_policy is require.")
    return (
        f"Must include this exact readable text: {exact_text}. "
        "Preserve spelling exactly. Make the text large, simple, high contrast, and easy to read on a phone. "
        "Do not add any other written words, labels, UI, logos, watermarks, or tiny filler text."
    )


def negative_prompt_for_text_policy(
    negative_prompt: str | None,
    text_policy: str,
) -> str | None:
    if not negative_prompt or normalize_text_policy(text_policy) == TEXT_POLICY_FORBID:
        return negative_prompt
    blocked_terms = {"text", "texts", "caption", "captions"}
    terms = [
        term.strip()
        for term in negative_prompt.split(",")
        if term.strip() and term.strip().lower() not in blocked_terms
    ]
    return ", ".join(terms) or None


def system_instruction_for_text_policy(system_instruction: str, text_policy: str) -> str:
    if normalize_text_policy(text_policy) == TEXT_POLICY_FORBID:
        return system_instruction
    replacements = {
        "Do not include written text, captions, timestamps, or UI.": (
            "Do not include timestamps or UI."
        ),
        "Do not include text, subtitles, labels, logos, watermarks, UI,": (
            "Do not include subtitles, labels, logos, watermarks, UI,"
        ),
        "No text.": "",
        "No labels.": "",
    }
    sanitized = system_instruction
    for old, new in replacements.items():
        sanitized = sanitized.replace(old, new)
    return sanitized


def build_style_lock_prompt(text_policy: str = TEXT_POLICY_FORBID, exact_text: str | None = None) -> str:
    return f"{BASE_STYLE_LOCK_PROMPT}{text_policy_instruction(text_policy, exact_text)}\n"


STYLE_LOCK_PROMPT = build_style_lock_prompt()

def _replace_character_markers(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        index = int(match.group(1))
        if index == 1:
            return "the main character"
        if index == 2:
            return "the second character"
        return f"the {index}th character"

    return re.sub(r"\b(?:M|worker|character)[-_ ]?(\d+)\b", repl, text, flags=re.IGNORECASE)


def build_image_prompt(
    prompt: str,
    negative_prompt: str | None = None,
    *,
    text_policy: str = TEXT_POLICY_FORBID,
    exact_text: str | None = None,
    visual_treatment: str | None = None,
    include_reference_guidance: bool = False,
) -> str:
    prompt = _replace_character_markers(prompt)
    sections: list[str] = []
    if include_reference_guidance:
        sections.append(FIXED_PACK_PREAMBLE)
    sections.append(f"{build_style_lock_prompt(text_policy, exact_text)}Scene: {prompt}")
    text = "\n".join(sections)
    if negative_prompt:
        text = f"{text}\nAvoid: {negative_prompt}"
    return text


def _optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    return float(value)


def _optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return int(value)


def normalize_person_generation(value: str | None) -> str | None:
    if not value:
        return None
    normalized = value.strip().upper().replace("-", "_")
    aliases = {
        "ALLOW_ADULT": "ALLOW_ADULT",
        "ALLOW_ALL": "ALLOW_ALL",
        "ALLOW_NONE": "ALLOW_NONE",
        "DONT_ALLOW": "ALLOW_NONE",
        "DON'T_ALLOW": "ALLOW_NONE",
    }
    return aliases.get(normalized, normalized)


def build_image_config(
    plan: dict[str, Any],
    *,
    text_policy: str = TEXT_POLICY_FORBID,
    exact_text: str | None = None,
) -> Any:
    from google.genai import types

    video = plan["video"]
    image_generation = plan["image_generation"]
    return types.GenerateContentConfig(
        image_config=types.ImageConfig(
            aspect_ratio=video["aspect_ratio"],
            image_size=os.environ.get("IMAGE_SIZE") or image_generation.get("image_size"),
            person_generation=normalize_person_generation(
                os.environ.get("PERSON_GENERATION")
                or image_generation.get("person_generation")
            ),
        ),
        response_modalities=image_generation["response_modalities"],
        system_instruction=[
            system_instruction_for_text_policy(
                image_generation["system_instruction"],
                text_policy,
            ),
            text_policy_instruction(text_policy, exact_text),
        ],
        temperature=_optional_float(
            os.environ.get("IMAGE_TEMPERATURE") or image_generation.get("temperature")
        ),
        top_p=_optional_float(os.environ.get("IMAGE_TOP_P") or image_generation.get("top_p")),
        candidate_count=_optional_int(
            os.environ.get("IMAGE_CANDIDATE_COUNT") or image_generation.get("candidate_count")
        ),
    )


def build_manual_image_config() -> Any:
    from google.genai import types

    return types.GenerateContentConfig(
        image_config=types.ImageConfig(
            aspect_ratio=os.environ.get("MANUAL_IMAGE_ASPECT_RATIO", "16:9"),
            image_size=os.environ.get("IMAGE_SIZE"),
            person_generation=normalize_person_generation(os.environ.get("PERSON_GENERATION")),
        ),
        response_modalities=["IMAGE"],
        system_instruction=[STYLE_LOCK_PROMPT.rstrip()],
        temperature=_optional_float(os.environ.get("IMAGE_TEMPERATURE")),
        top_p=_optional_float(os.environ.get("IMAGE_TOP_P")),
        candidate_count=_optional_int(os.environ.get("IMAGE_CANDIDATE_COUNT")),
    )


def select_visual_beats(
    plan: dict[str, Any],
    beat_id: str | None,
) -> list[dict[str, Any]]:
    beats = plan.get("visual_beats", [])
    if beat_id is None:
        return beats

    selected = [beat for beat in beats if beat["beat_id"] == beat_id]
    if not selected:
        raise SystemExit(f"Unknown beat_id: {beat_id}")
    return selected


def select_visual_beats_from_file(
    plan: dict[str, Any],
    beat_file: Path | None,
) -> list[dict[str, Any]]:
    beats = plan.get("visual_beats", [])
    if beat_file is None:
        return beats
    if not beat_file.is_file():
        raise SystemExit(f"Beat file not found: {beat_file}")

    wanted: list[str] = []
    for raw_line in beat_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or line.startswith("#"):
            continue
        wanted.append(line)

    beat_map = {beat["beat_id"]: beat for beat in beats}
    selected = [beat_map[beat_id] for beat_id in wanted if beat_id in beat_map]
    selected_ids = set(beat_map)
    missing = [beat_id for beat_id in wanted if beat_id not in selected_ids]
    if missing:
        raise SystemExit(f"Unknown beat_id(s) in {beat_file}: {', '.join(missing)}")
    return selected


def generate_one_image(
    client: Any,
    *,
    plan: dict[str, Any],
    reference_parts: list[Any],
    prompt: str,
    output_base: Path,
    text_policy: str = TEXT_POLICY_FORBID,
    exact_text: str | None = None,
) -> Path:
    from google.genai import types

    image_generation = plan["image_generation"]
    config = build_image_config(plan, text_policy=text_policy, exact_text=exact_text)
    model_name = os.environ.get("REALTIME_MODEL_ID")
    if not model_name:
        raise SystemExit("REALTIME_MODEL_ID must be set for live image generation.")
    normalized_references = normalize_reference_images(image_generation)
    if len(reference_parts) != len(normalized_references.reference_images):
        raise SystemExit(
            "reference_parts must contain exactly the fixed three mascot reference inputs."
        )
    contents = [
        types.Content(
            role="user",
            parts=[
                *reference_parts,
                types.Part.from_text(
                    text=build_image_prompt(
                        prompt,
                        negative_prompt=negative_prompt_for_text_policy(
                            (
                                image_generation.get("negative_prompt")
                                or os.environ.get("IMAGE_NEGATIVE_PROMPT")
                            ),
                            text_policy,
                        ),
                        text_policy=text_policy,
                        exact_text=exact_text,
                        visual_treatment=normalized_references.visual_treatment,
                        include_reference_guidance=bool(reference_parts),
                    )
                ),
            ],
        )
    ]

    for chunk in client.models.generate_content_stream(
        model=model_name,
        contents=contents,
        config=config,
    ):
        if not chunk.parts:
            continue
        for part in chunk.parts:
            if part.inline_data and part.inline_data.data:
                extension = mimetypes.guess_extension(part.inline_data.mime_type) or ".png"
                output_path = output_base.with_suffix(extension)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_bytes(part.inline_data.data)
                print(f"Saved: {output_path}")
                return output_path
            if part.text:
                print(part.text)

    raise RuntimeError("The image response did not contain inline image data.")


def generate_manual_image(
    client: Any,
    *,
    reference_parts: list[Any],
    prompt: str,
    output_path: Path,
) -> Path:
    from google.genai import types

    model_name = os.environ.get("MANUAL_REALTIME_MODEL_ID") or os.environ.get("REALTIME_MODEL_ID")
    if not model_name:
        raise SystemExit("MANUAL_REALTIME_MODEL_ID must be set for manual image generation.")
    if len(reference_parts) != len(MASCOT_REFERENCE_IMAGES):
        raise SystemExit(
            "reference_parts must contain exactly the fixed three mascot reference inputs."
        )

    contents = [
        types.Content(
            role="user",
            parts=[
                *reference_parts,
                types.Part.from_text(
                    text=build_image_prompt(prompt, include_reference_guidance=True)
                ),
            ],
        )
    ]
    config = build_manual_image_config()

    for chunk in client.models.generate_content_stream(
        model=model_name,
        contents=contents,
        config=config,
    ):
        if not chunk.parts:
            continue
        for part in chunk.parts:
            if part.inline_data and part.inline_data.data:
                extension = mimetypes.guess_extension(part.inline_data.mime_type) or ".png"
                saved_path = output_path.with_suffix(extension)
                saved_path.parent.mkdir(parents=True, exist_ok=True)
                saved_path.write_bytes(part.inline_data.data)
                print(f"Saved: {saved_path}")
                return saved_path
            if part.text:
                print(part.text)

    raise RuntimeError("The image response did not contain inline image data.")


def compute_timestamped_filename(
    beat_id: str,
    cursor_frames: int,
    fps: int,
    extension: str = ".png",
) -> str:
    total_seconds = cursor_frames / fps
    minutes = int(total_seconds // 60)
    seconds = int(total_seconds % 60)
    return f"{beat_id}_{minutes:02d}.{seconds:02d}{extension}"


def _env_or(key: str, default: str) -> str:
    return os.environ.get(key, default)


def _required_env(key: str) -> str:
    value = os.environ.get(key)
    if not value:
        raise SystemExit(f"{key} must be set.")
    return value


def get_config() -> dict[str, Any]:
    model_id = os.environ.get("BATCH_MODEL_ID")
    if not model_id:
        raise SystemExit("BATCH_MODEL_ID must be set.")
    return {
        "project_id": _required_env("GCP_PROJECT_ID"),
        "region": _env_or("GCP_REGION", "us-central1"),
        "bucket_name": _required_env("GCS_BUCKET_NAME"),
        "reference_prefix": _env_or("GCS_REFERENCE_PREFIX", "batch-references"),
        "jsonl_prefix": _env_or("GCS_JSONL_PREFIX", "batch-jsonl"),
        "result_prefix": _env_or("GCS_RESULT_PREFIX", "batch-results"),
        "model_id": model_id,
        "poll_interval": int(_env_or("BATCH_JOB_POLL_INTERVAL", "60")),
        "timeout_hours": int(_env_or("BATCH_JOB_TIMEOUT_HOURS", "2")),
    }


def upload_file_to_gcs(bucket: Any, local_path: Path, gcs_key: str) -> str:
    blob = bucket.blob(gcs_key)
    blob.upload_from_filename(str(local_path))
    return f"gs://{bucket.name}/{gcs_key}"


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ensure_reference_uploaded(bucket: Any, local_reference: Path, prefix: str) -> str:
    h = file_hash(local_reference)
    gcs_key = f"{prefix}/{h}{local_reference.suffix}"
    blob = bucket.blob(gcs_key)
    if not blob.exists():
        print(f"Uploading reference image to gs://{bucket.name}/{gcs_key} ...")
        blob.upload_from_filename(str(local_reference))
    else:
        print(f"Reference image already on GCS: gs://{bucket.name}/{gcs_key}")
    return f"gs://{bucket.name}/{gcs_key}"


def build_jsonl_lines(
    plan: dict[str, Any],
    reference_uri: str | list[str],
    generate_thumbnail: bool,
    beat_file: Path | None = None,
) -> tuple[list[str], list[str]]:
    video = plan["video"]
    image_cfg = plan["image_generation"]
    normalized_references = normalize_reference_images(image_cfg)
    reference_uris = [reference_uri] if isinstance(reference_uri, str) else list(reference_uri)
    if len(reference_uris) != len(normalized_references.reference_images):
        raise SystemExit(
            "Reference URI count must match normalized reference image count "
            f"({len(reference_uris)} != {len(normalized_references.reference_images)})."
        )
    reference_parts = [
        {
            "fileData": {
                "mimeType": reference.mime_type,
                "fileUri": uri,
            }
        }
        for reference, uri in zip(normalized_references.reference_images, reference_uris)
    ]
    generation_config: dict[str, Any] = {
        "responseModalities": image_cfg.get("response_modalities", ["IMAGE"]),
        "imageConfig": {"aspectRatio": video.get("aspect_ratio", "16:9")},
    }

    beat_ids: list[str] = []
    lines: list[str] = []

    visual_beats = select_visual_beats_from_file(plan, beat_file)
    for beat in visual_beats:
        beat_id = beat["beat_id"]
        policy = resolve_beat_text_policy(plan, beat)
        request: dict[str, Any] = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        *reference_parts,
                        {
                            "text": build_image_prompt(
                                beat["prompt"],
                                text_policy=policy,
                                exact_text=beat.get("text"),
                                visual_treatment=normalized_references.visual_treatment,
                                include_reference_guidance=bool(reference_parts),
                            )
                        },
                    ],
                }
            ],
            "generationConfig": generation_config,
        }
        if image_cfg.get("system_instruction"):
            request["systemInstruction"] = {
                "parts": [
                    {
                        "text": system_instruction_for_text_policy(
                            image_cfg["system_instruction"],
                            policy,
                        )
                    },
                    {"text": text_policy_instruction(policy, beat.get("text"))},
                ]
            }
        beat_ids.append(beat_id)
        lines.append(json.dumps({"key": beat_id, "request": request}, ensure_ascii=False))

    if generate_thumbnail and video.get("thumbnail_prompt"):
        thumb_text = video.get("thumbnail_text")
        policy = thumbnail_text_policy(video)
        request = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        *reference_parts,
                        {
                            "text": build_image_prompt(
                                video["thumbnail_prompt"],
                                text_policy=policy,
                                exact_text=thumb_text,
                                visual_treatment=normalized_references.visual_treatment,
                                include_reference_guidance=bool(reference_parts),
                            )
                        },
                    ],
                }
            ],
            "generationConfig": generation_config,
        }
        if image_cfg.get("system_instruction"):
            request["systemInstruction"] = {
                "parts": [
                    {
                        "text": system_instruction_for_text_policy(
                            image_cfg["system_instruction"],
                            policy,
                        )
                    },
                    {"text": text_policy_instruction(policy, thumb_text)},
                ]
            }
        beat_ids.append("thumbnail")
        lines.append(json.dumps({"key": "thumbnail", "request": request}, ensure_ascii=False))

    return beat_ids, lines


def prefix_batch_jsonl_keys(plan_id: str, lines: list[str]) -> list[str]:
    prefixed = []
    for line in lines:
        row = json.loads(line)
        row["key"] = f"{plan_id}::{row.get('key', '')}"
        prefixed.append(json.dumps(row, ensure_ascii=False))
    return prefixed

def submit_batch_job(config: dict[str, Any], jsonl_gcs_uri: str) -> Any:
    _lazy_imports()
    model_name = f"publishers/google/models/{config['model_id']}"
    job = _aiplatform.BatchPredictionJob.create(
        job_display_name=f"storybeat-batch-{uuid.uuid4().hex[:8]}",
        model_name=model_name,
        gcs_source=jsonl_gcs_uri,
        gcs_destination_prefix=f"gs://{config['bucket_name']}/{config['result_prefix']}/",
    )
    print(f"Batch job submitted: {job.resource_name}")
    print(f"Job display name: {job.display_name}")
    return job


def poll_job(job: Any, poll_interval: int, timeout_hours: int) -> None:
    deadline = time.time() + timeout_hours * 3600
    while time.time() < deadline:
        try:
            from google.cloud.aiplatform import BatchPredictionJob

            fresh = BatchPredictionJob(job.resource_name)
            state = fresh.state
            if hasattr(state, "name"):
                state = state.name
            if hasattr(fresh, "_gca_resource"):
                job._gca_resource = fresh._gca_resource
        except Exception as exc:
            print(f"  Warning: could not refresh job state: {exc}")
            time.sleep(poll_interval)
            continue

        if state in ("JOB_STATE_SUCCEEDED", "JOB_STATE_PARTIALLY_SUCCEEDED"):
            print(f"Job {job.resource_name} finished with state: {state}")
            return
        if state in ("JOB_STATE_FAILED", "JOB_STATE_CANCELLED"):
            print(f"Job {job.resource_name} ended with state: {state}")
            for error in job.error or []:
                print(f"  Error: {error}")
            raise SystemExit(f"Batch job did not succeed. Final state: {state}")

        print(f"  Job state: {state}  (checking again in {poll_interval}s)")
        time.sleep(poll_interval)

    raise SystemExit(
        f"Batch job did not complete within {timeout_hours} hour(s). "
        f"Check the Vertex AI console for job {job.resource_name}."
    )


def _extract_image_from_row(row: dict[str, Any]) -> tuple[str, str, str] | None:
    entry_id = row.get("key", "")
    instance = row.get("instance", {})
    if not entry_id and isinstance(instance, dict):
        entry_id = instance.get("id", "")

    candidates: list[Any] = []
    response = row.get("response", {})
    if isinstance(response, dict):
        response_candidates = response.get("candidates", [])
        if isinstance(response_candidates, list):
            candidates = response_candidates

    if not candidates:
        predictions = row.get("predictions", [])
        if not isinstance(predictions, list) or len(predictions) == 0:
            return None
        candidates = predictions[0].get("candidates", [])
    if not isinstance(candidates, list) or len(candidates) == 0:
        return None

    content = candidates[0].get("content", {})
    parts = content.get("parts", []) if isinstance(content, dict) else []
    if not isinstance(parts, list) or len(parts) == 0:
        return None

    data_b64 = ""
    mime = "image/png"
    for part in parts:
        if not isinstance(part, dict):
            continue
        inline_data = part.get("inline_data") or part.get("inlineData") or {}
        if not isinstance(inline_data, dict):
            continue
        data_b64 = inline_data.get("data", "")
        mime = inline_data.get("mime_type", inline_data.get("mimeType", "image/png"))
        if data_b64:
            break

    if not data_b64:
        return None
    return entry_id, mime, data_b64


def _gcs_prefix_from_uri(uri: str, bucket_name: str) -> str | None:
    prefix = f"gs://{bucket_name}/"
    if not uri.startswith(prefix):
        return None
    key_prefix = uri[len(prefix) :].strip("/")
    return f"{key_prefix}/" if key_prefix else ""


def _prediction_prefixes_for_job(job: Any, bucket_name: str) -> list[str]:
    prefixes: list[str] = []
    for resource in (job, getattr(job, "_gca_resource", None)):
        if resource is None:
            continue
        output_info = getattr(resource, "output_info", None)
        if output_info is None:
            continue
        for attr in ("gcs_output_directory", "gcs_output_uri", "output_uri"):
            uri = getattr(output_info, attr, None)
            if not uri:
                continue
            prefix = _gcs_prefix_from_uri(str(uri), bucket_name)
            if prefix is not None and prefix not in prefixes:
                prefixes.append(prefix)

    fallback_prefix = f"{os.environ.get('GCS_RESULT_PREFIX', 'batch-results').strip('/')}/"
    if fallback_prefix not in prefixes:
        prefixes.append(fallback_prefix)
    return prefixes


def _beat_timestamps(plan: dict[str, Any], generate_thumbnail: bool) -> dict[str, int]:
    cursor_frames = 0
    timestamps: dict[str, int] = {}
    for beat in plan["visual_beats"]:
        timestamps[beat["beat_id"]] = cursor_frames
        cursor_frames += beat.get("minimum_duration_frames", 30)
    if generate_thumbnail and plan["video"].get("thumbnail_prompt"):
        timestamps["thumbnail"] = cursor_frames
    return timestamps

def download_and_extract_multi_plan(
    bucket: Any,
    job: Any,
    plan_entries: dict[str, dict[str, Any]],
) -> dict[str, int]:
    prediction_files = []
    scanned_blobs = []
    for prefix in _prediction_prefixes_for_job(job, bucket.name):
        blobs = list(bucket.list_blobs(prefix=prefix))
        scanned_blobs.extend(blobs)
        prediction_files = [b for b in blobs if b.name.endswith("predictions.jsonl")]
        if not prediction_files:
            prediction_files = [b for b in blobs if b.name.endswith(".jsonl")]
        if prediction_files:
            break

    if not prediction_files:
        print(f"No prediction .jsonl files found for job {job.resource_name}")
        for blob in scanned_blobs[:20]:
            print(f"  {blob.name}")
        raise SystemExit("Could not locate batch prediction output. Check the job status.")

    contexts: dict[str, dict[str, Any]] = {}
    for plan_id, entry in plan_entries.items():
        output_dir = entry["output_dir"]
        output_dir.mkdir(parents=True, exist_ok=True)
        contexts[plan_id] = {
            **entry,
            "fps": entry["plan"]["video"].get("fps", 30),
            "beat_timestamps": _beat_timestamps(entry["plan"], entry["generate_thumbnail"]),
        }
    counts = {plan_id: 0 for plan_id in plan_entries}

    for pred_blob in prediction_files:
        print(f"Downloading results from gs://{bucket.name}/{pred_blob.name} ...")
        content = pred_blob.download_as_text()
        for index, line in enumerate(content.strip().split("\n")):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                print(f"  [{index}] unparseable line, skipping")
                continue

            row_id = row.get("key", "")
            if "::" not in row_id:
                print(f"  [{index}] missing plan prefix, skipping")
                continue
            plan_id, beat_id = row_id.split("::", 1)
            if plan_id not in contexts:
                print(f"  [{index}] unknown plan prefix {plan_id}, skipping")
                continue

            result = _extract_image_from_row(row)
            if result is None:
                print(f"  [{index}] {row_id}: no image data in row")
                continue
            _entry_id, mime, data_b64 = result
            context = contexts[plan_id]
            beat_timestamps = context["beat_timestamps"]
            if beat_id not in beat_timestamps:
                print(f"  [{index}] {row_id}: unknown beat id, skipping")
                continue
            try:
                image_bytes = base64.b64decode(data_b64)
            except Exception as exc:
                print(f"  [{index}] {row_id}: failed to decode base64: {exc}")
                continue

            extension = mimetypes.guess_extension(mime) or ".png"
            output_path = context["output_dir"] / compute_timestamped_filename(
                beat_id, beat_timestamps.get(beat_id, 0), context["fps"], extension
            )
            output_path.write_bytes(image_bytes)
            print(f"  [{index}] Saved: {output_path}")
            if beat_id == "thumbnail":
                context["manifest"]["thumbnail_asset"] = {"file_path": str(output_path)}
            else:
                set_image_asset(context["manifest"], beat_id, str(output_path))
            counts[plan_id] += 1

    return counts

def download_and_extract(
    bucket: Any,
    job: Any,
    output_dir: Path,
    plan: dict[str, Any],
    manifest: dict[str, Any],
    generate_thumbnail: bool,
    beat_ids: list[str],
) -> None:
    _lazy_imports()
    video = plan["video"]
    fps = video.get("fps", 30)
    prediction_files = []
    scanned_blobs = []
    for prefix in _prediction_prefixes_for_job(job, bucket.name):
        blobs = list(bucket.list_blobs(prefix=prefix))
        scanned_blobs.extend(blobs)
        prediction_files = [b for b in blobs if b.name.endswith("predictions.jsonl")]
        if not prediction_files:
            prediction_files = [b for b in blobs if b.name.endswith(".jsonl")]
        if prediction_files:
            break

    if not prediction_files:
        print(f"No prediction .jsonl files found for job {job.resource_name}")
        for blob in scanned_blobs[:20]:
            print(f"  {blob.name}")
        raise SystemExit("Could not locate batch prediction output. Check the job status.")

    output_dir.mkdir(parents=True, exist_ok=True)
    cursor_frames = 0
    beat_timestamps: dict[str, int] = {}
    for beat in plan["visual_beats"]:
        beat_timestamps[beat["beat_id"]] = cursor_frames
        cursor_frames += beat.get("minimum_duration_frames", 30)
    if generate_thumbnail and plan["video"].get("thumbnail_prompt"):
        beat_timestamps["thumbnail"] = cursor_frames

    images_extracted = 0
    for pred_blob in prediction_files:
        print(f"Downloading results from gs://{bucket.name}/{pred_blob.name} ...")
        content = pred_blob.download_as_text()
        for index, line in enumerate(content.strip().split("\n")):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                print(f"  [{index}] unparseable line, skipping")
                continue

            row_id = row.get("key", "")
            instance = row.get("instance", {})
            if not row_id and isinstance(instance, dict):
                row_id = instance.get("id", "")
            fallback_id = beat_ids[index] if index < len(beat_ids) else ""
            display_id = row_id or fallback_id or f"line_{index}"
            if index >= len(beat_ids) and not row_id:
                print(f"  Warning: output line {index} exceeds beat_ids count")
                continue

            result = _extract_image_from_row(row)
            if result is None:
                if "status" in row:
                    status = row["status"]
                    msg = status.get("message", str(status))[:300] if isinstance(status, dict) else str(status)[:300]
                    print(f"  [{index}] {display_id}: FAILED - {msg}")
                else:
                    print(f"  [{index}] {display_id}: no image data in row")
                continue

            entry_id, mime, data_b64 = result
            actual_id = entry_id if entry_id and entry_id in beat_timestamps else fallback_id or display_id
            try:
                image_bytes = base64.b64decode(data_b64)
            except Exception as exc:
                print(f"  [{index}] {actual_id}: failed to decode base64: {exc}")
                continue

            extension = mimetypes.guess_extension(mime) or ".png"
            output_path = output_dir / compute_timestamped_filename(
                actual_id, beat_timestamps.get(actual_id, 0), fps, extension
            )
            output_path.write_bytes(image_bytes)
            print(f"  [{index}] Saved: {output_path}")
            if actual_id == "thumbnail":
                manifest["thumbnail_asset"] = {"file_path": str(output_path)}
            else:
                set_image_asset(manifest, actual_id, str(output_path))
            images_extracted += 1

    print(f"\nExtracted {images_extracted} images to {output_dir}")
