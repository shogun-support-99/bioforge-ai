"""BioAgent auto-optimize endpoint: LLM proposals verified through RDKit/ADMET."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient
from rdkit import Chem

from api.main import app
from core import bio_agent
from core.llm_router import LLMResponse

client = TestClient(app)

GEFITINIB = "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1"
EDIT_PIPERIDINE = "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCCCC1"
EDIT_METHYL = "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1C"
EDIT_PIPERAZINE = "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCN(C)CC1"
EDIT_PIPERAZINE = "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCN(C)CC1"


def _llm(payload: object) -> LLMResponse:
    return LLMResponse(
        text=json.dumps(payload),
        provider="test",
        provider_label="Test model",
        model="test-model",
        latency_ms=11,
        ok=True,
    )


def _fail_llm(*args, **kwargs) -> LLMResponse:
    return LLMResponse(
        text="",
        provider=None,
        provider_label=None,
        model=None,
        latency_ms=0,
        ok=False,
        error="offline test",
    )


def test_optimize_verifies_llm_edits_and_discards_invalid_smiles(monkeypatch):
    monkeypatch.setattr(
        bio_agent,
        "ask_free_llm",
        lambda *args, **kwargs: _llm(
            {
                "edits": [
                    {"smiles": EDIT_PIPERIDINE, "transform": "morpholine -> piperidine", "rationale": "Removes a metabolic soft spot."},
                    {"smiles": EDIT_PIPERAZINE, "transform": "morpholine -> N-methylpiperazine", "rationale": "Improves basicity and solubility."},
                    {"smiles": EDIT_METHYL, "transform": "morpholine methyl", "rationale": "Adds a solubility handle."},
                ]
            }
        ),
    )
    response = client.post(
        "/api/agent/optimize",
        json={"smiles": GEFITINIB, "name": "Gefitinib", "metrics": {"qed": 0.52}},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["ok"] is True
    assert data["fallback"] is False
    assert data["llm"]["provider_label"] == "Test model"
    assert len(data["candidates"]) == 3
    names = {row["name"] for row in data["candidates"]}
    assert names <= {"OPT-01", "OPT-02", "OPT-03"}
    smiles = {Chem.MolToSmiles(Chem.MolFromSmiles(row["smiles"])) for row in data["candidates"]}
    assert Chem.MolToSmiles(Chem.MolFromSmiles(EDIT_PIPERIDINE)) in smiles
    assert Chem.MolToSmiles(Chem.MolFromSmiles(EDIT_METHYL)) in smiles
    assert Chem.MolToSmiles(Chem.MolFromSmiles(EDIT_PIPERAZINE)) in smiles
    assert Chem.MolToSmiles(Chem.MolFromSmiles(EDIT_PIPERAZINE)) in smiles
    for row in data["candidates"]:
        assert row["verified"] is True
        assert row["source"] == "llm"
        assert set(row["delta"]) == {"qed", "sa_score", "tox21", "herg", "pains_count", "brenk_count"}
        assert row["mw"] >= 180
        assert 0.0 <= row["herg"] <= 1.0
        assert 0.0 <= row["tox21"] <= 1.0
    assert data["base"]["smiles"] == Chem.MolToSmiles(Chem.MolFromSmiles(GEFITINIB))


def test_optimize_uses_deterministic_rdkit_fallback(monkeypatch):
    monkeypatch.setattr(bio_agent, "ask_free_llm", _fail_llm)
    response = client.post("/api/agent/optimize", json={"smiles": GEFITINIB})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["fallback"] is True
    assert len(data["candidates"]) == 3
    for row in data["candidates"]:
        assert row["source"] == "rdkit-fallback"
        assert row["verified"] is True
        assert Chem.MolFromSmiles(row["smiles"]) is not None
        assert row["smiles"] != data["base"]["smiles"]


def test_optimize_rejects_invalid_active_lead():
    response = client.post("/api/agent/optimize", json={"smiles": "not-a-smiles"})
    assert response.status_code == 400
    assert "invalid" in response.json()["detail"].lower()


def test_optimize_requires_a_smiles_field():
    response = client.post("/api/agent/optimize", json={})
    assert response.status_code == 422
