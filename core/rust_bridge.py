"""Single import boundary for BioForge AI's native compute kernels.

FastAPI modules never import bioforge_accel directly. Every call goes through
this module, which measures real wall-clock latency and falls back to pure
Python when the extension is missing or BIOFORGE_DISABLE_RUST=1 is set.
"""

from __future__ import annotations

import json
import os
import statistics
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]

try:  # pragma: no cover - exercised in parity/fallback tests
    import bioforge_accel as _accel
except Exception:  # noqa: BLE001 - any import failure means fallback
    _accel = None


def rust_available() -> bool:
    return _accel is not None and os.environ.get("BIOFORGE_DISABLE_RUST") != "1"


def engine_info() -> dict[str, Any]:
    if rust_available():
        info = json.loads(_accel.engine_info_rs())
        info.update({"enabled": True, "compute_engine": "rust-pyo3"})
        return info
    return {
        "engine": "python-fallback",
        "compute_engine": "python-fallback",
        "enabled": False,
        "crate": "bioforge_accel",
        "version": "1.0.0",
        "kernels": ["contacts", "protparam", "tanimoto", "ddi_graph", "dossier_stats", "fuzzy_cmd", "pareto_rank"],
        "rayon_threads": 0,
        "profile": "pure-python reference",
    };


def _stamp(payload: dict[str, Any], engine: str, started: float) -> dict[str, Any]:
    payload["compute_engine"] = engine
    payload["compute_ms"] = round((time.perf_counter() - started) * 1000.0, 3)
    return payload;


# ---------------------------------------------------------------------------
# Contacts
# ---------------------------------------------------------------------------


def contacts(structure_text: str, fmt: str = "pdb", ligand: str = "") -> dict[str, Any]:
    start = time.perf_counter()
    if rust_available():
        payload = json.loads(_accel.compute_contacts_rs(structure_text, fmt, ligand))
        return _stamp(payload, "rust-pyo3", start)
    payload = _py_contacts(structure_text, fmt, ligand)
    return _stamp(payload, "python-fallback", start);


def _py_contacts(structure_text: str, fmt: str, ligand: str) -> dict[str, Any]:
    from core import contact_analyzer

    if not ligand.strip():
        atoms = 0
        if fmt.lower() in {"cif", "mmcif"}:
            from core.rfd4_client import _cif_atoms

            atoms = len(_cif_atoms(structure_text))
        else:
            from core.contact_analyzer import _parse_protein

            atoms = len(_parse_protein(structure_text, None))
        return {
            "ok": True,
            "contacts": [],
            "summary": {
                "total": 0,
                "hbond": 0,
                "hydrophobic": 0,
                "covalent": 0,
                "clash": 0,
                "residues": 0,
                "min_distance": None,
                "top_contact": None,
            },
            "thresholds": {
                "hbond": contact_analyzer.HBOND_MAX_A,
                "hydrophobic": contact_analyzer.HYDROPHOBIC_MAX_A,
                "clash": contact_analyzer.CLASH_MAX_A,
                "covalent": 2.05,
            },
            "protein_atom_count": atoms,
            "ligand_atom_count": 0,
            "backbone_clash_pairs": 0,
            "backbone_clash_fraction": 0.0,
            "salt_bridges": [],
        }
    result = contact_analyzer.analyze_contacts(structure_text, ligand)
    result["backbone_clash_pairs"] = 0
    result["backbone_clash_fraction"] = 0.0
    result["salt_bridges"] = _py_salt_bridges(
        contact_analyzer._parse_protein(structure_text, None),
        contact_analyzer._parse_ligand(ligand),
    )
    result["summary"]["salt_bridges"] = len(result["salt_bridges"])
    return result;


_CHARGED_ATOMS = {"NZ", "NH1", "NH2", "NE", "ND1", "NE2", "OD1", "OD2", "OE1", "OE2"}


