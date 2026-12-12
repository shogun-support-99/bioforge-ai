"""Bounded multi-tool BioAgent for the BioForge AI copilot drawer.

A researcher question is routed through at most four read-only tools:
ChEMBL target context, RDKit/ADMET scoring, PubMed, OpenFDA FAERS and the
cached mutation contact presets. The free-LLM fleet plans tool calls and
writes the cited synthesis; a deterministic keyword planner and a local
markdown writer keep the endpoint useful when no model is reachable.
"""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rdkit import rdBase

from core import chem_utils, pgx_knowledge
from core.bio_apis import chembl_target_context, pubmed_search
from core.chem_utils import inspect_molecule, mol_from_smiles
from core.llm_router import ask_free_llm
from core.openfda_client import fetch_faers
from ml import admet_scorer

log = logging.getLogger("bioforge.agent")

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTACT_PRESET_PATH = REPO_ROOT / "data" / "presets" / "contact_presets.json"
DOCK_PRESET_PATH = REPO_ROOT / "data" / "presets" / "mutation_docking_demo.json"

MAX_STEPS = 4
MAX_HISTORY = 6
PLANNER_TIMEOUT_S = 12.0
PLANNER_DEADLINE_S = 10.0
SYNTHESIS_TIMEOUT_S = 30.0
SYNTHESIS_DEADLINE_S = 26.0

TOOL_LABELS = {
    "lookup_chembl": "ChEMBL",
    "score_molecule": "RDKit ADMET",
    "search_pubmed": "PubMed",
    "query_openfda": "OpenFDA FAERS",
    "compare_mutation_preset": "Mutation preset",
    "check_ddi_pgx": "CYP450 / CPIC",
}

# Prompt-4 canonical tool names mapped to their existing handlers.
TOOL_ALIASES = {
    "inspect_smiles": "score_molecule",
    "search_chembl": "lookup_chembl",
    "get_mutation_preset": "compare_mutation_preset",
}

TOOL_HELP = (
    "- inspect_smiles(smiles): RDKit descriptors, QED, SA score, PAINS/Brenk alerts.\n"
    "- search_chembl(target): resolve a protein target and summarize ChEMBL IC50 bioactivity.\n"
    "- search_pubmed(query): up to three PubMed papers with abstracts and PMID links.\n"
    "- query_openfda(drug): FAERS report totals, serious outcomes, top reactions and PRR signals.\n"
    "- check_ddi_pgx(drugs): CYP450 substrate/inhibitor conflicts and CPIC pharmacogenomic alerts.\n"
    "- get_mutation_preset(target): BRAF WT vs V600E, Mpro, or EGFR T790M contacts and docking."
)

PLANNER_SYSTEM = (
    "You are the BioForge BioAgent router. Choose at most four read-only tool calls "
    "that best answer the researcher. Use only the supplied tools. Prefer one to three "
    "calls. A molecule score requires a valid SMILES; never invent a SMILES for a drug "
    "name. Do not call tools for general conceptual or conversational questions that can "
    "be answered from established science; call tools when the user asks about a specific "
    "molecule, target, drug, paper, dataset or live safety signal. Resolve 'this molecule', "
    "'its' and 'these drugs' from the active workspace context. If the request is a "
    "greeting or the completed steps already answer it, choose final. Reply with one JSON "
    "object and no prose: either {\"tool\":\"final\"} or "
    "{\"calls\":[{\"tool\":\"search_chembl\",\"args\":{\"target\":\"EGFR\"}}]}. "
    "Never repeat a call listed in the completed steps."
)

CHAT_SYSTEM = (
    "You are BioForge BioAgent, an AI computational drug-discovery copilot. "
    "Answer conversational and established-science questions directly and concisely in "
    "GitHub-flavored markdown. When asked who you are, clearly say that the user is "
    "talking to BioForge BioAgent, an AI assistant, not a human. Use the active workspace "
    "and recent history when relevant. No tool observations are available in this turn: "
    "never claim to have run a tool and never invent citations, measurements, or results. "
    "If live data is needed, explain which lookup you can run next. Do not add Identity, "
    "Limitations, or Disclaimer headings; mention research-only limits only when relevant."
)

SYNTHESIS_SYSTEM = (
    "You are BioForge BioAgent, a computational drug-discovery copilot. Answer in "
    "GitHub-flavored markdown using ONLY the supplied tool observations. Each observation "
    "lists its own citation_ids; cite every factual claim with the exact [Cn] ids attached "
    "to the observation that supports it. Citation ids are not global, so never reuse an id "
    "from another observation. Never invent citations, numbers, mechanisms or drug names. "
    "Use plain Unicode symbols; never emit LaTeX or math delimiters. Use bold labels and "
    "short bullets plus a final Limitations line. Research demo only, "
    "not medical advice. Keep it under 240 words."
)

SUGGESTIONS: dict[str, list[str]] = {
    "hit-to-lead": [
        "Score aspirin (CC(=O)Oc1ccccc1C(=O)O) and flag PAINS/Brenk alerts",
        "Look up EGFR in ChEMBL and summarize the IC50 landscape",
        "What FAERS signals exist for gefitinib?",
    ],
    "mutation-docking": [
        "Compare BRAF WT vs V600E contacts for vemurafenib",
        "Why is the Mpro Cys145 contact covalent?",
        "Find PubMed evidence on BRAF V600E resistance",
    ],
    "drug-safety": [
        "What FAERS signals exist for clopidogrel?",
        "What FAERS signals exist for warfarin?",
        "Find PubMed evidence on clopidogrel CYP2C19",
    ],
    "disease-triage": [
        "Find PubMed evidence on cardiovascular risk prediction",
        "Look up EGFR in ChEMBL and summarize the IC50 landscape",
        "What FAERS signals exist for metformin?",
    ],
}

DEFAULT_SUGGESTIONS = [
    "Compare BRAF WT vs V600E contacts for vemurafenib",
    "Score aspirin (CC(=O)Oc1ccccc1C(=O)O) and flag PAINS/Brenk alerts",
    "What FAERS signals exist for clopidogrel?",
]

_EXTRA_DRUGS = (
    "aspirin", "imatinib", "vemurafenib", "nirmatrelvir", "remdesivir", "gefitinib",
    "erlotinib", "osimertinib", "ibuprofen", "acetaminophen", "metformin", "insulin",
    "heparin", "apixaban", "rivaroxaban", "dabigatran", "ticagrelor", "prasugrel",
    "rosuvastatin", "ezetimibe", "amlodipine", "lisinopril", "losartan", "metoprolol",
    "furosemide", "spironolactone", "allopurinol", "colchicine", "prednisone",
    "dexamethasone", "hydroxychloroquine", "azithromycin", "doxycycline",
    "amoxicillin", "ceftriaxone", "vancomycin", "gentamicin", "linezolid",
    "sertraline", "fluoxetine", "escitalopram", "bupropion", "quetiapine",
    "olanzapine", "risperidone", "lithium", "levothyroxine", "methotrexate",
    "tamoxifen", "anastrozole", "letrozole", "tacrolimus", "cyclosporine",
    "sirolimus", "mycophenolate", "midazolam", "alprazolam", "diazepam",
    "codeine", "tramadol", "morphine", "oxycodone", "fentanyl", "celecoxib",
    "naproxen", "prednisolone", "hydrocortisone", "testosterone", "estradiol",
)

