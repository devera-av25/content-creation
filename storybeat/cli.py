from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Callable

from dotenv import load_dotenv

from .audio import generate_google_cloud_tts_segment, generate_one_segment
from .images import (
    build_jsonl_lines,
    download_and_extract,
    ensure_reference_uploaded,
    generate_one_image,
    generate_manual_image,
    get_config,
    poll_job,
    resolve_beat_text_policy,
    select_visual_beats,
    submit_batch_job,
    thumbnail_text_policy,
    upload_file_to_gcs,
)
from .io import load_json, resolve_reference_path, save_json
from .manifest import load_assets_manifest, set_audio_asset, set_image_asset
from .paths import default_render_output_for_timeline, paths_for_plan_from_cwd
from .plans import load_plan
from .references import MASCOT_REFERENCE_IMAGES, normalize_reference_images, resolve_reference_image_path
from .render import render_video
from .timeline import resolve_timeline

ProgressCallback = Callable[[str, str, str | None], None]

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="storybeat",
        description="Run the local Storybeat content pipeline.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    images = subparsers.add_parser("vertex-images", help="Generate images with Vertex AI online generation.")
    images.add_argument("--plan", type=Path, required=True)
    images.add_argument("--output-root", type=Path, default=None)
    images.add_argument("--output-dir", type=Path, default=None)
    images.add_argument("--assets-manifest", type=Path, default=None)
    images.add_argument("--generate-thumbnail", action="store_true")
    images.add_argument("--beat-id", type=str, default=None)
    images.add_argument("--thumbnail-only", action="store_true")
    images.add_argument("--overwrite", action="store_true")

    manual = subparsers.add_parser("prompt-image", help="Generate one image from a manual prompt.")
    manual.add_argument("--prompt", type=str, required=True)
    manual.add_argument("--output", type=Path, required=True)
    manual.add_argument("--overwrite", action="store_true")

    batch = subparsers.add_parser("batch-images", help="Generate images with Vertex AI batch prediction.")
    batch.add_argument("--plan", type=Path, required=True)
    batch.add_argument("--output-root", type=Path, default=None)
    batch.add_argument("--output-dir", type=Path, default=None)
    batch.add_argument("--assets-manifest", type=Path, default=None)
    batch.add_argument("--generate-thumbnail", action="store_true")
    batch.add_argument("--no-poll", action="store_true")
    batch.add_argument("--extract-only", type=str, default=None, metavar="JOB_NAME")
    batch.add_argument("--beat-file", type=Path, default=None)

    audio = subparsers.add_parser("audio", help="Generate narration audio with the configured TTS provider.")
    audio.add_argument("--plan", type=Path, required=True)
    audio.add_argument("--output-root", type=Path, default=None)
    audio.add_argument("--output-dir", type=Path, default=None)
    audio.add_argument("--assets-manifest", type=Path, default=None)
    audio.add_argument("--overwrite", action="store_true")

    timeline = subparsers.add_parser("timeline", help="Resolve the frame-accurate timeline.")
    timeline.add_argument("--plan", type=Path, required=True)
    timeline.add_argument("--output-root", type=Path, default=None)
    timeline.add_argument("--assets-manifest", type=Path, default=None)
    timeline.add_argument("--output", type=Path, default=None)

    render = subparsers.add_parser("render", help="Render an MP4 from a resolved timeline.")
    render.add_argument("--timeline", type=Path, required=True)
    render.add_argument("--output", type=Path, default=None)
    render.add_argument("--segment-dir", type=Path, default=None)
    render.add_argument("--keep-temp", action="store_true")

    run = subparsers.add_parser("run", help="Run images, audio, timeline, and optional render.")
    run.add_argument("--plan", type=Path, required=True)
    run.add_argument("--output-root", type=Path, default=None)
    run.add_argument("--images-dir", type=Path, default=None)
    run.add_argument("--audio-dir", type=Path, default=None)
    run.add_argument("--assets-manifest", type=Path, default=None)
    run.add_argument("--timeline-output", type=Path, default=None)
    run.add_argument("--video-output", type=Path, default=None)
    run.add_argument("--segment-dir", type=Path, default=None)
    run.add_argument("--generate-thumbnail", action="store_true")
    run.add_argument(
        "--image-mode",
        choices=("batch", "vertex"),
        default="batch",
        help="Choose batch prediction or online Vertex generation for the image step.",
    )
    run.add_argument(
        "--no-retry-missing-images",
        action="store_true",
        help="Do not retry missing batch image assets with online Vertex generation.",
    )
    run.add_argument(
        "--missing-image-retry-attempts",
        type=int,
        default=4,
        help="Maximum online Vertex attempts per missing batch image asset.",
    )
    run.add_argument(
        "--missing-image-retry-delay-seconds",
        type=int,
        default=60,
        help="Initial delay before retrying a rate-limited missing image asset; doubles after each retry.",
    )
    run.add_argument("--overwrite", action="store_true")

    gui = subparsers.add_parser("gui", help="Start the local Storybeat browser UI.")
    gui.add_argument("--host", default="127.0.0.1")
    gui.add_argument("--port", type=int, default=5055)
    gui.add_argument("--project-root", type=Path, default=None)

    return parser


