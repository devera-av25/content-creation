"""Compatibility wrapper for Storybeat TTS audio generation.

Prefer the unified CLI:
    python -m storybeat audio --plan input/plan_1000001.json
"""

from __future__ import annotations

import sys

from storybeat.audio import (
    build_tts_prompt,
    generate_one_segment,
    parse_audio_mime_type,
    read_wav_metadata,
    write_pcm_as_wav,
)
from storybeat.cli import main as storybeat_main
from storybeat.io import load_json, save_json
from storybeat.manifest import load_assets_manifest, set_audio_asset


def main() -> None:
    raise SystemExit(storybeat_main(["audio", *sys.argv[1:]]))


if __name__ == "__main__":
    main()
