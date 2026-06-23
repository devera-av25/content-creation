from __future__ import annotations

from typing import Any


def duration_frames(duration_samples: int, sample_rate_hz: int, fps: int) -> int:
    if duration_samples <= 0 or sample_rate_hz <= 0:
        raise ValueError(
            "Audio duration_samples and sample_rate_hz must both be positive integers."
        )
    return (duration_samples * fps + sample_rate_hz // 2) // sample_rate_hz


def allocate_frames(
    segment_frames: int,
    beats: list[dict[str, Any]],
    *,
    max_beat_frames: int | None = None,
) -> list[int]:
    minimums = [int(beat["minimum_duration_frames"]) for beat in beats]
    weights = [int(beat["timing_weight"]) for beat in beats]

    if any(value <= 0 for value in minimums):
        raise ValueError("Each minimum_duration_frames must be a positive integer.")
    if any(value <= 0 for value in weights):
        raise ValueError("Each timing_weight must be a positive integer.")
    if max_beat_frames is not None and max_beat_frames <= 0:
        raise ValueError("max_beat_frames must be a positive integer.")

    minimum_total = sum(minimums)
    if segment_frames < minimum_total:
        beat_ids = ", ".join(beat["beat_id"] for beat in beats)
        raise ValueError(
            f"Audio is only {segment_frames} frames but its beats require at least "
            f"{minimum_total} frames: {beat_ids}. Revise narration, reduce beats, "
            "or lower minimum_duration_frames."
        )

    extras = [0 for _ in beats]
    remaining = segment_frames - minimum_total

    if max_beat_frames is not None:
        capacities = [max_beat_frames - minimum for minimum in minimums]
        if any(capacity < 0 for capacity in capacities):
            beat_ids = ", ".join(
                beat["beat_id"] for beat, minimum in zip(beats, minimums) if minimum > max_beat_frames
            )
            raise ValueError(
                f"Some beats already exceed the maximum hold of {max_beat_frames} frames: {beat_ids}."
            )
        if sum(capacities) < remaining:
            beat_ids = ", ".join(beat["beat_id"] for beat in beats)
            raise ValueError(
                f"Audio is {segment_frames} frames but its beats cannot fit within the "
                f"{max_beat_frames}-frame cap: {beat_ids}. Add more beats, shorten the narration, "
                "or lower minimum_duration_frames."
            )

        active = [index for index, capacity in enumerate(capacities) if capacity > 0]
        while remaining > 0 and active:
            total_weight = sum(weights[index] for index in active)
            base_extra = {index: 0 for index in active}
            remainders = {index: 0 for index in active}
            distributed = 0

            for index in active:
                capacity = capacities[index] - extras[index]
                if capacity <= 0:
                    continue
                target = remaining * weights[index] / total_weight
                portion = min(capacity, int(target))
                base_extra[index] = portion
                remainders[index] = min(capacity, remaining) * weights[index] - portion * total_weight
                distributed += portion

            leftover = remaining - distributed
            if leftover > 0:
                ordered = sorted(active, key=lambda i: (-remainders[i], i))
                for index in ordered:
                    if leftover <= 0:
                        break
                    capacity = capacities[index] - extras[index] - base_extra[index]
                    if capacity <= 0:
                        continue
                    base_extra[index] += 1
                    leftover -= 1

            for index, extra in base_extra.items():
                extras[index] += extra
            remaining = segment_frames - minimum_total - sum(extras)
            active = [
                index
                for index, capacity in enumerate(capacities)
                if capacity > extras[index]
            ]

        if remaining != 0:
            beat_ids = ", ".join(beat["beat_id"] for beat in beats)
            raise ValueError(
                f"Could not distribute all frames within the {max_beat_frames}-frame cap for "
                f"{beat_ids}."
            )
        return [minimum + extra for minimum, extra in zip(minimums, extras)]

    total_weight = sum(weights)
    base_extra = [(remaining * weight) // total_weight for weight in weights]
    remainders = [(remaining * weight) % total_weight for weight in weights]
    undistributed = remaining - sum(base_extra)

    for index in sorted(range(len(beats)), key=lambda i: (-remainders[i], i))[:undistributed]:
        base_extra[index] += 1

    return [minimum + extra for minimum, extra in zip(minimums, base_extra)]


def dimensions_for_aspect_ratio(aspect_ratio: str) -> tuple[int, int]:
    if aspect_ratio == "16:9":
        return 1920, 1080
    if aspect_ratio == "9:16":
        return 1080, 1920
    raise ValueError(f"Unsupported aspect ratio: {aspect_ratio}")


def resolve_timeline(plan: dict[str, Any], assets: dict[str, Any]) -> dict[str, Any]:
    video = plan["video"]
    fps = int(video["fps"])
    width, height = dimensions_for_aspect_ratio(video["aspect_ratio"])

    image_map = {
        item["beat_id"]: item["file_path"] for item in assets.get("image_assets", [])
    }
    audio_map = {item["segment_id"]: item for item in assets.get("audio_assets", [])}

    missing_images = [
        beat["beat_id"] for beat in plan["visual_beats"] if beat["beat_id"] not in image_map
    ]
    missing_audio = [
        segment["segment_id"]
        for segment in plan["narration_segments"]
        if segment["segment_id"] not in audio_map
    ]
    if missing_images:
        raise SystemExit(f"Missing generated image assets for: {', '.join(missing_images)}")
    if missing_audio:
        raise SystemExit(f"Missing generated audio assets for: {', '.join(missing_audio)}")

    beats_by_segment: dict[str, list[dict[str, Any]]] = {}
    for beat in plan["visual_beats"]:
        beats_by_segment.setdefault(beat["segment_id"], []).append(beat)

    audio_track: list[dict[str, Any]] = []
    visual_track: list[dict[str, Any]] = []
    cursor_frame = 0
    pacing_fallback_used = False

    for segment in plan["narration_segments"]:
        segment_id = segment["segment_id"]
        audio_asset = audio_map[segment_id]
        segment_frames = duration_frames(
            int(audio_asset["duration_samples"]),
            int(audio_asset["sample_rate_hz"]),
            fps,
        )
        segment_beats = beats_by_segment.get(segment_id, [])
        if not segment_beats:
            raise SystemExit(f"No visual beats found for {segment_id}.")

        try:
            allocated_frames = allocate_frames(segment_frames, segment_beats, max_beat_frames=fps * 3)
        except ValueError as exc:
            if "cap" not in str(exc):
                raise SystemExit(f"{segment_id}: {exc}") from exc
            pacing_fallback_used = True
            print(
                f"Warning: {segment_id} could not fit within the 3-second beat cap. "
                "Falling back to uncapped allocation."
            )
            allocated_frames = allocate_frames(segment_frames, segment_beats)

        audio_track.append(
            {
                "segment_id": segment_id,
                "file_path": audio_asset["file_path"],
                "start_frame": cursor_frame,
                "duration_frames": segment_frames,
            }
        )

        beat_cursor = cursor_frame
        for beat, beat_frames in zip(segment_beats, allocated_frames):
            visual_track.append(
                {
                    "beat_id": beat["beat_id"],
                    "file_path": image_map[beat["beat_id"]],
                    "start_frame": beat_cursor,
                    "duration_frames": beat_frames,
                }
            )
            beat_cursor += beat_frames

        cursor_frame += segment_frames

    return {
        "schema_version": "5.0",
        "video": {
            "title": video.get("title", video.get("topic", "Untitled Storybeat")),
            "aspect_ratio": video["aspect_ratio"],
            "fps": fps,
            "width": width,
            "height": height,
            "total_frames": cursor_frame,
        },
        "render": {
            "image_fit_mode": "cover",
            "transition": "cut",
            "video_codec": "libx264",
            "audio_codec": "aac",
            "crf": 18,
            "preset": "medium",
            "timing_fallback_used": pacing_fallback_used,
        },
        "audio_track": audio_track,
        "visual_track": visual_track,
    }
