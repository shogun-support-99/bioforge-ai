"""TestClient coverage for every BioForge AI UI v2 API route."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from api.main import app
from core.llm_router import LLMResponse

client = TestClient(app)


def _candidate(name: str = "BF-01", smiles: str = "CCO") -> dict:
    return {
        "name": name,
        "smiles": smiles,
        "transform": "ethyl -> methyl",
        "parent_smiles": "CCCO",
        "formula": "C2H6O",
        "mw": 46.07,
        "logp": -0.31,
        "hbd": 1,
        "hba": 1,
        "tpsa": 20.2,
        "rotb": 0,
        "rings": 0,
        "heavy_atoms": 3,
        "qed": 0.42,
        "lipinski_violations": 0,
        "lipinski_pass": True,
    }


def _llm(text: str = "Mock review.") -> LLMResponse:
    return LLMResponse(
        text=text,
        provider="nvidia",
        provider_label="NVIDIA NIM",
        model="nvidia/nemotron-test",
        latency_ms=123,
        ok=True,
        attempts=[],
        error=None,
    )


def test_health_contract():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["free_models"] == 39
    assert data["policy"] == "free-only"
    assert len(data["providers"]) == 3
    assert "nvapi" not in response.text.lower()
    assert "secret" not in response.text.lower()


def test_hit_to_lead_preset():
    response = client.get("/api/hit-to-lead/preset")
    assert response.status_code == 200
    data = response.json()
    assert len(data["bundle"]["candidates"]) == 15
    assert data["bundle"]["target"] == "EGFR"
    assert data["protein_pdb"].startswith("HEADER")
    assert data["seed"]["qed"] > 0


def test_hit_to_lead_run(monkeypatch):
    monkeypatch.setattr(
        "api.main.bio_apis.chembl_target_context",
        lambda target: {"ok": True, "target_chembl_id": "CHEMBL203", "pref_name": "EGFR", "n_activities": 479, "median_ic50_nm": 508.0},
    )
    monkeypatch.setattr(
        "api.main.chem_utils.generate_analogs",
        lambda smiles, count: [_candidate("BF-01"), _candidate("BF-02", "CCN")],
    )
    monkeypatch.setattr(
        "api.main.admet_scorer.predict_batch",
        lambda smiles: [{"tox21": 0.2, "tox21_max": 0.4, "herg": 0.1, "admet_model": "mock"} for _ in smiles],
    )
    monkeypatch.setattr(
        "api.main.bionemo_client.dock_ligand",
        lambda *args, **kwargs: {"ok": True, "engine": "vina", "scores": [-7.5, -7.1], "poses_sdf": "MOCK"},
    )
    response = client.post("/api/hit-to-lead/run", json={"target": "EGFR", "analog_count": 5})
    assert response.status_code == 200, response.text
    data = response.json()
    assert len(data["candidates"]) == 2
    assert data["top_candidate"]["score"] >= data["candidates"][1]["score"]
    assert data["top_dock"]["ok"] is True


def test_hit_to_lead_bad_smiles(monkeypatch):
    def _boom(smiles, count):
        raise ValueError("unparseable")

    monkeypatch.setattr("api.main.chem_utils.generate_analogs", _boom)
    response = client.post("/api/hit-to-lead/run", json={"seed_smiles": "not-a-smiles"})
    assert response.status_code == 400
    assert "invalid SMILES" in response.json()["detail"]


def test_hit_inspect_contract():
    response = client.post(
        "/api/hit-to-lead/inspect",
        json={
            "smiles": "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1",
            "name": "Gefitinib",
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["ok"] is True
    assert data["name"] == "Gefitinib"
    assert data["svg"].lstrip().startswith("<svg")
    assert "stroke:#E0E5EF" in data["svg"]
    assert data["svg_bytes"] < 30_000
    assert 1.0 <= data["sa_score"] <= 10.0
    assert len(data["r_groups"]) == 9
    assert all({"key", "label", "smiles", "ok"} <= set(group) for group in data["r_groups"])
    assert data["properties"]["qed"] > 0
    assert data["admet"]["admet_model"]
    assert data["status"] in {"LEAD", "VIABLE", "MODERATE", "LIABILITY"}
    assert data["elapsed_ms"] >= 0
    assert "rdkit.js" not in response.text.lower()


def test_hit_inspect_transform_and_alerts():
    response = client.post(
        "/api/hit-to-lead/inspect",
        json={"smiles": "c1ccc(O)c(O)c1", "transform": "fluorine"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["applied_transform"] == {"key": "fluorine", "label": "+F"}
    assert data["smiles"] != "c1ccc(O)c(O)c1"
    assert any(alert["catalog"] == "PAINS" for alert in data["pains"])
    assert any(alert["catalog"] == "Brenk" for alert in data["brenk"])


def test_hit_inspect_rejects_bad_smiles():
    response = client.post("/api/hit-to-lead/inspect", json={"smiles": "not-a-smiles"})
    assert response.status_code == 400
    assert "invalid SMILES" in response.json()["detail"]


def test_hit_to_lead_preset_has_liabilities():
    response = client.get("/api/hit-to-lead/preset")
    assert response.status_code == 200
    row = response.json()["bundle"]["candidates"][0]
    assert "sa_score" in row
    assert "pains_count" in row
    assert "brenk_count" in row


def test_hit_to_lead_dock(monkeypatch):
    monkeypatch.setattr(
        "api.main.bionemo_client.dock_ligand",
        lambda *args, **kwargs: {"ok": True, "engine": "vina", "scores": [-7.4], "poses_sdf": "MOCK"},
    )
    response = client.post("/api/hit-to-lead/dock", json={"smiles": "CCO", "name": "BF-01"})
    assert response.status_code == 200, response.text
    assert response.json()["dock"]["scores"] == [-7.4]


def test_hit_to_lead_critique(monkeypatch):
    monkeypatch.setattr("api.main.llm_router.ask_free_llm", lambda *args, **kwargs: _llm("Section 1. Mock."))
    response = client.post(
        "/api/hit-to-lead/critique",
        json={"target": "EGFR", "candidates": [_candidate()], "chembl": {"ok": True}},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["provider_label"] == "NVIDIA NIM"


def test_disease_triage_predict():
    response = client.post(
        "/api/disease-triage/predict",
        json={"model_key": "cardiovascular", "include_pubmed": False, "include_llm": False},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    prediction = data["prediction"]
    assert 0.0 <= prediction["risk"] <= 1.0
    assert len(prediction["drivers"]) == 6
    assert prediction["tier"]["label"]
    assert data["evidence"] == []
    assert data["llm"] is None


def test_disease_triage_unknown_model():
    response = client.post("/api/disease-triage/predict", json={"model_key": "cancer"})
    assert response.status_code == 422


def test_mutation_docking_preset():
    response = client.get("/api/mutation-docking/preset")
    assert response.status_code == 200
    data = response.json()
    assert data["bundle"]["mutation"] == "T790M"
    assert data["bundle"]["delta"]["kcal_mol"] == 0.643
    assert data["wt_pdb"].startswith("HEADER")
    assert "ATOM" in data["mutant_pdb"] and data["mutant_pdb"].rstrip().endswith("END")


def test_mutation_docking_fold(monkeypatch):
    monkeypatch.setattr(
        "api.main.bionemo_client.mutate_sequence",
        lambda sequence, notation, offset=0: {"ok": True, "sequence": "MOCKMUT", "position": 790, "notation": notation},
    )
    monkeypatch.setattr(
        "api.main.bionemo_client.fold_sequence_esmfold",
        lambda sequence, timeout=180: {"ok": True, "pdb": "HEADER MOCK", "mean_plddt": 88.0, "provider": "esm-atlas"},
    )
    scores = iter([-7.78, -7.14])
    monkeypatch.setattr(
        "api.main.bionemo_client.dock_ligand",
        lambda *args, **kwargs: {"ok": True, "engine": "vina", "scores": [next(scores)]},
    )
    response = client.post("/api/mutation-docking/fold", json={"sequence": "MKTFFVWLL", "dock": True})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["wt_score"] == -7.78
    assert data["mut_score"] == -7.14
    assert data["delta"] == pytest.approx(0.64, abs=0.001)


def test_mutation_docking_analyze(monkeypatch):
    monkeypatch.setattr("api.main.llm_router.ask_free_llm", lambda *args, **kwargs: _llm("Resistance."))
    response = client.post("/api/mutation-docking/analyze", json={})
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["delta"] == pytest.approx(0.64, abs=0.001)
    assert data["direction"] == "weaker"


def test_spa_placeholder_or_bundle():
    response = client.get("/")
    assert response.status_code in (200, 503)
    if response.status_code == 503:
        assert response.json()["detail"] == "frontend is not built yet"
