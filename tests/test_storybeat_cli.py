import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from storybeat.cli import main
from storybeat.references import MASCOT_REFERENCE_IMAGES


class StorybeatCliTest(unittest.TestCase):
    def test_timeline_command_writes_resolved_timeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "plan.json"
            assets_path = root / "assets.json"
            output_path = root / "timeline.json"

            plan_path.write_text(
                json.dumps(
                    {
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
                        "narration_segments": [
                            {"segment_id": "segment_001", "narration": "Hello."}
                        ],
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
                ),
                encoding="utf-8",
            )
            assets_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.0",
                        "image_assets": [
                            {"beat_id": "beat_001", "file_path": "one.png"}
                        ],
                        "audio_assets": [
                            {
                                "segment_id": "segment_001",
                                "file_path": "one.wav",
                                "sample_rate_hz": 24000,
                                "channels": 1,
                                "duration_samples": 24000,
                            }
                        ],
                        "thumbnail_asset": None,
                    }
                ),
                encoding="utf-8",
            )

            exit_code = main(
                [
                    "timeline",
                    "--plan",
                    str(plan_path),
                    "--assets-manifest",
                    str(assets_path),
                    "--output",
                    str(output_path),
                ]
            )

            self.assertEqual(exit_code, 0)
            timeline = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(timeline["video"]["total_frames"], 30)

    def test_timeline_command_uses_plan_scoped_output_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan_1000001.json"
            assets_path = root / "output" / "plan_1000001" / "manifests" / "generated_assets.json"
            plan_path.parent.mkdir(parents=True)
            assets_path.parent.mkdir(parents=True)

            plan_path.write_text(
                json.dumps(
                    {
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
                        "narration_segments": [
                            {"segment_id": "segment_001", "narration": "Hello."}
                        ],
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
                ),
                encoding="utf-8",
            )
            assets_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.0",
                        "image_assets": [
                            {"beat_id": "beat_001", "file_path": "one.png"}
                        ],
                        "audio_assets": [
                            {
                                "segment_id": "segment_001",
                                "file_path": "one.wav",
                                "sample_rate_hz": 24000,
                                "channels": 1,
                                "duration_samples": 24000,
                            }
                        ],
                        "thumbnail_asset": None,
                    }
                ),
                encoding="utf-8",
            )

            with mock.patch.object(Path, "cwd", return_value=root):
                exit_code = main(["timeline", "--plan", str(plan_path)])

            self.assertEqual(exit_code, 0)
            self.assertTrue(
                (root / "output" / "plan_1000001" / "manifests" / "resolved_timeline.json").is_file()
            )

    def test_timeline_command_warns_when_pacing_fallback_is_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan_1000001.json"
            assets_path = root / "output" / "plan_1000001" / "manifests" / "generated_assets.json"
            plan_path.parent.mkdir(parents=True)
            assets_path.parent.mkdir(parents=True)

            plan_path.write_text(
                json.dumps(
                    {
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
                        "narration_segments": [
                            {"segment_id": "segment_001", "narration": "Hello."}
                        ],
                        "visual_beats": [
                            {
                                "beat_id": "beat_001",
                                "segment_id": "segment_001",
                                "prompt": "One",
                                "minimum_duration_frames": 30,
                                "timing_weight": 1,
                            },
                            {
                                "beat_id": "beat_002",
                                "segment_id": "segment_001",
                                "prompt": "Two",
                                "minimum_duration_frames": 30,
                                "timing_weight": 1,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            assets_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.0",
                        "image_assets": [
                            {"beat_id": "beat_001", "file_path": "one.png"},
                            {"beat_id": "beat_002", "file_path": "two.png"},
                        ],
                        "audio_assets": [
                            {
                                "segment_id": "segment_001",
                                "file_path": "one.wav",
                                "sample_rate_hz": 24000,
                                "channels": 1,
                                "duration_samples": 240000,
                            }
                        ],
                        "thumbnail_asset": None,
                    }
                ),
                encoding="utf-8",
            )

            with mock.patch.object(Path, "cwd", return_value=root):
                with mock.patch("builtins.print") as print_mock:
                    exit_code = main(["timeline", "--plan", str(plan_path)])

            self.assertEqual(exit_code, 0)
            self.assertTrue(
                (root / "output" / "plan_1000001" / "manifests" / "resolved_timeline.json").is_file()
            )
            self.assertTrue(
                any("Falling back to uncapped allocation" in str(call.args[0]) for call in print_mock.call_args_list)
            )

    def test_render_command_can_write_segment_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            timeline_path = root / "output" / "plan_1000001" / "manifests" / "resolved_timeline.json"
            timeline_path.parent.mkdir(parents=True)
            timeline_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.0",
                        "video": {
                            "title": "Demo",
                            "video_format": "youtube_long_form",
                            "aspect_ratio": "16:9",
                            "fps": 30,
                            "width": 1920,
                            "height": 1080,
                            "total_frames": 60,
                        },
                        "render": {
                            "image_fit_mode": "cover",
                            "transition": "cut",
                            "video_codec": "libx264",
                            "audio_codec": "aac",
                            "crf": 18,
                            "preset": "medium",
                            "timing_fallback_used": False,
                        },
                        "audio_track": [
                            {
                                "segment_id": "segment_001",
                                "file_path": str(root / "audio" / "segment_001.wav"),
                                "start_frame": 0,
                                "duration_frames": 30,
                            },
                            {
                                "segment_id": "segment_002",
                                "file_path": str(root / "audio" / "segment_002.wav"),
                                "start_frame": 30,
                                "duration_frames": 30,
                            },
                        ],
                        "visual_track": [
                            {
                                "segment_id": "segment_001",
                                "beat_id": "beat_001",
                                "file_path": str(root / "images" / "beat_001.png"),
                                "start_frame": 0,
                                "duration_frames": 10,
                            },
                            {
                                "segment_id": "segment_001",
                                "beat_id": "beat_002",
                                "file_path": str(root / "images" / "beat_002.png"),
                                "start_frame": 10,
                                "duration_frames": 20,
                            },
                            {
                                "segment_id": "segment_002",
                                "beat_id": "beat_003",
                                "file_path": str(root / "images" / "beat_003.png"),
                                "start_frame": 30,
                                "duration_frames": 30,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )

            with mock.patch.object(Path, "cwd", return_value=root):
                with mock.patch("storybeat.cli.render_video") as render_video:
                    exit_code = main(
                        [
                            "render",
                            "--timeline",
                            str(timeline_path),
                            "--segment-dir",
                            str(root / "output" / "plan_1000001" / "segment_rendered"),
                        ]
                    )

            self.assertEqual(exit_code, 0)
            render_video.assert_called_once()
            _, _, output_path = render_video.call_args.args[:3]
            self.assertEqual(output_path, root / "output" / "plan_1000001" / "final_video.mp4")
            self.assertEqual(
                render_video.call_args.kwargs["segment_dir"],
                root / "output" / "plan_1000001" / "segment_rendered",
            )

    def test_images_command_is_not_available(self):
        with self.assertRaises(SystemExit) as exc:
            main(["images", "--plan", "input/plan_1000001.json"])

        self.assertEqual(exc.exception.code, 2)

    def test_vertex_images_command_does_not_require_gemini_api_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan_path = Path(tmp) / "plan.json"
            plan_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.1",
                        "video": {"video_format": "youtube_long_form", "aspect_ratio": "16:9", "fps": 30},
                        "image_generation": {
                            "visual_treatment": "hand_drawn_mascot_storytelling",
                            "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                            "response_modalities": ["IMAGE"],
                            "system_instruction": "Draw.",
                        },
                        "tts_generation": {},
                        "narration_segments": [],
                        "visual_beats": [],
                    }
                ),
                encoding="utf-8",
            )

            with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
                exit_code = main(
                    [
                        "vertex-images",
                        "--plan",
                        str(plan_path),
                        "--output-dir",
                        str(Path(tmp) / "images"),
                        "--assets-manifest",
                        str(Path(tmp) / "manifest.json"),
                    ]
                )

        self.assertEqual(exit_code, 0)

    def test_vertex_thumbnail_only_requires_thumbnail_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan_1000001.json"
            plan_path.parent.mkdir(parents=True)
            plan_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.2-short",
                        "video": {
                            "video_format": "youtube_short",
                            "aspect_ratio": "9:16",
                            "fps": 30,
                            "thumbnail_prompt": "Vertical hook thumbnail with large title space.",
                            "thumbnail_text": "WHY CAN'T I START?",
                        },
                        "image_generation": {
                            "visual_treatment": "hand_drawn_mascot_storytelling",
                            "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                            "response_modalities": ["IMAGE"],
                            "system_instruction": "Draw.",
                        },
                        "tts_generation": {},
                        "narration_segments": [],
                        "visual_beats": [],
                    }
                ),
                encoding="utf-8",
            )
            (plan_path.parent / "style.png").write_bytes(b"png")
            output_path = root / "output" / "plan_1000001" / "images" / "thumbnail.png"

            def _write_thumbnail(*_args, **_kwargs):
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_bytes(b"image")
                return output_path

            with mock.patch.object(Path, "cwd", return_value=root):
                with mock.patch("google.genai.Client", return_value=object()):
                    with mock.patch("storybeat.cli.get_config") as get_config:
                        get_config.return_value = {"project_id": "project", "region": "us-central1"}
                        with mock.patch("storybeat.cli.generate_one_image", side_effect=_write_thumbnail) as generate:
                            exit_code = main(
                                [
                                    "vertex-images",
                                    "--plan",
                                    str(plan_path),
                                    "--thumbnail-only",
                                ]
                            )

            self.assertEqual(exit_code, 0)
            self.assertEqual(generate.call_args.kwargs["text_policy"], "require")
            self.assertEqual(generate.call_args.kwargs["exact_text"], "WHY CAN'T I START?")

    def test_prompt_image_command_writes_to_requested_output_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for reference in MASCOT_REFERENCE_IMAGES:
                reference_path = root / reference.path
                reference_path.parent.mkdir(parents=True, exist_ok=True)
                reference_path.write_bytes(reference.role.encode("utf-8"))
            output_path = root / "output" / "manual_generation" / "manual.png"

            with mock.patch.object(Path, "cwd", return_value=root):
                    with mock.patch("storybeat.cli.get_config") as get_config:
                        get_config.return_value = {
                            "project_id": "project",
                            "region": "us-central1",
                            "bucket_name": "bucket",
                            "reference_prefix": "refs",
                            "jsonl_prefix": "jsonl",
                            "result_prefix": "results",
                            "model_id": "model",
                            "poll_interval": 1,
                            "timeout_hours": 1,
                        }
                    with mock.patch("storybeat.cli.generate_manual_image") as generate:
                        def _write_image(*_args, **_kwargs):
                            output_path.parent.mkdir(parents=True, exist_ok=True)
                            output_path.write_bytes(b"image-bytes")
                            return output_path

                        generate.side_effect = _write_image
                        exit_code = main(
                            [
                                "prompt-image",
                                "--prompt",
                                "A manual scene",
                                "--output",
                                str(output_path),
                            ]
                        )

            self.assertEqual(exit_code, 0)
            self.assertTrue(output_path.is_file())
            self.assertEqual(len(generate.call_args.kwargs["reference_parts"]), 3)
            self.assertEqual(output_path.read_bytes(), b"image-bytes")
            generate.assert_called_once()

    def test_batch_images_command_uses_default_beat_file_in_output_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan_1000001.json"
            plan_path.parent.mkdir(parents=True)
            plan_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.1",
                        "video": {"video_format": "youtube_long_form", "aspect_ratio": "16:9", "fps": 30},
                        "image_generation": {
                            "visual_treatment": "hand_drawn_mascot_storytelling",
                            "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                            "response_modalities": ["IMAGE"],
                            "system_instruction": "Draw.",
                        },
                        "tts_generation": {},
                        "narration_segments": [],
                        "visual_beats": [
                            {
                                "beat_id": "beat_001",
                                "segment_id": "segment_001",
                                "prompt": "one",
                                "minimum_duration_frames": 30,
                                "timing_weight": 1,
                            },
                            {
                                "beat_id": "beat_002",
                                "segment_id": "segment_001",
                                "prompt": "two",
                                "minimum_duration_frames": 30,
                                "timing_weight": 1,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (plan_path.parent / "style.png").write_bytes(b"png")
            beat_file = root / "output" / "plan_1000001" / "beats.txt"
            beat_file.parent.mkdir(parents=True)
            beat_file.write_text("# keep only one\nbeat_002\n", encoding="utf-8")

            with mock.patch.object(Path, "cwd", return_value=root):
                with mock.patch("storybeat.cli.get_config") as get_config:
                    get_config.return_value = {
                        "project_id": "project",
                        "region": "us-central1",
                        "bucket_name": "bucket",
                        "reference_prefix": "refs",
                        "jsonl_prefix": "jsonl",
                        "result_prefix": "results",
                        "model_id": "model",
                        "poll_interval": 1,
                        "timeout_hours": 1,
                    }
                    with mock.patch("storybeat.images._aiplatform") as aiplatform:
                        with mock.patch("storybeat.images._storage") as storage_mod:
                            bucket = mock.Mock()
                            bucket.name = "bucket"
                            storage_mod.Client.return_value.bucket.return_value = bucket
                            with mock.patch("storybeat.cli.ensure_reference_uploaded", return_value="gs://bucket/style.png"):
                                with mock.patch("storybeat.cli.upload_file_to_gcs", return_value="gs://bucket/jsonl/file.jsonl"):
                                    with mock.patch("storybeat.cli.submit_batch_job") as submit_job:
                                        fake_job = mock.Mock()
                                        fake_job.resource_name = "jobs/123"
                                        fake_job.display_name = "storybeat-batch-123"
                                        submit_job.return_value = fake_job
                                        with mock.patch("storybeat.cli.load_assets_manifest", return_value={"image_assets": [], "audio_assets": [], "thumbnail_asset": None}):
                                            with mock.patch("storybeat.cli.save_json"):
                                                exit_code = main(
                                                    [
                                                        "batch-images",
                                                        "--plan",
                                                        str(plan_path),
                                                        "--no-poll",
                                                    ]
                                                )

            self.assertEqual(exit_code, 0)
            get_config.assert_called_once_with()
            submit_job.assert_called_once()
            self.assertTrue(beat_file.is_file())

    def test_audio_command_routes_google_cloud_tts_provider_and_updates_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan_1000001.json"
            plan_path.parent.mkdir(parents=True)
            plan_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.1",
                        "video": {"video_format": "youtube_long_form", "aspect_ratio": "16:9", "fps": 30},
                        "image_generation": {
                            "visual_treatment": "hand_drawn_mascot_storytelling",
                            "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                            "response_modalities": ["IMAGE"],
                            "system_instruction": "Draw.",
                        },
                        "tts_generation": {
                            "provider": "google_cloud_tts",
                            "voice_name": "en-US-Standard-C",
                            "language_code": "en-US",
                            "audio_encoding": "LINEAR16",
                        },
                        "narration_segments": [
                            {"segment_id": "segment_001", "narration": "Hello."}
                        ],
                        "visual_beats": [],
                    }
                ),
                encoding="utf-8",
            )

            with mock.patch.object(Path, "cwd", return_value=root):
                with mock.patch("storybeat.cli.create_google_cloud_tts_client") as client:
                    client.return_value = object()
                    with mock.patch("storybeat.cli.generate_google_cloud_tts_segment") as generate:
                        generate.return_value = (24000, 1, 12000)
                        exit_code = main(["audio", "--plan", str(plan_path)])

            self.assertEqual(exit_code, 0)
            generate.assert_called_once()
            manifest_path = (
                root
                / "output"
                / "plan_1000001"
                / "manifests"
                / "generated_assets.json"
            )
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(
                manifest["audio_assets"],
                [
                    {
                        "segment_id": "segment_001",
                        "file_path": str(
                            root / "output" / "plan_1000001" / "audio" / "segment_001.wav"
                        ),
                        "sample_rate_hz": 24000,
                        "channels": 1,
                        "duration_samples": 12000,
                    }
                ],
            )

    def test_run_command_rejects_placeholder_like_narration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan_1000001.json"
            plan_path.parent.mkdir(parents=True)
            plan_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.1",
                        "video": {"video_format": "youtube_long_form", "aspect_ratio": "16:9", "fps": 30},
                        "image_generation": {
                            "visual_treatment": "hand_drawn_mascot_storytelling",
                            "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                            "response_modalities": ["IMAGE"],
                            "system_instruction": "Draw.",
                        },
                        "tts_generation": {
                            "provider": "google_cloud_tts",
                            "voice_name": "fil-PH-Standard-A",
                            "language_code": "fil-PH",
                            "audio_encoding": "LINEAR16",
                        },
                        "narration_segments": [
                            {"segment_id": "segment_001", "narration": "worker_1 keeps walking."}
                        ],
                        "visual_beats": [
                            {
                                "beat_id": "beat_001",
                                "segment_id": "segment_001",
                                "prompt": "worker_1 walking steadily.",
                                "minimum_duration_frames": 10,
                                "timing_weight": 1,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            with mock.patch.object(Path, "cwd", return_value=root):
                with self.assertRaisesRegex(SystemExit, "placeholder-like text"):
                    main(["run", "--plan", str(plan_path)])

    def test_run_command_defaults_to_batch_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan_1000001.json"
            plan_path.parent.mkdir(parents=True)
            plan_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.1",
                        "video": {"video_format": "youtube_long_form", "aspect_ratio": "16:9", "fps": 30},
                        "image_generation": {
                            "visual_treatment": "hand_drawn_mascot_storytelling",
                            "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                            "response_modalities": ["IMAGE"],
                            "system_instruction": "Draw.",
                        },
                        "tts_generation": {
                            "provider": "google_cloud_tts",
                            "voice_name": "fil-PH-Standard-A",
                            "language_code": "fil-PH",
                            "audio_encoding": "LINEAR16",
                        },
                        "narration_segments": [
                            {"segment_id": "segment_001", "narration": "Hello."}
                        ],
                        "visual_beats": [],
                    }
                ),
                encoding="utf-8",
            )

            with mock.patch.object(Path, "cwd", return_value=root):
                with mock.patch("storybeat.cli.run_batch_images") as run_batch, mock.patch(
                    "storybeat.cli.run_vertex_images"
                ) as run_vertex, mock.patch("storybeat.cli.run_audio") as run_audio, mock.patch(
                    "storybeat.cli.run_timeline"
                ) as run_timeline:
                    exit_code = main(["run", "--plan", str(plan_path)])

            self.assertEqual(exit_code, 0)
            run_batch.assert_called_once()
            run_vertex.assert_not_called()
            run_audio.assert_called_once()
            run_timeline.assert_called_once()

    def test_run_command_retries_missing_batch_images_with_vertex(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan_1000001.json"
            assets_path = root / "output" / "plan_1000001" / "manifests" / "generated_assets.json"
            plan_path.parent.mkdir(parents=True)
            assets_path.parent.mkdir(parents=True)
            plan_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.1",
                        "video": {"video_format": "youtube_long_form", "aspect_ratio": "16:9", "fps": 30},
                        "image_generation": {
                            "visual_treatment": "hand_drawn_mascot_storytelling",
                            "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                            "response_modalities": ["IMAGE"],
                            "system_instruction": "Draw.",
                        },
                        "tts_generation": {
                            "provider": "google_cloud_tts",
                            "voice_name": "fil-PH-Standard-A",
                            "language_code": "fil-PH",
                            "audio_encoding": "LINEAR16",
                        },
                        "narration_segments": [{"segment_id": "segment_001", "narration": "Hello."}],
                        "visual_beats": [
                            {
                                "beat_id": "beat_001",
                                "segment_id": "segment_001",
                                "prompt": "One",
                                "minimum_duration_frames": 10,
                                "timing_weight": 1,
                            },
                            {
                                "beat_id": "beat_002",
                                "segment_id": "segment_001",
                                "prompt": "Two",
                                "minimum_duration_frames": 10,
                                "timing_weight": 1,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            assets_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.0",
                        "image_assets": [{"beat_id": "beat_001", "file_path": "one.png"}],
                        "audio_assets": [],
                        "thumbnail_asset": None,
                    }
                ),
                encoding="utf-8",
            )

            with mock.patch.object(Path, "cwd", return_value=root):
                with mock.patch("storybeat.cli.run_batch_images") as run_batch, mock.patch(
                    "storybeat.cli.run_vertex_images"
                ) as run_vertex, mock.patch("storybeat.cli.run_audio") as run_audio, mock.patch(
                    "storybeat.cli.run_timeline"
                ) as run_timeline:
                    exit_code = main(["run", "--plan", str(plan_path)])

            self.assertEqual(exit_code, 0)
            run_batch.assert_called_once()
            run_vertex.assert_called_once()
            self.assertEqual(run_vertex.call_args.args[0].beat_id, "beat_002")
            self.assertFalse(run_vertex.call_args.args[0].generate_thumbnail)
            run_audio.assert_called_once()
            run_timeline.assert_called_once()

    def test_run_command_can_disable_missing_image_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan_1000001.json"
            assets_path = root / "output" / "plan_1000001" / "manifests" / "generated_assets.json"
            plan_path.parent.mkdir(parents=True)
            assets_path.parent.mkdir(parents=True)
            plan_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.1",
                        "video": {"video_format": "youtube_long_form", "aspect_ratio": "16:9", "fps": 30},
                        "image_generation": {
                            "visual_treatment": "hand_drawn_mascot_storytelling",
                            "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                            "response_modalities": ["IMAGE"],
                            "system_instruction": "Draw.",
                        },
                        "tts_generation": {
                            "provider": "google_cloud_tts",
                            "voice_name": "fil-PH-Standard-A",
                            "language_code": "fil-PH",
                            "audio_encoding": "LINEAR16",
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
                ),
                encoding="utf-8",
            )
            assets_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.0",
                        "image_assets": [],
                        "audio_assets": [],
                        "thumbnail_asset": None,
                    }
                ),
                encoding="utf-8",
            )

            with mock.patch.object(Path, "cwd", return_value=root):
                with mock.patch("storybeat.cli.run_batch_images"), mock.patch(
                    "storybeat.cli.run_vertex_images"
                ) as run_vertex, mock.patch("storybeat.cli.run_audio"), mock.patch(
                    "storybeat.cli.run_timeline"
                ):
                    exit_code = main(["run", "--plan", str(plan_path), "--no-retry-missing-images"])

            self.assertEqual(exit_code, 0)
            run_vertex.assert_not_called()

    def test_run_command_backs_off_after_resource_exhausted_missing_image_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan_1000001.json"
            assets_path = root / "output" / "plan_1000001" / "manifests" / "generated_assets.json"
            plan_path.parent.mkdir(parents=True)
            assets_path.parent.mkdir(parents=True)
            plan_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.1",
                        "video": {"video_format": "youtube_long_form", "aspect_ratio": "16:9", "fps": 30},
                        "image_generation": {
                            "visual_treatment": "hand_drawn_mascot_storytelling",
                            "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                            "response_modalities": ["IMAGE"],
                            "system_instruction": "Draw.",
                        },
                        "tts_generation": {
                            "provider": "google_cloud_tts",
                            "voice_name": "fil-PH-Standard-A",
                            "language_code": "fil-PH",
                            "audio_encoding": "LINEAR16",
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
                ),
                encoding="utf-8",
            )
            assets_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.0",
                        "image_assets": [],
                        "audio_assets": [],
                        "thumbnail_asset": None,
                    }
                ),
                encoding="utf-8",
            )

            with mock.patch.object(Path, "cwd", return_value=root):
                with mock.patch("storybeat.cli.run_batch_images"), mock.patch(
                    "storybeat.cli.run_vertex_images",
                    side_effect=[Exception("429 RESOURCE_EXHAUSTED"), None],
                ) as run_vertex, mock.patch("storybeat.cli.run_audio"), mock.patch(
                    "storybeat.cli.run_timeline"
                ), mock.patch("storybeat.cli.time.sleep") as sleep:
                    exit_code = main(
                        [
                            "run",
                            "--plan",
                            str(plan_path),
                            "--missing-image-retry-delay-seconds",
                            "1",
                        ]
                    )

            self.assertEqual(exit_code, 0)
            self.assertEqual(run_vertex.call_count, 2)
            sleep.assert_called_once_with(1)

    def test_run_command_does_not_back_off_after_non_retryable_missing_image_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan_1000001.json"
            assets_path = root / "output" / "plan_1000001" / "manifests" / "generated_assets.json"
            plan_path.parent.mkdir(parents=True)
            assets_path.parent.mkdir(parents=True)
            plan_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.1",
                        "video": {"video_format": "youtube_long_form", "aspect_ratio": "16:9", "fps": 30},
                        "image_generation": {
                            "visual_treatment": "hand_drawn_mascot_storytelling",
                            "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                            "response_modalities": ["IMAGE"],
                            "system_instruction": "Draw.",
                        },
                        "tts_generation": {
                            "provider": "google_cloud_tts",
                            "voice_name": "fil-PH-Standard-A",
                            "language_code": "fil-PH",
                            "audio_encoding": "LINEAR16",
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
                ),
                encoding="utf-8",
            )
            assets_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.0",
                        "image_assets": [],
                        "audio_assets": [],
                        "thumbnail_asset": None,
                    }
                ),
                encoding="utf-8",
            )

            with mock.patch.object(Path, "cwd", return_value=root):
                with mock.patch("storybeat.cli.run_batch_images"), mock.patch(
                    "storybeat.cli.run_vertex_images",
                    side_effect=Exception("invalid prompt"),
                ) as run_vertex, mock.patch("storybeat.cli.time.sleep") as sleep:
                    with self.assertRaisesRegex(Exception, "invalid prompt"):
                        main(["run", "--plan", str(plan_path)])

            self.assertEqual(run_vertex.call_count, 1)
            sleep.assert_not_called()

    def test_run_command_can_use_vertex_images_explicitly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan_1000001.json"
            plan_path.parent.mkdir(parents=True)
            plan_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.1",
                        "video": {"video_format": "youtube_long_form", "aspect_ratio": "16:9", "fps": 30},
                        "image_generation": {
                            "visual_treatment": "hand_drawn_mascot_storytelling",
                            "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                            "response_modalities": ["IMAGE"],
                            "system_instruction": "Draw.",
                        },
                        "tts_generation": {
                            "provider": "google_cloud_tts",
                            "voice_name": "fil-PH-Standard-A",
                            "language_code": "fil-PH",
                            "audio_encoding": "LINEAR16",
                        },
                        "narration_segments": [
                            {"segment_id": "segment_001", "narration": "Hello."}
                        ],
                        "visual_beats": [],
                    }
                ),
                encoding="utf-8",
            )

            with mock.patch.object(Path, "cwd", return_value=root):
                with mock.patch("storybeat.cli.run_batch_images") as run_batch, mock.patch(
                    "storybeat.cli.run_vertex_images"
                ) as run_vertex, mock.patch("storybeat.cli.run_audio") as run_audio, mock.patch(
                    "storybeat.cli.run_timeline"
                ) as run_timeline:
                    exit_code = main(["run", "--plan", str(plan_path), "--image-mode", "vertex"])

            self.assertEqual(exit_code, 0)
            run_vertex.assert_called_once()
            run_batch.assert_not_called()
            run_audio.assert_called_once()
            run_timeline.assert_called_once()

    def test_run_command_with_video_output_passes_default_segment_dir_to_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan_1000001.json"
            plan_path.parent.mkdir(parents=True)
            plan_path.write_text(
                json.dumps(
                    {
                        "schema_version": "5.1",
                        "video": {"video_format": "youtube_long_form", "aspect_ratio": "16:9", "fps": 30},
                        "image_generation": {
                            "visual_treatment": "hand_drawn_mascot_storytelling",
                            "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                            "response_modalities": ["IMAGE"],
                            "system_instruction": "Draw.",
                        },
                        "tts_generation": {
                            "provider": "google_cloud_tts",
                            "voice_name": "fil-PH-Standard-A",
                            "language_code": "fil-PH",
                            "audio_encoding": "LINEAR16",
                        },
                        "narration_segments": [{"segment_id": "segment_001", "narration": "Hello."}],
                        "visual_beats": [],
                    }
                ),
                encoding="utf-8",
            )
            video_output = root / "output" / "plan_1000001" / "final_video.mp4"

            with mock.patch.object(Path, "cwd", return_value=root):
                with mock.patch("storybeat.cli.run_batch_images"), mock.patch(
                    "storybeat.cli.run_audio"
                ), mock.patch("storybeat.cli.run_timeline"), mock.patch("storybeat.cli.load_json", return_value={}):
                    with mock.patch("storybeat.cli.render_video") as render_video:
                        exit_code = main(["run", "--plan", str(plan_path), "--video-output", str(video_output)])

            self.assertEqual(exit_code, 0)
            render_video.assert_called_once()
            self.assertIsNone(render_video.call_args.kwargs["segment_dir"])


if __name__ == "__main__":
    unittest.main()
