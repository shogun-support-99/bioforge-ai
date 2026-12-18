"""Command palette index: actions, modules, presets, stories and FDA drugs.

The index is deliberately flat for the Rust fuzzy kernel; group metadata is
carried on every row so the UI can render category headers after ranking.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core import pgx_knowledge

ROOT = Path(__file__).resolve().parents[1]
PRESET_DIR = ROOT / "data" / "presets"
SHOWCASE_CACHE = ROOT / "data" / "showcase_cache" / "stories.json"
FDA_LIBRARY = ROOT / "data" / "fda_reference_drugs.json"

GROUP_ORDER = [
    ("actions", "Quick Actions"),
    ("modules", "Navigate Modules"),
    ("targets", "Load Targets & Presets"),
    ("stories", "Discovery Stories"),
    ("regimens", "CYP450 Regimens"),
    ("drugs", "FDA Reference Drugs"),
]

MODULES = [
    ("landing", "Landing", "BioForge AI home", "/", "landing overview home"),
    ("module-hit-to-lead", "Hit-to-Lead Lab", "Module 01 · Screening and R-group workbench", "/studio/hit-to-lead", "01 screening analogs egfr"),
    ("module-disease-triage", "Disease Triage", "Module 02 · Explainable risk and SHAP", "/studio/disease-triage", "02 disease risk shap gauge pubmed"),
    ("module-mutation-docking", "Mutation 3D", "Module 03 · 3Dmol contact geometry", "/studio/mutation-docking", "03 mutation docking contacts 3d pdb"),
    ("module-drug-safety", "Drug Safety", "Module 04 · FAERS and CYP450 matrix", "/studio/drug-safety", "04 safety faers cyp450 ddi"),
]


def _item(
    item_id: str,
    label: str,
    category: str,
    group: str,
    subtitle: str,
    action: dict[str, Any],
    keywords: list[str] | None = None,
) -> dict[str, Any]:
    keywords = keywords or []
    search = " ".join([label, subtitle, group, category, *keywords]).lower()
    return {
        "id": item_id,
        "label": label,
        "category": category,
        "group": group,
        "subtitle": subtitle,
        "keywords": keywords,
        "search": search,
        "action": action,
    }


def _action_rows() -> list[dict[str, Any]]:
    rows = [
        _item("action-benchmark", "Run Rust Live Benchmark", "Quick Actions", "actions", "Measure all 6 native kernels vs Python", {"type": "benchmark"}, ["rust", "benchmark", "performance", "speedup", "latency"]),
        _item("action-onepage", "Export 1-Page Lab Dossier", "Quick Actions", "actions", "Printable PDF with contacts and SHA-256 receipt", {"type": "onepage"}, ["pdf", "export", "dossier", "download", "receipt"]),
        _item("action-theme", "Toggle Day / Night", "Quick Actions", "actions", "Switch Precision Carbon and Crisp Porcelain", {"type": "theme"}, ["dark", "light", "theme", "contrast", "appearance"]),
        _item("action-methods", "Open Methods & Validation", "Quick Actions", "actions", "Datasets, thresholds and live benchmark", {"type": "methods"}, ["methods", "validation", "datasets", "documentation", "shortcuts"]),
        _item("action-verify", "Verify Source & Receipt", "Quick Actions", "actions", "Inspect SHA-256 provenance and compute engine", {"type": "verify"}, ["verify", "receipt", "provenance", "audit", "sha256"]),
        _item("action-copy", "Copy Shareable Link", "Quick Actions", "actions", "Copy a permalink with the current state", {"type": "copy"}, ["share", "copy", "url", "link", "permalink"]),
        _item("action-agent", "Open BioAgent Copilot", "Quick Actions", "actions", "Ask the science copilot about the active molecule", {"type": "agent"}, ["ai", "agent", "chat", "copilot", "optimize"]),
        _item("action-bench", "Open Lab Bench", "Quick Actions", "actions", "Compare pinned molecules side by side", {"type": "bench"}, ["bench", "pinned", "compare", "molecules"]),
        _item("action-tour", "Start Quick Tour", "Quick Actions", "actions", "30-second guided tour of the four modules", {"type": "tour"}, ["tour", "guide", "onboarding", "walkthrough"]),
    ]
    return rows


def _module_rows() -> list[dict[str, Any]]:
    rows = []
    for key, label, subtitle, to, keywords in MODULES:
        rows.append(
            _item("module-" + key, label, "Navigate Modules", "modules", subtitle, {"type": "navigate", "to": to}, keywords.split())
        )
    return rows


def _target_rows() -> list[dict[str, Any]]:
    rows = []
    try:
        bundle = json.loads((PRESET_DIR / "contact_presets.json").read_text("utf-8"))
        for key, preset in bundle.get("presets", {}).items():
            label = str(preset.get("label") or key)
            subtitle = str(preset.get("subtitle") or "")
            mutation = str(preset.get("mutation") or "")
            ligand = str(preset.get("ligand") or "")
            rows.append(
                _item(
                    "target-" + key,
                    label,
                    "Load Targets & Presets",
                    "targets",
                    subtitle + (" · " + ligand if ligand else ""),
                    {"type": "navigate", "to": "/studio/mutation-docking?preset=" + key},
                    [str(preset.get("pdb_id") or ""), mutation, ligand, "pdb", "target", "contacts"],
                )
            )
    except Exception:  # noqa: BLE001 - palette stays available if a bundle is missing
        pass
    rows.extend(
        [
            _item("target-rfd4", "RFD4 Binder", "Load Targets & Presets", "targets", "De novo design · RFD4-Proteina", {"type": "navigate", "to": "/studio/mutation-docking?mode=rfd4"}, ["rfd4", "de novo", "binder", "protein design"]),
            _item("target-gefitinib", "Gefitinib · EGFR Showcase", "Load Targets & Presets", "targets", "Hit-to-Lead demo bundle · 2ITY", {"type": "navigate", "to": "/studio/hit-to-lead?preset=1"}, ["gefitinib", "egfr", "hit to lead", "showcase", "2ity"]),
            _item("target-high-cvd", "High-Risk CVD + T2D", "Load Targets & Presets", "targets", "Disease Triage clinical cohort preset", {"type": "navigate", "to": "/studio/disease-triage?preset=high"}, ["disease", "cardiovascular", "diabetes", "patient", "cohort"]),
            _item("target-healthy", "Healthy Baseline", "Load Targets & Presets", "targets", "Disease Triage normal cohort preset", {"type": "navigate", "to": "/studio/disease-triage?preset=healthy"}, ["disease", "healthy", "baseline", "patient"]),
        ]
    )
    try:
        for preset in pgx_knowledge.get_presets():
            preset_id = str(preset.get("id") or "")
            rows.append(
                _item(
                    "regimen-" + preset_id,
                    str(preset.get("label") or preset_id),
                    "Load Targets & Presets",
                    "targets",
                    "Drug Safety case preset · " + ", ".join(preset.get("drugs") or []),
                    {"type": "navigate", "to": "/studio/drug-safety?preset=" + preset_id},
                    ["ddi", "cyp450", "regimen", "polypharmacy", "safety", *[str(d) for d in preset.get("drugs") or []]],
                )
            )
    except Exception:  # noqa: BLE001
        pass
    return rows


def _story_rows() -> list[dict[str, Any]]:
    rows = []
    try:
        bundle = json.loads(SHOWCASE_CACHE.read_text("utf-8"))
        for story in bundle.get("stories", []):
            story_id = str(story.get("id") or "")
            rows.append(
                _item(
                    "story-" + story_id,
                    "Discovery Story · " + str(story.get("title") or story_id),
                    "Discovery Stories",
                    "stories",
                    str(story.get("dataset") or "Verified replay"),
                    {"type": "navigate", "to": str(story.get("href") or "/studio/mutation-docking")},
                    ["story", "replay", "discovery", "receipt", "verified", story_id],
                )
            )
    except Exception:  # noqa: BLE001
        pass
    return rows


def _regimen_rows() -> list[dict[str, Any]]:
    rows = []
    try:
        for preset in pgx_knowledge.get_presets():
            preset_id = str(preset.get("id") or "")
            drugs = [str(d) for d in preset.get("drugs") or []]
            rows.append(
                _item(
                    "cyp-regimen-" + preset_id,
                    str(preset.get("label") or preset_id),
                    "CYP450 Regimens",
                    "regimens",
                    "CYP450 / CPIC regimen · " + ", ".join(drugs),
                    {"type": "navigate", "to": "/studio/drug-safety?preset=" + preset_id},
                    ["cyp450", "cpic", "ddi", "regimen", "polypharmacy", *drugs],
                )
            )
        for enzyme in pgx_knowledge.ENZYMES:
            rows.append(
                _item(
                    "cyp-enzyme-" + enzyme,
                    enzyme.replace("CYP", "CYP450 "),
                    "CYP450 Regimens",
                    "regimens",
                    "Open the curated " + enzyme + " interaction matrix",
                    {"type": "navigate", "to": "/studio/drug-safety"},
                    ["cyp450", "enzyme", "metabolism", enzyme.lower()],
                )
            )
    except Exception:  # noqa: BLE001
        pass
    return rows


def _drug_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        payload = json.loads(FDA_LIBRARY.read_text("utf-8"))
        for entry in payload.get("drugs", []):
            name = str(entry.get("name") or "").strip()
            if not name:
                continue
            drug_class = str(entry.get("drug_class") or "FDA-approved small molecule")
            rows.append(
                _item(
                    "drug-" + name.lower().replace(" ", "-"),
                    name,
                    "FDA Reference Drugs",
                    "drugs",
                    drug_class + " · 120-drug reference library",
                    {"type": "navigate", "to": "/studio/drug-safety?drug=" + name.replace(" ", "%20")},
                    ["fda", "approved", "drug", "reference", "safety", drug_class.lower()],
                )
            )
    except Exception:  # noqa: BLE001
        pass
    return rows


def build_groups() -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {
        "actions": _action_rows(),
        "modules": _module_rows(),
        "targets": _target_rows(),
        "stories": _story_rows(),
        "regimens": _regimen_rows(),
        "drugs": _drug_rows(),
    }
    return [
        {"key": key, "label": label, "items": grouped.get(key, [])}
        for key, label in GROUP_ORDER
        if grouped.get(key)
    ]


def all_items() -> list[dict[str, Any]]:
    return [item for group in build_groups() for item in group["items"]]
