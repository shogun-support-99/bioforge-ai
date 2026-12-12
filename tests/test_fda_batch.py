"""v6 Prompt 1: FDA reference similarity, Murcko scaffold and batch screening."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
from rdkit import Chem

from api.main import app
from core import fda_similarity

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "fda_reference_drugs.json"
GEFITINIB = "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1"


def test_reference_library_has_120_valid_fda_drugs():
    payload = json.loads(DATA.read_text("utf-8"))
    drugs = payload["drugs"]
    assert payload["count"] == 120
    assert len(drugs) == 120
    assert len({drug["name"] for drug in drugs}) == 120
    assert all(Chem.MolFromSmiles(drug["smiles"]) is not None for drug in drugs)
    assert all(drug["drug_class"] for drug in drugs)
    assert fda_similarity.library_size() == 120

    classes = " ".join(drug["drug_class"].lower() for drug in drugs)
    assert "egfr" in classes
    assert "antiviral" in classes or "hiv" in classes
    assert "statin" in classes or "hmg-coa" in classes
    assert "ssri" in classes
    assert "nsaid" in classes


def test_closest_fda_match_is_exact_for_gefitinib():
    matches = fda_similarity.closest_fda_drugs(GEFITINIB, top_n=3)
    assert len(matches) == 3
    assert matches[0]["name"] == "Gefitinib"
    assert matches[0]["tanimoto"] == 1.0
    assert matches[0]["drug_class"] == "EGFR inhibitor"
    assert matches == sorted(matches, key=lambda item: -item["tanimoto"])
    assert matches[1]["tanimoto"] < 1.0


def test_murcko_scaffold_and_invalid_smiles():
    scaffold = fda_similarity.murcko_scaffold_smiles(GEFITINIB)
    assert scaffold
    assert "c1ccc" in scaffold or "c1cc" in scaffold
    assert fda_similarity.murcko_scaffold_smiles("not-a-smiles") is None


def test_inspect_extends_with_fda_match_and_scaffold():
    response = client.post(
        "/api/hit-to-lead/inspect",
        json={"smiles": GEFITINIB, "name": "Gefitinib", "theme": "dark"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["closest_fda_drugs"][0]["name"] == "Gefitinib"
    assert data["closest_fda_drugs"][0]["tanimoto"] == 1.0
    assert data["murcko_scaffold_smiles"]
    assert data["svg"].startswith("<svg") or "<svg" in data["svg"]
    assert data["elapsed_ms"] < 500


def test_batch_screen_ranks_rows_and_reports_invalid_lines():
    response = client.post(
        "/api/hit-to-lead/batch",
        json={
            "smiles": [
                GEFITINIB + ",Gefitinib",
                "CC(=O)Oc1ccccc1C(=O)O,Aspirin",
                "not-a-smiles,Broken",
            ],
            "theme": "dark",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["count"] == 2
    assert data["submitted"] == 3
    assert data["library_size"] == 120
    assert data["invalid"] == [
        {"index": 2, "input": "not-a-smiles,Broken", "error": "invalid SMILES"}
    ]
    scores = [row["score"] for row in data["rows"]]
    assert scores == sorted(scores, reverse=True)
    assert [row["rank"] for row in data["rows"]] == [1, 2]
    names = {row["name"]: row for row in data["rows"]}
    assert names["Gefitinib"]["closest_fda_drug"] == "Gefitinib"
    assert names["Gefitinib"]["closest_fda_tanimoto"] == 1.0
    assert names["Gefitinib"]["pains_count"] == 0
    assert names["Gefitinib"]["qed"] > 0
    assert names["Gefitinib"]["status"] in {"LEAD", "VIABLE", "MODERATE", "LIABILITY"}


def test_batch_screen_bounds():
    too_few = client.post("/api/hit-to-lead/batch", json={"smiles": [GEFITINIB]})
    assert too_few.status_code == 422
    too_many = client.post("/api/hit-to-lead/batch", json={"smiles": [GEFITINIB] * 26})
    assert too_many.status_code == 422
