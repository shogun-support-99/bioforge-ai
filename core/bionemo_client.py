"""NVIDIA BioNeMo (ESMFold / DiffDock) client with SHA-1 disk caching.

Every external inference call is keyed by a SHA-1 of its canonical payload and
stored under data/cache/. Repeated demo clicks therefore consume zero API
quota and zero extra laptop RAM (all work happens on biotech-lab).

Fallbacks:
  * ESMFold: a caller-supplied local PDB (preset) when the NIM is unreachable.
  * DiffDock: local AutoDock Vina + Meeko on CPU (2 threads by default).

Nothing here ever logs or returns an API key.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

import requests

from core import protein_profiler

log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[1]
STANDARD_AA = set("ACDEFGHIKLMNPQRSTVWY")
MAX_SEQUENCE_LEN = 1024

ESMFOLD_URL = "https://health.api.nvidia.com/v1/biology/nvidia/esmfold"
ESM_ATLAS_URL = "https://api.esmatlas.com/foldSequence/v1/pdb/"
ESM_ATLAS_MAX_LEN = 400
# The PDF uses the /biology/mit/diffdock path; NVIDIA's current API reference
# documents /molecular-docking/diffdock/generate. Try both, in this order.
DIFFDOCK_URLS = (
    "https://health.api.nvidia.com/v1/biology/mit/diffdock",
    "https://health.api.nvidia.com/v1/molecular-docking/diffdock/generate",
)


# --------------------------------------------------------------------------- #
# cache
# --------------------------------------------------------------------------- #
def cache_dir() -> Path:
    raw = os.getenv("CACHE_DIR", "").strip()
    path = Path(raw) if raw else REPO_ROOT / "data" / "cache"
    if not path.is_absolute():
        path = REPO_ROOT / path
    path.mkdir(parents=True, exist_ok=True)
    return path


def sha1_key(payload: Any) -> str:
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()


def _cache_path(key: str) -> Path:
    return cache_dir() / f"{key}.json"


def cache_get(key: str, max_age_s: float | None = None) -> dict[str, Any] | None:
    path = _cache_path(key)
    if not path.exists():
        return None
    if max_age_s is not None and (time.time() - path.stat().st_mtime) > max_age_s:
        return None
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def cache_put(key: str, payload: dict[str, Any]) -> None:
    path = _cache_path(key)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), "utf-8")
    os.replace(tmp, path)


def cache_stats() -> dict[str, Any]:
    files = list(cache_dir().glob("*.json"))
    total = sum(f.stat().st_size for f in files)
    return {"files": len(files), "bytes": total, "path": str(cache_dir())}


def cache_clear() -> int:
    removed = 0
    for f in cache_dir().glob("*.json"):
        try:
            f.unlink()
            removed += 1
        except OSError:
            pass
    return removed


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _nvidia_key() -> str:
    key = os.getenv("NVIDIA_API_KEY", "").strip()
    if not key:
        raise RuntimeError("NVIDIA_API_KEY is not set")
    return key


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {_nvidia_key()}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def clean_sequence(sequence: str, max_len: int = MAX_SEQUENCE_LEN) -> tuple[str, dict[str, Any]]:
    """Uppercase, strip whitespace/numbers, keep the 20 standard amino acids."""
    raw = "".join((sequence or "").split()).upper()
    kept = [aa for aa in raw if aa in STANDARD_AA]
    cleaned = "".join(kept)[:max_len]
    stats = {
        "input_len": len(raw),
        "kept_len": len(cleaned),
        "removed": len(raw) - len(cleaned),
        "truncated": len("".join(kept)) > max_len,
        "max_len": max_len,
    }
    return cleaned, stats


def mean_plddt_from_pdb(pdb_text: str) -> float | None:
    """Mean pLDDT from CA B-factors (ESMFold convention)."""
    try:
        from io import StringIO

        from Bio.PDB import PDBParser

        structure = PDBParser(QUIET=True).get_structure("bf", StringIO(pdb_text))
        values: list[float] = []
        for model in structure:
            for chain in model:
                for residue in chain:
                    if "CA" in residue:
                        b = float(residue["CA"].get_bfactor())
                        if 0.0 < b <= 100.0:
                            values.append(b)
            break
        if not values:
            return None
        return round(sum(values) / len(values), 2)
    except Exception:  # noqa: BLE001 - confidence is optional metadata
        return None


def _sdf_from_smiles(smiles: str) -> str:
    from rdkit import Chem
    from rdkit.Chem import AllChem

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError(f"invalid SMILES: {smiles[:60]}")
    mol = Chem.AddHs(mol)
    params = AllChem.ETKDGv3()
    params.randomSeed = 42
    if AllChem.EmbedMolecule(mol, params) != 0:
        raise RuntimeError("RDKit could not embed the ligand conformer")
    try:
        AllChem.MMFFOptimizeMolecule(mol, maxIters=200)
    except Exception:  # noqa: BLE001
        pass
    return Chem.MolToMolBlock(mol)


def _first_sdf_block(sdf_text: str) -> str:
    if "$$$$" in sdf_text:
        block = sdf_text.split("$$$$", 1)[0].rstrip()
        return block + "\n$$$$\n"
    return sdf_text




def _redact(text: str) -> str:
    """Remove key-like and account-like identifiers from error text."""
    text = re.sub(r"nvapi-[A-Za-z0-9._\-]+", "nvapi-[redacted]", text)
    text = re.sub(r"account '[^']+'", "account '[redacted]'", text)
    text = re.sub(r"Bearer\s+[A-Za-z0-9._\-]+", "Bearer [redacted]", text)
    return text


def _nim_hint(text: str) -> str:
    """Add an actionable hint for BioNeMo entitlement failures (redacted)."""
    text = _redact(text)
    if "Function" in text and "not found for account" in text:
        return text + " | hint: this NVIDIA account has no BioNeMo access for that model; enable it at build.nvidia.com or use the local fallback"
    if "HTTP 500" in text:
        return text + " | hint: the BioNeMo function failed for this account; use the local Vina fallback or a key with ESMFold/DiffDock access"
    return text


# --------------------------------------------------------------------------- #
# ESMFold
# --------------------------------------------------------------------------- #



def _fold_esm_atlas(sequence: str, key: str, timeout: float) -> dict[str, Any] | None:
    """Free public ESMFold fallback (ESM Metagenomic Atlas), capped at 400 aa."""
    if len(sequence) > ESM_ATLAS_MAX_LEN:
        return None
    started = time.perf_counter()
    try:
        response = requests.post(
            ESM_ATLAS_URL,
            data=sequence.encode("utf-8"),
            headers={"Content-Type": "text/plain", "Accept": "text/plain"},
            timeout=min(float(timeout), 240.0),
        )
        if response.status_code >= 400:
            log.warning("ESM Atlas HTTP %s: %s", response.status_code, response.text[:160])
            return None
        pdb_text = response.text
        if "ATOM" not in pdb_text:
            return None
        return {
            "ok": True,
            "pdb": pdb_text,
            "mean_plddt": mean_plddt_from_pdb(pdb_text),
            "length": len(sequence),
            "provider": "esm-atlas",
            "cached": False,
            "elapsed_s": round(time.perf_counter() - started, 2),
            "cache_key": key,
            "sequence_stats": {"kept_len": len(sequence), "max_len": ESM_ATLAS_MAX_LEN},
        }
    except Exception as exc:  # noqa: BLE001
        log.warning("ESM Atlas failed: %s", type(exc).__name__)
        return None





def mutate_sequence(sequence: str, notation: str, offset: int = 0) -> dict[str, Any]:
    """Apply a single point mutation such as T790M to a protein sequence.

    The notation uses full-length numbering; offset is the full-length number
    of the position immediately before the first sequence residue (0 when the
    sequence starts at residue 1).
    """
    cleaned, stats = clean_sequence(sequence)
    text = (notation or "").strip().upper().replace(" ", "")
    match = re.fullmatch(r"([ACDEFGHIKLMNPQRSTVWY])([0-9]{1,4})([ACDEFGHIKLMNPQRSTVWY])", text)
    if not match:
        return {"ok": False, "error": "mutation must look like T790M", "sequence_stats": stats}
    wt_aa, position_text, mut_aa = match.groups()
    full_position = int(position_text)
    position = full_position - int(offset)
    if position < 1 or position > len(cleaned):
        return {
            "ok": False,
            "error": (
                f"position {full_position} maps to index {position} with offset {offset}, "
                f"outside the {len(cleaned)}-residue sequence"
            ),
            "sequence_stats": stats,
        }
    observed = cleaned[position - 1]
    if observed != wt_aa:
        return {
            "ok": False,
            "error": f"sequence has {observed}{position}, not {wt_aa}{position}",
            "sequence_stats": stats,
        }
    if wt_aa == mut_aa:
        return {"ok": False, "error": "wild-type and mutant residues are identical", "sequence_stats": stats}
    mutated = cleaned[: position - 1] + mut_aa + cleaned[position:]
    return {
        "ok": True,
        "sequence": mutated,
        "position": position,
        "full_position": full_position,
        "offset": int(offset),
        "wt_aa": wt_aa,
        "mut_aa": mut_aa,
        "notation": f"{wt_aa}{full_position}{mut_aa}",
        "sequence_stats": stats,
    }


def fold_sequence_esmfold(
    sequence: str,
    use_cache: bool = True,
    timeout: float = 180.0,
    fallback_pdb: str | None = None,
    fallback_label: str = "local-preset",
) -> dict[str, Any]:
    """Fold a protein sequence with ESMFold NIM, cached by SHA-1.

    Returns a dict: {ok, pdb, mean_plddt, length, provider, cached, elapsed_s,
    cache_key, sequence_stats, error?}.
    """
    cleaned, stats = clean_sequence(sequence)
    if len(cleaned) < 8:
        return {"ok": False, "error": "sequence must contain at least 8 standard amino acids", "sequence_stats": stats}

    key = sha1_key({"endpoint": "esmfold", "sequence": cleaned})
    if use_cache:
        hit = cache_get(key)
        if hit:
            if hit.get("nim_error"):
                hit["nim_error"] = _redact(hit["nim_error"])
            hit["cached"] = True
            if not hit.get("protparam"):
                hit["protparam"] = protein_profiler.profile_sequence(cleaned)
            return hit

    started = time.perf_counter()
    try:
        response = requests.post(
            ESMFOLD_URL,
            headers=_headers(),
            json={"sequence": cleaned},
            timeout=timeout,
        )
        if response.status_code >= 400:
            raise RuntimeError(f"ESMFold HTTP {response.status_code}: {response.text[:300]}")
        data = response.json()
        pdbs = data.get("pdbs") or ([data["pdb"]] if data.get("pdb") else [])
        if not pdbs:
            raise RuntimeError(f"ESMFold returned no PDB (keys: {sorted(data)[:8]})")
        pdb_text = pdbs[0]
        result = {
            "ok": True,
            "pdb": pdb_text,
            "mean_plddt": mean_plddt_from_pdb(pdb_text),
            "length": len(cleaned),
            "provider": "nvidia-esmfold",
            "cached": False,
            "elapsed_s": round(time.perf_counter() - started, 2),
            "cache_key": key,
            "sequence_stats": stats,
            "protparam": protein_profiler.profile_sequence(cleaned),
        }
        if use_cache:
            cache_put(key, result)
        return result
    except Exception as exc:  # noqa: BLE001
        err = _nim_hint(f"{type(exc).__name__}: {exc}"[:500])
        log.warning("ESMFold failed: %s", err)
        atlas = _fold_esm_atlas(cleaned, key, timeout)
        if atlas is not None:
            atlas["nim_error"] = err
            atlas["fallback_from"] = "nvidia-esmfold"
            atlas["protparam"] = protein_profiler.profile_sequence(cleaned)
            if use_cache:
                cache_put(key, atlas)
            return atlas
        if fallback_pdb:
            pdb_text = Path(fallback_pdb).read_text("utf-8") if Path(fallback_pdb).exists() else fallback_pdb
            return {
                "ok": True,
                "pdb": pdb_text,
                "mean_plddt": mean_plddt_from_pdb(pdb_text),
                "length": len(cleaned),
                "provider": fallback_label,
                "cached": False,
                "elapsed_s": round(time.perf_counter() - started, 2),
                "cache_key": key,
                "sequence_stats": stats,
                "protparam": protein_profiler.profile_sequence(cleaned),
                "error": err,
            }
        return {
            "ok": False,
            "error": err,
            "elapsed_s": round(time.perf_counter() - started, 2),
            "cache_key": key,
            "sequence_stats": stats,
        }


# --------------------------------------------------------------------------- #
# DiffDock
# --------------------------------------------------------------------------- #
def _parse_diffdock(data: dict[str, Any]) -> tuple[str | None, list[float], list[str]]:
    """Tolerantly parse the different DiffDock NIM response shapes."""
    if isinstance(data.get("data"), dict):
        data = data["data"]

    poses: str | None = None
    for key in ("docked_ligand", "ligand", "sdf", "poses", "docked_ligands"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            poses = value
            break
        if isinstance(value, list) and value and isinstance(value[0], str):
            poses = "\n".join(value)
            break

    scores: list[float] = []
    for key in ("pose_confidence", "scores", "confidence", "confidences"):
        value = data.get(key)
        if isinstance(value, list):
            scores = [round(float(v), 4) for v in value if isinstance(v, (int, float))]
            break

    visual: list[str] = []
    value = data.get("visualizations_files") or data.get("pdbs") or []
    if isinstance(value, list):
        visual = [v for v in value if isinstance(v, str)]
    elif isinstance(value, str):
        visual = [value]
    return poses, scores, visual


def dock_diffdock(
    protein_pdb: str,
    ligand_smiles: str | None = None,
    ligand_sdf: str | None = None,
    num_poses: int = 3,
    timeout: float = 240.0,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Blind docking through DiffDock NIM, cached by SHA-1."""
    if not protein_pdb or "ATOM" not in protein_pdb:
        return {"ok": False, "engine": "diffdock", "error": "protein_pdb has no ATOM records"}
    if not ligand_sdf:
        if not ligand_smiles:
            return {"ok": False, "engine": "diffdock", "error": "ligand_smiles or ligand_sdf required"}
        try:
            ligand_sdf = _sdf_from_smiles(ligand_smiles)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "engine": "diffdock", "error": f"ligand prep failed: {exc}"}

    num_poses = max(1, min(int(num_poses), 10))
    key = sha1_key(
        {
            "endpoint": "diffdock",
            "protein": hashlib.sha1(protein_pdb.encode("utf-8")).hexdigest(),
            "ligand": hashlib.sha1(ligand_sdf.encode("utf-8")).hexdigest(),
            "num_poses": num_poses,
        }
    )
    if use_cache:
        hit = cache_get(key)
        if hit:
            hit["cached"] = True
            return hit

    started = time.perf_counter()
    errors: list[str] = []
    payload = {
        "protein": protein_pdb,
        "ligand": ligand_sdf,
        "ligand_file_type": "sdf",
        "num_poses": num_poses,
        "time_divisions": 20,
        "steps": 18,
        "save_trajectory": False,
    }
    for url in DIFFDOCK_URLS:
        try:
            response = requests.post(url, headers=_headers(), json=payload, timeout=timeout)
            if response.status_code == 404:
                errors.append(f"404 at {url}")
                continue
            if response.status_code >= 400:
                raise RuntimeError(f"HTTP {response.status_code}: {response.text[:300]}")
            data = response.json()
            poses, scores, visual = _parse_diffdock(data)
            if not poses:
                raise RuntimeError(f"no docked ligand in response (keys: {sorted(data)[:8]})")
            result = {
                "ok": True,
                "engine": "diffdock",
                "provider": "nvidia-diffdock",
                "poses_sdf": poses,
                "top_pose_sdf": _first_sdf_block(poses),
                "scores": scores,
                "visualizations": visual[:3],
                "elapsed_s": round(time.perf_counter() - started, 2),
                "cached": False,
                "cache_key": key,
                "url": url,
            }
            if use_cache:
                cache_put(key, result)
            return result
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{url}: {type(exc).__name__}: {exc}"[:300])

    return {
        "ok": False,
        "engine": "diffdock",
        "error": _nim_hint(" | ".join(errors)[:700]) or "DiffDock failed",
        "elapsed_s": round(time.perf_counter() - started, 2),
        "cache_key": key,
    }


