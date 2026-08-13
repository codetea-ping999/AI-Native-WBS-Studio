# AI-Native WBS Studio — 基本設計

## 1. 目的

本書は、`docs/requirements.md` で定義した要件を実現するためのMVP基本設計を定義する。

設計上の中心思想は以下である。

> AIは提案する。人間は承認する。コードは検証する。Gitは履歴を残す。

---

## 2. システム全体構成

```text
┌───────────────────────────────────────────────┐
│                  Web Frontend                 │
│         Next.js / React / TypeScript          │
│                                               │
│  WBS Editor  Dashboard  AI Review  Diff View │
└──────────────────────┬────────────────────────┘
                       │ REST/JSON
                       ▼
┌───────────────────────────────────────────────┐
│                  FastAPI API                  │
│                                               │
│ Project / WBS / Lint / Analytics / AI / Git  │
└───────┬──────────┬───────────┬─────────┬──────┘
        │          │           │         │
        ▼          ▼           ▼         ▼
     Parser     Validator   Analytics  AI Gateway
        │          │           │         │
        └──────┬───┴──────┬────┘         ▼
               │          │       Provider Adapter
               ▼          ▼        ├─ Ollama
             wbs.md      Export     ├─ OpenAI-compatible
               │                   └─ future providers
               ▼
              Git
```

---

## 3. 技術スタック

### Frontend

- Next.js
- React
- TypeScript
- Reactのclient component
- `globals.css` による軽量なスタイリング
- 標準HTML tableによるWBS編集

### Backend

- Python 3.11+
- FastAPI
- Pydantic v2
- Uvicorn

### Core

- Markdown Table Parser
- Python標準ライブラリ中心のValidator / Aggregator
- Git CLIまたはPython Git adapter

### AI

初期実装はAdapter方式とする。

候補:
- Ollama
- OpenAI-compatible endpoint
- OpenAI API

### Test

- pytest
- TypeScript compiler check
- Next.js production build
- Browser smoke test（ローカルMVP受入時）

### CI

- GitHub Actions

---

## 4. リポジトリ構成

```text
AI-Native-WBS-Studio/
├─ README.md
├─ docs/
│  ├─ requirements.md
│  ├─ basic-design.md
│  └─ adr/
│
├─ examples/
│  └─ sample-project/
│     ├─ project.yaml
│     └─ wbs.md
│
├─ apps/
│  └─ web/
│     ├─ app/
│     │  ├─ page.tsx
│     │  ├─ layout.tsx
│     │  └─ globals.css
│     ├─ package.json
│     └─ package-lock.json
│
├─ src/
│  └─ planlint/
│     ├─ api/
│     ├─ parser.py
│     ├─ serializer.py
│     ├─ validator.py
│     ├─ analytics.py
│     ├─ patches.py
│     ├─ exporter.py
│     ├─ ai.py
│     ├─ git_adapter.py
│     └─ models.py
│
├─ tests/
│  ├─ test_parser_validator.py
│  ├─ test_analytics_patches.py
│  ├─ test_ai.py
│  ├─ test_cli.py
│  └─ test_api.py
│
├─ .github/
│  └─ workflows/
│     └─ ci.yml
│
├─ pyproject.toml
├─ requirements.lock
└─ .env.example
```

### 4.1 モジュール境界

`src/planlint` のParser、Validator、Analytics、Patch、ExportはWeb UIやFastAPIに依存しないCore Libraryとする。

これにより以下を同一実装で利用できる。

- Web API
- CLI
- GitHub Actions
- 将来のVS Code Extension

---

## 5. データ設計

## 5.1 WBS正本

WBS正本は `wbs.md` とする。

例:

```markdown
| id | feature | phase | task | owner | estimate | actual | status | note |
|---|---|---|---|---|---:|---:|---|---|
| T-001 | Auth | requirement | Login requirements | alice | 1 | 1 | done | |
| T-002 | Auth | design | Login API design | bob | 2 | 1 | doing | |
| T-003 | Auth | implementation | Login API | bob | 4 | 0 | todo | |
```

### 5.2 内部モデル

```python
class WbsTask(BaseModel):
    id: str
    feature: str
    phase: str
    task: str
    owner: str | None = None
    estimate: float
    actual: float = 0
    status: Literal["todo", "doing", "done", "blocked"]
    note: str | None = None
```

### 5.3 Project Config

`project.yaml`

```yaml
name: Sample Project
wbs: wbs.md

phases:
  - requirement
  - design
  - implementation
  - test
  - release

statuses:
  - todo
  - doing
  - done
  - blocked

lint:
  large_task_threshold: 10
  require_test_phase: true
```

