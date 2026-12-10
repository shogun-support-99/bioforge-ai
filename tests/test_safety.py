"""Offline tests for the v3 Drug Safety backend (OpenFDA, CYP450, CPIC)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import app
from core import openfda_client, pgx_knowledge
from core.llm_router import LLMResponse

client = TestClient(app)


def _llm(text: str = "Mock safety synthesis.") -> LLMResponse:
    return LLMResponse(
        text=text,
        provider="nvidia",
        provider_label="NVIDIA NIM",
        model="nvidia/nemotron-test",
        latency_ms=100,
        ok=True,
        attempts=[],
        error=None,
    )


class _FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self) -> dict:
        return self._payload


def test_openfda_query_cache_roundtrip(tmp_path, monkeypatch):
    calls: list[str] = []

    def fake_get(url, **kwargs):
        calls.append(url)
        return _FakeResponse({"results": [], "meta": {"results": {"total": 1}}})

    monkeypatch.setattr(openfda_client, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(openfda_client.requests, "get", fake_get)

    first, first_cached = openfda_client._query({"search": "x", "limit": 1})
    second, second_cached = openfda_client._query({"search": "x", "limit": 1})

    assert first["meta"]["results"]["total"] == 1
    assert first_cached is False
    assert second_cached is True
    assert len(calls) == 1
    assert len(list(tmp_path.glob("*.json"))) == 1


def test_fetch_faers_normalizes_events_and_prr(monkeypatch):
    def fake_query(params):
        search = params.get("search", "")
        count = params.get("count", "")
        if count == "patient.reaction.reactionmeddrapt.exact":
            return (
                {
                    "results": [
                        {"term": "NAUSEA", "count": 100},
                        {"term": "BLEEDING", "count": 50},
                    ]
                },
                False,
            )
        if count == "serious":
            return {"results": [{"term": 1, "count": 120}, {"term": 2, "count": 80}]}, False
        if not search:
            return {"meta": {"results": {"total": 10000}}}, False
        if search.startswith("patient.reaction.reactionmeddrapt"):
            total = 1000 if "NAUSEA" in search else 500
            return {"meta": {"results": {"total": total}}}, False
        return {"meta": {"results": {"total": 200}}}, False

    monkeypatch.setattr(openfda_client, "_query", fake_query)
    monkeypatch.setattr(openfda_client, "cache_stats", lambda: {"entries": 0})

    data = openfda_client.fetch_faers("Clopidogrel")

    assert data["ok"] is True
    assert data["total_reports"] == 200
    assert data["serious"]["serious"] == 120
    assert data["serious"]["serious_pct"] == 60.0
    assert [event["term"] for event in data["top_events"]] == ["NAUSEA", "BLEEDING"]
    assert data["top_events"][0]["prr"] == 5.0
    assert data["top_events"][1]["prr"] == 5.0
    assert data["top_prr"] == 5.0
    assert data["risk_tier"] == "high"


def test_fetch_faers_handles_empty_database(monkeypatch):
    monkeypatch.setattr(openfda_client, "_query", lambda params: ({"results": [], "meta": {"results": {"total": 0}}}, False))
    monkeypatch.setattr(openfda_client, "cache_stats", lambda: {"entries": 0})

    data = openfda_client.fetch_faers("NotADrug")

    assert data["ok"] is True
    assert data["total_reports"] == 0
    assert data["top_events"] == []
    assert data["risk_tier"] == "unknown"


def test_safety_presets_route():
    response = client.get("/api/safety/presets")
    assert response.status_code == 200, response.text
    data = response.json()
    assert len(data["presets"]) == 4
    assert data["enzymes"] == list(pgx_knowledge.ENZYMES)
    assert any(item["name"] == "Clopidogrel" for item in data["formulary"])


def test_safety_openfda_route(monkeypatch):
    payload = {
        "ok": True,
        "drug": "Clopidogrel",
        "total_reports": 10,
        "top_events": [{"term": "BLEEDING", "count": 3, "pct": 30.0, "prr": 2.5}],
    }
    monkeypatch.setattr("api.main.openfda_client.fetch_faers", lambda drug: payload)
    response = client.get("/api/safety/openfda/Clopidogrel")
    assert response.status_code == 200
    assert response.json()["top_events"][0]["term"] == "BLEEDING"


def test_safety_interactions_flags_clopidogrel_omeprazole():
    response = client.post(
        "/api/safety/interactions",
        json={"drugs": ["Clopidogrel", "Omeprazole"], "include_llm": False},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["summary"]["high_conflicts"] >= 1
    conflict = next(
        item
        for item in data["conflicts"]
        if item["enzyme"] == "CYP2C19" and item["victim"] == "Clopidogrel"
    )
    assert conflict["perpetrator"] == "Omeprazole"
    assert conflict["severity"] == "high"
    alert = next(item for item in data["pgx_alerts"] if item["drug"] == "Clopidogrel")
    assert alert["gene"] == "CYP2C19"
    assert alert["cpic_level"] == "A"


def test_safety_interactions_requires_two_distinct_drugs():
    response = client.post("/api/safety/interactions", json={"drugs": ["Clopidogrel"]})
    assert response.status_code == 422
    response = client.post("/api/safety/interactions", json={"drugs": ["Clopidogrel", "clopidogrel"]})
    assert response.status_code == 422


def test_safety_interactions_unknown_drug_is_graceful():
    response = client.post(
        "/api/safety/interactions",
        json={"drugs": ["Clopidogrel", "MadeUpDrug"], "include_llm": False},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    unknown = next(row for row in data["matrix"] if row["known"] is False)
    assert unknown["known"] is False
    assert all(cell["severity"] == "none" for cell in unknown["cells"])


def test_safety_interactions_llm(monkeypatch):
    monkeypatch.setattr("api.main.llm_router.ask_free_llm", lambda *args, **kwargs: _llm("Mock CYP2C19 review."))
    response = client.post(
        "/api/safety/interactions",
        json={"drugs": ["Clopidogrel", "Omeprazole"], "include_llm": True},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["llm"]["ok"] is True
    assert data["llm"]["provider_label"] == "NVIDIA NIM"
    assert data["llm"]["text"].startswith("Mock")


def test_pgx_matrix_has_six_enzymes():
    rows = pgx_knowledge.build_matrix(["Clopidogrel", "Omeprazole"])
    assert len(rows) == 2
    assert len(rows[0]["cells"]) == 6
    cyp2c19 = next(cell for cell in rows[0]["cells"] if cell["enzyme"] == "CYP2C19")
    assert cyp2c19["severity"] == "high"
