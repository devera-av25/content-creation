from __future__ import annotations

import argparse
import base64
import hashlib
import json
import mimetypes
import os
import time
import uuid
from pathlib import Path
from typing import Any

from .manifest import set_image_asset

_aiplatform = None
_storage = None


def _lazy_imports():
    global _aiplatform, _storage
    if _aiplatform is None:
        from google.cloud import aiplatform
        from google.cloud import storage

        _aiplatform = aiplatform
        _storage = storage


STYLE_LOCK_PROMPT = (
    "Use the attached image only as a visual style reference. Match the simple "
    "2D hand-drawn stick-figure cartoon style: thick black imperfect outlines, "
    "round white heads, thin stick limbs, flat pale yellow background, simple "
    "green ground, sparse flat props. Do not create photorealistic, cinematic, "
    "3D, or realistic images. Do not include written text, captions, "
    "timestamps, or UI.\n"
)


def build_image_prompt(prompt: str, negative_prompt: str | None = None) -> str:
    text = f"{STYLE_LOCK_PROMPT}Scene: {prompt}"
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


def build_image_config(plan: dict[str, Any]) -> Any:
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
        system_instruction=[image_generation["system_instruction"]],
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
    reference_part: Any,
    prompt: str,
    output_base: Path,
) -> Path:
    from google.genai import types

    image_generation = plan["image_generation"]
    config = build_image_config(plan)
    model_name = os.environ.get("REALTIME_MODEL_ID")
    if not model_name:
        raise SystemExit("REALTIME_MODEL_ID must be set for live image generation.")
    contents = [
        types.Content(
            role="user",
            parts=[
                reference_part,
                types.Part.from_text(
                    text=build_image_prompt(
                        prompt,
                        negative_prompt=(
                            image_generation.get("negative_prompt")
                            or os.environ.get("IMAGE_NEGATIVE_PROMPT")
                        ),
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
    reference_part: Any,
    prompt: str,
    output_path: Path,
) -> Path:
    from google.genai import types

    model_name = os.environ.get("MANUAL_REALTIME_MODEL_ID") or os.environ.get("REALTIME_MODEL_ID")
    if not model_name:
        raise SystemExit("MANUAL_REALTIME_MODEL_ID must be set for manual image generation.")

    contents = [
        types.Content(
            role="user",
            parts=[
                reference_part,
                types.Part.from_text(text=build_image_prompt(prompt)),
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
        "project_id": _env_or("GCP_PROJECT_ID", "starlit-road-500205-h1"),
        "region": _env_or("GCP_REGION", "us-central1"),
        "bucket_name": _env_or("GCS_BUCKET_NAME", "reels-thumbnails"),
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
    reference_uri: str,
    generate_thumbnail: bool,
    beat_file: Path | None = None,
) -> tuple[list[str], list[str]]:
    video = plan["video"]
    image_cfg = plan["image_generation"]
    reference_part = {
        "fileData": {
            "mimeType": image_cfg.get("reference_image_mime_type", "image/png"),
            "fileUri": reference_uri,
        }
    }
    generation_config: dict[str, Any] = {
        "responseModalities": image_cfg.get("response_modalities", ["IMAGE"]),
        "imageConfig": {"aspectRatio": video.get("aspect_ratio", "16:9")},
    }

    beat_ids: list[str] = []
    lines: list[str] = []

    visual_beats = select_visual_beats_from_file(plan, beat_file)
    for beat in visual_beats:
        beat_id = beat["beat_id"]
        request: dict[str, Any] = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        reference_part,
                        {"text": build_image_prompt(beat["prompt"])},
                    ],
                }
            ],
            "generationConfig": generation_config,
        }
        if image_cfg.get("system_instruction"):
            request["systemInstruction"] = {
                "parts": [{"text": image_cfg["system_instruction"]}]
            }
        beat_ids.append(beat_id)
        lines.append(json.dumps({"key": beat_id, "request": request}, ensure_ascii=False))

    if generate_thumbnail and video.get("thumbnail_prompt"):
        request = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        reference_part,
                        {"text": build_image_prompt(video["thumbnail_prompt"])},
                    ],
                }
            ],
            "generationConfig": generation_config,
        }
        if image_cfg.get("system_instruction"):
            request["systemInstruction"] = {
                "parts": [{"text": image_cfg["system_instruction"]}]
            }
        beat_ids.append("thumbnail")
        lines.append(json.dumps({"key": "thumbnail", "request": request}, ensure_ascii=False))

    return beat_ids, lines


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