def _defaults_for_args(args: argparse.Namespace):
    return paths_for_plan_from_cwd(args.plan, output_root=args.output_root)


def _defaulted_images_dir(args: argparse.Namespace) -> Path:
    return args.output_dir or _defaults_for_args(args).images_dir


def _defaulted_audio_dir(args: argparse.Namespace) -> Path:
    return args.output_dir or _defaults_for_args(args).audio_dir


def _defaulted_assets_manifest(args: argparse.Namespace) -> Path:
    return args.assets_manifest or _defaults_for_args(args).assets_manifest


def _defaulted_beat_file(args: argparse.Namespace) -> Path:
    return args.beat_file or (_defaults_for_args(args).run_dir / "beats.txt")


def _defaulted_timeline_output(args: argparse.Namespace) -> Path:
    return args.output or _defaults_for_args(args).timeline


def _normalized_reference_paths(plan_path: Path, image_generation: dict) -> list[Path]:
    normalized = normalize_reference_images(image_generation)
    return [
        resolve_reference_image_path(plan_path, reference.path)
        for reference in normalized.reference_images
    ]


def _manual_reference_paths() -> list[Path]:
    return [
        resolve_reference_image_path(Path.cwd() / "manual_prompt.json", reference.path)
        for reference in MASCOT_REFERENCE_IMAGES
    ]


def _emit_reference_debug(image_generation: dict) -> None:
    if not (
        os.environ.get("STORYBEAT_VERBOSE")
        or os.environ.get("STORYBEAT_DEBUG_REFERENCES")
    ):
        return
    normalized = normalize_reference_images(image_generation)
    if normalized.reference_images:
        selected = ", ".join(
            f"{reference.role}:{reference.path}"
            for reference in normalized.reference_images
        )
        print(f"Selected reference images: {selected}")
    else:
        print("Selected reference images: none")


def _missing_image_beat_ids(plan: dict, manifest: dict) -> list[str]:
    generated_ids = {
        item.get("beat_id")
        for item in manifest.get("image_assets", [])
        if item.get("beat_id")
    }
    return [
        beat["beat_id"]
        for beat in plan.get("visual_beats", [])
        if beat.get("beat_id") not in generated_ids
    ]


def _is_retryable_vertex_image_error(exc: BaseException) -> bool:
    status_code = getattr(exc, "status_code", None)
    if status_code == 429:
        return True
    message = str(exc).lower()
    return "429" in message or "resource_exhausted" in message or "resource exhausted" in message


