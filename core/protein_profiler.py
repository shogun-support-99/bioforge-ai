"""BioPython ProtParam developability profiler for designed and folded proteins.

Runs in a few milliseconds per sequence and is used by RFD4-Proteina designs,
ESMFold results, and Module 3 PDF dossiers.
"""

from __future__ import annotations

from typing import Any

from Bio.SeqUtils.ProtParam import ProteinAnalysis

STANDARD_AA = set("ACDEFGHIKLMNPQRSTVWY")


def clean_protein_sequence(sequence: str) -> str:
    """Keep standard one-letter amino acids, uppercased."""
    return "".join(char for char in str(sequence or "").upper() if char in STANDARD_AA)


def profile_sequence(sequence: str) -> dict[str, Any]:
    """Return ProtParam developability telemetry for a protein sequence.

    Keys follow the v6 API contract: mw_kda, isoelectric_point, gravy,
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
    return {
        "ok": True,
        "sequence_length": len(cleaned),
        "mw_kda": round(analysis.molecular_weight() / 1000.0, 3),
        "isoelectric_point": round(float(analysis.isoelectric_point()), 2),
        "gravy": round(float(analysis.gravy()), 3),
        "instability_index": round(instability, 2),
        "is_stable": instability < 40.0,
        "aromaticity": round(float(analysis.aromaticity()), 3),
        "helix_frac": round(float(helix), 3),
        "turn_frac": round(float(turn), 3),
        "sheet_frac": round(float(sheet), 3),
        "source": "BioPython ProtParam · ProteinAnalysis",
    }
