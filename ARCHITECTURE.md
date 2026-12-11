# BioForge AI — Architecture

Deep technical overview of the BioForge AI computational drug-discovery
studio. For the product tour, benchmarks, and quickstart, see
[README.md](README.md). Visual system map:

![BioForge AI architecture](docs/architecture.svg)

## 1. System shape

BioForge AI is a **single-port full-stack app**: FastAPI serves both the JSON
API (`/api/*`) and the hashed React production bundle (SPA fallback returns
`frontend/dist/index.html` for every non-API path). One process —
`uvicorn api.main:app --host 0.0.0.0 --port 8000` — fronts four studio labs,
a context-aware BioAgent copilot, and a 39-model free-LLM router.

```
Browser (React 18 + Vite + TS + Tailwind)
  Landing · 01 Hit-to-Lead · 02 Disease Triage · 03 Mutation 3D + RFD4
          04 Drug Safety · BioAgent drawer (Cmd+J) · Cmd+K palette
        │  JSON + PDB/SDF/mmCIF text only
FastAPI (api/main.py + api/schemas.py, Pydantic v2 contracts)
        │
        ├── core/chem_utils.py        RDKit: 2D SVG, PAINS/Brenk, SA score
        ├── ml/admet_scorer.py        LightGBM Tox21 (×12) + hERG boosters
        ├── ml/disease_models.py      LightGBM CVD/Diabetes + exact SHAP
        ├── core/contact_analyzer.py  H-bond / hydrophobic / covalent / clash
        ├── core/rfd4_client.py       NVIDIA IPD RFD4-Proteina NIM client
        ├── core/openfda_client.py    FAERS PRR (24h SHA-1 cache)
        ├── core/pgx_knowledge.py     30-drug CYP450 matrix + CPIC cards
        ├── core/bio_agent.py         multi-turn copilot, 6 live tools
        └── core/llm_router.py        39 free models, 3-provider failover
```

The legacy Streamlit mission-control app (`app.py`, port 8501) remains as a
fallback; the science engines under `core/`, `ml/`, and `data/presets/` are
shared by both front doors.

## 2. ML pipelines

### 2.1 ADMET scoring (Module 01 substrate)

- **Models:** 12 LightGBM boosters for the Tox21 nuclear-receptor / stress
  response assays (`data/presets/admet_tox21_*.txt`) plus one hERG
  cardiotoxicity booster. Metrics live in `data/presets/admet_models.json`:
  **Tox21 mean ROC-AUC 0.8182**, **hERG ROC-AUC 0.8678**.
- **Use:** every enumerated analog is scored for Tox21 liability and hERG
  risk; QED × Tox21 drives the Pareto ranking (LEAD / VIABLE / MODERATE /
  LIABILITY derived from QED, Tox21, SA, PAINS — hERG reported separately).

### 2.2 Disease triage (Module 02)

- **Models:** LightGBM classifiers for cardiovascular disease and diabetes
  (`data/presets/disease_cvd.txt`, `disease_diabetes.txt`), trained on a
  synthetic cardiometabolic cohort (n = 7,000; 5,600 train / 1,400 test;
  CVD prevalence 12.2%, diabetes 9.9%).
- **Features (6):** age, systolic BP, total cholesterol, fasting glucose,
  BMI, max heart rate.
- **Performance:** **CVD ROC-AUC 0.7636**, **diabetes ROC-AUC 0.7184**.
- **Explainability:** exact SHAP values via the LightGBM `TreeExplainer`
  (not an approximation); the UI renders one bar per feature and recomputes
  live as sliders move. A cited LLM synthesis grounds the narrative in the
  model's own numbers, with PubMed evidence links.

### 2.3 Docking scores (Modules 01 & 03)

AutoDock Vina 1.2.7 runs server-side. Verified preset scores shipped in the
repo: gefitinib vs EGFR WT (2ITY) **−7.78 kcal/mol**, vs EGFR T790M (3UG2
aligned to 2ITY, unrelated G719S reverted) **−7.14 kcal/mol** (ΔΔG +0.64 —
the classic gatekeeper resistance shift); BRAF V600E and Mpro contact
presets carry their own Vina redock scores and ΔΔG values
(`data/presets/contact_presets.json`).

## 3. Hit-to-Lead pipeline (Module 01)