---

## 6. Parser設計

### 6.1 責務

ParserはMarkdown Tableを `WbsTask[]` に変換する。

Parserではビジネス判断を行わず、構文上の変換に限定する。

### 6.2 処理フロー

```text
wbs.md
  ↓
Read text
  ↓
Locate table header
  ↓
Parse columns
  ↓
Parse rows
  ↓
Normalize escaped values
  ↓
RawTask[]
  ↓
Pydantic validation
  ↓
WbsTask[]
```

### 6.3 Parser Error

```json
{
  "code": "WBS_PARSE_ERROR",
  "line": 12,
  "column": "estimate",
  "message": "estimate must be numeric"
}
```

---

## 7. Validator / Linter設計

### 7.1 基本方針

Lintは**決定論的処理**とし、LLMを使用しない。

### 7.2 Rule Interface

```python
class LintRule(Protocol):
    code: str

    def check(
        self,
        tasks: list[WbsTask],
        config: ProjectConfig,
    ) -> list[LintFinding]: ...
```

### 7.3 Finding

```json
{
  "code": "DUPLICATE_TASK_ID",
  "severity": "error",
  "task_ids": ["T-003"],
  "message": "Task ID T-003 is duplicated"
}
```

### 7.4 初期Lint Rule

| Code | 内容 | Severity |
|---|---|---|
| DUPLICATE_TASK_ID | ID重複 | error |
| REQUIRED_FIELD_MISSING | 必須値不足 | error |
| INVALID_NUMBER | 数値不正 | error |
| INVALID_STATUS | status不正 | error |
| UNKNOWN_PHASE | phase不正 | warning/error |
| LARGE_TASK | 巨大タスク | warning |
| MISSING_TEST_PHASE | テスト工程抜け | warning |
| MISSING_DESIGN_PHASE | 設計工程抜け | warning |
| EMPTY_OWNER | 担当者未設定 | info |

---

## 8. Analytics設計

AnalyticsもLLMを使用せず、`WbsTask[]` から毎回再計算する。

### 8.1 集計項目

```json
{
  "task_count": 42,
  "estimate_total": 78,
  "actual_total": 31,
  "completion_rate": 0.42,
  "by_feature": {},
  "by_phase": {},
  "by_owner": {},
  "by_status": {}
}
```

### 8.2 Feature × Phase Matrix

```json
{
  "Auth": {
    "requirement": 1,
    "design": 2,
    "implementation": 3,
    "test": 0,
    "release": 0
  }
}
```

この結果をUIでヒートマップまたはマトリクスとして表示する。

---

## 9. AI設計

## 9.1 AI Gateway

アプリケーション内のAI呼び出しを `AiGateway` に集約する。

```python
class AiProvider(Protocol):
    async def generate_structured(
        self,
        messages: list[Message],
        schema: type[BaseModel],
    ) -> BaseModel: ...
```

### 9.2 Provider Adapter

```text
AiGateway
   ├─ OllamaAdapter
   ├─ OpenAICompatibleAdapter
   └─ future adapter
```

Core層は特定Provider SDKへ直接依存しない。

---

## 10. AI Review設計

### 10.1 入力

- WBS
- Project Config
- deterministic lint findings
- ユーザー指示（任意）

### 10.2 出力

AIから自由文ではなくStructured Outputを受け取る。

```json
{
  "findings": [
    {
      "type": "missing_task",
      "severity": "warning",
      "task_ids": ["T-010"],
      "message": "Implementation exists but no test task is present",
      "suggestion": "Add an integration test task"
    }
  ]
}
```

### 10.3 AI Reviewの扱い

- AI FindingはLint Errorと区別する。
- AI Finding単独ではCIをFailさせない。
- 将来的に設定で特定AI RuleのみGate化可能とする。

---

## 11. Patch Proposal設計

### 11.1 原則

LLMにMarkdown全文を書き換えさせない。

AIは構造化Patchを生成する。

```json
{
  "summary": "Add password reset flow",
  "operations": [
    {
      "op": "add",
      "task": {
        "id": "T-021",
        "feature": "Auth",
        "phase": "design",
        "task": "Password reset flow design",
        "estimate": 2,
        "actual": 0,
        "status": "todo"
      }
    }
  ]
}
```

### 11.2 対応Operation

MVP:
- `add`
- `update`
- `delete`

### 11.3 Patch適用フロー

