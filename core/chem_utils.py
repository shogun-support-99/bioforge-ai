"""Cheminformatics helpers for the Hit-to-Lead Lab.

RDKit analog generation is deliberately conservative: analogs are produced by
single, valence-safe atom edits on the seed ligand (halogen swaps, phenolic /
aniline substitutions, ether and morpholine replacements, aromatic
substituents). Every candidate is canonicalised, sanitised and de-duplicated,
so the table only ever contains chemically valid structures.
"""

from __future__ import annotations

import os
import random
import sys
from functools import lru_cache
from typing import Any

from rdkit import Chem
from rdkit.Chem import Crippen, Descriptors, FilterCatalog, Lipinski, QED, RDConfig, rdDepictor, rdMolDescriptors
from rdkit.Chem.Draw import rdMolDraw2D
from rdkit.Chem.FilterCatalog import FilterCatalogParams

DEFAULT_TARGET = "EGFR"
DEFAULT_SEED_NAME = "Gefitinib"
DEFAULT_SEED_SMILES = "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1"

MAX_ANALOGS = 15
MIN_ANALOGS = 5


def mol_from_smiles(smiles: str) -> Chem.Mol | None:
    if not smiles or not smiles.strip():
        return None
    return Chem.MolFromSmiles(smiles.strip())


def canonical_smiles(smiles: str) -> str | None:
    mol = mol_from_smiles(smiles)
    if mol is None:
        return None
    return Chem.MolToSmiles(mol, canonical=True)


def ligand_properties(smiles: str) -> dict[str, Any]:
    """Lipinski / QED / descriptor block for one molecule."""
    mol = mol_from_smiles(smiles)
    if mol is None:
        raise ValueError("invalid SMILES")

    mw = float(Descriptors.MolWt(mol))
    logp = float(Crippen.MolLogP(mol))
    hbd = int(Lipinski.NumHDonors(mol))
    hba = int(Lipinski.NumHAcceptors(mol))
    tpsa = float(Descriptors.TPSA(mol))
    rotb = int(Lipinski.NumRotatableBonds(mol))
    rings = int(rdMolDescriptors.CalcNumRings(mol))
    heavy = int(mol.GetNumHeavyAtoms())
    qed = float(QED.qed(mol))
    fsp3 = float(rdMolDescriptors.CalcFractionCSP3(mol))

    violations = 0
    if mw > 500:
        violations += 1
    if logp > 5:
        violations += 1
    if hbd > 5:
        violations += 1
    if hba > 10:
        violations += 1

    return {
        "smiles": Chem.MolToSmiles(mol, canonical=True),
        "formula": rdMolDescriptors.CalcMolFormula(mol),
        "mw": round(mw, 2),
        "logp": round(logp, 2),
        "hbd": hbd,
        "hba": hba,
        "tpsa": round(tpsa, 2),
        "rotb": rotb,
        "rings": rings,
        "heavy_atoms": heavy,
        "qed": round(qed, 3),
        "fsp3": round(fsp3, 3),
        "lipinski_violations": violations,
        "lipinski_pass": violations == 0,
    }


def _sanitized(mol: Chem.Mol) -> Chem.Mol | None:
    try:
        Chem.SanitizeMol(mol)
        if mol.GetNumAtoms() == 0:
            return None
        return Chem.Mol(mol)
    except Exception:  # noqa: BLE001 - invalid edit, skip it
        return None


def _change_atom(mol: Chem.Mol, idx: int, atomic_num: int) -> Chem.Mol | None:
    rw = Chem.RWMol(mol)
    rw.GetAtomWithIdx(idx).SetAtomicNum(atomic_num)
    return _sanitized(rw.GetMol())


def _add_atom(
    mol: Chem.Mol,
    idx: int,
    atomic_num: int,
    bond_type: Chem.BondType = Chem.BondType.SINGLE,
) -> Chem.Mol | None:
    rw = Chem.RWMol(mol)
    new_idx = rw.AddAtom(Chem.Atom(atomic_num))
    rw.AddBond(idx, new_idx, bond_type)
    return _sanitized(rw.GetMol())


def _add_two_fluorines(mol: Chem.Mol, idx: int) -> Chem.Mol | None:
    rw = Chem.RWMol(mol)
    for _ in range(2):
        f_idx = rw.AddAtom(Chem.Atom(9))
        rw.AddBond(idx, f_idx, Chem.BondType.SINGLE)
    return _sanitized(rw.GetMol())


