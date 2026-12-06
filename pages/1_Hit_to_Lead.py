"""Module 1 - Hit-to-Lead Drug Screening Lab.

Pipeline: ChEMBL target context -> RDKit analog generation -> Lipinski/QED ->
TDC Tox21/hERG LightGBM -> ranked table + QED/toxicity scatter -> docked pose
in the 3Dmol.js viewer -> free-LLM medicinal-chemistry critique.

The page auto-loads a precomputed showcase bundle so the first paint is instant.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="BioForge AI // Hit-to-Lead Lab",
    page_icon="🧬",
    layout="wide",
    initial_sidebar_state="expanded",
)

from core import bio_apis, bionemo_client, chem_utils, llm_router  # noqa: E402
from core.ui_theme import (  # noqa: E402
    footer_telemetry,
    hud_header,
    inject_theme,
    kpi_row,
    provider_badge,
    section_label,
    sidebar_nav,
    sidebar_telemetry,
    style_plotly,
)
from core.viewer_3dmol import render_3dmol  # noqa: E402
from ml import admet_scorer  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
PRESET_PATH = REPO_ROOT / "data" / "presets" / "hit_to_lead_demo.json"
PROTEIN_PATH = REPO_ROOT / "data" / "presets" / "2ity.pdb"
POCKET_CENTER = (-50.5, -0.73, -21.56)
BOX_SIZE = 22.0
GATEKEEPER_RESI = 790

inject_theme()

with st.sidebar:
    st.markdown(
        """
        <div class="bf-brand">
          <div class="bf-brand-name">BIOFORGE AI</div>
          <div class="bf-brand-sub">COMPUTATIONAL BIOTECH SUITE</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    sidebar_nav()
    st.markdown("---")
    sidebar_telemetry()


def _load_preset() -> None:
    """Load the precomputed showcase bundle into session state."""
    bundle = json.loads(PRESET_PATH.read_text("utf-8"))
    st.session_state["htl_bundle"] = bundle
    st.session_state["htl_rows"] = bundle["candidates"]
    st.session_state["htl_context"] = bundle["chembl"]
    st.session_state["htl_dock"] = bundle["top_dock"]
    st.session_state["htl_dock_name"] = bundle["top_candidate"]["name"]
    st.session_state["htl_critique"] = None
    st.session_state["htl_target"] = bundle["target"]
    st.session_state["htl_seed"] = bundle["seed_smiles"]
    st.session_state["htl_count"] = len(bundle["candidates"])
    st.session_state["htl_pick"] = bundle["top_candidate"]["name"]


if "htl_rows" not in st.session_state:
    _load_preset()

PROTEIN_PDB = PROTEIN_PATH.read_text("utf-8")


def _first_pose(sdf: str | None) -> str:
    if not sdf:
        return ""
    head = sdf.split("$$$$")[0].strip()
    return head + "$$$$" if head else ""


@st.cache_data(show_spinner=False, ttl=3600)
def _seed_scored(smiles: str) -> dict[str, Any]:
    row = admet_scorer.predict_batch([smiles])[0]
    row.update(chem_utils.ligand_properties(smiles))
    return row


hud_header(
    "Hit-to-Lead Lab",
    "Generate EGFR analogs, rank them by lead-likeness and ADMET, then dock the "
    "winner into the 2ITY ATP pocket.",
    badge="01 · MODULE 1",
)

bar_left, bar_right = st.columns([1.05, 2.2])
with bar_left:
    st.button(
        "Load showcase preset",
        icon=":material/bolt:",
        use_container_width=True,
        on_click=_load_preset,
    )
with bar_right:
    last = st.session_state.get("htl_last_llm")
    if last:
        provider_badge(last["label"], last.get("latency_ms"))
    else:
        st.caption("Free-model fleet ready · NVIDIA NIM → TokenHarbor → OneAIAPIKey")

section_label("Screening inputs", "EGFR / Gefitinib preset")
in_a, in_b, in_c, in_d = st.columns([1.0, 2.3, 1.15, 0.95])
with in_a:
    target = st.text_input("Target", value=st.session_state.get("htl_target", "EGFR"))
