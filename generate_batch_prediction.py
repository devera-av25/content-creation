"""Compatibility wrapper for Storybeat Vertex AI batch image generation.

Prefer the unified CLI:
    python -m storybeat batch-images --plan input/plan_1000001.json
"""

from __future__ import annotations

import sys

from storybeat.cli import main as storybeat_main
from storybeat.images import (
    _extract_image_from_row,
    _gcs_prefix_from_uri,
    _prediction_prefixes_for_job,
    build_image_prompt,
    build_jsonl_lines,
    compute_timestamped_filename,
    download_and_extract,
    ensure_reference_uploaded,
    file_hash,
    get_config,
    poll_job,
    submit_batch_job,
    upload_file_to_gcs,
)
from storybeat.io import load_json, resolve_reference_path, save_json
from storybeat.manifest import load_assets_manifest, set_image_asset


def main() -> None:
    raise SystemExit(storybeat_main(["batch-images", *sys.argv[1:]]))


if __name__ == "__main__":
    main()
