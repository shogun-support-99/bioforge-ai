# BioForge AI

Computational biotech & disease-intelligence suite: hit-to-lead screening,
explainable disease triage, 3D mutation-to-docking, and drug-safety
pharmacovigilance — running on a free InstaBox machine with a free-only,
3-provider LLM fleet.


## UI v2 — Dark Precision Studio

Primary interface: **https://8000-agreuhtr6h6pp5g7qutq4mdbg4.instabox.tech**

A single-page React studio served by FastAPI on one public HTTPS port. The v1
Streamlit app remains available on port 8501 as a fallback; `app.py`, `core/`,
`ml/`, and `data/presets/` were not modified.

### Routes

| Route | Screen | What it does |
|---|---|---|
| `/` | Landing | InstancedMesh DNA hero, verified metrics, three module cards, benchmark strip |
| `/studio/hit-to-lead` | Hit-to-Lead Lab | Server-rendered RDKit 2D workbench, 9 R-group edits, PAINS/Brenk/SA badges, 15 ranked EGFR analogs, QED×Tox21 scatter, docked 3Dmol viewer, free-LLM critique |
| `/studio/disease-triage` | Disease Triage | Six-slider rail, risk gauge, exact SHAP bars, PubMed evidence, cited LLM synthesis |
| `/studio/mutation-docking` | Contact Inspector | 3-target BRAF WT / BRAF V600E / Mpro contact table, clickable dashed cylinders, retained EGFR WT vs T790M model |
| `/studio/drug-safety` | Drug Safety | FAERS PRR bars, CYP450 cross-inhibition matrix, CPIC cards, free-LLM safety brief |
| all `/studio/*` | BioAgent drawer | ⌘J slide-over, 5 read-only tools, max 4 steps, trace pills, cited markdown |

### Architecture

    frontend/            React 18 + Vite + TypeScript + Tailwind CSS
      src/components/    HeroHelix3D (three/R3F), MolViewer3D (3Dmol 3.0.0), BioAgentDrawer, DossierExport, StudioShell
      src/pages/         Landing + four studio workspaces
      src/lib/api.ts     typed API client
    api/                 FastAPI wrapper (schemas + routes + SPA fallback)
    core/, ml/, data/    unchanged v1 science engine and presets
    app.py               unchanged v1 Streamlit Mission Control (fallback)

- Production: `uvicorn api.main:app --host 0.0.0.0 --port 8000`.
- `/api/*` is JSON; `/assets/*` is the hashed Vite bundle; every other path
  returns `frontend/dist/index.html` for client-side routing.
- All RDKit, ADMET, docking, folding, PubMed and LLM work stays on the remote
  machine. The browser only receives JSON, PDB and SDF text.
- Free-only model policy is unchanged (NVIDIA NIM → TokenHarbor → OneAIAPIKey).

### API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | CPU/RAM/disk, cache, 3 providers, 39 free models |
| GET | `/api/hit-to-lead/preset` | EGFR showcase bundle + seed metrics + 2ITY PDB |
| POST | `/api/hit-to-lead/run` | ChEMBL → RDKit analogs → ADMET → rank → Vina |
| POST | `/api/hit-to-lead/dock` | Dock a selected analog |
| POST | `/api/hit-to-lead/inspect` | Dark RDKit SVG + PAINS/Brenk/SA + ADMET for one ligand edit (< 300 ms warm) |
| POST | `/api/hit-to-lead/critique` | Free-LLM medicinal-chemistry review |
| POST | `/api/disease-triage/predict` | LightGBM risk + SHAP + PubMed + cited LLM |
| GET | `/api/mutation-docking/preset` | WT/T790M bundle + both PDBs |
| POST | `/api/mutation-docking/fold` | ESMFold WT + mutant + optional docking |
| POST | `/api/mutation-docking/analyze` | Free-LLM resistance mechanism |
| GET | `/api/contacts/presets` | 3-target contact index (no PDB payloads) |
| GET | `/api/contacts/preset/{key}` | Full PDB + ligand SDF + drawable contact rows |
| GET | `/api/safety/presets` | 4 case presets, 30-drug formulary, enzyme order, cache stats |
| GET | `/api/safety/openfda/{drug}` | Cached FAERS top reactions, serious split, per-event PRR |
| POST | `/api/safety/interactions` | CYP450 matrix + pairwise conflicts, CPIC alerts, optional LLM brief |
| POST | `/api/agent/chat` | Bounded 4-step BioAgent trace + cited markdown synthesis |
| POST | `/api/export/dossier` | 2-page ReportLab PDF dossier or SDF/PDB/CSV artifact from the current lab state |