def _run_vertex_image_with_retry(
    image_args: argparse.Namespace,
    *,
    attempts: int,
    delay_seconds: int,
) -> None:
    attempts = max(1, attempts)
    delay_seconds = max(0, delay_seconds)
    for attempt in range(1, attempts + 1):
        try:
            run_vertex_images(image_args)
            return
        except Exception as exc:
            if attempt == attempts or not _is_retryable_vertex_image_error(exc):
                raise
            print(
                f"{image_args.beat_id} hit RESOURCE_EXHAUSTED; "
                f"waiting {delay_seconds}s before retry {attempt + 1}/{attempts}..."
            )
            time.sleep(delay_seconds)
            delay_seconds *= 2


def create_google_cloud_tts_client():
    try:
        from google.cloud import texttospeech_v1
    except ImportError as exc:
        raise SystemExit(
            "Google Cloud TTS requires google-cloud-texttospeech. "
            "Install dependencies with: .venv/bin/pip install -r requirements.txt"
        ) from exc
    return texttospeech_v1.TextToSpeechClient()


def run_vertex_images(args: argparse.Namespace) -> int:
    load_dotenv()
    from google import genai
    from google.genai import types

    if args.thumbnail_only and args.beat_id:
        raise SystemExit("--thumbnail-only cannot be combined with --beat-id.")

    plan = load_plan(args.plan)
    image_generation = plan["image_generation"]
    _emit_reference_debug(image_generation)
    output_dir = _defaulted_images_dir(args)
    assets_manifest = _defaulted_assets_manifest(args)
    manifest = load_assets_manifest(assets_manifest)
    normalized_references = normalize_reference_images(image_generation)
    reference_paths = _normalized_reference_paths(args.plan, image_generation)
    reference_parts = [
        types.Part.from_bytes(
            mime_type=reference.mime_type,
            data=reference_path.read_bytes(),
        )
        for reference, reference_path in zip(normalized_references.reference_images, reference_paths)
    ]
    cfg = get_config()
    client = genai.Client(
        vertexai=True,
        project=cfg["project_id"],
        location=cfg["region"],
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    if not args.thumbnail_only:
        for beat in select_visual_beats(plan, args.beat_id):
            beat_id = beat["beat_id"]
            policy = resolve_beat_text_policy(plan, beat)
            existing = next(
                (item for item in manifest["image_assets"] if item["beat_id"] == beat_id),
                None,
            )
            if existing and Path(existing["file_path"]).is_file() and not args.overwrite:
                print(f"Skipping existing image: {existing['file_path']}")
                continue
            output_path = generate_one_image(
                client,
                plan=plan,
                reference_parts=reference_parts,
                prompt=beat["prompt"],
                output_base=output_dir / beat_id,
                text_policy=policy,
                exact_text=beat.get("text"),
            )
            set_image_asset(manifest, beat_id, str(output_path))

    if (args.generate_thumbnail or args.thumbnail_only) and plan["video"].get("thumbnail_prompt"):
        thumb_text = plan["video"].get("thumbnail_text")
        policy = thumbnail_text_policy(plan["video"])
        existing_thumbnail = manifest.get("thumbnail_asset") or {}
        existing_thumbnail_path = existing_thumbnail.get("file_path")
        if existing_thumbnail_path and Path(existing_thumbnail_path).is_file() and not args.overwrite:
            print(f"Skipping existing thumbnail: {existing_thumbnail_path}")
        else:
            thumbnail_path = generate_one_image(
                client,
                plan=plan,
                reference_parts=reference_parts,
                prompt=plan["video"]["thumbnail_prompt"],
                output_base=output_dir / "thumbnail",
                text_policy=policy,
                exact_text=thumb_text,
            )
            manifest["thumbnail_asset"] = {"file_path": str(thumbnail_path)}
    elif args.thumbnail_only:
        raise SystemExit("Plan does not contain video.thumbnail_prompt.")

    save_json(assets_manifest, manifest)
    print(f"Updated assets manifest: {assets_manifest}")
    return 0


def run_prompt_image(args: argparse.Namespace) -> int:
    load_dotenv()
    output_path = args.output
    if output_path.exists() and not args.overwrite:
        raise SystemExit(f"Output file already exists: {output_path}")

    from google import genai
    from google.genai import types

    reference_parts = [
        types.Part.from_bytes(
            mime_type=reference.mime_type,
            data=reference_path.read_bytes(),
        )
        for reference, reference_path in zip(MASCOT_REFERENCE_IMAGES, _manual_reference_paths())
    ]
    api_key = os.environ.get("GOOGLE_CLOUD_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if api_key:
        client = genai.Client(vertexai=True, api_key=api_key)
    else:
        cfg = get_config()
        client = genai.Client(
            vertexai=True,
            project=cfg["project_id"],
            location=cfg["region"],
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    generate_manual_image(
        client,
        reference_parts=reference_parts,
        prompt=args.prompt,
        output_path=output_path,
    )
    return 0


def run_batch_images(args: argparse.Namespace) -> int:
    load_dotenv()
    cfg = get_config()
    plan = load_plan(args.plan)
    _emit_reference_debug(plan["image_generation"])
    output_dir = _defaulted_images_dir(args)
    assets_manifest = _defaulted_assets_manifest(args)
    manifest = load_assets_manifest(assets_manifest)
    from . import images as image_module

    image_module._lazy_imports()
    aiplatform = image_module._aiplatform
    storage = image_module._storage
    aiplatform.init(project=cfg["project_id"], location=cfg["region"])
    client = storage.Client(project=cfg["project_id"])
    bucket = client.bucket(cfg["bucket_name"])
    beat_file = args.beat_file
    if beat_file is None:
        candidate = _defaults_for_args(args).run_dir / "beats.txt"
        if candidate.is_file():
            beat_file = candidate

    if args.extract_only:
        print(f"Fetching existing job: {args.extract_only}")
        from google.cloud.aiplatform import BatchPredictionJob as BPJ

        job = aiplatform.BatchPredictionJob(args.extract_only)
        fresh = BPJ(args.extract_only)
        state = fresh.state
        if state not in ("JOB_STATE_SUCCEEDED", "JOB_STATE_PARTIALLY_SUCCEEDED"):
            print(f"Warning: Job state is {state}, not 'SUCCEEDED'. Attempting extraction anyway.")
        if hasattr(fresh, "_gca_resource"):
            job._gca_resource = fresh._gca_resource
        beat_ids, _ = build_jsonl_lines(
            plan,
            [
                f"gs://placeholder/reference-{index}.png"
                for index, _ in enumerate(normalize_reference_images(plan["image_generation"]).reference_images)
            ],
            args.generate_thumbnail,
            beat_file=beat_file,
        )
        download_and_extract(bucket, job, output_dir, plan, manifest, args.generate_thumbnail, beat_ids)
        save_json(assets_manifest, manifest)
        print(f"Updated assets manifest: {assets_manifest}")
        return 0

    image_cfg = plan["image_generation"]
    reference_paths = _normalized_reference_paths(args.plan, image_cfg)
    reference_uris = [
        ensure_reference_uploaded(bucket, reference_path, cfg["reference_prefix"])
        for reference_path in reference_paths
    ]
    beat_ids, jsonl_lines = build_jsonl_lines(
        plan,
        reference_uris,
        args.generate_thumbnail,
        beat_file=beat_file,
    )
    print(f"Built {len(jsonl_lines)} JSONL entries")

    jsonl_filename = f"batch_{Path(args.plan).stem}_{uuid.uuid4().hex[:8]}.jsonl"
    with tempfile.TemporaryDirectory(prefix="storybeat_batch_") as tmp_dir:
        local_jsonl = Path(tmp_dir) / jsonl_filename
        local_jsonl.write_text("\n".join(jsonl_lines) + "\n", encoding="utf-8")
        jsonl_uri = upload_file_to_gcs(bucket, local_jsonl, f"{cfg['jsonl_prefix']}/{jsonl_filename}")
    print(f"Uploaded JSONL to {jsonl_uri}")

    job = submit_batch_job(cfg, jsonl_uri)
    if args.no_poll:
        print(
            f"\nJob submitted. To check status later, run:\n"
            f"  gcloud ai batch-prediction-jobs describe {job.resource_name} --region={cfg['region']}\n"
            f"\nTo extract results after completion, run:\n"
            f"  python -m storybeat batch-images --plan {args.plan} --output-dir {output_dir} "
            f"--assets-manifest {assets_manifest} "
            f"{'--generate-thumbnail ' if args.generate_thumbnail else ''}"
            f"--extract-only {job.resource_name}"
        )
        if beat_file is not None:
            print(f"Beat file: {beat_file}")
        print(f"Job resource name: {job.resource_name}")
        return 0

    poll_job(job, cfg["poll_interval"], cfg["timeout_hours"])
    download_and_extract(bucket, job, output_dir, plan, manifest, args.generate_thumbnail, beat_ids)
    save_json(assets_manifest, manifest)
    print(f"Updated assets manifest: {assets_manifest}")
    return 0


def run_audio(args: argparse.Namespace) -> int:
    load_dotenv()

    plan = load_plan(args.plan)
    tts_config = plan["tts_generation"]
    output_dir = _defaulted_audio_dir(args)
    assets_manifest = _defaulted_assets_manifest(args)
    manifest = load_assets_manifest(assets_manifest)
    provider = str(tts_config.get("provider", "gemini_tts")).lower()
    if provider == "google_cloud_tts":
        client = create_google_cloud_tts_client()
    else:
        from google import genai

        cfg = get_config()
        client = genai.Client(
            vertexai=True,
            project=cfg["project_id"],
            location=cfg["region"],
        )
    output_dir.mkdir(parents=True, exist_ok=True)

    for segment in plan["narration_segments"]:
        segment_id = segment["segment_id"]
        output_path = output_dir / f"{segment_id}.wav"
        existing = next(
            (item for item in manifest["audio_assets"] if item["segment_id"] == segment_id),
            None,
        )
        if existing and Path(existing["file_path"]).is_file() and not args.overwrite:
            print(f"Skipping existing audio: {existing['file_path']}")
            continue
        if provider == "google_cloud_tts":
            sample_rate_hz, channels, duration_samples = generate_google_cloud_tts_segment(
                client,
                tts_config=tts_config,
                segment=segment,
                output_path=output_path,
            )
        else:
            sample_rate_hz, channels, duration_samples = generate_one_segment(
                client,
                tts_config=tts_config,
                narration=segment["narration"],
                output_path=output_path,
            )
        set_audio_asset(
            manifest,
            segment_id=segment_id,
            file_path=str(output_path),
            sample_rate_hz=sample_rate_hz,
            channels=channels,
            duration_samples=duration_samples,
        )
        print(f"Saved: {output_path}")

    save_json(assets_manifest, manifest)
    print(f"Updated assets manifest: {assets_manifest}")
    return 0


def run_timeline(args: argparse.Namespace) -> int:
    plan = load_plan(args.plan)
    assets_manifest = _defaulted_assets_manifest(args)
    output = _defaulted_timeline_output(args)
    assets = load_json(assets_manifest)
    timeline = resolve_timeline(plan, assets)
    save_json(output, timeline)
    print(f"Resolved timeline saved: {output}")
    print(f"Total frames: {timeline['video']['total_frames']} at {timeline['video']['fps']} fps")
    return 0


def run_render(args: argparse.Namespace) -> int:
    timeline = load_json(args.timeline)
    output = args.output or default_render_output_for_timeline(args.timeline)
    render_video(
        timeline,
        args.timeline,
        output,
        keep_temp=args.keep_temp,
        segment_dir=args.segment_dir,
    )
    return 0


def run_pipeline(args: argparse.Namespace, progress: ProgressCallback | None = None) -> int:
    if progress is None:
        progress = lambda _step_id, _status, _detail=None: None

    defaults = paths_for_plan_from_cwd(args.plan, output_root=args.output_root)
    image_args = argparse.Namespace(
        plan=args.plan,
        output_root=args.output_root,
        output_dir=args.images_dir or defaults.images_dir,
        assets_manifest=args.assets_manifest or defaults.assets_manifest,
        generate_thumbnail=args.generate_thumbnail,
        beat_id=None,
        thumbnail_only=False,
        overwrite=args.overwrite,
    )
    audio_args = argparse.Namespace(
        plan=args.plan,
        output_root=args.output_root,
        output_dir=args.audio_dir or defaults.audio_dir,
        assets_manifest=args.assets_manifest or defaults.assets_manifest,
        overwrite=args.overwrite,
    )
    timeline_args = argparse.Namespace(
        plan=args.plan,
        output_root=args.output_root,
        assets_manifest=args.assets_manifest or defaults.assets_manifest,
        output=args.timeline_output or defaults.timeline,
    )
    progress("validate", "running", "Loading plan JSON")
    load_plan(args.plan)
    progress("validate", "done", "Plan loaded")

    progress(
        "images",
        "running",
        "Live Vertex images" if args.image_mode == "vertex" else "Batch images",
    )
    if args.image_mode == "vertex":
        run_vertex_images(image_args)
        progress("images", "done", "Images generated")
        progress("retry_images", "skipped", "Vertex mode does not use missing-image retry")
    else:
        run_batch_images(
            argparse.Namespace(
                plan=args.plan,
                output_root=args.output_root,
                output_dir=args.images_dir or defaults.images_dir,
                assets_manifest=args.assets_manifest or defaults.assets_manifest,
                generate_thumbnail=args.generate_thumbnail,
                beat_file=None,
                no_poll=False,
                extract_only=None,
            )
        )
        progress("images", "done", "Batch image step finished")
        if not args.no_retry_missing_images:
            plan = load_plan(args.plan)
            assets_manifest = args.assets_manifest or defaults.assets_manifest
            manifest = load_assets_manifest(assets_manifest)
            missing_beat_ids = _missing_image_beat_ids(plan, manifest)
            if missing_beat_ids:
                progress("retry_images", "running", f"{len(missing_beat_ids)} missing image(s)")
            else:
                progress("retry_images", "skipped", "No missing image assets")
            if missing_beat_ids:
                print(
                    "Retrying missing image assets with online Vertex generation: "
                    + ", ".join(missing_beat_ids)
                )
            for beat_id in missing_beat_ids:
                retry_image_args = argparse.Namespace(
                    plan=args.plan,
                    output_root=args.output_root,
                    output_dir=args.images_dir or defaults.images_dir,
                    assets_manifest=assets_manifest,
                    generate_thumbnail=False,
                    beat_id=beat_id,
                    thumbnail_only=False,
                    overwrite=args.overwrite,
                )
                _run_vertex_image_with_retry(
                    retry_image_args,
                    attempts=args.missing_image_retry_attempts,
                    delay_seconds=args.missing_image_retry_delay_seconds,
                )
            if missing_beat_ids:
                progress("retry_images", "done", "Missing images retried")
        else:
            progress("retry_images", "skipped", "Missing-image retry disabled")
    progress("audio", "running", "Generating narration audio")
    run_audio(audio_args)
    progress("audio", "done", "Audio assets ready")
    progress("timeline", "running", "Resolving timeline")
    run_timeline(timeline_args)
    progress("timeline", "done", "Timeline resolved")
    if args.video_output:
        progress("render", "running", "Rendering video")
        render_args = argparse.Namespace(
            timeline=args.timeline_output or defaults.timeline,
            output=args.video_output,
            keep_temp=False,
            segment_dir=args.segment_dir,
        )
        run_render(render_args)
        progress("render", "done", "Video rendered")
    else:
        progress("render", "skipped", "No video output selected")
    progress("outputs", "done", "Outputs refreshed")
    return 0


def run_gui(args: argparse.Namespace) -> int:
    from .gui import serve_gui

    return serve_gui(args)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "vertex-images": run_vertex_images,
        "batch-images": run_batch_images,
        "prompt-image": run_prompt_image,
        "audio": run_audio,
        "timeline": run_timeline,
        "render": run_render,
        "run": run_pipeline,
        "gui": run_gui,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