`POST /api/hit-to-lead/run`: ChEMBL analog enumeration → RDKit sanitisation →
server-rendered 2D SVG → ADMET rescore → QED×Tox21 ranking → optional Vina
dock. The interactive workbench (`POST /api/hit-to-lead/inspect`, <300 ms
warm) recomputes one edit on demand:

- **9 deterministic R-group edits** (+F, +CF3, +OH, +CH3, N-Me, +OMe, +Et,
  +Cl, +CN) plus free-form SMILES entry, with an edit-history revert.
- **Liability filters:** RDKit PAINS + Brenk `FilterCatalog` alerts and the
  SA (synthetic-accessibility) score.
- **Zero client-side cheminformatics:** the browser receives a JSON string +
  inline SVG (~18–20 KB) — never a WASM bundle.

## 4. Mutation 3D & de novo design (Module 03)

### 4.1 Contact inspector

Cached RCSB coordinates (`data/presets/contact_presets.json`):
BRAF WT (4MNE, Vemurafenib redocked −8.71 kcal/mol), BRAF V600E + Vemurafenib
(3OG7, −10.23 kcal/mol redock, ΔΔG −1.52), SARS-CoV-2 Mpro + Nirmatrelvir
(7VH8, −8.77 kcal/mol redock, single WT state), EGFR T790M (3UG2, −7.14).

`core/contact_analyzer.py` classifies the closest contact per residue:
H-bond (N/O ≤ 3.5 Å), hydrophobic (C–C ≤ 4.0 Å), covalent (C–S ≤ 2.05 Å —
the Nirmatrelvir nitrile warhead on Cys145), clash (< 2.5 Å). Clicking a row
draws dashed cylinders + Å labels in 3Dmol.js and zooms to the residue; the
hero ΔG/ΔΔG KPI follows the active target bundle. ESMFold custom folds run
via the NVIDIA NIM with a free ESM Atlas fallback (≤400 aa) when the account
lacks BioNeMo entitlement.

### 4.2 RFD4-Proteina client (`core/rfd4_client.py`)

Live de novo protein generation against NVIDIA's hosted NIM:

- **Endpoint:** `POST https://health.api.nvidia.com/v1/biology/ipd/rfd4-proteina/generative`
  with `task: "generation"` and an inline **annotated mmCIF** input
  (`input.format: "annotated_cif"`), `thinking_low` recycle strategy.
- **Tasks:** de novo monomer (poly-glycine noise template), EGFR binder
  (2ITY chain A held fixed + sampled contig + hotspot masks), BRAF binder
  (4MNE chain B). Lengths 30–160 aa (binders 40–100), diffusion steps 10–100.
- **Timeout & cache:** 75 s request timeout (`NVCF-POLL-SECONDS: 75`);
  successful responses cached by **SHA-1 of the payload for 24 h** under
  `data/cache/rfd4/` (git-ignored). Cache hits carry explicit provenance
  ("24h cache hit; provenance is a successful live NVIDIA NIM response").
- **Honest provenance:** live results are badged
  `Live NVIDIA RFD4-Proteina NIM`; on 403/429/timeout the client falls back
  to `data/presets/rfd4_designs.json` — real captured NIM responses (monomer,
  EGFR binder, BRAF binder mmCIF + sequences) — badged
  `Cached RFD4-Proteina Reference`. Live status is never fabricated.
- **Structural QC:** clash fraction, unreasonable-bond fraction, residue
  counts, and diffusion steps come from the NIM metrics payload, backed by a
  local whitespace-mmCIF QC scan (residue-centroid clash prefilter + bond
  geometry checks).

## 5. Drug safety & pharmacogenomics (Module 04)

- **FAERS telemetry:** OpenFDA `drug/event` REST — top MedDRA reactions,
  serious/non-serious split, and per-reaction **PRR** (proportional
  reporting ratio): PRR = observed ÷ expected, where
  expected = drug reports × (reaction background ÷ all FAERS reports);
  PRR ≥ 2.0 flags disproportionality. Every URL is SHA-1-hashed into a 24 h
  disk cache (~0 ms repeat views; stale entries served with a warning if
  OpenFDA later fails).
- **Curated DDI/PGx:** 30 drugs with substrate/inhibitor/inducer roles across
  CYP1A2/2C9/2C19/2D6/3A4/3A5; pairwise conflicts ranked high/moderate;
  CPIC level A/B alerts (e.g. CYP2C19–clopidogrel, CYP2C9/VKORC1–warfarin).
  Deliberately small and auditable — not a complete DDI database.