with in_b:
    seed_smiles = st.text_input(
        "Seed ligand SMILES",
        value=st.session_state.get("htl_seed", chem_utils.DEFAULT_SEED_SMILES),
    )
with in_c:
    analog_count = st.slider(
        "Analog count",
        5,
        15,
        value=max(5, min(15, int(st.session_state.get("htl_count", 15)))),
    )
with in_d:
    st.write("")
    run_pipeline = st.button("Run pipeline", type="primary", use_container_width=True)

st.session_state["htl_target"] = target
st.session_state["htl_seed"] = seed_smiles
st.session_state["htl_count"] = analog_count

if run_pipeline:
    with st.spinner("ChEMBL context, RDKit analogs and Tox21/hERG scoring..."):
        try:
            context = bio_apis.chembl_target_context(target or "EGFR")
            rows = chem_utils.generate_analogs(seed_smiles, analog_count)
            predictions = admet_scorer.predict_batch([row["smiles"] for row in rows])
            for row, prediction in zip(rows, predictions):
                row.update(prediction)
            rows = chem_utils.rank_candidates(rows)
            st.session_state["htl_bundle"] = None
            st.session_state["htl_rows"] = rows
            st.session_state["htl_context"] = context
            st.session_state["htl_dock"] = None
            st.session_state["htl_dock_name"] = None
            st.session_state["htl_critique"] = None
            st.session_state["htl_pick"] = rows[0]["name"]
        except Exception as exc:  # noqa: BLE001
            st.error(f"Pipeline failed: {type(exc).__name__}: {exc}")

rows: list[dict[str, Any]] = st.session_state.get("htl_rows") or []
context: dict[str, Any] = st.session_state.get("htl_context") or {}
bundle = st.session_state.get("htl_bundle")

if not rows:
    st.warning("No candidates yet. Run the pipeline or load the showcase preset.")
    footer_telemetry()
    st.stop()

df = pd.DataFrame(rows)
df["ro5"] = df["lipinski_violations"].map(lambda v: "PASS" if int(v) == 0 else f"-{int(v)}")
table = df[
    ["name", "transform", "qed", "tox21", "herg", "score"]
].copy()

seed_smiles = (seed_smiles or "").strip() or st.session_state.get("htl_seed") or chem_utils.DEFAULT_SEED_SMILES
try:
    seed_row = _seed_scored(seed_smiles)
except ValueError:
    seed_smiles = chem_utils.DEFAULT_SEED_SMILES
    st.session_state["htl_seed"] = seed_smiles
    seed_row = _seed_scored(seed_smiles)

if context.get("ok"):
    chembl_line = (
        f"ChEMBL {context.get('target_chembl_id')} · {context.get('pref_name')} · "
        f"{context.get('n_activities')} IC50 values · median "
        f"{context.get('median_ic50_nm')} nM"
    )
else:
    chembl_line = f"ChEMBL unavailable · {context.get('error', 'no context')}"

kpi_row(
    [
        {
            "label": "SEED",
            "value": f"{seed_row['qed']:.2f}",
            "sub": f"Gefitinib QED · MW {seed_row['mw']:.0f}",
            "accent": "cyan",
        },
        {
            "label": "CANDIDATES",
            "value": str(len(rows)),
            "sub": "valid, unique RDKit analogs",
            "accent": "emerald",
        },
        {
            "label": "TOP SCORE",
            "value": f"{rows[0]['score']:.3f}",
            "sub": f"{rows[0]['name']} · {rows[0]['transform']}",
            "accent": "amber",
        },
        {
            "label": "TDC MODELS",
            "value": "12 + 1",
            "sub": "Tox21 assays + hERG LightGBM",
            "accent": "coral",
        },
    ]
)
st.caption(chembl_line)

left, right = st.columns([1.45, 1.0], gap="large")