def _py_salt_bridges(protein_atoms: list[dict[str, Any]], ligand_atoms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[tuple[str, int, str], tuple[float, dict[str, Any]]] = {}
    for lig in ligand_atoms:
        if lig["element"] not in {"N", "O"}:
            continue
        for prot in protein_atoms:
            if prot["name"] not in _CHARGED_ATOMS:
                continue
            distance = sum((a - b) ** 2 for a, b in zip(lig["coord"], prot["coord"])) ** 0.5
            if distance > 4.0:
                continue
            key = (prot["chain"], prot["resi"], lig["name"])
            row = {
                "identity": f"{prot['chain']}:{prot['resi']}:{prot['name']}:{lig['name']}",
                "chain": prot["chain"],
                "resi": prot["resi"],
                "resname": prot["resname"],
                "protein_atom": prot["name"],
                "ligand_atom": lig["name"],
                "distance": round(distance, 2),
            }
            if key not in best or distance < best[key][0]:
                best[key] = (distance, row)
    rows = [row for _, row in best.values()]
    rows.sort(key=lambda row: row["distance"])
    return rows;


# ---------------------------------------------------------------------------
# ProtParam
# ---------------------------------------------------------------------------


_MASS = {
    "A": 89.0932, "C": 121.1582, "D": 133.1027, "E": 147.1293,
    "F": 165.1891, "G": 75.0666, "H": 155.1546, "I": 131.1729,
    "K": 146.1876, "L": 131.1729, "M": 149.2113, "N": 132.1179,
    "P": 115.1305, "Q": 146.1445, "R": 174.2010, "S": 105.0926,
    "T": 119.1192, "V": 117.1463, "W": 204.2252, "Y": 181.1885,
}
_GRAVY = {
    "A": 1.8, "R": -4.5, "N": -3.5, "D": -3.5, "C": 2.5,
    "Q": -3.5, "E": -3.5, "G": -0.4, "H": -3.2, "I": 4.5,
    "L": 3.8, "K": -3.9, "M": 1.9, "F": 2.8, "P": -1.6,
    "S": -0.8, "T": -0.7, "W": -0.9, "Y": -1.3, "V": 4.2,
};


def _charge_at_ph(seq: str, ph: float) -> float:
    count = seq.count
    n_pk = {"A": 7.59, "M": 7.0, "S": 6.93, "P": 8.36, "T": 6.82, "V": 7.44, "E": 7.7}.get(seq[0], 7.5)
    c_pk = {"D": 4.55, "E": 4.75}.get(seq[-1], 3.55)
    positive = (
        count("K") / (10 ** (ph - 10.0) + 1.0)
        + count("R") / (10 ** (ph - 12.0) + 1.0)
        + count("H") / (10 ** (ph - 5.98) + 1.0)
        + 1.0 / (10 ** (ph - n_pk) + 1.0)
    )
    negative = (
        1.0 / (10 ** (c_pk - ph) + 1.0)
        + count("D") / (10 ** (4.05 - ph) + 1.0)
        + count("E") / (10 ** (4.45 - ph) + 1.0)
        + count("C") / (10 ** (9.0 - ph) + 1.0)
        + count("Y") / (10 ** (10.0 - ph) + 1.0)
    )
    return positive - negative;


def _py_profile(sequence: str) -> dict[str, Any]:
    seq = "".join(ch for ch in str(sequence).upper() if ch in _MASS)
    if len(seq) < 8:
        return {
            "ok": False,
            "error": "sequence must contain at least 8 standard amino acids",
            "sequence_length": len(seq),
        }
    mw = sum(_MASS[aa] for aa in seq) - (len(seq) - 1) * 18.0153
    gravy = sum(_GRAVY[aa] for aa in seq) / len(seq)
    aromatic = sum(seq.count(aa) for aa in "FWY") / len(seq)
    low, high, ph = 4.05, 12.0, 7.775
    for _ in range(60):
        if high - low <= 1e-7:
            break
        if _charge_at_ph(seq, ph) > 0:
            low = ph
        else:
            high = ph
        ph = (low + high) / 2.0
    windows: list[dict[str, Any]] = []
    start = 0
    hydro = "IVLFMW"
    while start < len(seq):
        if seq[start] in hydro:
            end = start
            while end < len(seq) and seq[end] in hydro:
                end += 1
            if end - start >= 5:
                windows.append({"start": start + 1, "end": end, "length": end - start, "sequence": seq[start:end]})
            start = end
        else:
            start += 1
    cys = seq.count("C")
    return {
        "ok": True,
        "sequence_length": len(seq),
        "mw_kda": round(mw / 1000.0, 3),
        "gravy": round(gravy, 3),
        "aromaticity": round(aromatic, 3),
        "isoelectric_point": round(ph, 2),
        "isoelectric_point_raw": ph,
        "net_charge_74": _charge_at_ph(seq, 7.4),
        "aggregation_windows": windows,
        "cys_count": cys,
        "unpaired_cys": cys % 2 == 1,
        "flags": ([f"{len(windows)} hydrophobic aggregation window(s) >= 5"] if windows else [])
        + (["unpaired cysteine"] if cys % 2 else []),
        "source": "rust_bridge · Python reference",
    };


def profile_protein(sequence: str) -> dict[str, Any]:
    start = time.perf_counter()
    if rust_available():
        payload = json.loads(_accel.profile_protein_rs(sequence))
        return _stamp(payload, "rust-pyo3", start)
    payload = _py_profile(sequence)
    return _stamp(payload, "python-fallback", start);


def profile_protein_batch(sequences: list[str]) -> dict[str, Any]:
    start = time.perf_counter()
    if rust_available():
        payload = json.loads(_accel.profile_protein_batch_rs(sequences))
        return _stamp(payload, "rust-pyo3", start)
    payload = {"ok": True, "results": [_py_profile(seq) for seq in sequences]}
    return _stamp(payload, "python-fallback", start);


# ---------------------------------------------------------------------------
# Tanimoto
# ---------------------------------------------------------------------------


def fingerprint_bytes(fp: Any) -> bytes:
    """Pack an RDKit ExplicitBitVect into 256 little-endian bytes."""
    out = bytearray(256)
    for bit in fp.GetOnBits():
        out[bit // 8] |= 1 << (bit % 8)
    return bytes(out);


def _as_words(raw: bytes) -> list[int]:
    return [int.from_bytes(raw[i : i + 8], "little") for i in range(0, 256, 8)]


def _py_top_k(query_fp: bytes, db_fps: bytes, k: int) -> dict[str, Any]:
    query = _as_words(query_fp)
    count = len(db_fps) // 256
    scored: list[tuple[int, float]] = []
    for index in range(count):
        words = _as_words(db_fps[index * 256 : (index + 1) * 256])
        intersection = sum((a & b).bit_count() for a, b in zip(query, words))
        union = sum((a | b).bit_count() for a, b in zip(query, words))
        scored.append((index, intersection / union if union else 0.0))
    scored.sort(key=lambda item: (-item[1], item[0]))
    return {"ok": True, "matches": [[i, score] for i, score in scored[: max(1, min(k, count))]], "database_size": count};


def top_k_tanimoto(query_fp: bytes, db_fps: bytes, k: int = 10) -> dict[str, Any]:
    start = time.perf_counter()
    if rust_available():
        payload = json.loads(_accel.top_k_tanimoto_rs(query_fp, db_fps, k))
        return _stamp(payload, "rust-pyo3", start)
    payload = _py_top_k(query_fp, db_fps, k)
    return _stamp(payload, "python-fallback", start);


def _py_pairwise(batch_fps: bytes, n_mols: int) -> dict[str, Any]:
    fps = [_as_words(batch_fps[i * 256 : (i + 1) * 256]) for i in range(n_mols)]
    matrix = [[0.0] * n_mols for _ in range(n_mols)]
    total = 0.0
    pairs = 0
    for i in range(n_mols):
        for j in range(i + 1, n_mols):
            inter = sum((a & b).bit_count() for a, b in zip(fps[i], fps[j]))
            union = sum((a | b).bit_count() for a, b in zip(fps[i], fps[j]))
            score = inter / union if union else 0.0
            matrix[i][j] = matrix[j][i] = score
            total += score
            pairs += 1
    mean = total / pairs if pairs else 0.0
    return {
        "ok": True,
        "n_mols": n_mols,
        "matrix": [[round(v, 6) for v in row] for row in matrix],
        "mean_similarity": round(mean, 6),
        "mean_diversity": round(1.0 - mean, 6),
    };


def pairwise_tanimoto(batch_fps: bytes, n_mols: int) -> dict[str, Any]:
    start = time.perf_counter()
    if rust_available():
        payload = json.loads(_accel.pairwise_tanimoto_rs(batch_fps, n_mols))
        return _stamp(payload, "rust-pyo3", start)
    payload = _py_pairwise(batch_fps, n_mols)
    return _stamp(payload, "python-fallback", start);


# ---------------------------------------------------------------------------
# DDI graph
# ---------------------------------------------------------------------------


def _py_ddi(payload: dict[str, Any]) -> dict[str, Any]:
    enzymes = payload.get("enzymes") or ["CYP1A2", "CYP2C9", "CYP2C19", "CYP2D6", "CYP3A4"]
    drugs = payload.get("drugs") or []
    if not 2 <= len(drugs) <= 6:
        raise ValueError("DDI scoring supports 2-6 drugs")
    pairs = []
    regimen = 0
    for i in range(len(drugs)):
        for j in range(i + 1, len(drugs)):
            score = 0
            mechanisms: set[str] = set()
            hit: set[str] = set()
            for enzyme in enzymes:
                a = [str(x).lower() for x in (drugs[i].get("roles", {}).get(enzyme) or [])]
                b = [str(x).lower() for x in (drugs[j].get("roles", {}).get(enzyme) or [])]
                a_inhib = any(x in a for x in ("inhibitor", "strong_inhibitor", "moderate_inhibitor"))
                b_inhib = any(x in b for x in ("inhibitor", "strong_inhibitor", "moderate_inhibitor"))
                a_sub, b_sub = "substrate" in a, "substrate" in b
                a_ind, b_ind = "inducer" in a, "inducer" in b
                if (a_inhib and b_sub) or (b_inhib and a_sub):
                    score += 3
                    hit.add(enzyme)
                    mechanisms.add(f"{enzyme} inhibition raises the other drug's exposure")
                elif (a_ind and b_sub) or (b_ind and a_sub):
                    score += 3
                    hit.add(enzyme)
                    mechanisms.add(f"{enzyme} induction lowers the other drug's exposure")
                elif a_inhib and b_inhib:
                    score += 2
                    hit.add(enzyme)
                    mechanisms.add(f"additive {enzyme} inhibition")
                elif a_sub and b_sub:
                    score += 1
                    hit.add(enzyme)
                    mechanisms.add(f"competing {enzyme} substrates")
                elif a_ind and b_ind:
                    score += 1
                    hit.add(enzyme)
                    mechanisms.add(f"additive {enzyme} induction")
            regimen = max(regimen, score)
            pairs.append(
                {
                    "a": drugs[i].get("name", "drug"),
                    "b": drugs[j].get("name", "drug"),
                    "score": score,
                    "severity": "major" if score >= 3 else "moderate" if score >= 1 else "low",
                    "mechanisms": sorted(mechanisms),
                    "enzymes": sorted(hit),
                }
            )
    return {
        "ok": True,
        "pairs": pairs,
        "regimen": {
            "drug_count": len(drugs),
            "score": regimen,
            "severity": "major" if regimen >= 3 else "moderate" if regimen >= 1 else "low",
        },
    };


def score_ddi(payload: dict[str, Any]) -> dict[str, Any]:
    start = time.perf_counter()
    if rust_available():
        result = json.loads(_accel.score_ddi_matrix_rs(json.dumps(payload)))
        return _stamp(result, "rust-pyo3", start)
    result = _py_ddi(payload)
    return _stamp(result, "python-fallback", start);


# ---------------------------------------------------------------------------
# Dossier diff + receipt
# ---------------------------------------------------------------------------


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _canonical_bytes(value: Any) -> int:
    return len(_canonical(value).encode("utf-8"))


def _py_dossier(wt: dict[str, Any], mutant: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    import hashlib

    wt_rows = wt.get("contacts") or []
    mut_rows = mutant.get("contacts") or []

    def row_key(row: dict[str, Any]) -> str:
        return str(row.get("id") or f"{row.get('chain','')}:{row.get('resi',0)}:{row.get('type','')}")

    wt_map = {row_key(row): row for row in wt_rows}
    mut_map = {row_key(row): row for row in mut_rows}
    lost = [row for row in wt_rows if row_key(row) not in mut_map]
    gained = [row for row in mut_rows if row_key(row) not in wt_map]
    common = [key for key in wt_map if key in mut_map]
    shifts = [
        float(mut_map[key].get("distance", 0)) - float(wt_map[key].get("distance", 0))
        for key in common
    ]
    payload = {"wt": _canonical(wt), "mutant": _canonical(mutant), "meta": _canonical(meta)}
    receipt = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
    return {
        "ok": True,
        "lost": lost,
        "gained": gained,
        "delta": {
            "lost_contacts": len(lost),
            "gained_contacts": len(gained),
            "lost_hbonds": sum(1 for row in lost if row.get("type") == "hbond"),
            "gained_clashes": sum(1 for row in gained if row.get("type") == "clash"),
            "common_contacts": len(common),
            "mean_distance_shift": round(sum(shifts) / len(shifts), 6) if shifts else 0.0,
        },
        "receipt": {
            "algorithm": "sha256",
            "hash": "sha256:" + receipt,
            "bytes": _canonical_bytes(payload),
        },
    };


def dossier_diff(wt: dict[str, Any], mutant: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    start = time.perf_counter()
    if rust_available():
        result = json.loads(_accel.build_dossier_diff_rs(json.dumps(wt), json.dumps(mutant), json.dumps(meta)))
        return _stamp(result, "rust-pyo3", start)
    result = _py_dossier(wt, mutant, meta)
    return _stamp(result, "python-fallback", start);


def receipt(payload: dict[str, Any], dataset: str = "") -> dict[str, Any]:
    result = dossier_diff({"contacts": []}, {"contacts": []}, {"payload": payload, "dataset": dataset})
    return {
        "ok": True,
        "dataset": dataset,
        "receipt": result["receipt"],
        "compute_engine": result["compute_engine"],
        "compute_ms": result["compute_ms"],
    };



# ---------------------------------------------------------------------------
# Command palette fuzzy search
# ---------------------------------------------------------------------------


def _lower_bytes(value: str) -> bytes:
    return bytes((byte + 32) if 65 <= byte <= 90 else byte for byte in str(value).encode("utf-8"));


def _starts_with_ci(text: bytes, needle: bytes) -> bool:
    return len(text) >= len(needle) and text[: len(needle)].lower() == needle.lower();


def _find_ci(text: bytes, needle: bytes) -> int | None:
    if not needle:
        return 0
    if len(text) < len(needle):
        return None
    lowered = text.lower()
    position = lowered.find(needle.lower())
    return position if position >= 0 else None;


def _subsequence_span(query: bytes, text: bytes) -> tuple[int, int] | None:
    if not query:
        return (0, 0)
    qi = 0
    start = 0
    end = 0
    for index, byte in enumerate(text):
        if qi >= len(query):
            break
        target = query[qi]
        if byte == target or (65 <= byte <= 90 and byte + 32 == target) or (65 <= target <= 90 and target + 32 == byte):
            if qi == 0:
                start = index
            end = index
            qi += 1
            if qi == len(query):
                return (start, end)
    return None;


def _osa(a: bytes, b: bytes) -> int:
    if not a:
        return len(b)
    if not b:
        return len(a)
    if len(a) >= 96 or len(b) >= 96:
        return 1 << 60
    previous2 = [0] * (len(a) + 1)
    previous = list(range(len(a) + 1))
    for j in range(1, len(b) + 1):
        current = [0] * (len(a) + 1)
        current[0] = j
        for i in range(1, len(a) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            best = min(previous[i] + 1, current[i - 1] + 1, previous[i - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                best = min(best, previous2[i - 2] + 1)
            current[i] = best
        previous2 = previous
        previous = current
    return previous[len(a)]


def _is_word_byte(byte: int) -> bool:
    return (48 <= byte <= 57) or (65 <= byte <= 90) or (97 <= byte <= 122);


def _word_prefix_position(text: bytes, query: bytes) -> int | None:
    for index in range(len(text)):
        if index == 0 or not _is_word_byte(text[index - 1]):
            if _starts_with_ci(text[index:], query):
                return index
    return None;


def _score_label(query: bytes, label: bytes) -> tuple[int, str] | None:
    if not query:
        return (0, "index")
    if _starts_with_ci(label, query):
        return (10_000 - len(label), "prefix")
    position = _word_prefix_position(label, query)
    if position is not None:
        return (8_000 - position, "word-prefix")
    position = _find_ci(label, query)
    if position is not None:
        return (6_000 - position * 10 - (len(label) - len(query)), "substring")
    span = _subsequence_span(query, label)
    if span is not None:
        start, end = span
        spread = (end - start + 1) - len(query)
        boundary = start == 0 or not _is_word_byte(label[start - 1])
        score = 4_000 + (120 if boundary else 0) - spread * 4
        return (max(score, 4_000 - 300), "subsequence")
    if len(query) >= 3:
        max_distance = max(1, len(query) // 3)
        best = 1 << 60
        best_position = 0
        index = 0
        while index < len(label):
            while index < len(label) and not _is_word_byte(label[index]):
                index += 1
            start = index
            while index < len(label) and _is_word_byte(label[index]):
                index += 1
            word = label[start:index]
            if len(word) >= 2:
                take = min(len(word), len(query) + max_distance)
                distance = _osa(query, word[:take])
                if distance < best:
                    best = distance
                    best_position = start
        if best <= max_distance:
            return (2_000 - best * 250 - best_position // 4, "typo")
    return None;


def _score_field(query: bytes, field: bytes) -> tuple[int, str] | None:
    if not query:
        return (0, "index")
    position = _find_ci(field, query)
    if position is not None:
        return (1_000 - position * 2, "field-substring")
    span = _subsequence_span(query, field)
    if span is not None:
        start, end = span
        spread = (end - start + 1) - len(query)
        boundary = start == 0 or not _is_word_byte(field[start - 1])
        score = 700 + (60 if boundary else 0) - spread * 2
        return (max(score, 400), "field-subsequence")
    return None;


def _py_search_palette(query: str, items: list[dict[str, Any]], limit: int = 20) -> dict[str, Any]:
    limit = max(1, min(int(limit), 100))
    folded = _lower_bytes(query.strip())
    scored: list[tuple[int, str, bytes, str, dict[str, Any]]] = []
    for index, item in enumerate(items):
        label = str(item.get("label") or "")
        search_text = str(item.get("search") or label)
        item_id = str(item.get("id") or "")
        if not folded:
            scored.append((0, "index", label.encode("utf-8"), item_id, item))
            continue
        outcome = _score_label(folded, _lower_bytes(label)) or _score_field(folded, _lower_bytes(search_text))
        if outcome is not None:
            score, kind = outcome
            scored.append((score, kind, _lower_bytes(label), item_id, item))
    if folded:
        scored.sort(key=lambda row: (-row[0], row[2], row[3]))
    results: list[dict[str, Any]] = []
    for score, kind, _label, _item_id, item in scored[:limit]:
        row = dict(item)
        row["score"] = score
        row["match"] = kind
        results.append(row)
    return {
        "ok": True,
        "query": query,
        "results": results,
        "count": len(results),
        "total_indexed": len(items),
    };


def search_palette(query: str, items: list[dict[str, Any]], limit: int = 20) -> dict[str, Any]:
    start = time.perf_counter()
    if rust_available():
        payload = json.loads(_accel.search_palette_rs(query, json.dumps({"items": items}), limit))
        return _stamp(payload, "rust-pyo3", start)
    payload = _py_search_palette(query, items, limit)
    return _stamp(payload, "python-fallback", start);


# ---------------------------------------------------------------------------
# Pareto ranking (multi-objective optimization)
# ---------------------------------------------------------------------------


def _py_pareto_rank(
    candidates: list[dict[str, Any]],
    objectives: list[dict[str, Any]],
) -> dict[str, Any]:
    """Pure-Python Pareto ranking fallback with banker's rounding parity."""
    if not candidates or not objectives:
        return {"ok": True, "results": [], "count": 0, "num_fronts": 0}

    # Parse candidates
    parsed_candidates = []
    for c in candidates:
        cid = str(c.get("id") or "")
        vals = [float(v) for v in c.get("values", [])]
        if cid and vals:
            parsed_candidates.append({"id": cid, "values": vals})

    if not parsed_candidates:
        return {"ok": True, "results": [], "count": 0, "num_fronts": 0}

    # Parse objectives
    parsed_objectives = []
    for o in objectives:
        parsed_objectives.append({
            "maximize": bool(o.get("maximize", False)),
            "weight": float(o.get("weight", 1.0)),
        })

    # Dominance check
    def dominates(a_vals, b_vals):
        strictly_better = False
        for i, obj in enumerate(parsed_objectives):
            av = a_vals[i]
            bv = b_vals[i]
            if obj["maximize"]:
                if av < bv:
                    return False
                if av > bv:
                    strictly_better = True
            else:
                if av > bv:
                    return False
                if av < bv:
                    strictly_better = True
        return strictly_better

    n = len(parsed_candidates)
    domination_count = [0] * n
    dominated_sets = [[] for _ in range(n)]

    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            if dominates(parsed_candidates[i]["values"], parsed_candidates[j]["values"]):
                dominated_sets[i].append(j)
            elif dominates(parsed_candidates[j]["values"], parsed_candidates[i]["values"]):
                domination_count[i] += 1

    fronts = []
    current_front = [i for i in range(n) if domination_count[i] == 0]
    fronts.append(current_front[:])

    while current_front:
        next_front = []
        for i in current_front:
            for j in dominated_sets[i]:
                domination_count[j] -= 1
                if domination_count[j] == 0:
                    next_front.append(j)
        if next_front:
            fronts.append(next_front[:])
        current_front = next_front

    # Crowding distance
    m = len(parsed_objectives)
    crowding = [0.0] * n
    for front in fronts:
        k = len(front)
        if k == 0:
            continue
        if k <= 2:
            for idx in front:
                crowding[idx] = float("inf")
            continue
        for obj_idx in range(m):
            front_sorted = sorted(front, key=lambda idx: (
                -parsed_candidates[idx]["values"][obj_idx] if parsed_objectives[obj_idx]["maximize"]
                else parsed_candidates[idx]["values"][obj_idx]
            ))
            crowding[front_sorted[0]] = float("inf")
            crowding[front_sorted[-1]] = float("inf")
            min_val = parsed_candidates[front_sorted[0]]["values"][obj_idx]
            max_val = parsed_candidates[front_sorted[-1]]["values"][obj_idx]
            range_val = max_val - min_val
            if range_val == 0:
                continue
            for pos in range(1, k - 1):
                prev_idx = front_sorted[pos - 1]
                next_idx = front_sorted[pos + 1]
                curr_idx = front_sorted[pos]
                prev_val = parsed_candidates[prev_idx]["values"][obj_idx]
                next_val = parsed_candidates[next_idx]["values"][obj_idx]
                diff = abs(next_val - prev_val)
                crowding[curr_idx] += diff / range_val

    # Banker's rounding for finite values
    for i in range(n):
        if crowding[i] != float("inf"):
            # Python 3 uses banker's rounding by default
            crowding[i] = round(crowding[i])

    # Normalize values for desirability
    mins = [float("inf")] * m
    maxs = [float("-inf")] * m
    for c in parsed_candidates:
        for i, v in enumerate(c["values"]):
            if v < mins[i]: mins[i] = v
            if v > maxs[i]: maxs[i] = v

    normalized = []
    for c in parsed_candidates:
        row = []
        for i in range(m):
            r = maxs[i] - mins[i]
            if r == 0:
                row.append(0.5)
            elif parsed_objectives[i]["maximize"]:
                row.append((c["values"][i] - mins[i]) / r)
            else:
                row.append((maxs[i] - c["values"][i]) / r)
        normalized.append(row)

    # Desirability (weighted geometric mean)
    weights = [obj["weight"] for obj in parsed_objectives]
    wsum = sum(weights)
    if wsum > 0:
        weights = [w / wsum for w in weights]

    desirabilities = []
    for row in normalized:
        log_sum = 0.0
        for v, w in zip(row, weights):
            clamped = max(v, 1e-12)
            log_sum += w * (clamped.__log__() if hasattr(clamped, '__log__') else __import__('math').log(clamped))
        desirabilities.append(round(__import__('math').exp(log_sum)))

    # Build results
    results = []
    for front_idx, front in enumerate(fronts):
        front_num = front_idx + 1
        for idx in front:
            c = parsed_candidates[idx]
            results.append({
                "id": c["id"],
                "front": front_num,
                "crowding_distance": crowding[idx],
                "desirability": desirabilities[idx],
                "is_pareto_optimal": front_num == 1,
                "values": c["values"],
            })

    return {
        "ok": True,
        "results": results,
        "count": len(results),
        "num_fronts": len(fronts),
    };


def pareto_rank(
    candidates: list[dict[str, Any]],
    objectives: list[dict[str, Any]],
) -> dict[str, Any]:
    start = time.perf_counter()
    if rust_available():
        payload = json.loads(_accel.pareto_rank_rs(
            json.dumps(candidates), json.dumps(objectives)
        ))
        return _stamp(payload, "rust-pyo3", start)
    payload = _py_pareto_rank(candidates, objectives)
    return _stamp(payload, "python-fallback", start);





# ---------------------------------------------------------------------------
# Live benchmark
# ---------------------------------------------------------------------------


def _preset_text(name: str) -> str:
    return (REPO_ROOT / "data" / "presets" / name).read_text("utf-8");


@lru_cache(maxsize=1)
def _benchmark_inputs() -> tuple[str, str, str, list[str], list[str]]:
    bundle = json.loads((REPO_ROOT / "data" / "presets" / "contact_presets.json").read_text("utf-8"))
    presets = bundle["presets"]
    protein = presets["braf_wt"]["protein_pdb"]
    ligand_raw = presets["braf_wt"].get("ligand_sdf", "")
    ligand = ligand_raw if "M  END" in ligand_raw else ""
    sequences = [
        _preset_text("egfr_kinase_sequence.txt").strip(),
        _preset_text("egfr_kinase_sequence.txt").strip()[::-1],
    ]
    designs = json.loads((REPO_ROOT / "data" / "presets" / "rfd4_designs.json").read_text("utf-8"))
    for row in designs.get("designs", []):
        if row.get("sequence"):
            sequences.append(row["sequence"])
    seq200 = (sequences * 100)[:200]
    return protein, ligand, "pdb", seq200, sequences;


def benchmark() -> dict[str, Any]:
    import random

    protein, ligand, fmt, seq200, sequences = _benchmark_inputs()
    cases: list[dict[str, Any]] = []

    if rust_available():
        rng = random.Random(42)
        db = b"".join(bytes(rng.randrange(256) for _ in range(256)) for _ in range(2000))
        query = db[:256]

        pareto_candidates = [
            {
                "id": f"c{i}",
                "values": [rng.random(), rng.random(), rng.random(), rng.random()],
            }
            for i in range(2000)
        ]
        pareto_objectives = [
            {"maximize": True, "weight": 1.0},
            {"maximize": True, "weight": 1.0},
            {"maximize": True, "weight": 1.0},
            {"maximize": True, "weight": 1.0},
        ]

        def _measure(label: str, rust_call, py_call) -> dict[str, Any]:
            """Run 1 warmup + 3 measured runs per engine, return 3-run median stats."""
            # Warmup (unmeasured) to eliminate cold-import / cache bias.
            rust_call()
            py_call()

            rust_runs: list[float] = []
            python_runs: list[float] = []
            for _ in range(3):
                rs = time.perf_counter()
                rust_call()
                rust_runs.append((time.perf_counter() - rs) * 1000.0)

                ps = time.perf_counter()
                py_call()
                python_runs.append((time.perf_counter() - ps) * 1000.0)

            rust_median = statistics.median(rust_runs)
            python_median = statistics.median(python_runs)
            speedup = round(python_median / rust_median, 2) if rust_median else None

            return {
                "label": label,
                "rust_runs_ms": [round(v, 3) for v in rust_runs],
                "python_runs_ms": [round(v, 3) for v in python_runs],
                "rust_median_ms": round(rust_median, 3),
                "python_median_ms": round(python_median, 3),
                "rust_ms": round(rust_median, 3),
                "python_ms": round(python_median, 3),
                "speedup_x": speedup,
                "runs": 3,
                "method": "3-run median",
            }

        # contact_scan
        rust_contacts_call = lambda: json.loads(_accel.compute_contacts_rs(protein, fmt, ligand))
        py_contacts_call = lambda: _py_contacts(protein, fmt, ligand)
        r_contact = rust_contacts_call()
        p_contact = py_contacts_call()
        contact_case = _measure(
            "BRAF 4MNE · Vemurafenib pose",
            lambda: json.loads(_accel.compute_contacts_rs(protein, fmt, ligand)),
            lambda: _py_contacts(protein, fmt, ligand),
        )
        contact_case["case"] = "contact_scan"
        contact_case["rust_contacts"] = len(r_contact.get("contacts", []))
        contact_case["python_contacts"] = len(p_contact.get("contacts", []))
        contact_case["protein_atoms"] = r_contact.get("protein_atom_count")
        cases.append(contact_case)

        # tanimoto_topk
        tanimoto_case = _measure(
            "2,000 compounds · 2048-bit POPCNT top-10",
            lambda: _accel.top_k_tanimoto_rs(query, db, 10),
            lambda: _py_top_k(query, db, 10),
        )
        tanimoto_case["case"] = "tanimoto_topk"
        cases.append(tanimoto_case)

        # protparam_batch
        protparam_case = _measure(
            "200 sequences · MW/GRAVY/pI/charge/windows",
            lambda: _accel.profile_protein_batch_rs(seq200),
            lambda: [_py_profile(seq) for seq in seq200],
        )
        protparam_case["case"] = "protparam_batch"
        cases.append(protparam_case)

        # pareto_rank
        pareto_case = _measure(
            "2,000 candidates · 4 objectives Pareto rank",
            lambda: _accel.pareto_rank_rs(json.dumps(pareto_candidates), json.dumps(pareto_objectives)),
            lambda: _py_pareto_rank(pareto_candidates, pareto_objectives),
        )
        pareto_case["case"] = "pareto_rank"
        cases.append(pareto_case)

    return {
        "ok": True,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "engine": engine_info(),
        "cases": cases,
        "all_measured_live": True,
    }
