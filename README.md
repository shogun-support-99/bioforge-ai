# BioForge AI

Computational biotech & disease-intelligence suite: hit-to-lead screening,
explainable disease triage, and 3D mutation-to-docking — running on a free
InstaBox machine with a 3-provider free LLM router.

## Stack

| Layer | Choice |
|---|---|
| Host | InstaBox free tier — 4 vCPU / 8 GiB / 20 GiB |
| Runtime | Python 3.11 (`~/biotech-env`) |
| Cheminformatics | RDKit, Meeko, AutoDock Vina, Open Babel |
| ML | PyTDC, scikit-learn, LightGBM, SHAP |
| UI | Streamlit + 3Dmol.js 3.0.0 WebGL |
| LLMs | NVIDIA NIM → TokenHarbor → OneAIAPIKey |

## Core engine (Prompt 2)

| File | Responsibility |
|---|---|
| `core/llm_router.py` | Ordered OpenAI-compatible failover; returns text + provider/model/latency + per-attempt errors. Key-free error redaction. |
| `core/bionemo_client.py` | SHA-1 disk cache; ESMFold NIM (20-AA filter, ≤1024 aa, CA pLDDT); DiffDock NIM; AutoDock Vina + Meeko CPU fallback. |
| `core/viewer_3dmol.py` | 3Dmol.js 3.0.0 CDN viewer, `#060913` canvas, pLDDT cartoon, ligand sticks, coral mutant highlight, HUD toggles. |
| `core/ui_theme.py` | HUD header, KPI/module cards, provider dots, cached telemetry, shared sidebar nav. |
| `app.py` | Mission Control with on-demand live diagnostics (5-token pings, toolchain, cache, disk). |

### Viewer defaults (laptop-RAM friendly)

* Cartoon + ligand sticks only — **no molecular surface on load** (surface is a HUD toggle).
* **Spin off** by default.
* One iframe per view; split-screen pages should stay to a single tab.
* All folding/docking/LLM work happens on `biotech-lab`; the browser receives only PDB/SDF text.

## Provider status

Checked live from `biotech-lab` (values never printed):

| Provider | State | Notes |
|---|---|---|
| NVIDIA NIM (LLM) | **works** | `nvidia/nemotron-3.5-bolt-e4b`, ~300 ms |
| OneAIAPIKey | **works** | `nvidia-deepseek-v4-1-flash:free`, ~0.8–1.3 s |
| TokenHarbor | key valid, **no plan/credits** | HTTP 402 on every model; top up or activate a plan |
| NVIDIA ESMFold | **not entitled** | 404 `Function not found for account`; enable BioNeMo on build.nvidia.com |
| NVIDIA DiffDock | **not entitled** | HTTP 500 even with NVIDIA's sample payload; Vina fallback is used |

The router keeps the required NVIDIA → TokenHarbor → OneAI order. A 402 from
TokenHarbor fails fast and falls through to OneAI. ESMFold/DiffDock failures
return structured errors plus a hint, and docking falls back to local Vina.

## Setup

```bash
cd ~/bioforge-ai
cp .env.example .env          # fill in locally; on InstaBox use Org Secrets
~/biotech-env/bin/pip install --no-cache-dir -r requirements.txt
~/biotech-env/bin/streamlit run app.py --server.port 8501 --server.address 0.0.0.0
```

Secrets are never committed. On InstaBox they arrive as `ibsec_...` proxy
placeholders and are swapped for real values by the outbound proxy. Each base
URL host must match the secret's allowed host:

* `integrate.api.nvidia.com`, `health.api.nvidia.com`
* `tokenharbor.ai`
* `api.oneaiapikey.com`

## Repository layout

```
app.py                 Mission Control + diagnostics
core/                  router, BioNeMo client, 3Dmol viewer, theme
ml/                    ADMET + disease models (Prompt 3)
pages/                 the three workflow screens
data/presets/          cached showcase structures
data/cache/            SHA-1 response cache (gitignored)
```

## Notes

* `py3dmol` installs the module `py3Dmol` (`import py3Dmol`).
* PyTDC pins `numpy<2` and `rdkit<2024.3.1`, hence Python 3.11.
* `requirements.txt` adds `gemmi` (Meeko) and `setuptools<81` (PyTDC's `pkg_resources`).