with left:
    section_label("Ranked candidates", "sortable table")
    st.dataframe(
        table,
        hide_index=True,
        use_container_width=True,
        height=318,
        column_config={
            "name": st.column_config.TextColumn("ID", width="small"),
            "transform": st.column_config.TextColumn("Edit", width="medium"),
            "qed": st.column_config.NumberColumn("QED", format="%.3f"),
            "tox21": st.column_config.NumberColumn("Tox21", format="%.3f"),
            "herg": st.column_config.NumberColumn("hERG", format="%.3f"),
            "score": st.column_config.NumberColumn("Lead score", format="%.3f"),
        },
    )

    section_label("Lead-likeness vs toxicity", "QED × Tox21 mean")
    scatter = go.Figure()
    scatter.add_trace(
        go.Scatter(
            x=df["qed"],
            y=df["tox21"],
            mode="markers",
            name="Analogs",
            marker=dict(
                size=11,
                color=df["herg"],
                colorscale=[
                    [0.0, "#10B981"],
                    [0.5, "#F59E0B"],
                    [1.0, "#EF4444"],
                ],
                cmin=0.0,
                cmax=1.0,
                line=dict(color="rgba(221,246,255,0.55)", width=1),
                colorbar=dict(
                    title=dict(text="hERG", font=dict(size=10)),
                    thickness=9,
                    len=0.72,
                    tickfont=dict(size=9),
                ),
            ),
            customdata=df[["name", "transform", "mw", "score"]].to_numpy(),
            hovertemplate=(
                "<b>%{customdata[0]}</b> · %{customdata[1]}<br>"
                "QED %{x:.3f} · Tox21 %{y:.3f}<br>"
                "MW %{customdata[2]:.1f} · score %{customdata[3]:.3f}<extra></extra>"
            ),
        )
    )
    scatter.add_trace(
        go.Scatter(
            x=[seed_row["qed"]],
            y=[seed_row["tox21"]],
            mode="markers",
            name="Gefitinib seed",
            marker=dict(size=15, color="#00F0FF", symbol="diamond", line=dict(color="#060913", width=1)),
            hovertemplate="<b>Gefitinib seed</b><br>QED %{x:.3f} · Tox21 %{y:.3f}<extra></extra>",
        )
    )
    scatter.add_vrect(x0=0.5, x1=1.0, fillcolor="rgba(16,185,129,0.06)", line_width=0)
    scatter.add_hline(y=0.3, line_dash="dot", line_color="rgba(239,68,68,0.55)")
    scatter.add_annotation(x=0.985, y=0.965, xref="paper", yref="paper", text="favorable QED", showarrow=False, font=dict(size=9, color="#10B981"))
    scatter.add_annotation(x=0.012, y=0.315, xref="paper", yref="paper", text="Tox21 flag line", showarrow=False, font=dict(size=9, color="#EF4444"))
    scatter.update_xaxes(title_text="QED (higher is better)", range=[0, 1])
    scatter.update_yaxes(title_text="Tox21 mean probability", range=[0, 1])
    style_plotly(scatter, height=330)
    st.plotly_chart(scatter, use_container_width=True, config={"displayModeBar": False})

