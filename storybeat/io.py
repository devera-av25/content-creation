from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SystemExit(f"File not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc


def save_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def resolve_reference_path(plan_path: Path, reference_value: str) -> Path:
    direct = Path(reference_value)
    if direct.is_file():
        return direct

    relative_to_plan = plan_path.parent / reference_value
    if relative_to_plan.is_file():
        return relative_to_plan

    raise SystemExit(
        f"Reference image not found: {reference_value}\n"
        f"Also checked: {relative_to_plan}"
    )
