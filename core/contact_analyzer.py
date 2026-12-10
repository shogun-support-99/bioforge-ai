"""Protein-ligand contact geometry for the v3 contact inspector.

The module is intentionally dependency-light: Biopython parses the receptor and
RDKit parses the ligand SDF.  Every contact row carries the two atomic
coordinates so the browser can draw a dashed cylinder without re-parsing the
structure.
"""

from __future__ import annotations

from io import StringIO
from typing import Any, Iterable

from Bio.PDB import PDBParser
from rdkit import Chem

HBOND_MAX_A = 3.5
HYDROPHOBIC_MAX_A = 4.0
CLASH_MAX_A = 2.5
COVALENT_MAX_A = 2.05

CONTACT_ORDER = {"hbond": 0, "hydrophobic": 1, "covalent": 2, "clash": 3}
CONTACT_LABELS = {
    "hbond": "H-bond",
    "hydrophobic": "Hydrophobic",
    "covalent": "Covalent",
    "clash": "Clash",
}
POLAR_ELEMENTS = {"N", "O"}


def _norm_element(value: str | None) -> str:
    return (value or "C").strip().upper()


def _classify(protein_element: str, ligand_element: str, distance: float) -> str | None:
    """Classify one heavy-atom pair using the v3 geometric thresholds."""
    if distance <= COVALENT_MAX_A and {protein_element, ligand_element} == {"C", "S"}:
        return "covalent"
    if distance < CLASH_MAX_A:
        return "clash"
    if distance <= HBOND_MAX_A and protein_element in POLAR_ELEMENTS and ligand_element in POLAR_ELEMENTS:
        return "hbond"
    if distance <= HYDROPHOBIC_MAX_A and protein_element == "C" and ligand_element == "C":
        return "hydrophobic"
    return None


def _parse_protein(protein_pdb: str, chain: str | None) -> list[dict[str, Any]]:
    structure = PDBParser(QUIET=True).get_structure("receptor", StringIO(protein_pdb))
    atoms: list[dict[str, Any]] = []
    for model in structure:
        for residue in model.get_residues():
            if residue.id[0] != " ":
                continue
            residue_chain = residue.get_parent().id
            if chain and residue_chain != chain:
                continue
            for atom in residue.get_atoms():
                element = _norm_element(atom.element)
                if element == "H":
                    continue
                atoms.append(
                    {
                        "name": atom.get_name().strip(),
                        "element": element,
                        "coord": tuple(float(value) for value in atom.coord),
                        "resname": residue.get_resname().strip(),
                        "resi": int(residue.id[1]),
                        "chain": residue_chain,
                    }
                )
        break
    return atoms


def _parse_ligand(ligand_sdf: str) -> list[dict[str, Any]]:
    mol = Chem.MolFromMolBlock(ligand_sdf, removeHs=False, sanitize=True)
    if mol is None:
        mol = Chem.MolFromMolBlock(ligand_sdf, removeHs=False, sanitize=False)
    if mol is None or mol.GetNumConformers() == 0:
        raise ValueError("ligand SDF could not be parsed with 3D coordinates")

    conformer = mol.GetConformer()
    atoms: list[dict[str, Any]] = []
    heavy_index = 0
    for index, atom in enumerate(mol.GetAtoms()):
        element = _norm_element(atom.GetSymbol())
        if element == "H":
            continue
        heavy_index += 1
        point = conformer.GetAtomPosition(index)
        atoms.append(
            {
                "name": f"{element}{heavy_index}",
                "element": element,
                "coord": (float(point.x), float(point.y), float(point.z)),
            }
        )
    return atoms


def _distance(left: tuple[float, float, float], right: tuple[float, float, float]) -> float:
    return (
        (left[0] - right[0]) ** 2
        + (left[1] - right[1]) ** 2
        + (left[2] - right[2]) ** 2
    ) ** 0.5


def analyze_contacts(
    protein_pdb: str,
    ligand_sdf: str,
    chain: str | None = None,
    *,
    hbond_max: float = HBOND_MAX_A,
    hydrophobic_max: float = HYDROPHOBIC_MAX_A,
    clash_max: float = CLASH_MAX_A,
    covalent_max: float = COVALENT_MAX_A,
    max_per_type: int = 24,
) -> dict[str, Any]:
    """Return one closest contact per residue/type with drawable coordinates."""
    if not protein_pdb.strip():
        raise ValueError("protein PDB is empty")
    protein_atoms = _parse_protein(protein_pdb, chain)
    ligand_atoms = _parse_ligand(ligand_sdf)
    if not protein_atoms:
        raise ValueError("protein PDB has no ATOM records")
    if not ligand_atoms:
        raise ValueError("ligand SDF has no heavy atoms")

    best: dict[tuple[int, str], dict[str, Any]] = {}
    for ligand_atom in ligand_atoms:
        ligand_element = ligand_atom["element"]
        for protein_atom in protein_atoms:
            distance = _distance(ligand_atom["coord"], protein_atom["coord"])
            if distance > max(hbond_max, hydrophobic_max, clash_max, covalent_max):
                continue
            kind = _classify(protein_atom["element"], ligand_element, distance)
            if kind is None:
                continue
            key = (protein_atom["resi"], kind)
            if key in best and distance >= best[key]["distance"]:
                continue
            label = f"{protein_atom['resname']}{protein_atom['resi']}"
            best[key] = {
                "id": (
                    f"{protein_atom['chain']}:{protein_atom['resi']}:{kind}:"
                    f"{protein_atom['name']}:{ligand_atom['name']}"
                ),
                "type": kind,
                "label": label,
                "chain": protein_atom["chain"],
                "resi": protein_atom["resi"],
                "resname": protein_atom["resname"],
                "protein_atom": protein_atom["name"],
                "ligand_atom": ligand_atom["name"],
                "distance": round(distance, 2),
                "protein_xyz": [round(value, 3) for value in protein_atom["coord"]],
                "ligand_xyz": [round(value, 3) for value in ligand_atom["coord"]],
            }

    rows = sorted(
        best.values(),
        key=lambda row: (CONTACT_ORDER.get(row["type"], 9), row["distance"]),
    )
    if max_per_type > 0:
        limited: list[dict[str, Any]] = []
        counts = {"hbond": 0, "hydrophobic": 0, "covalent": 0, "clash": 0}
        for row in rows:
            if counts.get(row["type"], 0) >= max_per_type:
                continue
            counts[row["type"]] = counts.get(row["type"], 0) + 1
            limited.append(row)
        rows = sorted(
            limited,
            key=lambda row: (CONTACT_ORDER.get(row["type"], 9), row["distance"]),
        )

    summary = {
        "total": len(rows),
        "hbond": sum(1 for row in rows if row["type"] == "hbond"),
        "hydrophobic": sum(1 for row in rows if row["type"] == "hydrophobic"),
        "covalent": sum(1 for row in rows if row["type"] == "covalent"),
        "clash": sum(1 for row in rows if row["type"] == "clash"),
        "residues": len({(row["chain"], row["resi"]) for row in rows}),
        "min_distance": min((row["distance"] for row in rows), default=None),
        "top_contact": rows[0]["label"] if rows else None,
    }
    return {
        "ok": bool(rows),
        "contacts": rows,
        "summary": summary,
        "thresholds": {
            "hbond": hbond_max,
            "hydrophobic": hydrophobic_max,
            "clash": clash_max,
            "covalent": covalent_max,
        },
        "protein_atom_count": len(protein_atoms),
        "ligand_atom_count": len(ligand_atoms),
    }