_TARGET_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("SARS-CoV-2 Mpro", ("mpro", "main protease", "3cl protease", "3clpro")),
    ("EGFR", ("egfr", "erbb1", "her1")),
    ("BRAF", ("braf",)),
    ("KRAS", ("kras",)),
    ("MEK1", ("mek1", "map2k1")),
    ("JAK2", ("jak2",)),
    ("ALK", ("alk",)),
    ("PI3K", ("pi3k",)),
)

_CONTACT_PRESETS: dict[str, Any] | None = None
_DOCK_PRESET: dict[str, Any] | None = None
_KNOWN_DRUGS: tuple[str, ...] | None = None


def _text(value: Any, max_len: int = 200) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", str(value or ""))
    return re.sub(r"\s+", " ", text).strip()[:max_len]


def _source(label: str, url: str | None) -> dict[str, str] | None:
    if not url or not str(url).startswith(("http://", "https://")):
        return None
    return {"label": _text(label, 120), "url": str(url)[:400]}


def _clean_sources(items: list[dict[str, str] | None]) -> list[dict[str, str]]:
    return [item for item in items if item]


def _failure(summary: str, error: Any = None) -> dict[str, Any]:
    return {
        "ok": False,
        "summary": _text(summary, 260),
        "data": {"error": _text(error or summary, 400)},
        "sources": [],
    }


def _contact_presets() -> dict[str, Any]:
    global _CONTACT_PRESETS
    if _CONTACT_PRESETS is None:
        _CONTACT_PRESETS = json.loads(CONTACT_PRESET_PATH.read_text(encoding="utf-8"))
    return _CONTACT_PRESETS


def _dock_preset() -> dict[str, Any]:
    global _DOCK_PRESET
    if _DOCK_PRESET is None:
        _DOCK_PRESET = json.loads(DOCK_PRESET_PATH.read_text(encoding="utf-8"))
    return _DOCK_PRESET


def _known_drugs() -> tuple[str, ...]:
    global _KNOWN_DRUGS
    if _KNOWN_DRUGS is None:
        names = {row["name"].lower() for row in pgx_knowledge.available_drugs()}
        names.update(_EXTRA_DRUGS)
        _KNOWN_DRUGS = tuple(sorted(names, key=len, reverse=True))
    return _KNOWN_DRUGS


def _first_score(dock: dict[str, Any]) -> float | None:
    for value in dock.get("scores") or []:
        try:
            return round(float(value), 3)
        except (TypeError, ValueError):
            continue
    return None


def _contact_preview(preset: dict[str, Any], limit: int = 5) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in (preset.get("contacts") or [])[:limit]:
        rows.append(
            {
                "residue": row.get("label"),
                "type": row.get("type"),
                "distance": row.get("distance"),
                "chain": row.get("chain"),
            }
        )
    return rows


def _tool_chembl(args: dict[str, Any]) -> dict[str, Any]:
    target = _text(args.get("target"), 60) or "EGFR"
    data = chembl_target_context(target)
    if not data.get("ok"):
        return _failure(f"ChEMBL lookup failed for {target}", data.get("error"))
    summary = (
        f"{data.get('pref_name') or target} · {data.get('n_activities') or 0} IC50 values · "
        f"median {data.get('median_ic50_nm')} nM"
    )
    return {
        "ok": True,
        "summary": summary,
        "data": {
            "query": target,
            "target_chembl_id": data.get("target_chembl_id"),
            "pref_name": data.get("pref_name"),
            "organism": data.get("organism"),
            "target_type": data.get("target_type"),
            "n_activities": data.get("n_activities"),
            "median_ic50_nm": data.get("median_ic50_nm"),
            "min_ic50_nm": data.get("min_ic50_nm"),
            "max_ic50_nm": data.get("max_ic50_nm"),
            "median_pchembl": data.get("median_pchembl"),
        },
        "sources": _clean_sources(
            [_source(f"ChEMBL {data.get('target_chembl_id') or target}", data.get("url"))]
        ),
    }


def _tool_score(args: dict[str, Any]) -> dict[str, Any]:
    smiles = _text(args.get("smiles"), 400)
    if not smiles:
        return _failure("score_molecule requires a SMILES string")
    try:
        info = inspect_molecule(smiles)
    except ValueError as exc:
        return _failure(f"RDKit rejected the SMILES: {exc}", exc)
    props = info.get("properties") or {}
    pains = info.get("pains") or []
    brenk = info.get("brenk") or []
    summary = (
        f"{props.get('formula')} · MW {props.get('mw')} · QED {props.get('qed')} · "
        f"SA {info.get('sa_score')} · {len(pains) + len(brenk)} alerts"
    )
    return {
        "ok": True,
        "summary": summary,
        "data": {
            "smiles": info.get("smiles"),
            "formula": props.get("formula"),
            "mw": props.get("mw"),
            "logp": props.get("logp"),
            "tpsa": props.get("tpsa"),
            "hbd": props.get("hbd"),
            "hba": props.get("hba"),
            "rotb": props.get("rotb"),
            "qed": props.get("qed"),
            "fsp3": props.get("fsp3"),
            "lipinski_pass": props.get("lipinski_pass"),
            "lipinski_violations": props.get("lipinski_violations"),
            "sa_score": info.get("sa_score"),
            "pains": pains[:6],
            "brenk": brenk[:6],
            "alert_count": info.get("alert_count"),
        },
        "sources": _clean_sources(
            [_source("RDKit descriptors + PAINS/Brenk + SA_Score", "https://www.rdkit.org/docs/")]
        ),
    }


def _tool_pubmed(args: dict[str, Any]) -> dict[str, Any]:
    query = _text(args.get("query"), 200)
    if not query:
        return _failure("search_pubmed requires a query")
    result = pubmed_search(query, retmax=3)
    if not result.get("ok"):
        return _failure(f"PubMed search failed for {query}", result.get("error"))
    papers = result.get("papers") or []
    compact = []
    sources: list[dict[str, str] | None] = []
    for paper in papers[:3]:
        url = paper.get("url")
        compact.append(
            {
                "pmid": paper.get("pmid"),
                "title": _text(paper.get("title"), 220),
                "journal": _text(paper.get("journal"), 80),
                "year": paper.get("year"),
                "authors": (paper.get("authors") or [])[:4],
                "url": url,
                "abstract": _text(paper.get("abstract"), 420),
            }
        )
        sources.append(_source(f"PubMed {paper.get('pmid')}", url))
    if compact:
        summary = f"{len(compact)} papers · {compact[0]['title'][:90]}"
    else:
        summary = f"No PubMed records for {query}"
    return {
        "ok": True,
        "summary": summary,
        "data": {"query": query, "count": len(compact), "papers": compact},
        "sources": _clean_sources(sources),
    }


def _tool_openfda(args: dict[str, Any]) -> dict[str, Any]:
    drug = _text(args.get("drug"), 80)
    if not drug:
        return _failure("query_openfda requires a drug name")
    data = fetch_faers(drug)
    if not data.get("ok"):
        return _failure(f"OpenFDA request failed for {drug}", data.get("error"))
    events = []
    for event in (data.get("top_events") or [])[:5]:
        events.append(
            {
                "term": event.get("term"),
                "count": event.get("count"),
                "pct": event.get("pct"),
                "prr": event.get("prr"),
                "signal": event.get("signal"),
            }
        )
    serious = data.get("serious") or {}
    summary = (
        f"{data.get('total_reports') or 0:,} reports · "
        f"{serious.get('serious_pct')}% serious · "
        f"top PRR {data.get('top_prr')} ({data.get('top_prr_event') or 'n/a'})"
    )
    return {
        "ok": True,
        "summary": summary,
        "data": {
            "drug": data.get("drug"),
            "total_reports": data.get("total_reports"),
            "serious": serious,
            "risk_tier": data.get("risk_tier"),
            "top_events": events,
            "top_prr": data.get("top_prr"),
            "top_prr_event": data.get("top_prr_event"),
            "retrieved_at": data.get("retrieved_at"),
            "cached": data.get("cached"),
        },
        "sources": _clean_sources(
            [_source("openFDA FAERS", "https://open.fda.gov/apis/drug/event/")]
        ),
    }



