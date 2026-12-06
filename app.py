"""BioForge AI — Mission Control (Screen 0).

Everything runs on the InstaBox machine. The browser only receives text and
small PDB/SDF payloads; diagnostics are on-demand so no quota or laptop RAM is
burned on idle reruns.
"""

from __future__ import annotations

import importlib.util
import shutil
import time
from dataclasses import asdict
from pathlib import Path

import streamlit as st

st.set_page_config(
    page_title="BioForge AI // Mission Control",
    page_icon="🧬",
    layout="wide",
    initial_sidebar_state="expanded",
)

from core import bionemo_client, llm_router  # noqa: E402
from core.ui_theme import (  # noqa: E402
    footer_telemetry,
    hud_header,
    inject_theme,
    kpi_row,
    module_card,
    provider_badge,
    section_label,
    sidebar_nav,
    sidebar_telemetry,
    status_dot,
    telemetry,
)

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

t = telemetry()

hud_header(
    "Mission Control",
    "Free-tier computational biotech: hit-to-lead screening, explainable disease "
    "triage, and 3D mutation-to-docking — orchestrated on InstaBox.",
    badge=f"INSTABOX · {t['cpu_count']} vCPU / {t['ram_total_gb']:.0f} GiB",
)

kpi_row(
    [
        {
            "label": "COMPUTE",
            "value": f"{t['cpu_count']} vCPU · {t['ram_total_gb']:.0f} GiB",
            "sub": f"InstaBox free tier · {t['disk_free_gb']:.1f} GiB free on /data",
            "accent": "emerald",
        },
        {
            "label": "WEBGL ENGINE",
            "value": "3Dmol.js 3.0.0",
            "sub": "Cartoon + sticks by default · surface opt-in · spin off",
            "accent": "cyan",
        },
        {
            "label": "FREE LLM ROUTER",
            "value": "3 providers",
            "sub": "NVIDIA NIM → TokenHarbor → OneAIAPIKey",
            "accent": "amber",
        },
    ]
)

section_label("MODULE LAUNCH", "three workflows · one machine")
c1, c2, c3 = st.columns(3, gap="medium")
with c1:
    module_card(
        "01",
        "Hit-to-Lead Lab",
        "ChEMBL context, RDKit analog generation, Lipinski/QED, PyTDC ADMET scoring "
        "and DiffDock poses in the 3D viewer.",
        "pages/1_Hit_to_Lead.py",
        tags=["RDKit", "PyTDC", "DiffDock"],
        accent="cyan",
    )
with c2:
    module_card(
        "02",
        "Explainable Disease Triage",
        "LightGBM risk models with SHAP feature contributions and PubMed-grounded "
        "clinical explanations.",
        "pages/2_Disease_Triage.py",
        tags=["LightGBM", "SHAP", "PubMed"],
        accent="emerald",
    )
with c3:
    module_card(
        "03",
        "Mutation-to-Docking",
        "ESMFold mutant structures, WT vs T790M side-by-side docking, Δ binding "
        "telemetry and resistance rationale.",
        "pages/3_Mutation_Docking.py",
        tags=["ESMFold", "DiffDock", "Vina"],
        accent="coral",
    )

section_label("LIVE DIAGNOSTICS", "on demand · 5-token pings · no idle quota")

st.caption(
    "Runs entirely on biotech-lab. Nothing is executed on your laptop; this page "
    "only receives text and structure payloads."
)

if st.button("Run live diagnostics", type="primary"):
    with st.spinner("Pinging the three free LLM endpoints and checking the toolchain…"):
        attempts = llm_router.ping_all()
        health = bionemo_client.health()
        disk_path = "/data" if Path("/data").exists() else "/"
        du = shutil.disk_usage(disk_path)
        st.session_state["bf_diag"] = {
            "attempts": [asdict(a) for a in attempts],
            "health": health,
            "rdkit": importlib.util.find_spec("rdkit") is not None,
            "disk_free_gb": round(du.free / (1024 ** 3), 2),
            "disk_total_gb": round(du.total / (1024 ** 3), 2),
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        }

diag = st.session_state.get("bf_diag")
if not diag:
    st.info("No live call has been made yet. Press **Run live diagnostics** when you want a fresh check.")
else:
    attempts = diag["attempts"]
    ok_attempts = [a for a in attempts if a["ok"]]
    if ok_attempts:
        first = ok_attempts[0]
        provider_badge(f"{first['label']} ONLINE", first["latency_ms"])
    else:
        st.warning("All three LLM providers failed. Check InstaBox Secrets and the base URLs.")

    d1, d2, d3 = st.columns(3, gap="medium")
    for col, attempt in zip((d1, d2, d3), attempts):
        with col:
            value = f"{attempt['latency_ms']} ms" if attempt["ok"] else "OFFLINE"
            sub = attempt["model"] if attempt["ok"] else (attempt["error"] or "failed")
            st.markdown(
                f"""
                <div class="bf-kpi bf-accent-{'emerald' if attempt['ok'] else 'coral'}">
                  <div class="bf-kpi-label">{status_dot(attempt['ok'])}{attempt['label']}</div>
                  <div class="bf-kpi-value">{value}</div>
                  <div class="bf-kpi-sub">{sub}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if not attempt["ok"] and attempt["error"]:
                with st.expander("Error detail"):
                    st.code(attempt["error"], language="text")

    health = diag["health"]
    section_label("TOOLCHAIN", f"checked {diag['ts']} UTC")
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        rows = [
            ("AutoDock Vina", health["vina"] or "missing", bool(health["vina"])),
            ("Open Babel", health["obabel"] or "missing", bool(health["obabel"])),
            ("RDKit", "importable" if diag["rdkit"] else "missing", bool(diag["rdkit"])),
            ("NVIDIA_API_KEY", "present" if health["nvidia_key"] else "missing", health["nvidia_key"]),
            ("Cache dir", "writable" if health["cache_writable"] else "not writable", health["cache_writable"]),
            ("Disk /data", f"{diag['disk_free_gb']:.1f} GiB free of {diag['disk_total_gb']:.1f} GiB", diag["disk_free_gb"] > 1),
        ]
        body = "".join(
            f"<tr><td>{status_dot(ok)}{name}</td><td>{value}</td></tr>" for name, value, ok in rows
        )
        st.markdown(f'<table class="bf-table"><tbody>{body}</tbody></table>', unsafe_allow_html=True)
    with right:
        st.markdown(
            f"""
            <div class="bf-card" style="min-height:auto">
              <div class="bf-card-index">CACHE TELEMETRY</div>
              <div class="bf-card-title">{health['cache_files']} cached responses</div>
              <div class="bf-card-desc">
                SHA-1 keyed under <code>data/cache/</code> · {health['cache_mb']:.1f} MB on disk.
                Repeat ESMFold / DiffDock calls consume zero API quota.
              </div>
              <div class="bf-tags">
                <span class="bf-tag">ESMFold</span>
                <span class="bf-tag">DiffDock</span>
                <span class="bf-tag">Vina fallback</span>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

section_label("ARCHITECTURE", "local-first · remote compute")
st.markdown(
    """
    <div class="bf-kpi" style="min-height:auto">
      <div class="bf-kpi-sub" style="line-height:1.6">
        <b style="color:#DDF6FF">Zero-cost path:</b> NVIDIA NIM handles LLM calls, ESMFold and DiffDock;
        TokenHarbor and OneAIAPIKey are ordered fallbacks; AutoDock Vina + Meeko run on CPU only when
        DiffDock is unavailable. Every external result is cached by SHA-1, and 3Dmol.js renders in the
        browser with surfaces off by default.
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

footer_telemetry()
