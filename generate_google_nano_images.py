"""Compatibility wrapper for Vertex online Storybeat image generation.

Prefer the unified CLI:
    python -m storybeat vertex-images --plan input/plan_1000001.json
"""

from __future__ import annotations

import sys

from storybeat.cli import main as storybeat_main
from storybeat.images import build_image_prompt as build_live_prompt
from storybeat.images import generate_one_image, select_visual_beats
from storybeat.io import load_json, resolve_reference_path, save_json
from storybeat.manifest import load_assets_manifest, set_image_asset


def main() -> None:
    raise SystemExit(storybeat_main(["vertex-images", *sys.argv[1:]]))


if __name__ == "__main__":
    main()
