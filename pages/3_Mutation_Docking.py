"""Mutation-to-Docking Explorer — placeholder until Prompt 4."""
import streamlit as st

st.set_page_config(page_title="BioForge AI // Mutation-to-Docking Explorer", page_icon="🧬", layout="wide")

from core.ui_theme import footer_telemetry, hud_header, inject_theme, sidebar_nav, sidebar_telemetry

inject_theme()
with st.sidebar:
    sidebar_nav()
    st.markdown("---")
    sidebar_telemetry()

hud_header("Mutation-to-Docking Explorer", "ESMFold + DiffDock WT vs mutant comparison.", badge="03 · PROMPT 4")
st.info(
    "This screen is scaffolded. The full workflow is implemented in Prompt 4 "
    "of the BioForge AI blueprint."
)
st.page_link("app.py", label="Back to Mission Control")
footer_telemetry()
