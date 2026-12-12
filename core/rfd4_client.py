"""NVIDIA RFD4-Proteina NIM client with honest cached fallbacks.

The hosted API contract is the documented generation task with an inline
annotated mmCIF. No credential is ever written to the request cache. Fresh
live results are cached by SHA-1 for 24 hours; unavailable/rate-limited calls
fall back to the separately labelled RFD4 reference bundle.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from core import protein_profiler

ROOT = Path(__file__).resolve().parents[1]
PRESET_PATH = ROOT / "data" / "presets" / "rfd4_designs.json"
COMPONENT_PATH = ROOT / "data" / "presets" / "rfd4_components.cif"
CACHE_DIR = ROOT / "data" / "cache" / "rfd4"
RFD4_URL = "https://health.api.nvidia.com/v1/biology/ipd/rfd4-proteina/generative"
LIVE_SOURCE = "Live NVIDIA RFD4-Proteina NIM"
REFERENCE_SOURCE = "Cached RFD4-Proteina Reference"
CACHE_TTL_S = 24 * 60 * 60
TIMEOUT_S = 75.0

TASKS: dict[str, dict[str, Any]] = {
    "monomer": {
        "label": "De Novo Monomer",
        "description": "Unconditioned single-chain protein generated from noise.",
        "default_length": 60,
        "default_steps": 20,
        "min_length": 30,
        "max_length": 160,
        "target": None,
    },
    "egfr_binder": {
        "label": "EGFR Binder",
        "description": "Miniprotein grown against the held EGFR kinase-domain surface (2ITY).",
        "default_length": 60,
        "default_steps": 20,
        "min_length": 40,
        "max_length": 100,
        "target": "EGFR",
        "pdb_path": ROOT / "data" / "presets" / "2ity.pdb",
        "pdb_id": "2ITY",
        "chain": "A",
        "hotspots": [11, 42, 86],
    },
    "braf_binder": {
        "label": "BRAF Binder",
        "description": "Miniprotein grown against the held BRAF kinase-domain surface (4MNE).",
        "default_length": 60,
        "default_steps": 20,
        "min_length": 40,
        "max_length": 100,
        "target": "BRAF",
        "pdb_path": ROOT / "data" / "presets" / "4mne.pdb",
        "pdb_id": "4MNE",
        "chain": "B",
        "hotspots": [9, 47, 93],
    },
}

AA3 = {
    "ALA": "A", "ARG": "R", "ASN": "N", "ASP": "D", "CYS": "C",
    "GLN": "Q", "GLU": "E", "GLY": "G", "HIS": "H", "ILE": "I",
    "LEU": "L", "LYS": "K", "MET": "M", "PHE": "F", "PRO": "P",
    "SER": "S", "THR": "T", "TRP": "W", "TYR": "Y", "VAL": "V",
}
ATOM_COLUMNS = [
    "_atom_site.group_PDB", "_atom_site.type_symbol", "_atom_site.label_atom_id",
    "_atom_site.label_alt_id", "_atom_site.label_comp_id", "_atom_site.label_asym_id",
    "_atom_site.label_entity_id", "_atom_site.label_seq_id", "_atom_site.pdbx_PDB_ins_code",
    "_atom_site.auth_seq_id", "_atom_site.auth_comp_id", "_atom_site.auth_asym_id",
    "_atom_site.auth_atom_id", "_atom_site.B_iso_or_equiv", "_atom_site.occupancy",
    "_atom_site.pdbx_formal_charge", "_atom_site.annotation_expsegmax_1_residue",
    "_atom_site.mask_index_1_residue", "_atom_site.mask_expsegmax_1_residue",
    "_atom_site.mask_hotspot_1_atom", "_atom_site.mask_sequence_1_residue",
    "_atom_site.condition_hbond_1_atom", "_atom_site.condition_index-group_1_token",
    "_atom_site.annotation_expsegmin_1_residue", "_atom_site.mask_expsegmin_1_residue",
    "_atom_site.mask_coordinate_1_atom", "_atom_site.annotation_src-component_1_atom",
    "_atom_site.atom_array_index", "_atom_site.Cartn_x", "_atom_site.Cartn_y",
    "_atom_site.Cartn_z", "_atom_site.pdbx_PDB_model_num", "_atom_site.id",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _key() -> str:
    """Read the process credential, with an optional local .env fallback."""
    key = os.getenv("NVIDIA_API_KEY", "").strip()
    if key:
        return key
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text("utf-8").splitlines():
            if line.strip().startswith("NVIDIA_API_KEY="):
                return line.split("=", 1)[1].strip().strip("'\"") if len(line.split("=", 1)) == 2 else ""
    return ""


def _sha1(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha1(encoded).hexdigest()


def monomer_cif(length: int) -> str:
    """Documented poly-glycine noise template; coordinates are ignored."""
    lines = [
        "data_structure", "#", "loop_",
        "_atom_site.group_PDB", "_atom_site.type_symbol", "_atom_site.label_atom_id",
        "_atom_site.label_alt_id", "_atom_site.label_comp_id", "_atom_site.label_asym_id",
        "_atom_site.label_entity_id", "_atom_site.label_seq_id", "_atom_site.pdbx_PDB_ins_code",
        "_atom_site.auth_seq_id", "_atom_site.auth_comp_id", "_atom_site.auth_asym_id",
        "_atom_site.auth_atom_id", "_atom_site.Cartn_x", "_atom_site.Cartn_y", "_atom_site.Cartn_z",
        "_atom_site.pdbx_PDB_model_num", "_atom_site.id",
    ]
    atom_id = 0
    for resi in range(1, length + 1):
        for atom, x in (("N", (resi - 1) * 3.8), ("CA", (resi - 1) * 3.8 + 1.5),
                        ("C", (resi - 1) * 3.8 + 3.0), ("O", (resi - 1) * 3.8 + 3.6)):
            atom_id += 1
            element = "C" if atom in ("CA", "C") else atom
            lines.append(
                f"ATOM {element} {atom} . GLY A 1 {resi} . {resi} GLY A {atom} "
                f"{x:.1f} 0.0 0.0 1 {atom_id}"
            )
    lines.append("#")
    return "\n".join(lines) + "\n"



def _target_residues(task: str) -> list[dict[str, Any]]:
    meta = TASKS[task]
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for line in Path(meta["pdb_path"]).read_text("utf-8").splitlines():
        if not line.startswith("ATOM") or len(line) < 54:
            continue
        if line[21] != meta["chain"] or line[16] not in (" ", "A"):
            continue
        comp = line[17:20].strip().upper()
        if comp not in AA3:
            continue
        atom = line[12:16].strip()
        element = (line[76:78].strip() if len(line) >= 78 else "") or atom[0]
        if element.upper() == "H" or atom.startswith("H"):
            continue
        key = (line[22:26].strip(), line[26:27].strip())
        residue = grouped.setdefault(key, {"comp": comp, "auth_seq": key[0], "icode": key[1], "atoms": []})
        try:
            xyz = (float(line[30:38]), float(line[38:46]), float(line[46:54]))
            bfactor = float(line[60:66]) if len(line) >= 66 else 50.0
        except ValueError:
            continue
        residue["atoms"].append({"atom": atom, "element": element.upper(), "xyz": xyz, "bfactor": bfactor})
    residues = [row for row in grouped.values() if any(a["atom"] == "CA" for a in row["atoms"])]
    if not residues:
        raise ValueError(f"no parseable target residues for {task}")
    return residues


def _polymer_header(task: str, residues: list[dict[str, Any]], length: int) -> str:
    sequence = "".join(AA3[row["comp"]] for row in residues)
    span = f"{length}-{length}"
    lines = [
        f"data_bioforge_{task}", "#", f"_entry.id bioforge_{task}", "#",
        "loop_", "_entity.id", "_entity.type", "_entity.pdbx_description",
        "0 polymer .", "1 polymer .", "#",
        "loop_", "_entity_poly.entity_id", "_entity_poly.type", "_entity_poly.nstd_linkage",
        "_entity_poly.nstd_monomer", "_entity_poly.pdbx_seq_one_letter_code",
        "_entity_poly.pdbx_seq_one_letter_code_can", "_entity_poly.pdbx_strand_id",
        "_entity_poly.pdbx_target_identifier",
        f"0 polypeptide(L) no no ;{sequence}; ;{sequence}; B ?",
        f"1 polypeptide(L) no yes X X A ?",
        "#", "loop_", "_entity_poly_seq.entity_id", "_entity_poly_seq.hetero",
        "_entity_poly_seq.mon_id", "_entity_poly_seq.num",
    ]
    for index, residue in enumerate(residues, start=1):
        lines.append(f"0 n {residue['comp']} {residue['auth_seq']}")
    lines.extend([f"1 n {span} 1", "#"])
    return "\n".join(lines) + "\n"


def binder_cif(task: str, length: int) -> str:
    """Build an annotated target+binder mmCIF in the released NIM dialect."""
    if task not in ("egfr_binder", "braf_binder"):
        raise ValueError("binder task required")
    residues = _target_residues(task)
    span = f"{length}-{length}"
    components = COMPONENT_PATH.read_text("utf-8").replace("80-150", span)
    atom_start = components.find("loop_\n_atom_site.group_PDB")
    if atom_start < 0:
        raise ValueError("RFD4 component template is missing atom columns")
    atom_end = components.find("loop_\n_chem_comp_atom.comp_id")
    prefix = components[:atom_start]
    suffix = components[atom_end:] if atom_end >= 0 else ""
    lines = [_polymer_header(task, residues, length), prefix, "loop_", *ATOM_COLUMNS]
    atom_id = 1
    lines.append(
        f"HETATM X UNK . {span} A 1 1 . 1 {span} A UNK nan 0.0 ? "
        f"{length} True True False False 0 1 {length} True False . 0 nan nan nan 1 {atom_id}"
    )
    hotspots = set(TASKS[task]["hotspots"])
    for resi, residue in enumerate(residues, start=1):
        auth_seq = residue["auth_seq"]
        for atom in residue["atoms"]:
            atom_id += 1
            x, y, z = atom["xyz"]
            lines.append(
                f"ATOM {atom['element']} {atom['atom']} . {residue['comp']} B 0 {auth_seq} . "
                f"{auth_seq} {residue['comp']} B {atom['atom']} {atom['bfactor']:.2f} 1.0 ? "
                f"-1 True False {str(resi in hotspots)} True 0 0 -1 False True A{auth_seq} "
                f"{atom_id - 1} {x:.3f} {y:.3f} {z:.3f} 1 {atom_id}"
            )
    first_seq, last_seq = residues[0]["auth_seq"], residues[-1]["auth_seq"]
    lines.extend(["#", f"_rfd_design.sampled_contig {span},/0,A{first_seq}-{last_seq}", "#", suffix])
    return "\n".join(lines) + "\n"


def build_request(task: str, length: int, diffusion_steps: int) -> dict[str, Any]:
    if task not in TASKS:
        raise ValueError(f"unknown RFD4 task: {task}")
    cif = monomer_cif(length) if task == "monomer" else binder_cif(task, length)
    return {
        "task": "generation",
        "input": {
            "format": "annotated_cif",
            "example_id": f"bioforge_{task}_{length}",
            "file": {"filename": f"bioforge_{task}_{length}.cif", "content": cif},
        },
        "sampling": {
            "num_steps": diffusion_steps,
            "recycle_strategy": "thinking_low",
            "num_replicates": 1,
            "batch_size": 1,
        },
        "metrics": {"tags": ["design", "interchain_interactions"] if task != "monomer" else ["design"]},
        "output": {"structure_format": "mmcif", "include_sequence": True},
    }



def _float_metric(metrics: dict[str, Any], key: str) -> float | None:
    value = metrics.get(key)
    return float(value) if isinstance(value, (int, float)) and math.isfinite(float(value)) else None


def _cif_atoms(mmcif_data: str) -> list[dict[str, Any]]:
    """Small whitespace-mmCIF reader for structural QC and viewer metadata."""
    lines = mmcif_data.splitlines()
    columns: list[str] = []
    rows: list[dict[str, Any]] = []
    in_loop = False
    for line in lines:
        if line.startswith("_atom_site."):
            columns.append(line.strip())
            in_loop = True
            continue
        if in_loop and (line.startswith("ATOM ") or line.startswith("HETATM ")):
            values = line.split()
            if len(values) >= len(columns):
                row = dict(zip(columns, values))
                try:
                    row["_xyz"] = (
                        float(row["_atom_site.Cartn_x"]),
                        float(row["_atom_site.Cartn_y"]),
                        float(row["_atom_site.Cartn_z"]),
                    )
                except (KeyError, ValueError):
                    continue
                rows.append(row)
        elif in_loop and columns and not line.strip():
            continue
        elif in_loop and columns and not line.startswith(("#", "loop_")):
            break
    return rows


def _structural_qc(mmcif_data: str) -> dict[str, float | int | None]:
    atoms = _cif_atoms(mmcif_data)
    residue_keys = {
        (
            row.get("_atom_site.label_asym_id"),
            row.get("_atom_site.label_seq_id") or row.get("_atom_site.auth_seq_id"),
            row.get("_atom_site.pdbx_PDB_ins_code"),
        )
        for row in atoms
        if row.get("_atom_site.group_PDB") == "ATOM"
    }
    clash_pairs = 0
    compared = 0
    by_residue: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for atom in atoms:
        if atom.get("_atom_site.group_PDB") != "ATOM":
            continue
        key = (atom.get("_atom_site.label_asym_id"), atom.get("_atom_site.label_seq_id"))
        by_residue.setdefault(key, []).append(atom)
    residue_items = list(by_residue.items())
    for index, (key_a, atoms_a) in enumerate(residue_items):
        for key_b, atoms_b in residue_items[index + 1:]:
            if key_a == key_b:
                continue
            if key_a[0] == key_b[0]:
                try:
                    if abs(int(key_a[1]) - int(key_b[1])) <= 1:
                        continue
                except (TypeError, ValueError):
                    pass
            for atom_a in atoms_a:
                for atom_b in atoms_b:
                    compared += 1
                    distance_sq = sum((a - b) ** 2 for a, b in zip(atom_a["_xyz"], atom_b["_xyz"]))
                    if distance_sq < 2.25:
                        clash_pairs += 1
    bond_checks = 0
    bond_bad = 0
    for residue_atoms in by_residue.values():
        positions = {a.get("_atom_site.label_atom_id"): a["_xyz"] for a in residue_atoms}
        for left, right, ideal in (("N", "CA", 1.46), ("CA", "C", 1.52), ("C", "O", 1.23)):
            if left in positions and right in positions:
                bond_checks += 1
                distance = math.sqrt(sum((a - b) ** 2 for a, b in zip(positions[left], positions[right])))
                if abs(distance - ideal) > 0.25:
                    bond_bad += 1
    for (chain_a, seq_a), atoms_a in residue_items:
        for (chain_b, seq_b), atoms_b in residue_items:
            if chain_a != chain_b:
                continue
            try:
                adjacent = int(seq_b) == int(seq_a) + 1
            except (TypeError, ValueError):
                adjacent = False
            if not adjacent:
                continue
            pos_a = {a.get("_atom_site.label_atom_id"): a["_xyz"] for a in atoms_a}
            pos_b = {a.get("_atom_site.label_atom_id"): a["_xyz"] for a in atoms_b}
            if "C" in pos_a and "N" in pos_b:
                bond_checks += 1
                distance = math.sqrt(sum((a - b) ** 2 for a, b in zip(pos_a["C"], pos_b["N"])))
                if abs(distance - 1.33) > 0.25:
                    bond_bad += 1
    return {
        "residue_count": len(residue_keys),
        "clash_fraction": round(clash_pairs / compared, 6) if compared else 0.0,
        "bond_violations": round(bond_bad / bond_checks, 6) if bond_checks else 0.0,
    }


def _normalize(task: str, payload: dict[str, Any], response: dict[str, Any], *, source: str) -> dict[str, Any]:
    designs = response.get("designs") or []
    if not designs:
        raise ValueError("RFD4 returned no designs")
    design = designs[0]
    structure = design.get("structure") or {}
    mmcif_data = structure.get("content") or ""
    full_sequence = (design.get("sequence") or "").strip()
    if not mmcif_data.startswith("data_") or not full_sequence:
        raise ValueError("RFD4 response is missing mmCIF or sequence")
    sequence = full_sequence
    if task != "monomer":
        # RFD4 concatenates the designed chain A followed by the held target.
        target_count = len(_target_residues(task))
        binder_count = max(1, len(full_sequence) - target_count)
        sequence = full_sequence[:binder_count]
    metrics = design.get("metrics") or {}
    qc = _structural_qc(mmcif_data)
    clash = _float_metric(metrics, "clash_metrics.frac_atoms_clashing_1p5A")
    bonds = _float_metric(metrics, "bond_length_metrics.bond_length.frac_unreasonable")
    schedule = response.get("schedule") or {}
    diagnostics = design.get("diagnostics") or {}
    return {
        "ok": True,
        "task": task,
        "task_label": TASKS[task]["label"],
        "target": TASKS[task].get("target"),
        "mmcif_data": mmcif_data,
        "sequence": sequence,
        "source": source,
        "is_live": source == LIVE_SOURCE,
        "cached": False,
        "retrieved_at": _now(),
        "request_id": response.get("request_id"),
        "model": (response.get("model") or {}).get("model_name") or "rfd4-proteina",
        "clash_fraction": clash if clash is not None else qc["clash_fraction"],
        "bond_violations": bonds if bonds is not None else qc["bond_violations"],
        "residue_count": len(sequence) if task != "monomer" else (diagnostics.get("num_designed_residues") or qc["residue_count"]),
        "structure_residue_count": qc["residue_count"],
        "diffusion_steps": schedule.get("num_steps") or payload["sampling"]["num_steps"],
        "warnings": response.get("warnings") or [],
        "notice": None,
        "reference": False,
        "protparam": protein_profiler.profile_sequence(sequence),
    }


def _cache_path(digest: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR / f"{digest}.json"


def _fresh_cache(digest: str) -> dict[str, Any] | None:
    path = _cache_path(digest)
    if not path.exists() or time.time() - path.stat().st_mtime > CACHE_TTL_S:
        return None
    try:
        result = json.loads(path.read_text("utf-8"))
        result["cached"] = True
        result["notice"] = "24h cache hit; provenance is a successful live NVIDIA NIM response."
        return result
    except (OSError, ValueError):
        return None


def _write_cache(digest: str, result: dict[str, Any]) -> None:
    path = _cache_path(digest)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(result, separators=(",", ":")), "utf-8")
    temp.replace(path)


def reference_designs() -> dict[str, dict[str, Any]]:
    bundle = json.loads(PRESET_PATH.read_text("utf-8"))
    output: dict[str, dict[str, Any]] = {}
    for item in bundle.get("designs", []):
        result = dict(item)
        result["source"] = REFERENCE_SOURCE
        result["is_live"] = False
        result["cached"] = True
        result["reference"] = True
        result["protparam"] = protein_profiler.profile_sequence(result.get("sequence", ""))
        output[result["task"]] = result
    return output


def _fallback(task: str, length: int, steps: int, reason: str) -> dict[str, Any]:
    references = reference_designs()
    if task not in references:
        raise RuntimeError(f"no cached RFD4 reference for {task}; live error: {reason}")
    result = references[task]
    result["requested_length"] = length
    result["requested_diffusion_steps"] = steps
    mismatch = result.get("residue_count") != length or result.get("diffusion_steps") != steps
    result["notice"] = (
        f"Live NIM unavailable ({reason}); showing the cached RFD4 reference"
        + (" for this task; requested controls differ from the reference." if mismatch else ".")
    )
    return result


def design(task: str, length: int, diffusion_steps: int, *, force_live: bool = False) -> dict[str, Any]:
    payload = build_request(task, length, diffusion_steps)
    digest = _sha1(payload)
    if not force_live:
        cached = _fresh_cache(digest)
        if cached:
            if not cached.get("protparam"):
                cached["protparam"] = protein_profiler.profile_sequence(cached.get("sequence", ""))
            return cached
    key = _key()
    if not key:
        return _fallback(task, length, diffusion_steps, "NVIDIA_API_KEY not configured")
    started = time.perf_counter()
    try:
        response = requests.post(
            RFD4_URL,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "NVCF-POLL-SECONDS": "75",
            },
            json=payload,
            timeout=TIMEOUT_S,
        )
        if response.status_code != 200:
            reason = f"HTTP {response.status_code}"
            if response.status_code == 429:
                reason += " rate limit"
            elif response.status_code == 403:
                reason += " trial access denied"
            return _fallback(task, length, diffusion_steps, reason)
        result = _normalize(task, payload, response.json(), source=LIVE_SOURCE)
        result["elapsed_ms"] = round((time.perf_counter() - started) * 1000)
        _write_cache(digest, result)
        return result
    except requests.RequestException as exc:
        reason = str(exc).replace(key, "[redacted]")[:180] or type(exc).__name__
        return _fallback(task, length, diffusion_steps, reason)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        return _fallback(task, length, diffusion_steps, f"invalid NIM response: {str(exc)[:140]}")


def preset_payload() -> dict[str, Any]:
    references = reference_designs()
    tasks = []
    for key, meta in TASKS.items():
        reference = references.get(key)
        tasks.append({
            "id": key,
            "label": meta["label"],
            "description": meta["description"],
            "target": meta.get("target"),
            "default_length": meta["default_length"],
            "default_steps": meta["default_steps"],
            "min_length": meta["min_length"],
            "max_length": meta["max_length"],
            "reference_available": reference is not None,
            "reference_source": REFERENCE_SOURCE if reference else None,
        })
    return {
        "ok": True,
        "endpoint": RFD4_URL,
        "timeout_s": TIMEOUT_S,
        "cache_ttl_hours": 24,
        "tasks": tasks,
        "designs": references,
    }
