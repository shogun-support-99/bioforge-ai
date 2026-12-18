"""BioPython ProtParam developability profiling and Module 3 integration tests."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from api.main import app
from core import dossier_export, protein_profiler, rfd4_client

client = TestClient(app)

EGFR_SEQUENCE = (
    "ATSPKANKEILDEAYVMASVDNPHVCRLLGICLTSTVQLITQLMPFGCLLDYVREHKDNIGS"
    "QYLLNWCVQIAKGMNYLEDRRLVHRDLAARNVLVKTPQH"
)


def test_profiler_returns_numeric_protparam_telemetry():
    profile = protein_profiler.profile_sequence(EGFR_SEQUENCE)
    assert profile["ok"] is True
    assert profile["sequence_length"] == 101
    assert 11.0 < profile["mw_kda"] < 12.0
    assert 7.5 < profile["isoelectric_point"] < 8.2
    assert -0.2 < profile["gravy"] < 0.1
    assert 40 < profile["instability_index"] < 45
    assert profile["is_stable"] is False
    for key in ("aromaticity", "helix_frac", "turn_frac", "sheet_frac"):
        assert 0.0 <= profile[key] <= 1.0
    assert "ProtParam" in profile["source"]


def test_profiler_flags_stable_design_and_strips_nonstandard_characters():
    design = rfd4_client.reference_designs()["monomer"]
    profile = protein_profiler.profile_sequence("  " + design["sequence"].lower() + "*\n")
    assert profile["ok"] is True
    assert profile["sequence_length"] == 60
    assert profile["instability_index"] < 40
    assert profile["is_stable"] is True


def test_profiler_rejects_short_or_empty_sequences():
    for sequence in ("", "ACDE", "XXXXXX", "MKTFFVWLL"[:7]):
        profile = protein_profiler.profile_sequence(sequence)
        assert profile["ok"] is False
        assert "at least 8" in profile["error"]


def test_rfd4_presets_expose_protparam_for_every_reference_design():
    response = client.get("/api/mutation-docking/rfd4/presets")
    assert response.status_code == 200
    for task, design in response.json()["designs"].items():
        profile = design["protparam"]
        assert profile["ok"] is True, task
        assert profile["mw_kda"] > 0
        assert profile["isoelectric_point"] > 0


def test_design_api_backfills_missing_protparam(monkeypatch):
    reference = dict(rfd4_client.reference_designs()["monomer"])
    reference.pop("protparam", None)
    monkeypatch.setattr(rfd4_client, "design", lambda *args, **kwargs: dict(reference))
    response = client.post(
        "/api/mutation-docking/rfd4/design",
        json={"task": "monomer", "length": 60, "diffusion_steps": 20},
    )
    assert response.status_code == 200
    profile = response.json()["protparam"]
    assert profile["ok"] is True
    assert profile["sequence_length"] == 60


def test_fold_api_attaches_protparam_to_wild_type_and_mutant(monkeypatch):
    monkeypatch.setattr(
        "api.main.bionemo_client.mutate_sequence",
        lambda sequence, notation, offset=0: {
            "ok": True,
            "sequence": "MKTFFVWLLA",
            "position": 790,
            "notation": notation,
        },
    )
    monkeypatch.setattr(
        "api.main.bionemo_client.fold_sequence_esmfold",
        lambda sequence, timeout=180: {
            "ok": True,
            "pdb": "HEADER MOCK",
            "mean_plddt": 88.0,
            "provider": "esm-atlas",
        },
    )
    response = client.post("/api/mutation-docking/fold", json={"sequence": EGFR_SEQUENCE})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["wt"]["protparam"]["ok"] is True
    assert data["wt"]["protparam"]["sequence_length"] == 101
    assert data["mutant"]["protparam"]["ok"] is True
    assert data["mutant"]["protparam"]["sequence_length"] == 10


def test_mutation_dossier_appends_developability_table():
    context = {
        "label": "BRAF V600E",
        "pdb_id": "3OG7",
        "protein": "BRAF",
        "mutation": "V600E",
        "ligand": "Vemurafenib",
        "contacts": [],
        "summary": {"total": 0, "hbond": 0, "hydrophobic": 0, "clash": 0, "covalent": 0},
        "thresholds": {},
        "protparam": protein_profiler.profile_sequence(EGFR_SEQUENCE),
    }
    payload, media_type, filename = dossier_export.build("mutation-docking", "pdf", context)
    assert media_type == "application/pdf"
    assert filename.endswith(".pdf")
    assert payload.startswith(b"%PDF")
    assert len(re.findall(rb"/Type\s*/Page(?![s])", payload)) >= 2