## v3 — Drug Safety (Prompt 1)

Module 04 adds a pharmacovigilance workspace without touching the v2 engines:
<code>core/openfda_client.py</code>, <code>core/pgx_knowledge.py</code>,
<code>/api/safety/*</code>, and <code>frontend/src/pages/DrugSafetyPage.tsx</code>.

### Data path

- **FAERS** — OpenFDA <code>drug/event</code> REST. For one drug we resolve the
  top 10 MedDRA reactions, total reports, the serious/non-serious split, the
  full FAERS background count, and each reaction's background total. PRR =
  observed ÷ expected, where expected = drug reports × (reaction total ÷ all
  FAERS reports). PRR ≥ 2.0 is flagged as a disproportionality signal.
- **Cache** — every OpenFDA URL is SHA-1 hashed and cached for 24 h under
  <code>data/cache/openfda/</code> (git-ignored). Repeat views answer in ~0 ms;
  stale entries are served with a warning if OpenFDA later fails.
- **Curated DDI/PGx** — 30 drugs with CYP1A2/2C9/2C19/2D6/3A4/3A5 substrate,
  inhibitor, and inducer roles; pairwise conflicts ranked high/moderate; CPIC
  level A/B cards for CYP2C19-clopidogrel, CYP2C9/VKORC1-warfarin,
  CYP2D6-metoprolol, SLCO1B1-simvastatin, and others.
- **AI synthesis** — optional free-LLM narrative grounded only on the curated
  matrix and CPIC findings, with provider, model, and latency metadata.

The knowledge base is deliberately small and auditable, not a complete DDI
database. FAERS PRR is a disproportionality statistic, not proof of causation;
the page and API responses repeat that disclaimer.

### v3 verification

| Check | Result |
|---|---|
| <code>pytest -q</code> | **26 passed** (12 v2 + 10 safety + 4 inspect, OpenFDA mocked) |
| <code>npm run build</code> | pass, 2,289 modules |
| Live routes at 1440×900 | landing + all 4 studio modules, 0 console errors |
| Live FAERS | clopidogrel 220,208 reports, 81.9% serious; cold 3.7 s, warm 0.0 s |
| Live CYP450/CPIC | 5-drug preset → 3 high + 1 moderate conflict, 4 CPIC alerts |
| Live free-LLM brief | NVIDIA NIM, ~1.5 s, grounded on curated data |
| ⌘K palette | 01 // … 04 // Drug Safety plus a clopidogrel safety preset |

## v3 — R-Group Workbench (Prompt 2)

Module 01 gains a live medicinal-chemistry workbench without shipping any
cheminformatics WASM to the browser. <code>core/chem_utils.py</code> renders a
dark <code>MolDraw2DSVG</code> on the server, runs RDKit PAINS + Brenk
<code>FilterCatalog</code> alerts, calculates the SA score
(<code>RDContrib/SA_Score</code>), and applies nine deterministic R-group edits
(+F, +CF3, +OH, +CH3, N-Me, +OMe, +Et, +Cl, +CN). <code>Mol2DCard.tsx</code>
shows the SVG, modifier chips, liability badges and live ADMET values; clicking
any candidate row or chip calls <code>POST /api/hit-to-lead/inspect</code> and
recomputes everything server-side.

- **Performance** — warm inspect calls return in 13–23 ms; the SVG is typically
  18–20 KB and stays below the 30 KB guardrail.
- **Zero client-side RDKit** — the response is a JSON string plus an inline SVG,
  never a WASM bundle.
- **Pareto status** — LEAD / VIABLE / MODERATE / LIABILITY is derived from QED,
  Tox21, SA and PAINS; hERG remains a separate predicted liability.

### v3 Prompt 2 verification

| Check | Result |
|---|---|
| <code>pytest -q</code> | **26 passed** (12 v2 + 10 safety + 4 inspect) |
| <code>npm run build</code> | pass, 2,290 modules |
| Live 1440×900 | workbench SVG, chips, ranking table, 0 console errors, 0 failed requests |
| Live R-group edit | +F changed the SVG and kept the chip active; round-trip 20 ms |
| Live PAINS/Brenk | catechol → PAINS <code>catechol_A(92)</code> + Brenk <code>catechol</code> |

## v3 — Contact Inspector (Prompt 3)

Module 03 gains a 3-target contact inspector built on cached RCSB coordinates:
BRAF WT (4MNE), BRAF V600E + Vemurafenib (3OG7), and SARS-CoV-2 Mpro +
Nirmatrelvir (7VH8). <code>core/contact_analyzer.py</code> classifies one closest
contact per residue: H-bond (N/O ≤ 3.5 Å), hydrophobic (C–C ≤ 4.0 Å), covalent
(C–S ≤ 2.05 Å, the Nirmatrelvir nitrile warhead), and clash (&lt; 2.5 Å).
<code>scripts/build_contact_presets.py</code> precomputes the bundles;
<code>GET /api/contacts/presets</code> serves the index and
<code>GET /api/contacts/preset/{key}</code> serves the PDB/SDF/contact rows on
demand. <code>ContactTable.tsx</code> filters the rows, and every click passes
the two atomic coordinates to <code>MolViewer3D</code>, which draws dashed cyan
cylinders for the top five contacts, an Å label, and a zoom to the selected
residue.

- **BRAF WT** — 4MNE chain B. The 4MNE ligand 573 binds MEK1, so Vemurafenib was
  docked into the WT ATP site (Vina −8.71 kcal/mol) for a matched comparison
  (Cys532, Gln530, Asn580).
- **BRAF V600E** — 3OG7 co-crystal ligand 032 (Vemurafenib); DFG Gly596/Asp594
  and hinge Cys532 contacts are surfaced.
- **Mpro** — 7VH8 co-crystal ligand 4WI (Nirmatrelvir); the Cys145–nitrile bond
  is surfaced as a **covalent** contact, not a steric clash.
- The v2 EGFR WT/T790M viewers and ESMFold drawer remain below the inspector.

### v3 Prompt 3 verification

| Check | Result |
|---|---|
| <code>pytest -q</code> | **32 passed** (12 v2 + 10 safety + 4 inspect + 6 contact) |
| <code>npm run build</code> | pass, 2,291 modules |
| Live 1440×900 | 3 target tabs, 11/16/16 contact rows, 0 console errors, 0 failed requests |
| Live cylinder/zoom | row click selects CYS532, draws dashed cyan cylinders and Å labels |
| Live target switch | BRAF WT → BRAF V600E → Mpro with correct PDB IDs and contact counts |
| Live covalent | Mpro filter shows 1 covalent Cys145 SG···C contact at 1.81 Å |

## v3 — BioAgent Copilot (Prompt 4)

Every studio screen now exposes a persistent right-side BioAgent drawer,
opened from the top-bar button or `⌘J`. `core/bio_agent.py` exposes five
read-only tools to the free-LLM router — `lookup_chembl`, `score_molecule`,
`search_pubmed`, `query_openfda` and `compare_mutation_preset` — and
caps the loop at **four tool calls**. The planner returns strict JSON; if no
free model is reachable or the JSON is malformed, a deterministic keyword
planner and a local markdown writer take over, so the endpoint always returns
a grounded trace.

- **Trace** — each step records tool, sanitized args, latency, status, compact
  summary and citation ids. `BioAgentDrawer.tsx` renders collapsible pills and
  lets a row expand to the exact args and observation.
- **Citations** — ChEMBL target cards, RCSB PDB entries, PubMed PMIDs, the
  openFDA FAERS endpoint and RDKit docs become `C1`-style links. The synthesis
  prompt is restricted to the observations and must cite them inline.
- **Starters** — three route-specific one-click prompts (Hit-to-Lead, Contact
  Inspector, Drug Safety, Disease Triage); the drawer keeps its conversation
  when the researcher moves between studio routes.
- **API** — `POST /api/agent/chat` accepts `message`, up to 8 history rows
  and the current `route`; it returns `steps`, `citations`, `suggestions`,
  `planner`, `llm` metadata and the markdown `answer`.

### v3 Prompt 4 verification

| Check | Result |
|---|---|
| `pytest -q` | **40 passed** (12 v2 + 10 safety + 4 inspect + 6 contact + 8 agent) |
| `npm run build` | pass, 2,292 modules |
| Live 1440×900 | drawer opens from the top bar and via Ctrl/⌘J; 3 route starters; 0 console errors; 0 failed requests |
| Live BRAF query | 1 tool, 2 RCSB citations, LLM-routed, 3.7 s total |
| Live aspirin query | RDKit ADMET tool, 1 citation, 180.16 MW, 2.3 s total |
| Live trace | collapsible pills expose `target=BRAF` and the 11→16 contact summary |
| Live state | conversation survives mutation-docking → hit-to-lead navigation |
| Offline fallback | 8 agent tests exercise heuristic routing, 4-step cap, citations and the no-LLM synthesis |

## v3 — Lab Dossier Export (Prompt 5)

Every studio top bar now has an **Export** menu that sends the current lab
state to FastAPI and streams a deterministic **2-page PDF dossier** plus the
raw scientific artifacts. All rendering is server-side: ReportLab for the PDF,
RDKit for SDF/PDB assembly, and section-aware CSV writers with spreadsheet
formula sanitization. No chemistry or PDF code runs in the browser.

- **PDF** — page 1 carries run metadata, the executive summary, key metrics,
  primary observations, the AI/analytical synthesis and the primary table.
  Page 2 carries the detailed contact/SHAP/screening tables, methods,
  provenance, references and the limitations box. Pagination is drawn directly
  on a ReportLab canvas, so every payload is exactly two pages.
- **Artifacts** — Hit-to-Lead exports PDF/SDF/CSV; Disease Triage PDF/CSV;
  Contact Inspector PDF/PDB/SDF/CSV; Drug Safety PDF/CSV. The docking PDB is an
  aligned complex (`protein_pdb` + ligand as `HETATM` chain L) ready for
  PyMOL/ChimeraX; SDF prefers docked poses and falls back to the selected
  SMILES through RDKit.
- **API** — `POST /api/export/dossier` accepts `lab`, `format`, optional
  `title` and a bounded `context` object, then returns bytes with
  `Content-Disposition`, `Cache-Control: no-store` and `nosniff`. Unsupported
  lab/format pairs return **422**. Context is capped at 8 MB.
- **UI** — `DossierExport.tsx` is a dismissible menu with per-format download
  states and inline errors. It is disabled until the lab has a live result.

### v3 Prompt 5 verification

| Check | Result |
|---|---|
| `pytest -q` | **61 passed** (12 v2 + 10 safety + 4 inspect + 6 contact + 8 agent + 21 dossier) |
| `npm run build` | pass, 2,293 modules |
| Live 1440×900 | 5 routes + BioAgent drawer, 0 console errors, 0 failed requests, 0 API errors |
| Live downloads | 11/11 formats returned 200: H2L PDF/SDF/CSV, triage PDF/CSV, docking PDF/PDB/SDF/CSV, safety PDF/CSV |
| PDF pagination | 2 pages for all four labs, including empty-context fallbacks |
| Artifact validity | RDKit parses the ligand SDF; PDB contains protein `ATOM` + ligand `HETATM` + `END` |
| Guards | SDF/PDB unsupported pairs → 422; unknown lab/format → 422; oversized context rejected |

## v3 — Strict E2E Audit (final)

Final cross-viewport audit at 1440×900 and 390×844, plus one live interaction
per v3 feature. Three defects were found and fixed before release:

- **Mobile overflow** — the Hit-to-Lead action cluster and the Contact Inspector
  tab list exceeded the 390px viewport; both now wrap. The collapsed top-bar
  icon buttons also gained `aria-label`/`aria-expanded`, so BioAgent is reachable
  by name on mobile.
- **BioAgent duplicate calls** — the planner emitted `BRAF` and `braf` as two
  tool calls. `_call_key` now normalizes target/drug/query case for dedupe while
  keeping SMILES byte-exact, so chemistry case is never collapsed.
- **BioAgent citations** — synthesis now receives each observation's own
  `citation_ids`, so BRAF claims cite RCSB (C2/C3) instead of the RDKit source.
  Stray LaTeX (`$\rightarrow$`, `$\approx$`) is normalized to Unicode because
  the drawer renders GitHub-flavored markdown only.

| Check | Result |
|---|---|
| `pytest -q` | **65 passed** (12 v2 + 10 safety + 4 inspect + 6 contact + 12 agent + 21 dossier) |
| `npm run build` | pass |
| Route matrix | 5 routes × 2 viewports = 10/10, no horizontal overflow, no "Chai" placeholder text |
| Console / network | **0 console errors, 0 failed requests, 0 HTTP ≥400** across the full matrix |
| Cmd+J drawer | opens on every studio route at both sizes; desktop 460px panel, mobile full-width sheet |
| R-group chip | +F changed the server SVG (19,031 → 19,553 chars) and SA 2.4 → 2.7; server compute **~22 ms** |
| Latency note | the public InstaBox ingress adds ~650 ms per call; local FastAPI wall time stays under 30 ms |
| 3-target switch | BRAF WT 11 → V600E 16 → Mpro 16 contacts; Mpro reports 1 covalent contact |
| 3D contact row | CYS145 row click sets selection, draws dashed cyan cylinders and Å labels |
| Live multi-tool agent | 2 distinct tools (`score_molecule` + `compare_mutation_preset`), 3 sources, correct per-step citations, no LaTeX |
| Live exports | PDF 35,568 bytes starting `%PDF-1.4`; SDF 11,220 bytes; CSV 2,261 bytes; all HTTP 200 |
| Secrets | no tracked keys/tokens; `.env.example` contains `xxxx` placeholders only; `.env` ignored |
| Regression coverage | +4 agent tests for case dedupe, per-step citation payloads and LaTeX normalization |

### Build and run (remote only)

    cd ~/bioforge-ai
    source ~/biotech-env/bin/activate
    pip install -r api/requirements.txt
    cd frontend && npm install && npm run build && cd ..
    uvicorn api.main:app --host 0.0.0.0 --port 8000
    # publish on InstaBox:
    instabox-port publish 8000 --public --name "BioForge AI v2" --json
    # API tests:
    pytest -q

### v2 verification

| Check | Result |
|---|---|
| `pytest tests/test_api.py -q` | **12 passed** (every route, external calls mocked) |
| `npm run build` (tsc + Vite) | pass, 2,288 modules |
| Playwright at 1440×900, all 4 routes | **0 console errors, 0 page errors, 0 failed requests** |
| Three.js hero on studio entry | unmounts; hero node absent, no WebGL errors |
| Studio data | 15 analogs, 6 SHAP bars, 4 PubMed citations, 2 structures, fold drawer, ⌘K palette |
| Live free-LLM actions | NIM answered all three endpoints in 2.1–2.7 s |
| Secret scan | no live keys; `.env.example` holds only x-placeholders |
| Snapshot | `bioforge-ui-v2` |

## v1 Streamlit fallback

**https://8501-agreuhtr6h6pp5g7qutq4mdbg4.instabox.tech**

The original Streamlit app remains live on port 8501 while the v2 studio is the
primary interface. Running on the free InstaBox sandbox (4 vCPU / 8 GiB). Nothing is installed
locally and no API key is needed in the browser: analog generation, ADMET
scoring, docking, folding and every LLM call execute on the remote machine.
The link is live while the sandbox is running.

### 60-second tour

1. **Mission Control** — press *Run live diagnostics* to ping all three free
   providers, check the toolchain, cache and disk.
2. **Hit-to-Lead Lab** — the EGFR/gefitinib showcase is preloaded: 15 ranked
   analogs, Tox21/hERG predictions, a 3Dmol.js pose, and a free-LLM critique.
3. **Disease Triage** — move the six clinical sliders, then generate a cited
   explanation grounded in PubMed abstracts.
4. **Mutation Docking** — the WT vs T790M preset renders two linked 3D
   viewers, delta telemetry, gatekeeper contacts, and a resistance summary.

## Stack

| Layer | Choice |
|---|---|
| Host | InstaBox free tier — 4 vCPU / 8 GiB / 20 GiB |
| Runtime | Python 3.11 (`~/biotech-env`) |
| Cheminformatics | RDKit, Meeko, AutoDock Vina, Open Babel |
| ML | PyTDC, scikit-learn, LightGBM, SHAP |
| UI v2 | React 18 + Vite + TypeScript + Tailwind + Three.js + 3Dmol.js 3.0.0 |
| API | FastAPI + Uvicorn, one public port (8000) |
| UI v1 | Streamlit + 3Dmol.js 3.0.0 WebGL (fallback, port 8501) |
| LLMs | NVIDIA NIM → TokenHarbor → OneAIAPIKey (39 free models) |

## Modules

| File | Responsibility |
|---|---|
| `core/chem_utils.py` | RDKit single-edit analog enumeration, sanitisation/canonicalisation, Lipinski Rule-of-5, QED, composite lead ranking. |
| `core/bio_apis.py` | ChEMBL target + IC50 context, PubMed E-utilities, RCSB PDB fetch; namespaced disk cache with stale-fallback. |
| `core/contact_analyzer.py` | One closest H-bond / hydrophobic / covalent / clash contact per residue with drawable atomic coordinates. |
| `core/bio_agent.py` | Bounded 4-step tool loop with free-LLM routing, deterministic fallback, trace and citations. |
| `ml/admet_scorer.py` | TDC Tox21 (12 assays) + hERG LightGBM on Morgan FP + descriptors; transparent structural-alert fallback. |
| `ml/disease_models.py` | Cardiovascular / diabetes LightGBM + exact SHAP TreeExplainer drivers; synthetic cohort. |
| `pages/1_Hit_to_Lead.py` | EGFR / Gefitinib inputs, ranked analog table, QED×Tox21 scatter, 2ITY pocket docking in 3Dmol.js, LLM critique. |
| `pages/2_Disease_Triage.py` | Six clinical sliders, semicircular risk gauge, SHAP bars, PubMed grounding, cited LLM explanation. |
| `pages/3_Mutation_Docking.py` | WT vs T790M side-by-side docking, delta telemetry, gatekeeper contacts, ESMFold/ESM Atlas custom folding, LLM resistance summary. |

### Measured demo metrics

| Model | Metric |
|---|---|
| Tox21 (12-assay mean) | ROC-AUC **0.818** |
| hERG | ROC-AUC **0.868** |
| Cardiovascular (synthetic) | ROC-AUC **0.764** |
| Diabetes (synthetic) | ROC-AUC **0.718** |
| Gefitinib → 2ITY ATP pocket | Vina **−7.78 kcal/mol** |
| Top analog BF-06 | Vina **−7.91 kcal/mol** |
| Gefitinib WT → T790M | Vina **−7.78 → −7.14 kcal/mol** (Δ +0.64, weaker) |

## Core engine (Prompt 2)

| File | Responsibility |
|---|---|
| `core/llm_router.py` | Ordered OpenAI-compatible failover across the whole free pool; returns text + provider/model/latency + per-attempt trace. Key-free error redaction. |
| `core/bionemo_client.py` | SHA-1 disk cache; ESMFold NIM (20-AA filter, ≤1024 aa, CA pLDDT) with free ESM Atlas fallback (≤400 aa); DiffDock NIM; AutoDock Vina + Meeko CPU fallback. |
| `core/viewer_3dmol.py` | 3Dmol.js 3.0.0 CDN viewer, `#060913` canvas, pLDDT cartoon, ligand sticks, coral mutant highlight, HUD toggles. |
| `core/ui_theme.py` | HUD header, KPI/module cards, provider dots, cached telemetry, shared sidebar nav, dark Plotly theme. |
| `app.py` | Mission Control with on-demand live diagnostics (5-token pings, toolchain, cache, disk). |

### Viewer defaults (laptop-RAM friendly)

* Cartoon + ligand sticks only — **no molecular surface on load** (surface is a HUD toggle).
* **Spin off** by default.
* One iframe per view; split-screen pages should stay to a single tab.
* All folding/docking/LLM work happens on `biotech-lab`; the browser receives only PDB/SDF text.

## Free-model fleet

Discovered live from each provider's `/v1/models` and probed with a 12-token
completion; the catalog is `data/presets/free_models.json` (policy:
`free-only`).

| Provider | Free models | Notes |
|---|---|---|
| NVIDIA NIM | 12 | `nvidia/nemotron-3.5-bolt-e4b` default, ~0.2–0.7 s |
| TokenHarbor | 4 | only `:free` IDs; paid IDs return HTTP 402 |
| OneAIAPIKey | 23 | `:free` only; **one request at a time** (free lane) |
| **Total** | **39** | router tries the whole pool in order |

The router rejects any override that is not in the free catalog (or does not
end in `:free`) and logs a warning instead of calling a paid model. OneAI calls
are sequential because parallel requests return HTTP 429. All calls return
redacted errors; key values are never logged or rendered.

## Provider status

Checked live from `biotech-lab` (values never printed):

| Provider | State | Notes |
|---|---|---|
| NVIDIA NIM (LLM) | **works** | 12 free chat models |
| TokenHarbor (LLM) | **works — free lane** | 4 `:free` models; paid models 402 (no plan) |
| OneAIAPIKey (LLM) | **works** | 23 `:free` models, serialised |
| NVIDIA ESMFold | **not entitled** | 404 `Function not found for account`; the free public ESM Atlas fallback works (≤400 aa) |
| NVIDIA DiffDock | **not entitled** | HTTP 500 even with NVIDIA's sample payload; Vina fallback is used |

## Verification

| Check | Result |
|---|---|
| <code>python -m compileall app.py core ml pages</code> | pass |
| Streamlit <code>AppTest</code> — home + all three pages, incl. navigation round-trips | 0 exceptions, 0 <code>st.error</code> |
| Live Playwright pass at 1440×900 over the HTTPS proxy | all four titles correct, 0 <code>stException</code>, no tracebacks, no raw HTML |
| Live free-LLM actions | NVIDIA NIM answered in 2.0–2.5 s on all three pages |
| Secret scan (<code>nvapi-*</code>, <code>sk-*</code>, <code>ibp_*</code>, <code>ghp_*</code>) | no matches |
| <code>.env</code>, <code>data/cache/</code>, <code>data/tdc/</code>, <code>__pycache__</code> | absent from git |

Snapshots: <code>bioforge-base-v1</code> (clean stack), <code>bioforge-live-v1</code> (Streamlit demo-ready), and <code>bioforge-ui-v2</code> (single-port React studio).

## Showcase presets

`data/presets/` ships everything needed for an instant first paint:

* `2ity.pdb` — EGFR kinase domain with gefitinib (IRE) co-crystal ligand.
* `hit_to_lead_demo.json` — 15 ranked analogs, ChEMBL context, ADMET scores, and both docked poses.
* `admet_*.txt` + `admet_models.json` — 12 Tox21 boosters + hERG booster and metrics.
* `disease_cvd.txt` / `disease_diabetes.txt` + `disease_models.json` — risk boosters, feature metadata, AUCs.
* `free_models.json` — free-model catalog used by the router.
* `egfr_t790m.pdb` — T790M coordinates from 3UG2 aligned to 2ITY (unrelated G719S reverted).
* `mutation_docking_demo.json` — paired WT/T790M poses, delta telemetry and gatekeeper contacts.
* `egfr_kinase_sequence.txt` — 169-aa EGFR fragment used by the custom fold demo.

## Setup

```bash
cd ~/bioforge-ai
cp .env.example .env          # fill in locally; on InstaBox use Org Secrets
uv pip install --python ~/biotech-env/bin/python --no-cache -r requirements.txt
~/biotech-env/bin/streamlit run app.py --server.port 8501 --server.address 0.0.0.0 --server.headless true --server.enableCORS false --server.enableXsrfProtection false
```

The CORS/XSRF flags are required only because the InstaBox HTTPS proxy terminates
TLS in front of Streamlit's WebSocket. On a normal host, omit them.

To expose the port from inside the sandbox:

~~~bash
instabox-port publish 8501 --public --name "BioForge AI" --json
~~~

Secrets are never committed. On InstaBox they arrive as `ibsec_...` proxy
placeholders and are swapped for real values by the outbound proxy. Each base
URL host must match the secret's allowed host:

* `integrate.api.nvidia.com`, `health.api.nvidia.com`
* `tokenharbor.ai`
* `api.oneaiapikey.com`

## Repository layout

```
app.py                 Mission Control + diagnostics
core/                  router, BioNeMo client, 3Dmol viewer, theme, chem/bio APIs
ml/                    ADMET + disease models with SHAP
pages/                 the three workflow screens
data/presets/          cached structures, boosters, demo bundles, free-model catalog
data/cache/            SHA-1 response cache (gitignored)
data/tdc/              raw PyTDC downloads (gitignored)
```

## Notes

* `py3dmol` installs the module `py3Dmol` (`import py3Dmol`).
* PyTDC pins `numpy<2` and `rdkit<2024.3.1`, hence Python 3.11.
* `pyarrow==17.0.0` is pinned because newer wheels require NumPy 2; Streamlit
  tables need a NumPy-1.26-compatible build.
* `requirements.txt` adds `gemmi` (Meeko) and `setuptools<81` (PyTDC's `pkg_resources`).
* The T790M preset is a controlled comparison: 3UG2 aligned to 2ITY at 1.06 Å CA-RMSD; the unrelated G719S was reverted to glycine.
* ESMFold NIM requires BioNeMo entitlement; `fold_sequence_esmfold` automatically falls back to the free public ESM Atlas service (≤400 aa).
* Research demo only — predicted toxicity, risk and docking scores are
  computational hypotheses, not experimental measurements or medical advice.
