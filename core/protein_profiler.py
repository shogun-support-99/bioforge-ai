"""BioPython ProtParam developability profiler for designed and folded proteins.

Runs in a few milliseconds per sequence and is used by RFD4-Proteina designs,
ESMFold results, and Module 3 PDF dossiers.
"""

from __future__ import annotations

from typing import Any

from Bio.SeqUtils.ProtParam import ProteinAnalysis

from core import rust_bridge

STANDARD_AA = set("ACDEFGHIKLMNPQRSTVWY")


def clean_protein_sequence(sequence: str) -> str:
    """Keep standard one-letter amino acids, uppercased."""
    return "".join(char for char in str(sequence or "").upper() if char in STANDARD_AA)


def profile_sequence(sequence: str) -> dict[str, Any]:
    """Return ProtParam developability telemetry for a protein sequence.

    Keys follow the API contract: mw_kda, isoelectric_point, gravy,
    instability_index, is_stable, aromaticity, helix_frac, turn_frac,
    sheet_frac. Invalid or too-short sequences return ok=False.
    """
    cleaned = clean_protein_sequence(sequence)
    if len(cleaned) < 8:
        return {
            "ok": False,
            "error": "sequence must contain at least 8 standard amino acids",
            "sequence_length": len(cleaned),
        }
    analysis = ProteinAnalysis(cleaned)
    helix, turn, sheet = analysis.secondary_structure_fraction()
    instability = float(analysis.instability_index())
    native = rust_bridge.profile_protein(cleaned)
    if native.get("ok"):
        mw_kda = native["mw_kda"]
        isoelectric_point = native["isoelectric_point"]
        gravy = native["gravy"]
        aromaticity = native["aromaticity"]
        engine = native["compute_engine"]
        compute_ms = native["compute_ms"]
    else:  # pragma: no cover - defensive fallback
        mw_kda = round(analysis.molecular_weight() / 1000.0, 3)
        isoelectric_point = round(float(analysis.isoelectric_point()), 2)
        gravy = round(float(analysis.gravy()), 3)
        aromaticity = round(float(analysis.aromaticity()), 3)
        engine = "python-fallback"
        compute_ms = 0.0
    return {
        "ok": True,
        "sequence_length": len(cleaned),
        "mw_kda": mw_kda,
        "isoelectric_point": isoelectric_point,
        "gravy": gravy,
        "instability_index": round(instability, 2),
        "is_stable": instability < 40.0,
        "aromaticity": aromaticity,
        "helix_frac": round(float(helix), 3),
        "turn_frac": round(float(turn), 3),
        "sheet_frac": round(float(sheet), 3),
        "aggregation_windows": native.get("aggregation_windows", []),
        "unpaired_cys": native.get("unpaired_cys"),
        "compute_engine": engine,
        "compute_ms": compute_ms,
        "source": "BioPython ProtParam · ProteinAnalysis + bioforge_accel",
    }
