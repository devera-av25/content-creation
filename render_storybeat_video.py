"""Compatibility wrapper for Storybeat video rendering.

Prefer the unified CLI:
    python -m storybeat render --timeline output/plan_1000001/manifests/resolved_timeline.json
"""

from __future__ import annotations

import sys

from storybeat.cli import main as storybeat_main
from storybeat.io import load_json, save_json
from storybeat.render import (
    assert_continuous,
    ffconcat_escape,
    render_video,
    run,
    write_concat_list,
)


def main() -> None:
    raise SystemExit(storybeat_main(["render", *sys.argv[1:]]))


if __name__ == "__main__":
    main()