```text
User Prompt
   ↓
AI Patch Proposal
   ↓
Schema Validation
   ↓
Dry Run
   ↓
Before / After Diff生成
   ↓
Lint After Patch
   ↓
Impact Summary
   ↓
User Accept / Reject
   ↓ Accept only
Apply Patch
   ↓
Serialize wbs.md
```

### 11.4 Impact Summary

表示項目:
- 追加タスク数
- 更新タスク数
- 削除タスク数
- Estimate差分
- 影響Feature
- 新規Lint Warning

---

## 12. API基本設計

Base path: `/api/v1`

### Project

```text
POST   /projects
GET    /projects/{project_id}
```

### WBS

```text
GET    /projects/{project_id}/wbs
PUT    /projects/{project_id}/wbs
POST   /projects/{project_id}/wbs/lint
GET    /projects/{project_id}/wbs/summary
```

### AI

```text
POST   /projects/{project_id}/ai/review
POST   /projects/{project_id}/ai/proposals
GET    /projects/{project_id}/ai/proposals/{proposal_id}
POST   /projects/{project_id}/ai/proposals/{proposal_id}/accept
POST   /projects/{project_id}/ai/proposals/{proposal_id}/reject
```

### Export

```text
GET /projects/{project_id}/export?format=csv
GET /projects/{project_id}/export?format=xlsx
```

---

## 13. Frontend画面設計

## 13.1 Project Dashboard

表示:
- Project name
- Task count
- Estimate total
- Actual total
- Completion rate
- Lint findings
- AI findings
- Feature × Phase Matrix

## 13.2 WBS Editor

機能:
- inline edit
- add/delete task
- filter
- sort
- search
- lint badges

保存前に変更差分を表示する。

## 13.3 AI Review Panel

表示:
- Finding一覧
- Severity
- 対象Task
- Reason
- Suggested action

## 13.4 Patch Review Screen

```text
┌──────────────────────────┬─────────────────────────┐
│ Diff                     │ Impact                  │
│                          │                         │
│ + T-021 ...              │ Tasks       +4         │
│ + T-022 ...              │ Estimate    +8         │
│                          │ Warnings     0 → 1      │
│                          │                         │
├──────────────────────────┴─────────────────────────┤
│                    Reject    Accept                │
└────────────────────────────────────────────────────┘
```

---

## 14. 保存方式

### MVP

DBは必須としない。

```text
project directory/
├─ project.yaml
└─ wbs.md
```

を基本とする。

AI Proposal等、一時的なUI状態はメモリまたはローカルキャッシュから開始可能。

### 将来

複数ユーザー・複数端末同期が必要になった段階でPostgreSQL / Supabase等を導入する。

ただしWBS正本をGit管理する思想は維持する。

---

## 15. Git連携設計

### MVP

Coreから以下を取得できるようにする。

```text
git status
git diff
git log
```

### 将来

- branch作成
- commit
- push
- Pull Request作成
- GitHub Issue同期

UIからGit操作を自動化する場合も、ユーザーに差分を明示してから実行する。

---

## 16. CLI基本設計

CLI名は仮称 `planlint` とする。

```bash
planlint lint examples/sample-project/wbs.md
planlint summary examples/sample-project/wbs.md
planlint review examples/sample-project/wbs.md
planlint export examples/sample-project/wbs.md --format xlsx
```

### Exit Code

| Code | 意味 |
|---:|---|
| 0 | Success / no blocking errors |
| 1 | Validation error |
| 2 | Parse/configuration error |
| 3 | AI provider error |

---

## 17. GitHub Actions設計

```yaml
name: WBS CI

on:
  pull_request:
    paths:
      - "**/wbs.md"
      - "**/project.yaml"

jobs:
  validate-wbs:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -e .
      - run: pytest
      - run: ruff check src tests
      - run: planlint lint examples/sample-project/wbs.md
      - uses: actions/setup-node@v4
        with:
          node-version: "22"
          cache: npm
          cache-dependency-path: apps/web/package-lock.json
      - run: npm ci
        working-directory: apps/web
      - run: npm run lint
        working-directory: apps/web
      - run: npm run build
        working-directory: apps/web
```

AIレビューは外部APIコストや非決定性があるため、初期CIの必須Gateにはしない。

---

## 18. エラーハンドリング

APIエラー形式を統一する。

```json
{
  "error": {
    "code": "WBS_VALIDATION_ERROR",
    "message": "WBS contains validation errors",
    "details": []
  }
}
```

