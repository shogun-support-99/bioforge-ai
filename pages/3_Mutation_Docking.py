"""Module 3 - 3D Mutation-to-Docking Explorer.

Preset: EGFR wild-type (2ITY) vs T790M (3UG2 aligned to the 2ITY frame) with
gefitinib docked into the same ATP-pocket box. Custom mode folds a user
sequence with ESMFold NIM and falls back to the free ESM Atlas service, applies
a point mutation, and optionally blind-docks both folds.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="BioForge AI // Mutation-to-Docking",
    page_icon="🧬",
    layout="wide",
    initial_sidebar_state="expanded",
)

from core import bionemo_client, chem_utils, llm_router  # noqa: E402
from core.ui_theme import (  # noqa: E402
    footer_telemetry,
    hud_header,
    inject_theme,
    kpi_row,
    provider_badge,
    section_label,
    sidebar_nav,
    sidebar_telemetry,
)
from core.viewer_3dmol import render_3dmol  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
PRESET_DIR = REPO_ROOT / "data" / "presets"
PRESET_PATH = PRESET_DIR / "mutation_docking_demo.json"
SEQUENCE_PATH = PRESET_DIR / "egfr_kinase_sequence.txt"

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
    bundle = json.loads(PRESET_PATH.read_text("utf-8"))
    st.session_state["md_bundle"] = bundle
    st.session_state["md_mode"] = "Showcase preset"


def _first_pose(sdf: str | None) -> str:
    if not sdf:
        return ""
    head = sdf.split("$$$$")[0].strip()
    return head + "$$$$" if head else ""


def _ca_centroid(pdb_text: str) -> tuple[float, float, float]:
    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = []
    for line in pdb_text.splitlines():
        if line.startswith("ATOM") and line[12:16].strip() == "CA":
            xs.append(float(line[30:38]))
            ys.append(float(line[38:46]))
            zs.append(float(line[46:54]))
    if not xs:
        return (0.0, 0.0, 0.0)
    return (sum(xs) / len(xs), sum(ys) / len(ys), sum(zs) / len(zs))


def _ask_resistance(prompt: str, state_key: str) -> None:
    with st.spinner("Consulting the free LLM fleet..."):
        response = llm_router.ask_free_llm(
            prompt,
            system=(
                "You are a structural biologist explaining drug resistance. "
                "Be concise, mechanistic and quantitative. Never invent measured "
                "values; use only the numbers supplied."
            ),
            max_tokens=440,
            timeout=45,
        )
    st.session_state[state_key] = response.to_dict()
    if response.ok:
        st.session_state["md_last_llm"] = {
            "label": response.provider_label,
            "latency_ms": response.latency_ms,
        }


def _render_llm(state_key: str) -> None:
    result = st.session_state.get(state_key)
    if not result:
        return
    if result.get("ok"):
        provider_badge(result.get("provider_label") or "free model", result.get("latency_ms"))
        st.markdown(result["text"])
    else:
        st.warning(f"All free models failed: {result.get('error')}")


if "md_bundle" not in st.session_state:
    _load_preset()
if "md_mode" not in st.session_state:
    st.session_state["md_mode"] = "Showcase preset"

DEFAULT_SEQUENCE = SEQUENCE_PATH.read_text("utf-8").strip()

hud_header(
    "3D Mutation-to-Docking",
    "Compare EGFR wild-type and T790M with the same ligand and pocket box, then "
    "fold and mutate custom sequences.",
    badge="03 · MODULE 3",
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
    last = st.session_state.get("md_last_llm")
    if last:
        provider_badge(last["label"], last.get("latency_ms"))
    else:
        st.caption("Free-model fleet ready · NVIDIA NIM → TokenHarbor → OneAIAPIKey")

mode = st.radio(
    "Mode",
    options=["Showcase preset", "Custom sequence"],
    horizontal=True,
    key="md_mode",
    label_visibility="collapsed",
)

if mode == "Showcase preset":
    bundle = st.session_state["md_bundle"]
    wt_meta = bundle["wt"]
    mut_meta = bundle["mutant"]
    wt_pdb = (PRESET_DIR / wt_meta["pdb_file"]).read_text("utf-8")
    mut_pdb = (PRESET_DIR / mut_meta["pdb_file"]).read_text("utf-8")
    wt_dock = wt_meta["dock"]
    mut_dock = mut_meta["dock"]
    wt_score = float(wt_dock["scores"][0])
    mut_score = float(mut_dock["scores"][0])
    delta = float(bundle["delta"]["kcal_mol"])
    direction = bundle["delta"]["direction"]
    wt_contact = wt_meta.get("gatekeeper_contact_a")
    mut_contact = mut_meta.get("gatekeeper_contact_a")

    kpi_row(
        [
            {
                "label": "WT SCORE",
                "value": f"{wt_score:.2f}",
                "sub": "2ITY · Gefitinib · kcal/mol",
                "accent": "cyan",
            },
            {
                "label": "T790M SCORE",
                "value": f"{mut_score:.2f}",
                "sub": "3UG2 aligned · Gefitinib",
                "accent": "coral",
            },
            {
                "label": "Δ BINDING",
                "value": f"{delta:+.2f}",
                "sub": f"kcal/mol · {direction}",
                "accent": "amber",
            },
            {
                "label": "GATEKEEPER",
                "value": f"{wt_contact} → {mut_contact} Å",
                "sub": "THR790 → MET790 contact",
                "accent": "emerald",
            },
        ]
    )

    viewer_left, viewer_right = st.columns(2, gap="medium")
    with viewer_left:
        section_label("Wild-type EGFR", "2ITY · T790 gatekeeper")
        render_3dmol(
            wt_pdb,
            ligand_sdf=_first_pose(wt_dock.get("poses_sdf")),
            highlight_resi=790,
            highlight_label="T790",
            height=356,
            color_mode="spectrum",
            title="WT · Gefitinib",
            meta=f"Vina {wt_score:.2f} kcal/mol",
        )
        st.caption(wt_meta["source"])
    with viewer_right:
        section_label("T790M mutant", "3UG2 aligned · M790 gatekeeper")
        render_3dmol(
            mut_pdb,
            ligand_sdf=_first_pose(mut_dock.get("poses_sdf")),
            highlight_resi=790,
            highlight_label="M790",
            height=356,
            color_mode="spectrum",
            title="T790M · Gefitinib",
            meta=f"Vina {mut_score:.2f} kcal/mol",
        )
        st.caption(mut_meta["source"])

    st.markdown(
        f"""
        <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:1px;
        background:rgba(0,240,255,0.20);border:1px solid rgba(0,240,255,0.20);
        border-radius:12px;overflow:hidden;margin:4px 0 16px">
          <div style="background:#0B1220;padding:10px 14px">
            <div style="font:600 9px ui-monospace,Menlo,monospace;letter-spacing:0.16em;color:#7C9DAE">WT SCORE</div>
            <div style="font:700 20px ui-monospace,Menlo,monospace;color:#00F0FF">{wt_score:.2f}</div>
            <div style="font:500 9px ui-monospace,Menlo,monospace;color:#7C9DAE">kcal/mol</div>
          </div>
          <div style="background:#0B1220;padding:10px 14px">
            <div style="font:600 9px ui-monospace,Menlo,monospace;letter-spacing:0.16em;color:#7C9DAE">T790M SCORE</div>
            <div style="font:700 20px ui-monospace,Menlo,monospace;color:#EF4444">{mut_score:.2f}</div>
            <div style="font:500 9px ui-monospace,Menlo,monospace;color:#7C9DAE">kcal/mol</div>
          </div>
          <div style="background:#0B1220;padding:10px 14px">
            <div style="font:600 9px ui-monospace,Menlo,monospace;letter-spacing:0.16em;color:#7C9DAE">Δ BINDING SHIFT</div>
            <div style="font:700 20px ui-monospace,Menlo,monospace;color:#F59E0B">{delta:+.2f}</div>
            <div style="font:500 9px ui-monospace,Menlo,monospace;color:#7C9DAE">kcal/mol · {direction}</div>
          </div>
          <div style="background:#0B1220;padding:10px 14px">
            <div style="font:600 9px ui-monospace,Menlo,monospace;letter-spacing:0.16em;color:#7C9DAE">MEAN pLDDT</div>
            <div style="font:700 20px ui-monospace,Menlo,monospace;color:#10B981">n/a</div>
            <div style="font:500 9px ui-monospace,Menlo,monospace;color:#7C9DAE">experimental crystal</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    read_left, read_right = st.columns([1.45, 1.0], gap="large")
    with read_left:
        section_label("Resistance readout", "gatekeeper sterics + affinity")
        st.markdown(
            f"The T790M gatekeeper substitution replaces threonine with the larger, "
            f"hydrophobic methionine at the back of the ATP pocket. In this controlled "
            f"comparison the ligand's closest approach to residue 790 moves from "
            f"**{wt_contact} Å** in the wild type to **{mut_contact} Å** in the mutant, "
            f"and the best Vina score weakens by **{delta:+.2f} kcal/mol** "
            f"({wt_score:.2f} → {mut_score:.2f}). The methionine also reshapes the pocket "
            f"and is associated experimentally with increased ATP affinity, which lowers "
            f"the effective potency of first-generation inhibitors such as gefitinib. "
            f"Third-generation inhibitors (osimertinib) were designed to retain activity "
            f"against T790M."
        )
    with read_right:
        section_label("Telemetry", "structural + docking")
        metrics = pd.DataFrame(
            [
                {"Metric": "WT gatekeeper", "Value": "THR790"},
                {"Metric": "Mutant gatekeeper", "Value": "MET790"},
                {"Metric": "WT contact", "Value": f"{wt_contact} Å"},
                {"Metric": "Mutant contact", "Value": f"{mut_contact} Å"},
                {"Metric": "Alignment CA-RMSD", "Value": "1.06 Å"},
                {"Metric": "Docking engine", "Value": "AutoDock Vina"},
            ]
        )
        st.dataframe(metrics, hide_index=True, use_container_width=True, height=214)

    st.button(
        "Explain the resistance mechanism",
        icon=":material/psychology:",
        use_container_width=False,
        on_click=_ask_resistance,
        args=(
            (
                f"EGFR wild-type (2ITY) versus T790M (3UG2 aligned to 2ITY) with gefitinib. "
                f"AutoDock Vina best scores: WT {wt_score:.2f} kcal/mol, T790M {mut_score:.2f} kcal/mol, "
                f"delta {delta:+.2f} kcal/mol ({direction}). Gatekeeper residue 790 closest ligand "
                f"contact: WT THR {wt_contact} A, mutant MET {mut_contact} A. "
                "Established fact: T790M increases the kinase's affinity for ATP, and because "
                "gefitinib is ATP-competitive this shifts the competition toward ATP and lowers "
                "inhibitor potency; do not claim that T790M reduces ATP affinity. "
                "Write 4-6 sentences covering: (1) the steric and physicochemical effect of the "
                "T790M gatekeeper methionine, (2) how the increased ATP affinity shifts the "
                "competition with ATP, (3) how third-generation inhibitors such as osimertinib "
                "overcome T790M, (4) one caveat about Vina scoring a rigid receptor."
            ),
            "md_llm_preset",
        ),
    )
    _render_llm("md_llm_preset")

    st.caption(
        "Controlled comparison: same ligand, same 22 Å pocket box centered on the 2ITY "
        "co-crystal ligand. Mutant coordinates from RCSB 3UG2 aligned to 2ITY at 1.06 Å "
        "CA-RMSD with the unrelated G719S reverted to glycine. Vina is an approximate "
        "scoring function; use experimental assays for potency claims."
    )

