<p align="center">
  <img src="docs/banner.svg" alt="BioForge AI — computational drug discovery studio" width="100%">
</p>

<p align="center">
  <a href="https://www.python.org/downloads/release/python-3110/"><img src="https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11"></a>
  <a href="https://fastapi.tiangolo.com/"><img src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI"></a>
  <a href="https://react.dev/"><img src="https://img.shields.io/badge/React-18-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React 18"></a>
  <img src="https://img.shields.io/badge/RDKit-2024.03-14B8A6?style=flat-square" alt="RDKit">
  <img src="https://img.shields.io/badge/AutoDock_Vina-1.2.7-14B8A6?style=flat-square" alt="AutoDock Vina 1.2.7">
  <a href="https://build.nvidia.com/ipd/rfd4-proteina"><img src="https://img.shields.io/badge/NVIDIA_RFD4--Proteina-IPD-76B900?style=flat-square&logo=nvidia&logoColor=white" alt="NVIDIA RFD4-Proteina (IPD)"></a>
  <img src="https://img.shields.io/badge/pytest-82_passing-2EA44F?style=flat-square&logo=pytest&logoColor=white" alt="82 pytest tests passing">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=flat-square" alt="MIT License"></a>
</p>

<h1 align="center">BioForge AI</h1>

<p align="center">
  <strong>A full-stack computational drug discovery studio</strong> — hit-to-lead chemistry, explainable clinical ML triage, 3D mutation docking with live de novo protein design, and OpenFDA pharmacovigilance in one real-time workspace.<br>
  Every number on screen comes from a real engine or dataset (RDKit, LightGBM + SHAP, AutoDock Vina, OpenFDA, ChEMBL, RCSB PDB, PubMed, NVIDIA RFD4-Proteina) and a <strong>free-only fleet of 39 LLMs</strong> — zero fake telemetry, ever.
</p>

<p align="center">
  <a href="https://8000-agreuhtr6h6pp5g7qutq4mdbg4.instabox.tech"><strong>▶ Live Studio</strong></a> ·
  <a href="ARCHITECTURE.md">Architecture</a> ·
  <a href="#quickstart">Quickstart</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

---

## Platform Modules

| # | Module | Route | What it does |
|---|---|---|---|
| 01 | **Hit-to-Lead Lab** | `/studio/hit-to-lead` | Server-rendered **RDKit 2D SVG** workbench with **live R-group edits** (+F, +CF₃, +OH, N-Me…) and free SMILES entry; **PAINS/Brenk** alerts, **SA score**, **ChEMBL** analog enumeration, **Tox21/hERG ADMET**, QED ranking, Vina docking, free-LLM critique |
| 02 | **Disease Triage** | `/studio/disease-triage` | **CVD & diabetes LightGBM** risk from 6 biomarkers; risk gauge + **6 exact SHAP bars** that recompute as you drag sliders; **PubMed** evidence grounding and a cited LLM synthesis |
| 03 | **Mutation 3D & De Novo Design** | `/studio/mutation-docking` | **EGFR WT/T790M, BRAF WT/V600E, SARS-CoV-2 Mpro** contact inspector with clickable **3Dmol.js** H-bond / hydrophobic / covalent / clash geometry; ESMFold; and **live NVIDIA/IPD RFD4-Proteina** monomer + EGFR/BRAF binder generation with mmCIF structural QC |
| 04 | **Drug Safety & Pharmacogenomics** | `/studio/drug-safety` | **Live OpenFDA FAERS** telemetry with PRR signals; **2–6 drug CYP450 interaction matrix**; **CPIC PGx** alerts; grounded LLM safety brief |
| AI | **BioAgent Copilot** | `Cmd+J` (every route) | Context-aware multi-turn agent with full conversation history + live page context (route, SMILES, metrics, drugs), **6 live tools**, tool pills, and clickable deep-link action chips |
| ⤓ | **Exports** | Studio top bars | **1-click PDF dossier** (2-page ReportLab) plus **SDF / PDB / CIF / CSV** artifacts from the current lab state |

Dual-theme design system throughout: **True Carbon Dark** (`#09090B`) and **Crisp Porcelain Light** (`#F7F8FA`) — surgical, zero-neon styling with 1px hairline borders.

## Architecture

![BioForge AI system architecture](docs/architecture.svg)

- **Single-port deployment:** `uvicorn api.main:app --port 8000` serves the API (`/api/*`) and the hashed React bundle (SPA fallback) — one process, one public URL.
- **Thin browser, heavy server:** RDKit, LightGBM/SHAP, Vina, contact geometry, and PDF rendering all run server-side; the browser receives only JSON + PDB/SDF/mmCIF text (no client-side cheminformatics WASM), keeping pages fluid on modest hardware.
- **Free-only LLM router:** 39 zero-cost models with provider failover — NVIDIA NIM (12) → TokenHarbor (4 `:free`) → OneAIAPIKey (23 `:free`) — under a 75 s deadline; deterministic local fallbacks keep every endpoint grounded even offline.
- **Honest provenance:** live RFD4-Proteina generations are badged `Live NVIDIA RFD4-Proteina NIM`; rate-limited or denied calls fall back to real captured responses badged `Cached RFD4-Proteina Reference` — live status is never fabricated. 24 h SHA-1 caches cover OpenFDA and RFD4 (repeat views ≈ 0 ms).

Deep dive: [ARCHITECTURE.md](ARCHITECTURE.md) — ML pipelines, the RFD4 client contract, router policy, BioAgent protocol, and memory guardrails.

