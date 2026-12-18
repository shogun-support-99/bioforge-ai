"""Offline checks for the bounded BioAgent copilot."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from api.main import app
from core import bio_agent
from core.llm_router import LLMResponse

client = TestClient(app)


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


def _faers_stub(drug: str) -> dict:
    return {
        "ok": True,
        "drug": drug,
        "total_reports": 220208,
        "serious": {"serious": 180000, "non_serious": 40000, "serious_pct": 81.9},
        "top_events": [
            {"term": "Haemorrhage", "count": 4200, "pct": 1.9, "prr": 3.4, "signal": True},
            {"term": "Nausea", "count": 3000, "pct": 1.4, "prr": 1.2, "signal": False},
        ],
        "top_prr": 3.4,
        "top_prr_event": "Haemorrhage",
        "risk_tier": "high",
        "retrieved_at": "test",
        "cached": True,
    }


def test_heuristic_planner_selects_relevant_tools():
    calls = bio_agent._heuristic_calls(
        "Score aspirin (CC(=O)Oc1ccccc1C(=O)O) and flag PAINS/Brenk alerts"
    )
    assert [call["tool"] for call in calls] == ["score_molecule"]
    assert calls[0]["args"]["smiles"] == "CC(=O)Oc1ccccc1C(=O)O"

    calls = bio_agent._heuristic_calls("Compare BRAF WT vs V600E contacts for vemurafenib")
    assert [call["tool"] for call in calls] == ["compare_mutation_preset"]
    assert calls[0]["args"]["target"] == "braf"

    calls = bio_agent._heuristic_calls("Find PubMed evidence on BRAF V600E resistance")
    assert [call["tool"] for call in calls] == ["compare_mutation_preset", "search_pubmed"]

    calls = bio_agent._heuristic_calls("Look up EGFR in ChEMBL and summarize the IC50 landscape")
    assert [call["tool"] for call in calls] == ["lookup_chembl"]


def test_chat_falls_back_without_llm_and_cites_contacts(monkeypatch):
    monkeypatch.setattr(bio_agent, "ask_free_llm", _fail_llm)
    result = bio_agent.chat(
        "Compare BRAF WT vs V600E contacts",
        route="/studio/mutation-docking",
    )
    assert result["ok"] is True
    assert result["planner"] == "heuristic"
    assert len(result["steps"]) == 1
    step = result["steps"][0]
    assert step["tool"] == "compare_mutation_preset"
    assert step["ok"] is True
    assert step["citation_ids"] == ["C1", "C2"]
    assert [row["label"] for row in result["citations"]] == ["RCSB 4MNE", "RCSB 3OG7"]
    assert "11 contacts" in result["answer"]
    assert "16 contacts" in result["answer"]
    assert "Limitations" in result["answer"]
    assert len(result["suggestions"]) == 3


def test_chat_scores_smiles_offline(monkeypatch):
    monkeypatch.setattr(bio_agent, "ask_free_llm", _fail_llm)
    result = bio_agent.chat(
        "Score aspirin (CC(=O)Oc1ccccc1C(=O)O) and flag PAINS/Brenk alerts",
        route="/studio/hit-to-lead",
    )
    assert len(result["steps"]) == 1
    assert result["steps"][0]["tool"] == "score_molecule"
    assert "180.16" in result["answer"]
    assert "C9H8O4" in result["answer"]
    assert "CC(=O)Oc1ccccc1C(=O)O" in result["answer"]
    assert result["citations"][0]["label"].startswith("RDKit")


def test_llm_done_falls_back_to_heuristic_when_no_tool_ran(monkeypatch):
    monkeypatch.setattr(bio_agent, "ask_free_llm", _fail_llm)
    monkeypatch.setattr(
        bio_agent,
        "_llm_plan",
        lambda *args, **kwargs: {"calls": [], "done": True},
    )
    result = bio_agent.chat("Compare BRAF WT vs V600E contacts")
    assert len(result["steps"]) == 1
    assert result["steps"][0]["tool"] == "compare_mutation_preset"


def test_tool_loop_never_exceeds_four_steps(monkeypatch):
    monkeypatch.setattr(bio_agent, "ask_free_llm", _fail_llm)
    monkeypatch.setattr(
        bio_agent,
        "chembl_target_context",
        lambda target: {"ok": False, "target": target, "error": "stub"},
    )
    calls = [
        {"tool": "lookup_chembl", "args": {"target": "T" + str(index)}}
        for index in range(1, 7)
    ]
    monkeypatch.setattr(
        bio_agent,
        "_llm_plan",
        lambda *args, **kwargs: {"calls": calls, "done": False},
    )
    result = bio_agent.chat("Route every target you can")
    assert len(result["steps"]) == 4
    assert result["max_steps"] == 4


def test_agent_chat_api_returns_trace_and_citations(monkeypatch):
    monkeypatch.setattr(bio_agent, "ask_free_llm", _fail_llm)
    monkeypatch.setattr(bio_agent, "fetch_faers", _faers_stub)
    response = client.post(
        "/api/agent/chat",
        json={
            "message": "What FAERS signals exist for clopidogrel?",
            "route": "/studio/drug-safety",
            "history": [{"role": "user", "content": "Hello"}],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["steps"][0]["tool"] == "query_openfda"
    assert data["steps"][0]["citation_ids"] == ["C1"]
    assert data["citations"][0]["label"] == "openFDA FAERS"
    assert "220,208" in data["answer"]
    assert data["suggestions"][0].startswith("What FAERS signals")
    assert data["llm"] is None


def test_agent_chat_api_validates_message():
    assert client.post("/api/agent/chat", json={"message": ""}).status_code == 422
    assert client.post("/api/agent/chat", json={"message": "x" * 900}).status_code == 422


def test_score_tool_rejects_invalid_smiles():
    result = bio_agent._tool_score({"smiles": "not-a-valid-smiles"})
    assert result["ok"] is False
    assert "RDKit rejected" in result["summary"]


def test_call_key_normalizes_targets_but_not_smiles():
    upper = {"tool": "compare_mutation_preset", "args": {"target": "BRAF"}}
    lower = {"tool": "compare_mutation_preset", "args": {"target": "braf"}}
    assert bio_agent._call_key(upper) == bio_agent._call_key(lower)

    aromatic = {"tool": "score_molecule", "args": {"smiles": "cco"}}
    aliphatic = {"tool": "score_molecule", "args": {"smiles": "CCO"}}
    assert bio_agent._call_key(aromatic) != bio_agent._call_key(aliphatic)


def test_planner_case_variant_duplicate_executes_once(monkeypatch):
    monkeypatch.setattr(bio_agent, "ask_free_llm", _fail_llm)
    monkeypatch.setattr(
        bio_agent,
        "_llm_plan",
        lambda *args, **kwargs: {
            "calls": [
                {"tool": "compare_mutation_preset", "args": {"target": "BRAF"}},
                {"tool": "compare_mutation_preset", "args": {"target": "braf"}},
            ],
            "done": False,
        },
    )
    result = bio_agent.chat("Compare BRAF WT vs V600E contacts")
    assert [step["tool"] for step in result["steps"]] == ["compare_mutation_preset"]


def test_synthesis_payload_carries_per_step_citation_ids(monkeypatch):
    prompts = []

    def fake_llm(prompt, **kwargs):
        prompts.append(prompt)
        return LLMResponse(
            text="**Contacts**\n- WT 11 [C1] and V600E 16 [C2]",
            provider="nvidia",
            provider_label="NVIDIA NIM",
            model="test-model",
            latency_ms=1,
            ok=True,
        )

    monkeypatch.setattr(bio_agent, "ask_free_llm", fake_llm)
    result = bio_agent.chat("Compare BRAF WT vs V600E contacts")
    payload = json.loads(prompts[-1])
    assert payload["observations"][0]["tool"] == "compare_mutation_preset"
    assert payload["observations"][0]["citation_ids"] == ["C1", "C2"]
    assert "[C1]" in result["answer"]
    assert result["llm"]["provider"] == "nvidia"


def test_plain_markdown_converts_latex_symbols():
    bs = chr(92)
    assert bio_agent._plain_markdown("11 $" + bs + "rightarrow$ 16") == "11 → 16"
    assert bio_agent._plain_markdown("x " + bs + "approx 3") == "x ≈ 3"
    assert bio_agent._plain_markdown("plain markdown") == "plain markdown"