else:
    section_label("Custom sequence", "ESMFold NIM → free ESM Atlas fallback")
    st.caption(
        "Paste a sequence (20 standard amino acids; ESMFold NIM supports 1,024 aa, "
        "the free ESM Atlas fallback is capped at 400 aa). The mutation notation uses "
        "full-length numbering; set the offset to the number before the first residue."
    )
    sequence = st.text_area(
        "Protein sequence",
        value=DEFAULT_SEQUENCE,
        height=148,
        key="md_custom_sequence",
    )
    col_a, col_b, col_c, col_d = st.columns([1.0, 1.0, 1.0, 2.1])
    with col_a:
        notation = st.text_input("Mutation", value="T790M", key="md_custom_notation")
    with col_b:
        offset = st.number_input(
            "Numbering offset",
            min_value=0,
            max_value=5000,
            value=696,
            step=1,
            key="md_custom_offset",
            help="Full-length number of the residue immediately before the sequence start.",
        )
    with col_c:
        ligand_smiles = st.text_input(
            "Ligand SMILES",
            value=chem_utils.DEFAULT_SEED_SMILES,
            key="md_custom_ligand",
        )
    with col_d:
        st.write("")
        st.caption("Default: EGFR kinase fragment 697-865 (T790 is position 94 with offset 696).")

    fold_clicked = st.button(
        "Fold WT + mutant",
        icon=":material/biotech:",
        type="primary",
        use_container_width=False,
    )
    if fold_clicked:
        mutation = bionemo_client.mutate_sequence(sequence, notation, offset=int(offset))
        if not mutation.get("ok"):
            st.error(mutation.get("error"))
        else:
            with st.spinner("Folding wild-type sequence (ESMFold NIM → ESM Atlas)..."):
                wt_fold = bionemo_client.fold_sequence_esmfold(sequence, timeout=180)
            if not wt_fold.get("ok"):
                st.error(f"Wild-type folding failed: {wt_fold.get('error')}")
            else:
                with st.spinner("Folding mutant sequence..."):
                    mut_fold = bionemo_client.fold_sequence_esmfold(
                        mutation["sequence"], timeout=180
                    )
                if not mut_fold.get("ok"):
                    st.error(f"Mutant folding failed: {mut_fold.get('error')}")
                else:
                    st.session_state["md_custom"] = {
                        "wt": wt_fold,
                        "mut": mut_fold,
                        "mutation": mutation,
                        "ligand": ligand_smiles,
                        "wt_dock": None,
                        "mut_dock": None,
                    }

    custom = st.session_state.get("md_custom")
    if custom:
        mutation = custom["mutation"]
        wt_fold = custom["wt"]
        mut_fold = custom["mut"]
        wt_pdb = wt_fold["pdb"]
        mut_pdb = mut_fold["pdb"]
        position = mutation["position"]
        provider_label = str(wt_fold.get("provider", "unknown"))
        dock_done = bool(
            custom.get("wt_dock")
            and custom["wt_dock"].get("ok")
            and custom.get("mut_dock")
            and custom["mut_dock"].get("ok")
        )
        if wt_fold.get("fallback_from"):
            st.caption(
                "NVIDIA ESMFold is not enabled for this key; folded with the free public "
                "ESM Atlas service."
            )

        kpi_row(
            [
                {
                    "label": "WT pLDDT",
                    "value": f"{wt_fold.get('mean_plddt') or 0:.1f}",
                    "sub": f"{wt_fold.get('length')} aa · {provider_label}",
                    "accent": "cyan",
                },
                {
                    "label": "MUTANT pLDDT",
                    "value": f"{mut_fold.get('mean_plddt') or 0:.1f}",
                    "sub": f"{mutation['notation']} · position {position}",
                    "accent": "emerald",
                },
                {
                    "label": "MUTATION",
                    "value": mutation["notation"],
                    "sub": f"{mutation['wt_aa']} → {mutation['mut_aa']}",
                    "accent": "coral",
                },
                {
                    "label": "DOCKING",
                    "value": "done" if dock_done else ("failed" if custom.get("wt_dock") else "pending"),
                    "sub": "blind centroid box · Vina",
                    "accent": "amber",
                },
            ]
        )

        dock_clicked = st.button(
            "Dock both folds (blind centroid box)",
            icon=":material/science:",
            use_container_width=False,
            disabled=dock_done,
        )
        if dock_clicked:
            with st.spinner("Blind docking both folds (may take 1-3 min)..."):
                wt_dock = bionemo_client.dock_ligand(
                    wt_pdb,
                    ligand_smiles=custom["ligand"],
                    num_poses=3,
                    cpu=2,
                    center=_ca_centroid(wt_pdb),
                    box_size=26.0,
                    exhaustiveness=4,
                )
                mut_dock = bionemo_client.dock_ligand(
                    mut_pdb,
                    ligand_smiles=custom["ligand"],
                    num_poses=3,
                    cpu=2,
                    center=_ca_centroid(mut_pdb),
                    box_size=26.0,
                    exhaustiveness=4,
                )
            custom["wt_dock"] = wt_dock
            custom["mut_dock"] = mut_dock
            st.session_state["md_custom"] = custom
            st.rerun()

        custom_left, custom_right = st.columns(2, gap="medium")
        with custom_left:
            section_label("Folded wild type", f"position {position}")
            render_3dmol(
                wt_pdb,
                ligand_sdf=_first_pose((custom.get("wt_dock") or {}).get("poses_sdf")),
                highlight_resi=position,
                highlight_label=f"{mutation['wt_aa']}{position}",
                height=340,
                color_mode="plddt",
                title="WT fold",
                meta=f"pLDDT {wt_fold.get('mean_plddt')}",
            )
        with custom_right:
            section_label("Folded mutant", mutation["notation"])
            render_3dmol(
                mut_pdb,
                ligand_sdf=_first_pose((custom.get("mut_dock") or {}).get("poses_sdf")),
                highlight_resi=position,
                highlight_label=f"{mutation['mut_aa']}{position}",
                height=340,
                color_mode="plddt",
                title="Mutant fold",
                meta=f"pLDDT {mut_fold.get('mean_plddt')}",
            )

        if custom.get("wt_dock") and custom.get("mut_dock"):
            wt_dock = custom["wt_dock"]
            mut_dock = custom["mut_dock"]
            if wt_dock.get("ok") and mut_dock.get("ok"):
                wt_score = float(wt_dock["scores"][0])
                mut_score = float(mut_dock["scores"][0])
                delta = round(mut_score - wt_score, 3)
                kpi_row(
                    [
                        {"label": "WT SCORE", "value": f"{wt_score:.2f}", "sub": "kcal/mol", "accent": "cyan"},
                        {"label": "MUTANT SCORE", "value": f"{mut_score:.2f}", "sub": "kcal/mol", "accent": "coral"},
                        {"label": "Δ BINDING", "value": f"{delta:+.2f}", "sub": "kcal/mol", "accent": "amber"},
                        {"label": "MEAN pLDDT", "value": f"{wt_fold.get('mean_plddt')} / {mut_fold.get('mean_plddt')}", "sub": "WT / mutant", "accent": "emerald"},
                    ]
                )
                st.button(
                    "Explain this mutation effect",
                    icon=":material/psychology:",
                    on_click=_ask_resistance,
                    args=(
                        (
                            f"Custom protein fold ({wt_fold.get('length')} aa, mean pLDDT "
                            f"{wt_fold.get('mean_plddt')}) with mutation {mutation['notation']} and "
                            f"ligand SMILES {custom['ligand']}. Blind AutoDock Vina scores: WT "
                            f"{wt_score:.2f} kcal/mol, mutant {mut_score:.2f} kcal/mol, delta "
                            f"{delta:+.2f}. Explain in 4-6 sentences how the mutation could change "
                            "the local structure and ligand binding, and state the limitations of "
                            "blind docking on a predicted model."
                        ),
                        "md_llm_custom",
                    ),
                )
            else:
                st.warning(
                    "One docking run failed: "
                    f"WT {wt_dock.get('error', 'ok')} | mutant {mut_dock.get('error', 'ok')}"
                )
        _render_llm("md_llm_custom")

st.caption(
    "Research demo only. Predicted structures, pLDDT values and docking scores are "
    "computational hypotheses, not experimental measurements or medical advice."
)

footer_telemetry()
