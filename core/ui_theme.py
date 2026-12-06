"""Dark biotech UI helpers: HUD header, KPI/module cards, telemetry, badges.

All values shown here are metadata only. Secret values are never read into the
DOM; provider status is derived from whether an env var is present.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

import psutil
import streamlit as st

from core import bionemo_client, llm_router

REPO_ROOT = Path(__file__).resolve().parents[1]
CSS_PATH = REPO_ROOT / "assets" / "custom.css"


def _fmt_bytes(num: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(num) < 1024.0:
            return f"{num:.1f} {unit}"
        num /= 1024.0
    return f"{num:.1f} PB"


def inject_theme() -> None:
    """Inject assets/custom.css once per rerun."""
    try:
        css = CSS_PATH.read_text("utf-8")
    except OSError:
        css = ""
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def hud_header(title: str, subtitle: str, badge: str | None = None) -> None:
    badge_html = f'<span class="bf-badge">{badge}</span>' if badge else ""
    st.markdown(
        f"""
        <div class="bf-hud">
          <div class="bf-hud-left">
            <div class="bf-eyebrow">BIOFORGE AI // COMPUTATIONAL BIOTECH</div>
            <h1 class="bf-title">{title}</h1>
            <div class="bf-subtitle">{subtitle}</div>
          </div>
          <div class="bf-hud-right">{badge_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def section_label(text: str, hint: str | None = None) -> None:
    hint_html = f'<span class="bf-section-hint">{hint}</span>' if hint else ""
    st.markdown(
        f'<div class="bf-section"><span class="bf-section-bar"></span>{text}{hint_html}</div>',
        unsafe_allow_html=True,
    )


def kpi_row(items: list[dict[str, str]]) -> None:
    cards = "".join(
        f'<div class="bf-kpi bf-accent-{item.get("accent", "cyan")}">'
        f'<div class="bf-kpi-label">{item["label"]}</div>'
        f'<div class="bf-kpi-value">{item["value"]}</div>'
        f'<div class="bf-kpi-sub">{item.get("sub", "")}</div>'
        f'</div>'
        for item in items
    )
    grid_class = "bf-kpi-grid bf-kpi-grid-4" if len(items) == 4 else "bf-kpi-grid"
    st.markdown(f'<div class="{grid_class}">{cards}</div>', unsafe_allow_html=True)


def module_card(
    index: str,
    title: str,
    description: str,
    page: str,
    tags: list[str] | None = None,
    accent: str = "cyan",
) -> None:
    tag_html = "".join(f'<span class="bf-tag">{t}</span>' for t in (tags or []))
    st.markdown(
        f'<div class="bf-card bf-accent-{accent}">'
        f'<div class="bf-card-index">{index}</div>'
        f'<div class="bf-card-title">{title}</div>'
        f'<div class="bf-card-desc">{description}</div>'
        f'<div class="bf-tags">{tag_html}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )
    st.page_link(page, label="Open module", icon=":material/arrow_forward:")


def status_dot(ok: bool) -> str:
    cls = "bf-dot-ok" if ok else "bf-dot-bad"
    return f'<span class="bf-dot {cls}"></span>'


def provider_dots() -> str:
    statuses = llm_router.provider_status()
    parts = []
    for p in statuses:
        parts.append(
            f'<span class="bf-provider">{status_dot(p["configured"])}{p["label"]}</span>'
        )
    return '<div class="bf-provider-row">' + "".join(parts) + "</div>"


def provider_badge(label: str, latency_ms: int | None = None) -> None:
    latency = f" · {latency_ms / 1000:.1f}s" if latency_ms else ""
    st.markdown(
        f'<div class="bf-live-badge"><span class="bf-pulse"></span>{label}{latency}</div>',
        unsafe_allow_html=True,
    )


@st.cache_data(ttl=10, show_spinner=False)
def telemetry() -> dict[str, Any]:
    """Cheap host telemetry, cached for 10 s (no heavy polling)."""
    vm = psutil.virtual_memory()
    disk_path = "/data" if Path("/data").exists() else "/"
    du = shutil.disk_usage(disk_path)
    cache = bionemo_client.cache_stats()
    return {
        "cpu_pct": round(psutil.cpu_percent(interval=None), 1),
        "cpu_count": psutil.cpu_count(logical=True) or 1,
        "ram_pct": round(vm.percent, 1),
        "ram_used_gb": round(vm.used / (1024 ** 3), 2),
        "ram_total_gb": round(vm.total / (1024 ** 3), 2),
        "disk_free_gb": round(du.free / (1024 ** 3), 2),
        "disk_total_gb": round(du.total / (1024 ** 3), 2),
        "cache_files": cache["files"],
        "cache_mb": round(cache["bytes"] / (1024 ** 2), 2),
    }


def _bar(pct: float) -> str:
    width = max(0.0, min(100.0, pct))
    return f'<div class="bf-bar"><i style="width:{width:.1f}%"></i></div>'


def sidebar_telemetry() -> None:
    t = telemetry()
    st.sidebar.markdown(
        f"""
        <div class="bf-side-block">
          <div class="bf-side-label">SYSTEM TELEMETRY</div>
          <div class="bf-meter"><span>CPU</span><b>{t['cpu_pct']}%</b></div>
          {_bar(t['cpu_pct'])}
          <div class="bf-meter"><span>RAM</span><b>{t['ram_used_gb']:.1f} / {t['ram_total_gb']:.1f} GiB</b></div>
          {_bar(t['ram_pct'])}
          <div class="bf-meter"><span>DISK FREE</span><b>{t['disk_free_gb']:.1f} GiB</b></div>
          {_bar(100 * t['disk_free_gb'] / max(t['disk_total_gb'], 1))}
          <div class="bf-meter"><span>CACHE</span><b>{t['cache_files']} files · {t['cache_mb']:.1f} MB</b></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.sidebar.markdown('<div class="bf-side-label">PROVIDER LINKS</div>', unsafe_allow_html=True)
    st.sidebar.markdown(provider_dots(), unsafe_allow_html=True)
    st.sidebar.markdown(
        '<div class="bf-side-note">Dots show key presence only — values stay in InstaBox Secrets.</div>',
        unsafe_allow_html=True,
    )


def footer_telemetry() -> None:
    t = telemetry()
    st.markdown(
        f"""
        <div class="bf-footer">
          <span>{status_dot(True)} INSTABOX · {t['cpu_count']} vCPU · {t['ram_total_gb']:.1f} GiB</span>
          <span>CPU {t['cpu_pct']}%</span>
          <span>DISK FREE {t['disk_free_gb']:.1f} GiB</span>
          <span>CACHE {t['cache_files']} files</span>
          <span>3Dmol.js 3.0.0</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def kv_table(rows: list[tuple[str, str, bool | None]]) -> None:
    body = []
    for key, value, ok in rows:
        dot = status_dot(bool(ok)) if ok is not None else ""
        body.append(f"<tr><td>{dot}{key}</td><td>{value}</td></tr>")
    st.markdown(
        '<table class="bf-table"><tbody>' + "".join(body) + "</tbody></table>",
        unsafe_allow_html=True,
    )


def sidebar_nav() -> None:
    """Full navigation, shared by every page (auto sidebar nav is disabled)."""
    st.page_link("app.py", label="00 // Mission Control", icon=":material/home:")
    st.page_link("pages/1_Hit_to_Lead.py", label="01 // Hit-to-Lead Lab", icon=":material/science:")
    st.page_link("pages/2_Disease_Triage.py", label="02 // Disease Triage", icon=":material/monitor_heart:")
    st.page_link("pages/3_Mutation_Docking.py", label="03 // Mutation Docking", icon=":material/biotech:")



def style_plotly(fig, height: int = 360, title: str | None = None):
    """Apply the BioForge dark laboratory theme to a Plotly figure."""
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace",
            color="#DDF6FF",
            size=11,
        ),
        margin=dict(l=12, r=12, t=42 if title else 14, b=12),
        height=height,
        title=dict(text=title, font=dict(size=12, color="#7FE9FF")) if title else None,
        legend=dict(
            bgcolor="rgba(6,9,19,0.65)",
            bordercolor="rgba(0,240,255,0.18)",
            borderwidth=1,
            font=dict(size=10),
        ),
        hoverlabel=dict(
            bgcolor="#0B1220",
            bordercolor="#00F0FF",
            font=dict(color="#DDF6FF", size=11),
        ),
    )
    fig.update_xaxes(
        gridcolor="rgba(124,157,174,0.14)",
        zerolinecolor="rgba(124,157,174,0.32)",
        linecolor="rgba(124,157,174,0.32)",
        tickfont=dict(size=10, color="#9FBECE"),
    )
    fig.update_yaxes(
        gridcolor="rgba(124,157,174,0.14)",
        zerolinecolor="rgba(124,157,174,0.32)",
        linecolor="rgba(124,157,174,0.32)",
        tickfont=dict(size=10, color="#9FBECE"),
    )
    return fig