## Verified Benchmarks & QA

Only numbers that ship in this repo (`data/presets/*.json`) — nothing decorative:

| Benchmark | Result | Source |
|---|---|---|
| Tox21 mean ROC-AUC (12 assays) | **0.818** | LightGBM boosters · `admet_models.json` |
| hERG ROC-AUC | **0.868** | LightGBM booster · `admet_models.json` |
| Cardiovascular ROC-AUC | **0.764** | LightGBM · synthetic cohort n=7,000 (5,600 train / 1,400 test) |
| Diabetes ROC-AUC | **0.718** | LightGBM · same cohort |
| EGFR WT gefitinib ΔG (2ITY) | **-7.78 kcal/mol** | AutoDock Vina redock |
| EGFR T790M ΔG (3UG2) | **-7.14 kcal/mol** | ΔΔG **+0.64** — gatekeeper resistance shift |
| Backend tests | **82 passing** | `pytest -q` (offline, externals mocked) |
| Browser audit | **7/7 checks passing** | Playwright click-every-button audit — both themes × both viewports (1440×900, 1366×768), 0 console errors |

## Quickstart

**Backend — Python 3.11 + FastAPI**

```bash
git clone https://github.com/shogun-support-99/bioforge-ai.git
cd bioforge-ai
cp .env.example .env          # placeholders only — add your own free-tier keys locally; NEVER commit .env
python3.11 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn api.main:app --host 0.0.0.0 --port 8000
```

**Frontend — React 18 + Vite**

```bash
cd frontend
npm install
npm run dev                   # dev server, or:
npm run build                 # production bundle — FastAPI serves dist/ on :8000
```

**Verify**

```bash
python -m pytest -q                       # 82 tests
python tests/e2e_v5_audit.py              # Playwright: 7/7 checks (needs the live server above)
python tests/e2e_rfd4_audit.py            # RFD4 workbench: Carbon + Porcelain
```

Configuration lives in `.env` (see `.env.example`): the three free-LLM providers, router knobs (`LLM_DEADLINE_SECONDS=75`, per-attempt timeout 20 s), and cache settings. Only zero-cost models are ever called — NVIDIA IDs must be catalogued in `data/presets/free_models.json`; TokenHarbor/OneAIAPIKey IDs must end in `:free`.

<details>
<summary><strong>Key API routes</strong> (click to expand)</summary>

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | CPU/RAM/disk, cache, 3 providers, 39 free models |
| GET / POST | `/api/hit-to-lead/preset`, `/run`, `/dock`, `/inspect`, `/critique` | EGFR showcase → ChEMBL analogs → RDKit/ADMET → Vina → LLM critique |
| POST | `/api/disease-triage/predict` | LightGBM risk + exact SHAP + PubMed + cited LLM |
| GET / POST | `/api/mutation-docking/preset`, `/fold`, `/analyze` | WT/T790M bundle, ESMFold, resistance-mechanism brief |
| GET / POST | `/api/mutation-docking/rfd4/presets`, `/rfd4/design` | RFD4-Proteina tasks + live/cached generation (mmCIF + sequence + QC metrics) |
| GET | `/api/contacts/presets`, `/api/contacts/preset/{key}` | 4-target contact index / full PDB+SDF+contact rows |
| GET / POST | `/api/safety/presets`, `/api/safety/openfda/{drug}`, `/api/safety/interactions` | FAERS PRR telemetry, CYP450 matrix, CPIC alerts |
| POST | `/api/agent/chat` | Multi-turn BioAgent: `messages[]` history + live page `context`, 6 tools, `actions[]` chips |
| POST | `/api/export/dossier` | 2-page PDF dossier or SDF/PDB/CIF/CSV artifact |

</details>

## Data Sources & Credits

- **ChEMBL** — bioactive molecule & target data for analog enumeration
- **RCSB PDB** — structures 2ITY (EGFR WT), 3UG2 (EGFR T790M), 4MNE (BRAF WT), 3OG7 (BRAF V600E), 7VH8 (SARS-CoV-2 Mpro)
- **OpenFDA (FAERS)** — live adverse-event telemetry and PRR signals
- **CPIC** — pharmacogenomic prescribing guidelines (curated subset)
- **PubMed** — evidence grounding for triage and BioAgent answers
- **ESM Atlas** — free protein-structure fallback for custom folds
- **IPD / NVIDIA RFD4-Proteina** — hosted de novo protein design NIM (monomer + binder generation)
- **PyTDC / Tox21** — ADMET benchmark assays behind the Tox21/hERG boosters

## Research Disclaimer

BioForge AI is a **research and teaching demo**. Predicted toxicity, disease-risk, and docking scores are computational hypotheses — not experimental measurements, clinical evidence, or medical advice. FAERS PRR is a disproportionality statistic, not proof of causation. The disease models are trained on a **synthetic cardiometabolic cohort** (n=7,000; see `data/presets/disease_models.json`) and are not a clinical device.

## License & Community

MIT — see [LICENSE](LICENSE). Contributions welcome: see [CONTRIBUTING.md](CONTRIBUTING.md) (setup, test commands, and the no-secrets / no-fake-data ground rules). Technical deep dive: [ARCHITECTURE.md](ARCHITECTURE.md).

---

<p align="center"><i>Built with RDKit · LightGBM · SHAP · AutoDock Vina · 3Dmol.js · FastAPI · React · NVIDIA RFD4-Proteina — every control wired, every number real.</i></p>