_METRIC_LABELS = (
    ("qed", "QED", 2),
    ("sa_score", "SA score", 2),
    ("pains", "PAINS", 0),
    ("herg_risk", "hERG risk", 2),
    ("tox21", "Tox21", 2),
    ("mw", "MW", 1),
)


def _normalize_context(context: Any) -> dict[str, Any]:
    """Sanitize the live active-screen payload sent by the studio drawer."""
    if not isinstance(context, dict):
        return {}
    out: dict[str, Any] = {}
    for key, limit in (
        ("route", 120),
        ("active_smiles", 400),
        ("active_target", 120),
        ("active_name", 80),
        ("active_drug", 80),
    ):
        value = _text(context.get(key), limit)
        if value:
            out[key] = value
    metrics = context.get("active_metrics")
    if isinstance(metrics, dict):
        clean_metrics: dict[str, float] = {}
        for key, value in list(metrics.items())[:12]:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            name = _text(key, 40)
            if name:
                clean_metrics[name] = round(float(value), 4)
        if clean_metrics:
            out["active_metrics"] = clean_metrics
    drugs = context.get("active_drugs")
    if isinstance(drugs, list):
        rows: list[str] = []
        for item in drugs[:6]:
            name = _text(item, 60)
            if name and name.lower() not in {row.lower() for row in rows}:
                rows.append(name)
        if rows:
            out["active_drugs"] = rows
    return out


def _context_brief(context: dict[str, Any]) -> str:
    if not context:
        return "none"
    return json.dumps(context, ensure_ascii=False, sort_keys=True, default=str)


