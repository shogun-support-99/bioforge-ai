<p align="center">
  <img src="docs/assets/hero-landing-carbon.png" alt="BioForge AI — Hero Landing" width="100%">
</p>

<p align="center">
  <a href="https://www.rust-lang.org/"><img src="https://img.shields.io/badge/Rust-1.82-F74C00?style=flat-square&logo=rust&logoColor=white" alt="Rust 1.82"></a>
  <a href="https://pyo3.rs/"><img src="https://img.shields.io/badge/PyO3-0.23-1E1E1E?style=flat-square&logo=python&logoColor=white" alt="PyO3 0.23"></a>
  <a href="https://fastapi.tiangolo.com/"><img src="https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI 0.115"></a>
  <a href="https://react.dev/"><img src="https://img.shields.io/badge/React-18.3-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React 18"></a>
  <a href="https://vitejs.dev/"><img src="https://img.shields.io/badge/Vite-6.0-646CFF?style=flat-square&logo=vite&logoColor=white" alt="Vite 6"></a>
  <img src="https://img.shields.io/badge/Cargo_Tests-23%2F23-2EA44F?style=flat-square&logo=rust&logoColor=white" alt="Cargo 23/23">
  <img src="https://img.shields.io/badge/Pytest-132%2F132-2EA44F?style=flat-square&logo=pytest&logoColor=white" alt="Pytest 132/132">
  <img src="https://img.shields.io/badge/Playwright-252%2F252-2EA44F?style=flat-square&logo=playwright&logoColor=white" alt="Playwright 252/252">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=flat-square" alt="MIT License"></a>
</p>

<h1 align="center">BioForge AI</h1>

<p align="center">
  <strong>Hybrid Rust + Python computational drug discovery workbench</strong> — fast structural, similarity and Pareto compute with zero paid APIs.
</p>

<p align="center">
  <a href="https://8000-agreuhtr6h6pp5g7qutq4mdbg4.instabox.tech"><strong>▶ Live Studio</strong></a> ·
  <a href="ARCHITECTURE.md">Architecture</a> ·
  <a href="#quickstart">Quickstart</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

---

## Why BioForge AI

- **7-kernel Rust engine (`bioforge_accel`)** with automatic pure-Python fallback (`BIOFORGE_DISABLE_RUST=1`). Kernels: `contacts`, `protparam`, `tanimoto`, `ddi_graph`, `dossier_stats`, `fuzzy_cmd`, `pareto_rank` — all PyO3/Rayon, all parity-tested at `1e-6` tolerance.
- **Provenance by default:** every run produces a SHA-256 receipt and a one-page PDF dossier, so results can be traced back to their inputs and sources.
- **Lightweight in the browser:** one active WebGL view at a time, strict unmount disposal and `CLS ≤ 0.01` across 3 viewports × 2 themes; the hero canvas pauses when offscreen or in a background tab.

---

## Live Rust vs. Python Benchmarks (3-run median, `biotech-lab`)

| Kernel | Rust | Python | Speedup |
|--------|------|--------|---------|
| `contact_scan` (BRAF 4MNE · Vemurafenib pose) | **1.889 ms** | **38.329 ms** | **20.29×** |
| `pareto_rank` (2,000 analogs × 4 objectives) | **45.659 ms** | **1,266.539 ms** | **27.74×** |
| `tanimoto_topk` (2,000 × 2048-bit POPCNT top-10) | **2.771 ms** | **12.383 ms** | **4.47×** |
| `protparam_batch` (200 sequences · MW/GRAVY/pI/charge/windows) | **2.969 ms** | **9.666 ms** | **3.26×** |

Additional kernels: `fuzzy_cmd` (`Cmd+K` 159-item zero-alloc search), `ddi_graph` (CYP450 DDI scoring), `dossier_stats` (receipt diffing). All parity-verified with pure-Python fallbacks.

---

## Architecture

```mermaid
flowchart LR
    subgraph Browser["Browser (React + Vite + 3Dmol.js)"]
        UI["Studio Shell\nCmd+K Palette\n4 Modules"]
        Hero["Hero 3D Helix\n(Three.js)\n→ 3Dmol handoff"]
    end

    subgraph API["FastAPI :8000\nSingle-port SPA + API"]
        RT["core/rust_bridge.py\nAutomatic PyO3 ↔ Python fallback"]
    end

    subgraph Rust["bioforge_accel (PyO3 + Rayon)\n7 Kernels"]
        K1["contacts\nPDB/mmCIF contact geometry"]
        K2["protparam\nMW, pI, GRAVY, charge, windows"]
        K3["tanimoto\n2048-bit POPCNT similarity"]
        K4["ddi_graph\nCYP450 DDI scoring"]
        K5["dossier_stats\nReceipt diffing"]
        K6["fuzzy_cmd\nZero-alloc Command Palette search"]
        K7["pareto_rank\nNSGA-II fronts + crowding + desirability"]
    end

    subgraph Python["Verified Python Stack"]
        RDKit["RDKit 2024\n2D SVG, PAINS/Brenk, SA, conformers"]
        LightGBM["LightGBM + SHAP\nTox21, hERG, CVD, Diabetes"]
        Vina["AutoDock Vina\nDocking ΔG"]
        OpenFDA["OpenFDA FAERS\nPRR signals"]
        NIM["NVIDIA NIM\nRFD4-Proteina"]
    end

    UI -->|JSON + PDB/SDF/mmCIF text| RT
    Hero -.->|3Dmol unmount| RT
    RT -->|BIOFORGE_DISABLE_RUST=1| Python
    RT -->|py.allow_threads| Rust
    Rust -.->|verifies against| Python
```