def _mutations(mol: Chem.Mol):
    """Yield (label, molecule) single-edit analogs in a deterministic order."""
    atoms = list(mol.GetAtoms())

    # 1) aromatic halogen swaps and heteroatom replacements
    for atom in atoms:
        if not atom.GetIsAromatic():
            continue
        z = atom.GetAtomicNum()
        if z not in (9, 17, 35):
            continue
        idx = atom.GetIdx()
        targets = []
        if z == 9:
            targets = [(17, "F->Cl"), (35, "F->Br"), (8, "F->OH"), (7, "F->NH2"), (6, "F->CH3")]
        elif z == 17:
            targets = [(9, "Cl->F"), (35, "Cl->Br"), (8, "Cl->OH"), (7, "Cl->NH2"), (6, "Cl->CH3")]
        else:
            targets = [(9, "Br->F"), (17, "Br->Cl"), (8, "Br->OH"), (7, "Br->NH2")]
        for new_z, label in targets:
            out = _change_atom(mol, idx, new_z)
            if out is not None:
                yield label, out

    # 2) ether / morpholine oxygen edits
    for atom in atoms:
        if atom.GetAtomicNum() != 8 or atom.GetIsAromatic():
            continue
        idx = atom.GetIdx()
        neighbors = [n for n in atom.GetNeighbors() if n.GetAtomicNum() == 6]
        in_ring = atom.IsInRing()
        if in_ring:
            for new_z, label in ((16, "morpholine O->S"), (7, "morpholine O->NH")):
                out = _change_atom(mol, idx, new_z)
                if out is not None:
                    yield label, out
        elif len(neighbors) >= 2:
            for new_z, label in ((7, "ether O->NH"), (16, "ether O->S")):
                out = _change_atom(mol, idx, new_z)
                if out is not None:
                    yield label, out
            methyl = max(neighbors, key=lambda n: n.GetDegree())
            if methyl.GetAtomicNum() == 6 and methyl.GetDegree() == 1:
                out = _add_atom(mol, methyl.GetIdx(), 6)
                if out is not None:
                    yield "methoxy->ethoxy", out
                out = _add_two_fluorines(mol, methyl.GetIdx())
                if out is not None:
                    yield "methoxy->OCHF2", out

    # 3) aromatic substituents on C-H positions (first six sites only)
    sites = [
        a.GetIdx()
        for a in atoms
        if a.GetIsAromatic()
        and a.GetAtomicNum() == 6
        and a.GetTotalNumHs() > 0
        and not a.IsInRingSize(3)
    ][:6]
    for idx in sites:
        for new_z, label in ((9, "Ar-H->F"), (17, "Ar-H->Cl"), (6, "Ar-H->CH3"), (8, "Ar-H->OH")):
            out = _add_atom(mol, idx, new_z)
            if out is not None:
                yield label, out


def candidate_liabilities(smiles: str) -> dict[str, Any]:
    """Compact SA/PAINS/Brenk block for ranking tables (no SVG)."""
    mol = mol_from_smiles(smiles)
    if mol is None:
        return {"sa_score": None, "pains_count": 0, "brenk_count": 0}
    pains, brenk = structural_alerts(mol)
    return {
        "sa_score": synthetic_accessibility(mol),
        "pains_count": len(pains),
        "brenk_count": len(brenk),
    }


def generate_analogs(seed_smiles: str, count: int = 10, seed: int = 42) -> list[dict[str, Any]]:
    """Generate up to count valid, unique analogs of the seed ligand."""
    count = max(MIN_ANALOGS, min(int(count), MAX_ANALOGS))
    parent = mol_from_smiles(seed_smiles)
    if parent is None:
        raise ValueError("seed ligand SMILES is invalid")

    parent_canon = Chem.MolToSmiles(parent, canonical=True)
    seen = {parent_canon}
    candidates: list[dict[str, Any]] = []

    for label, mol in _mutations(parent):
        try:
            canon = Chem.MolToSmiles(mol, canonical=True)
        except Exception:  # noqa: BLE001
            continue
        if canon in seen:
            continue
        seen.add(canon)
        try:
            props = ligand_properties(canon)
        except Exception:  # noqa: BLE001
            continue
        if props["mw"] < 180 or props["mw"] > 650:
            continue
        if props["qed"] < 0.12:
            continue
        candidates.append(
            {
                "name": "",
                "smiles": canon,
                "transform": label,
                "parent_smiles": parent_canon,
                **{k: v for k, v in props.items() if k != "smiles"},
                **candidate_liabilities(canon),
            }
        )

    rng = random.Random(seed)
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in candidates:
        groups.setdefault(row["transform"], []).append(row)
    for rows in groups.values():
        rng.shuffle(rows)
    ordered_groups = list(groups.values())
    rng.shuffle(ordered_groups)

    chosen: list[dict[str, Any]] = []
    while len(chosen) < count and ordered_groups:
        for rows in ordered_groups:
            if rows and len(chosen) < count:
                chosen.append(rows.pop())
        ordered_groups = [rows for rows in ordered_groups if rows]

    for i, row in enumerate(chosen, start=1):
        row["name"] = f"BF-{i:02d}"
    return chosen


