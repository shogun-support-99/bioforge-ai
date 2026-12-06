"""Module 2 - Explainable Disease Triage.

LightGBM risk models (CVD / diabetes) with exact per-patient SHAP drivers,
a semicircular Plotly risk gauge, PubMed grounding for the top two factors and
a cited free-LLM clinical explanation.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="BioForge AI // Explainable Disease Triage",
    page_icon="🧬",
    layout="wide",
    initial_sidebar_state="expanded",
)

from core import bio_apis, llm_router  # noqa: E402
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
from ml import disease_models as dm  # noqa: E402

MODEL_LABELS = {
    "Cardiovascular Risk": "cardiovascular",
    "Diabetes Risk": "diabetes",
}
PUBMED_TERMS = {
    "age": "age",
    "systolic_bp": "systolic blood pressure",
    "cholesterol": "total cholesterol",
    "glucose": "fasting glucose",
    "bmi": "body mass index",
    "max_hr": "maximal heart rate",
}
RANGES = {
    "age": (30, 80, 1),
    "systolic_bp": (90, 190, 1),
    "cholesterol": (120, 320, 1),
    "glucose": (70, 220, 1),
    "bmi": (18.0, 42.0, 0.5),
    "max_hr": (60, 200, 1),
}
CONTEXT = {
    "cardiovascular": "cardiovascular disease risk",
    "diabetes": "type 2 diabetes risk",
}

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


def _apply(values: dict[str, float]) -> None:
    for key, value in values.items():
        st.session_state[f"dt_{key}"] = float(value)


if "dt_model_label" not in st.session_state:
    st.session_state["dt_model_label"] = "Cardiovascular Risk"
for feature in dm.FEATURES:
    if f"dt_{feature}" not in st.session_state:
        st.session_state[f"dt_{feature}"] = float(dm.PRESETS["high"][feature])


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _pubmed_for(feature: str, model_key: str) -> dict[str, Any]:
    query = [PUBMED_TERMS.get(feature, feature), CONTEXT[model_key]]
    return bio_apis.pubmed_search(query, retmax=2)


hud_header(
    "Explainable Disease Triage",
    "Cardiometabolic risk models with exact SHAP attribution, PubMed grounding "
    "and a cited free-LLM explanation.",
    badge="02 · MODULE 2",
)

bar_left, bar_right = st.columns([1.05, 2.2])
with bar_left:
    st.button(
        "Load showcase preset",
        icon=":material/bolt:",
        use_container_width=True,
        on_click=_apply,
        args=(dm.PRESETS["high"],),
    )
with bar_right:
    last = st.session_state.get("dt_last_llm")
    if last:
        provider_badge(last["label"], last.get("latency_ms"))
    else:
        st.caption("Free-model fleet ready · NVIDIA NIM → TokenHarbor → OneAIAPIKey")

section_label("Patient biomarkers", "move a slider to re-score instantly")
slider_cols = st.columns(3)
for index, feature in enumerate(dm.FEATURES):
    meta = dm.FEATURE_META[feature]
    low, high, step = RANGES[feature]
    with slider_cols[index % 3]:
        st.slider(
            f"{meta['label']} ({meta['unit']})",
            min_value=low,
            max_value=high,
            step=step,
            key=f"dt_{feature}",
            help=f"{meta['hint']} Typical: {meta['normal']}.",
        )

preset_a, preset_b, preset_c, preset_d = st.columns([0.85, 0.85, 0.85, 2.6])
with preset_a:
    st.button(
        "High-risk preset",
        icon=":material/warning:",
        use_container_width=True,
        on_click=_apply,
        args=(dm.PRESETS["high"],),
    )
with preset_b:
    st.button(
        "Healthy preset",
        icon=":material/eco:",
        use_container_width=True,
        on_click=_apply,
        args=(dm.PRESETS["healthy"],),
    )
with preset_c:
    st.button(
        "Reset",
        icon=":material/restart_alt:",
        use_container_width=True,
        on_click=_apply,
        args=(dm.PRESETS["high"],),
    )
with preset_d:
    model_label = st.radio(
        "Risk model",
        options=list(MODEL_LABELS),
        horizontal=True,
        key="dt_model_label",
        label_visibility="collapsed",
    )

model_key = MODEL_LABELS[model_label]
features = {feature: float(st.session_state[f"dt_{feature}"]) for feature in dm.FEATURES}
result = dm.predict(model_key, features)
meta = result["meta"]
model_meta = (meta.get("models") or {}).get(model_key, {})
tier = result["tier"]
risk_pct = result["risk_pct"]

kpi_row(
    [
        {
            "label": "RISK",
            "value": f"{risk_pct:.1f}%",
            "sub": f"{result['model_label']} · {tier['label']}",
            "accent": "coral" if risk_pct >= 30 else ("amber" if risk_pct >= 15 else "emerald"),
        },
        {
            "label": "MODEL AUC",
            "value": f"{model_meta.get('auc', 0):.3f}",
            "sub": f"n={model_meta.get('n_total', 0)} synthetic patients",
            "accent": "cyan",
        },
        {
            "label": "TOP DRIVER",
            "value": result["top_factors"][0]["label"],
            "sub": f"SHAP {result['top_factors'][0]['shap']:+.3f}",
            "accent": "amber",
        },
        {
            "label": "GROUNDING",
            "value": "PubMed",
            "sub": "top-2 SHAP factors",
            "accent": "emerald",
        },
    ]
)

left, right = st.columns([1.0, 1.3], gap="large")

with left:
    section_label("Risk gauge", "0-100%")
    gauge = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=risk_pct,
            number={
                "suffix": "%",
                "font": {"size": 46, "color": tier["color"], "family": "ui-monospace, Menlo, monospace"},
            },
            gauge={
                "axis": {
                    "range": [0, 100],
                    "tickwidth": 1,
                    "tickcolor": "#7C9DAE",
                    "tickfont": {"size": 9, "color": "#7C9DAE"},
                },
                "bar": {"color": tier["color"], "thickness": 0.30},
                "bgcolor": "rgba(15,23,42,0.62)",
                "borderwidth": 1,
                "bordercolor": "rgba(0,240,255,0.18)",
                "steps": [
                    {"range": [0, 5], "color": "rgba(16,185,129,0.20)"},
                    {"range": [5, 15], "color": "rgba(0,240,255,0.13)"},
                    {"range": [15, 30], "color": "rgba(245,158,11,0.17)"},
                    {"range": [30, 100], "color": "rgba(239,68,68,0.17)"},
                ],
                "threshold": {
                    "line": {"color": "#DDF6FF", "width": 2},
                    "thickness": 0.82,
                    "value": risk_pct,
                },
            },
            domain={"x": [0, 1], "y": [0, 1]},
        )
    )
    style_plotly(gauge, height=292)
    gauge.update_layout(margin=dict(l=26, r=26, t=10, b=6))
    st.plotly_chart(gauge, use_container_width=True, config={"displayModeBar": False})
    st.markdown(
        f'<div style="display:inline-flex;align-items:center;gap:8px;padding:6px 14px;'
        f'border:1px solid {tier["color"]};border-radius:999px;color:{tier["color"]};'
        f'font:700 11px ui-monospace,Menlo,monospace;letter-spacing:0.14em;'
        f'background:rgba(6,9,19,0.6)">'
        f'<span style="width:8px;height:8px;border-radius:50%;background:{tier["color"]};'
        f'box-shadow:0 0 10px {tier["color"]}"></span>{tier["label"]} · {risk_pct:.1f}%</div>',
        unsafe_allow_html=True,
    )
    st.caption(
        f"{result['model_label']} model · base value {result['base_value']:.3f} · "
        f"synthetic cohort prevalence {100 * float(model_meta.get('prevalence', 0)):.1f}%"
    )

    section_label("Patient snapshot", "current inputs")
    snapshot = pd.DataFrame(
        [
            {
                "Factor": dm.FEATURE_META[feature]["label"],
                "Value": f"{features[feature]:.1f} {dm.FEATURE_META[feature]['unit']}",
                "Typical": dm.FEATURE_META[feature]["normal"],
            }
            for feature in dm.FEATURES
        ]
    )
    st.dataframe(snapshot, hide_index=True, use_container_width=True, height=232)

with right:
    section_label("SHAP feature contributions", "exact TreeExplainer values")
    drivers = result["drivers"][:6]
    labels = [f"{d['label']} ({d['value']:.0f} {d['unit']})" for d in drivers]
    values = [d["shap"] for d in drivers]
    colors = ["#EF4444" if value >= 0 else "#10B981" for value in values]

    shap_fig = go.Figure(
        go.Bar(
            x=values,
            y=labels,
            orientation="h",
            marker=dict(color=colors, line=dict(color="rgba(6,9,19,0.6)", width=1)),
            text=[f"{value:+.3f}" for value in values],
            textposition="outside",
            textfont=dict(size=9, color="#DDF6FF"),
            hovertemplate="%{y}<br>SHAP %{x:+.4f}<extra></extra>",
        )
    )
    shap_fig.add_vline(x=0, line_width=1, line_color="rgba(221,246,255,0.55)")
    shap_fig.update_yaxes(autorange="reversed")
    shap_fig.update_xaxes(title_text="← lowers risk        raises risk →")
    style_plotly(shap_fig, height=352)
    shap_fig.update_layout(margin=dict(l=8, r=64, t=14, b=10))
    st.plotly_chart(shap_fig, use_container_width=True, config={"displayModeBar": False})
    st.caption("Coral bars push risk up; emerald bars pull it down. Values are log-odds contributions.")

    section_label("Driver detail", "top six")
    driver_table = pd.DataFrame(
        [
            {
                "Factor": d["label"],
                "Value": f"{d['value']:.1f} {d['unit']}",
                "SHAP": round(d["shap"], 4),
                "Effect": "increases" if d["shap"] >= 0 else "decreases",
                "Typical": d["normal"],
            }
            for d in drivers
        ]
    )
    st.dataframe(
        driver_table,
        hide_index=True,
        use_container_width=True,
        height=252,
        column_config={
            "SHAP": st.column_config.NumberColumn("SHAP", format="%+.4f"),
            "Effect": st.column_config.TextColumn("Effect", width="small"),
        },
    )

section_label("Literature grounding", "PubMed E-utilities · top 2 SHAP factors")
evidence: list[tuple[dict[str, Any], dict[str, Any]]] = []
paper_cols = st.columns(2)
for index, driver in enumerate(result["top_factors"]):
    papers = _pubmed_for(driver["feature"], model_key)
    evidence.append((driver, papers))
    with paper_cols[index]:
        st.markdown(
            f'<div class="bf-section" style="font-size:0.68rem">'
            f'{driver["label"].upper()} · SHAP {driver["shap"]:+.3f}</div>',
            unsafe_allow_html=True,
        )
        if not papers.get("ok"):
            st.caption(f"PubMed unavailable: {papers.get('error')}")
            continue
        if not papers.get("papers"):
            st.caption("No PubMed records for this factor.")
            continue
        for paper in papers["papers"]:
            st.markdown(f"**[{paper['title']}]({paper['url']})**")
            st.caption(f"PMID {paper['pmid']} · {paper['journal']} · {paper['year']}")
            abstract = paper.get("abstract") or ""
            if abstract:
                st.write(abstract[:360] + ("..." if len(abstract) > 360 else ""))

section_label("Cited clinical explanation", "grounded free-LLM synthesis")
if st.button(
    "Generate cited explanation",
    icon=":material/clinical_notes:",
    type="primary",
    use_container_width=False,
):
    evidence_lines = []
    for driver, papers in evidence:
        evidence_lines.append(
            f"Factor {driver['label']}: value {driver['value']:.1f} {driver['unit']}, "
            f"SHAP {driver['shap']:+.4f} ({driver['direction']} risk)."
        )
        for paper in papers.get("papers", [])[:2]:
            evidence_lines.append(
                f"PMID {paper['pmid']} ({paper['year']}): {paper['title']}. "
                f"{(paper.get('abstract') or '')[:520]}"
            )
    prompt = (
        f"Patient biomarkers: {features}.\n"
        f"Model: {result['model_label']} (test AUC {model_meta.get('auc')}).\n"
        f"Predicted risk: {risk_pct:.1f}% ({tier['label']}).\n"
        f"SHAP drivers, largest first: "
        + "; ".join(f"{d['label']} {d['shap']:+.3f}" for d in result["drivers"][:4])
        + ".\n\nPubMed evidence:\n"
        + "\n".join(evidence_lines)
        + "\n\nWrite a 4-6 sentence clinical explanation of why this patient "
        "scores at this risk level. Cite each factual claim inline as [PMID xxxx] "
        "using only the PMIDs above. End with one sentence on the most modifiable "
        "factor. Do not invent citations or values."
    )
    with st.spinner("Grounding the explanation with the free LLM fleet..."):
        response = llm_router.ask_free_llm(
            prompt,
            system=(
                "You are a clinical explainability assistant. Use only the supplied "
                "patient data and PubMed abstracts. Never invent citations, lab "
                "values or diagnoses. This is a research demo, not medical advice."
            ),
            max_tokens=540,
            timeout=50,
        )
    st.session_state["dt_llm"] = response.to_dict()
    if response.ok:
        st.session_state["dt_last_llm"] = {
            "label": response.provider_label,
            "latency_ms": response.latency_ms,
        }

llm_result = st.session_state.get("dt_llm")
if llm_result:
    if llm_result.get("ok"):
        provider_badge(llm_result.get("provider_label") or "free model", llm_result.get("latency_ms"))
        st.markdown(llm_result["text"])
        st.caption(
            "Citations refer to the PubMed records shown above. Generated by a free "
            "model; verify against the source abstracts."
        )
    else:
        st.warning(f"All free models failed: {llm_result.get('error')}")

st.caption(
    "Model card: synthetic cardiometabolic cohort (n=7000), LightGBM + exact SHAP. "
    "The cohort encodes published risk-factor directions but is not real patient "
    "data. Research demo only - not a clinical device and not medical advice."
)

footer_telemetry()
