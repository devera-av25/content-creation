"""Compatibility wrapper for Storybeat timeline resolution.

Prefer the unified CLI:
    python -m storybeat timeline --plan input/plan_1000001.json
"""

from __future__ import annotations

import sys

from storybeat.cli import main as storybeat_main
from storybeat.io import load_json, save_json
from storybeat.timeline import (
    allocate_frames,
    dimensions_for_aspect_ratio,
    duration_frames,
    resolve_timeline,
)


def main() -> None:
    raise SystemExit(storybeat_main(["timeline", *sys.argv[1:]]))


if __name__ == "__main__":
    main()
