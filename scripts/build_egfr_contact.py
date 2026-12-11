import json
from pathlib import Path
from collections import Counter

from core.contact_analyzer import analyze_contacts

PRESET = Path("data/presets/contact_presets.json")
data = json.loads(PRESET.read_text("utf-8"))
presets = data["presets"]

if "egfr_t790m" not in presets:
    pdb_text = Path("data/presets/egfr_t790m.pdb").read_text("utf-8")
    lines = [l for l in pdb_text.splitlines() if l.startswith("ATOM") and len(l) > 21 and l[21] == "A" and l[16] in (" ", "A")]
    protein = "\n".join(lines) + "\nEND\n"
    demo = json.loads(Path("data/presets/mutation_docking_demo.json").read_text("utf-8"))
    ligand_sdf = demo["mutant"]["dock"]["top_pose_sdf"]
    analysis = analyze_contacts(protein, ligand_sdf, chain="A")
    presets["egfr_t790m"] = {
        "ok": True,
        "key": "egfr_t790m",
        "label": "EGFR T790M",
        "subtitle": "Kinase domain · 3UG2 aligned",
        "pdb_id": "3UG2",
        "protein": "EGFR kinase domain",
        "mutation": "T790M",
        "ligand": "Gefitinib",
        "ligand_short": "GEF",
        "method": "Vina redock · -7.14 kcal/mol",
        "chain": "A",
        "protein_pdb": protein,
        "ligand_sdf": ligand_sdf,
        "ligand_smiles": demo["ligand_smiles"],
        "contacts": analysis["contacts"],
        "summary": analysis["summary"],
        "thresholds": data["thresholds"],
        "source": "https://www.rcsb.org/structure/3UG2",
        "notes": "EGFR T790M gatekeeper model aligned to 2ITY; gefitinib redocked with local Vina.",
        "binding_kcal": -7.141,
        "binding_method": "Vina redock · -7.14 kcal/mol",
        "ddg_kcal": 0.643,
        "ddg_label": "T790M vs WT",
    }
    presets["braf_wt"]["binding_kcal"] = -8.71
    presets["braf_wt"]["binding_method"] = "Vina docked pose · -8.71 kcal/mol"
    presets["braf_wt"]["ddg_kcal"] = 0.0
    presets["braf_wt"]["ddg_label"] = "WT reference"
    presets["braf_v600e"]["binding_kcal"] = presets["braf_v600e"].get("binding_kcal", -10.226)
    presets["braf_v600e"]["binding_method"] = "Vina redock · -10.23 kcal/mol"
    presets["braf_v600e"]["ddg_kcal"] = round(-10.226 - (-8.71), 3)
    presets["braf_v600e"]["ddg_label"] = "V600E vs WT"
    presets["mpro"]["binding_kcal"] = presets["mpro"].get("binding_kcal", -8.767)
    presets["mpro"]["binding_method"] = "Vina redock · -8.77 kcal/mol"
    presets["mpro"]["ddg_kcal"] = None
    presets["mpro"]["ddg_label"] = "single WT state"

PRESET.write_text(json.dumps(data, indent=1), "utf-8")
for key, item in presets.items():
    print(key, item.get("label"), item.get("binding_kcal"), item.get("ddg_kcal"))