with right:
    section_label("Docked pose", "DiffDock NIM → Vina fallback")
    names = [row["name"] for row in rows]
    if st.session_state.get("htl_pick") not in names:
        st.session_state["htl_pick"] = names[0]
    picked = st.selectbox(
        "Candidate to dock",
        options=names,
        key="htl_pick",
        format_func=lambda name: f"{name} · {next(r['transform'] for r in rows if r['name'] == name)}",
    )
    picked_row = next(row for row in rows if row["name"] == picked)

    if st.button("Dock selected candidate", icon=":material/biotech:", use_container_width=True):
        with st.spinner("Docking into the 2ITY ATP pocket (10-25 s)..."):
            result = bionemo_client.dock_ligand(
                PROTEIN_PDB,
                ligand_smiles=picked_row["smiles"],
                num_poses=3,
                cpu=2,
                center=POCKET_CENTER,
                box_size=BOX_SIZE,
            )
        st.session_state["htl_dock"] = result
        st.session_state["htl_dock_name"] = picked
        st.session_state["htl_critique"] = None

    dock = st.session_state.get("htl_dock")
    dock_name = st.session_state.get("htl_dock_name")
    dock_matches = bool(dock and dock.get("ok") and dock_name == picked)

    if dock_matches:
        score = float(dock["scores"][0])
        engine = str(dock.get("engine", "vina")).upper()
        meta = f"2ITY · ATP pocket · {engine} {score:.2f} kcal/mol"
        render_3dmol(
            PROTEIN_PDB,
            ligand_sdf=_first_pose(dock.get("poses_sdf")),
            highlight_resi=GATEKEEPER_RESI,
            highlight_label="T790 gatekeeper",
            height=418,
            color_mode="spectrum",
            title=f"{picked} · docked",
            meta=meta,
        )
        st.caption(
            f"Best pose {score:.2f} kcal/mol · poses "
            + ", ".join(f"{s:.2f}" for s in dock.get("scores", []))
            + f" · engine {engine}"
        )
    else:
        render_3dmol(
            PROTEIN_PDB,
            highlight_resi=GATEKEEPER_RESI,
            highlight_label="T790 gatekeeper",
            height=418,
            color_mode="spectrum",
            title="2ITY · apo ATP pocket",
            meta="Dock a candidate to render its pose",
        )
        if dock and dock.get("error"):
            st.caption(f"Last docking error: {dock['error'][:180]}")

    section_label("AI critique", "free-model fleet")
    if st.button("Ask the medicinal-chemistry critic", icon=":material/psychology:", use_container_width=True):
        top_lines = " | ".join(chem_utils.summarize_candidate(row) for row in rows[:5])
        dock_line = (
            f"{dock_name} best Vina score {dock['scores'][0]:.2f} kcal/mol"
            if dock_matches
            else "no pose docked yet"
        )
        prompt = (
            f"Target: {target}. ChEMBL context: {chembl_line}.\n"
            f"Seed ligand: Gefitinib, SMILES {seed_smiles}.\n"
            f"Top ranked analogs: {top_lines}.\n"
            f"Docking: {dock_line}.\n\n"
            "Write a concise hit-to-lead review with three short sections: "
            "(1) critique of the top two analogs, referencing QED, Lipinski and "
            "the predicted Tox21/hERG liabilities; (2) three concrete R-group "
            "edits likely to improve potency or safety; (3) the single biggest "
            "risk before synthesis. Do not invent measured assay values."
        )
        with st.spinner("Consulting the free LLM fleet..."):
            response = llm_router.ask_free_llm(
                prompt,
                system=(
                    "You are a senior medicinal chemist reviewing a computational "
                    "hit-to-lead series. Be specific, quantitative and brief."
                ),
                max_tokens=430,
                timeout=45,
            )
        st.session_state["htl_critique"] = response.to_dict()
        if response.ok:
            st.session_state["htl_last_llm"] = {
                "label": response.provider_label,
                "latency_ms": response.latency_ms,
            }

    critique = st.session_state.get("htl_critique")
    if critique:
        if critique.get("ok"):
            provider_badge(critique.get("provider_label") or "free model", critique.get("latency_ms"))
            st.markdown(critique["text"])
        else:
            st.warning(f"All free models failed: {critique.get('error')}")

section_label("Pipeline provenance", "reproducible, cached")
st.caption(
    f"Protein: RCSB 2ITY (EGFR kinase, gefitinib co-crystal) · pocket center "
    f"{POCKET_CENTER} · box {BOX_SIZE:.0f} Å · analogs by RDKit single-edit "
    f"enumeration · ADMET {admet_scorer.model_metadata().get('features', 'Morgan + descriptors')} · "
    f"Tox21 mean AUC {admet_scorer.model_metadata().get('tox21_mean_auc')} · "
    f"hERG AUC {(admet_scorer.model_metadata().get('herg') or {}).get('auc')}."
)
st.caption(
    "Research demo only. Predicted toxicity and docking scores are computational "
    "hypotheses, not experimental measurements or medical advice."
)

footer_telemetry()
