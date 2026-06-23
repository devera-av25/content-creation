import unittest
from pathlib import Path

from storybeat.paths import paths_for_plan


class StorybeatPathTest(unittest.TestCase):
    def test_paths_for_plan_uses_plan_stem_under_output_root(self):
        paths = paths_for_plan(Path("input/plan_1000001.json"))

        self.assertEqual(paths.plan_id, "plan_1000001")
        self.assertEqual(paths.run_dir, Path("output/plan_1000001"))
        self.assertEqual(paths.images_dir, Path("output/plan_1000001/images"))
        self.assertEqual(paths.audio_dir, Path("output/plan_1000001/audio"))
        self.assertEqual(
            paths.assets_manifest,
            Path("output/plan_1000001/manifests/generated_assets.json"),
        )
        self.assertEqual(
            paths.timeline,
            Path("output/plan_1000001/manifests/resolved_timeline.json"),
        )
        self.assertEqual(paths.video_output, Path("output/plan_1000001/final_video.mp4"))

    def test_paths_for_plan_allows_custom_output_root(self):
        paths = paths_for_plan(Path("plans/demo.json"), output_root=Path("runs"))

        self.assertEqual(paths.run_dir, Path("runs/demo"))
        self.assertEqual(paths.images_dir, Path("runs/demo/images"))


if __name__ == "__main__":
    unittest.main()
