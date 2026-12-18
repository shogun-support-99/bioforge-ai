"""Offline checks for the v3 three-target contact inspector."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import app
from core import contact_analyzer

ROOT = Path(__file__).resolve().parents[1]
PRESET_PATH = ROOT / "data" / "presets" / "contact_presets.json"

client = TestClient(app)


def test_contact_presets_are_cached_and_complete():
    payload = json.loads(PRESET_PATH.read_text("utf-8"))
    assert payload["ok"] is True
    assert set(payload["presets"]) == {"braf_wt", "braf_v600e", "mpro", "egfr_t790m"}
    assert payload["thresholds"] == {"hbond": 3.5, "hydrophobic": 4.0, "clash": 2.5}

    for key, preset in payload["presets"].items():
        assert preset["pdb_id"] in {"4MNE", "3OG7", "7VH8", "3UG2"}
        assert preset["protein_pdb"].startswith("ATOM")
        assert "$$$$" in preset["ligand_sdf"]
        assert preset["contacts"], key
        assert preset["summary"]["total"] == len(preset["contacts"])
        assert preset["summary"]["hbond"] >= 1
        for row in preset["contacts"]:
            assert len(row["protein_xyz"]) == 3
            assert len(row["ligand_xyz"]) == 3
            assert row["distance"] > 0


def test_braf_wt_contacts_use_real_4mne_atoms():
    preset = json.loads(PRESET_PATH.read_text("utf-8"))["presets"]["braf_wt"]
    labels = {row["label"] for row in preset["contacts"]}
    assert "CYS532" in labels
    assert preset["summary"]["top_contact"] == "CYS532"
    assert preset["chain"] == "B"
    assert preset["method"].startswith("Vina docked pose")


def test_braf_v600e_contacts_include_dfg_and_hinge():
    preset = json.loads(PRESET_PATH.read_text("utf-8"))["presets"]["braf_v600e"]
    labels = {row["label"] for row in preset["contacts"]}
    assert {"GLY596", "ASP594", "CYS532"} <= labels
    assert preset["mutation"] == "V600E"
    assert preset["pdb_id"] == "3OG7"


def test_mpro_nirmatrelvir_covalent_warhead():
    preset = json.loads(PRESET_PATH.read_text("utf-8"))["presets"]["mpro"]
    covalent = [row for row in preset["contacts"] if row["type"] == "covalent"]
    assert preset["summary"]["covalent"] == 1
    assert preset["summary"]["clash"] == 0
    assert covalent[0]["label"] == "CYS145"
    assert covalent[0]["protein_atom"] == "SG"
    assert covalent[0]["distance"] <= contact_analyzer.COVALENT_MAX_A


def test_contact_presets_api_index():
    response = client.get("/api/contacts/presets")
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert len(data["presets"]) == 4
    assert data["server"].startswith("FastAPI")
    egfr = next(item for item in data["presets"] if item["key"] == "egfr_t790m")
    assert egfr["ddg_kcal"] == 0.643 and egfr["binding_kcal"] < 0
    assert {item["key"] for item in data["presets"]} == {"braf_wt", "braf_v600e", "mpro", "egfr_t790m"}
    for item in data["presets"]:
        assert item["summary"]["total"] >= 11
        assert item["thresholds"]["hbond"] == 3.5


def test_contact_preset_api_bundle_and_404():
    response = client.get("/api/contacts/preset/braf_v600e")
    assert response.status_code == 200
    bundle = response.json()
    assert bundle["ok"] is True
    assert bundle["protein_pdb"].startswith("ATOM")
    assert bundle["contacts"][0]["type"] in {"hbond", "hydrophobic", "covalent", "clash"}
    assert client.get("/api/contacts/preset/unknown").status_code == 404
