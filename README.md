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

Current phase: **Requirements & Basic Design**

Next implementation milestone: **Deterministic Core** (`WbsTask`, Parser, Serializer, Validator, Analytics, CLI).
