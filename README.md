# BioForge AI

Computational biotech & disease-intelligence suite: hit-to-lead screening,
explainable disease triage, and 3D mutation-to-docking — running on a free
InstaBox machine with a free-only, 3-provider LLM fleet.

## Live demo

**https://8501-agreuhtr6h6pp5g7qutq4mdbg4.instabox.tech**

Running on the free InstaBox sandbox (4 vCPU / 8 GiB). Nothing is installed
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
| UI | Streamlit + 3Dmol.js 3.0.0 WebGL |
| LLMs | NVIDIA NIM → TokenHarbor → OneAIAPIKey (39 free models) |

## Modules

| File | Responsibility |
|---|---|
| `core/chem_utils.py` | RDKit single-edit analog enumeration, sanitisation/canonicalisation, Lipinski Rule-of-5, QED, composite lead ranking. |
| `core/bio_apis.py` | ChEMBL target + IC50 context, PubMed E-utilities, RCSB PDB fetch; namespaced disk cache with stale-fallback. |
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

Snapshots: <code>bioforge-base-v1</code> (clean stack) and <code>bioforge-live-v1</code> (demo-ready).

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
