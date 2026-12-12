"""Prompt-4 checks: context-aware multi-turn BioAgent, tools, actions, no boilerplate."""

from __future__ import annotations

from fastapi.testclient import TestClient

from api.main import app
from core import bio_agent
from core.llm_router import LLMResponse

client = TestClient(app)

SMILES = "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1"
CONTEXT = {
    "route": "/studio/hit-to-lead",
    "active_smiles": SMILES,
    "active_metrics": {"qed": 0.52, "sa_score": 2.6, "pains": 0, "herg_risk": 0.61},
    "active_target": "EGFR_T790M",
    "active_name": "Gefitinib",
    "active_drugs": ["clopidogrel", "omeprazole"],
}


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
        "total_reports": 9047,
        "serious": {"serious": 8500, "non_serious": 547, "serious_pct": 94.0},
        "top_events": [
            {"term": "DRUG RESISTANCE", "count": 1253, "pct": 13.8, "prr": 97.6, "signal": True}
        ],
        "top_prr": 97.6,
        "top_prr_event": "DRUG RESISTANCE",
        "risk_tier": "high",
        "retrieved_at": "test",
        "cached": True,
    }


def test_context_resolves_this_molecule_to_active_smiles(monkeypatch):
    monkeypatch.setattr(bio_agent, "ask_free_llm", _fail_llm)
    result = bio_agent.chat(
        "What molecule am I looking at and how is its SA score?",
        context=CONTEXT,
    )
    assert [step["tool"] for step in result["steps"]] == ["score_molecule"]
    assert result["steps"][0]["args"]["smiles"] == SMILES
    assert SMILES in result["answer"]
    assert result["actions"][0]["route"] == "/studio/hit-to-lead"
    assert result["context"]["active_name"] == "Gefitinib"


def test_multiturn_messages_use_previous_turn_for_pronoun(monkeypatch):
    monkeypatch.setattr(bio_agent, "ask_free_llm", _fail_llm)
    monkeypatch.setattr(bio_agent, "fetch_faers", _faers_stub)
    thread = [
        {"role": "user", "content": "What molecule am I looking at and how is its SA score?"},
        {"role": "assistant", "content": "Gefitinib."},
        {"role": "user", "content": "Check its OpenFDA events."},
    ]
    result = bio_agent.chat(messages=thread, context=CONTEXT)
    assert result["message"] == "Check its OpenFDA events."
    assert [step["tool"] for step in result["steps"]] == ["query_openfda"]
    assert result["steps"][0]["args"]["drug"].lower() == "gefitinib"
    assert "9,047" in result["answer"]
    labels = [action["label"] for action in result["actions"]]
    assert any("Hit-to-Lead" in label for label in labels)


def test_ddi_tool_reads_active_drugs():
    result = bio_agent.chat("Do these drugs have any CYP450 interactions?", context=CONTEXT)
    tools = [step["tool"] for step in result["steps"]]
    assert "check_ddi_pgx" in tools
    ddi = next(step for step in result["steps"] if step["tool"] == "check_ddi_pgx")
    assert ddi["ok"] is True
    assert "CYP450" in ddi["summary"]
    assert ddi["citation_ids"]


def test_canonical_tool_aliases_normalize():
    call = bio_agent._normalize_call({"tool": "inspect_smiles", "args": {"smiles": "CCO"}})
    assert call == {"tool": "score_molecule", "args": {"smiles": "CCO"}}
    call = bio_agent._normalize_call({"tool": "get_mutation_preset", "args": {"target": "Mpro"}})
    assert call == {"tool": "compare_mutation_preset", "args": {"target": "Mpro"}}
    call = bio_agent._normalize_call(
        {"tool": "check_ddi_pgx", "args": {"drugs": ["clopidogrel", "omeprazole"]}}
    )
    assert call["tool"] == "check_ddi_pgx"
    assert call["args"]["drugs"] == ["clopidogrel", "omeprazole"]


def test_boilerplate_sections_are_stripped():
    raw = (
        "**Gefitinib** is an EGFR inhibitor with SA score 2.34 [C1].\n\n"
        "**Limitations**\n* Research demo only, not medical advice.\n\n"
        "**Identity**\n* I am a copilot."
    )
    cleaned = bio_agent._strip_boilerplate(raw)
    assert "Limitations" not in cleaned
    assert "Identity" not in cleaned
    assert "SA score 2.34" in cleaned


def test_api_accepts_messages_only_and_returns_actions(monkeypatch):
    monkeypatch.setattr(bio_agent, "ask_free_llm", _fail_llm)
    response = client.post(
        "/api/agent/chat",
        json={
            "messages": [
                {"role": "user", "content": "What molecule am I looking at and how is its SA score?"}
            ],
            "context": CONTEXT,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["steps"][0]["tool"] == "score_molecule"
    assert data["actions"][0]["kind"] == "smiles"
    assert data["context"]["active_target"] == "EGFR_T790M"


def test_api_rejects_empty_turn_bundle():
    assert client.post("/api/agent/chat", json={"messages": []}).status_code == 422
    assert client.post("/api/agent/chat", json={"message": ""}).status_code == 422



def test_conversational_turn_uses_defined_chat_system(monkeypatch):
    seen = {}

    def fake_llm(prompt, **kwargs):
        seen.update(kwargs)
        return LLMResponse(
            text="You're talking to **BioForge BioAgent**, an AI research copilot.",
            provider="nvidia",
            provider_label="NVIDIA NIM",
            model="test-model",
            latency_ms=1,
            ok=True,
        )

    monkeypatch.setattr(bio_agent, "ask_free_llm", fake_llm)
    response = client.post("/api/agent/chat", json={"message": "who am i talking to ?"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["steps"] == []
    assert seen["system"] is bio_agent.CHAT_SYSTEM
    assert "BioForge BioAgent" in data["answer"]


def test_identity_answer_works_when_model_is_offline(monkeypatch):
    monkeypatch.setattr(bio_agent, "ask_free_llm", _fail_llm)
    result = bio_agent.chat("who am i talking to ?")
    assert result["ok"] is True
    assert result["steps"] == []
    assert "BioForge BioAgent" in result["answer"]
    assert "AI" in result["answer"]
    assert "not a human" in result["answer"]