---

## Interactive Modules — Visual Tour

<table>
<tr>
<td align="center" width="50%">
<img src="docs/assets/hit-to-lead-pareto.png" alt="Hit-to-Lead Pareto" width="100%"><br>
<strong>Hit-to-Lead Workbench</strong><br>
2D structure view with closest FDA drug match, derivatives table, 3D pose, and QED vs Tox21 tabs
</td>
<td align="center" width="50%">
<img src="docs/assets/mutation-3d.jpg" alt="Mutation 3D" width="100%"><br>
<strong>Mutation 3D</strong><br>
3Dmol EGFR pocket view with residue contact table and wild-type vs T790M docking comparison
</td>
</tr>
<tr>
<td align="center" width="50%">
<img src="docs/assets/cmdk-palette.png" alt="Command Palette" width="100%"><br>
<strong>Ctrl+K Command Palette</strong><br>
Rust `fuzzy_cmd` search across 159 actions with prefix, typo and subsequence ranking
</td>
<td align="center" width="50%">
<img src="docs/assets/verify-and-bench.png" alt="Verify & Benchmark" width="100%"><br>
<strong>Verify & Benchmark</strong><br>
SHA-256 receipt drawer and live Rust vs Python benchmark table for the four primary kernels
</td>
</tr>
</table>

---

## Verified Scientific Benchmarks

| Metric | Value | Method |
|--------|-------|--------|
| Tox21 mean ROC-AUC (12 assays) | **0.818** | LightGBM boosters (`admet_models.json`) |
| hERG ROC-AUC | **0.868** | LightGBM booster |
| Cardiovascular ROC-AUC | **0.764** | LightGBM · synthetic cohort n=7,000 |
| Diabetes ROC-AUC | **0.718** | LightGBM · same cohort |
| EGFR WT gefitinib ΔG (2ITY) | **−7.78 kcal/mol** | AutoDock Vina redock |
| EGFR T790M ΔG (3UG2) | **−7.14 kcal/mol** | ΔΔG **+0.64** — gatekeeper resistance shift |
| Clopidogrel FAERS reports | **220,208** | OpenFDA live |
| Clopidogrel GI hemorrhage PRR | **8.03×** | PRR disproportionality |

> **Research disclaimer:** Predicted toxicity, disease-risk, and docking scores are computational hypotheses — not experimental measurements, clinical evidence, or medical advice. FAERS PRR is a disproportionality statistic, not proof of causation. Disease models trained on a synthetic cardiometabolic cohort (n=7,000) and are not a clinical device.

---

## Quickstart & Reproducibility

```bash
# 1. Clone & configure
git clone https://github.com/shogun-support-99/bioforge-ai.git
cd bioforge-ai
cp .env.example .env          # add your API keys locally; NEVER commit .env

# 2. Build Rust crate (PyO3 + Rayon, release + LTO)
cd rust/bioforge_accel
maturin develop --release     # installs bioforge_accel into Python env
cd ../..

# 3. Python backend
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn api.main:app --host 0.0.0.0 --port 8000

# 4. Frontend (React 18 + Vite + TypeScript)
cd frontend
npm install
npm run dev                   # or: npm run build → FastAPI serves dist/ on :8000

# 5. Verify
python -m pytest -q                       # 132 passed (Rust ON)
BIOFORGE_DISABLE_RUST=1 python -m pytest -q  # 129 passed / 3 skipped (Python fallback)
python tests/bench_rust_vs_python.py      # 3-run median Rust vs Python benchmark
python tests/e2e_ui_audit.py              # Playwright: 102 checks — themes, stories, receipts, benchmark, dossier
python tests/e2e_cockpit_audit.py         # Playwright: 98 checks — palette, toolbar, layout, contrast
python tests/e2e_hero_audit.py            # Playwright: 52 checks — hero particle-cloud and WebGL disposal
```

---

## Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — ML pipelines, RFD4 client contract, router policy, BioAgent protocol, memory guardrails

---

<p align="center"><i>Built with RDKit · LightGBM · SHAP · AutoDock Vina · 3Dmol.js · FastAPI · React · RFD4-Proteina.</i></p>
