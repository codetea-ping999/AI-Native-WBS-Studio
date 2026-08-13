# AI-Native WBS Studio

> AIが編集案を作り、人間が承認し、コードが検証するWBS。

AI-Native WBS Studio is an AI-assisted, Git-friendly WBS management application.

The project treats `wbs.md` as the Single Source of Truth and separates:

- **AI-assisted planning and review**
- **deterministic parsing, validation and aggregation**
- **human approval of proposed changes**
- **Git-based history and review**

## Core Principles

1. **WBS as Source of Truth** — `wbs.md` is authoritative; dashboards and exports are derived views.
2. **One row, one task** — totals and presentation-only rows are not mixed into task data.
3. **AI proposes, code validates** — LLMs suggest structure and changes; deterministic code validates and calculates.
4. **No silent AI writes** — AI changes are presented as Patch Proposals and require explicit Accept / Reject.
5. **Git-friendly by default** — changes should be reviewable through diffs, commits and Pull Requests.

## Documentation

- [Requirements / 要件定義](docs/requirements.md)
- [Basic Design / 基本設計](docs/basic-design.md)

## MVP Architecture

```text
Web UI (Next.js / React)
        |
        v
FastAPI Backend
        |
        +-- Parser / Serializer
        +-- Validator / Linter
        +-- Analytics
        +-- Diff / Patch Engine
        +-- AI Gateway
        |      +-- Ollama
        |      +-- OpenAI-compatible providers
        |
        +-- Git Adapter
        |
        v
      wbs.md
```

## Planned MVP

- Markdown WBS parsing and editing
- Deterministic WBS Lint
- Feature / Phase / Owner / Status analytics
- Feature × Phase matrix
- AI structural review
- Structured AI Patch Proposal
- Patch Dry Run + Impact Summary
- Accept / Reject workflow
- CSV / XLSX export
- `planlint` CLI
- GitHub Actions validation

## Design Reference

The initial concept is inspired by the Git-friendly, machine-readable WBS approach described in the following Qiita article:

- https://qiita.com/Tadataka_Takahashi/items/6be2bf42e6b9751accc8

The application extends that concept into an AI-native workflow where LLM suggestions, deterministic validation, human approval, and Git history are explicitly separated.

## Status

Current phase: **MVP implementation**

## Quick start

### Backend and CLI

```bash
python -m pip install -e ".[dev]"
planlint lint examples/sample-project/wbs.md
planlint summary examples/sample-project/wbs.md --json
planlint review examples/sample-project/wbs.md
planlint export examples/sample-project/wbs.md --format csv --output /tmp/wbs.csv
uvicorn planlint.api.main:app --reload
```

The API defaults to the `examples` project root. Set `WBS_PROJECT_ROOT` to use another local directory. AI review uses a deterministic mock provider by default; set `WBS_AI_PROVIDER=ollama` or `openai-compatible` to connect an OpenAI-compatible endpoint.
For a pinned local dependency set, use `python -m pip install -r requirements.lock` before installing the editable package.

### Web UI

```bash
cd apps/web
npm ci
npm run lint
npm run build
npm run dev
```

Start the API and Web UI in separate terminals, then open `http://localhost:3000`. Set `NEXT_PUBLIC_API_URL` in `apps/web/.env.local` when the API is not running at `http://127.0.0.1:8000/api/v1`.

The Next.js application is the single Web UI implementation. FastAPI serves the JSON API only. The UI reads and edits `wbs.md`, shows deterministic lint and analytics, runs AI review, previews structured patch impact, and requires explicit Accept/Reject before a proposal changes the file.

## Development harness

Development uses a small, evidence-driven loop: define the task contract, make the smallest change, run deterministic checks, inspect the diff, and record any remaining risk. [`AGENTS.md`](AGENTS.md) is the working agreement for people and coding agents; [`docs/development-harness.md`](docs/development-harness.md) explains the loop and its safety boundaries.

After installing dependencies, use the same verification entry point locally and in CI:

```bash
python scripts/verify.py --scope backend
python scripts/verify.py --scope web
python scripts/verify.py --scope all  # backend + web + git diff --check
```

For work that spans more than one short loop, start from [`docs/exec-plans/TEMPLATE.md`](docs/exec-plans/TEMPLATE.md). AI model calls remain outside required CI; the harness uses the deterministic mock provider.

## Implemented MVP surface

- `src/planlint`: deterministic parser, serializer, validator, analytics, patch engine, CSV/XLSX export, AI provider adapters, Git adapter
- `planlint`: `lint`, `summary`, `review`, and `export` commands with CI-friendly exit codes
- `src/planlint/api`: FastAPI project/WBS/lint/summary/export/AI proposal/Git endpoints
- `apps/web`: Next.js dashboard, inline WBS editor, lint panel, AI review, patch review, and Git diff view
- `tests`: parser, lint, analytics, patch, AI, CLI, and API flow coverage
- `.github/workflows/ci.yml`: Python tests/lint, sample WBS validation, and Web build gate
