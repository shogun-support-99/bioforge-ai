"""Build the cached 3-target contact presets for the v3 contact inspector.

Run from the repository root:
    ~/biotech-env/bin/python scripts/build_contact_presets.py

The raw PDBs are cached under data/presets/.  BRAF WT uses Vemurafenib docked
into 4MNE chain B (the 4MNE co-crystal ligand 573 is a MEK1 interface ligand);
BRAF V600E uses the 3OG7 co-crystal ligand 032, and Mpro uses the 7VH8
co-crystal ligand 4WI.  Contact geometry is computed by core.contact_analyzer.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from rdkit import Chem

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.contact_analyzer import analyze_contacts  # noqa: E402
PRESET_DIR = ROOT / "data" / "presets"
OUTPUT = PRESET_DIR / "contact_presets.json"

TARGETS = [
    {
        "key": "braf_wt",
        "label": "BRAF WT",
        "subtitle": "Kinase domain · 4MNE",
        "pdb_id": "4MNE",
        "protein": "BRAF kinase domain",
        "mutation": "WT",
        "ligand": "Vemurafenib",
        "ligand_short": "VEM",
        "method": "Vina docked pose",
        "chain": "B",
        "ligand_mode": "docked",
        "ligand_source": "4mne_vem_dock.json",
        "notes": "4MNE is a BRAF:MEK1 complex; the 573 ligand binds MEK1. Vemurafenib was docked into the 4MNE BRAF ATP site for a matched WT comparison.",
    },
    {
        "key": "braf_v600e",
        "label": "BRAF V600E",
        "subtitle": "Kinase domain · 3OG7",
        "pdb_id": "3OG7",
        "protein": "BRAF V600E kinase domain",
        "mutation": "V600E",
        "ligand": "Vemurafenib",
        "ligand_short": "VEM",
        "method": "Co-crystal ligand 032",
        "chain": "A",
        "ligand_mode": "crystal",
        "ligand_resname": "032",
        "notes": "Vemurafenib (PLX4032) co-crystallized with the BRAF V600E kinase domain.",
    },
    {
        "key": "mpro",
        "label": "Mpro",
        "subtitle": "SARS-CoV-2 main protease · 7VH8",
        "pdb_id": "7VH8",
        "protein": "SARS-CoV-2 main protease",
        "mutation": "—",
        "ligand": "Nirmatrelvir",
        "ligand_short": "NIR",
        "method": "Co-crystal ligand 4WI",
        "chain": "A",
        "ligand_mode": "crystal",
        "ligand_resname": "4WI",
        "notes": "Nirmatrelvir (PF-07321332) co-crystallized with SARS-CoV-2 Mpro.",
    },
]


def protein_chain_text(pdb_text: str, chain: str) -> str:
    lines: list[str] = []
    for line in pdb_text.splitlines():
        if not line.startswith("ATOM") or len(line) < 22 or line[21] != chain:
            continue
        if line[16] not in (" ", "A"):
            continue
        lines.append(line)
    lines.append("END")
    return "\n".join(lines) + "\n"


def crystal_ligand_sdf(pdb_text: str, chain: str, resname: str) -> str:
    lines = [
        line
        for line in pdb_text.splitlines()
        if line.startswith("HETATM")
        and len(line) >= 27
        and line[17:20].strip() == resname
        and line[21] == chain
    ]
    if not lines:
        raise ValueError(f"no HETATM {resname} in chain {chain}")
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "ligand.pdb"
        target = Path(tmp) / "ligand.sdf"
        source.write_text("\n".join(lines) + "\nEND\n", "utf-8")
        run = subprocess.run(
            ["obabel", str(source), "-O", str(target)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if run.returncode != 0 or not target.exists():
            raise RuntimeError(f"obabel ligand conversion failed: {run.stderr[:300]}")
        return target.read_text("utf-8")


def ligand_smiles(sdf_text: str) -> str | None:
    mol = Chem.MolFromMolBlock(sdf_text, removeHs=False, sanitize=True)
    if mol is None:
        return None
    return Chem.MolToSmiles(mol)


def main() -> None:
    bundles: dict[str, dict] = {}
    for target in TARGETS:
        pdb_path = PRESET_DIR / f"{target['pdb_id'].lower()}.pdb"
        pdb_text = pdb_path.read_text("utf-8")
        protein_text = protein_chain_text(pdb_text, target["chain"])

        if target["ligand_mode"] == "docked":
            dock = json.loads((PRESET_DIR / target["ligand_source"]).read_text("utf-8"))
            ligand_sdf = dock.get("top_pose_sdf") or ""
            dock_score = (dock.get("scores") or [None])[0]
            method = f"Vina docked pose ({dock_score:.2f} kcal/mol)" if dock_score is not None else target["method"]
        else:
            ligand_sdf = crystal_ligand_sdf(pdb_text, target["chain"], target["ligand_resname"])
            method = target["method"]

        analysis = analyze_contacts(protein_text, ligand_sdf, chain=target["chain"])
        summary = analysis["summary"]
        if analysis["contacts"]:
            top = analysis["contacts"][0]
            summary["top_contact_detail"] = (
                f"{top['label']} · {top['type'].replace('hbond', 'H-bond')} "
                f"{top['distance']:.2f} Å"
            )
        bundles[target["key"]] = {
            "key": target["key"],
            "label": target["label"],
            "subtitle": target["subtitle"],
            "pdb_id": target["pdb_id"],
            "protein": target["protein"],
            "mutation": target["mutation"],
            "ligand": target["ligand"],
            "ligand_short": target["ligand_short"],
            "method": method,
            "chain": target["chain"],
            "protein_pdb": protein_text,
            "ligand_sdf": ligand_sdf,
            "ligand_smiles": ligand_smiles(ligand_sdf),
            "contacts": analysis["contacts"],
            "summary": summary,
            "thresholds": analysis["thresholds"],
            "source": f"https://www.rcsb.org/structure/{target['pdb_id']}",
            "notes": target["notes"],
        }
        print(
            target["key"],
            target["pdb_id"],
            "contacts",
            summary["total"],
            "hbond",
            summary["hbond"],
            "hydrophobic",
            summary["hydrophobic"],
            "clash",
            summary["clash"],
        )

    payload = {
        "ok": True,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "thresholds": {"hbond": 3.5, "hydrophobic": 4.0, "clash": 2.5},
        "presets": bundles,
    }
    OUTPUT.write_text(json.dumps(payload, indent=2), "utf-8")
    print("wrote", OUTPUT, OUTPUT.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
