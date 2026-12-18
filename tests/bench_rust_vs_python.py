"""Live Rust vs Python timing harness."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import rust_bridge


def main() -> int:
    result = rust_bridge.benchmark()
    print(json.dumps(result, indent=2))
    if not result.get("cases"):
        print("no cases measured: Rust engine unavailable", file=sys.stderr)
        return 1
    print("\ncase                          rust_ms   python_ms   speedup")
    for row in result["cases"]:
        print(
            f"{row['case']:<28} {row['rust_ms']:>8.2f} {row['python_ms']:>11.2f} "
            f"{row['speedup_x'] if row['speedup_x'] is not None else float('nan'):>8.2f}x"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
