import json
import threading
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from storybeat.gui import (
    BatchWorkflowRegistry,
    HTML,
    JobRegistry,
    _argv_for_action,
    _run_batch_images_workflow,
    _namespace_for_run,
    check_new_plan_content,
    create_app,
    default_output_paths,
    gui_paths_for_plan,
    list_plan_files,
    list_plans_with_outputs,
    list_unprocessed_plan_files,
    list_output_files,
    next_plan_path,
    planned_steps,
    read_project_file,
    reveal_path,
    resolve_project_path,
    save_new_plan_file,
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
    def test_batch_workflow_tracker_records_successful_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "splan_0.json"
            plan_path.parent.mkdir()
            plan_path.write_text(json.dumps(minimal_plan()), encoding="utf-8")
            registry = BatchWorkflowRegistry(root)

            workflow = registry.create(["input/splan_0.json"])
            registry.set_plan_step(
                workflow["id"],
                "input/splan_0.json",
                "audio",
                "done",
                detail="Generated audio",
                count=1,
            )

            saved = json.loads((root / "output" / ".storybeat_batch_runs" / f"{workflow['id']}.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["plans"]["input/splan_0.json"]["audio"]["status"], "done")
            self.assertEqual(saved["plans"]["input/splan_0.json"]["audio"]["count"], 1)
            self.assertIsNotNone(saved["plans"]["input/splan_0.json"]["audio"]["finished_at"])

    def test_batch_workflow_api_creates_tracker_from_saved_plans(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "splan_0.json"
            plan_path.parent.mkdir()
            plan_path.write_text(json.dumps(minimal_plan()), encoding="utf-8")
            client = TestClient(create_app(root), client=("127.0.0.1", 50000))

            response = client.post("/api/batch-workflows", json={"plans": ["input/splan_0.json"]})

            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["selected_plans"], ["input/splan_0.json"])
            self.assertEqual(data["plans"]["input/splan_0.json"]["output_root"], "output/splan_0")

    def test_batch_workflow_images_loads_dotenv_before_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "splan_0.json"
            plan_path.parent.mkdir()
            plan_path.write_text(json.dumps(minimal_plan()), encoding="utf-8")
            registry = BatchWorkflowRegistry(root)
            workflow = registry.create(["input/splan_0.json"])
            calls = []

            def fake_load_dotenv():
                calls.append("load")

            def fake_get_config():
                calls.append("config")
                raise SystemExit("stop")

            runner = _run_batch_images_workflow(root, registry, workflow["id"], generate_thumbnail=False)
            with mock.patch("storybeat.gui.load_dotenv", side_effect=fake_load_dotenv), mock.patch(
                "storybeat.images.get_config", side_effect=fake_get_config
            ):
                with self.assertRaisesRegex(SystemExit, "stop"):
                    runner(lambda _message: None, lambda *_args: None)

            self.assertEqual(calls, ["load", "config"])

    def test_batch_workflow_audio_queue_tracks_each_successful_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index in range(2):
                plan = minimal_plan()
                plan["video"]["title"] = f"Demo {index}"
                plan_path = root / "input" / f"splan_{index}.json"
                plan_path.parent.mkdir(exist_ok=True)
                plan_path.write_text(json.dumps(plan), encoding="utf-8")
            jobs = JobRegistry()
            client = TestClient(create_app(root, jobs), client=("127.0.0.1", 50000))
            workflow = client.post(
                "/api/batch-workflows",
                json={"plans": ["input/splan_0.json", "input/splan_1.json"]},
            ).json()

            def fake_runner(_root, payload):
                def run(log, _progress):
                    log("ran " + payload["plan"])
                return run

            with mock.patch("storybeat.gui._run_storybeat_action", side_effect=fake_runner):
                response = client.post(f"/api/batch-workflows/{workflow['id']}/audio")
                self.assertEqual(response.status_code, 200)
                jobs.wait(response.json()["id"], timeout=2)

            result = client.get(f"/api/batch-workflows/{workflow['id']}").json()
            self.assertEqual(result["plans"]["input/splan_0.json"]["audio"]["status"], "done")
            self.assertEqual(result["plans"]["input/splan_1.json"]["audio"]["status"], "done")

    def test_unprocessed_batch_plan_listing_excludes_existing_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index in range(2):
                plan = minimal_plan()
                plan["video"]["title"] = f"Demo {index}"
                path = root / "input" / f"splan_{index}.json"
                path.parent.mkdir(exist_ok=True)
                path.write_text(json.dumps(plan), encoding="utf-8")
            output = root / "output" / "splan_0" / "images"
            output.mkdir(parents=True)
            (output / "beat.png").write_bytes(b"image")

            result = list_unprocessed_plan_files(root)

            self.assertEqual([item["path"] for item in result["files"]], ["input/splan_1.json"])

    def test_batch_workflow_plan_api_excludes_existing_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index in range(2):
                plan = minimal_plan()
                plan["video"]["title"] = f"Demo {index}"
                path = root / "input" / f"splan_{index}.json"
                path.parent.mkdir(exist_ok=True)
                path.write_text(json.dumps(plan), encoding="utf-8")
            output = root / "output" / "splan_0"
            output.mkdir(parents=True)
            (output / "final_video.mp4").write_bytes(b"video")
            client = TestClient(create_app(root), client=("127.0.0.1", 50000))

            response = client.get("/api/batch-workflows/plans")

            self.assertEqual(response.status_code, 200)
            self.assertEqual([item["path"] for item in response.json()["files"]], ["input/splan_1.json"])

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

    def test_load_missing_plan_is_not_created_by_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = TestClient(create_app(Path(tmp)), client=("127.0.0.1", 50000))

            response = client.get("/api/load", params={"path": "input/new_plan.json"})

            self.assertEqual(response.status_code, 400)
            self.assertIn("Plan not found", response.json()["error"])

    def test_new_plan_path_uses_next_splan_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            input_root = root / "input"
            input_root.mkdir()
            (input_root / "splan_0.json").write_text("{}", encoding="utf-8")
            (input_root / "splan_2.json").write_text("{}", encoding="utf-8")
            (input_root / "custom.json").write_text("{}", encoding="utf-8")

            self.assertEqual(next_plan_path(root), "input/splan_3.json")

    def test_save_new_plan_file_auto_names_without_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "input" / "splan_0.json"
            path.parent.mkdir()
            path.write_text(json.dumps(minimal_plan()), encoding="utf-8")
            updated = minimal_plan()
            updated["video"]["title"] = "Created"

            result = save_new_plan_file(root, json.dumps(updated))

            self.assertTrue(result["ok"])
            self.assertEqual(result["path"], "input/splan_1.json")
            self.assertEqual(json.loads((root / "input" / "splan_1.json").read_text(encoding="utf-8"))["video"]["title"], "Created")
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["video"]["title"], "Demo")

    def test_save_new_plan_rejects_duplicate_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "input" / "splan_0.json"
            path.parent.mkdir()
            path.write_text(json.dumps(minimal_plan()), encoding="utf-8")
            duplicate = minimal_plan()
            duplicate["video"]["title"] = "  demo  "

            result = save_new_plan_file(root, json.dumps(duplicate))

            self.assertFalse(result["ok"])
            self.assertIn("Duplicate video.title already exists in input/splan_0.json", result["error"])

    def test_save_new_plan_rejects_duplicate_topic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            existing = minimal_plan()
            existing["video"]["topic"] = "Same Topic"
            path = root / "input" / "splan_0.json"
            path.parent.mkdir()
            path.write_text(json.dumps(existing), encoding="utf-8")
            duplicate = minimal_plan()
            duplicate["video"]["title"] = "Unique"
            duplicate["video"]["topic"] = "same   topic"

            result = save_new_plan_file(root, json.dumps(duplicate))

            self.assertFalse(result["ok"])
            self.assertIn("Duplicate video.topic already exists in input/splan_0.json", result["error"])

    def test_check_new_plan_content_reports_duplicate_without_saving(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "input" / "splan_0.json"
            path.parent.mkdir()
            path.write_text(json.dumps(minimal_plan()), encoding="utf-8")

            result = check_new_plan_content(root, json.dumps(minimal_plan()))

            self.assertFalse(result["ok"])
            self.assertIn("Duplicate video.title already exists in input/splan_0.json", result["error"])
            self.assertFalse((root / "input" / "splan_1.json").exists())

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

    def test_save_existing_plan_allows_same_title_and_topic_on_self(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = minimal_plan()
            plan["video"]["topic"] = "Same Topic"
            path = root / "input" / "plan.json"
            path.parent.mkdir()
            path.write_text(json.dumps(plan), encoding="utf-8")

            result = save_plan_file(root, "input/plan.json", json.dumps(plan), overwrite=True)

            self.assertTrue(result["ok"])

    def test_save_existing_plan_rejects_duplicate_title_in_other_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "input" / "a.json"
            second = root / "input" / "b.json"
            first.parent.mkdir()
            first.write_text(json.dumps(minimal_plan()), encoding="utf-8")
            updated = minimal_plan()
            updated["video"]["title"] = "Demo"
            updated["video"]["topic"] = "Other Topic"
            second.write_text(json.dumps({**minimal_plan(), "video": {**minimal_plan()["video"], "title": "Original"}}), encoding="utf-8")

            result = save_plan_file(root, "input/b.json", json.dumps(updated), overwrite=True)

            self.assertFalse(result["ok"])
            self.assertIn("Duplicate video.title already exists in input/a.json", result["error"])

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
        self.assertIn('id="newPlanBackdrop"', HTML)
        self.assertIn('id="newPlanFile"', HTML)
        self.assertIn('id="newPlanEditor"', HTML)
        self.assertIn("function checkNewPlanContent", HTML)
        self.assertIn("api('/api/plans/check-new'", HTML)
        self.assertIn("newPlanSave').disabled", HTML)
        check_body = HTML.split("async function checkNewPlanContent", 1)[1].split("function scheduleNewPlanCheck", 1)[0]
        self.assertNotIn("$('editor').value = content", check_body)
        self.assertIn("function refreshPlans", HTML)
        self.assertIn("api('/api/plans/new'", HTML)
        self.assertIn("Open the selected input plan before running.", HTML)
        self.assertIn("New / Import Plan", HTML)
        self.assertIn("Update Existing Plan", HTML)
        self.assertIn("function updateExistingPlan()", HTML)
        self.assertIn("Update existing plan?", HTML)
        self.assertIn("Plans are crucial", HTML)
        self.assertIn("Update stopped. Existing plan was not overwritten.", HTML)
        self.assertIn("overwrite:true", HTML)
        self.assertNotIn("syncDefaults(); schedulePlanValidation();", HTML)
        self.assertNotIn('id="importFile"', HTML)
        self.assertNotIn("Target plan JSON", HTML)
        self.assertNotIn("Save Target Plan", HTML)
        self.assertNotIn("Save as New Plan", HTML)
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

    def test_fastapi_app_creates_auto_named_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            existing = root / "input" / "splan_0.json"
            existing.parent.mkdir()
            existing.write_text(json.dumps(minimal_plan()), encoding="utf-8")
            created = minimal_plan()
            created["video"]["title"] = "Created"
            app = create_app(root)
            with TestClient(app, client=("127.0.0.1", 50000)) as client:
                response = client.post("/api/plans/new", json={"content": json.dumps(created)})

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["path"], "input/splan_1.json")
            self.assertTrue((root / "input" / "splan_1.json").is_file())

    def test_fastapi_app_checks_new_plan_without_saving(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            existing = root / "input" / "splan_0.json"
            existing.parent.mkdir()
            existing.write_text(json.dumps(minimal_plan()), encoding="utf-8")
            app = create_app(root)
            with TestClient(app, client=("127.0.0.1", 50000)) as client:
                response = client.post("/api/plans/check-new", json={"content": json.dumps(minimal_plan())})

            self.assertEqual(response.status_code, 200)
            self.assertFalse(response.json()["ok"])
            self.assertFalse((root / "input" / "splan_1.json").exists())

    def test_fastapi_app_rejects_manual_new_plan_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp))
            with TestClient(app, client=("127.0.0.1", 50000)) as client:
                response = client.post("/api/save", json={"path": "input/custom.json", "content": json.dumps(minimal_plan())})

            self.assertEqual(response.status_code, 400)
            self.assertIn("automatic splan numbering", response.json()["error"])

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
