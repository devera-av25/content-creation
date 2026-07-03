import json
import threading
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from storybeat.gui import (
    HTML,
    JobRegistry,
    _argv_for_action,
    _namespace_for_run,
    create_app,
    default_output_paths,
    gui_paths_for_plan,
    list_plan_files,
    list_plans_with_outputs,
    list_output_files,
    planned_steps,
    read_project_file,
    reveal_path,
    resolve_project_path,
    save_plan_file,
    validate_plan_content,
)
from storybeat.references import MASCOT_REFERENCE_IMAGES


def minimal_plan() -> dict:
    return {
        "schema_version": "5.1",
        "video": {
            "title": "Demo",
            "video_format": "youtube_long_form",
            "aspect_ratio": "16:9",
            "fps": 30,
        },
        "image_generation": {
            "visual_treatment": "hand_drawn_mascot_storytelling",
            "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
            "response_modalities": ["IMAGE"],
            "system_instruction": "Draw.",
        },
        "tts_generation": {
            "model": "tts",
            "voice_name": "Orus",
            "temperature": 1,
            "response_modalities": ["AUDIO"],
            "director_note": "Read.",
        },
        "narration_segments": [{"segment_id": "segment_001", "narration": "Hello."}],
        "visual_beats": [
            {
                "beat_id": "beat_001",
                "segment_id": "segment_001",
                "prompt": "One",
                "minimum_duration_frames": 10,
                "timing_weight": 1,
            }
        ],
    }


