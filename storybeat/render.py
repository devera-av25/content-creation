from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .io import save_json


def run(command: list[str]) -> None:
    print(" ".join(command))
    subprocess.run(command, check=True)


def ffconcat_escape(path: Path) -> str:
    value = str(path.resolve()).replace("\\", "/")
    return value.replace("'", r"'\''")


def write_concat_list(paths: list[Path], output_path: Path) -> None:
    lines = [f"file '{ffconcat_escape(path)}'" for path in paths]
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def assert_continuous(track: list[dict[str, Any]], label: str) -> None:
    expected_start = 0
    for item in track:
        if item["start_frame"] != expected_start:
            raise SystemExit(
                f"{label} is not continuous at {item}. Expected start_frame {expected_start}."
            )
        expected_start += item["duration_frames"]


def _render_video_clips(
    *,
    items: list[dict[str, Any]],
    width: int,
    height: int,
    fps: int,
    render: dict[str, Any],
    temp_dir: Path,
) -> list[Path]:
    clips: list[Path] = []
    video_filter = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},fps={fps},format=yuv420p"
    )
    for item in items:
        image_path = Path(item["file_path"])
        if not image_path.is_file():
            raise SystemExit(f"Missing image asset: {image_path}")

        clip_path = temp_dir / f"{item['beat_id']}.mp4"
        run(
            [
                "ffmpeg", "-y",
                "-loop", "1",
                "-framerate", str(fps),
                "-i", str(image_path),
                "-vf", video_filter,
                "-frames:v", str(item["duration_frames"]),
                "-an",
                "-c:v", render["video_codec"],
                "-preset", render["preset"],
                "-crf", str(render["crf"]),
                "-pix_fmt", "yuv420p",
                str(clip_path),
            ]
        )
        clips.append(clip_path)
    return clips


def _segment_visual_items(
    visual_track: list[dict[str, Any]],
    segment_start: int,
    segment_end: int,
) -> list[dict[str, Any]]:
    items = [
        item
        for item in visual_track
        if item["start_frame"] >= segment_start and item["start_frame"] < segment_end
    ]
    if not items:
        raise SystemExit(
            f"Missing visual track entries for frames {segment_start}-{segment_end}."
        )
    return items


def render_video(
    timeline: dict[str, Any],
    timeline_path: Path,
    output: Path,
    *,
    keep_temp: bool = False,
    segment_dir: Path | None = None,
) -> None:
    if not shutil.which("ffmpeg"):
        raise SystemExit("FFmpeg was not found on PATH. Install FFmpeg first.")

    video = timeline["video"]
    render = timeline["render"]
    visual_track = timeline["visual_track"]
    audio_track = timeline["audio_track"]

    assert_continuous(visual_track, "visual_track")
    assert_continuous(audio_track, "audio_track")

    fps = int(video["fps"])
    width = int(video["width"])
    height = int(video["height"])
    output.parent.mkdir(parents=True, exist_ok=True)

    temp_context = tempfile.TemporaryDirectory(prefix="storybeat_v5_")
    temp_dir = Path(temp_context.name)
    try:
        video_clips = _render_video_clips(
            items=visual_track,
            width=width,
            height=height,
            fps=fps,
            render=render,
            temp_dir=temp_dir,
        )

        video_list = temp_dir / "visuals.ffconcat"
        write_concat_list(video_clips, video_list)
        visual_output = temp_dir / "visuals.mp4"
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(video_list), "-c", "copy", str(visual_output)])

        normalized_audio: list[Path] = []
        for item in audio_track:
            audio_path = Path(item["file_path"])
            if not audio_path.is_file():
                raise SystemExit(f"Missing audio asset: {audio_path}")

            normalized_path = temp_dir / f"{item['segment_id']}.wav"
            run(
                [
                    "ffmpeg", "-y",
                    "-i", str(audio_path),
                    "-ar", "24000",
                    "-ac", "1",
                    "-c:a", "pcm_s16le",
                    str(normalized_path),
                ]
            )
            normalized_audio.append(normalized_path)

        audio_list = temp_dir / "audio.ffconcat"
        write_concat_list(normalized_audio, audio_list)
        narration_output = output.parent / f"{output.stem}_narration.wav"
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(audio_list), "-c", "copy", str(narration_output)])
        run(
            [
                "ffmpeg", "-y",
                "-i", str(visual_output),
                "-i", str(narration_output),
                "-c:v", "copy",
                "-c:a", render["audio_codec"],
                "-movflags", "+faststart",
                "-shortest",
                str(output),
            ]
        )

        manifest_path = output.with_suffix(".render_manifest.json")
        save_json(
            manifest_path,
            {
                "schema_version": "5.0",
                "source_timeline_path": str(timeline_path),
                "final_video_path": str(output),
                "combined_narration_path": str(narration_output),
                "fps": fps,
                "total_frames": int(video["total_frames"]),
            },
        )
        print(f"Render manifest saved: {manifest_path}")

        if segment_dir is not None:
            segment_dir.mkdir(parents=True, exist_ok=True)

            for audio_item in audio_track:
                segment_id = audio_item["segment_id"]
                segment_start = int(audio_item["start_frame"])
                segment_end = segment_start + int(audio_item["duration_frames"])
                segment_visuals = _segment_visual_items(
                    visual_track,
                    segment_start,
                    segment_end,
                )

                segment_video_clips = _render_video_clips(
                    items=segment_visuals,
                    width=width,
                    height=height,
                    fps=fps,
                    render=render,
                    temp_dir=temp_dir,
                )
                segment_video_list = temp_dir / f"{segment_id}.video.ffconcat"
                write_concat_list(segment_video_clips, segment_video_list)
                segment_video_output = temp_dir / f"{segment_id}.video.mp4"
                run(
                    [
                        "ffmpeg", "-y",
                        "-f", "concat",
                        "-safe", "0",
                        "-i", str(segment_video_list),
                        "-c", "copy",
                        str(segment_video_output),
                    ]
                )

                audio_path = Path(audio_item["file_path"])
                if not audio_path.is_file():
                    raise SystemExit(f"Missing audio asset: {audio_path}")
                segment_audio_path = temp_dir / f"{segment_id}.wav"
                run(
                    [
                        "ffmpeg", "-y",
                        "-i", str(audio_path),
                        "-ar", "24000",
                        "-ac", "1",
                        "-c:a", "pcm_s16le",
                        str(segment_audio_path),
                    ]
                )
                segment_output = segment_dir / f"{segment_id}.mp4"
                run(
                    [
                        "ffmpeg", "-y",
                        "-i", str(segment_video_output),
                        "-i", str(segment_audio_path),
                        "-c:v", "copy",
                        "-c:a", render["audio_codec"],
                        "-movflags", "+faststart",
                        "-shortest",
                        str(segment_output),
                    ]
                )
                print(f"Segment render saved: {segment_output}")
    finally:
        if keep_temp:
            print(f"Temporary render files preserved: {temp_dir}")
            temp_context.cleanup = lambda: None
        else:
            temp_context.cleanup()
