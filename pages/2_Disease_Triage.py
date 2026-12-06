"""Explainable Disease Triage — placeholder until Prompt 3."""
import streamlit as st

st.set_page_config(page_title="BioForge AI // Explainable Disease Triage", page_icon="🧬", layout="wide")

from core.ui_theme import footer_telemetry, hud_header, inject_theme, sidebar_nav, sidebar_telemetry

inject_theme()
with st.sidebar:
    sidebar_nav()
    st.markdown("---")
    sidebar_telemetry()

hud_header("Explainable Disease Triage", "LightGBM risk models with SHAP explanations.", badge="02 · PROMPT 3")
st.info(
    "This screen is scaffolded. The full workflow is implemented in Prompt 3 "
    "of the BioForge AI blueprint."
)
st.page_link("app.py", label="Back to Mission Control")
footer_telemetry()
