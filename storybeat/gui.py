from __future__ import annotations

import argparse
import contextlib
import inspect
import io
import json
import mimetypes
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from .plans import validate_plan

LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}
ALLOWED_ACTIONS = {
    "batch-images",
    "vertex-images",
    "audio",
    "timeline",
    "render",
    "run",
}
STEP_LABELS = {
    "validate": "Validate plan",
    "images": "Generate images",
    "retry_images": "Retry missing images",
    "audio": "Generate audio",
    "timeline": "Build timeline",
    "render": "Render video",
    "outputs": "Refresh outputs",
}


def default_output_paths(plan_value: str) -> dict[str, str]:
    plan_id = Path(plan_value).stem or "plan"
    return {
        "video_output": f"output/{plan_id}/final_video.mp4",
        "timeline_path": f"output/{plan_id}/manifests/resolved_timeline.json",
        "segment_dir": f"output/{plan_id}/segments",
    }


def resolve_project_path(root: Path, value: str) -> Path:
    if not value or not value.strip():
        raise ValueError("Path is required.")
    root = root.resolve()
    raw_path = Path(value).expanduser()
    path = raw_path.resolve() if raw_path.is_absolute() else (root / raw_path).resolve()
    if path != root and root not in path.parents:
        raise ValueError(f"Path must stay under project root: {root}")
    return path


def _relative_path(root: Path, path: Path) -> str:
    return str(path.resolve().relative_to(root.resolve())).replace("\\", "/")


def _is_under(path: Path, parent: Path) -> bool:
    path = path.resolve()
    parent = parent.resolve()
    return path == parent or parent in path.parents


def _resolve_input_or_output_path(root: Path, value: str) -> Path:
    path = resolve_project_path(root, value)
    root = root.resolve()
    if not (_is_under(path, root / "input") or _is_under(path, root / "output")):
        raise ValueError("Only input and output files can be opened.")
    return path


def output_root_for_plan(root: Path, plan_value: str) -> Path:
    plan_id = Path(plan_value).stem or "plan"
    return (root.resolve() / "output" / plan_id).resolve()


def gui_paths_for_plan(root: Path, plan_value: str) -> dict[str, Path]:
    output_root = root.resolve() / "output"
    plan_id = Path(plan_value).stem or "plan"
    run_dir = output_root / plan_id
    return {
        "output_root": output_root,
        "timeline": run_dir / "manifests" / "resolved_timeline.json",
        "video_output": run_dir / "final_video.mp4",
        "segment_dir": run_dir / "segments",
    }


def _file_kind(path: Path) -> str:
    if path.is_dir():
        return "folder"
    suffix = path.suffix.lower()
    if suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        return "image"
    if suffix in {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}:
        return "audio"
    if suffix in {".mp4", ".mov", ".webm"}:
        return "video"
    if suffix in {".json", ".txt", ".md", ".log"}:
        return "text"
    return "file"


def list_output_files(root: Path, plan_value: str) -> dict[str, Any]:
    root = root.resolve()
    output_root = output_root_for_plan(root, plan_value)
    if not _is_under(output_root, root / "output"):
        raise ValueError("Output path must stay under output.")
    if not output_root.exists():
        return {"root": _relative_path(root, output_root), "files": []}
    files = []
    for path in sorted(output_root.rglob("*"), key=lambda item: (not item.is_dir(), str(item))):
        files.append(
            {
                "name": path.name,
                "path": _relative_path(root, path),
                "kind": _file_kind(path),
                "size": path.stat().st_size if path.is_file() else None,
                "modified": path.stat().st_mtime,
            }
        )
    return {"root": _relative_path(root, output_root), "files": files}

def list_plan_files(root: Path) -> dict[str, Any]:
    root = root.resolve()
    input_root = (root / "input").resolve()
    if not _is_under(input_root, root):
        raise ValueError("Plan path must stay under project root.")
    if not input_root.exists():
        return {"root": "input", "files": []}
    files = []
    for path in sorted(input_root.rglob("*.json"), key=lambda item: str(item)):
        if path.is_file():
            files.append(
                {
                    "name": path.name,
                    "path": _relative_path(root, path),
                    "folder": str(path.parent.relative_to(root)).replace("\\", "/"),
                    "modified": path.stat().st_mtime,
                }
            )
    return {"root": "input", "files": files}


def list_plans_with_outputs(root: Path) -> dict[str, Any]:
    files = []
    for plan in list_plan_files(root)["files"]:
        output_root = output_root_for_plan(root, plan["path"])
        if output_root.exists() and any(output_root.rglob("*")):
            files.append({**plan, "output_root": _relative_path(root, output_root)})
    return {"root": "output", "files": files}

def list_unprocessed_plan_files(root: Path) -> dict[str, Any]:
    files = []
    for plan in list_plan_files(root)["files"]:
        output_root = output_root_for_plan(root, plan["path"])
        if not output_root.exists() or not any(output_root.rglob("*")):
            files.append(plan)
    return {"root": "input", "files": files}

def next_plan_path(root: Path) -> str:
    input_root = (root.resolve() / "input").resolve()
    if not _is_under(input_root, root.resolve()):
        raise ValueError("Plan path must stay under project root.")
    max_number = -1
    if input_root.exists():
        for path in input_root.glob("splan_*.json"):
            match = re.fullmatch(r"splan_(\d+)\.json", path.name)
            if match:
                max_number = max(max_number, int(match.group(1)))
    return f"input/splan_{max_number + 1}.json"

def read_project_file(root: Path, path_value: str) -> dict[str, Any]:
    path = _resolve_input_or_output_path(root, path_value)
    if not path.is_file():
        raise ValueError(f"File not found: {path_value}")
    mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if path.suffix.lower() == ".json":
        mime_type = "application/json"
    return {
        "path": _relative_path(root, path),
        "mime_type": mime_type,
        "body": path.read_bytes(),
        "file_path": path,
    }


def reveal_path(
    root: Path,
    path_value: str,
    *,
    opener: Callable[[list[str]], None] | None = None,
) -> dict[str, Any]:
    try:
        path = _resolve_input_or_output_path(root, path_value)
        target = path if path.is_dir() else path.parent
        if sys.platform != "darwin":
            return {"ok": False, "error": "Reveal is only supported on macOS in this GUI."}
        if opener is None:
            opener = lambda command: subprocess.run(command, check=True)
        opener(["open", str(target)])
        return {"ok": True, "path": _relative_path(root, target)}
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def _optional_path(root: Path, value: str | None) -> Path | None:
    if not value:
        return None
    return resolve_project_path(root, value)


def validate_plan_content(root: Path, path_value: str, content: str) -> dict[str, Any]:
    try:
        plan = json.loads(content)
        validate_plan(plan, resolve_project_path(root, path_value))
    except (json.JSONDecodeError, SystemExit, ValueError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True}


def _normalized_plan_value(value: Any) -> str:
    return " ".join(value.strip().lower().split()) if isinstance(value, str) else ""

def _duplicate_plan_metadata_error(root: Path, path_value: str, plan: dict[str, Any]) -> str | None:
    root = root.resolve()
    target = resolve_project_path(root, path_value)
    input_root = (root / "input").resolve()
    video = plan.get("video", {})
    candidates = {
        "video.title": _normalized_plan_value(video.get("title")),
        "video.topic": _normalized_plan_value(video.get("topic")),
    }
    if not any(candidates.values()) or not input_root.exists():
        return None
    for path in sorted(input_root.rglob("*.json"), key=lambda item: str(item)):
        if path.resolve() == target or not path.is_file():
            continue
        try:
            existing_video = json.loads(path.read_text(encoding="utf-8")).get("video", {})
        except (OSError, json.JSONDecodeError, AttributeError):
            continue
        for field, value in candidates.items():
            if value and value == _normalized_plan_value(existing_video.get(field.rsplit(".", 1)[1])):
                return f"Duplicate {field} already exists in {_relative_path(root, path)}."
    return None

def load_plan_file(root: Path, path_value: str) -> dict[str, Any]:
    path = resolve_project_path(root, path_value)
    if not path.exists():
        return {"path": str(path.relative_to(root.resolve())), "content": "", "missing": True}
    return {"path": str(path.relative_to(root.resolve())), "content": path.read_text(encoding="utf-8")}

def load_existing_plan_file(root: Path, path_value: str) -> dict[str, Any]:
    path = resolve_project_path(root, path_value)
    if not _is_under(path, root.resolve() / "input"):
        raise ValueError("Existing plans must be loaded from input.")
    if not path.is_file():
        raise ValueError(f"Plan not found: {path_value}")
    return {"path": str(path.relative_to(root.resolve())), "content": path.read_text(encoding="utf-8")}


def save_plan_file(root: Path, path_value: str, content: str, overwrite: bool = False) -> dict[str, Any]:
    result = validate_plan_content(root, path_value, content)
    if not result["ok"]:
        return result
    plan = json.loads(content)
    duplicate = _duplicate_plan_metadata_error(root, path_value, plan)
    if duplicate:
        return {"ok": False, "error": duplicate}
    path = resolve_project_path(root, path_value)
    if path.exists() and not overwrite:
        return {"ok": False, "exists": True, "path": str(path.relative_to(root.resolve())), "error": "Plan already exists."}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "path": str(path.relative_to(root.resolve()))}

def save_new_plan_file(root: Path, content: str) -> dict[str, Any]:
    path_value = next_plan_path(root)
    result = validate_plan_content(root, path_value, content)
    if not result["ok"]:
        return result
    plan = json.loads(content)
    duplicate = _duplicate_plan_metadata_error(root, path_value, plan)
    if duplicate:
        return {"ok": False, "error": duplicate}
    path = resolve_project_path(root, path_value)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "path": path_value}

def check_new_plan_content(root: Path, content: str) -> dict[str, Any]:
    path_value = next_plan_path(root)
    result = validate_plan_content(root, path_value, content)
    if not result["ok"]:
        return result
    duplicate = _duplicate_plan_metadata_error(root, path_value, json.loads(content))
    if duplicate:
        return {"ok": False, "error": duplicate}
    return {"ok": True, "path": path_value}