# --------------------------------------------------------------------------- #
# AutoDock Vina + Meeko (local CPU fallback)
# --------------------------------------------------------------------------- #
def _ligand_pdbqt(sdf_text: str) -> str:
    from meeko import MoleculePreparation, PDBQTWriterLegacy
    from rdkit import Chem

    mol = Chem.MolFromMolBlock(sdf_text, removeHs=False, sanitize=True)
    if mol is None:
        raise ValueError("could not parse ligand SDF")
    setups = MoleculePreparation().prepare(mol)
    if not setups:
        raise ValueError("Meeko produced no ligand setup")
    written = PDBQTWriterLegacy.write_string(setups[0])
    if isinstance(written, tuple):
        pdbqt, ok = written[0], bool(written[1])
        err = written[2] if len(written) > 2 else None
    else:
        pdbqt, ok, err = written, True, None
    if not ok or not pdbqt:
        raise ValueError(f"Meeko could not write PDBQT: {err}")
    return pdbqt


def _ligand_center(sdf_text: str) -> tuple[float, float, float]:
    from rdkit import Chem

    mol = Chem.MolFromMolBlock(sdf_text, removeHs=False, sanitize=True)
    if mol is None or mol.GetNumConformers() == 0:
        raise ValueError("ligand has no 3D conformer")
    conf = mol.GetConformer()
    pts = [conf.GetAtomPosition(i) for i in range(mol.GetNumAtoms())]
    n = max(len(pts), 1)
    return (
        sum(p.x for p in pts) / n,
        sum(p.y for p in pts) / n,
        sum(p.z for p in pts) / n,
    )


