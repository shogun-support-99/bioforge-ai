"""FDA reference similarity, Murcko scaffold and batch screening."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import rust_bridge


def main() -> int:
    # Batch compute FDA reference similarity for presets
    presets_path = Path(__file__).resolve().parents[1] / "data" / "presets" / "contact_presets.json"
    presets = json.loads(presets_path.read_text())["presets"]

    for name, preset in presets.items():
        protein = preset["protein_pdb"]
        ligand = preset.get("ligand_sdf", "")
        fmt = "pdb"
        if not ligand or "M  END" not in ligand:
            ligand = ""

        result = rust_bridge.contacts(protein, fmt, ligand)
        contacts = result.get("contacts", [])
        engine = result.get("compute_engine", "unknown")

        print(f"{name}: {len(contacts)} contacts (engine: {engine})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
