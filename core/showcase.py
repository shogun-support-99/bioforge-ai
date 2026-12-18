"""Always-Live cached Discovery Replay showcase with honest provenance."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core import rust_bridge

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "showcase_cache" / "stories.json"


def stories() -> dict[str, Any]:
    bundle = json.loads(CACHE.read_text("utf-8"))
    rows = []
    for story in bundle.get("stories", []):
        row = dict(story)
        try:
            receipt = rust_bridge.receipt(story.get("payload", {}), dataset=story.get("dataset", ""))
            row.update(
                {
                    "receipt": receipt["receipt"],
                    "compute_engine": receipt["compute_engine"],
                    "compute_ms": receipt["compute_ms"],
                    "badge": "live" if rust_bridge.rust_available() else "python-fallback",
                }
            )
        except Exception:  # noqa: BLE001 - cached snapshot stays available
            row["badge"] = "cached"
        rows.append(row)
    return {
        "ok": True,
        "generated_at": bundle.get("generated_at"),
        "served_at": datetime.now(timezone.utc).isoformat(),
        "engine": rust_bridge.engine_info(),
        "stories": rows,
        "source": "data/showcase_cache/stories.json + live bioforge_accel receipt",
    }


def story(story_id: str) -> dict[str, Any] | None:
    for row in stories()["stories"]:
        if row.get("id") == story_id:
            return row
    return None