def dock_vina(
    protein_pdb: str,
    ligand_smiles: str | None = None,
    ligand_sdf: str | None = None,
    num_poses: int = 3,
    cpu: int = 2,
    exhaustiveness: int = 8,
    box_size: float = 22.0,
    center: tuple[float, float, float] | None = None,
    timeout: float = 300.0,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Local AutoDock Vina docking prepared with Meeko + Open Babel."""
    if not shutil.which("vina"):
        return {"ok": False, "engine": "vina", "error": "vina binary not found"}
    if not shutil.which("obabel"):
        return {"ok": False, "engine": "vina", "error": "obabel binary not found"}
    if not ligand_sdf:
        if not ligand_smiles:
            return {"ok": False, "engine": "vina", "error": "ligand_smiles or ligand_sdf required"}
        try:
            ligand_sdf = _sdf_from_smiles(ligand_smiles)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "engine": "vina", "error": f"ligand prep failed: {exc}"}

    num_poses = max(1, min(int(num_poses), 9))
    receptor_text = "\n".join(
        line for line in protein_pdb.splitlines() if line.startswith("ATOM")
    ) + "\nEND\n"
    if "ATOM" not in receptor_text:
        return {"ok": False, "engine": "vina", "error": "protein_pdb has no ATOM records"}
    key = sha1_key(
        {
            "endpoint": "vina",
            "protein": hashlib.sha1(receptor_text.encode("utf-8")).hexdigest(),
            "ligand": hashlib.sha1(ligand_sdf.encode("utf-8")).hexdigest(),
            "num_poses": num_poses,
            "box": box_size,
            "center": [round(float(c), 2) for c in center] if center else None,
            "cpu": cpu,
            "exhaustiveness": exhaustiveness,
        }
    )
    if use_cache:
        hit = cache_get(key)
        if hit:
            hit["cached"] = True
            return hit

    started = time.perf_counter()
    workdir = Path(tempfile.mkdtemp(prefix="bf-vina-", dir=str(cache_dir())))
    try:
        receptor = workdir / "receptor.pdb"
        receptor.write_text(receptor_text, "utf-8")
        rec_pdbqt = workdir / "receptor.pdbqt"
        prep = subprocess.run(
            ["obabel", str(receptor), "-O", str(rec_pdbqt), "-xr", "-h"],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if prep.returncode != 0 or not rec_pdbqt.exists():
            raise RuntimeError(f"obabel receptor prep failed: {prep.stderr[:300]}")

        lig_pdbqt = workdir / "ligand.pdbqt"
        lig_pdbqt.write_text(_ligand_pdbqt(ligand_sdf), "utf-8")

        cx, cy, cz = center or _ligand_center(ligand_sdf)
        out_pdbqt = workdir / "poses.pdbqt"
        cmd = [
            "vina",
            "--receptor", str(rec_pdbqt),
            "--ligand", str(lig_pdbqt),
            "--center_x", f"{cx:.3f}",
            "--center_y", f"{cy:.3f}",
            "--center_z", f"{cz:.3f}",
            "--size_x", f"{box_size:.1f}",
            "--size_y", f"{box_size:.1f}",
            "--size_z", f"{box_size:.1f}",
            "--exhaustiveness", str(exhaustiveness),
            "--num_modes", str(num_poses),
            "--cpu", str(max(1, int(cpu))),
            "--seed", "42",
            "--out", str(out_pdbqt),
        ]
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if run.returncode != 0 or not out_pdbqt.exists():
            raise RuntimeError(f"vina failed: {(run.stderr or run.stdout)[:400]}")

        scores: list[float] = []
        for line in out_pdbqt.read_text("utf-8").splitlines():
            if line.startswith("REMARK VINA RESULT:"):
                parts = line.split()
                if len(parts) >= 4:
                    try:
                        scores.append(float(parts[3]))
                    except ValueError:
                        pass

        sdf_path = workdir / "poses.sdf"
        conv = subprocess.run(
            ["obabel", str(out_pdbqt), "-O", str(sdf_path)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        poses_sdf = sdf_path.read_text("utf-8") if conv.returncode == 0 and sdf_path.exists() else ""

        result = {
            "ok": bool(scores),
            "engine": "vina",
            "provider": "local-vina",
            "poses_sdf": poses_sdf,
            "top_pose_sdf": _first_sdf_block(poses_sdf) if poses_sdf else "",
            "scores": scores[:num_poses],
            "box_center": [round(cx, 2), round(cy, 2), round(cz, 2)],
            "box_size": box_size,
            "elapsed_s": round(time.perf_counter() - started, 2),
            "cached": False,
            "cache_key": key,
        }
        if not result["ok"]:
            result["error"] = "Vina produced no scored poses"
        if use_cache and result["ok"]:
            cache_put(key, result)
        return result
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "engine": "vina",
            "error": _redact(f"{type(exc).__name__}: {exc}")[:500],
            "elapsed_s": round(time.perf_counter() - started, 2),
            "cache_key": key,
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def dock_ligand(
    protein_pdb: str,
    ligand_smiles: str | None = None,
    ligand_sdf: str | None = None,
    num_poses: int = 3,
    allow_vina_fallback: bool = True,
    cpu: int = 2,
    center: tuple[float, float, float] | None = None,
    box_size: float = 22.0,
    exhaustiveness: int = 8,
) -> dict[str, Any]:
    """DiffDock NIM first, local Vina on failure (or when requested)."""
    diff = dock_diffdock(protein_pdb, ligand_smiles, ligand_sdf, num_poses)
    if diff.get("ok"):
        return diff
    if not allow_vina_fallback:
        return diff

    vina = dock_vina(
        protein_pdb,
        ligand_smiles,
        ligand_sdf,
        num_poses=num_poses,
        cpu=cpu,
        center=center,
        box_size=box_size,
        exhaustiveness=exhaustiveness,
    )
    vina["fallback_from"] = "diffdock"
    vina["diffdock_error"] = diff.get("error")
    return vina


# --------------------------------------------------------------------------- #
# health
# --------------------------------------------------------------------------- #
def health() -> dict[str, Any]:
    stats = cache_stats()
    writable = False
    try:
        probe = cache_dir() / ".write-probe"
        probe.write_text("ok", "utf-8")
        probe.unlink()
        writable = True
    except OSError:
        writable = False
    return {
        "nvidia_key": bool(os.getenv("NVIDIA_API_KEY", "").strip()),
        "vina": shutil.which("vina"),
        "obabel": shutil.which("obabel"),
        "cache_files": stats["files"],
        "cache_mb": round(stats["bytes"] / (1024 * 1024), 2),
        "cache_writable": writable,
        "esmfold_url": ESMFOLD_URL,
    }
