import tempfile
import unittest
from pathlib import Path

from storybeat.plans import validate_plan
from storybeat.references import (
    FIXED_PACK_PREAMBLE,
    MASCOT_REFERENCE_IMAGES,
    normalize_reference_images,
    resolve_reference_image_path,
)


class StorybeatReferenceImageTest(unittest.TestCase):
    def test_fixed_pack_normalizes_to_three_ordered_references(self):
        normalized = normalize_reference_images(
            {
                "visual_treatment": "hand_drawn_mascot_storytelling",
                "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                "response_modalities": ["IMAGE"],
                "system_instruction": "Draw.",
            }
        )

        self.assertEqual(normalized.visual_treatment, "hand_drawn_mascot_storytelling")
        self.assertEqual(
            [item.to_dict() for item in normalized.reference_images],
            [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
        )

    def test_legacy_reference_fields_are_rejected(self):
        with self.assertRaisesRegex(SystemExit, "Legacy reference_image_path"):
            normalize_reference_images(
                {
                    "reference_image_path": "references/handdrawn_stick_figure_style.png",
                    "reference_image_mime_type": "image/png",
                    "response_modalities": ["IMAGE"],
                    "system_instruction": "Draw.",
                }
            )

    def test_legacy_fields_do_not_coexist_with_reference_images(self):
        with self.assertRaisesRegex(SystemExit, "Legacy reference_image_path"):
            normalize_reference_images(
                {
                    "visual_treatment": "hand_drawn_mascot_storytelling",
                    "reference_image_path": "references/handdrawn_stick_figure_style.png",
                    "reference_image_mime_type": "image/png",
                    "reference_images": [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                    "response_modalities": ["IMAGE"],
                    "system_instruction": "Draw.",
                }
            )

    def test_valid_new_mascot_plan_requires_exact_pack_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan.json"
            for reference in MASCOT_REFERENCE_IMAGES:
                asset = root / "input" / reference.path
                asset.parent.mkdir(parents=True, exist_ok=True)
                asset.write_bytes(b"png")

            validate_plan(self._minimal_plan(), plan_path)

    def test_rejects_wrong_order_wrong_count_wrong_role_wrong_mime_and_duplicates(self):
        wrong_order = [item.to_dict() for item in MASCOT_REFERENCE_IMAGES]
        wrong_order[0], wrong_order[1] = wrong_order[1], wrong_order[0]
        with self.assertRaisesRegex(SystemExit, 'reference_images\\[0\\].*role "character_identity"'):
            validate_plan(self._minimal_plan(wrong_order))

        with self.assertRaisesRegex(SystemExit, "exactly 3 mascot reference images"):
            validate_plan(self._minimal_plan([MASCOT_REFERENCE_IMAGES[0].to_dict()]))

        wrong_role = [item.to_dict() for item in MASCOT_REFERENCE_IMAGES]
        wrong_role[1]["role"] = "visual_grammar"
        with self.assertRaisesRegex(SystemExit, 'reference_images\\[1\\].*role "pose_expression_interaction"'):
            validate_plan(self._minimal_plan(wrong_role))

        wrong_mime = [item.to_dict() for item in MASCOT_REFERENCE_IMAGES]
        wrong_mime[0]["mime_type"] = "image/jpeg"
        with self.assertRaisesRegex(SystemExit, "mime_type"):
            validate_plan(self._minimal_plan(wrong_mime))

        duplicate = [
            MASCOT_REFERENCE_IMAGES[0].to_dict(),
            MASCOT_REFERENCE_IMAGES[0].to_dict(),
            MASCOT_REFERENCE_IMAGES[2].to_dict(),
        ]
        with self.assertRaisesRegex(SystemExit, "Duplicate reference image path"):
            validate_plan(self._minimal_plan(duplicate))

    def test_rejects_non_mascot_empty_references_and_beat_reference_roles(self):
        with self.assertRaisesRegex(SystemExit, "visual_treatment must be hand_drawn_mascot_storytelling"):
            validate_plan(
                self._minimal_plan(
                    references=[],
                    visual_treatment="cinematic_realistic_storytelling",
                )
            )

        plan = self._minimal_plan()
        plan["visual_beats"][0]["reference_roles"] = ["character_identity"]
        with self.assertRaisesRegex(SystemExit, "reference_roles"):
            validate_plan(plan)

    def test_reference_path_resolution_rejects_traversal_and_outside_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "input" / "plan.json"
            good = root / "input" / "references" / "mascot" / "brand_identity_sheet_for_mascot.png"
            good.parent.mkdir(parents=True)
            good.write_bytes(b"png")

            self.assertTrue(
                resolve_reference_image_path(
                    plan_path,
                    "references/mascot/brand_identity_sheet_for_mascot.png",
                ).is_file()
            )
            with self.assertRaisesRegex(SystemExit, "must not contain path traversal"):
                resolve_reference_image_path(plan_path, "references/mascot/../secret.png")
            with self.assertRaisesRegex(SystemExit, "approved reference directories"):
                resolve_reference_image_path(plan_path, "style.png")

    def test_fixed_pack_preamble_is_exact_required_text(self):
        self.assertEqual(
            FIXED_PACK_PREAMBLE,
            (
                "Use all three attached images together as one permanent visual-brand reference pack. "
                "Preserve the mascot identity, handmade ink-and-paper illustration language, readable "
                "pose and expression logic, prop grammar, portrait composition, and text presentation "
                "guidance. Do not copy a reference sheet's board layout, grid, labels, notes, sample "
                "phrases, sample poses, or sample mini-scenes. Create one new story-specific frame for "
                "this beat. Exact readable scene text, when required, comes only from this beat's text "
                "field and prompt."
            ),
        )

    def _minimal_plan(self, references=None, visual_treatment="hand_drawn_mascot_storytelling"):
        return {
            "schema_version": "5.2-short",
            "video": {
                "title": "Demo",
                "video_format": "youtube_short",
                "aspect_ratio": "9:16",
                "fps": 30,
                "description": "Demo",
                "tags": ["demo"],
                "thumbnail_prompt": "One blank desk scene with a phone.",
                "thumbnail_text": "DEMO",
            },
            "image_generation": {
                "visual_treatment": visual_treatment,
                "reference_images": references
                if references is not None
                else [item.to_dict() for item in MASCOT_REFERENCE_IMAGES],
                "response_modalities": ["IMAGE"],
                "system_instruction": "Draw.",
                "text_policy": "forbid",
            },
            "tts_generation": {},
            "narration_segments": [
                {"segment_id": "segment_001", "narration": "A calm line."}
            ],
            "visual_beats": [
                {
                    "beat_id": "beat_001",
                    "segment_id": "segment_001",
                    "prompt": "One blank desk scene with no text.",
                    "minimum_duration_frames": 24,
                    "timing_weight": 1,
                }
            ],
        }


if __name__ == "__main__":
    unittest.main()
