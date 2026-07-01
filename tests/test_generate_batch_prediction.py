import json
import unittest
import tempfile
from pathlib import Path

import generate_batch_prediction as batch


class BatchPredictionSchemaTest(unittest.TestCase):
    def test_build_jsonl_lines_wraps_generate_content_request(self):
        plan = {
            "video": {
                "fps": 30,
                "aspect_ratio": "16:9",
                "thumbnail_prompt": "thumb",
                "thumbnail_text": "WHY CAN'T I START?",
            },
            "image_generation": {
                "reference_image_mime_type": "image/png",
                "response_modalities": ["IMAGE"],
                "system_instruction": "Draw simply.",
            },
            "visual_beats": [
                {"beat_id": "beat_001", "prompt": "first"},
            ],
        }

        beat_ids, lines = batch.build_jsonl_lines(
            plan, "gs://bucket/reference.png", generate_thumbnail=True
        )

        self.assertEqual(beat_ids, ["beat_001", "thumbnail"])
        row = json.loads(lines[0])
        self.assertEqual(row["key"], "beat_001")
        self.assertNotIn("contents", row)
        request = row["request"]
        self.assertEqual(
            request["contents"][0]["parts"][0]["fileData"],
            {"mimeType": "image/png", "fileUri": "gs://bucket/reference.png"},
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
        prompt_text = request["contents"][0]["parts"][1]["text"]
        self.assertIn("Do not create photorealistic", prompt_text)
        self.assertIn("Scene: first", prompt_text)

        thumbnail_request = json.loads(lines[1])["request"]
        thumbnail_prompt = thumbnail_request["contents"][0]["parts"][1]["text"]
        self.assertIn("Must include this exact readable text: WHY CAN'T I START?", thumbnail_prompt)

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
                "reference_image_mime_type": "image/png",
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
                "gs://bucket/reference.png",
                generate_thumbnail=False,
                beat_file=beat_file,
            )

        self.assertEqual(beat_ids, ["beat_002", "beat_001"])
        self.assertEqual([json.loads(line)["key"] for line in lines], ["beat_002", "beat_001"])

    def test_build_jsonl_lines_rejects_unknown_beats_in_file(self):
        plan = {
            "video": {"fps": 30, "aspect_ratio": "16:9"},
            "image_generation": {"response_modalities": ["IMAGE"]},
            "visual_beats": [{"beat_id": "beat_001", "prompt": "first"}],
        }

        with tempfile.TemporaryDirectory() as tmp:
            beat_file = Path(tmp) / "beats.txt"
            beat_file.write_text("beat_999\n", encoding="utf-8")

            with self.assertRaisesRegex(SystemExit, "Unknown beat_id"):
                batch.build_jsonl_lines(
                    plan,
                    "gs://bucket/reference.png",
                    generate_thumbnail=False,
                    beat_file=beat_file,
                )


if __name__ == "__main__":
    unittest.main()