def _tool_ddi(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get("drugs")
    if isinstance(raw, str):
        raw = [part.strip() for part in raw.split(",")]
    names: list[str] = []
    if isinstance(raw, list):
        for item in raw[:6]:
            name = _text(item, 60)
            if name and name.lower() not in {row.lower() for row in names}:
                names.append(name)
    if len(names) < 2:
        return _failure("check_ddi_pgx needs at least two drug names")
    try:
        conflicts = pgx_knowledge.find_conflicts(names)
        alerts = pgx_knowledge.pgx_alerts(names)
        summary_data = pgx_knowledge.summarize(names, conflicts, alerts)
    except Exception as exc:  # noqa: BLE001 - tool isolation
        return _failure("CYP450 / CPIC check failed", exc)
    high = sum(1 for row in conflicts if row.get("severity") == "high")
    summary = (
        f"{len(names)} drugs · {len(conflicts)} CYP450 conflicts ({high} high) · "
        f"{len(alerts)} CPIC alerts · risk {summary_data.get('risk_level')}"
    )
    return {
        "ok": True,
        "summary": summary,
        "data": {
            "drugs": names,
            "risk_level": summary_data.get("risk_level"),
            "conflicts": conflicts[:6],
            "pgx_alerts": alerts[:6],
            "genes": summary_data.get("genes"),
        },
        "sources": _clean_sources(
            [
                _source("CPIC guidelines", "https://cpicpgx.org/guidelines/"),
                _source("ClinPGx / PharmGKB", "https://www.clinpgx.org/"),
            ]
        ),
    }


def _direct_context_answer(message: str, context: dict[str, Any]) -> str:
    if re.search(
        r"\b(?:who\s+am\s+i\s+talking\s+to|who\s+are\s+you|what\s+are\s+you|your\s+name)\b",
        message.lower(),
    ):
        return (
            "You're talking to **BioForge BioAgent**, an AI computational drug-discovery "
            "copilot — not a human. I can inspect molecules, query ChEMBL, PubMed and "
            "OpenFDA, check CYP450/CPIC interactions, and compare mutation contacts."
        )
    smiles = _text(context.get("active_smiles"), 400)
    name = _text(context.get("active_name"), 80)
    target = _text(context.get("active_target"), 120)
    drugs = [str(item) for item in context.get("active_drugs") or []]
    metrics = context.get("active_metrics") or {}
    lines: list[str] = []
    if smiles:
        lines.append(
            "You're looking at **"
            + (name or "the active molecule")
            + "** (`"
            + smiles
            + "`)."
        )
        bits = []
        for key, label, digits in _METRIC_LABELS:
            value = metrics.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                bits.append(label + " " + f"{float(value):.{digits}f}")
        if bits:
            lines.append("Live workspace metrics: " + " · ".join(bits) + ".")
        lines.append(
            "I can score it, pull FAERS events, check CYP450/CPIC interactions, or compare "
            "mutation contacts — just ask."
        )
    elif drugs:
        lines.append("Active polypharmacy set: **" + ", ".join(drugs) + "**.")
        lines.append(
            "I can pull FAERS signals for any of these drugs or run a CYP450 / CPIC "
            "interaction check."
        )
    elif target:
        lines.append(
            "Active target: **"
            + target
            + "**. Ask for its ChEMBL bioactivity, mutation contacts or PubMed evidence."
        )
    else:
        lines.append(
            "Ask about a molecule, target, paper or FAERS signal and I'll pull the live data."
        )
    return "\n\n".join(lines)


def _actions_for(
    steps: list[dict[str, Any]],
    context: dict[str, Any],
) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    smiles = _text(context.get("active_smiles"), 400)
    name = _text(context.get("active_name"), 80)
    for step in steps:
        data = step.get("data") or {}
        if step.get("tool") == "score_molecule" and data.get("smiles"):
            smiles = _text(data.get("smiles"), 400) or smiles
    if smiles:
        label = (name + " in Hit-to-Lead") if name else "this molecule in Hit-to-Lead"
        actions.append(
            {
                "label": "Load " + label,
                "route": "/studio/hit-to-lead",
                "kind": "smiles",
                "smiles": smiles,
                "name": name or "BioAgent ligand",
            }
        )
    drugs = [str(item) for item in context.get("active_drugs") or []][:6]
    if drugs:
        actions.append(
            {
                "label": "Open Drug Safety · " + " + ".join(drugs[:3]),
                "route": "/studio/drug-safety",
                "kind": "drugs",
                "drugs": drugs,
            }
        )
    target = _text(context.get("active_target"), 120)
    if target:
        actions.append(
            {
                "label": "Open Mutation 3D · " + target,
                "route": "/studio/mutation-docking",
                "kind": "target",
                "target": _mutation_target(target),
            }
        )
    unique: list[dict[str, Any]] = []
    seen: set[str] = set()
    for action in actions:
        key = (
            action["route"]
            + "|"
            + str(action.get("smiles") or action.get("target") or action.get("drugs"))
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(action)
    return unique[:3]


def _mutation_target(raw: str) -> str:
    text = _text(raw, 120).lower()
    if any(key in text for key in ("mpro", "nirmatrelvir", "7vh8", "cys145")):
        return "mpro"
    if any(key in text for key in ("egfr", "t790m", "gefitinib", "2ity", "3ug2")):
        return "egfr"
    return "braf"


def _tool_mutation(args: dict[str, Any]) -> dict[str, Any]:
    target = _mutation_target(str(args.get("target") or ""))
    if target == "egfr":
        demo = _dock_preset()
        wt = demo.get("wt") or {}
        mutant = demo.get("mutant") or {}
        delta = demo.get("delta") or {}
        wt_score = _first_score(wt.get("dock") or {})
        mut_score = _first_score(mutant.get("dock") or {})
        summary = (
            f"EGFR {demo.get('mutation') or 'T790M'} · Vina {wt_score} -> {mut_score} kcal/mol "
            f"({delta.get('direction') or 'shifted'}) · gatekeeper "
            f"{wt.get('gatekeeper_contact_a')} -> {mutant.get('gatekeeper_contact_a')} A"
        )
        return {
            "ok": True,
            "summary": summary,
            "data": {
                "target": "EGFR",
                "mutation": demo.get("mutation") or "T790M",
                "ligand": demo.get("ligand_name"),
                "wt": {
                    "pdb_id": wt.get("pdb_id"),
                    "residue_790": wt.get("residue_790"),
                    "vina_kcal_mol": wt_score,
                    "gatekeeper_contact_a": wt.get("gatekeeper_contact_a"),
                },
                "mutant": {
                    "pdb_id": mutant.get("pdb_id"),
                    "residue_790": mutant.get("residue_790"),
                    "vina_kcal_mol": mut_score,
                    "gatekeeper_contact_a": mutant.get("gatekeeper_contact_a"),
                },
                "delta": delta,
                "notes": _text(demo.get("notes"), 260),
            },
            "sources": _clean_sources(
                [
                    _source("RCSB 2ITY", "https://www.rcsb.org/structure/2ITY"),
                    _source("RCSB 3UG2", "https://www.rcsb.org/structure/3UG2"),
                ]
            ),
        }

    presets = _contact_presets().get("presets") or {}
    if target == "mpro":
        preset = presets.get("mpro") or {}
        summary_data = preset.get("summary") or {}
        covalent = [
            row for row in (preset.get("contacts") or []) if row.get("type") == "covalent"
        ]
        summary = (
            f"Mpro 7VH8 · {summary_data.get('total')} contacts · "
            f"{summary_data.get('hbond')} H-bonds · {summary_data.get('covalent')} covalent · "
            f"top {summary_data.get('top_contact')}"
        )
        return {
            "ok": True,
            "summary": summary,
            "data": {
                "target": "SARS-CoV-2 Mpro",
                "pdb_id": preset.get("pdb_id"),
                "ligand": preset.get("ligand"),
                "summary": summary_data,
                "top_contacts": _contact_preview(preset, 5),
                "covalent_contacts": [
                    {
                        "residue": row.get("label"),
                        "protein_atom": row.get("protein_atom"),
                        "ligand_atom": row.get("ligand_atom"),
                        "distance": row.get("distance"),
                    }
                    for row in covalent
                ],
            },
            "sources": _clean_sources(
                [_source("RCSB 7VH8", "https://www.rcsb.org/structure/7VH8")]
            ),
        }

    wt = presets.get("braf_wt") or {}
    mutant = presets.get("braf_v600e") or {}
    wt_summary = wt.get("summary") or {}
    mut_summary = mutant.get("summary") or {}
    wt_rows = {row.get("label"): row for row in (wt.get("contacts") or [])}
    mut_rows = {row.get("label"): row for row in (mutant.get("contacts") or [])}
    shared = sorted(set(wt_rows) & set(mut_rows))
    gained = sorted(set(mut_rows) - set(wt_rows))
    lost = sorted(set(wt_rows) - set(mut_rows))
    summary = (
        f"BRAF V600E vs WT · {wt_summary.get('total')} -> {mut_summary.get('total')} contacts · "
        f"gained {', '.join(gained[:3]) or 'none'} · lost {', '.join(lost[:3]) or 'none'}"
    )
    return {
        "ok": True,
        "summary": summary,
        "data": {
            "target": "BRAF",
            "wt": {
                "pdb_id": wt.get("pdb_id"),
                "ligand": wt.get("ligand"),
                "method": wt.get("method"),
                "summary": wt_summary,
                "top_contacts": _contact_preview(wt, 4),
            },
            "mutant": {
                "pdb_id": mutant.get("pdb_id"),
                "ligand": mutant.get("ligand"),
                "method": mutant.get("method"),
                "summary": mut_summary,
                "top_contacts": _contact_preview(mutant, 4),
            },
            "shared_residues": shared,
            "gained_residues": gained,
            "lost_residues": lost,
            "contact_delta": (mut_summary.get("total") or 0) - (wt_summary.get("total") or 0),
        },
        "sources": _clean_sources(
            [
                _source("RCSB 4MNE", "https://www.rcsb.org/structure/4MNE"),
                _source("RCSB 3OG7", "https://www.rcsb.org/structure/3OG7"),
            ]
        ),
    }


TOOL_FUNCTIONS = {
    "lookup_chembl": _tool_chembl,
    "score_molecule": _tool_score,
    "search_pubmed": _tool_pubmed,
    "query_openfda": _tool_openfda,
    "compare_mutation_preset": _tool_mutation,
    "check_ddi_pgx": _tool_ddi,
}


def _extract_smiles(message: str) -> str | None:
    def parse(candidate: str):
        if not candidate:
            return None
        with rdBase.BlockLogs():
            return mol_from_smiles(candidate)

    explicit = re.search(r"smiles\s*[:=]\s*(\S+)", message, flags=re.IGNORECASE)
    if explicit:
        candidate = explicit.group(1).strip('\'".,;')
        if parse(candidate) is not None:
            return candidate

    for raw in re.findall(r"[^\s,;]+", message):
        base = raw.strip('\'".,;:')
        if len(base) < 6 or len(base) > 180:
            continue
        if not re.search(r"[A-Za-z]", base) or not re.search(r"[0-9@+\-\[\]\(\)=#]", base):
            continue
        candidates = [base]
        trimmed = base
        for _ in range(4):
            trimmed = trimmed.strip("()").strip('\'".,;:')
            if trimmed and trimmed not in candidates:
                candidates.append(trimmed)
        for candidate in candidates:
            if len(candidate) < 6:
                continue
            mol = parse(candidate)
            if mol is None:
                continue
            if mol.GetNumHeavyAtoms() >= 8 and mol.GetRingInfo().NumRings() >= 1:
                return candidate
    return None


def _extract_drug(message: str) -> str | None:
    text = message.lower()
    for name in _known_drugs():
        if re.search(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])", text):
            return name
    return None


def _extract_target(message: str) -> str | None:
    text = message.lower()
    for label, patterns in _TARGET_PATTERNS:
        for pattern in patterns:
            if re.search(r"(?<![a-z0-9])" + re.escape(pattern) + r"(?![a-z0-9])", text):
                return label
    return None


def _pubmed_query(message: str) -> str:
    query = re.sub(r"https?://\S+", " ", message)
    query = re.sub(
        r"\b(what|which|how|does|do|is|are|the|a|an|of|for|with|and|or|to|in|on|tell|me|"
        r"about|show|explain|please|can|you|give|find|any|papers?|pubmed|literature|"
        r"evidence|research|studies|study)\b",
        " ",
        query,
        flags=re.IGNORECASE,
    )
    query = re.sub(r"\s+", " ", query).strip(" ?.,;:")
    return query[:180] or message[:180]


def _heuristic_calls(
    message: str,
    context: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    text = message.lower()
    ctx = context or {}
    calls: list[dict[str, Any]] = []

    mutation_terms = (
        "mutation", "mutant", "v600e", "braf", "mpro", "t790m", "contact", "contacts",
        "resistance", "warhead", "covalent", "7vh8", "3og7", "4mne", "2ity", "3ug2",
    )
    mutation_intent = any(term in text for term in mutation_terms)
    if mutation_intent:
        calls.append({"tool": "compare_mutation_preset", "args": {"target": _mutation_target(text)}})

    property_terms = (
        "sa score", "sa_score", "qed", "pains", "brenk", "admet", "property",
        "properties", "herg", "tox21", "logp", "molecular weight", "descriptor",
        "descriptors", "score",
    )
    smiles = _extract_smiles(message)
    active_smiles = _text(ctx.get("active_smiles"), 400)
    if smiles:
        calls.append({"tool": "score_molecule", "args": {"smiles": smiles}})
    elif active_smiles and any(term in text for term in property_terms):
        calls.append({"tool": "score_molecule", "args": {"smiles": active_smiles}})

    safety_terms = (
        "faers", "openfda", "adverse", "safety", "signal", "signals", "reaction",
        "reactions", "serious", "report", "reports", "pharmacovigilance",
        "side effect", "side effects",
    )
    safety_intent = any(term in text for term in safety_terms)
    referential = any(
        term in text
        for term in (
            "this molecule", "this compound", "this analog", "the molecule", "its ",
            "it ", "active molecule", "current molecule", "this one", "these drugs",
            "this drug", "the drug", "this target",
        )
    )
    drug = _extract_drug(message)
    ctx_drugs = [
        _text(item, 60) for item in (ctx.get("active_drugs") or []) if _text(item, 60)
    ]
    ctx_drug = _text(ctx.get("active_drug"), 80) or _text(ctx.get("active_name"), 80)
    if drug and safety_intent:
        calls.append({"tool": "query_openfda", "args": {"drug": drug}})
    elif safety_intent and referential:
        if ctx_drug:
            calls.append({"tool": "query_openfda", "args": {"drug": ctx_drug}})
        elif len(ctx_drugs) == 1:
            calls.append({"tool": "query_openfda", "args": {"drug": ctx_drugs[0]}})

    ddi_terms = (
        "interaction", "interactions", "ddi", "cyp450", "cyp", "pgx",
        "pharmacogenomic", "pharmacogenomics", "cpic", "contraindication",
        "contraindications",
    )
    if any(term in text for term in ddi_terms):
        pool = list(dict.fromkeys(ctx_drugs))
        lowered = [row.lower() for row in pool]
        for name in _known_drugs():
            if name in lowered:
                continue
            if re.search(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])", text):
                pool.append(name)
        if len(pool) >= 2:
            calls.append({"tool": "check_ddi_pgx", "args": {"drugs": pool[:6]}})

    target = _extract_target(message)
    chembl_terms = ("chembl", "ic50", "bioactivity", "assay", "look up", "lookup")
    if target and (not mutation_intent or any(term in text for term in chembl_terms)):
        calls.append({"tool": "lookup_chembl", "args": {"target": target}})

    if any(
        term in text
        for term in (
            "paper", "papers", "pubmed", "literature", "study", "studies", "evidence",
            "mechanism", "clinical", "trial", "published",
        )
    ):
        calls.append({"tool": "search_pubmed", "args": {"query": _pubmed_query(message)}})

    unique: list[dict[str, Any]] = []
    seen: set[str] = set()
    for call in calls:
        key = _call_key(call)
        if key in seen:
            continue
        seen.add(key)
        unique.append(call)
    return unique[:MAX_STEPS]

def _call_key(call: dict[str, Any]) -> str:
    """Case-insensitive identity for duplicate-planner protection.

    Tool arguments that name targets, drugs or search phrases are matched
    case-insensitively by their backends, so "BRAF" and "braf" must collapse to
    one call. SMILES are deliberately left byte-exact: case changes chemistry.
    """
    args = dict(call.get("args") or {})
    for field in ("target", "drug", "query"):
        value = args.get(field)
        if isinstance(value, str):
            args[field] = value.strip().lower()
    return call["tool"] + ":" + json.dumps(args, sort_keys=True)


def _parse_json_object(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    clean = text.strip()
    fence = chr(96) * 3
    if clean.startswith(fence):
        clean = clean[len(fence):]
        if clean.endswith(fence):
            clean = clean[: -len(fence)]
        clean = clean.lstrip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ \n\r\t")
    decoder = json.JSONDecoder()
    for index, char in enumerate(clean):
        if char != "{":
            continue
        try:
            value, _ = decoder.raw_decode(clean[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _normalize_call(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    tool = str(value.get("tool") or "").strip().lower().replace("-", "_")
    tool = TOOL_ALIASES.get(tool, tool)
    if tool not in TOOL_FUNCTIONS:
        return None
    args = value.get("args")
    if not isinstance(args, dict):
        args = {}
    clean_args: dict[str, Any] = {}
    for key in ("target", "drug", "query", "smiles"):
        if key in args:
            clean_args[key] = _text(args.get(key), 400)
    raw_drugs = args.get("drugs")
    if isinstance(raw_drugs, list):
        drugs: list[str] = []
        for item in raw_drugs[:6]:
            name = _text(item, 60)
            if name and name.lower() not in {row.lower() for row in drugs}:
                drugs.append(name)
        if drugs:
            clean_args["drugs"] = drugs
    return {"tool": tool, "args": clean_args}

def _normalize_plan(obj: dict[str, Any]) -> dict[str, Any] | None:
    raw = obj.get("calls")
    if not isinstance(raw, list):
        raw = obj.get("plan")
    calls: list[dict[str, Any]] = []
    if isinstance(raw, list):
        for item in raw[:MAX_STEPS]:
            call = _normalize_call(item)
            if call:
                calls.append(call)
        if calls:
            return {"calls": calls, "done": False}
    if str(obj.get("tool") or "").strip().lower() == "final":
        return {"calls": [], "done": True}
    call = _normalize_call(obj)
    if call:
        return {"calls": [call], "done": False}
    return None


def _planner_prompt(
    message: str,
    history: list[dict[str, Any]],
    route: str | None,
    steps: list[dict[str, Any]],
    context: dict[str, Any] | None = None,
) -> str:
    parts = ["Studio route: " + (route or "unknown")]
    if context:
        parts.append("Active workspace context (JSON): " + _context_brief(context))
    if history:
        parts.append("Recent conversation:")
        for item in history[-MAX_HISTORY:]:
            role = _text(item.get("role"), 12) or "user"
            parts.append(role + ": " + _text(item.get("content"), 500))
    parts.append("User question: " + _text(message, 800))
    if steps:
        parts.append("Completed tool steps (do not repeat):")
        for step in steps:
            parts.append(
                "- "
                + step["tool"]
                + "("
                + json.dumps(step.get("args") or {}, ensure_ascii=False)
                + ") -> "
                + step["summary"]
            )
    else:
        parts.append("Completed tool steps: none")
    parts.append(
        "Resolve pronouns such as 'this molecule', 'its SA score' or 'these drugs' from the "
        "active workspace context."
    )
    parts.append("Available tools:\n" + TOOL_HELP)
    parts.append("Return the JSON object now.")
    return "\n".join(parts)

def _llm_plan(
    message: str,
    history: list[dict[str, Any]],
    route: str | None,
    steps: list[dict[str, Any]],
    context: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    try:
        response = ask_free_llm(
            _planner_prompt(message, history, route, steps, context),
            system=PLANNER_SYSTEM,
            max_tokens=320,
            temperature=0.0,
            timeout=PLANNER_TIMEOUT_S,
            deadline_s=PLANNER_DEADLINE_S,
        )
    except Exception as exc:  # noqa: BLE001 - planner fallback is the point
        log.warning("agent planner failed: %s", exc)
        return None
    if not response.ok:
        return None
    return _normalize_plan(_parse_json_object(response.text) or {})

def _execute(call: dict[str, Any], index: int) -> dict[str, Any]:
    tool = call["tool"]
    args = call.get("args") or {}
    started = time.perf_counter()
    try:
        result = TOOL_FUNCTIONS[tool](args)
    except Exception as exc:  # noqa: BLE001 - one tool must not kill the loop
        log.warning("agent tool %s failed: %s", tool, exc)
        result = _failure(f"{TOOL_LABELS[tool]} failed: {type(exc).__name__}", exc)
    latency_ms = int(round((time.perf_counter() - started) * 1000))
    return {
        "index": index,
        "tool": tool,
        "label": TOOL_LABELS[tool],
        "args": args,
        "ok": bool(result.get("ok")),
        "latency_ms": latency_ms,
        "summary": result.get("summary") or "",
        "data": result.get("data") or {},
        "sources": result.get("sources") or [],
    }


def _citations(steps: list[dict[str, Any]]) -> list[dict[str, str]]:
    seen: set[str] = set()
    rows: list[dict[str, str]] = []
    for step in steps:
        for source in step.get("sources") or []:
            url = source.get("url")
            if not url or url in seen:
                continue
            seen.add(url)
            rows.append(
                {
                    "id": "C" + str(len(rows) + 1),
                    "label": source.get("label") or "Source",
                    "url": url,
                }
            )
    return rows


def _step_tags(step: dict[str, Any], citations: list[dict[str, str]]) -> str:
    urls = {source.get("url") for source in step.get("sources") or []}
    return " ".join("[" + row["id"] + "]" for row in citations if row["url"] in urls)


def _fallback_bullets(step: dict[str, Any], citations: list[dict[str, str]]) -> list[str]:
    data = step.get("data") or {}
    tool = step["tool"]
    if tool == "score_molecule":
        alerts = [
            item.get("name")
            for item in (data.get("pains") or []) + (data.get("brenk") or [])
            if item.get("name")
        ]
        return [
            "- SMILES **" + str(data.get("smiles")) + "**.",
            "- Formula **"
            + str(data.get("formula"))
            + "**, MW **"
            + str(data.get("mw"))
            + "**, cLogP **"
            + str(data.get("logp"))
            + "**, TPSA **"
            + str(data.get("tpsa"))
            + "** A2, QED **"
            + str(data.get("qed"))
            + "**.",
            "- SA score **"
            + str(data.get("sa_score"))
            + "**; PAINS **"
            + str(len(data.get("pains") or []))
            + "**, Brenk **"
            + str(len(data.get("brenk") or []))
            + "** alerts.",
            "- Alerts: " + (", ".join(alerts[:5]) if alerts else "none detected") + ".",
        ]
    if tool == "query_openfda":
        events = data.get("top_events") or []
        serious = data.get("serious") or {}
        total = data.get("total_reports") or 0
        try:
            total_text = format(int(total), ",")
        except (TypeError, ValueError):
            total_text = str(total)
        out = [
            "- **"
            + total_text
            + "** FAERS reports; **"
            + str(serious.get("serious_pct"))
            + "%** serious; risk tier **"
            + str(data.get("risk_tier"))
            + "**.",
        ]
        for event in events[:3]:
            signal = " (PRR signal >= 2)" if event.get("signal") else ""
            out.append(
                "- "
                + str(event.get("term"))
                + ": "
                + str(event.get("count"))
                + " reports, PRR "
                + str(event.get("prr"))
                + signal
                + "."
            )
        return out
    if tool == "search_pubmed":
        out = []
        for paper in (data.get("papers") or [])[:3]:
            out.append(
                "- ["
                + str(paper.get("title"))
                + "]("
                + str(paper.get("url"))
                + ") — "
                + str(paper.get("journal"))
                + " "
                + str(paper.get("year"))
                + "."
            )
        return out or ["- No records returned."]
    if tool == "lookup_chembl":
        return [
            "- Target **"
            + str(data.get("pref_name") or data.get("query"))
            + "** ("
            + str(data.get("target_chembl_id"))
            + "), "
            + str(data.get("organism"))
            + ".",
            "- **"
            + str(data.get("n_activities"))
            + "** IC50 values; median **"
            + str(data.get("median_ic50_nm"))
            + " nM** (range "
            + str(data.get("min_ic50_nm"))
            + "–"
            + str(data.get("max_ic50_nm"))
            + " nM).",
        ]
    if tool == "compare_mutation_preset":
        if data.get("target") == "EGFR":
            wt = data.get("wt") or {}
            mutant = data.get("mutant") or {}
            delta = data.get("delta") or {}
            return [
                "- WT **"
                + str(wt.get("pdb_id"))
                + "** ("
                + str(wt.get("residue_790"))
                + ") Vina **"
                + str(wt.get("vina_kcal_mol"))
                + " kcal/mol**; T790M **"
                + str(mutant.get("pdb_id"))
                + "** ("
                + str(mutant.get("residue_790"))
                + ") **"
                + str(mutant.get("vina_kcal_mol"))
                + " kcal/mol**.",
                "- Delta **"
                + str(delta.get("kcal_mol"))
                + " kcal/mol** ("
                + str(delta.get("direction"))
                + "); gatekeeper contact **"
                + str(wt.get("gatekeeper_contact_a"))
                + " → "
                + str(mutant.get("gatekeeper_contact_a"))
                + " A**.",
            ]
        if "Mpro" in str(data.get("target")):
            out = [
                "- PDB **"
                + str(data.get("pdb_id"))
                + "**, ligand **"
                + str(data.get("ligand"))
                + "**: "
                + str((data.get("summary") or {}).get("total"))
                + " contacts.",
            ]
            for row in (data.get("top_contacts") or [])[:3]:
                out.append(
                    "- "
                    + str(row.get("residue"))
                    + " "
                    + str(row.get("type"))
                    + " at **"
                    + str(row.get("distance"))
                    + " A** (chain "
                    + str(row.get("chain"))
                    + ")."
                )
            for row in data.get("covalent_contacts") or []:
                out.append(
                    "- Covalent **"
                    + str(row.get("residue"))
                    + "** "
                    + str(row.get("protein_atom"))
                    + "···"
                    + str(row.get("ligand_atom"))
                    + " at **"
                    + str(row.get("distance"))
                    + " A**."
                )
            return out
        wt = data.get("wt") or {}
        mutant = data.get("mutant") or {}
        return [
            "- WT **"
            + str(wt.get("pdb_id"))
            + "**: "
            + str((wt.get("summary") or {}).get("total"))
            + " contacts; V600E **"
            + str(mutant.get("pdb_id"))
            + "**: "
            + str((mutant.get("summary") or {}).get("total"))
            + " contacts (delta **"
            + str(data.get("contact_delta"))
            + "**).",
            "- Gained: **"
            + (", ".join(data.get("gained_residues") or []) or "none")
            + "**; lost: **"
            + (", ".join(data.get("lost_residues") or []) or "none")
            + "**.",
        ]
    return ["- " + step.get("summary", "")]


def _fallback_answer(
    steps: list[dict[str, Any]],
    citations: list[dict[str, str]],
    message: str = "",
    context: dict[str, Any] | None = None,
) -> str:
    if not steps:
        return _direct_context_answer(message, context or {})
    lines = ["### BioAgent findings", ""]
    for step in steps:
        tags = _step_tags(step, citations)
        if not step["ok"]:
            lines.append(
                ("- **" + step["label"] + "** did not complete: " + step["summary"] + ". " + tags).strip()
            )
            continue
        lines.append(("**" + step["label"] + "** " + tags).strip())
        lines.extend(_fallback_bullets(step, citations))
        lines.append("")
    lines.append(
        "**Limitations:** cached public data and deterministic RDKit descriptors; "
        "research demo, not medical advice."
    )
    return "\n".join(lines)

def _history_rows(history: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in (history or [])[-MAX_HISTORY:]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").lower()
        if role not in {"user", "assistant"}:
            continue
        content = _text(item.get("content"), 600)
        if content:
            rows.append({"role": role, "content": content})
    return rows


_BOILERPLATE_HEADER = re.compile(
    r"^(?:#{1,4}\s*)?\*{0,2}(identity|limitations?|disclaimer)\*{0,2}\s*:?\s*$",
    re.IGNORECASE,
)
_HEADING_LINE = re.compile(r"^(?:#{1,4}\s+|\*\*[^*]+\*\*\s*$)")
_BOILERPLATE_TEXT = re.compile(
    r"research demo|not medical advice|informational purposes|consult (?:a )?(?:licensed )?physician",
    re.IGNORECASE,
)


def _strip_boilerplate(text: str) -> str:
    """Drop robotic Identity/Limitations/Disclaimer blocks from model output."""
    lines = text.splitlines()
    kept: list[str] = []
    skipping = False
    for line in lines:
        stripped = line.strip()
        if _BOILERPLATE_HEADER.match(stripped):
            skipping = True
            continue
        if skipping:
            if stripped and _HEADING_LINE.match(stripped):
                skipping = False
            else:
                continue
        kept.append(line)
    cleaned = [
        line
        for line in kept
        if not (line.strip() and _BOILERPLATE_TEXT.search(line))
    ]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(cleaned)).strip()


def _plain_markdown(text: str) -> str:
    """Normalize stray LaTeX from free models; the drawer renders GFM only."""
    bs = chr(92)
    replacements = (
        ("$" + bs + "rightarrow$", "→"),
        ("$" + bs + "to$", "→"),
        (bs + "rightarrow", "→"),
        (bs + "to", "→"),
        ("$" + bs + "approx$", "≈"),
        (bs + "approx", "≈"),
        (bs + "delta", "δ"),
        (bs + "Delta", "Δ"),
        (bs + "times", "×"),
        (bs + "pm", "±"),
        (bs + "mu", "µ"),
    )
    for old, new in replacements:
        text = text.replace(old, new)
    text = re.sub(r"\$([^$\n]{1,60})\$", r"\1", text)
    return text


def _synthesize(
    message: str,
    history: list[dict[str, Any]],
    steps: list[dict[str, Any]],
    citations: list[dict[str, str]],
    context: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any] | None]:
    url_to_id = {row["url"]: row["id"] for row in citations}
    payload = {
        "question": _text(message, 800),
        "active_workspace": context or {},
        "recent_history": history,
        "observations": [
            {
                "label": step["label"],
                "tool": step["tool"],
                "args": step["args"],
                "ok": step["ok"],
                "summary": step["summary"],
                "data": step.get("data") or {},
                "citation_ids": list(
                    dict.fromkeys(
                        url_to_id[source["url"]]
                        for source in step.get("sources") or []
                        if source.get("url") in url_to_id
                    )
                ),
            }
            for step in steps
        ],
        "citations": citations,
    }
    prompt = json.dumps(payload, ensure_ascii=False, default=str)
    system = SYNTHESIS_SYSTEM if steps else CHAT_SYSTEM
    try:
        response = ask_free_llm(
            prompt,
            system=system,
            max_tokens=700,
            temperature=0.2,
            timeout=SYNTHESIS_TIMEOUT_S,
            deadline_s=SYNTHESIS_DEADLINE_S,
        )
    except Exception as exc:  # noqa: BLE001 - local fallback is the point
        log.warning("agent synthesis failed: %s", exc)
        return _fallback_answer(steps, citations, message, context), None
    if not response.ok or not response.text.strip():
        return _fallback_answer(steps, citations, message, context), None
    meta = {
        "ok": True,
        "provider": response.provider,
        "provider_label": response.provider_label,
        "model": response.model,
        "latency_ms": response.latency_ms,
    }
    cleaned = _strip_boilerplate(response.text.strip())
    if not cleaned:
        return _fallback_answer(steps, citations, message, context), None
    return _plain_markdown(cleaned), meta

def _route_key(route: str | None) -> str:
    text = _text(route, 120).rstrip("/")
    return text.split("/")[-1] if text else ""


def suggestions_for(route: str | None) -> list[str]:
    return list(SUGGESTIONS.get(_route_key(route), DEFAULT_SUGGESTIONS))


def chat(
    message: str | None = None,
    history: list[dict[str, Any]] | None = None,
    route: str | None = None,
    context: dict[str, Any] | None = None,
    messages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run the bounded agent loop and return trace, answer, citations and action chips."""
    thread = _history_rows(messages) if messages else []
    if thread:
        last_user = next(
            (index for index in range(len(thread) - 1, -1, -1) if thread[index].get("role") == "user"),
            None,
        )
        if last_user is not None and not _text(message, 800):
            message = thread[last_user].get("content")
        if not history:
            history = thread[:last_user] if last_user is not None else thread

    cleaned = _text(message, 800)
    if not cleaned:
        raise ValueError("message must not be empty")

    live = _normalize_context(context)
    route = route or live.get("route")

    started = time.perf_counter()
    history_rows = _history_rows(history)
    heuristic = _heuristic_calls(cleaned, live)
    steps: list[dict[str, Any]] = []
    seen: set[str] = set()
    queue: list[dict[str, Any]] = []
    llm_planned = False
    planner_calls = 0
    use_llm = True

    while len(steps) < MAX_STEPS:
        if not queue:
            plan = None
            if use_llm and planner_calls < 2:
                planner_calls += 1
                plan = _llm_plan(cleaned, history_rows, route, steps, live)
                if plan is not None:
                    llm_planned = True
            if plan is None:
                use_llm = False
                queue = [call for call in heuristic if _call_key(call) not in seen]
                if not queue:
                    break
                continue
            if plan.get("done") and not plan.get("calls"):
                if not steps and heuristic:
                    use_llm = False
                    queue = [call for call in heuristic if _call_key(call) not in seen]
                    continue
                break
            queue.extend(plan.get("calls") or [])
            if not queue:
                break

        call = queue.pop(0)
        key = _call_key(call)
        if key in seen:
            continue
        seen.add(key)
        steps.append(_execute(call, len(steps) + 1))

    citations = _citations(steps)
    answer, llm_meta = _synthesize(cleaned, history_rows, steps, citations, live)
    actions = _actions_for(steps, live)

    public_steps = []
    for step in steps:
        public_steps.append(
            {
                "index": step["index"],
                "tool": step["tool"],
                "label": step["label"],
                "args": step["args"],
                "ok": step["ok"],
                "latency_ms": step["latency_ms"],
                "summary": step["summary"],
                "citation_ids": [
                    row["id"]
                    for row in citations
                    if row["url"] in {source.get("url") for source in step.get("sources") or []}
                ],
            }
        )

    planner_mode = "llm" if llm_planned else "heuristic"
    elapsed_ms = int(round((time.perf_counter() - started) * 1000))
    return {
        "ok": True,
        "message": cleaned,
        "answer": answer,
        "steps": public_steps,
        "citations": citations,
        "actions": actions,
        "suggestions": suggestions_for(route),
        "planner": planner_mode,
        "llm": llm_meta,
        "max_steps": MAX_STEPS,
        "elapsed_ms": elapsed_ms,
        "context": live,
        "source": "BioForge BioAgent · ChEMBL + RDKit + PubMed + OpenFDA + CYP450/CPIC + contact presets",
        "disclaimer": (
            "Computational research demo. Tools read cached public data; this is not "
            "medical advice and not an assay result."
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


OPTIMIZE_SYSTEM = (
    "You are a medicinal-chemistry lead optimizer. Propose exactly three realistic "
    "single-point edits to the supplied active ligand. Preserve the core scaffold, keep "
    "every candidate a valid neutral small-molecule SMILES, avoid salts and mixtures, and "
    "target better QED, lower hERG/Tox21 liability and tractable synthesis. Reply with one "
    'JSON object and no prose: {"edits":[{"smiles":"...","transform":"short label","rationale":"one sentence"}]}.'
)


def _lead_profile(smiles: str, name: str = "") -> dict[str, Any]:
    """Full active-lead profile used as the optimization baseline."""
    info = inspect_molecule(smiles, name=name, render=False)
    props = info.get("properties") or {}
    admet = admet_scorer.score_smiles(info["smiles"])
    return {
        "smiles": info["smiles"],
        "name": _text(name, 80) or "Active lead",
        "qed": round(float(props.get("qed") or 0.0), 4),
        "mw": round(float(props.get("mw") or 0.0), 2),
        "logp": round(float(props.get("logp") or 0.0), 3),
        "sa_score": round(float(info.get("sa_score") or 0.0), 3),
        "pains_count": len(info.get("pains") or []),
        "brenk_count": len(info.get("brenk") or []),
        "tox21": round(float(admet.get("tox21") or 0.5), 4),
        "herg": round(float(admet.get("herg") or 0.5), 4),
        "admet_model": admet.get("admet_model"),
    }


def _parse_edits(text: str) -> list[dict[str, Any]]:
    if not text:
        return []
    cleaned = re.sub(r"`{3}(?:json)?", "", text).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        return []
    try:
        payload = json.loads(cleaned[start : end + 1])
    except (TypeError, ValueError):
        return []
    rows = payload.get("edits") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        return []
    return [row for row in rows[:6] if isinstance(row, dict)]


def _optimize_candidate(
    smiles: str,
    base: dict[str, Any],
    transform: str,
    rationale: str,
    source: str,
) -> dict[str, Any] | None:
    try:
        profile = _lead_profile(smiles)
    except (ValueError, KeyError):
        return None
    if profile["smiles"] == base["smiles"]:
        return None
    if profile["mw"] < 180 or profile["mw"] > 650 or profile["qed"] < 0.05:
        return None
    delta = {
        key: round(profile[key] - base[key], 4)
        for key in ("qed", "sa_score", "tox21", "herg", "pains_count", "brenk_count")
    }
    return {
        **profile,
        "transform": _text(transform, 80) or "medicinal-chemistry edit",
        "rationale": _text(rationale, 240) or "Verified single-point edit of the active lead.",
        "verified": True,
        "source": source,
        "delta": delta,
    }


def _optimize_rank(row: dict[str, Any]) -> float:
    return (
        row["qed"]
        - 0.30 * row["herg"]
        - 0.15 * row["tox21"]
        - 0.04 * (row["sa_score"] or 5.0)
        + (0.03 if row["pains_count"] == 0 else 0.0)
    )


def optimize_lead(
    smiles: str,
    name: str | None = None,
    metrics: dict[str, Any] | None = None,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Propose, verify and score three medicinal-chemistry edits for the active lead."""
    started = time.perf_counter()
    raw = _text(smiles, 400)
    if not raw:
        raise ValueError("active SMILES is required")
    base = _lead_profile(raw, name or "Active lead")

    target = ""
    if isinstance(context, dict):
        target = _text(context.get("active_target"), 120)
    supplied = ""
    if isinstance(metrics, dict) and metrics:
        supplied = json.dumps(metrics, ensure_ascii=False, sort_keys=True)[:400]

    metrics_line = (
        "Current metrics: QED {:.3f}, SA score {:.2f}, PAINS {}, hERG {:.3f}, "
        "Tox21 {:.3f}, MW {:.1f}, LogP {:.2f}.".format(
            base["qed"],
            base["sa_score"],
            base["pains_count"],
            base["herg"],
            base["tox21"],
            base["mw"],
            base["logp"],
        )
    )
    prompt = "\n".join(
        [
            f"Active lead: {base['name']}",
            f"SMILES: {base['smiles']}",
            f"Target context: {target or 'unspecified'}",
            metrics_line,
            *([f"Client-reported metrics: {supplied}"] if supplied else []),
            "Propose exactly three single-point edits that improve drug-likeness or lower "
            "cardiotoxicity while remaining synthesizable. Return only the JSON object.",
        ]
    )

    proposals: list[dict[str, Any]] = []
    llm_meta: dict[str, Any] | None = None
    try:
        response = ask_free_llm(
            prompt,
            system=OPTIMIZE_SYSTEM,
            max_tokens=700,
            temperature=0.35,
            timeout=26.0,
            deadline_s=22.0,
        )
        llm_meta = {
            "ok": bool(response.ok),
            "provider": response.provider,
            "provider_label": response.provider_label,
            "model": response.model,
            "latency_ms": response.latency_ms,
            "error": response.error,
        }
        if response.ok:
            proposals = _parse_edits(response.text)
    except Exception as exc:  # noqa: BLE001
        log.warning("lead optimization LLM failed: %s", exc)
        llm_meta = {
            "ok": False,
            "provider": None,
            "provider_label": None,
            "model": None,
            "latency_ms": 0,
            "error": str(exc),
        }

    candidates: list[dict[str, Any]] = []
    seen = {base["smiles"]}
    for item in proposals:
        candidate = _optimize_candidate(
            str(item.get("smiles") or ""),
            base,
            str(item.get("transform") or ""),
            str(item.get("rationale") or ""),
            "llm",
        )
        if not candidate or candidate["smiles"] in seen:
            continue
        seen.add(candidate["smiles"])
        candidates.append(candidate)
        if len(candidates) >= 3:
            break

    fallback_used = False
    if len(candidates) < 3:
        for row in chem_utils.generate_analogs(base["smiles"], count=10):
            candidate = _optimize_candidate(
                str(row.get("smiles") or ""),
                base,
                str(row.get("transform") or ""),
                "Deterministic RDKit substituent edit verified against ADMET models.",
                "rdkit-fallback",
            )
            if not candidate or candidate["smiles"] in seen:
                continue
            seen.add(candidate["smiles"])
            candidates.append(candidate)
            fallback_used = True
            if len(candidates) >= 3:
                break

    candidates.sort(key=_optimize_rank, reverse=True)
    candidates = candidates[:3]
    for index, candidate in enumerate(candidates, start=1):
        candidate["name"] = "OPT-" + str(index).zfill(2)

    elapsed_ms = int(round((time.perf_counter() - started) * 1000))
    return {
        "ok": True,
        "base": base,
        "candidates": candidates,
        "fallback": fallback_used,
        "llm": llm_meta,
        "source": (
            "LLM proposals + RDKit/ADMET verification"
            if candidates and any(row["source"] == "llm" for row in candidates)
            else "Deterministic RDKit edits + ADMET verification"
        ),
        "disclaimer": (
            "Computational hypotheses only. Every edit is RDKit-validated and rescored with "
            "the local Tox21/hERG models; none is a synthesis route or assay result."
        ),
        "elapsed_ms": elapsed_ms,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