class StorybeatGuiTest(unittest.TestCase):
    def test_resolve_project_path_rejects_absolute_escape_and_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            allowed = root / "input" / "plan.json"
            allowed.parent.mkdir()
            allowed.write_text("{}", encoding="utf-8")

            self.assertEqual(resolve_project_path(root, "input/plan.json"), allowed.resolve())
            with self.assertRaisesRegex(ValueError, "Path must stay under"):
                resolve_project_path(root, "../outside.json")
            with self.assertRaisesRegex(ValueError, "Path must stay under"):
                resolve_project_path(root, "/etc/passwd")

    def test_validate_plan_content_returns_exact_plan_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ok = validate_plan_content(root, "input/plan.json", json.dumps(minimal_plan()))
            self.assertTrue(ok["ok"])

            bad = minimal_plan()
            bad.pop("video")
            result = validate_plan_content(root, "input/plan.json", json.dumps(bad))
            self.assertFalse(result["ok"])
            self.assertIn("missing required section(s): video", result["error"])

    def test_load_missing_plan_returns_blank_editor_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = TestClient(create_app(Path(tmp)), client=("127.0.0.1", 50000))

            response = client.get("/api/load", params={"path": "input/new_plan.json"})

            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                response.json(),
                {"path": "input/new_plan.json", "content": "", "missing": True},
            )

    def test_save_existing_plan_requires_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "input" / "plan.json"
            path.parent.mkdir()
            path.write_text(json.dumps(minimal_plan()), encoding="utf-8")
            updated = minimal_plan()
            updated["video"]["title"] = "Updated"

            result = save_plan_file(root, "input/plan.json", json.dumps(updated))

            self.assertFalse(result["ok"])
            self.assertTrue(result["exists"])
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["video"]["title"], "Demo")

    def test_save_existing_plan_overwrites_when_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "input" / "plan.json"
            path.parent.mkdir()
            path.write_text(json.dumps(minimal_plan()), encoding="utf-8")
            updated = minimal_plan()
            updated["video"]["title"] = "Updated"

            result = save_plan_file(root, "input/plan.json", json.dumps(updated), overwrite=True)

            self.assertTrue(result["ok"])
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["video"]["title"], "Updated")

    def test_html_uses_confirm_modal(self):
        self.assertIn('id="confirmBackdrop"', HTML)
        self.assertIn('id="confirmOk"', HTML)
        self.assertIn('id="confirmCancel"', HTML)
        self.assertIn("function askConfirm", HTML)
        self.assertIn("confirmPlanOverwrite(data)", HTML)
        self.assertIn("confirmRun(action", HTML)
        self.assertIn("checkRunOutput(action)", HTML)
        self.assertIn('data-action="images">Generate Images</button>', HTML)
        self.assertIn("function resolveAction(action)", HTML)
        self.assertIn("let planIsValid = false", HTML)
        self.assertIn("function updateRunActionState()", HTML)
        self.assertIn("schedulePlanValidation()", HTML)
        self.assertIn("Open or validate the target plan before running.", HTML)
        self.assertNotIn("syncDefaults(); schedulePlanValidation();", HTML)
        self.assertNotIn('data-action="batch-images">Batch Images</button>', HTML)
        self.assertNotIn('data-action="vertex-images">Vertex Images</button>', HTML)
        self.assertNotIn("Video output</label>", HTML)
        self.assertNotIn("Timeline path</label>", HTML)
        self.assertNotIn("Segment dir</label>", HTML)
        self.assertNotIn('id="overwritePrompt"', HTML)
        self.assertNotIn('id="runOverwritePrompt"', HTML)
        self.assertNotIn("confirm('Plan already exists", HTML)

    def test_default_output_paths_follow_plan_filename(self):
        defaults = default_output_paths("input/splan_3.json")

        self.assertEqual(defaults["video_output"], "output/splan_3/final_video.mp4")
        self.assertEqual(defaults["timeline_path"], "output/splan_3/manifests/resolved_timeline.json")
        self.assertEqual(defaults["segment_dir"], "output/splan_3/segments")

    def test_gui_paths_always_use_output_folder_and_plan_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = gui_paths_for_plan(root, "input/splan_3.json")

            self.assertEqual(paths["output_root"], root / "output")
            self.assertEqual(paths["timeline"], root / "output" / "splan_3" / "manifests" / "resolved_timeline.json")
            self.assertEqual(paths["video_output"], root / "output" / "splan_3" / "final_video.mp4")
            self.assertEqual(paths["segment_dir"], root / "output" / "splan_3" / "segments")

    def test_gui_run_ignores_submitted_output_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plan = root / "input" / "splan_3.json"
            plan.parent.mkdir()
            plan.write_text("{}", encoding="utf-8")
            payload = {
                "plan": "input/splan_3.json",
                "output_root": "custom",
                "timeline_output": "custom/timeline.json",
                "video_output": "custom/video.mp4",
                "segment_dir": "custom/segments",
            }

            args = _namespace_for_run(root, payload)

            self.assertEqual(args.output_root, root / "output")
            self.assertIsNone(args.timeline_output)
            self.assertEqual(args.video_output, root / "output" / "splan_3" / "final_video.mp4")
            self.assertEqual(args.segment_dir, root / "output" / "splan_3" / "segments")

    def test_gui_action_argv_ignores_submitted_output_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            payload = {
                "action": "timeline",
                "plan": "input/splan_3.json",
                "output_root": "custom",
                "timeline_output": "custom/timeline.json",
            }

            argv = _argv_for_action(root, payload)

            self.assertIn(str(root / "output"), argv)
            self.assertNotIn(str(root / "custom"), argv)
            self.assertNotIn(str(root / "custom" / "timeline.json"), argv)

    def test_output_listing_is_plan_scoped_and_rejects_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / "output" / "splan_3" / "images" / "beat_001.png"
            image.parent.mkdir(parents=True)
            image.write_bytes(b"png")
            audio = root / "output" / "splan_3" / "audio" / "voice.m4a"
            audio.parent.mkdir(parents=True)
            audio.write_bytes(b"audio")

            listing = list_output_files(root, "input/splan_3.json")

            self.assertEqual(listing["root"], "output/splan_3")
            kinds_by_path = {item["path"]: item["kind"] for item in listing["files"]}
            self.assertEqual(kinds_by_path["output/splan_3/audio/voice.m4a"], "audio")
            self.assertEqual(kinds_by_path["output/splan_3/images/beat_001.png"], "image")
            with self.assertRaisesRegex(ValueError, "Path must stay under"):
                read_project_file(root, "../secret.txt")

    def test_plan_listing_only_returns_input_json_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested = root / "input" / "series" / "b.json"
            nested.parent.mkdir(parents=True)
            nested.write_text("{}", encoding="utf-8")
            plan = root / "input" / "a.json"
            plan.write_text("{}", encoding="utf-8")
            ignored = root / "input" / "notes.txt"
            ignored.write_text("skip", encoding="utf-8")
            outside = root / "docs" / "c.json"
            outside.parent.mkdir()
            outside.write_text("{}", encoding="utf-8")

            result = list_plan_files(root)

            self.assertEqual(result["root"], "input")
            self.assertEqual([item["path"] for item in result["files"]], ["input/a.json", "input/series/b.json"])
            self.assertEqual(result["files"][1]["folder"], "input/series")

    def test_output_plan_listing_only_returns_plans_with_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = root / "input" / "ready.json"
            plan.parent.mkdir()
            plan.write_text("{}", encoding="utf-8")
            empty = root / "input" / "empty.json"
            empty.write_text("{}", encoding="utf-8")
            output = root / "output" / "ready" / "final_video.mp4"
            output.parent.mkdir(parents=True)
            output.write_bytes(b"mp4")

            result = list_plans_with_outputs(root)

            self.assertEqual(result["root"], "output")
            self.assertEqual([item["path"] for item in result["files"]], ["input/ready.json"])
            self.assertEqual(result["files"][0]["output_root"], "output/ready")

    def test_file_preview_allows_output_media_and_rejects_outside_output_or_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / "output" / "splan_3" / "images" / "beat_001.png"
            image.parent.mkdir(parents=True)
            image.write_bytes(b"png")
            plan = root / "input" / "splan_3.json"
            plan.parent.mkdir()
            plan.write_text("{}", encoding="utf-8")

            image_result = read_project_file(root, "output/splan_3/images/beat_001.png")
            plan_result = read_project_file(root, "input/splan_3.json")

            self.assertEqual(image_result["mime_type"], "image/png")
            self.assertEqual(image_result["body"], b"png")
            self.assertEqual(plan_result["mime_type"], "application/json")
            with self.assertRaisesRegex(ValueError, "Only input and output files"):
                read_project_file(root, "docs/readme.txt")

    def test_reveal_path_reports_blocked_open_command_without_raising(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "output" / "splan_3"
            target.mkdir(parents=True)

            result = reveal_path(root, "output/splan_3", opener=lambda command: (_ for _ in ()).throw(OSError("blocked")))

            self.assertFalse(result["ok"])
            self.assertIn("blocked", result["error"])

    def test_job_registry_records_success_failure_and_rejects_parallel_jobs(self):
        registry = JobRegistry()
        release = threading.Event()

        def wait_job(log):
            log("hello")
            release.wait(2)

        first = registry.start("ok", wait_job)
        with self.assertRaisesRegex(RuntimeError, "already running"):
            registry.start("blocked", lambda log: None)
        release.set()
        registry.wait(first["id"], timeout=2)
        first_status = registry.get(first["id"])
        self.assertEqual(first_status["status"], "done")
        self.assertIn("hello", first_status["logs"])

        failed = registry.start("bad", lambda log: (_ for _ in ()).throw(RuntimeError("boom")))
        registry.wait(failed["id"], timeout=2)
        failed_status = registry.get(failed["id"])
        self.assertEqual(failed_status["status"], "failed")
        self.assertIn("boom", failed_status["error"])

    def test_job_registry_records_structured_progress(self):
        registry = JobRegistry()

        def job(log, progress):
            progress("validate", "running", "Loading")
            log("checking")
            progress("validate", "done", "Loaded")

        started = registry.start("run", job, steps=planned_steps("run", {"video_output": ""}))
        registry.wait(started["id"], timeout=2)
        result = registry.get(started["id"])

        self.assertEqual(result["status"], "done")
        self.assertEqual(result["percent"], 100)
        self.assertEqual(result["steps"][0]["status"], "done")
        self.assertEqual(result["steps"][5]["status"], "queued")
        self.assertIn("checking", result["logs"])

    def test_job_registry_marks_active_step_failed(self):
        registry = JobRegistry()

        def job(_log, progress):
            progress("audio", "running", "Generating")
            raise RuntimeError("tts failed")

        started = registry.start("audio", job, steps=planned_steps("audio"))
        registry.wait(started["id"], timeout=2)
        result = registry.get(started["id"])

        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["steps"][0]["status"], "failed")
        self.assertIn("tts failed", result["steps"][0]["detail"])

    def test_fastapi_app_exposes_job_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp))
            with TestClient(app, client=("127.0.0.1", 50000)) as client:
                registry = app.state.jobs
                started = registry.start(
                    "timeline",
                    lambda _log, progress: progress("timeline", "done", "Resolved"),
                    steps=planned_steps("timeline"),
                )
                registry.wait(started["id"], timeout=2)

                response = client.get(f"/api/jobs/{started['id']}")

            self.assertEqual(response.status_code, 200)
            result = response.json()
            self.assertIn("steps", result)
            self.assertEqual(result["steps"][0]["id"], "timeline")
            self.assertEqual(result["percent"], 100)

    def test_fastapi_app_exposes_plan_browser(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = root / "input" / "demo.json"
            plan.parent.mkdir()
            plan.write_text("{}", encoding="utf-8")
            app = create_app(root)
            with TestClient(app, client=("127.0.0.1", 50000)) as client:
                response = client.get("/api/plans")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["files"][0]["path"], "input/demo.json")

    def test_fastapi_app_exposes_output_plan_browser(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = root / "input" / "demo.json"
            plan.parent.mkdir()
            plan.write_text("{}", encoding="utf-8")
            output = root / "output" / "demo" / "final_video.mp4"
            output.parent.mkdir(parents=True)
            output.write_bytes(b"mp4")
            app = create_app(root)
            with TestClient(app, client=("127.0.0.1", 50000)) as client:
                response = client.get("/api/output-plans")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["files"][0]["path"], "input/demo.json")
