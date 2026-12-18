# Contributing to BioForge AI

Thanks for your interest in BioForge AI — a full-stack computational drug
discovery studio (hit-to-lead screening, explainable disease triage, mutation
docking + de novo protein design, and drug-safety pharmacovigilance).

## Ground rules

- **No secrets, ever.** Never commit `.env`, API keys, tokens, or credentials.
  Local configuration lives in `.env` (copied from `.env.example`, which only
  ever contains `xxxx` placeholders).
- **Accurate results.** Every number the UI shows must come from a real
  engine, a real dataset, or a real API response. Runtime views must not use
  placeholder telemetry or mocked metrics.
- **Model policy.** LLM calls are allow-list based: every model ID must be
  on the allow-list before use (see `ARCHITECTURE.md`).
- **Keep the suite green.** `pytest -q` and `npm run build` must pass before
  a PR is merged; UI-affecting changes should also pass the Playwright audits.

## Development setup

### Backend (Python 3.11 + FastAPI)

```bash
git clone https://github.com/shogun-support-99/bioforge-ai.git
cd bioforge-ai
cp .env.example .env        # fill in your own API keys locally
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn api.main:app --host 0.0.0.0 --port 8000
```

### Frontend (React 18 + Vite + TypeScript)

```bash
cd frontend
npm install
npm run dev                 # http://localhost:5173 (proxies to the API)
npm run build               # production bundle served by FastAPI from dist/
```

## Verify before you push

```bash
python -m pytest -q                        # 132 backend tests (Rust ON)
BIOFORGE_DISABLE_RUST=1 python -m pytest -q  # 129 passed / 3 skipped (Python fallback)
cd frontend && npm run build               # type-check + production build
python tests/e2e_ui_audit.py              # Playwright: 102 checks — themes, stories, receipts, benchmark
python tests/e2e_cockpit_audit.py         # Playwright: 98 checks — palette, toolbar, layout, contrast
python tests/e2e_hero_audit.py            # Playwright: 52 checks — hero particle-cloud and WebGL disposal
```

Audits run against a live server (`http://localhost:8000` by default; override
with `BIOFORGE_URL`).

## How to contribute

1. **Bug reports** — use the bug-report issue template. Include the module
   (01–04 / RFD4 / BioAgent), theme, viewport, steps to reproduce, expected
   vs. actual behaviour, and relevant console/API errors.
2. **Feature requests** — use the feature-request template. Describe the
   problem first, then your proposed solution.
3. **Pull requests** — open a focused PR against `master`:
   - One concern per PR; describe what changed and why.
   - Add or update tests for behaviour changes (offline unit tests preferred;
     mock external APIs — OpenFDA, PubMed, hosted services — never call them in pytest).
   - Run the verification commands above and paste the results in the PR.
   - Keep the diff free of generated artifacts (`data/cache/`,
     `tests/audit_artifacts/`, `frontend/dist/` are all git-ignored).

## Repository etiquette

- One clean commit per logical change on `master` (squash fine).
- Reference issues (`Fixes #123`) when applicable.
- Be respectful and constructive — see the issue templates for structured
  reports. Research-demo disclaimer applies: predicted scores are
  computational hypotheses, not experimental measurements or medical advice.
