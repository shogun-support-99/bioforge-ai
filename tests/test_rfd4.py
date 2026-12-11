"""Offline tests for the RFD4-Proteina client and Module 3 API routes."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import app
from core import rfd4_client

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]


def test_monomer_request_matches_verified_nim_schema():
    payload = rfd4_client.build_request("monomer", 60, 20)
    assert payload["task"] == "generation"
    assert payload["input"]["format"] == "annotated_cif"
    assert payload["input"]["file"]["filename"] == "bioforge_monomer_60.cif"
    assert payload["sampling"]["num_steps"] == 20
    assert payload["sampling"]["recycle_strategy"] == "thinking_low"
    assert payload["output"] == {"structure_format": "mmcif", "include_sequence": True}
    cif = payload["input"]["file"]["content"]
    assert cif.startswith("data_structure\n")
    assert cif.count(" GLY A 1 ") == 60 * 4


def test_binder_request_preserves_target_and_missing_residue_gaps():
    payload = rfd4_client.build_request("egfr_binder", 60, 20)
    cif = payload["input"]["file"]["content"]
    assert "_rfd_design.sampled_contig 60-60,/0,A697-1019" in cif
    assert "HETATM X UNK . 60-60 A 1 1" in cif
    # Original numbering preserves the 865 -> 876 and 989 -> 1003 gaps.
    assert cif.count(" B 0 865 ") > 0
    assert cif.count(" B 0 876 ") > 0
    assert cif.count(" B 0 989 ") > 0
    assert cif.count(" B 0 1003 ") > 0
    assert " B 0 866 " not in cif
    assert len(rfd4_client._target_residues("egfr_binder")) == 300
    assert payload["metrics"]["tags"] == ["design", "interchain_interactions"]


def test_reference_bundle_contains_real_structures_and_metrics():
    references = rfd4_client.reference_designs()
    assert set(references) == {"monomer", "egfr_binder", "braf_binder"}
    for task, design in references.items():
        assert design["source"] == rfd4_client.REFERENCE_SOURCE
        assert design["is_live"] is False and design["reference"] is True
        assert design["mmcif_data"].startswith("data_")
        assert "_atom_site.Cartn_x" in design["mmcif_data"]
        assert len(design["sequence"]) == 60, task
        assert design["residue_count"] == 60
        assert design["structure_residue_count"] >= 60
        assert 0 <= design["clash_fraction"] <= 1
        assert 0 <= design["bond_violations"] <= 1
        assert design["diffusion_steps"] == 20


def _live_response() -> dict:
    reference = rfd4_client.reference_designs()["monomer"]
    return {
        "request_id": "unit-live",
        "model": {"model_name": "rfd4-proteina"},
        "schedule": {"num_steps": 20},
        "designs": [{
            "sequence": reference["sequence"],
            "structure": {"format": "mmcif", "filename": "unit.cif", "content": reference["mmcif_data"]},
            "metrics": {
                "clash_metrics.frac_atoms_clashing_1p5A": reference["clash_fraction"],
                "bond_length_metrics.bond_length.frac_unreasonable": reference["bond_violations"],
            },
            "diagnostics": {"num_designed_residues": 60},
        }],
        "warnings": [],
    }


class FakeResponse:
    def __init__(self, status_code: int, payload: dict | None = None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


def test_live_success_sha1_disk_cache_and_24h_hit(tmp_path, monkeypatch):
    monkeypatch.setattr(rfd4_client, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(rfd4_client, "_key", lambda: "unit-test-secret")
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        assert kwargs["timeout"] == 75.0
        assert kwargs["headers"]["NVCF-POLL-SECONDS"] == "75"
        return FakeResponse(200, _live_response())

    monkeypatch.setattr(rfd4_client.requests, "post", fake_post)
    live = rfd4_client.design("monomer", 60, 20, force_live=True)
    assert live["source"] == rfd4_client.LIVE_SOURCE
    assert live["is_live"] is True and live["cached"] is False
    assert len(calls) == 1
    cache_files = list(tmp_path.glob("*.json"))
    assert len(cache_files) == 1
    assert len(cache_files[0].stem) == 40
    assert "unit-test-secret" not in cache_files[0].read_text("utf-8")

    cached = rfd4_client.design("monomer", 60, 20)
    assert cached["cached"] is True
    assert cached["source"] == rfd4_client.LIVE_SOURCE
    assert "24h cache hit" in cached["notice"]
    assert len(calls) == 1  # second request did not hit the network


def test_stale_cache_and_403_use_labelled_reference(tmp_path, monkeypatch):
    monkeypatch.setattr(rfd4_client, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(rfd4_client, "_key", lambda: "unit-test-secret")
    monkeypatch.setattr(rfd4_client.requests, "post", lambda *a, **k: FakeResponse(200, _live_response()))
    rfd4_client.design("monomer", 60, 20, force_live=True)
    cache_file = next(tmp_path.glob("*.json"))
    stale = time.time() - 25 * 60 * 60
    os.utime(cache_file, (stale, stale))
    monkeypatch.setattr(rfd4_client.requests, "post", lambda *a, **k: FakeResponse(403))
    fallback = rfd4_client.design("monomer", 60, 20)
    assert fallback["source"] == rfd4_client.REFERENCE_SOURCE
    assert fallback["is_live"] is False
    assert "HTTP 403 trial access denied" in fallback["notice"]


def test_429_rate_limit_never_fabricates_live_source(monkeypatch):
    monkeypatch.setattr(rfd4_client, "_key", lambda: "unit-test-secret")
    monkeypatch.setattr(rfd4_client.requests, "post", lambda *a, **k: FakeResponse(429))
    result = rfd4_client.design("monomer", 60, 20, force_live=True)
    assert result["source"] == rfd4_client.REFERENCE_SOURCE
    assert result["is_live"] is False
    assert "HTTP 429 rate limit" in result["notice"]
    assert result["mmcif_data"].startswith("data_")


def test_missing_key_uses_reference_without_network(monkeypatch):
    monkeypatch.setattr(rfd4_client, "_key", lambda: "")
    monkeypatch.setattr(
        rfd4_client.requests,
        "post",
        lambda *a, **k: pytest.fail("network must not run without a credential"),
    )
    result = rfd4_client.design("monomer", 60, 20, force_live=True)
    assert result["source"] == rfd4_client.REFERENCE_SOURCE
    assert "NVIDIA_API_KEY not configured" in result["notice"]


def test_rfd4_presets_api_exposes_tasks_and_reference_payload():
    response = client.get("/api/mutation-docking/rfd4/presets")
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True and data["cache_ttl_hours"] == 24
    assert data["timeout_s"] == 75.0
    assert {task["id"] for task in data["tasks"]} == {"monomer", "egfr_binder", "braf_binder"}
    assert data["designs"]["egfr_binder"]["sequence"]
    assert data["designs"]["egfr_binder"]["mmcif_data"].startswith("data_")


def test_rfd4_design_api_returns_mmcif_sequence_source_and_metrics(monkeypatch):
    reference = rfd4_client.reference_designs()["monomer"]
    monkeypatch.setattr(rfd4_client, "design", lambda *args, **kwargs: reference)
    response = client.post(
        "/api/mutation-docking/rfd4/design",
        json={"task": "monomer", "length": 60, "diffusion_steps": 20},
    )
    assert response.status_code == 200
    data = response.json()
    for key in ("mmcif_data", "sequence", "source", "clash_fraction", "bond_violations", "residue_count", "diffusion_steps"):
        assert key in data
    assert data["source"] == rfd4_client.REFERENCE_SOURCE


def test_rfd4_design_api_validates_binder_length():
    response = client.post(
        "/api/mutation-docking/rfd4/design",
        json={"task": "egfr_binder", "length": 30, "diffusion_steps": 20},
    )
    assert response.status_code == 422
