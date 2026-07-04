import json
import unittest
import tempfile
import base64
from pathlib import Path

import generate_batch_prediction as batch
from storybeat.images import download_and_extract_multi_plan, prefix_batch_jsonl_keys
from storybeat.manifest import default_assets_manifest
from storybeat.references import MASCOT_REFERENCE_IMAGES


class BatchPredictionSchemaTest(unittest.TestCase):
    def test_prefix_batch_jsonl_keys_avoids_cross_plan_collisions(self):
        lines = [
            json.dumps({"key": "beat_001", "request": {"contents": []}}),
            json.dumps({"key": "thumbnail", "request": {"contents": []}}),
        ]

        prefixed = prefix_batch_jsonl_keys("splan_0", lines)

        self.assertEqual(json.loads(prefixed[0])["key"], "splan_0::beat_001")
        self.assertEqual(json.loads(prefixed[1])["key"], "splan_0::thumbnail")

    def test_download_and_extract_multi_plan_routes_outputs_by_prefixed_key(self):
        class Blob:
            name = "batch-results/predictions.jsonl"

            def download_as_text(self):
                image_b64 = base64.b64encode(b"image").decode("ascii")
                return "\n".join(
                    [
                        json.dumps(
                            {
                                "key": "splan_0::beat_001",
                                "response": {
                                    "candidates": [
                                        {
                                            "content": {
                                                "parts": [
                                                    {
                                                        "inlineData": {
                                                            "mimeType": "image/png",
                                                            "data": image_b64,
                                                        }
                                                    }
                                                ]
                                            }
                                        }
                                    ]
                                },
                            }
                        ),
                        json.dumps(
                            {
                                "key": "splan_1::beat_001",
                                "response": {
                                    "candidates": [
                                        {
                                            "content": {
                                                "parts": [
                                                    {
                                                        "inlineData": {
                                                            "mimeType": "image/png",
                                                            "data": image_b64,
                                                        }
                                                    }
                                                ]
                                            }
                                        }
                                    ]
                                },
                            }
                        ),
                    ]
                )

        class Bucket:
            name = "bucket"

            def list_blobs(self, prefix):
                return [Blob()]

        class Job:
            resource_name = "job"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = {
                "video": {"fps": 30},
                "visual_beats": [{"beat_id": "beat_001", "minimum_duration_frames": 10}],
            }
            manifests = {"splan_0": default_assets_manifest(), "splan_1": default_assets_manifest()}

            counts = download_and_extract_multi_plan(
                Bucket(),
                Job(),
                {
                    "splan_0": {
                        "plan": plan,
                        "output_dir": root / "output" / "splan_0" / "images",
                        "manifest": manifests["splan_0"],
                        "generate_thumbnail": False,
                    },
                    "splan_1": {
                        "plan": plan,
                        "output_dir": root / "output" / "splan_1" / "images",
                        "manifest": manifests["splan_1"],
                        "generate_thumbnail": False,
                    },
                },
            )

            self.assertEqual(counts, {"splan_0": 1, "splan_1": 1})
            self.assertTrue((root / "output" / "splan_0" / "images" / "beat_001_00.00.png").is_file())
            self.assertTrue((root / "output" / "splan_1" / "images" / "beat_001_00.00.png").is_file())

    def test_build_jsonl_lines_wraps_generate_content_request(self):
        plan = {
            "video": {
                "fps": 30,
                "aspect_ratio": "16:9",
                "thumbnail_prompt": "thumb",
                "thumbnail_text": "WHY CAN'T I START?",
            },
            "image_generation": {
                "visual_treatment": "hand_drawn_mascot_storytelling",
                "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                "response_modalities": ["IMAGE"],
                "system_instruction": "Draw simply.",
            },
            "visual_beats": [
                {"beat_id": "beat_001", "prompt": "first"},
            ],
        }

        beat_ids, lines = batch.build_jsonl_lines(
            plan,
            [
                "gs://bucket/identity.png",
                "gs://bucket/pose.png",
                "gs://bucket/grammar.png",
            ],
            generate_thumbnail=True,
        )

        self.assertEqual(beat_ids, ["beat_001", "thumbnail"])
        row = json.loads(lines[0])
        self.assertEqual(row["key"], "beat_001")
        self.assertNotIn("contents", row)
        request = row["request"]
        self.assertEqual(
            [part["fileData"]["fileUri"] for part in request["contents"][0]["parts"][:3]],
            [
                "gs://bucket/identity.png",
                "gs://bucket/pose.png",
                "gs://bucket/grammar.png",
            ],
        )
        self.assertEqual(
            request["generationConfig"],
            {
                "responseModalities": ["IMAGE"],
                "imageConfig": {"aspectRatio": "16:9"},
            },
        )
        self.assertEqual(
            request["systemInstruction"]["parts"][0]["text"], "Draw simply."
        )
        prompt_text = request["contents"][0]["parts"][3]["text"]
        self.assertIn("Do not create photorealistic", prompt_text)
        self.assertIn("Scene: first", prompt_text)

        thumbnail_request = json.loads(lines[1])["request"]
        thumbnail_prompt = thumbnail_request["contents"][0]["parts"][3]["text"]
        self.assertIn("Must include this exact readable text: WHY CAN'T I START?", thumbnail_prompt)

    def test_build_jsonl_lines_sends_multiple_reference_uris_in_order(self):
        plan = {
            "video": {
                "fps": 30,
                "aspect_ratio": "9:16",
            },
            "image_generation": {
                "visual_treatment": "hand_drawn_mascot_storytelling",
                "reference_images": [
                    {
                        "path": "references/mascot/brand_identity_sheet_for_mascot.png",
                        "mime_type": "image/png",
                        "role": "character_identity",
                    },
                    {
                        "path": "references/mascot/expressions_actions_and_interactions_guide.png",
                        "mime_type": "image/png",
                        "role": "pose_expression_interaction",
                    },
                    {
                        "path": "references/mascot/visual_language_composition_guide.png",
                        "mime_type": "image/png",
                        "role": "visual_grammar",
                    },
                ],
                "response_modalities": ["IMAGE"],
                "system_instruction": "Draw simply.",
            },
            "visual_beats": [
                {"beat_id": "beat_001", "prompt": "first"},
            ],
        }

        beat_ids, lines = batch.build_jsonl_lines(
            plan,
            [
                "gs://bucket/identity.png",
                "gs://bucket/pose.png",
                "gs://bucket/grammar.png",
            ],
            generate_thumbnail=False,
        )

        self.assertEqual(beat_ids, ["beat_001"])
        request = json.loads(lines[0])["request"]
        parts = request["contents"][0]["parts"]
        self.assertEqual(
            [part["fileData"]["fileUri"] for part in parts[:3]],
            [
                "gs://bucket/identity.png",
                "gs://bucket/pose.png",
                "gs://bucket/grammar.png",
            ],
        )
        prompt_text = parts[3]["text"]
        self.assertEqual(prompt_text.count("Use all three attached images together"), 1)
        self.assertIn("Scene: first", prompt_text)

    def test_build_jsonl_lines_rejects_empty_references(self):
        plan = {
            "video": {"fps": 30, "aspect_ratio": "9:16"},
            "image_generation": {
                "visual_treatment": "hand_drawn_mascot_storytelling",
                "reference_images": [],
                "response_modalities": ["IMAGE"],
                "system_instruction": "Draw.",
            },
            "visual_beats": [{"beat_id": "beat_001", "prompt": "first"}],
        }

        with self.assertRaisesRegex(SystemExit, "exactly 3 mascot reference images"):
            batch.build_jsonl_lines(plan, [], generate_thumbnail=False)

    def test_extract_image_from_row_reads_current_response_schema(self):
        row = {
            "key": "beat_001",
            "response": {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "inlineData": {
                                        "mimeType": "image/png",
                                        "data": "aW1hZ2U=",
                                    }
                                }
                            ]
                        }
                    }
                ]
            },
        }

        self.assertEqual(
            batch._extract_image_from_row(row),
            ("beat_001", "image/png", "aW1hZ2U="),
        )

    def test_build_jsonl_lines_filters_beats_from_file_and_allows_comments(self):
        plan = {
            "video": {
                "fps": 30,
                "aspect_ratio": "16:9",
                "thumbnail_prompt": "thumb",
                "thumbnail_text": "WHY CAN'T I START?",
            },
            "image_generation": {
                "visual_treatment": "hand_drawn_mascot_storytelling",
                "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                "response_modalities": ["IMAGE"],
                "system_instruction": "Draw simply.",
            },
            "visual_beats": [
                {"beat_id": "beat_001", "prompt": "first"},
                {"beat_id": "beat_002", "prompt": "second"},
            ],
        }

        with tempfile.TemporaryDirectory() as tmp:
            beat_file = Path(tmp) / "beats.txt"
            beat_file.write_text(
                "\n".join(
                    [
                        "# regenerate only these beats",
                        "beat_002",
                        "",
                        "beat_001",
                    ]
                ),
                encoding="utf-8",
            )

            beat_ids, lines = batch.build_jsonl_lines(
                plan,
                [
                    "gs://bucket/identity.png",
                    "gs://bucket/pose.png",
                    "gs://bucket/grammar.png",
                ],
                generate_thumbnail=False,
                beat_file=beat_file,
            )

        self.assertEqual(beat_ids, ["beat_002", "beat_001"])
        self.assertEqual([json.loads(line)["key"] for line in lines], ["beat_002", "beat_001"])

    def test_build_jsonl_lines_rejects_unknown_beats_in_file(self):
        plan = {
            "video": {"fps": 30, "aspect_ratio": "16:9"},
            "image_generation": {
                "visual_treatment": "hand_drawn_mascot_storytelling",
                "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                "response_modalities": ["IMAGE"],
            },
            "visual_beats": [{"beat_id": "beat_001", "prompt": "first"}],
        }

        with tempfile.TemporaryDirectory() as tmp:
            beat_file = Path(tmp) / "beats.txt"
            beat_file.write_text("beat_999\n", encoding="utf-8")

            with self.assertRaisesRegex(SystemExit, "Unknown beat_id"):
                batch.build_jsonl_lines(
                    plan,
                    [
                        "gs://bucket/identity.png",
                        "gs://bucket/pose.png",
                        "gs://bucket/grammar.png",
                    ],
                    generate_thumbnail=False,
                    beat_file=beat_file,
                )


if __name__ == "__main__":
    unittest.main()