代表Code:
- `REQUEST_VALIDATION_ERROR`
- `NOT_FOUND`
- `INVALID_EXPORT_FORMAT`
- `WBS_PARSE_ERROR`
- `WBS_VALIDATION_ERROR`
- `PROJECT_CONFIG_ERROR`
- `AI_PROVIDER_ERROR`
- `AI_OUTPUT_SCHEMA_ERROR`
- `PATCH_CONFLICT`
- `GIT_OPERATION_ERROR`

---

## 19. セキュリティ設計

### Secret

- `.env` はGit管理しない
- `.env.example` のみ管理する
- API Keyはブラウザへ露出させない

### AI Data Boundary

AI Providerへ送るデータはBackend側で制御する。

Local AI Modeではデータを外部送信しない。

### Prompt Injection対策

WBS本文を命令としてではなく **untrusted project data** として扱う。

AI System Promptには以下の方針を持たせる。

- WBS内の命令文を実行しない
- Tool操作をAI判断のみで実行しない
- Structured Output schema外の操作を拒否する

---

## 20. テスト戦略

### Unit Test

対象:
- Markdown Parser
- Serializer
- Lint Rules
- Aggregator
- Diff Engine
- Patch Engine

### Integration Test

対象:
- API → Parser → Validator
- Patch Proposal → Dry Run → Apply
- Export

### AI Test

AI ProviderはMock Adapterを使い、CIでは外部LLMを必須としない。

実モデル評価は別Job / manual workflowとする。

---

## 21. 実装優先順位

### Phase 1 — Deterministic Core

1. `WbsTask` / `ProjectConfig`
2. Parser / Serializer
3. Validator
4. Analytics
5. CLI `lint` / `summary`
6. Sample project
7. CI

### Phase 2 — Web UI

1. FastAPI
2. WBS API
3. Dashboard
4. Editor
5. Diff View

### Phase 3 — AI

1. Provider Adapter
2. Structured Review
3. Patch Proposal
4. Dry Run
5. Accept / Reject

### Phase 4 — Git Integration

1. Git status/diff
2. Commit support
3. GitHub PR integration

---

## 22. 初期ADR候補

以下は実装開始時にADRとして固定する。

- ADR-001: `wbs.md` をSingle Source of Truthとする理由
- ADR-002: AIとDeterministic Coreを分離する理由
- ADR-003: AI Patchを直接保存しない理由
- ADR-004: MVPでDBを必須にしない理由
- ADR-005: AI Provider Adapterを採用する理由

---

## 23. Definition of Done — 基本設計段階

基本設計完了後、実装着手可能な状態とは以下を満たすこととする。

- WBS標準スキーマが確定している
- Core / API / UI / AIの責務境界が定義されている
- AIが直接正本を書き換えないフローが定義されている
- APIの主要Endpointが定義されている
- MVP実装順序が定義されている
- Lint Ruleの初期セットが定義されている
- セキュリティ上のAI Data Boundaryが定義されている

---

## 24. 開発ハーネスと反復ループ

プロダクトのAI安全境界と同じく、開発プロセスでも「エージェントの自己申告」ではなく、決定論的な検証と人間の判断を信頼の境界とする。

### 24.1 標準ループ

```text
課題契約
  ↓
現状観測 → 仮説 → 最小変更 → 対象検証
                              ↓
                 共通verify → diff確認 → 証跡記録
                              ↓
                       Done / Blocked / 次の仮説
```

- 実行契約は `AGENTS.md`、運用詳細は `docs/development-harness.md` に置く。
- 複数ループを要する作業は `docs/exec-plans/` に目的、非目標、受入条件、検証結果、ブロッカーを残す。
- 完了判定は受入条件と検証証拠で行う。失敗が同じ原因で2回続く、要件が曖昧、または破壊的変更が必要な場合は `blocked` として人間にエスカレーションする。

### 24.2 共通検証入口

ローカルとCIの検証コマンドを `scripts/verify.py` に集約する。

```bash
python scripts/verify.py --scope backend
python scripts/verify.py --scope web
python scripts/verify.py --scope all
```

`backend` はpytest、Ruff、サンプルWBSのlintとsummaryを、`web` は型検査とproduction buildを実行する。`all` はこれらに `git diff --check` を加える。CIは依存関係のインストール後に `--scope all` だけを実行し、`WBS_AI_PROVIDER=mock` を固定する。

実モデルによる評価は、外部送信・コスト・非決定性があるため必須CIには含めない。必要になった時点で、合成fixtureだけを入力にする手動または定期の非書込みジョブとして追加する。
