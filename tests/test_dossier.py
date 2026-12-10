"""Dossier PDF and raw-artifact export coverage."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient
from rdkit import Chem

from api.main import app
from core import dossier_export

client = TestClient(app)

LIGAND_SDF = """BioForge test ligand
  RDKit          3D

  2  1  0  0  0  0  0  0  0  0999 V2000
    0.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    1.5000    0.0000    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  1  0
M  END
$$$$
"""

PROTEIN_PDB = """HEADER    TEST PROTEIN
ATOM      1  N   ALA A   1      11.104  13.207   2.100  1.00 20.00           N
ATOM      2  CA  ALA A   1      12.560  13.207   2.100  1.00 20.00           C
END
"""


def _pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page(?![s])", pdf))


def _h2l_context() -> dict:
    return {
        "target": "EGFR",
        "seed_smiles": "CCO",
        "chembl": {"ok": True, "target_chembl_id": "CHEMBL203", "pref_name": "EGFR"},
        "candidates": [
            {
                "name": "BF-06",
                "smiles": "CCO",
                "transform": "morpholine O->NH",
                "formula": "C2H6O",
                "mw": 46.07,
                "logp": -0.31,
                "qed": 0.51,
                "sa_score": 2.4,
                "tox21": 0.283,
                "herg": 0.999,
                "score": 0.71,
            }
        ],
        "selected": {"name": "BF-06", "smiles": "CCO", "mw": 46.07, "logp": -0.31, "qed": 0.51},
        "inspection": {
            "smiles": "CCO",
            "sa_score": 2.4,
            "properties": {"mw": 46.07, "logp": -0.31, "tpsa": 20.2, "hbd": 1, "hba": 1, "qed": 0.51},
            "pains": [],
            "brenk": [{"name": "aliphatic_long_chain"}],
        },
        "dock": {"engine": "Vina", "scores": [-7.91]},
        "critique": {"text": "Clean liability profile.", "provider_label": "NVIDIA NIM"},
    }


def _triage_context() -> dict:
    return {
        "model_key": "cardiovascular",
        "prediction": {
            "model_label": "Cardiovascular Risk",
            "risk_pct": 78.8,
            "tier": {"label": "VERY HIGH"},
            "base_value": -3.627,
            "drivers": [
                {
                    "feature": "cholesterol",
                    "label": "Total cholesterol",
                    "value": 285,
                    "unit": "mg/dL",
                    "shap": 1.858,
                    "direction": "increases",
                    "normal": "<200",
                }
            ],
            "features": {"age": 72, "systolic_bp": 168, "cholesterol": 285, "glucose": 182, "bmi": 36.5, "max_hr": 92},
        },
        "evidence": [
            {
                "driver": {"label": "Total cholesterol"},
                "papers": {
                    "papers": [
                        {
                            "pmid": "31126110",
                            "title": "Dietary Fiber, Atherosclerosis, and Cardiovascular Disease.",
                            "journal": "Nutrients",
                            "year": 2019,
                            "url": "https://pubmed.ncbi.nlm.nih.gov/31126110/",
                        }
                    ]
                },
            }
        ],
        "summary": {"text": "Cholesterol dominates the risk margin.", "provider_label": "NVIDIA NIM"},
    }


def _docking_context() -> dict:
    return {
        "key": "mpro",
        "label": "Mpro",
        "pdb_id": "7VH8",
        "protein": "SARS-CoV-2 main protease",
        "mutation": "-",
        "ligand": "Nirmatrelvir",
        "method": "Co-crystal ligand 4WI",
        "chain": "A",
        "summary": {
            "total": 2,
            "hbond": 1,
            "hydrophobic": 1,
            "clash": 0,
            "covalent": 0,
            "residues": 2,
            "min_distance": 1.81,
            "top_contact": "HIS163",
            "top_contact_detail": "HIS163 | H-bond 2.68 A",
        },
        "thresholds": {"hbond": 3.5, "hydrophobic": 4.0, "clash": 2.5, "covalent": 2.05},
        "contacts": [
            {
                "id": "A:163:hbond:NE2:O29",
                "label": "HIS163",
                "resname": "HIS",
                "resi": 163,
                "chain": "A",
                "type": "hbond",
                "protein_atom": "NE2",
                "ligand_atom": "O29",
                "distance": 2.68,
                "protein_xyz": [1.0, 2.0, 3.0],
                "ligand_xyz": [1.5, 2.0, 3.0],
            },
            {
                "id": "A:166:hydrophobic:CB:C1",
                "label": "GLU166",
                "resname": "GLU",
                "resi": 166,
                "chain": "A",
                "type": "hydrophobic",
                "protein_atom": "CB",
                "ligand_atom": "C1",
                "distance": 3.48,
                "protein_xyz": [4.0, 5.0, 6.0],
                "ligand_xyz": [5.0, 5.0, 6.0],
            },
        ],
        "notes": "Nirmatrelvir is the active-site benchmark.",
        "source": "https://www.rcsb.org/structure/7VH8",
        "protein_pdb": PROTEIN_PDB,
        "ligand_sdf": LIGAND_SDF,
    }


def _safety_context() -> dict:
    return {
        "drugs": ["clopidogrel", "omeprazole"],
        "faers": {
            "drug": "clopidogrel",
            "total_reports": 220208,
            "serious": {"serious_pct": 81.9},
            "top_events": [
                {"term": "Haemorrhage", "count": 4200, "pct": 1.9, "prr": 3.4, "signal": True}
            ],
            "top_prr": 3.4,
            "top_prr_event": "Haemorrhage",
            "risk_tier": "high",
        },
        "interactions": {
            "summary": {"risk_level": "high", "conflict_count": 1, "pgx_count": 1},
            "conflicts": [
                {
                    "severity": "high",
                    "enzyme": "CYP2C19",
                    "victim": "clopidogrel",
                    "perpetrator": "omeprazole",
                    "effect": "reduced activation",
                    "recommendation": "avoid",
                }
            ],
            "pgx_alerts": [
                {
                    "gene": "CYP2C19",
                    "drug": "clopidogrel",
                    "phenotype": "poor metabolizer",
                    "cpic_level": "A",
                    "recommendation": "alternative",
                }
            ],
            "matrix": [
                {
                    "drug": "Clopidogrel",
                    "known": True,
                    "drug_class": "P2Y12 antiplatelet prodrug",
                    "mw": 321.8,
                    "cells": [
                        {"enzyme": "CYP2C19", "severity": "high", "short": "HIGH"}
                    ],
                }
            ],
        },
        "brief": {"text": "Monitor bleeding risk.", "provider_label": "NVIDIA NIM"},
    }


def _post(lab: str, fmt: str, context: dict):
    return client.post(
        "/api/export/dossier",
        json={"lab": lab, "format": fmt, "context": context},
    )


@pytest.mark.parametrize(
    ("lab", "context"),
    [
        ("hit-to-lead", _h2l_context()),
        ("disease-triage", _triage_context()),
        ("mutation-docking", _docking_context()),
        ("drug-safety", _safety_context()),
    ],
)
def test_every_lab_pdf_is_two_pages(lab: str, context: dict):
    response = _post(lab, "pdf", context)
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")
    assert _pages(response.content) == 2
    assert response.headers["content-type"] == "application/pdf"
    assert "attachment; filename=" in response.headers["content-disposition"]
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    ("lab", "fmt", "content_type", "suffix"),
    [
        ("hit-to-lead", "sdf", "chemical/x-mdl-sdfile", ".sdf"),
        ("hit-to-lead", "csv", "text/csv; charset=utf-8", ".csv"),
        ("disease-triage", "csv", "text/csv; charset=utf-8", ".csv"),
        ("mutation-docking", "pdb", "chemical/x-pdb", ".pdb"),
        ("mutation-docking", "sdf", "chemical/x-mdl-sdfile", ".sdf"),
        ("mutation-docking", "csv", "text/csv; charset=utf-8", ".csv"),
        ("drug-safety", "csv", "text/csv; charset=utf-8", ".csv"),
    ],
)
def test_raw_artifacts(lab: str, fmt: str, content_type: str, suffix: str):
    context = {
        "hit-to-lead": _h2l_context,
        "disease-triage": _triage_context,
        "mutation-docking": _docking_context,
        "drug-safety": _safety_context,
    }[lab]()
    response = _post(lab, fmt, context)
    assert response.status_code == 200
    assert response.headers["content-type"] == content_type
    assert response.headers["content-disposition"].endswith(f'{suffix}"')
    assert response.content


def test_h2l_sdf_falls_back_to_selected_smiles():
    context = _h2l_context()
    context["dock"] = {}
    payload, media_type, name = dossier_export.build("hit-to-lead", "sdf", context)
    assert media_type == "chemical/x-mdl-sdfile"
    assert name.endswith(".sdf")
    mol = Chem.MolFromMolBlock(payload.decode().split("$$$$")[0], sanitize=False)
    assert mol is not None
    assert mol.GetNumAtoms() == 3
    assert "SMILES" in payload.decode()


def test_pdb_complex_contains_protein_and_hetatm():
    payload, media_type, _ = dossier_export.build("mutation-docking", "pdb", _docking_context())
    text = payload.decode()
    assert media_type == "chemical/x-pdb"
    assert text.count("HETATM") == 2
    assert "ATOM" in text
    assert text.rstrip().endswith("END")


def test_csv_sanitizes_formula_cells():
    context = _h2l_context()
    context["candidates"][0]["name"] = "=HYPERLINK(\"http://evil\")"
    payload, _, _ = dossier_export.build("hit-to-lead", "csv", context)
    text = payload.decode()
    assert "'=HYPERLINK" in text
    assert ",=HYPERLINK" not in text


def test_unsupported_pairs_return_422():
    assert _post("disease-triage", "sdf", {}).status_code == 422
    assert _post("drug-safety", "pdb", {}).status_code == 422
    assert _post("hit-to-lead", "docx", {}).status_code == 422
    assert _post("unknown-lab", "pdf", {}).status_code == 422


@pytest.mark.parametrize("lab", ["hit-to-lead", "disease-triage", "mutation-docking", "drug-safety"])
def test_empty_context_still_two_pages(lab: str):
    payload, _, _ = dossier_export.build(lab, "pdf", {})
    assert _pages(payload) == 2


def test_context_size_guard():
    with pytest.raises(ValueError):
        dossier_export.build("hit-to-lead", "pdf", {"blob": "x" * 8_100_000})


def test_spec_has_metrics_tables_synthesis_and_references():
    for lab, context in (
        ("hit-to-lead", _h2l_context()),
        ("disease-triage", _triage_context()),
        ("mutation-docking", _docking_context()),
        ("drug-safety", _safety_context()),
    ):
        spec = dossier_export._build_spec(lab, context)
        assert spec["metrics"]
        assert spec["findings"]
        assert spec["primary_table"]["rows"]
        assert spec["synthesis"]["text"]
        assert spec["references"]