def score_candidate(row: dict[str, Any]) -> float:
    """Composite lead-likeness score in [0, 1]."""
    qed = float(row.get("qed", 0.0))
    tox = float(row.get("tox21", 0.5))
    herg = float(row.get("herg", 0.5))
    violations = int(row.get("lipinski_violations", 0))
    lipinski = max(0.0, 1.0 - violations / 4.0)
    score = 0.45 * qed + 0.25 * (1.0 - tox) + 0.15 * (1.0 - herg) + 0.15 * lipinski
    return round(max(0.0, min(1.0, score)), 4)


def rank_candidates(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for row in rows:
        row["score"] = score_candidate(row)
    return sorted(rows, key=lambda r: r["score"], reverse=True)


def summarize_candidate(row: dict[str, Any]) -> str:
    return (
        f"{row.get('name', 'candidate')} | QED {row.get('qed', 0):.2f} | "
        f"MW {row.get('mw', 0):.0f} | logP {row.get('logp', 0):.2f} | "
        f"Tox21 {100 * float(row.get('tox21', 0)):.0f}% | "
        f"hERG {100 * float(row.get('herg', 0)):.0f}% | "
        f"Ro5 violations {row.get('lipinski_violations', 0)}"
    )

# ---------------------------------------------------------------------------
# v3 Prompt 2: server-side 2D depiction, structural alerts, SA score and
# one-click R-group transforms. Everything here returns lightweight JSON/SVG;
# no RDKit WASM is shipped to the browser.
# ---------------------------------------------------------------------------

_SA_SCORER = None


def _sa_scorer():
    global _SA_SCORER
    if _SA_SCORER is None:
        try:
            sys.path.append(os.path.join(RDConfig.RDContribDir, "SA_Score"))
            import sascorer  # type: ignore

            _SA_SCORER = sascorer
        except Exception:  # noqa: BLE001 - optional RDKit contrib module
            _SA_SCORER = False
    return _SA_SCORER or None


def synthetic_accessibility(mol: Chem.Mol) -> float | None:
    """RDKit SA score: 1 = easy, 10 = hard."""
    scorer = _sa_scorer()
    if scorer is None:
        return None
    try:
        return round(float(scorer.calculateScore(mol)), 2)
    except Exception:  # noqa: BLE001
        return None


@lru_cache(maxsize=1)
def _alert_catalogs():
    def build(kind):
        params = FilterCatalogParams()
        params.AddCatalog(kind)
        return FilterCatalog.FilterCatalog(params)

    return {
        "PAINS": build(FilterCatalogParams.FilterCatalogs.PAINS),
        "Brenk": build(FilterCatalogParams.FilterCatalogs.BRENK),
    }


def structural_alerts(mol: Chem.Mol) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (PAINS, Brenk) matches as compact records."""
    catalogs = _alert_catalogs()
    out: dict[str, list[dict[str, Any]]] = {"PAINS": [], "Brenk": []}
    for name, catalog in catalogs.items():
        try:
            matches = catalog.GetMatches(mol)
        except Exception:  # noqa: BLE001
            matches = []
        seen = set()
        for match in matches:
            description = match.GetDescription()
            if description in seen:
                continue
            seen.add(description)
            out[name].append({"name": description, "catalog": name})
    return out["PAINS"], out["Brenk"]


_R_GROUP_SPECS: tuple[tuple[str, str], ...] = (
    ("fluorine", "+F"),
    ("cf3", "+CF3"),
    ("hydroxyl", "+OH"),
    ("methyl", "+CH3"),
    ("n_methyl", "N-Me"),
    ("methoxy", "+OMe"),
    ("ethyl", "+Et"),
    ("chlorine", "+Cl"),
    ("cyano", "+CN"),
)


def _sanitized_copy(rw: Chem.RWMol) -> Chem.Mol | None:
    try:
        Chem.SanitizeMol(rw)
        if rw.GetNumAtoms() == 0:
            return None
        return Chem.Mol(rw)
    except Exception:  # noqa: BLE001
        return None


def _attach_group(mol: Chem.Mol, site: int, key: str) -> Chem.Mol | None:
    rw = Chem.RWMol(mol)
    if key == "fluorine":
        idx = rw.AddAtom(Chem.Atom(9))
        rw.AddBond(site, idx, Chem.BondType.SINGLE)
    elif key == "chlorine":
        idx = rw.AddAtom(Chem.Atom(17))
        rw.AddBond(site, idx, Chem.BondType.SINGLE)
    elif key == "hydroxyl":
        idx = rw.AddAtom(Chem.Atom(8))
        rw.AddBond(site, idx, Chem.BondType.SINGLE)
    elif key == "methyl":
        idx = rw.AddAtom(Chem.Atom(6))
        rw.AddBond(site, idx, Chem.BondType.SINGLE)
    elif key == "cf3":
        cidx = rw.AddAtom(Chem.Atom(6))
        rw.AddBond(site, cidx, Chem.BondType.SINGLE)
        for _ in range(3):
            fidx = rw.AddAtom(Chem.Atom(9))
            rw.AddBond(cidx, fidx, Chem.BondType.SINGLE)
    elif key == "methoxy":
        oidx = rw.AddAtom(Chem.Atom(8))
        rw.AddBond(site, oidx, Chem.BondType.SINGLE)
        cidx = rw.AddAtom(Chem.Atom(6))
        rw.AddBond(oidx, cidx, Chem.BondType.SINGLE)
    elif key == "ethyl":
        cidx = rw.AddAtom(Chem.Atom(6))
        rw.AddBond(site, cidx, Chem.BondType.SINGLE)
        cidx2 = rw.AddAtom(Chem.Atom(6))
        rw.AddBond(cidx, cidx2, Chem.BondType.SINGLE)
    elif key == "cyano":
        cidx = rw.AddAtom(Chem.Atom(6))
        rw.AddBond(site, cidx, Chem.BondType.SINGLE)
        nidx = rw.AddAtom(Chem.Atom(7))
        rw.AddBond(cidx, nidx, Chem.BondType.TRIPLE)
    else:
        return None
    return _sanitized_copy(rw)


def apply_r_group(smiles: str, key: str) -> dict[str, Any] | None:
    """Apply one deterministic medicinal-chemistry edit to an aromatic C-H.

    N-methylation targets the first aliphatic N-H (aniline N-H as a fallback).
    The first valid aromatic C-H site is used for the other eight groups.
    """
    mol = mol_from_smiles(smiles)
    if mol is None:
        return None
    key = (key or "").strip().lower()
    label = dict(_R_GROUP_SPECS).get(key)
    if label is None:
        return None

    if key == "n_methyl":
        candidates = [
            atom.GetIdx()
            for atom in mol.GetAtoms()
            if atom.GetAtomicNum() == 7 and atom.GetTotalNumHs() > 0 and not atom.GetIsAromatic()
        ]
        for site in candidates:
            out = _attach_group(mol, site, "methyl")
            if out is not None:
                return {"key": key, "label": label, "smiles": Chem.MolToSmiles(out, canonical=True)}
        return None

    sites = [
        atom.GetIdx()
        for atom in mol.GetAtoms()
        if atom.GetIsAromatic() and atom.GetAtomicNum() == 6 and atom.GetTotalNumHs() > 0
    ]
    for site in sites:
        out = _attach_group(mol, site, key)
        if out is not None:
            canon = Chem.MolToSmiles(out, canonical=True)
            if canon != Chem.MolToSmiles(mol, canonical=True):
                return {"key": key, "label": label, "smiles": canon}
    return None


def available_r_groups(smiles: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for key, label in _R_GROUP_SPECS:
        applied = apply_r_group(smiles, key)
        out.append(
            {
                "key": key,
                "label": label,
                "smiles": applied["smiles"] if applied else None,
                "ok": bool(applied),
            }
        )
    return out


def _annotate_r_site(
    svg: str,
    drawer: rdMolDraw2D.MolDraw2DSVG,
    mol: Chem.Mol,
    theme: str = "dark",
) -> str:
    """Add a subtle accent R1 halo to a solvent-facing aromatic carbon."""
    try:
        candidates = [
            atom.GetIdx()
            for atom in mol.GetAtoms()
            if atom.GetAtomicNum() == 6 and atom.GetIsAromatic()
        ]
        if not candidates:
            return svg
        best = max(candidates, key=lambda idx: drawer.GetDrawCoords(idx).x - drawer.GetDrawCoords(idx).y)
        point = drawer.GetDrawCoords(best)
        cx, cy = float(point.x), float(point.y)
        accent = "#38BDF8" if theme == "dark" else "#7C6CF6"
        marker = (
            f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='17' fill='none' "
            f"stroke='{accent}' stroke-width='1.2' stroke-dasharray='4 3' opacity='0.9'/>"
            f"<text x='{cx + 21:.1f}' y='{cy + 4:.1f}' fill='{accent}' "
            "font-family='JetBrains Mono, monospace' font-size='12' font-weight='600'>R1</text>"
        )
        return svg.replace("</svg>", marker + "</svg>")
    except Exception:  # noqa: BLE001 - annotation is cosmetic
        return svg


def render_2d_svg(
    smiles: str,
    width: int = 560,
    height: int = 380,
    theme: str = "dark",
) -> tuple[str, int]:
    """Theme-aware 2D depiction returned as an inline SVG string."""
    mol = mol_from_smiles(smiles)
    if mol is None:
        raise ValueError("invalid SMILES")
    rdDepictor.Compute2DCoords(mol)
    drawer = rdMolDraw2D.MolDraw2DSVG(int(width), int(height))
    options = drawer.drawOptions()
    options.clearBackground = False
    options.bondLineWidth = 2.2
    options.minFontSize = 14
    options.maxFontSize = 22
    if theme == "light":
        options.setAtomPalette(
            {
                6: (0.11, 0.16, 0.23),
                7: (0.05, 0.42, 0.82),
                8: (0.86, 0.20, 0.34),
                16: (0.72, 0.52, 0.06),
                9: (0.05, 0.55, 0.38),
                17: (0.16, 0.56, 0.16),
                35: (0.50, 0.22, 0.72),
            }
        )
    else:
        options.setAtomPalette(
            {
                6: (0.88, 0.90, 0.94),
                7: (0.35, 0.75, 0.98),
                8: (0.98, 0.45, 0.58),
                16: (0.98, 0.78, 0.35),
                9: (0.45, 0.92, 0.70),
                17: (0.55, 0.90, 0.45),
                35: (0.72, 0.55, 0.95),
            }
        )
    drawer.DrawMolecule(mol)
    drawer.FinishDrawing()
    svg = drawer.GetDrawingText()
    svg = _annotate_r_site(svg, drawer, mol, theme)
    # Keep labels legible when the SVG is embedded without external CSS.
    svg = svg.split("?>", 1)[-1].lstrip() if svg.startswith("<?xml") else svg
    svg = svg.replace("<svg ", "<svg style=\"font-family:'JetBrains Mono',monospace\" ", 1)
    return svg, len(svg.encode("utf-8"))


def inspect_molecule(
    smiles: str,
    name: str = "",
    width: int = 560,
    height: int = 380,
    theme: str = "dark",
    render: bool = True,
) -> dict[str, Any]:
    """Full server-side workbench payload for one molecule."""
    mol = mol_from_smiles(smiles)
    if mol is None:
        raise ValueError("invalid SMILES")
    canon = Chem.MolToSmiles(mol, canonical=True)
    props = ligand_properties(canon)
    pains, brenk = structural_alerts(mol)
    sa = synthetic_accessibility(mol)
    svg, svg_bytes = render_2d_svg(canon, width=width, height=height, theme=theme) if render else ("", 0)
    return {
        "ok": True,
        "name": name or "Seed ligand",
        "smiles": canon,
        "input_smiles": smiles,
        "svg": svg,
        "svg_bytes": svg_bytes,
        "width": int(width),
        "height": int(height),
        "properties": props,
        "sa_score": sa,
        "pains": pains,
        "brenk": brenk,
        "alert_count": len(pains) + len(brenk),
        "r_groups": available_r_groups(canon),
        "source": "RDKit MolDraw2DSVG + FilterCatalog (PAINS/Brenk) + SA_Score",
        "disclaimer": "Computational depiction and structural alerts; not an assay result.",
    }
