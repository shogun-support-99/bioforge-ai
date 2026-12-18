"""FastAPI layer for BioForge AI.

Wraps the compute modules under core/ and ml/ without modifying them.
Run with: uvicorn api.main:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import json
import logging
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psutil
from rdkit import Chem
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from api.schemas import (
    ReceiptRequest,
    AgentChatRequest,
    AgentOptimizeRequest,
    DossierRequest,
    CritiqueRequest,
    DiseaseTriageRequest,
    HitBatchRequest,
    DockRequest,
    HitInspectRequest,
    HitToLeadRunRequest,
    MutationAnalyzeRequest,
    PaletteSearchRequest,
    MutationFoldRequest,
    Rfd4DesignRequest,
    SafetyInteractionsRequest,
)
from core import bio_agent, bio_apis, bionemo_client, chem_utils, contact_analyzer, dossier_export, fda_similarity, onepage_dossier, openfda_client, palette_index, pgx_knowledge, protein_profiler, rfd4_client, rust_bridge, showcase
from core import llm_router
from ml import admet_scorer, disease_models

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("bioforge.api")

REPO_ROOT = Path(__file__).resolve().parents[1]
PRESET_DIR = REPO_ROOT / "data" / "presets"
DIST_DIR = REPO_ROOT / "frontend" / "dist"
POCKET_CENTER = (-50.5, -0.73, -21.56)
BOX_SIZE = 22.0

PUBMED_TERMS = {
    "age": "age",
    "systolic_bp": "systolic blood pressure",
    "cholesterol": "total cholesterol",
    "glucose": "fasting glucose",
    "bmi": "body mass index",
    "max_hr": "maximal heart rate",
}
PUBMED_CONTEXT = {
    "cardiovascular": "cardiovascular disease risk",
    "diabetes": "type 2 diabetes risk",
}

app = FastAPI(
    title="BioForge AI API",
    version="2.0.0",
    description="Thin FastAPI wrapper over the verified BioForge AI science engine.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _load_preset(name: str) -> dict[str, Any]:
    return json.loads((PRESET_DIR / name).read_text("utf-8"))


_CONTACT_BUNDLE: dict[str, Any] | None = None


def _contact_bundle() -> dict[str, Any]:
    global _CONTACT_BUNDLE
    if _CONTACT_BUNDLE is None:
        _CONTACT_BUNDLE = _load_preset("contact_presets.json")
    return _CONTACT_BUNDLE


@app.get("/api/contacts/presets")
def contact_presets() -> dict[str, Any]:
    """Cached 3-target contact inspector index (no PDB payloads)."""
    bundle = _contact_bundle()
    items = []
    for key, preset in bundle.get("presets", {}).items():
        items.append(
            {
                "key": key,
                "label": preset.get("label"),
                "subtitle": preset.get("subtitle"),
                "pdb_id": preset.get("pdb_id"),
                "protein": preset.get("protein"),
                "mutation": preset.get("mutation"),
                "ligand": preset.get("ligand"),
                "ligand_short": preset.get("ligand_short"),
                "method": preset.get("method"),
                "binding_kcal": preset.get("binding_kcal"),
                "binding_method": preset.get("binding_method"),
                "ddg_kcal": preset.get("ddg_kcal"),
                "ddg_label": preset.get("ddg_label"),
                "summary": preset.get("summary", {}),
                "thresholds": preset.get("thresholds", bundle.get("thresholds", {})),
                "source": preset.get("source"),
            }
        )
    return {
        "ok": True,
        "generated_at": bundle.get("generated_at"),
        "thresholds": bundle.get("thresholds", contact_analyzer_thresholds()),
        "presets": items,
        "server": "FastAPI · Biopython contact geometry",
    }


@app.get("/api/contacts/preset/{key}")
def contact_preset(key: str) -> dict[str, Any]:
    """Full protein PDB, ligand SDF and drawable contact rows for one target."""
    bundle = _contact_bundle()
    preset = bundle.get("presets", {}).get(key)
    if not preset:
        raise HTTPException(status_code=404, detail=f"unknown contact preset: {key}")
    payload = {"ok": True, **preset}
    try:
        native = rust_bridge.contacts(
            preset.get("protein_pdb", ""), "pdb", preset.get("ligand_sdf", "")
        )
        if native.get("ok") and native.get("contacts"):
            payload.update(
                {
                    "contacts": native["contacts"],
                    "summary": native["summary"],
                    "compute_engine": native["compute_engine"],
                    "compute_ms": native["compute_ms"],
                }
            )
    except Exception as exc:  # noqa: BLE001 - cached preset stays authoritative
        log.warning("native contact scan unavailable for %s: %s", key, exc)
    return payload


def contact_analyzer_thresholds() -> dict[str, float]:
    return {
        "hbond": contact_analyzer.HBOND_MAX_A,
        "hydrophobic": contact_analyzer.HYDROPHOBIC_MAX_A,
        "clash": contact_analyzer.CLASH_MAX_A,
    }


def _read_preset_text(name: str) -> str:
    return (PRESET_DIR / name).read_text("utf-8")


def _first_pose(sdf: str | None) -> str:
    if not sdf:
        return ""
    head = sdf.split("$$$$")[0].strip()
    return head + "$$$$" if head else ""


def _seed_metrics(smiles: str) -> dict[str, Any]:
    row = chem_utils.ligand_properties(smiles)
    row.update(admet_scorer.score_smiles(smiles))
    return row


def _chembl_line(context: dict[str, Any]) -> str:
    if context.get("ok"):
        return (
            f"ChEMBL {context.get('target_chembl_id')} · {context.get('pref_name')} · "
            f"{context.get('n_activities')} IC50 values · median "
            f"{context.get('median_ic50_nm')} nM"
        )
    return f"ChEMBL unavailable · {context.get('error', 'no context')}"


@app.get("/api/health")
def health() -> dict[str, Any]:
    cpu = psutil.cpu_percent(interval=0.1)
    vm = psutil.virtual_memory()
    disk_path = "/data" if Path("/data").exists() else "/"
    du = shutil.disk_usage(disk_path)
    providers = [
        {
            "name": p["name"],
            "label": p["label"],
            "configured": bool(p["configured"]),
            "free_model_count": int(p["free_model_count"]),
        }
        for p in llm_router.provider_status()
    ]
    catalog = llm_router.catalog_info()
    return {
        "status": "ok",
        "cpu_pct": round(float(cpu), 1),
        "ram_used_gb": round(vm.used / (1024 ** 3), 2),
        "ram_total_gb": round(vm.total / (1024 ** 3), 2),
        "disk_free_gb": round(du.free / (1024 ** 3), 2),
        "disk_total_gb": round(du.total / (1024 ** 3), 2),
        "cache": bionemo_client.cache_stats(),
        "providers": providers,
        "free_models": sum(p["free_model_count"] for p in providers),
        "policy": catalog.get("policy", "free-only"),
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
    }


@app.get("/api/hit-to-lead/preset")
def hit_to_lead_preset() -> dict[str, Any]:
    bundle = _load_preset("hit_to_lead_demo.json")
    for row in bundle.get("candidates", []):
        if "sa_score" not in row:
            try:
                row.update(chem_utils.candidate_liabilities(row["smiles"]))
            except Exception:  # noqa: BLE001 - optional enrichment
                pass
    pdb_name = bundle.get("protein_preset") or "2ity.pdb"
    try:
        seed = _seed_metrics(bundle["seed_smiles"])
    except Exception as exc:  # noqa: BLE001
        log.warning("seed metrics unavailable: %s", exc)
        seed = {}
    return {
        "bundle": bundle,
        "seed": seed,
        "protein_pdb": _read_preset_text(pdb_name),
        "protein_preset": pdb_name,
        "pocket_center": list(POCKET_CENTER),
        "box_size": BOX_SIZE,
    }


@app.post("/api/hit-to-lead/run")
def hit_to_lead_run(request: HitToLeadRunRequest) -> dict[str, Any]:
    try:
        context = bio_apis.chembl_target_context(request.target or "EGFR")
    except Exception as exc:  # noqa: BLE001
        log.warning("ChEMBL context failed: %s", exc)
        context = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}

    try:
        rows = chem_utils.generate_analogs(request.seed_smiles, request.analog_count)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"invalid SMILES: {exc}") from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"analog generation failed: {exc}") from exc

    if not rows:
        raise HTTPException(status_code=422, detail="no valid analogs generated")

    predictions = admet_scorer.predict_batch([row["smiles"] for row in rows])
    for row, prediction in zip(rows, predictions):
        row.update(prediction)
    rows = chem_utils.rank_candidates(rows)

    # Pareto ranking for all candidates
    try:
        pareto_candidates = [
            {"id": row["name"], "values": [
                row.get("qed", 0.0),
                -row.get("sa_score", 10.0),  # minimize SA -> maximize negative
                -row.get("tox21", 1.0),       # minimize Tox21 -> maximize negative
                -row.get("herg", 1.0),        # minimize hERG -> maximize negative
            ]} for row in rows
        ]
        pareto_objectives = [
            {"maximize": True, "weight": 1.0},   # QED
            {"maximize": True, "weight": 1.0},   # -SA (minimize SA)
            {"maximize": True, "weight": 1.0},   # -Tox21 (minimize Tox21)
            {"maximize": True, "weight": 1.0},   # -hERG (minimize hERG)
        ]
        pareto_result = rust_bridge.pareto_rank(pareto_candidates, pareto_objectives)
        if pareto_result.get("ok"):
            pareto_map = {r["id"]: r for r in pareto_result["results"]}
            for row in rows:
                pr = pareto_map.get(row["name"])
                if pr:
                    row["pareto_front"] = pr["front"]
                    row["pareto_crowding"] = pr["crowding_distance"]
                    row["pareto_desirability"] = pr["desirability"]
                    row["is_pareto_optimal"] = pr["is_pareto_optimal"]
    except Exception as exc:  # noqa: BLE001
        log.warning("Pareto ranking failed: %s", exc)
    top = rows[0]

    pdb_text = _read_preset_text("2ity.pdb")
    dock = None
    if request.dock:
        try:
            dock = bionemo_client.dock_ligand(
                pdb_text,
                ligand_smiles=top["smiles"],
                num_poses=3,
                cpu=2,
                center=POCKET_CENTER,
                box_size=BOX_SIZE,
                exhaustiveness=6,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("docking failed: %s", exc)
            dock = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}

    try:
        seed = _seed_metrics(request.seed_smiles)
    except Exception:  # noqa: BLE001
        seed = {}

    return {
        "target": request.target,
        "seed_smiles": request.seed_smiles,
        "seed": seed,
        "chembl": context,
        "candidates": rows,
        "top_candidate": top,
        "top_dock": dock,
        "protein_pdb": pdb_text,
        "protein_preset": "2ity.pdb",
        "pocket_center": list(POCKET_CENTER),
        "box_size": BOX_SIZE,
    }


@app.post("/api/hit-to-lead/inspect")
def hit_to_lead_inspect(request: HitInspectRequest) -> dict[str, Any]:
    """Theme-aware RDKit SVG + PAINS/Brenk/SA + ADMET for one ligand edit.

    Everything is computed on the server; the response is a JSON string plus
    a compact SVG (typically < 25 KB) so the browser ships no RDKit WASM.
    """
    started = time.perf_counter()
    try:
        inspection = chem_utils.inspect_molecule(
            request.smiles,
            name=request.name or "Seed ligand",
            theme=request.theme or "dark",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"invalid SMILES: {exc}") from exc

    applied_transform = None
    if request.transform:
        edited = chem_utils.apply_r_group(inspection["smiles"], request.transform)
        if edited is None:
            raise HTTPException(status_code=422, detail=f"R-group transform not applicable: {request.transform}")
        try:
            inspection = chem_utils.inspect_molecule(
                edited["smiles"],
                name=request.name or "Seed ligand",
                theme=request.theme or "dark",
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"invalid transformed SMILES: {exc}") from exc
        applied_transform = {"key": edited["key"], "label": edited["label"]}

    try:
        admet = admet_scorer.predict_batch([inspection["smiles"]])[0]
    except Exception as exc:  # noqa: BLE001
        log.warning("inspect ADMET failed: %s", exc)
        admet = {"tox21": None, "tox21_max": None, "herg": None, "admet_model": "unavailable"}

    props = inspection["properties"]
    tox = admet.get("tox21")
    herg = admet.get("herg")
    pains_count = len(inspection["pains"])
    brenk_count = len(inspection["brenk"])
    sa = inspection["sa_score"]
    pareto = bool(
        props.get("lipinski_pass")
        and pains_count == 0
        and sa is not None
        and sa <= 4.0
        and (tox is None or float(tox) < 0.3)
        and (herg is None or float(herg) < 0.5)
    )
    if pareto:
        status = "LEAD"
    elif pains_count or (sa is not None and sa > 6.0) or (tox is not None and float(tox) > 0.7):
        status = "LIABILITY"
    elif pains_count == 0 and (sa is None or sa <= 4.5) and (tox is None or float(tox) < 0.5):
        status = "VIABLE"
    else:
        status = "MODERATE"

    elapsed_ms = round((time.perf_counter() - started) * 1000, 1)

    # Pareto rank for this molecule (single candidate -> always front 1)
    try:
        pareto_candidates = [{
            "id": inspection.get("name", "current"),
            "values": [
                props.get("qed", 0.0),
                -inspection.get("sa_score", 10.0),
                -admet.get("tox21", 1.0) if admet.get("tox21") is not None else -1.0,
                -admet.get("herg", 1.0) if admet.get("herg") is not None else -1.0,
            ]
        }]
        pareto_objectives = [
            {"maximize": True, "weight": 1.0},
            {"maximize": True, "weight": 1.0},
            {"maximize": True, "weight": 1.0},
            {"maximize": True, "weight": 1.0},
        ]
        pareto_result = rust_bridge.pareto_rank(pareto_candidates, pareto_objectives)
        if pareto_result.get("ok") and pareto_result["results"]:
            pr = pareto_result["results"][0]
            inspection["pareto_front"] = pr["front"]
            inspection["pareto_crowding"] = pr["crowding_distance"]
            inspection["pareto_desirability"] = pr["desirability"]
            inspection["is_pareto_optimal"] = pr["is_pareto_optimal"]
    except Exception as exc:  # noqa: BLE001
        log.warning("Pareto ranking failed: %s", exc)

    closest_fda = fda_similarity.closest_fda_drugs(inspection["smiles"], top_n=3)
    receipt = rust_bridge.receipt(
        {
            "smiles": inspection["smiles"],
            "status": status,
            "closest_fda": [row.get("name") for row in closest_fda],
            "pareto": pareto,
        },
        dataset="hit-to-lead-cockpit-inspect",
    )
    return {
        **inspection,
        "admet": admet,
        "closest_fda_drugs": closest_fda,
        "murcko_scaffold_smiles": fda_similarity.murcko_scaffold_smiles(inspection["smiles"]),
        "applied_transform": applied_transform,
        "pareto": pareto,
        "status": status,
        "elapsed_ms": elapsed_ms,
        "receipt": receipt["receipt"],
        "compute_engine": receipt["compute_engine"],
        "compute_ms": receipt["compute_ms"],
        "server": "FastAPI · RDKit 2023.09",
    }


def _batch_status(qed: float, sa: float | None, tox21: float | None, pains_count: int) -> str:
    tox = float(tox21) if tox21 is not None else 0.0
    if pains_count or (sa is not None and sa > 6.0) or tox > 0.7:
        return "LIABILITY"
    if qed >= 0.6 and tox < 0.3 and (sa is None or sa <= 4.0):
        return "LEAD"
    if qed >= 0.45 and tox < 0.5 and (sa is None or sa <= 4.5):
        return "VIABLE"
    return "MODERATE"


@app.post("/api/hit-to-lead/batch")
def hit_to_lead_batch(request: HitBatchRequest) -> dict[str, Any]:
    """Score 2-25 SMILES in one request: ADMET, PAINS/Brenk, SA, FDA match.

    Rows are ranked by a deterministic composite score. Invalid SMILES are
    returned in an invalid list with their original index so the UI can show
    exactly which pasted lines failed.
    """
    started = time.perf_counter()
    parsed: list[dict[str, Any]] = []
    invalid: list[dict[str, Any]] = []
    for index, raw in enumerate(request.smiles):
        line = raw.strip()
        if not line:
            invalid.append({"index": index, "input": raw[:120], "error": "empty row"})
            continue
        smiles_part, _, name_part = line.partition(",")
        smiles_part = smiles_part.strip()
        name_part = name_part.strip() or f"Ligand {index + 1:02d}"
        if not smiles_part:
            invalid.append({"index": index, "input": raw[:120], "error": "missing SMILES"})
            continue
        if Chem.MolFromSmiles(smiles_part) is None:
            invalid.append({"index": index, "input": raw[:120], "error": "invalid SMILES"})
            continue
        parsed.append({"index": index, "input": line, "smiles": smiles_part, "name": name_part[:80]})

    admet_rows: list[dict[str, Any]] = []
    if parsed:
        try:
            admet_rows = admet_scorer.predict_batch([item["smiles"] for item in parsed])
        except Exception as exc:  # noqa: BLE001
            log.warning("batch ADMET failed: %s", exc)
            admet_rows = [{} for _ in parsed]

    rows: list[dict[str, Any]] = []
    for item, admet in zip(parsed, admet_rows):
        try:
            inspection = chem_utils.inspect_molecule(
                item["smiles"],
                name=item["name"],
                theme=request.theme or "dark",
                render=False,
            )
        except ValueError as exc:
            invalid.append({"index": item["index"], "input": item["input"][:120], "error": str(exc)})
            continue
        props = inspection["properties"]
        sa = inspection["sa_score"]
        pains_count = len(inspection["pains"])
        brenk_count = len(inspection["brenk"])
        tox = admet.get("tox21")
        herg = admet.get("herg")
        tox_val = float(tox) if tox is not None else 0.0
        herg_val = float(herg) if herg is not None else 0.0
        sa_val = float(sa) if sa is not None else 8.0
        score = round(
            0.5 * float(props["qed"])
            + 0.2 * (1.0 - tox_val)
            + 0.15 * (1.0 - herg_val)
            + 0.15 * max(0.0, 1.0 - sa_val / 10.0)
            - 0.1 * pains_count,
            4,
        )
        matches = fda_similarity.closest_fda_drugs(inspection["smiles"], top_n=1)
        top_match = matches[0] if matches else None
        rows.append(
            {
                "index": item["index"],
                "name": item["name"],
                "smiles": inspection["smiles"],
                "input_smiles": item["smiles"],
                "mw": props["mw"],
                "logp": props["logp"],
                "qed": props["qed"],
                "tpsa": props["tpsa"],
                "sa_score": sa,
                "pains_count": pains_count,
                "brenk_count": brenk_count,
                "tox21": tox,
                "herg": herg,
                "closest_fda_drug": top_match["name"] if top_match else None,
                "closest_fda_class": top_match["drug_class"] if top_match else None,
                "closest_fda_tanimoto": top_match["tanimoto"] if top_match else None,
                "status": _batch_status(float(props["qed"]), sa, tox, pains_count),
                "score": score,
            }
        )

    rows.sort(key=lambda row: (-float(row["score"]), str(row["name"])))
    for rank, row in enumerate(rows, 1):
        row["rank"] = rank

    return {
        "ok": bool(rows),
        "rows": rows,
        "invalid": invalid,
        "count": len(rows),
        "submitted": len(request.smiles),
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
        "library_size": fda_similarity.library_size(),
        "source": "RDKit Morgan FP (r=2, 2048) + FDA Tanimoto + ADMET + SA_Score",
        "disclaimer": "Computational screening hypotheses; not an assay result.",
    }


@app.post("/api/hit-to-lead/dock")
def hit_to_lead_dock(request: DockRequest) -> dict[str, Any]:
    pdb_text = _read_preset_text("2ity.pdb")
    try:
        dock = bionemo_client.dock_ligand(
            pdb_text,
            ligand_smiles=request.smiles,
            num_poses=3,
            cpu=2,
            center=POCKET_CENTER,
            box_size=BOX_SIZE,
            exhaustiveness=6,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"docking failed: {exc}") from exc
    if not dock.get("ok"):
        raise HTTPException(status_code=502, detail=str(dock.get("error", "docking failed")))
    return {"dock": dock, "protein_pdb": pdb_text, "name": request.name}


@app.post("/api/hit-to-lead/critique")
def hit_to_lead_critique(request: CritiqueRequest) -> dict[str, Any]:
    top_lines = " | ".join(chem_utils.summarize_candidate(row) for row in request.candidates[:5])
    dock_line = "no pose docked yet"
    if request.dock and request.dock.get("ok") and request.dock.get("scores"):
        dock_line = (
            f"{request.dock_name or request.candidates[0].get('name', 'candidate')} best Vina score "
            f"{float(request.dock['scores'][0]):.2f} kcal/mol"
        )
    prompt = (
        f"Target: {request.target}. ChEMBL context: {_chembl_line(request.chembl)}.\n"
        f"Seed ligand: Gefitinib, SMILES {request.seed_smiles}.\n"
        f"Top ranked analogs: {top_lines}.\n"
        f"Docking: {dock_line}.\n\n"
        "Write a concise hit-to-lead review with three short sections: "
        "(1) critique of the top two analogs, referencing QED, Lipinski and "
        "the predicted Tox21/hERG liabilities; (2) three concrete R-group "
        "edits likely to improve potency or safety; (3) the single biggest "
        "risk before synthesis. Do not invent measured assay values."
    )
    response = llm_router.ask_free_llm(
        prompt,
        system=(
            "You are a senior medicinal chemist reviewing a computational "
            "hit-to-lead series. Be specific, quantitative and brief."
        ),
        max_tokens=430,
        timeout=15,
    )
    return response.to_dict()


@app.post("/api/disease-triage/predict")
def disease_triage_predict(request: DiseaseTriageRequest) -> dict[str, Any]:
    try:
        result = disease_models.predict(request.model_key, request.features)
    except KeyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"prediction failed: {exc}") from exc

    meta = disease_models.model_metadata()
    model_meta = (meta.get("models") or {}).get(request.model_key, {})

    evidence: list[dict[str, Any]] = []
    if request.include_pubmed:
        for driver in result["top_factors"]:
            query = [PUBMED_TERMS.get(driver["feature"], driver["feature"]), PUBMED_CONTEXT[request.model_key]]
            evidence.append(
                {
                    "driver": driver,
                    "papers": bio_apis.pubmed_search(query, retmax=2),
                }
            )

    llm_result = None
    if request.include_llm:
        feature_line = ", ".join(f"{k}={v:g}" for k, v in request.features.items())
        evidence_lines: list[str] = []
        for item in evidence:
            driver = item["driver"]
            evidence_lines.append(
                f"Factor {driver['label']}: value {driver['value']:.1f} {driver['unit']}, "
                f"SHAP {driver['shap']:+.4f} ({driver['direction']} risk)."
            )
            for paper in (item["papers"].get("papers") or [])[:2]:
                evidence_lines.append(
                    f"PMID {paper['pmid']} ({paper['year']}): {paper['title']}. "
                    f"{(paper.get('abstract') or '')[:520]}"
                )
        prompt = (
            f"Patient biomarkers: {feature_line}.\n"
            f"Model: {result['model_label']} (test AUC {model_meta.get('auc')}).\n"
            f"Predicted risk: {result['risk_pct']:.1f}% ({result['tier']['label']}).\n"
            "SHAP drivers, largest first: "
            + "; ".join(f"{d['label']} {d['shap']:+.3f}" for d in result["drivers"][:4])
            + ".\n\nPubMed evidence:\n"
            + "\n".join(evidence_lines)
            + "\n\nWrite a 4-6 sentence clinical explanation of why this patient "
            "scores at this risk level. Cite each factual claim inline as [PMID xxxx] "
            "using only the PMIDs above. End with one sentence on the most modifiable "
            "factor. Do not invent citations or values."
        )
        response = llm_router.ask_free_llm(
            prompt,
            system=(
                "You are a clinical explainability assistant. Use only the supplied "
                "patient data and PubMed abstracts. Never invent citations, lab "
                "values or diagnoses. This is a research demo, not medical advice."
            ),
            max_tokens=540,
            timeout=15,
        )
        llm_result = response.to_dict()

    return {
        "prediction": result,
        "model_meta": model_meta,
        "evidence": evidence,
        "llm": llm_result,
    }


@app.get("/api/mutation-docking/preset")
def mutation_docking_preset() -> dict[str, Any]:
    bundle = _load_preset("mutation_docking_demo.json")
    wt_pdb = _read_preset_text(bundle["wt"]["pdb_file"])
    mutant_pdb = _read_preset_text(bundle["mutant"]["pdb_file"])
    return {
        "bundle": bundle,
        "wt_pdb": wt_pdb,
        "mutant_pdb": mutant_pdb,
        "pocket_center": list(POCKET_CENTER),
        "box_size": BOX_SIZE,
    }


@app.get("/api/mutation-docking/rfd4/presets")
def rfd4_presets() -> dict[str, Any]:
    """Task metadata plus real, pre-seeded RFD4-Proteina reference designs."""
    return rfd4_client.preset_payload()


@app.post("/api/mutation-docking/rfd4/design")
def rfd4_design(request: Rfd4DesignRequest) -> dict[str, Any]:
    """Generate with NVIDIA RFD4-Proteina, or return a labelled cached reference."""
    try:
        result = rfd4_client.design(
            request.task,
            request.length,
            request.diffusion_steps,
            force_live=request.force_live,
        )
        if not result.get("protparam"):
            result["protparam"] = protein_profiler.profile_sequence(result.get("sequence", ""))
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (RuntimeError, FileNotFoundError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/mutation-docking/fold")
def mutation_docking_fold(request: MutationFoldRequest) -> dict[str, Any]:
    mutation = bionemo_client.mutate_sequence(request.sequence, request.mutation, offset=request.offset)
    if not mutation.get("ok"):
        raise HTTPException(status_code=400, detail=mutation.get("error", "mutation failed"))

    wt_fold = bionemo_client.fold_sequence_esmfold(request.sequence, timeout=180)
    if not wt_fold.get("ok"):
        raise HTTPException(status_code=502, detail=f"wild-type folding failed: {wt_fold.get('error')}")
    wt_fold["protparam"] = protein_profiler.profile_sequence(request.sequence)

    mut_fold = bionemo_client.fold_sequence_esmfold(mutation["sequence"], timeout=180)
    if not mut_fold.get("ok"):
        raise HTTPException(status_code=502, detail=f"mutant folding failed: {mut_fold.get('error')}")
    mut_fold["protparam"] = protein_profiler.profile_sequence(mutation["sequence"])

    wt_dock = None
    mut_dock = None
    if request.dock:
        try:
            wt_dock = bionemo_client.dock_ligand(
                wt_fold["pdb"],
                ligand_smiles=request.ligand_smiles,
                num_poses=3,
                cpu=2,
                center=POCKET_CENTER,
                box_size=BOX_SIZE,
                exhaustiveness=6,
            )
            mut_dock = bionemo_client.dock_ligand(
                mut_fold["pdb"],
                ligand_smiles=request.ligand_smiles,
                num_poses=3,
                cpu=2,
                center=POCKET_CENTER,
                box_size=BOX_SIZE,
                exhaustiveness=6,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("custom docking failed: %s", exc)

    def _score(dock: dict[str, Any] | None) -> float | None:
        if dock and dock.get("ok") and dock.get("scores"):
            return float(dock["scores"][0])
        return None

    wt_score = _score(wt_dock)
    mut_score = _score(mut_dock)
    delta = (mut_score - wt_score) if wt_score is not None and mut_score is not None else None

    return {
        "mutation": mutation,
        "wt": wt_fold,
        "mutant": mut_fold,
        "wt_dock": wt_dock,
        "mut_dock": mut_dock,
        "wt_score": wt_score,
        "mut_score": mut_score,
        "delta": delta,
        "ligand_smiles": request.ligand_smiles,
        "pocket_center": list(POCKET_CENTER),
        "box_size": BOX_SIZE,
    }


@app.post("/api/mutation-docking/analyze")
def mutation_docking_analyze(request: MutationAnalyzeRequest) -> dict[str, Any]:
    delta = request.mut_score - request.wt_score
    direction = "weaker" if delta > 0 else "stronger"
    prompt = (
        f"EGFR wild-type (2ITY) versus {request.mutation} (3UG2 aligned to 2ITY) with gefitinib. "
        f"AutoDock Vina best scores: WT {request.wt_score:.2f} kcal/mol, mutant {request.mut_score:.2f} kcal/mol, "
        f"delta {delta:+.2f} kcal/mol ({direction}). Gatekeeper residue 790 closest ligand "
        f"contact: WT THR {request.wt_contact} A, mutant MET {request.mut_contact} A. "
        "Established fact: T790M increases the kinase affinity for ATP, and because "
        "gefitinib is ATP-competitive this shifts the competition toward ATP and lowers "
        "inhibitor potency; do not claim that T790M reduces ATP affinity. "
        "Write 4-6 sentences covering: (1) the steric and physicochemical effect of the "
        "T790M gatekeeper methionine, (2) how the increased ATP affinity shifts the "
        "competition with ATP, (3) how third-generation inhibitors such as osimertinib "
        "overcome T790M, (4) one caveat about Vina scoring a rigid receptor."
    )
    response = llm_router.ask_free_llm(
        prompt,
        system=(
            "You are a structural biologist explaining drug resistance. Use only the "
            "supplied measurements and established mechanism. This is a research demo."
        ),
        max_tokens=520,
        timeout=15,
    )
    result = response.to_dict()
    result["delta"] = round(delta, 3)
    result["direction"] = direction
    return result


@app.post("/api/agent/chat")
def agent_chat(request: AgentChatRequest) -> dict[str, Any]:
    """Bounded 4-step BioAgent over ChEMBL, RDKit, PubMed, OpenFDA and presets."""
    try:
        return bio_agent.chat(
            request.message,
            [message.model_dump() for message in request.history],
            request.route,
            context=request.context.model_dump() if request.context else None,
            messages=[message.model_dump() for message in request.messages] or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("agent chat failed: %s", exc)
        raise HTTPException(status_code=502, detail=f"agent unavailable: {exc}") from exc


@app.post("/api/agent/optimize")
def agent_optimize(request: AgentOptimizeRequest) -> dict[str, Any]:
    """Propose three lead edits and verify each with RDKit + Tox21 + hERG + PAINS + SA."""
    try:
        context = request.context.model_dump() if request.context else None
        name = request.name or (request.context.active_name if request.context else None)
        return bio_agent.optimize_lead(request.smiles, name, request.metrics, context)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("lead optimization failed: %s", exc)
        raise HTTPException(status_code=502, detail=f"optimization unavailable: {exc}") from exc


@app.get("/api/safety/presets")
def safety_presets() -> dict[str, Any]:
    """Formulary and demo cases for the Drug Safety studio."""
    return {
        "presets": pgx_knowledge.get_presets(),
        "formulary": pgx_knowledge.available_drugs(),
        "common_co_meds": list(pgx_knowledge.COMMON_CO_MEDS),
        "enzymes": list(pgx_knowledge.ENZYMES),
        "cache": openfda_client.cache_stats(),
        "source": "Curated CYP450/CPIC knowledge base + FDA FAERS via OpenFDA",
    }


@app.get("/api/safety/openfda/{drug}")
def safety_openfda(drug: str) -> dict[str, Any]:
    """Cached FAERS reaction profile for one drug (24 h SHA-1 disk cache)."""
    try:
        return openfda_client.fetch_faers(drug)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"invalid drug name: {exc}") from exc
    except Exception as exc:  # noqa: BLE001
        log.warning("safety openfda route failed: %s", exc)
        raise HTTPException(status_code=502, detail=f"OpenFDA unavailable: {exc}") from exc


@app.post("/api/safety/interactions")
def safety_interactions(request: SafetyInteractionsRequest) -> dict[str, Any]:
    """Curated CYP450 conflicts + CPIC alerts, with optional free-LLM guidance."""
    matrix = pgx_knowledge.build_matrix(request.drugs)
    conflicts = pgx_knowledge.find_conflicts(request.drugs)
    alerts = pgx_knowledge.pgx_alerts(request.drugs)
    summary = pgx_knowledge.summarize(request.drugs, conflicts, alerts)

    llm_result = None
    if request.include_llm:
        prompt = pgx_knowledge.build_llm_prompt(
            request.drugs, matrix, conflicts, alerts, summary
        )
        response = llm_router.ask_free_llm(
            prompt,
            system=(
                "You are a clinical pharmacology safety reviewer. Use only the "
                "supplied curated CYP450 and CPIC data. Never invent lab values, "
                "citations, doses, or diagnoses. Be specific and concise. This is "
                "a research demo, not medical advice."
            ),
            max_tokens=560,
            timeout=15,
        )
        llm_result = response.to_dict()

    native_graph = None
    try:
        profiles = [pgx_knowledge.profile(name) for name in request.drugs]
        native_payload = {
            "drugs": [
                {
                    "name": item["name"],
                    "roles": {
                        enzyme: [
                            role
                            for role in ("substrate", "inhibitor", "inducer")
                            if item.get("cyp", {}).get(enzyme, {}).get(role)
                        ]
                        for enzyme in pgx_knowledge.ENZYMES
                    },
                }
                for item in profiles
            ],
            "enzymes": list(pgx_knowledge.ENZYMES),
        }
        native_graph = rust_bridge.score_ddi(native_payload)
    except Exception as exc:  # noqa: BLE001 - curated matrix remains authoritative
        log.warning("native DDI graph unavailable: %s", exc)

    return {
        "ok": True,
        "drugs": [row["drug"] for row in matrix],
        "matrix": matrix,
        "conflicts": conflicts,
        "pgx_alerts": alerts,
        "summary": summary,
        "native_graph": native_graph,
        "llm": llm_result,
        "source": "Curated CYP450/CPIC knowledge base",
        "disclaimer": (
            "Curated research demo; not a complete DDI database and not medical advice."
        ),
    }


@app.post("/api/export/dossier")
def export_dossier(request: DossierRequest) -> Response:
    """Stream a 2-page PDF dossier or an SDF/PDB/CSV artifact.

    The browser sends the current lab state as context; all chemistry,
    pagination and table rendering happen server-side so the 4 GB guardrail
    is respected. Unsupported lab/format pairs return 422.
    """
    try:
        payload, media_type, filename = dossier_export.build(
            request.lab, request.format, request.context, request.title
        )
    except dossier_export.UnsupportedFormat as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("dossier export failed: %s", exc)
        raise HTTPException(status_code=500, detail="dossier export failed") from exc

    return Response(
        content=payload,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@app.get("/api/showcase/stories")
def showcase_stories() -> dict[str, Any]:
    """Three verified Discovery Replay stories with live receipts or cached snapshots."""
    return showcase.stories()


@app.get("/api/showcase/story/{story_id}")
def showcase_story(story_id: str) -> dict[str, Any]:
    row = showcase.story(story_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"unknown discovery story: {story_id}")
    return {"ok": True, **row}


@app.post("/api/export/onepage")
def export_onepage(request: DossierRequest) -> Response:
    """One-page printable lab dossier with contacts, ProtParam and SHA-256 provenance."""
    try:
        payload, filename = onepage_dossier.build(request.lab, request.context or {})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        content=payload,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@app.get("/api/system/palette")
def system_palette() -> dict[str, Any]:
    """Full grouped command-palette index (actions, modules, presets, drugs)."""
    groups = palette_index.build_groups()
    return {
        "ok": True,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "groups": groups,
        "count": sum(len(group["items"]) for group in groups),
        "engine": rust_bridge.engine_info(),
        "source": "core/palette_index.py + curated FDA/CYP450 bundles",
    }


@app.post("/api/system/palette/search")
def system_palette_search(request: PaletteSearchRequest) -> dict[str, Any]:
    """Rust-accelerated fuzzy palette search with a 100%-parity Python fallback."""
    items = palette_index.all_items()
    if request.group:
        items = [item for item in items if item.get("group") == request.group]
    result = rust_bridge.search_palette(request.query, items, request.limit)
    return {
        "ok": True,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **result,
        "engine": rust_bridge.engine_info(),
    }


@app.get("/api/system/engine")
def system_engine() -> dict[str, Any]:
    """Report the active compute engine and measured kernel inventory."""
    return {
        "ok": True,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **rust_bridge.engine_info(),
    }


@app.post("/api/system/benchmark")
def system_benchmark() -> dict[str, Any]:
    """Run live Rust vs Python kernels and return measured wall-clock timings."""
    return rust_bridge.benchmark()


@app.post("/api/system/receipt")
def system_receipt(request: ReceiptRequest) -> dict[str, Any]:
    """SHA-256 provenance receipt for a dataset payload, stamped with live latency."""
    result = rust_bridge.receipt(request.payload, dataset=request.dataset)
    return {
        "ok": True,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "dataset": request.dataset,
        "receipt": result["receipt"],
        "engine": rust_bridge.engine_info(),
        "compute_engine": result["compute_engine"],
        "compute_ms": result["compute_ms"],
    }


if (DIST_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="unknown API route")
    if DIST_DIR.is_dir():
        target = (DIST_DIR / full_path).resolve()
        if DIST_DIR.resolve() in target.parents and target.is_file():
            return FileResponse(target)
        index = DIST_DIR / "index.html"
        if index.is_file():
            return FileResponse(index)
    return JSONResponse(
        status_code=503,
        content={
            "detail": "frontend is not built yet",
            "hint": "run npm install && npm run build inside ~/bioforge-ai/frontend",
        },
    )