def planned_steps(action: str, payload: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    payload = payload or {}
    if action == "run":
        return [
            _step("validate", "queued"),
            _step("images", "queued", "Vertex" if payload.get("image_mode") == "vertex" else "Batch"),
            _step("retry_images", "queued"),
            _step("audio", "queued"),
            _step("timeline", "queued"),
            _step("render", "queued"),
            _step("outputs", "queued"),
        ]
    mapping = {
        "batch-images": [_step("images", "queued", "Batch images"), _step("outputs", "queued")],
        "vertex-images": [_step("images", "queued", "Live Vertex images"), _step("outputs", "queued")],
        "audio": [_step("audio", "queued"), _step("outputs", "queued")],
        "timeline": [_step("timeline", "queued"), _step("outputs", "queued")],
        "render": [_step("render", "queued"), _step("outputs", "queued")],
    }
    return mapping.get(action, [])


def _step(step_id: str, status: str, detail: str | None = None) -> dict[str, Any]:
    return {
        "id": step_id,
        "label": STEP_LABELS[step_id],
        "status": status,
        "detail": detail,
        "started_at": None,
        "finished_at": None,
    }


class _LogCapture(io.StringIO):
    def __init__(self, log: Callable[[str], None]):
        super().__init__()
        self._log = log

    def write(self, value: str) -> int:
        if value:
            self._log(value.rstrip("\n"))
        return len(value)


class JobRegistry:
    def __init__(self) -> None:
        self._jobs: dict[str, dict[str, Any]] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._lock = threading.RLock()

    def start(
        self,
        action: str,
        func: Callable[..., None],
        *,
        steps: list[dict[str, Any]] | None = None,
        artifacts: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if any(job["status"] in {"queued", "running"} for job in self._jobs.values()):
                raise RuntimeError("A Storybeat job is already running.")
            job_id = uuid.uuid4().hex[:12]
            self._jobs[job_id] = {
                "id": job_id,
                "action": action,
                "status": "queued",
                "current_step": None,
                "percent": 0,
                "steps": steps or planned_steps(action),
                "artifacts": artifacts or {},
                "logs": [],
                "error": None,
                "started_at": None,
                "finished_at": None,
            }

        thread = threading.Thread(target=self._run, args=(job_id, func), daemon=True)
        with self._lock:
            self._threads[job_id] = thread
        thread.start()
        return self.get(job_id)

    def set_step(self, job_id: str, step_id: str, status: str, detail: str | None = None) -> None:
        with self._lock:
            job = self._jobs[job_id]
            now = time.time()
            for step in job["steps"]:
                if step["id"] == step_id:
                    step["status"] = status
                    if detail is not None:
                        step["detail"] = detail
                    if status == "running" and step["started_at"] is None:
                        step["started_at"] = now
                    if status in {"done", "failed", "skipped"}:
                        step["finished_at"] = now
                    break
            if status == "running":
                job["current_step"] = step_id
            elif job.get("current_step") == step_id and status in {"done", "failed", "skipped"}:
                job["current_step"] = None
            job["percent"] = self._percent(job)

    def _percent(self, job: dict[str, Any]) -> int:
        steps = job.get("steps") or []
        if not steps:
            return 0
        finished = sum(1 for step in steps if step["status"] in {"done", "skipped"})
        if job["status"] == "done":
            return 100
        return int((finished / len(steps)) * 100)

    def _run(self, job_id: str, func: Callable[..., None]) -> None:
        def log(message: str) -> None:
            if message:
                with self._lock:
                    self._jobs[job_id]["logs"].append(message)

        def progress(step_id: str, status: str, detail: str | None = None) -> None:
            self.set_step(job_id, step_id, status, detail)

        with self._lock:
            self._jobs[job_id]["status"] = "running"
            self._jobs[job_id]["started_at"] = time.time()
        try:
            capture = _LogCapture(log)
            with contextlib.redirect_stdout(capture), contextlib.redirect_stderr(capture):
                if len(inspect.signature(func).parameters) >= 2:
                    func(log, progress)
                else:
                    func(log)
            progress("outputs", "done", "Outputs refreshed")
        except BaseException as exc:
            with self._lock:
                job = self._jobs[job_id]
                active = job.get("current_step")
            if active:
                progress(active, "failed", str(exc))
            with self._lock:
                self._jobs[job_id]["status"] = "failed"
                self._jobs[job_id]["error"] = str(exc)
                self._jobs[job_id]["finished_at"] = time.time()
                self._jobs[job_id]["percent"] = self._percent(self._jobs[job_id])
            log(str(exc))
            return

        with self._lock:
            self._jobs[job_id]["status"] = "done"
            self._jobs[job_id]["percent"] = 100
            self._jobs[job_id]["finished_at"] = time.time()

    def get(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            if job_id not in self._jobs:
                raise KeyError(job_id)
            job = dict(self._jobs[job_id])
            job["logs"] = list(job["logs"])
            job["steps"] = [dict(step) for step in job["steps"]]
            job["artifacts"] = dict(job["artifacts"])
            return job

    def latest(self) -> dict[str, Any] | None:
        with self._lock:
            if not self._jobs:
                return None
            latest_id = next(reversed(self._jobs))
            return self.get(latest_id)

    def wait(self, job_id: str, timeout: float | None = None) -> None:
        thread = self._threads[job_id]
        thread.join(timeout)


class BatchWorkflowRegistry:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.dir = self.root / "output" / ".storybeat_batch_runs"
        self._workflows: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    def _path(self, workflow_id: str) -> Path:
        return self.dir / f"{workflow_id}.json"

    def _save(self, workflow: dict[str, Any]) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self._path(workflow["id"]).write_text(json.dumps(workflow, indent=2), encoding="utf-8")

    def _load(self, workflow_id: str) -> dict[str, Any]:
        if workflow_id in self._workflows:
            return self._workflows[workflow_id]
        path = self._path(workflow_id)
        if not path.is_file():
            raise KeyError(workflow_id)
        workflow = json.loads(path.read_text(encoding="utf-8"))
        self._workflows[workflow_id] = workflow
        return workflow

    def create(self, plans: list[str]) -> dict[str, Any]:
        if not plans:
            raise ValueError("Select at least one plan.")
        normalized = []
        seen = set()
        for plan in plans:
            path = resolve_project_path(self.root, plan)
            if not _is_under(path, self.root / "input"):
                raise ValueError("Batch workflow plans must be saved under input.")
            if not path.is_file():
                raise ValueError(f"Plan not found: {plan}")
            rel = _relative_path(self.root, path)
            if rel not in seen:
                normalized.append(rel)
                seen.add(rel)

        workflow_id = time.strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:6]
        now = time.time()
        workflow = {
            "id": workflow_id,
            "run_id": workflow_id,
            "status": "idle",
            "selected_plans": normalized,
            "image_batch_job": None,
            "created_at": now,
            "updated_at": now,
            "plans": {
                plan: {
                    "output_root": _relative_path(self.root, output_root_for_plan(self.root, plan)),
                    "images": _batch_step("idle"),
                    "audio": _batch_step("idle"),
                    "timeline": _batch_step("idle"),
                    "video": _batch_step("idle"),
                }
                for plan in normalized
            },
            "logs": [],
        }
        with self._lock:
            self._workflows[workflow_id] = workflow
            self._save(workflow)
        return self.get(workflow_id)

    def get(self, workflow_id: str) -> dict[str, Any]:
        with self._lock:
            return json.loads(json.dumps(self._load(workflow_id)))

    def log(self, workflow_id: str, message: str) -> None:
        if not message:
            return
        with self._lock:
            workflow = self._load(workflow_id)
            workflow["logs"].append(message)
            workflow["updated_at"] = time.time()
            self._save(workflow)

    def set_plan_step(
        self,
        workflow_id: str,
        plan: str,
        step: str,
        status: str,
        *,
        detail: str | None = None,
        count: int | None = None,
    ) -> None:
        with self._lock:
            workflow = self._load(workflow_id)
            if plan not in workflow["plans"]:
                raise KeyError(plan)
            item = workflow["plans"][plan][step]
            item["status"] = status
            item["detail"] = detail
            if count is not None:
                item["count"] = count
            now = time.time()
            if status == "running" and item.get("started_at") is None:
                item["started_at"] = now
            if status in {"done", "failed", "skipped"}:
                item["finished_at"] = now
            workflow["updated_at"] = now
            self._save(workflow)

    def set_image_batch_job(self, workflow_id: str, job: dict[str, Any]) -> None:
        with self._lock:
            workflow = self._load(workflow_id)
            workflow["image_batch_job"] = job
            workflow["updated_at"] = time.time()
            self._save(workflow)

def _batch_step(status: str) -> dict[str, Any]:
    return {"status": status, "detail": None, "count": None, "started_at": None, "finished_at": None}

def _argv_for_action(root: Path, payload: dict[str, Any]) -> list[str]:
    action = payload.get("action")
    if action not in ALLOWED_ACTIONS:
        raise ValueError(f"Unsupported action: {action}")
    argv = [action]
    plan_value = payload.get("plan", "")
    paths = gui_paths_for_plan(root, plan_value or "plan")

    def add_path(flag: str, key: str) -> None:
        path = _optional_path(root, payload.get(key))
        if path is not None:
            argv.extend([flag, str(path)])

    if action == "render":
        argv.extend(["--timeline", str(paths["timeline"])])
        argv.extend(["--output", str(paths["video_output"])])
        argv.extend(["--segment-dir", str(paths["segment_dir"])])
        if payload.get("keep_temp"):
            argv.append("--keep-temp")
        return argv

    add_path("--plan", "plan")
    argv.extend(["--output-root", str(paths["output_root"])])
    if action in {"batch-images", "vertex-images"}:
        if payload.get("generate_thumbnail"):
            argv.append("--generate-thumbnail")
    if action == "vertex-images":
        if payload.get("beat_id"):
            argv.extend(["--beat-id", str(payload["beat_id"])])
        if payload.get("thumbnail_only"):
            argv.append("--thumbnail-only")
    if action == "batch-images":
        add_path("--beat-file", "beat_file")
        if payload.get("no_poll"):
            argv.append("--no-poll")
        if payload.get("extract_only"):
            argv.extend(["--extract-only", str(payload["extract_only"])])
    if action == "audio":
        pass
    if action == "timeline":
        pass
    if action == "run":
        argv.extend(["--video-output", str(paths["video_output"])])
        argv.extend(["--segment-dir", str(paths["segment_dir"])])
        if payload.get("generate_thumbnail"):
            argv.append("--generate-thumbnail")
        argv.extend(["--image-mode", payload.get("image_mode") or "batch"])
        if payload.get("no_retry_missing_images"):
            argv.append("--no-retry-missing-images")
    if action in {"vertex-images", "audio", "run"} and payload.get("overwrite"):
        argv.append("--overwrite")
    return argv


def _namespace_for_run(root: Path, payload: dict[str, Any]) -> argparse.Namespace:
    paths = gui_paths_for_plan(root, payload.get("plan", "plan"))
    return argparse.Namespace(
        plan=resolve_project_path(root, payload.get("plan", "")),
        output_root=paths["output_root"],
        images_dir=None,
        audio_dir=None,
        assets_manifest=None,
        timeline_output=None,
        video_output=paths["video_output"],
        segment_dir=paths["segment_dir"],
        generate_thumbnail=bool(payload.get("generate_thumbnail")),
        image_mode=payload.get("image_mode") or "batch",
        no_retry_missing_images=bool(payload.get("no_retry_missing_images")),
        missing_image_retry_attempts=int(payload.get("missing_image_retry_attempts") or 4),
        missing_image_retry_delay_seconds=int(payload.get("missing_image_retry_delay_seconds") or 60),
        overwrite=bool(payload.get("overwrite")),
    )


def _run_storybeat_action(root: Path, payload: dict[str, Any]) -> Callable[..., None]:
    argv = _argv_for_action(root, payload)
    action = payload.get("action")

    def runner(log: Callable[[str], None], progress: Callable[[str, str, str | None], None]) -> None:
        log("$ python -m storybeat " + " ".join(argv))
        if action == "run":
            from .cli import run_pipeline

            run_pipeline(_namespace_for_run(root, payload), progress=progress)
            return

        from .cli import main

        steps = planned_steps(action, payload)
        main_step = steps[0]["id"] if steps else "outputs"
        progress(main_step, "running", steps[0].get("detail") if steps else None)
        main(argv)
        progress(main_step, "done", "Step finished")

    return runner


def _run_batch_plan_queue(
    root: Path,
    registry: BatchWorkflowRegistry,
    workflow_id: str,
    step: str,
) -> Callable[..., None]:
    action = "render" if step == "video" else step

    def runner(log: Callable[[str], None], _progress: Callable[[str, str, str | None], None]) -> None:
        workflow = registry.get(workflow_id)
        for plan in workflow["selected_plans"]:
            registry.set_plan_step(workflow_id, plan, step, "running", detail="Queued step running")
            try:
                _run_storybeat_action(root, {"action": action, "plan": plan, "overwrite": True})(log, lambda *_args: None)
            except BaseException as exc:
                registry.set_plan_step(workflow_id, plan, step, "failed", detail=str(exc))
                log(f"{plan}: {step} failed: {exc}")
                continue
            registry.set_plan_step(workflow_id, plan, step, "done", detail="Step finished")
            log(f"{plan}: {step} done")

    return runner

def _run_batch_images_workflow(
    root: Path,
    registry: BatchWorkflowRegistry,
    workflow_id: str,
    *,
    generate_thumbnail: bool,
) -> Callable[..., None]:
    def runner(log: Callable[[str], None], _progress: Callable[[str, str, str | None], None]) -> None:
        from . import images as image_module
        from .cli import _normalized_reference_paths
        from .images import (
            build_jsonl_lines,
            download_and_extract_multi_plan,
            ensure_reference_uploaded,
            get_config,
            poll_job,
            prefix_batch_jsonl_keys,
            submit_batch_job,
            upload_file_to_gcs,
        )
        from .io import save_json
        from .manifest import load_assets_manifest
        from .plans import load_plan

        workflow = registry.get(workflow_id)
        load_dotenv()
        cfg = get_config()
        image_module._lazy_imports()
        image_module._aiplatform.init(project=cfg["project_id"], location=cfg["region"])
        bucket = image_module._storage.Client(project=cfg["project_id"]).bucket(cfg["bucket_name"])
        lines: list[str] = []
        plan_entries: dict[str, dict[str, Any]] = {}

        for plan_rel in workflow["selected_plans"]:
            plan_path = resolve_project_path(root, plan_rel)
            plan_id = Path(plan_rel).stem
            registry.set_plan_step(workflow_id, plan_rel, "images", "running", detail="Preparing batch rows")
            plan = load_plan(plan_path)
            reference_uris = [
                ensure_reference_uploaded(bucket, reference_path, cfg["reference_prefix"])
                for reference_path in _normalized_reference_paths(plan_path, plan["image_generation"])
            ]
            _beat_ids, plan_lines = build_jsonl_lines(plan, reference_uris, generate_thumbnail)
            lines.extend(prefix_batch_jsonl_keys(plan_id, plan_lines))
            output_root = output_root_for_plan(root, plan_rel)
            assets_manifest = output_root / "manifests" / "generated_assets.json"
            plan_entries[plan_id] = {
                "plan": plan,
                "output_dir": output_root / "images",
                "manifest": load_assets_manifest(assets_manifest),
                "assets_manifest": assets_manifest,
                "generate_thumbnail": generate_thumbnail,
                "plan_rel": plan_rel,
            }

        jsonl_filename = f"batch_workflow_{workflow_id}.jsonl"
        with tempfile.TemporaryDirectory(prefix="storybeat_batch_workflow_") as tmp_dir:
            local_jsonl = Path(tmp_dir) / jsonl_filename
            local_jsonl.write_text("\n".join(lines) + "\n", encoding="utf-8")
            jsonl_uri = upload_file_to_gcs(bucket, local_jsonl, f"{cfg['jsonl_prefix']}/{jsonl_filename}")
        log(f"Uploaded combined JSONL with {len(lines)} entries: {jsonl_uri}")
        job = submit_batch_job(cfg, jsonl_uri)
        registry.set_image_batch_job(
            workflow_id,
            {"resource_name": job.resource_name, "display_name": getattr(job, "display_name", ""), "jsonl_uri": jsonl_uri},
        )
        poll_job(job, cfg["poll_interval"], cfg["timeout_hours"])
        counts = download_and_extract_multi_plan(bucket, job, plan_entries)
        for plan_id, entry in plan_entries.items():
            save_json(entry["assets_manifest"], entry["manifest"])
            registry.set_plan_step(
                workflow_id,
                entry["plan_rel"],
                "images",
                "done",
                detail="Images extracted",
                count=counts.get(plan_id, 0),
            )

    return runner

HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Storybeat</title>
  <style>
    :root { color-scheme: light; --bg:#e7ebf0; --panel:#ffffff; --panel2:#f6f8fb; --panel3:#eef2f7; --ink:#151a23; --muted:#697386; --line:#d6dde8; --line2:#e8edf4; --accent:#1f5eff; --accent2:#1546bd; --ok:#0f7a45; --warn:#936314; --danger:#ba2b20; --run:#5b45d8; --log:#0b1220; --shadow:0 10px 28px rgba(30,41,59,.08); }
    * { box-sizing:border-box; }
    body { margin:0; font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; color:var(--ink); background:var(--bg); letter-spacing:0; }
    header { height:64px; display:grid; grid-template-columns:auto 1fr auto; gap:18px; align-items:center; padding:0 18px; background:#fbfcfe; border-bottom:1px solid var(--line); position:sticky; top:0; z-index:2; box-shadow:0 1px 0 rgba(255,255,255,.8) inset; }
    h1 { margin:0; font-size:20px; font-weight:800; letter-spacing:0; }
    h2 { margin:0; font-size:15px; font-weight:780; }
    label { display:block; font-size:12px; font-weight:760; color:#384457; margin:10px 0 6px; }
    input, select, textarea, button { font:inherit; letter-spacing:0; }
    input, select, textarea { width:100%; border:1px solid var(--line); border-radius:7px; padding:9px 11px; background:#fff; color:var(--ink); box-shadow:0 1px 0 rgba(15,23,42,.03) inset; }
    textarea { height:360px; min-height:160px; resize:vertical; font:12px/1.45 ui-monospace,SFMono-Regular,Menlo,monospace; }
    button { border:1px solid var(--line); border-radius:7px; padding:9px 11px; background:#fff; color:var(--ink); cursor:pointer; font-weight:720; min-height:38px; box-shadow:0 1px 0 rgba(15,23,42,.03); }
    button:hover { border-color:#aeb8c7; background:#f8fafc; transform:translateY(-1px); }
    button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, summary:focus-visible { outline:3px solid rgba(31,94,255,.24); outline-offset:2px; border-color:var(--accent); }
    button:disabled { cursor:not-allowed; opacity:.55; transform:none; }
    button.primary { background:var(--accent); border-color:var(--accent); color:#fff; }
    button.primary:hover { background:var(--accent2); border-color:var(--accent2); }
    button.ghost { background:transparent; box-shadow:none; }
    button.small { min-height:30px; padding:5px 8px; font-size:12px; }
    main { display:grid; grid-template-columns:minmax(440px,.92fr) minmax(400px,.86fr) minmax(460px,1.14fr); grid-auto-rows:minmax(0,auto); gap:14px; padding:14px; min-height:calc(100vh - 126px); }
    section, .plans { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:16px; min-width:0; box-shadow:var(--shadow); }
    .plans { grid-row:1; padding:16px; }
    .editor { grid-column:2; grid-row:2; }
    section.run { grid-column:2; grid-row:1; border-top:4px solid var(--accent); }
    .output { grid-column:3; grid-row:1; display:flex; flex-direction:column; min-height:0; overflow:hidden; }
    .bar { display:flex; align-items:center; gap:10px; min-width:0; color:var(--muted); font-size:12px; flex-wrap:wrap; }
    .pill { border:1px solid var(--line); border-radius:999px; padding:4px 10px; background:var(--panel2); max-width:34vw; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-weight:700; }
    .pill.running { color:#4b2fc4; border-color:#c9c0ff; background:#f2efff; }
    .pill.done { color:var(--ok); border-color:#b7dfc2; background:#edf8f0; }
    .pill.failed { color:var(--danger); border-color:#f0b9b4; background:#fff0ef; }
    .brand { display:flex; align-items:center; gap:10px; }
    .mark { width:28px; height:28px; border-radius:7px; background:#141923; color:#fff; display:grid; place-items:center; font-weight:850; }
    .command { display:grid; grid-template-columns:repeat(6, minmax(0,1fr)); gap:8px; padding:10px; border:1px solid var(--line); border-radius:8px; background:var(--panel2); margin:10px 0 12px; box-shadow:var(--shadow); }
    .command button { min-height:34px; padding:7px 8px; font-size:12px; }
    .summary { display:grid; grid-template-columns:repeat(4,1fr); gap:8px; margin:10px 0; }
    .tile { border:1px solid var(--line2); border-radius:8px; padding:8px 10px; background:#fff; min-width:0; }
    button.tile { text-align:left; box-shadow:none; min-height:0; }
    button.tile.active { border-color:var(--accent); background:#eef5ff; }
    .tile strong { display:block; font-size:16px; line-height:1.1; }
    .tile span { display:block; color:var(--muted); font-size:10px; font-weight:720; margin-top:3px; text-transform:uppercase; }
    .section-head { display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom:10px; }
    .row { display:flex; gap:8px; align-items:end; }
    .row > * { flex:1; }
    .fit { flex:0 0 auto; }
    .toolbar, .actions { display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-top:10px; }
    .actions { grid-template-columns:1fr 1fr 1fr; }
    .run-fields { display:grid; grid-template-columns:minmax(0,1fr) minmax(220px,.72fr); gap:8px; align-items:end; }
    .run-fields .wide { grid-column:auto; }
    .checks { display:grid; grid-template-columns:1fr; gap:6px; margin-top:8px; min-width:0; }
    .checks label { display:flex; gap:7px; align-items:center; min-height:34px; font-size:12px; font-weight:700; margin:0; padding:7px 9px; border:1px solid var(--line2); border-radius:8px; background:var(--panel2); min-width:0; white-space:nowrap; }
    .checks input { width:auto; flex:0 0 auto; }
    .status { margin-top:10px; min-height:20px; color:var(--muted); overflow-wrap:anywhere; font-weight:650; }
    .status.ok { color:var(--ok); }
    .status.err { color:var(--danger); white-space:pre-wrap; }
    .meter { height:10px; background:#edf1f6; border-radius:99px; overflow:hidden; margin:12px 0 10px; border:1px solid #e4e9f1; }
    .meter > div { height:100%; width:0; background:var(--accent); transition:width .2s ease; }
    .steps { display:grid; grid-template-columns:1fr; gap:7px; margin-top:10px; max-height:260px; overflow-y:auto; overflow-x:hidden; padding-right:2px; }
    .step { display:grid; grid-template-columns:18px 1fr auto; gap:8px; align-items:center; padding:8px 9px; border:1px solid var(--line2); border-radius:8px; background:#fff; position:relative; min-height:54px; }
    .step.outputs { grid-column:1 / -1; }
    .dot { width:14px; height:14px; border-radius:50%; border:2px solid #b8c2d1; background:#fff; }
    .step.running { border-color:#c9c0ff; background:#f7f5ff; }
    .step.running .dot { border-color:var(--run); border-top-color:transparent; animation:spin .8s linear infinite; }
    .step.done .dot { border-color:var(--ok); background:var(--ok); }
    .step.failed { border-color:#f0b9b4; background:#fff6f5; }
    .step.failed .dot { border-color:var(--danger); background:var(--danger); }
    .step.skipped .dot { border-color:#c3cad5; background:#edf1f6; }
    .step-title { font-weight:740; font-size:13px; }
    .step-detail { color:var(--muted); font-size:11px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .badge { font-size:10px; font-weight:800; text-transform:uppercase; color:#475467; border:1px solid var(--line); border-radius:999px; padding:2px 6px; background:#fff; }
    details { margin-top:12px; }
    summary { cursor:pointer; font-weight:720; color:#344054; }
    pre { margin:8px 0 0; overflow:auto; background:var(--log); color:#dbeafe; border-radius:8px; padding:12px; white-space:pre-wrap; font:12px/1.45 ui-monospace,SFMono-Regular,Menlo,monospace; }
    #logs { height:18vh; }
    #batchLogs { height:120px; max-height:120px; overflow:auto; }
    .muted { color:var(--muted); font-size:12px; }
    .output-head { display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:10px; }
    .output-picker { min-width:260px; max-width:440px; }
    .field-note { margin-top:6px; color:var(--muted); font-size:12px; overflow-wrap:anywhere; }
    .confirm-backdrop { position:fixed; inset:0; display:grid; place-items:center; padding:18px; background:rgba(15,23,42,.38); z-index:10; }
    .confirm-backdrop[hidden] { display:none; }
    .confirm-dialog { width:min(420px,100%); border:1px solid var(--line); border-radius:8px; background:#fff; box-shadow:0 18px 50px rgba(15,23,42,.22); padding:18px; }
    .confirm-dialog h2 { font-size:16px; margin-bottom:8px; }
    .confirm-dialog p { margin:0; color:var(--muted); font-weight:400; overflow-wrap:anywhere; }
    .confirm-dialog p strong { color:var(--ink); font-weight:760; }
    .confirm-actions { display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-top:16px; }
    .confirm-dialog .modal-field { margin-top:12px; }
    .confirm-dialog .modal-note { margin-top:8px; min-height:18px; color:var(--muted); font-size:12px; overflow-wrap:anywhere; }
    .confirm-dialog.wide { width:min(860px,100%); }
    .modal-grid { display:grid; grid-template-columns:minmax(260px,.75fr) minmax(320px,1fr); gap:12px; align-items:start; }
    .modal-editor { height:280px; min-height:220px; }
    .batch-dialog { width:min(1040px,100%); max-height:88vh; overflow:hidden; display:flex; flex-direction:column; }
    .batch-actions { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:8px; margin:12px 0; }
    .batch-list { height:min(52vh,460px); max-height:460px; border:1px solid var(--line); border-radius:8px; overflow:auto; background:#fff; }
    .batch-row { display:grid; grid-template-columns:32px minmax(180px,1fr) repeat(4,92px) 96px; gap:8px; align-items:center; padding:8px 10px; border-bottom:1px solid var(--line2); }
    .batch-row:last-child { border-bottom:0; }
    .batch-row input { width:auto; }
    .batch-plan { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-weight:740; }
    .batch-status { font-size:11px; font-weight:800; text-transform:uppercase; border:1px solid var(--line); border-radius:999px; padding:2px 6px; text-align:center; background:var(--panel2); }
    .batch-status.done { color:var(--ok); border-color:#b7dfc2; background:#edf8f0; }
    .batch-status.running { color:#4b2fc4; border-color:#c9c0ff; background:#f2efff; }
    .batch-status.failed { color:var(--danger); border-color:#f0b9b4; background:#fff0ef; }
    .output-body { display:grid; grid-template-columns:minmax(180px,.82fr) minmax(220px,1fr); gap:10px; min-height:0; flex:1; }
    .output-pane { display:flex; flex-direction:column; min-height:0; }
    .file-list { height:500px; max-height:500px; overflow:auto; border:1px solid var(--line); border-radius:8px; background:#fff; flex:0 0 auto; }
    .file-row { display:grid; grid-template-columns:64px 1fr auto; gap:8px; align-items:center; padding:8px 10px; border-bottom:1px solid var(--line2); cursor:pointer; }
    .file-row:hover, .file-row.selected { background:#eef5ff; }
    .file-kind { color:var(--muted); font-size:11px; text-transform:uppercase; }
    .file-name { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .file-size { color:var(--muted); font-size:12px; }
    .preview { height:500px; max-height:500px; min-height:0; display:flex; align-items:center; justify-content:center; border:1px solid var(--line); border-radius:8px; background:#f8fafc; overflow:auto; padding:10px; flex:0 0 auto; }
    .preview img, .preview video { max-width:100%; max-height:100%; border-radius:6px; background:#000; }
    .preview pre { width:100%; height:100%; background:#fff; color:#17202a; border:0; padding:0; }
    .meta { margin-top:8px; padding:9px 10px; border:1px solid var(--line2); border-radius:8px; background:var(--panel2); color:#475467; font-size:12px; overflow-wrap:anywhere; }
    .empty { height:100%; display:grid; place-items:center; text-align:center; color:var(--muted); padding:22px; }
    .empty strong { display:block; color:#313947; font-size:16px; margin-bottom:6px; }
    .empty-actions { display:flex; gap:8px; justify-content:center; margin-top:12px; }
    .split { display:grid; grid-template-columns:1fr 1fr; gap:8px; }
    .editor-actions { grid-template-columns:1fr; position:sticky; bottom:0; background:linear-gradient(to top, #fff 76%, rgba(255,255,255,0)); padding-top:12px; }
    @keyframes spin { to { transform:rotate(360deg); } }
    @media (max-width: 1240px) { main { grid-template-columns:minmax(420px,1fr) minmax(420px,1fr); } .plans { grid-row:auto; } .editor, section.run { grid-column:auto; grid-row:auto; } .output { grid-column:1 / -1; grid-row:auto; } }
    @media (max-width: 840px) { header { height:auto; grid-template-columns:1fr; padding:12px; } main { grid-template-columns:minmax(0,1fr); padding:10px; } .plans, .editor, section.run, .output { grid-column:auto; grid-row:auto; } textarea, #logs, .file-list, .preview { height:34vh; min-height:230px; } .output-body { grid-template-columns:minmax(0,1fr); } .row, .toolbar, .actions, .run-fields, .command, .summary, .batch-actions { display:grid; grid-template-columns:minmax(0,1fr); } .batch-row { grid-template-columns:28px minmax(160px,1fr); } .batch-row .batch-status, .batch-row button { grid-column:2; } .command { margin:10px; } .pill { max-width:90vw; } }
  </style>
</head>
<body>
  <header>
    <div class="brand"><span class="mark">S</span><h1>Storybeat</h1></div>
    <div class="bar"><span id="activePlan" class="pill">input/splan_0.json</span><span id="outputRootTop" class="pill">output/plan_s100005</span></div>
    <div class="bar"><span id="jobTop" class="pill">Idle</span></div>
  </header>
  <main>
    <section class="plans">
      <div class="section-head"><h2>Plans</h2><span id="planState" class="pill">Not validated</span></div>
      <div class="row">
        <div><label>Existing input plans</label><select id="plan"><option value="input/splan_0.json">input/splan_0.json</option></select></div>
        <div class="fit"><button id="load">Open</button></div>
      </div>
      <div class="toolbar">
        <button id="newPlan">New / Import Plan</button>
        <button id="validate">Validate</button>
      </div>
      <div id="importNote" class="field-note">Open reads existing plans from input. New plans are auto-saved as splan_{number}.</div>
      <div class="summary">
        <div class="tile"><strong id="statFormat">-</strong><span>Format</span></div>
        <div class="tile"><strong id="statBeats">-</strong><span>Beats</span></div>
        <div class="tile"><strong id="statSegments">-</strong><span>Audio</span></div>
        <div class="tile"><strong id="statFps">-</strong><span>FPS</span></div>
      </div>
      <textarea id="editor" spellcheck="false"></textarea>
      <div class="toolbar editor-actions">
        <button id="save" class="primary">Update Existing Plan</button>
      </div>
    </section>
    <section class="run">
      <div class="section-head"><h2>Run Monitor</h2><span id="runMode" class="pill">Ready</span></div>
      <div class="command">
        <button data-action="images">Generate Images</button>
        <button data-action="audio">Generate Audio</button>
        <button data-action="timeline">Build Timeline</button>
        <button data-action="render">Render Video</button>
        <button data-action="run" class="primary">Full Run</button>
        <button id="batchWorkflow">Batch Workflow</button>
      </div>
      <div class="run-fields">
        <div class="wide"><label>Image mode</label><select id="image_mode"><option value="batch">Batch images</option><option value="vertex">Live Vertex images</option></select></div>
        <div class="checks wide">
          <label><input id="thumbnail" type="checkbox"> Thumbnail</label>
          <label><input id="overwrite" type="checkbox"> Overwrite</label>
        </div>
      </div>
      <div class="meter"><div id="meter"></div></div>
      <div id="job" class="status" aria-live="polite">No job yet.</div>
      <div id="steps" class="steps"></div>
      <details>
        <summary>Logs</summary>
        <pre id="logs"></pre>
      </details>
    </section>
    <section class="output">
      <div class="output-head">
        <h2>Output Browser</h2>
        <select id="outputPlan" class="output-picker" aria-label="Plans with outputs"></select>
      </div>
      <div id="outputRoot" class="muted"></div>
      <div class="split">
        <button id="refreshOutputs">Refresh Outputs</button>
        <button id="revealOutput">Reveal in Finder</button>
      </div>
      <div class="summary">
        <button type="button" class="tile output-filter" data-kind="audio"><strong id="outAudio">0</strong><span>Audio</span></button>
        <button type="button" class="tile output-filter" data-kind="video"><strong id="outVideos">0</strong><span>Video</span></button>
        <button type="button" class="tile output-filter" data-kind="text"><strong id="outText">0</strong><span>Text</span></button>
        <button type="button" class="tile output-filter" data-kind="image"><strong id="outImages">0</strong><span>Image</span></button>
      </div>
      <div class="output-body">
        <div class="output-pane">
          <label>Files</label>
          <div id="fileList" class="file-list"></div>
        </div>
        <div class="output-pane">
          <label>Preview</label>
          <div id="preview" class="preview"><span class="muted">Select an output file.</span></div>
        </div>
      </div>
    </section>
  </main>
  <div id="confirmBackdrop" class="confirm-backdrop" hidden>
    <div class="confirm-dialog" role="dialog" aria-modal="true" aria-labelledby="confirmTitle">
      <h2 id="confirmTitle"></h2>
      <p id="confirmMessage"></p>
      <div class="confirm-actions">
        <button id="confirmCancel">Cancel</button>
        <button id="confirmOk" class="primary">Continue</button>
      </div>
    </div>
  </div>
  <div id="newPlanBackdrop" class="confirm-backdrop" hidden>
    <div class="confirm-dialog wide" role="dialog" aria-modal="true" aria-labelledby="newPlanTitle">
      <h2 id="newPlanTitle">New Plan</h2>
      <p>Import JSON or save the editor as the next input/splan_{number}.json file.</p>
      <div class="modal-grid">
        <div class="modal-field">
          <label for="newPlanFile">Import JSON</label>
          <input id="newPlanFile" type="file" accept="application/json,.json">
          <div id="newPlanNote" class="modal-note">Next plan name is assigned automatically.</div>
        </div>
        <div class="modal-field">
          <label for="newPlanEditor">Editor</label>
          <textarea id="newPlanEditor" class="modal-editor" spellcheck="false"></textarea>
        </div>
      </div>
      <div class="confirm-actions">
        <button id="newPlanCancel">Cancel</button>
        <button id="newPlanSave" class="primary" disabled>Save New Plan</button>
      </div>
    </div>
  </div>
  <div id="batchBackdrop" class="confirm-backdrop" hidden>
    <div class="confirm-dialog batch-dialog" role="dialog" aria-modal="true" aria-labelledby="batchTitle">
      <div class="section-head">
        <h2 id="batchTitle">Batch Workflow</h2>
        <button id="batchClose" class="small">Close</button>
      </div>
      <div class="batch-actions">
        <button id="batchRefresh">Refresh Plans</button>
        <button id="batchImages" class="primary">Generate Batch Images</button>
        <button id="batchAudio">Generate Audio Queue</button>
        <button id="batchTimeline">Build Timeline Queue</button>
        <button id="batchVideo">Render Video Queue</button>
      </div>
      <div id="batchList" class="batch-list"></div>
      <div class="field-note" id="batchNote">Select saved input plans, then run each stage.</div>
      <details>
        <summary>Batch logs</summary>
        <pre id="batchLogs"></pre>
      </details>
    </div>
  </div>
  <script>
    const $ = id => document.getElementById(id);
    let currentJob = null, poll = null, selectedFile = null, activeOutputKind = null;
    let allOutputFiles = [];
    let planIsValid = false;
    let validationTimer = null;
    let newPlanCheckTimer = null;
    let batchWorkflowId = null, batchJobId = null, batchPoll = null;
    let batchPlans = [];
    let runBusy = false;
    let confirmResolve = null;
    const outputKinds = ['audio', 'video', 'text', 'image'];
    const idleSteps = [
      {id:'validate', label:'Validate plan', status:'queued', detail:'Load or edit a plan'},
      {id:'images', label:'Generate images', status:'queued', detail:'Batch or live Vertex'},
      {id:'retry_images', label:'Retry missing images', status:'queued', detail:'Batch fallback safety'},
      {id:'audio', label:'Generate audio', status:'queued', detail:'Narration assets'},
      {id:'timeline', label:'Build timeline', status:'queued', detail:'Frame-accurate manifest'},
      {id:'render', label:'Render video', status:'queued', detail:'Optional MP4'},
      {id:'outputs', label:'Refresh outputs', status:'queued', detail:'Update browser'}
    ];
    function msg(text, cls='') { $('planState').title = text || ''; $('planState').dataset.message = text || ''; if (text) $('importNote').textContent = text; }
    function outMsg(text, cls='') { $('outputRoot').title = text || ''; $('outputRoot').dataset.message = text || ''; }
    function escapeHTML(value) {
      return String(value).replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
    }
    function askConfirm(title, message, okLabel='Continue', html=false) {
      $('confirmTitle').textContent = title;
      if (html) $('confirmMessage').innerHTML = message;
      else $('confirmMessage').textContent = message;
      $('confirmOk').textContent = okLabel;
      $('confirmBackdrop').hidden = false;
      $('confirmOk').focus();
      return new Promise(resolve => { confirmResolve = resolve; });
    }
    function closeConfirm(ok) {
      $('confirmBackdrop').hidden = true;
      if (confirmResolve) confirmResolve(ok);
      confirmResolve = null;
    }
    function clearOverwritePrompt() {}
    function clearRunOverwritePrompt() {}
    async function confirmPlanOverwrite(data) {
      $('planState').textContent = 'Overwrite?';
      $('planState').className = 'pill running';
      return askConfirm('Overwrite plan?', 'Plan already exists: <strong>' + escapeHTML(data.path) + '</strong>', 'Overwrite', true);
    }
    async function confirmRun(action, outputRoot='') {
      const actionLabel = ({images:'Generate Images', audio:'Generate Audio', timeline:'Build Timeline', render:'Render Video', run:'Full Run'})[action] || action;
      if (outputRoot) {
        $('runMode').textContent = 'Overwrite?';
        $('runMode').className = 'pill running';
        return askConfirm('Output exists', 'Output already exists at <strong>' + escapeHTML(outputRoot) + '</strong>. Run <strong>' + escapeHTML(actionLabel) + '</strong> with overwrite?', 'Run with Overwrite', true);
      }
      return askConfirm('Run pipeline job?', 'Start <strong>' + escapeHTML(actionLabel) + '</strong> for <strong>' + escapeHTML($('plan').value) + '</strong>?', 'Run', true);
    }
    function updateRunActionState() {
      document.querySelectorAll('[data-action]').forEach(button => button.disabled = runBusy || !planIsValid);
    }
    function setPlanValidity(ok) {
      planIsValid = ok;
      updateRunActionState();
    }
    function defaultsForPlan(planPath) {
      const file = planPath.split('/').pop() || 'plan';
      const name = file.replace(/\.[^.]+$/, '') || 'plan';
      return { video_output:`output/${name}/final_video.mp4`, timeline_path:`output/${name}/manifests/resolved_timeline.json`, segment_dir:`output/${name}/segments`, root:`output/${name}` };
    }
    function textEl(tag, className, text) {
      const el = document.createElement(tag);
      if (className) el.className = className;
      el.textContent = text || '';
      return el;
    }
    function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); }
    function syncDefaults() {
      const defaults = defaultsForPlan($('plan').value);
      $('activePlan').textContent = $('plan').value;
      $('outputRootTop').textContent = defaults.root;
    }
    function updatePlanStats() {
      try {
        const plan = JSON.parse($('editor').value || '{}');
        $('statFormat').textContent = (plan.video && plan.video.video_format || '-').replace('youtube_', '');
        $('statBeats').textContent = (plan.visual_beats || []).length;
        $('statSegments').textContent = (plan.narration_segments || []).length;
        $('statFps').textContent = plan.video && plan.video.fps || '-';
      } catch (_e) {
        $('statFormat').textContent = '-';
        $('statBeats').textContent = '-';
        $('statSegments').textContent = '-';
        $('statFps').textContent = '-';
      }
    }
    function renderSteps(steps) {
      clear($('steps'));
      for (const step of steps || []) {
        const el = document.createElement('div');
        el.className = 'step ' + step.status + ' ' + step.id;
        el.appendChild(textEl('span', 'dot', ''));
        const body = document.createElement('div');
        body.appendChild(textEl('div', 'step-title', step.label));
        body.appendChild(textEl('div', 'step-detail', step.detail || ''));
        el.appendChild(body);
        el.appendChild(textEl('span', 'badge', step.status));
        $('steps').appendChild(el);
      }
    }
    async function validatePlanContent(content) {
      const result = await api('/api/validate', {method:'POST', body:JSON.stringify({path:$('plan').value, content})});
      $('planState').textContent = result.ok ? 'Valid' : 'Invalid';
      $('planState').className = 'pill ' + (result.ok ? 'done' : 'failed');
      msg(result.ok ? 'Plan is valid.' : result.error, result.ok ? 'ok' : 'err');
      setPlanValidity(result.ok);
      return result.ok;
    }
    async function loadPlanIntoEditor(path, sourceLabel) {
      const data = await api('/api/load?path=' + encodeURIComponent(path));
      if (data.missing) {
        $('editor').value = '';
        updatePlanStats();
        setPlanValidity(false);
        $('planState').textContent = 'Plan not found';
        $('planState').className = 'pill running';
        msg('Plan not found. Blank editor opened for ' + data.path + '. Save to create it.', 'ok');
        return data;
      }
      if (!(await validatePlanContent(data.content))) return null;
      $('editor').value = data.content;
      updatePlanStats();
      $('planState').textContent = sourceLabel;
      $('planState').className = 'pill done';
      return data;
    }
    async function importSelectedPlanFile() {
      const file = $('newPlanFile').files[0];
      if (!file) return;
      try {
        const content = await file.text();
        $('newPlanEditor').value = content;
        await checkNewPlanContent('Imported ' + file.name + '. ');
        $('newPlanFile').value = '';
      } catch (e) { msg(e.message, 'err'); }
    }
    async function checkNewPlanContent(prefix='') {
      const content = $('newPlanEditor').value;
      $('newPlanSave').disabled = true;
      if (!content.trim()) { $('newPlanNote').textContent = 'Choose a JSON file or paste plan JSON.'; return false; }
      try {
        const result = await api('/api/plans/check-new', {method:'POST', body:JSON.stringify({content})});
        $('newPlanSave').disabled = !result.ok;
        $('newPlanNote').textContent = result.ok ? prefix + 'Ready to save as ' + result.path + '.' : result.error;
        return result.ok;
      } catch (e) {
        $('newPlanNote').textContent = e.message;
        $('newPlanSave').disabled = true;
        return false;
      }
    }
    function scheduleNewPlanCheck() {
      clearTimeout(newPlanCheckTimer);
      newPlanCheckTimer = setTimeout(() => checkNewPlanContent(), 300);
    }
    function setActionsDisabled(disabled) {
      runBusy = disabled;
      updateRunActionState();
    }
    function schedulePlanValidation() {
      clearTimeout(validationTimer);
      validationTimer = setTimeout(async () => {
        try { await validatePlanContent($('editor').value); }
        catch (_e) { setPlanValidity(false); }
      }, 350);
    }
    $('confirmOk').onclick = () => closeConfirm(true);
    $('confirmCancel').onclick = () => closeConfirm(false);
    $('confirmBackdrop').onclick = event => { if (event.target === $('confirmBackdrop')) closeConfirm(false); };
    $('newPlanCancel').onclick = () => closeNewPlanModal();
    $('batchWorkflow').onclick = () => openBatchModal();
    $('batchClose').onclick = () => closeBatchModal();
    $('batchRefresh').onclick = () => refreshBatchPlans().catch(e => { $('batchNote').textContent = e.message; });
    $('batchImages').onclick = () => runBatchStep('images').catch(e => { $('batchNote').textContent = e.message; });
    $('batchAudio').onclick = () => runBatchStep('audio').catch(e => { $('batchNote').textContent = e.message; });
    $('batchTimeline').onclick = () => runBatchStep('timeline').catch(e => { $('batchNote').textContent = e.message; });
    $('batchVideo').onclick = () => runBatchStep('video').catch(e => { $('batchNote').textContent = e.message; });
    $('newPlanBackdrop').onclick = event => { if (event.target === $('newPlanBackdrop')) closeNewPlanModal(); };
    $('batchBackdrop').onclick = event => { if (event.target === $('batchBackdrop')) closeBatchModal(); };
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && !$('confirmBackdrop').hidden) closeConfirm(false);
      if (event.key === 'Escape' && !$('newPlanBackdrop').hidden) closeNewPlanModal();
      if (event.key === 'Escape' && !$('batchBackdrop').hidden) closeBatchModal();
    });
    $('plan').addEventListener('change', () => { clearRunOverwritePrompt(); clearTimeout(validationTimer); setPlanValidity(false); syncDefaults(); $('planState').textContent = 'Plan selected'; $('planState').className = 'pill running'; msg('Open the selected input plan before running.', 'ok'); });
    $('newPlan').onclick = () => openNewPlanModal();
    $('newPlanFile').onchange = importSelectedPlanFile;
    $('newPlanEditor').addEventListener('input', scheduleNewPlanCheck);
    $('editor').addEventListener('input', () => { clearOverwritePrompt(); clearRunOverwritePrompt(); setPlanValidity(false); updatePlanStats(); $('planState').textContent = 'Edited'; $('planState').className = 'pill running'; schedulePlanValidation(); });
    async function api(path, options={}) {
      const res = await fetch(path, {headers:{'content-type':'application/json'}, ...options});
      const type = res.headers.get('content-type') || '';
      const data = type.includes('application/json') ? await res.json() : await res.text();
      if (!res.ok) throw new Error(data.error || data.detail || res.statusText);
      return data;
    }
    function selectedBatchPlans() {
      return [...document.querySelectorAll('[data-batch-plan]:checked')].map(item => item.value);
    }
    function batchStatus(value) {
      return '<span class="batch-status ' + escapeHTML(value || 'idle') + '">' + escapeHTML(value || 'idle') + '</span>';
    }
    function renderBatchRows(workflow=null) {
      clear($('batchList'));
      const plans = workflow ? workflow.selected_plans.map(path => ({path})) : batchPlans;
      if (!plans.length) {
        $('batchList').innerHTML = '<div class="empty"><div><strong>No saved plans</strong><div>Create or import plans first.</div></div></div>';
        return;
      }
      for (const file of plans) {
        const path = file.path;
        const row = document.createElement('div');
        row.className = 'batch-row';
        const checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.value = path;
        checkbox.dataset.batchPlan = '1';
        checkbox.checked = !!workflow;
        checkbox.disabled = !!workflow;
        row.appendChild(checkbox);
        row.appendChild(textEl('div', 'batch-plan', path));
        const status = workflow && workflow.plans[path] ? workflow.plans[path] : null;
        row.insertAdjacentHTML('beforeend', batchStatus(status && status.images.status));
        row.insertAdjacentHTML('beforeend', batchStatus(status && status.audio.status));
        row.insertAdjacentHTML('beforeend', batchStatus(status && status.timeline.status));
        row.insertAdjacentHTML('beforeend', batchStatus(status && status.video.status));
        const open = document.createElement('button');
        open.className = 'small primary';
        open.textContent = 'Outputs';
        open.onclick = () => { $('outputPlan').value = path; refreshOutputs(path); closeBatchModal(); };
        row.appendChild(open);
        $('batchList').appendChild(row);
      }
    }
    async function refreshBatchPlans() {
      const data = await api('/api/batch-workflows/plans');
      batchPlans = data.files || [];
      batchWorkflowId = null;
      batchJobId = null;
      $('batchNote').textContent = 'Select saved input plans, then run each stage.';
      $('batchLogs').textContent = '';
      renderBatchRows();
    }
    async function ensureBatchWorkflow() {
      if (batchWorkflowId) return batchWorkflowId;
      const plans = selectedBatchPlans();
      if (!plans.length) throw new Error('Select at least one plan.');
      const workflow = await api('/api/batch-workflows', {method:'POST', body:JSON.stringify({plans})});
      batchWorkflowId = workflow.id;
      renderBatchRows(workflow);
      return batchWorkflowId;
    }
    async function refreshBatchWorkflow() {
      if (!batchWorkflowId) return;
      const workflow = await api('/api/batch-workflows/' + batchWorkflowId);
      renderBatchRows(workflow);
      $('batchLogs').textContent = (workflow.logs || []).join('\n');
      $('batchLogs').scrollTop = $('batchLogs').scrollHeight;
    }
    async function runBatchStep(step) {
      const id = await ensureBatchWorkflow();
      const path = step === 'images' ? '/api/batch-workflows/' + id + '/images' : '/api/batch-workflows/' + id + '/' + step;
      const body = step === 'images' ? JSON.stringify({generate_thumbnail:$('thumbnail').checked}) : '{}';
      const job = await api(path, {method:'POST', body});
      batchJobId = job.id;
      $('batchNote').textContent = 'Running ' + step + '.';
      clearInterval(batchPoll);
      batchPoll = setInterval(tickBatch, 1000);
      await refreshBatchWorkflow();
    }
    async function tickBatch() {
      if (!batchJobId) return;
      const job = await api('/api/jobs/' + batchJobId);
      await refreshBatchWorkflow();
      $('batchLogs').textContent = (job.logs || []).join('\n');
      $('batchLogs').scrollTop = $('batchLogs').scrollHeight;
      if (['done','failed'].includes(job.status)) {
        clearInterval(batchPoll);
        $('batchNote').textContent = 'Batch workflow job ' + job.status + '.';
        refreshOutputPlans();
      }
    }
    function openBatchModal() {
      $('batchBackdrop').hidden = false;
      refreshBatchPlans().catch(e => { $('batchNote').textContent = e.message; });
    }
    function closeBatchModal() {
      $('batchBackdrop').hidden = true;
    }
    $('load').onclick = async () => {
      try { const data = await loadPlanIntoEditor($('plan').value, 'Loaded'); if (data) { if (!data.missing) msg('Loaded ' + data.path, 'ok'); refreshOutputPlans(); } }
      catch (e) { msg(e.message, 'err'); }
    };
    $('validate').onclick = async () => {
      try { await validatePlanContent($('editor').value); }
      catch (e) { setPlanValidity(false); $('planState').textContent = 'Invalid'; $('planState').className = 'pill failed'; msg(e.message, 'err'); }
    };
    function openNewPlanModal() {
      $('newPlanNote').textContent = 'Next plan name is assigned automatically.';
      $('newPlanFile').value = '';
      $('newPlanEditor').value = $('editor').value;
      $('newPlanSave').disabled = true;
      $('newPlanBackdrop').hidden = false;
      checkNewPlanContent();
      $('newPlanFile').focus();
    }
    function closeNewPlanModal() {
      $('newPlanBackdrop').hidden = true;
    }
    async function saveNewPlan() {
      const content = $('newPlanEditor').value;
      if (!(await checkNewPlanContent())) return;
      const data = await api('/api/plans/new', {method:'POST', body:JSON.stringify({content})});
      closeNewPlanModal();
      clearOverwritePrompt();
      await refreshPlans(data.path);
      $('plan').value = data.path;
      $('editor').value = content;
      updatePlanStats();
      syncDefaults();
      $('planState').textContent = 'Saved'; $('planState').className = 'pill done'; msg('Saved ' + data.path, 'ok'); refreshOutputPlans();
    }
    $('newPlanSave').onclick = async () => {
      try { await saveNewPlan(); }
      catch (e) { $('newPlanNote').textContent = e.message; }
    };
    async function updateExistingPlan() {
      const confirmed = await askConfirm(
        'Update existing plan?',
        'This will overwrite <strong>' + escapeHTML($('plan').value) + '</strong>. Plans are crucial, so confirm before replacing it.',
        'Update Plan',
        true
      );
      if (!confirmed) { $('planState').textContent = 'Not saved'; $('planState').className = 'pill running'; msg('Update stopped. Existing plan was not overwritten.', 'ok'); return; }
      const data = await api('/api/save', {method:'POST', body:JSON.stringify({path:$('plan').value, content:$('editor').value, overwrite:true})});
      clearOverwritePrompt();
      $('planState').textContent = 'Saved'; $('planState').className = 'pill done'; msg('Updated ' + data.path, 'ok'); refreshOutputPlans();
    }
    $('save').onclick = async () => {
      try {
        await updateExistingPlan();
      }
      catch (e) { msg(e.message, 'err'); }
    };
    function payload(action, forceOverwrite=false) {
      return {action, plan:$('plan').value, image_mode:$('image_mode').value, generate_thumbnail:$('thumbnail').checked, overwrite:forceOverwrite || $('overwrite').checked};
    }
    function resolveAction(action) {
      if (action !== 'images') return action;
      return $('image_mode').value === 'vertex' ? 'vertex-images' : 'batch-images';
    }
    async function startRunAction(action, forceOverwrite=false) {
      action = resolveAction(action);
      clearRunOverwritePrompt();
      const data = await api('/api/jobs', {method:'POST', body:JSON.stringify(payload(action, forceOverwrite))});
      currentJob = data.id; $('logs').textContent = ''; setActionsDisabled(true); renderJob(data); clearInterval(poll); poll = setInterval(tick, 1000);
    }
    async function checkRunOutput(action) {
      const data = await api('/api/output?plan=' + encodeURIComponent($('plan').value));
      if (data.files && data.files.length && !$('overwrite').checked) {
        return {ok: await confirmRun(action, data.root), overwrite: true};
      }
      return {ok: await confirmRun(action), overwrite: false};
    }
    document.querySelectorAll('[data-action]').forEach(button => button.onclick = async () => {
      try {
        const action = button.dataset.action;
        if (!planIsValid && !(await validatePlanContent($('editor').value))) {
          $('job').textContent = 'Plan is invalid. Fix validation errors before running.';
          $('jobTop').textContent = 'Invalid plan';
          $('jobTop').className = 'pill failed';
          return;
        }
        const decision = await checkRunOutput(action);
        if (!decision.ok) { $('job').textContent = 'Run stopped.'; return; }
        await startRunAction(action, decision.overwrite);
      } catch (e) { $('job').textContent = e.message; $('jobTop').textContent = e.message; $('jobTop').className = 'pill failed'; }
    });
    function renderJob(data) {
      const label = data.action + ': ' + data.status + (data.error ? ' - ' + data.error : '');
      $('job').textContent = label;
      $('jobTop').textContent = label;
      $('jobTop').className = 'pill ' + data.status;
      $('meter').style.width = (data.percent || 0) + '%';
      $('logs').textContent = (data.logs || []).join('\n');
      $('logs').scrollTop = $('logs').scrollHeight;
      $('runMode').textContent = data.status === 'running' ? 'Running' : data.status;
      $('runMode').className = 'pill ' + data.status;
      setActionsDisabled(['queued','running'].includes(data.status));
      renderSteps(data.steps || []);
    }
    async function tick() {
      if (!currentJob) return;
      const data = await api('/api/jobs/' + currentJob);
      renderJob(data);
      if (['done','failed'].includes(data.status)) { clearInterval(poll); setActionsDisabled(false); refreshOutputPlans(); }
    }
    function fileSize(size) {
      if (size === null || size === undefined) return '';
      if (size < 1024) return size + ' B';
      if (size < 1048576) return Math.round(size / 1024) + ' KB';
      return (size / 1048576).toFixed(1) + ' MB';
    }
    function renderOutputFilters(counts) {
      $('outAudio').textContent = counts.audio;
      $('outImages').textContent = counts.image;
      $('outVideos').textContent = counts.video;
      $('outText').textContent = counts.text;
      document.querySelectorAll('.output-filter').forEach(button => {
        button.classList.toggle('active', button.dataset.kind === activeOutputKind);
      });
    }
    function renderFileList(files) {
      clear($('fileList'));
      for (const file of files) {
        const row = document.createElement('div');
        row.className = 'file-row';
        row.appendChild(textEl('span', 'file-kind', file.kind));
        const name = textEl('span', 'file-name', file.name);
        name.title = file.path;
        row.appendChild(name);
        row.appendChild(textEl('span', 'file-size', fileSize(file.size)));
        row.onclick = () => selectFile(file, row);
        $('fileList').appendChild(row);
      }
    }
    function applyOutputFilter() {
      selectedFile = null;
      $('preview').innerHTML = '<span class="muted">Select an output file.</span>';
      renderFileList(activeOutputKind ? allOutputFiles.filter(file => file.kind === activeOutputKind) : allOutputFiles);
      document.querySelectorAll('.output-filter').forEach(button => {
        button.classList.toggle('active', button.dataset.kind === activeOutputKind);
      });
      if (!$('fileList').children.length) {
        $('fileList').innerHTML = '<div class="empty"><div><strong>No matching outputs</strong><div>Try another type or refresh outputs.</div></div></div>';
      }
    }
    async function refreshOutputPlans() {
      try {
        const data = await api('/api/output-plans');
        clear($('outputPlan'));
        for (const file of data.files || []) {
          const option = document.createElement('option');
          option.value = file.path;
          option.textContent = file.path + ' -> ' + file.output_root;
          $('outputPlan').appendChild(option);
        }
        if (!$('outputPlan').options.length) {
          const option = document.createElement('option');
          option.value = $('plan').value;
          option.textContent = 'No plans with outputs';
          $('outputPlan').appendChild(option);
          refreshOutputs($('plan').value);
          return;
        }
        const active = [...$('outputPlan').options].find(option => option.value === $('plan').value);
        $('outputPlan').value = active ? $('plan').value : $('outputPlan').options[0].value;
        refreshOutputs($('outputPlan').value);
      } catch (e) { outMsg(e.message, 'err'); }
    }
    async function refreshPlans(selectedPath = $('plan').value) {
      const data = await api('/api/plans');
      clear($('plan'));
      for (const file of data.files || []) {
        const option = document.createElement('option');
        option.value = file.path;
        option.textContent = file.path;
        $('plan').appendChild(option);
      }
      if (!$('plan').options.length) {
        const option = document.createElement('option');
        option.value = 'input/splan_0.json';
        option.textContent = 'No saved input plans';
        $('plan').appendChild(option);
      }
      const active = [...$('plan').options].find(option => option.value === selectedPath);
      $('plan').value = active ? selectedPath : $('plan').options[0].value;
      syncDefaults();
    }
    async function refreshOutputs(planPath = $('outputPlan').value || $('plan').value) {
      try {
        syncDefaults();
        const data = await api('/api/output?plan=' + encodeURIComponent(planPath));
        $('outputRoot').textContent = data.root;
        $('outputRootTop').textContent = data.root;
        selectedFile = null;
        allOutputFiles = (data.files || []).filter(file => outputKinds.includes(file.kind));
        const counts = {audio:0, image:0, video:0, text:0};
        for (const file of allOutputFiles) counts[file.kind]++;
        renderOutputFilters(counts);
        if (!allOutputFiles.length) {
          clear($('fileList'));
          $('fileList').innerHTML = '<div class="empty"><div><strong>No outputs yet</strong><div>Run a pipeline step, then refresh this browser.</div></div></div>';
          $('preview').innerHTML = '<div class="empty"><div><strong>Preview area</strong><div>Images, videos, JSON, text, and logs open here.</div></div></div>';
          return;
        }
        applyOutputFilter();
        outMsg('Loaded ' + allOutputFiles.length + ' output item(s).', 'ok');
      } catch (e) { outMsg(e.message, 'err'); }
    }
    async function selectFile(file, row) {
      document.querySelectorAll('.file-row').forEach(item => item.classList.remove('selected'));
      row.classList.add('selected');
      selectedFile = file.path;
      if (file.kind === 'folder') { clear($('preview')); $('preview').appendChild(textEl('span', 'muted', file.path)); return; }
      const url = '/api/file?path=' + encodeURIComponent(file.path);
      if (file.kind === 'image') { clear($('preview')); const img = document.createElement('img'); img.src = url; img.alt = file.name; $('preview').appendChild(img); }
      else if (file.kind === 'video' || file.kind === 'audio') { clear($('preview')); const media = document.createElement(file.kind === 'audio' ? 'audio' : 'video'); media.src = url; media.controls = true; $('preview').appendChild(media); }
      else if (file.kind === 'text') {
        const text = await fetch(url).then(res => res.text());
        clear($('preview'));
        const pre = document.createElement('pre'); pre.textContent = text; $('preview').appendChild(pre);
      } else {
        clear($('preview'));
        const link = textEl('a', '', 'Open ' + file.name);
        link.href = url;
        link.target = '_blank';
        link.rel = 'noopener';
        $('preview').appendChild(link);
      }
    }
    $('refreshOutputs').onclick = () => refreshOutputs();
    $('outputPlan').onchange = () => refreshOutputs();
    document.querySelectorAll('.output-filter').forEach(button => button.onclick = () => {
      activeOutputKind = activeOutputKind === button.dataset.kind ? null : button.dataset.kind;
      applyOutputFilter();
    });
    $('revealOutput').onclick = async () => {
      try {
        const path = selectedFile || $('outputRoot').textContent;
        const data = await api('/api/reveal', {method:'POST', body:JSON.stringify({path})});
        outMsg(data.ok ? 'Revealed ' + data.path : data.error, data.ok ? 'ok' : 'err');
      } catch (e) { outMsg(e.message, 'err'); }
    };
    syncDefaults(); renderSteps(idleSteps); updatePlanStats(); updateRunActionState(); refreshPlans(); refreshOutputPlans();
  </script>
</body>
</html>"""


def create_app(project_root: Path | None = None, jobs: JobRegistry | None = None) -> FastAPI:
    app = FastAPI()
    app.state.project_root = (project_root or Path.cwd()).resolve()
    app.state.jobs = jobs or JobRegistry()
    app.state.batch_workflows = BatchWorkflowRegistry(app.state.project_root)

    @app.middleware("http")
    async def local_only(request: Request, call_next: Callable[[Request], Any]) -> Response:
        client_host = request.client.host if request.client else ""
        if client_host not in {"127.0.0.1", "::1"}:
            return JSONResponse({"error": "Local requests only."}, status_code=403)
        return await call_next(request)

    @app.exception_handler(ValueError)
    async def value_error_handler(_request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse({"error": str(exc)}, status_code=400)

    @app.exception_handler(KeyError)
    async def key_error_handler(_request: Request, exc: KeyError) -> JSONResponse:
        return JSONResponse({"error": str(exc)}, status_code=404)

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return HTML

    @app.get("/api/load")
    def api_load(path: str) -> dict[str, Any]:
        return load_existing_plan_file(app.state.project_root, path)

    @app.get("/api/output")
    def api_output(plan: str) -> dict[str, Any]:
        return list_output_files(app.state.project_root, plan)

    @app.get("/api/plans")
    def api_plans() -> dict[str, Any]:
        return list_plan_files(app.state.project_root)

    @app.get("/api/output-plans")
    def api_output_plans() -> dict[str, Any]:
        return list_plans_with_outputs(app.state.project_root)

    @app.get("/api/file")
    def api_file(path: str) -> FileResponse:
        file_data = read_project_file(app.state.project_root, path)
        return FileResponse(file_data["file_path"], media_type=file_data["mime_type"])

    @app.get("/api/jobs/latest")
    def api_latest_job() -> dict[str, Any]:
        return {"job": app.state.jobs.latest()}

    @app.get("/api/jobs/{job_id}")
    def api_job(job_id: str) -> dict[str, Any]:
        return app.state.jobs.get(job_id)

    @app.post("/api/batch-workflows")
    async def api_create_batch_workflow(request: Request) -> dict[str, Any]:
        payload = await request.json()
        return app.state.batch_workflows.create(list(payload.get("plans") or []))

    @app.get("/api/batch-workflows/plans")
    def api_batch_workflow_plans() -> dict[str, Any]:
        return list_unprocessed_plan_files(app.state.project_root)

    @app.get("/api/batch-workflows/{workflow_id}")
    def api_batch_workflow(workflow_id: str) -> dict[str, Any]:
        return app.state.batch_workflows.get(workflow_id)

    @app.post("/api/batch-workflows/{workflow_id}/images")
    async def api_batch_workflow_images(workflow_id: str, request: Request) -> dict[str, Any]:
        payload = await request.json()
        runner = _run_batch_images_workflow(
            app.state.project_root,
            app.state.batch_workflows,
            workflow_id,
            generate_thumbnail=bool(payload.get("generate_thumbnail")),
        )
        return app.state.jobs.start(
            "batch-workflow-images",
            runner,
            steps=[_step("images", "queued", "Batch workflow images"), _step("outputs", "queued")],
            artifacts={"workflow_id": workflow_id},
        )

    @app.post("/api/batch-workflows/{workflow_id}/{step}")
    def api_batch_workflow_step(workflow_id: str, step: str) -> dict[str, Any]:
        if step not in {"audio", "timeline", "video"}:
            raise HTTPException(status_code=400, detail=f"Unsupported batch workflow step: {step}")
        runner = _run_batch_plan_queue(app.state.project_root, app.state.batch_workflows, workflow_id, step)
        return app.state.jobs.start(
            f"batch-workflow-{step}",
            runner,
            steps=[_step("audio" if step == "audio" else "timeline" if step == "timeline" else "render", "queued"), _step("outputs", "queued")],
            artifacts={"workflow_id": workflow_id},
        )

    @app.post("/api/validate")
    async def api_validate(request: Request) -> dict[str, Any]:
        payload = await request.json()
        return validate_plan_content(app.state.project_root, payload.get("path", ""), payload.get("content", ""))

    @app.post("/api/plans/check-new")
    async def api_check_new_plan(request: Request) -> JSONResponse:
        payload = await request.json()
        result = check_new_plan_content(app.state.project_root, payload.get("content", ""))
        return JSONResponse(result, status_code=200)

    @app.post("/api/save")
    async def api_save(request: Request) -> JSONResponse:
        payload = await request.json()
        path = resolve_project_path(app.state.project_root, payload.get("path", ""))
        if not path.exists():
            return JSONResponse({"ok": False, "error": "New plans must be created with automatic splan numbering."}, status_code=400)
        result = save_plan_file(app.state.project_root, payload.get("path", ""), payload.get("content", ""), bool(payload.get("overwrite")))
        if result.get("exists"):
            return JSONResponse(result, status_code=200)
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/plans/new")
    async def api_new_plan(request: Request) -> JSONResponse:
        payload = await request.json()
        result = save_new_plan_file(app.state.project_root, payload.get("content", ""))
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/jobs")
    async def api_start_job(request: Request) -> dict[str, Any]:
        payload = await request.json()
        action = payload.get("action", "")
        if action not in ALLOWED_ACTIONS:
            raise HTTPException(status_code=400, detail=f"Unsupported action: {action}")
        runner = _run_storybeat_action(app.state.project_root, payload)
        artifacts = {
            "plan": payload.get("plan"),
            "output_root": _relative_path(app.state.project_root, output_root_for_plan(app.state.project_root, payload.get("plan", "plan"))),
        }
        return app.state.jobs.start(action, runner, steps=planned_steps(action, payload), artifacts=artifacts)

    @app.post("/api/reveal")
    async def api_reveal(request: Request) -> JSONResponse:
        payload = await request.json()
        result = reveal_path(app.state.project_root, payload.get("path", ""))
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    return app


def create_server(
    host: str,
    port: int,
    project_root: Path | None = None,
    *,
    bind_and_activate: bool = True,
):
    if host not in LOCAL_HOSTS:
        raise SystemExit("Storybeat GUI must bind to localhost/127.0.0.1.")
    import uvicorn

    app = create_app(project_root)
    return uvicorn.Server(
        uvicorn.Config(
            app,
            host=host,
            port=port,
            log_level="warning",
            lifespan="off",
        )
    )


def serve_gui(args: argparse.Namespace) -> int:
    server = create_server(args.host, args.port, args.project_root)
    print(f"Storybeat GUI: http://{args.host}:{args.port}")
    if args.port == 0:
        return 0
    server.run()
    return 0
