"""Cheminformatics helpers for the Hit-to-Lead Lab.

RDKit analog generation is deliberately conservative: analogs are produced by
single, valence-safe atom edits on the seed ligand (halogen swaps, phenolic /
aniline substitutions, ether and morpholine replacements, aromatic
substituents). Every candidate is canonicalised, sanitised and de-duplicated,
so the table only ever contains chemically valid structures.
"""

from __future__ import annotations

import random
from typing import Any

from rdkit import Chem
from rdkit.Chem import Crippen, Descriptors, Lipinski, QED, rdMolDescriptors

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
