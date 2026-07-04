import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from storybeat.audio import (
    build_google_cloud_tts_request,
    build_tts_prompt,
    parse_audio_mime_type,
    resolve_google_cloud_tts_settings,
)
from storybeat.images import (
    build_image_prompt,
    generate_manual_image,
    generate_one_image,
    get_config,
    negative_prompt_for_text_policy,
)
from storybeat.io import load_json, resolve_reference_path
from storybeat.manifest import (
    load_assets_manifest,
    set_audio_asset,
    set_image_asset,
)
from storybeat.plans import validate_plan
from storybeat.references import FIXED_PACK_PREAMBLE, MASCOT_REFERENCE_IMAGES
from storybeat.render import assert_continuous
from storybeat.timeline import allocate_frames, duration_frames, resolve_timeline


class StorybeatCoreTest(unittest.TestCase):
    def test_manifest_defaults_and_asset_replacement_are_stable(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest_path = Path(tmp) / "generated_assets.json"

            manifest = load_assets_manifest(manifest_path)
            self.assertEqual(
                manifest,
                {
                    "schema_version": "5.0",
                    "image_assets": [],
                    "audio_assets": [],
                    "thumbnail_asset": None,
                },
            )

            set_image_asset(manifest, "beat_002", "old.png")
            set_image_asset(manifest, "beat_001", "one.png")
            set_image_asset(manifest, "beat_002", "two.png")
            self.assertEqual(
                manifest["image_assets"],
                [
                    {"beat_id": "beat_001", "file_path": "one.png"},
                    {"beat_id": "beat_002", "file_path": "two.png"},
                ],
            )

            set_audio_asset(
                manifest,
                segment_id="segment_002",
                file_path="old.wav",
                sample_rate_hz=24000,
                channels=1,
                duration_samples=100,
            )
            set_audio_asset(
                manifest,
                segment_id="segment_001",
                file_path="one.wav",
                sample_rate_hz=24000,
                channels=1,
                duration_samples=200,
            )
            set_audio_asset(
                manifest,
                segment_id="segment_002",
                file_path="two.wav",
                sample_rate_hz=24000,
                channels=1,
                duration_samples=300,
            )
            self.assertEqual(
                manifest["audio_assets"],
                [
                    {
                        "segment_id": "segment_001",
                        "file_path": "one.wav",
                        "sample_rate_hz": 24000,
                        "channels": 1,
                        "duration_samples": 200,
                    },
                    {
                        "segment_id": "segment_002",
                        "file_path": "two.wav",
                        "sample_rate_hz": 24000,
                        "channels": 1,
                        "duration_samples": 300,
                    },
                ],
            )

    def test_load_json_and_reference_path_errors_are_actionable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "plans" / "plan.json"
            reference_path = root / "plans" / "references" / "style.png"
            reference_path.parent.mkdir(parents=True)
            reference_path.write_bytes(b"png")
            plan_path.write_text(json.dumps({"ok": True}), encoding="utf-8")

            self.assertEqual(load_json(plan_path), {"ok": True})
            self.assertEqual(
                resolve_reference_path(plan_path, "references/style.png"),
                reference_path,
            )

            with self.assertRaisesRegex(SystemExit, "Invalid JSON"):
                bad_path = root / "bad.json"
                bad_path.write_text("{", encoding="utf-8")
                load_json(bad_path)

            with self.assertRaisesRegex(SystemExit, "Reference image not found"):
                resolve_reference_path(plan_path, "missing.png")

    def test_audio_prompt_and_mime_parsing(self):
        self.assertEqual(parse_audio_mime_type("audio/L16;rate=22050"), (16, 22050))
        self.assertEqual(parse_audio_mime_type("audio/wav"), (16, 24000))
        prompt = build_tts_prompt("Slow and clear.", "Hello world.")
        self.assertIn("Slow and clear.", prompt)
        self.assertIn("Hello world.", prompt)

    def test_google_cloud_tts_settings_merge_defaults_presets_and_segment_metadata(self):
        tts_config = {
            "provider": "google_cloud_tts",
            "voice_name": "fil-PH-Standard-A",
            "language_code": "fil-PH",
            "audio_encoding": "LINEAR16",
            "tts_style_preset": "calm",
            "speaking_rate": 1.0,
            "effects_profile_id": ["wearable-class-device"],
        }
        segment = {
            "segment_id": "segment_001",
            "narration": "Hello.",
            "metadata": {
                "tts_style_preset": "urgent",
                "voice_over_language": "en-US",
                "pitch": 0.5,
            },
        }

        with mock.patch.dict("storybeat.audio.os.environ", {}, clear=True):
            settings = resolve_google_cloud_tts_settings(tts_config, segment)

        self.assertEqual(settings["voice_name"], "fil-PH-Standard-A")
        self.assertEqual(settings["language_code"], "en-US")
        self.assertEqual(settings["audio_encoding"], "LINEAR16")
        self.assertEqual(settings["speaking_rate"], 1.08)
        self.assertEqual(settings["pitch"], 0.5)
        self.assertEqual(settings["volume_gain_db"], 0.8)
        self.assertEqual(settings["effects_profile_id"], ["wearable-class-device"])

    def test_google_cloud_tts_env_overrides_plan_and_segment_values(self):
        tts_config = {
            "provider": "google_cloud_tts",
            "voice_name": "plan-voice",
            "language_code": "plan-lang",
            "audio_encoding": "LINEAR16",
        }
        segment = {
            "segment_id": "segment_001",
            "narration": "Hello.",
            "metadata": {
                "voice_name": "metadata-voice",
                "voice_over_language": "metadata-lang",
            },
        }

        with mock.patch.dict(
            "storybeat.audio.os.environ",
            {"TTS_VOICE_NAME": "env-voice", "TTS_LANGUAGE_CODE": "env-lang"},
            clear=True,
        ):
            settings = resolve_google_cloud_tts_settings(tts_config, segment)

        self.assertEqual(settings["voice_name"], "env-voice")
        self.assertEqual(settings["language_code"], "env-lang")

    def test_batch_model_uses_batch_model_id(self):
        with mock.patch.dict(
            "storybeat.images.os.environ",
            {
                "REALTIME_MODEL_ID": "env-realtime-model",
                "BATCH_MODEL_ID": "env-batch-model",
                "GCP_PROJECT_ID": "env-project",
                "GCS_BUCKET_NAME": "env-bucket",
            },
            clear=True,
        ):
            config = get_config()

        self.assertEqual(config["model_id"], "env-batch-model")
        self.assertEqual(config["project_id"], "env-project")
        self.assertEqual(config["bucket_name"], "env-bucket")

    def test_batch_model_requires_batch_model_id(self):
        with mock.patch.dict("storybeat.images.os.environ", {}, clear=True):
            with self.assertRaisesRegex(SystemExit, "BATCH_MODEL_ID must be set"):
                get_config()

    def test_batch_config_requires_cloud_project_and_bucket(self):
        with mock.patch.dict(
            "storybeat.images.os.environ",
            {"BATCH_MODEL_ID": "env-batch-model"},
            clear=True,
        ):
            with self.assertRaisesRegex(SystemExit, "GCP_PROJECT_ID must be set"):
                get_config()

        with mock.patch.dict(
            "storybeat.images.os.environ",
            {"BATCH_MODEL_ID": "env-batch-model", "GCP_PROJECT_ID": "env-project"},
            clear=True,
        ):
            with self.assertRaisesRegex(SystemExit, "GCS_BUCKET_NAME must be set"):
                get_config()

    def test_generate_one_image_uses_realtime_model_id(self):
        captured = {}

        class FakeModels:
            def generate_content_stream(self, *, model, contents, config):
                captured["model"] = model
                yield type(
                    "Chunk",
                    (),
                    {
                        "parts": [
                            type(
                                "Part",
                                (),
                                {
                                    "inline_data": type(
                                        "InlineData",
                                        (),
                                        {"data": b"png", "mime_type": "image/png"},
                                    )(),
                                    "text": None,
                                },
                            )()
                        ]
                    },
                )()

        class FakeClient:
            models = FakeModels()

        plan = {
            "video": {
                "aspect_ratio": "16:9",
                "title": "Demo",
                "description": "Demo",
                "tags": ["demo", "test", "storybeat", "planning", "video"],
                "thumbnail_prompt": "One calm desk scene with a phone.",
                "thumbnail_text": "DEMO",
            },
            "image_generation": {
                "visual_treatment": "hand_drawn_mascot_storytelling",
                "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                "model": "plan-image-model",
                "response_modalities": ["IMAGE"],
                "system_instruction": "Draw.",
            },
        }

        with tempfile.TemporaryDirectory() as tmp:
            output_base = Path(tmp) / "image"
            from google.genai import types

            with mock.patch.dict("storybeat.images.os.environ", {"REALTIME_MODEL_ID": "env-realtime-model"}, clear=True):
                with mock.patch("storybeat.images.build_image_config", return_value=object()):
                    result = generate_one_image(
                        FakeClient(),
                        plan=plan,
                        reference_parts=[
                            types.Part.from_text(text="identity"),
                            types.Part.from_text(text="pose"),
                            types.Part.from_text(text="grammar"),
                        ],
                        prompt="Scene",
                        output_base=output_base,
                    )
                    self.assertTrue(result.is_file())

        self.assertEqual(captured["model"], "env-realtime-model")

    def test_generate_one_image_sends_reference_parts_before_prompt_in_order(self):
        captured = {}

        class FakeModels:
            def generate_content_stream(self, *, model, contents, config):
                captured["parts"] = contents[0].parts
                yield type(
                    "Chunk",
                    (),
                    {
                        "parts": [
                            type(
                                "Part",
                                (),
                                {
                                    "inline_data": type(
                                        "InlineData",
                                        (),
                                        {"data": b"png", "mime_type": "image/png"},
                                    )(),
                                    "text": None,
                                },
                            )()
                        ]
                    },
                )()

        class FakeClient:
            models = FakeModels()

        plan = {
            "video": {
                "aspect_ratio": "9:16",
                "title": "Demo",
                "description": "Demo",
                "tags": ["demo"],
                "thumbnail_prompt": "One blank scene.",
                "thumbnail_text": "DEMO",
            },
            "image_generation": {
                "visual_treatment": "hand_drawn_mascot_storytelling",
                "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                "response_modalities": ["IMAGE"],
                "system_instruction": "Draw.",
            },
        }

        with tempfile.TemporaryDirectory() as tmp:
            output_base = Path(tmp) / "image"
            from google.genai import types

            references = [
                types.Part.from_text(text="identity"),
                types.Part.from_text(text="pose"),
                types.Part.from_text(text="grammar"),
            ]
            with mock.patch.dict("storybeat.images.os.environ", {"REALTIME_MODEL_ID": "env-realtime-model"}, clear=True):
                with mock.patch("storybeat.images.build_image_config", return_value=object()):
                    result = generate_one_image(
                        FakeClient(),
                        plan=plan,
                        reference_parts=references,
                        prompt="Scene",
                        output_base=output_base,
                    )
                    self.assertTrue(result.is_file())

        self.assertEqual(captured["parts"][:3], references)
        prompt_text = captured["parts"][3].text
        self.assertIn("Use all three attached images together as one permanent visual-brand reference pack.", prompt_text)
        self.assertEqual(
            prompt_text.count("Use all three attached images together as one permanent visual-brand reference pack."),
            1,
        )
        self.assertIn("Exact readable scene text, when required, comes only from this beat's text field and prompt.", prompt_text)
        self.assertIn("Scene: Scene", prompt_text)

    def test_generate_one_image_requires_realtime_model_id(self):
        class FakeClient:
            models = object()

        plan = {
            "video": {
                "aspect_ratio": "16:9",
                "title": "Demo",
                "description": "Demo",
                "tags": ["demo", "test", "storybeat", "planning", "video"],
                "thumbnail_prompt": "One calm desk scene with a phone.",
                "thumbnail_text": "DEMO",
            },
            "image_generation": {
                "visual_treatment": "hand_drawn_mascot_storytelling",
                "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                "model": "plan-image-model",
                "response_modalities": ["IMAGE"],
                "system_instruction": "Draw.",
            },
        }

        with tempfile.TemporaryDirectory() as tmp:
            output_base = Path(tmp) / "image"
            from google.genai import types

            with mock.patch.dict("storybeat.images.os.environ", {}, clear=True):
                with mock.patch("storybeat.images.build_image_config", return_value=object()):
                    with self.assertRaisesRegex(SystemExit, "REALTIME_MODEL_ID must be set"):
                        generate_one_image(
                            FakeClient(),
                            plan=plan,
                            reference_parts=[
                                types.Part.from_text(text="identity"),
                                types.Part.from_text(text="pose"),
                                types.Part.from_text(text="grammar"),
                            ],
                            prompt="Scene",
                            output_base=output_base,
                        )

    def test_build_image_prompt_forbids_text_by_default(self):
        prompt = build_image_prompt("A blank notebook on a desk.")

        self.assertIn("Do not include written text", prompt)
        self.assertIn("Scene: A blank notebook on a desk.", prompt)

    def test_build_image_prompt_allows_intentional_text(self):
        prompt = build_image_prompt(
            "A notebook with one large hand-lettered phrase.",
            text_policy="allow",
        )

        self.assertNotIn("Do not include written text", prompt)
        self.assertIn("Intentional short readable text is allowed", prompt)
        self.assertIn("Avoid accidental labels", prompt)

    def test_build_image_prompt_requires_exact_text(self):
        prompt = build_image_prompt(
            "A hook thumbnail with large lettering.",
            text_policy="require",
            exact_text="WHY CAN'T I START?",
        )

        self.assertIn("Must include this exact readable text: WHY CAN'T I START?", prompt)
        self.assertIn("Preserve spelling exactly", prompt)

    def test_negative_prompt_keeps_text_bans_only_when_text_is_forbidden(self):
        negative = "blurry, text, captions, logos, UI"

        self.assertEqual(negative_prompt_for_text_policy(negative, "forbid"), negative)
        self.assertEqual(
            negative_prompt_for_text_policy(negative, "require"),
            "blurry, logos, UI",
        )

    def test_generate_manual_image_uses_manual_realtime_model_id(self):
        captured = {}

        class FakeModels:
            def generate_content_stream(self, *, model, contents, config):
                captured["model"] = model
                captured["parts"] = contents[0].parts
                yield type(
                    "Chunk",
                    (),
                    {
                        "parts": [
                            type(
                                "Part",
                                (),
                                {
                                    "inline_data": type(
                                        "InlineData",
                                        (),
                                        {"data": b"png", "mime_type": "image/png"},
                                    )(),
                                    "text": None,
                                },
                            )()
                        ]
                    },
                )()

        class FakeClient:
            models = FakeModels()

        with tempfile.TemporaryDirectory() as tmp:
            output_path = Path(tmp) / "manual.png"
            from google.genai import types
            references = [
                types.Part.from_text(text="identity"),
                types.Part.from_text(text="pose"),
                types.Part.from_text(text="grammar"),
            ]

            with mock.patch.dict(
                "storybeat.images.os.environ",
                {"MANUAL_REALTIME_MODEL_ID": "env-manual-model"},
                clear=True,
            ):
                with mock.patch("storybeat.images.build_manual_image_config", return_value=object()):
                    result = generate_manual_image(
                        FakeClient(),
                        reference_parts=references,
                        prompt="Scene",
                        output_path=output_path,
                    )
                    self.assertTrue(result.is_file())

        self.assertEqual(captured["model"], "env-manual-model")
        self.assertEqual(captured["parts"][:3], references)
        prompt_text = captured["parts"][3].text
        self.assertIn(FIXED_PACK_PREAMBLE, prompt_text)
        self.assertIn("Scene: Scene", prompt_text)

    def test_generate_manual_image_requires_manual_realtime_model_id(self):
        class FakeClient:
            models = object()

        with tempfile.TemporaryDirectory() as tmp:
            output_path = Path(tmp) / "manual.png"
            from google.genai import types

            with mock.patch.dict("storybeat.images.os.environ", {}, clear=True):
                with self.assertRaisesRegex(SystemExit, "MANUAL_REALTIME_MODEL_ID must be set"):
                    generate_manual_image(
                        FakeClient(),
                        reference_parts=[
                            types.Part.from_text(text="identity"),
                            types.Part.from_text(text="pose"),
                            types.Part.from_text(text="grammar"),
                        ],
                        prompt="Scene",
                        output_path=output_path,
                    )

    def test_google_cloud_tts_request_uses_ssml_when_enabled(self):
        tts_config = {
            "provider": "google_cloud_tts",
            "voice_name": "en-US-Standard-C",
            "language_code": "en-US",
            "audio_encoding": "LINEAR16",
        }
        segment = {
            "segment_id": "segment_001",
            "narration": "This text is ignored.",
            "metadata": {
                "tts_input_mode": "ssml",
                "tts_ssml": "<speak>Hello<break time='250ms'/>world.</speak>",
                "speaking_rate": 0.9,
            },
        }

        with mock.patch.dict("storybeat.audio.os.environ", {}, clear=True):
            request = build_google_cloud_tts_request(tts_config, segment)

        self.assertEqual(
            request["input"],
            {"ssml": "<speak>Hello<break time='250ms'/>world.</speak>"},
        )
        self.assertEqual(
            request["voice"],
            {"language_code": "en-US", "name": "en-US-Standard-C"},
        )
        self.assertEqual(request["audio_config"]["audio_encoding"], "LINEAR16")
        self.assertEqual(request["audio_config"]["speaking_rate"], 0.9)

    def test_timeline_math_and_resolution(self):
        self.assertEqual(duration_frames(24000, 24000, 30), 30)
        beats = [
            {"beat_id": "beat_001", "minimum_duration_frames": 10, "timing_weight": 1},
            {"beat_id": "beat_002", "minimum_duration_frames": 10, "timing_weight": 3},
        ]
        self.assertEqual(allocate_frames(40, beats), [15, 25])

        plan = {
            "video": {
                "title": "Demo",
                "video_format": "youtube_long_form",
                "aspect_ratio": "16:9",
                "fps": 30,
                "description": "Demo",
                "tags": ["demo", "test", "storybeat", "planning", "video"],
                "thumbnail_prompt": "One calm desk scene with a phone.",
            },
            "narration_segments": [
                {"segment_id": "segment_001", "narration": "Hello."},
            ],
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
                    "timing_weight": 3,
                },
            ],
        }
        assets = {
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
                    "duration_samples": 32000,
                }
            ],
        }

        timeline = resolve_timeline(plan, assets)
        self.assertEqual(timeline["video"]["total_frames"], 40)
        self.assertEqual(
            [item["duration_frames"] for item in timeline["visual_track"]],
            [15, 25],
        )

    def test_allocate_frames_respects_three_second_cap(self):
        beats = [
            {"beat_id": "beat_001", "minimum_duration_frames": 24, "timing_weight": 1},
            {"beat_id": "beat_002", "minimum_duration_frames": 24, "timing_weight": 1},
            {"beat_id": "beat_003", "minimum_duration_frames": 24, "timing_weight": 1},
            {"beat_id": "beat_004", "minimum_duration_frames": 24, "timing_weight": 1},
        ]

        allocated = allocate_frames(300, beats, max_beat_frames=90)

        self.assertEqual(sum(allocated), 300)
        self.assertTrue(all(value <= 90 for value in allocated))

    def test_allocate_frames_rejects_segments_that_cannot_fit_three_second_cap(self):
        beats = [
            {"beat_id": "beat_001", "minimum_duration_frames": 30, "timing_weight": 1},
            {"beat_id": "beat_002", "minimum_duration_frames": 30, "timing_weight": 1},
        ]

        with self.assertRaisesRegex(ValueError, "cannot fit within the 90-frame cap"):
            allocate_frames(220, beats, max_beat_frames=90)

    def test_resolve_timeline_caps_visual_holds_at_three_seconds(self):
        plan = {
            "video": {
                "title": "Demo",
                "video_format": "youtube_long_form",
                "aspect_ratio": "16:9",
                "fps": 30,
                "description": "Demo",
                "tags": ["demo", "test", "storybeat", "planning", "video"],
                "thumbnail_prompt": "One calm desk scene with a phone.",
            },
            "narration_segments": [
                {"segment_id": "segment_001", "narration": "Hello."},
            ],
            "visual_beats": [
                {
                    "beat_id": "beat_001",
                    "segment_id": "segment_001",
                    "prompt": "One",
                    "minimum_duration_frames": 24,
                    "timing_weight": 1,
                },
                {
                    "beat_id": "beat_002",
                    "segment_id": "segment_001",
                    "prompt": "Two",
                    "minimum_duration_frames": 24,
                    "timing_weight": 1,
                },
                {
                    "beat_id": "beat_003",
                    "segment_id": "segment_001",
                    "prompt": "Three",
                    "minimum_duration_frames": 24,
                    "timing_weight": 1,
                },
                {
                    "beat_id": "beat_004",
                    "segment_id": "segment_001",
                    "prompt": "Four",
                    "minimum_duration_frames": 24,
                    "timing_weight": 1,
                },
            ],
        }
        assets = {
            "image_assets": [
                {"beat_id": "beat_001", "file_path": "one.png"},
                {"beat_id": "beat_002", "file_path": "two.png"},
                {"beat_id": "beat_003", "file_path": "three.png"},
                {"beat_id": "beat_004", "file_path": "four.png"},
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
        }

        timeline = resolve_timeline(plan, assets)

        self.assertTrue(all(item["duration_frames"] <= 90 for item in timeline["visual_track"]))
        self.assertFalse(timeline["render"]["timing_fallback_used"])

    def test_resolve_timeline_rejects_segments_that_cannot_fit_three_second_cap(self):
        plan = {
            "video": {
                "title": "Demo",
                "video_format": "youtube_long_form",
                "aspect_ratio": "16:9",
                "fps": 30,
                "description": "Demo",
                "tags": ["demo", "test", "storybeat", "planning", "video"],
                "thumbnail_prompt": "One calm desk scene with a phone.",
            },
            "narration_segments": [
                {"segment_id": "segment_001", "narration": "Hello."},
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
        assets = {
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
        }

        with self.assertRaisesRegex(SystemExit, "cannot fit within the 90-frame cap"):
            resolve_timeline(plan, assets)

    def test_render_track_continuity_validation(self):
        assert_continuous(
            [
                {"start_frame": 0, "duration_frames": 10},
                {"start_frame": 10, "duration_frames": 5},
            ],
            "visual_track",
        )

        with self.assertRaisesRegex(SystemExit, "not continuous"):
            assert_continuous(
                [
                    {"start_frame": 0, "duration_frames": 10},
                    {"start_frame": 11, "duration_frames": 5},
                ],
                "visual_track",
            )

    def test_validate_plan_rejects_placeholder_like_narration(self):
        plan = {
            "schema_version": "5.1",
            "video": {
                "title": "Demo",
                "video_format": "youtube_long_form",
                "aspect_ratio": "16:9",
                "fps": 30,
                "description": "Demo",
                "tags": ["demo", "test", "storybeat", "planning", "video"],
                "thumbnail_prompt": "One calm desk scene with a phone.",
            },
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

        with self.assertRaisesRegex(SystemExit, "placeholder-like text"):
            validate_plan(plan)

    def test_validate_plan_rejects_marker_like_visual_prompts(self):
        plan = self._minimal_valid_plan_with_prompt("worker_1 walking steadily.")

        with self.assertRaisesRegex(SystemExit, "internal marker-like text"):
            validate_plan(plan)

    def test_validate_plan_requires_non_empty_fields_and_tags(self):
        plan = self._minimal_valid_plan_with_prompt("One calm desk scene with no text.")
        plan["video"]["description"] = ""
        plan["video"]["tags"] = ["productivity", "habits", "focus"]

        validate_plan(plan)

    def test_validate_plan_requires_supported_video_format(self):
        plan = self._minimal_valid_plan_with_prompt("One calm desk scene with no text.")
        plan["video"]["video_format"] = "youtube_podcast"

        with self.assertRaisesRegex(SystemExit, "youtube_long_form, youtube_short"):
            validate_plan(plan)

    def test_validate_plan_rejects_compound_visual_prompts(self):
        plan = {
            "schema_version": "5.1",
            "video": {
                "title": "Demo",
                "video_format": "youtube_long_form",
                "aspect_ratio": "16:9",
                "fps": 30,
                "description": "Demo",
                "tags": ["demo", "test", "storybeat", "planning", "video"],
                "thumbnail_prompt": "A phone, a snack, or a video on one desk",
                "thumbnail_text": "DEMO",
            },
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
                {"segment_id": "segment_001", "narration": "A calm line."}
            ],
            "visual_beats": [
                {
                    "beat_id": "beat_001",
                    "segment_id": "segment_001",
                    "prompt": "A phone, a snack, or a video on one desk",
                    "minimum_duration_frames": 10,
                    "timing_weight": 1,
                }
            ],
        }

        with self.assertRaisesRegex(SystemExit, "multiple alternative visual targets: 'A phone, a snack, or a video'"):
            validate_plan(plan)

    def test_validate_plan_allows_compound_visual_beat_prompts(self):
        plan = self._minimal_valid_plan_with_prompt(
            "A phone, a snack, or a video on one desk with no text."
        )

        validate_plan(plan)

    def test_validate_plan_allows_empty_text_with_forbid_policy(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Vertical 9:16 portrait scene. Close-up of the same dog looking up with calm attentive eyes. "
            "No text. No labels. No logos. No watermarks."
        )
        plan["visual_beats"][0]["text_policy"] = "forbid"
        plan["visual_beats"][0]["text"] = ""

        validate_plan(plan)

    def test_validate_plan_allows_short_exclusion_phrases(self):
        plan = {
            "schema_version": "5.1",
            "video": {
                "title": "Demo",
                "video_format": "youtube_long_form",
                "aspect_ratio": "16:9",
                "fps": 30,
                "description": "Demo",
                "tags": ["demo", "test", "storybeat", "planning", "video"],
                "thumbnail_prompt": "One calm desk scene with a phone.",
                "thumbnail_text": "DEMO",
            },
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
                {"segment_id": "segment_001", "narration": "A calm line."}
            ],
            "visual_beats": [
                {
                    "beat_id": "beat_001",
                    "segment_id": "segment_001",
                    "prompt": "Wide desk scene with one phone nearby, no numbers or readable text.",
                    "minimum_duration_frames": 10,
                    "timing_weight": 1,
                }
            ],
        }

        validate_plan(plan)

    def test_validate_plan_allows_negative_exclusion_lists(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Wide desk scene with a phone and no text, captions, logos, watermarks, or UI."
        )
        plan["video"]["thumbnail_prompt"] = (
            "Wide 16:9 nighttime home scene. Do not use a cream blank background, green grass field, "
            "extra workers, vehicles, tools, text, captions, logos, watermarks, or UI."
        )
        plan["video"]["thumbnail_text"] = "DEMO"

        validate_plan(plan)

    def test_validate_plan_rejects_beat_text_without_opt_in(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Vertical 9:16 portrait scene. The character holds a sign reading START NOW."
        )
        plan["video"]["thumbnail_text"] = "WHY CAN'T I START?"
        plan["visual_beats"][0]["text"] = "START NOW"

        with self.assertRaisesRegex(SystemExit, "text but text_policy is forbid"):
            validate_plan(plan)

    def test_validate_plan_allows_beat_text_with_require_policy(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Vertical 9:16 portrait scene. The character holds one large blank sign area."
        )
        plan["video"]["thumbnail_text"] = "WHY CAN'T I START?"
        plan["visual_beats"][0]["text_policy"] = "require"
        plan["visual_beats"][0]["text"] = "START NOW"

        validate_plan(plan)

    def test_validate_plan_requires_thumbnail_text_when_thumbnail_prompt_exists(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Vertical 9:16 portrait scene. One calm desk scene with no text."
        )
        plan["video"].pop("thumbnail_text")

        with self.assertRaisesRegex(SystemExit, "video.thumbnail_text is required"):
            validate_plan(plan)

    def test_validate_plan_rejects_invalid_thumbnail_text_policy(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Vertical 9:16 portrait scene. One calm desk scene with no text."
        )
        plan["video"]["thumbnail_text"] = "WHY CAN'T I START?"
        plan["video"]["thumbnail_text_policy"] = "allow"

        with self.assertRaisesRegex(SystemExit, "video.thumbnail_text_policy"):
            validate_plan(plan)

    def _minimal_valid_plan_with_prompt(self, prompt):
        return {
            "schema_version": "5.1",
            "video": {
                "title": "Demo",
                "video_format": "youtube_long_form",
                "aspect_ratio": "16:9",
                "fps": 30,
                "description": "Demo",
                "tags": ["demo", "test", "storybeat", "planning", "video"],
                "thumbnail_prompt": "One calm desk scene with a phone.",
                "thumbnail_text": "DEMO",
            },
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
                {"segment_id": "segment_001", "narration": "A calm line."}
            ],
            "visual_beats": [
                {
                    "beat_id": "beat_001",
                    "segment_id": "segment_001",
                    "prompt": prompt,
                    "minimum_duration_frames": 10,
                    "timing_weight": 1,
                }
            ],
        }

    def test_validate_plan_rejects_vague_visual_phrases(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Wide indoor desk scene of the figure beginning work immediately after the simple setup, no text."
        )

        with self.assertRaisesRegex(SystemExit, "vague visual phrase"):
            validate_plan(plan)

    def test_validate_plan_allows_motion_sequences_by_default(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Wide indoor scene of the figure walking to a nearby window and looking outside, no text."
        )

        validate_plan(plan)

    def test_validate_plan_can_reject_motion_sequences_when_strict_mode_is_enabled(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Wide indoor scene of the figure walking to a nearby window and looking outside, no text."
        )

        with mock.patch.dict("os.environ", {"STORYBEAT_STRICT_MOTION_VALIDATION": "1"}):
            with self.assertRaisesRegex(SystemExit, "duplicate figures"):
                validate_plan(plan)

    def test_validate_plan_allows_return_task_state_wording(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Vertical 9:16 portrait scene. Full body shot, mascot centered in upper frame. "
            "Back at the indoor desk, the mascot reaches toward the final block beside the partially built tower, "
            "visibly returning to the same task. A small rug sits under the mascot's feet as the environmental anchor. "
            "No text. No labels. No UI. Single mascot only."
        )

        validate_plan(plan)

    def test_validate_plan_allows_return_to_complete_wording(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Vertical 9:16 portrait scene. Medium shot from waist up, head filling upper half of frame. "
            "The mascot holds the now-finished small block tower close to the chest, "
            "showing the task has become easier to return to and complete. "
            "A small plant on a shelf is the environmental anchor. "
            "No text. No labels. No UI. Single mascot only."
        )

        validate_plan(plan)

    def test_validate_plan_allows_small_step_back_pose_wording(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Vertical 9:16 portrait scene. Full body shot, mascot centered in upper frame. "
            "The mascot takes one small step back from the curtain, shoulders lowering as the ordinary source becomes clear. "
            "A simple window outline with a gently moving curtain anchors the room. "
            "No text. No labels. No UI. Single mascot only."
        )

        validate_plan(plan)

    def test_validate_plan_allows_ink_lines_traveling_from_face(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Vertical 9:16 portrait scene. Full body shot, mascot centered in the upper frame. "
            "In the kitchen, the recurring mascot leans slightly back from the cold drink as two small curved black ink lines "
            "travel from the mouth toward the cheek, showing a fast reaction without labels. "
            "A simple counter and one oversized mug anchors the setting. "
            "No text. No labels. No UI. Single mascot only."
        )

        validate_plan(plan)

    def test_validate_plan_allows_drawn_line_running_between_face_marks(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Vertical 9:16 portrait scene. Object close-up of a simple hand-drawn side-profile silhouette of the mascot's off-white head, "
            "with a single curved black ink line running from a pale-blue mouth chill patch toward a forehead pain burst, no medical detail. "
            "No person visible. pale grey-cream confused background with one soft ground shadow. "
            "No text. No labels. No UI."
        )

        validate_plan(plan)

    def test_validate_plan_rejects_unanchored_close_scenes(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Close scene of the figure hesitating with a worried expression, no text."
        )

        with self.assertRaisesRegex(SystemExit, "without a concrete visual anchor"):
            validate_plan(plan)

    def test_validate_plan_rejects_readable_risk_objects_without_blank_guard(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Wide indoor desk scene of unfinished work papers waiting beside the figure."
        )

        with self.assertRaisesRegex(SystemExit, "often generate readable text"):
            validate_plan(plan)

    def test_validate_plan_allows_concrete_guarded_prompt(self):
        plan = self._minimal_valid_plan_with_prompt(
            "Close 16:9 indoor desk scene showing one hand holding a pencil above one blank white page on a wooden desk. No readable marks, no text."
        )

        validate_plan(plan)


if __name__ == "__main__":
    unittest.main()