## 6. Free-LLM router (`core/llm_router.py`)

A **free-only** failover fleet — **39 zero-cost models** across three
providers, tried in order, never silently downgrading to a paid model:

| Provider | Free models | Policy |
|---|---|---|
| NVIDIA NIM | 12 | must appear in `data/presets/free_models.json` |
| TokenHarbor | 4 | IDs must end in `:free` |
| OneAIAPIKey | 23 | IDs must end in `:free` (serialised) |

Router behaviour (`LLM_*` env knobs): try the preferred model, then the rest
of that provider's free pool (`LLM_MAX_MODELS_PER_PROVIDER=0` = whole pool),
then move to the next provider — all inside a global deadline
(`LLM_DEADLINE_SECONDS=75`, per-attempt `LLM_TIMEOUT_SECONDS=20`,
`LLM_MAX_TOKENS=512`). Every LLM-backed response records provider, model,
and latency. If no model answers, deterministic local writers take over so
endpoints always return a grounded result.

## 7. BioAgent copilot (`core/bio_agent.py`, Cmd+J)

Context-aware, multi-turn assistant available on every studio route:

- **Protocol:** `POST /api/agent/chat` accepts the full `messages[]` history
  plus a live `context` object (route, active SMILES/name, target, metrics,
  drug list) published by each page via `frontend/src/lib/agentContext.ts`
  pub/sub. Deep links (`?smiles=`, `?preset=`, `?drugs=`) seed page state.
- **Six live tools:** `inspect_smiles`, `search_chembl`, `search_pubmed`,
  `query_openfda`, `check_ddi_pgx`, `get_mutation_preset` (legacy internal
  names kept behind aliases). Tool pills render **only** when a tool runs.
- **Action chips:** responses can carry clickable `actions[]` that navigate
  to a module and populate the workbench (SMILES, preset, or drug list).
- **Answer hygiene:** LLM output is post-processed to strip robotic
  Identity/Summary boilerplate and normalise LaTeX; citations (ChEMBL,
  RCSB, PMID, FAERS) are attached as links.

## 8. Browser & memory guardrails

BioForge is designed to stay fluid on modest hardware (4 GB-class client
machines and small free-tier sandboxes) by keeping the browser a thin
viewport:

- **All heavy compute is server-side:** RDKit rendering/filters, LightGBM +
  SHAP, Vina docking, contact geometry, mmCIF QC, PDF generation.
- **Payloads are text:** the browser receives JSON + PDB/SDF/mmCIF strings
  and one ~18–20 KB inline SVG per molecule — no cheminformatics WASM, no
  model weights, no structure databases client-side.
- **Presets are precomputed and cached in-process** (`data/presets/`
  bundles load once), and external-API responses use 24 h SHA-1 disk caches
  (OpenFDA, RFD4), so repeat views are ~0 ms.
- **Guardrailed responses:** inspect SVGs stay under a 30 KB cap; contact
  bundles serve an index first and full PDB/SDF only on demand.
- **Zero fake telemetry:** every displayed number traces to an engine, a
  dataset, or an API response — enforced by the Playwright audit suite
  (Section 9).

## 9. Verification

| Check | Result |
|---|---|
| `pytest -q` | **82 passed** (offline; externals mocked) |
| `npm run build` | pass (tsc + Vite) |
| Playwright `tests/e2e_v5_audit.py` | **7/7 checks** — zero fake telemetry; every control on all 4 labs clicked; multi-turn BioAgent; dual-theme × dual-viewport screenshots; 0 console errors |
| Playwright `tests/e2e_rfd4_audit.py` | RFD4 workbench in Carbon + Porcelain: live generation, `.CIF` download, 0 failed APIs |

## 10. Deployment

- **Primary:** `uvicorn api.main:app --host 0.0.0.0 --port 8000` — API +
  SPA on one public port. All RDKit/ADMET/docking/folding/LLM work stays on
  the server; the browser only renders.
- **Fallback:** the original Streamlit app (`app.py`, port 8501) shares the
  same `core/`/`ml/` engines.
- **Secrets:** never committed. Locally, `.env` (from `.env.example`,
  placeholders only); on InstaBox, Org Secrets arrive as proxy placeholders
  swapped by the outbound proxy for allow-listed hosts.
