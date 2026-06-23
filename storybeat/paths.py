from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PlanPaths:
    plan_id: str
    run_dir: Path
    images_dir: Path
    audio_dir: Path
    manifests_dir: Path
    assets_manifest: Path
    timeline: Path
    video_output: Path


def paths_for_plan(
    plan_path: Path,
    *,
    output_root: Path = Path("output"),
) -> PlanPaths:
    plan_id = plan_path.stem
    run_dir = output_root / plan_id
    manifests_dir = run_dir / "manifests"
    return PlanPaths(
        plan_id=plan_id,
        run_dir=run_dir,
        images_dir=run_dir / "images",
        audio_dir=run_dir / "audio",
        manifests_dir=manifests_dir,
        assets_manifest=manifests_dir / "generated_assets.json",
        timeline=manifests_dir / "resolved_timeline.json",
        video_output=run_dir / "final_video.mp4",
    )


def paths_for_plan_from_cwd(
    plan_path: Path,
    *,
    output_root: Path | None = None,
) -> PlanPaths:
    root = output_root if output_root is not None else Path.cwd() / "output"
    return paths_for_plan(plan_path, output_root=root)


def default_render_output_for_timeline(timeline_path: Path) -> Path:
    if timeline_path.parent.name == "manifests":
        return timeline_path.parent.parent / "final_video.mp4"
    return timeline_path.with_name("final_video.mp4")
