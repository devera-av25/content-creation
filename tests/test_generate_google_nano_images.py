import unittest

from storybeat import images as live


class LiveImageGenerationTest(unittest.TestCase):
    def test_build_live_prompt_wraps_scene_with_style_lock(self):
        prompt = live.build_image_prompt("worker scene")

        self.assertIn("Do not create photorealistic", prompt)
        self.assertIn("Scene: worker scene", prompt)

    def test_build_image_prompt_appends_negative_prompt(self):
        prompt = live.build_image_prompt("worker scene", negative_prompt="blurry, distorted")

        self.assertIn("Scene: worker scene", prompt)
        self.assertIn("Avoid: blurry, distorted", prompt)

    def test_build_image_prompt_rewrites_character_markers(self):
        prompt = live.build_image_prompt("M1 watches M2 yawn beside M12.")

        self.assertIn("Scene: the main character watches the second character yawn beside the 12th character.", prompt)
        self.assertNotIn("M1", prompt)
        self.assertNotIn("M2", prompt)

    def test_select_visual_beats_filters_single_beat(self):
        plan = {
            "visual_beats": [
                {"beat_id": "beat_001", "prompt": "one"},
                {"beat_id": "beat_002", "prompt": "two"},
            ]
        }

        beats = live.select_visual_beats(plan, "beat_002")

        self.assertEqual(beats, [{"beat_id": "beat_002", "prompt": "two"}])

    def test_select_visual_beats_rejects_unknown_beat(self):
        with self.assertRaises(SystemExit):
            live.select_visual_beats({"visual_beats": []}, "beat_999")


if __name__ == "__main__":
    unittest.main()
