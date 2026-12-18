"""Cached RDKit Morgan-fingerprint similarity against FDA-approved drugs.

The reference library is a curated JSON file of 120 real, FDA-approved small
molecules (generic name, canonical SMILES, clinical class). Morgan fingerprints
(radius 2, 2048 bits) are generated once at import and reused, so a query
against the full library returns in a few milliseconds.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from rdkit import Chem, DataStructs
from rdkit.Chem import AllChem
from rdkit.Chem.Scaffolds import MurckoScaffold

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = REPO_ROOT / "data" / "fda_reference_drugs.json"


def _fingerprint(mol: Chem.Mol) -> Any:
    return AllChem.GetMorganFingerprintAsBitVect(mol, radius=2, nBits=2048)


@lru_cache(maxsize=4)
def _load_library(path: str = str(DEFAULT_PATH)) -> tuple[dict[str, Any], ...]:
    payload = json.loads(Path(path).read_text("utf-8"))
    library: list[dict[str, Any]] = []
    for entry in payload.get("drugs", []):
        name = str(entry.get("name", "")).strip()
        smiles = str(entry.get("smiles", "")).strip()
        if not name or not smiles:
            continue
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            continue
        library.append(
            {
                "name": name,
                "drug_class": str(entry.get("drug_class", "FDA-approved small molecule")),
                "smiles": Chem.MolToSmiles(mol, canonical=True),
                "fp": _fingerprint(mol),
            }
        )
    return tuple(library)


def library_size(path: str | None = None) -> int:
    """Number of valid reference drugs currently cached."""
    return len(_load_library(path or str(DEFAULT_PATH)))


def closest_fda_drugs(smiles: str, top_n: int = 3, path: str | None = None) -> list[dict[str, Any]]:
    """Return the top-N Tanimoto matches in data/fda_reference_drugs.json.

    Raises ValueError for an unparsable query. Similarity is reported to four
    decimals so the UI can show 1.00 for an exact reference match.
    """
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError("invalid SMILES")
    query_fp = _fingerprint(mol)
    library = _load_library(path or str(DEFAULT_PATH))
    from core import rust_bridge

    query_bytes = rust_bridge.fingerprint_bytes(query_fp)
    db_bytes = b"".join(rust_bridge.fingerprint_bytes(entry["fp"]) for entry in library)
    native = rust_bridge.top_k_tanimoto(query_bytes, db_bytes, len(library))
    scored = [
        {
            "name": library[int(index)]["name"],
            "drug_class": library[int(index)]["drug_class"],
            "smiles": library[int(index)]["smiles"],
            "tanimoto": round(float(score), 4),
        }
        for index, score in native["matches"]
    ]
    scored.sort(key=lambda item: (-item["tanimoto"], item["name"]))
    return scored[: max(1, min(int(top_n), 10))]


def murcko_scaffold_smiles(smiles: str) -> str | None:
    """Bemis-Murcko scaffold SMILES, or None for an invalid query.

    Acyclic molecules legitimately produce an empty scaffold, reported as
    None rather than a misleading empty string.
    """
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    try:
        scaffold = MurckoScaffold.MurckoScaffoldSmiles(mol=mol, includeChirality=False)
    except Exception:  # noqa: BLE001
        return None
    return scaffold or None
