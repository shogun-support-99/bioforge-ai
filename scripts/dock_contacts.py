import json, re, time
from pathlib import Path
from core.bionemo_client import dock_vina

PRESET = Path("data/presets/contact_presets.json")
data = json.loads(PRESET.read_text("utf-8"))
presets = data["presets"]

def chain_text(path, chain):
    lines = []
    for line in Path(path).read_text("utf-8").splitlines():
        if line.startswith("ATOM") and len(line) > 21 and line[21] == chain and line[16] in (" ", "A"):
            lines.append(line)
    lines.append("END")
    return "\n".join(lines) + "\n"

def ligand_center(path, chain, resname):
    xs = ys = zs = 0.0
    n = 0
    for line in Path(path).read_text("utf-8").splitlines():
        if line.startswith("HETATM") and len(line) > 27 and line[17:20].strip() == resname and line[21] == chain:
            xs += float(line[30:38]); ys += float(line[38:46]); zs += float(line[46:54]); n += 1
    return (round(xs/n, 2), round(ys/n, 2), round(zs/n, 2)), n

runs = [
    ("braf_v600e", "data/presets/3og7.pdb", "A", "032", "CCCS(=O)(=O)Nc1ccc(F)c(C(=O)C2=C3CC(c4ccc(Cl)cc4)=CN=C3N=C2)c1F"),
    ("mpro", "data/presets/7vh8.pdb", "A", "4WI", "CC(C)(C)[C@H](NC(=O)C(F)(F)F)C(=O)N1C[C@H]2[C@@H]([C@H]1C(=O)N[C@H](C=N)C[C@@H]1CCNC1=O)C2(C)C"),
]
for key, pdb, chain, resname, smiles in runs:
    if presets[key].get("binding_kcal") is not None:
        print(key, "cached", presets[key]["binding_kcal"], flush=True)
        continue
    center, n = ligand_center(pdb, chain, resname)
    print(key, "center", center, "atoms", n, flush=True)
    t0 = time.time()
    out = dock_vina(chain_text(pdb, chain), ligand_smiles=smiles, center=center, box_size=22.0, num_poses=3, cpu=4, exhaustiveness=8)
    print(key, "ok", out.get("ok"), "scores", out.get("scores"), "err", out.get("error"), "t", round(time.time()-t0,1), flush=True)
    if out.get("ok"):
        presets[key]["binding_kcal"] = out["scores"][0]
        presets[key]["binding_method"] = "Vina redock · " + f"{out['scores'][0]:.2f} kcal/mol"
PRESET.write_text(json.dumps(data, indent=1), "utf-8")
print("saved")
