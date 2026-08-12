# AI-Native WBS Studio — 要件定義

## 1. 文書目的

本書は **AI-Native WBS Studio** の初期プロダクト要件を定義する。

本プロダクトは、WBS（Work Breakdown Structure）を単なる表計算ファイルとして扱うのではなく、**構造化されたテキストを Single Source of Truth とし、AIによる計画支援・レビューと、決定論的な検証・集計、Gitによる変更管理を分離する**ことを目的とする。

参考思想:
- Qiita: https://qiita.com/Tadataka_Takahashi/items/6be2bf42e6b9751accc8

---

## 2. プロダクトビジョン

> AIが編集案を作り、人間が承認し、コードが検証するWBS。

### 2.1 解決したい課題

従来のExcel中心のWBS運用では、以下が起こりやすい。

- 最新版がどれか分からない
- 集計式やセル結合により機械処理しづらい
- 変更理由・履歴が追いにくい
- 表記揺れや工程抜けを人手で見つける必要がある
- AIにWBS全体を直接編集させると、意図しない変更や集計誤りを検知しにくい
- 要件・計画・実績・レビューが別ツールに分散する

AI-Native WBS Studio はこれらを、**Git-friendly / AI-assisted / deterministic validation** の3原則で解決する。

---

## 3. 設計原則

### P-01: WBSをSingle Source of Truthとする

- `wbs.md` をWBSの正本とする。
- ダッシュボード、CSV、Excel、集計結果は `wbs.md` から生成する派生ビューとする。
- 派生結果を正本へ手作業で逆反映しない。

### P-02: 1行1タスク

- 1レコードは1タスクを表す。
- 小計・合計・見出し行をタスクデータに混在させない。
- 機能、工程、担当者、ステータス等は列として保持する。

### P-03: AIと決定論的処理を分離する

AIが担当するもの:
- タスク分解案
- 工程抜けの指摘
- 表記揺れ・粒度差の指摘
- 見積の違和感の指摘
- 変更パッチの提案

コードが担当するもの:
- スキーマ検証
- ID重複検証
- 数値型検証
- 集計
- 差分計算
- CIのPass/Fail判定

### P-04: AIは原則として直接保存しない

- AIの変更は **Patch Proposal** として提示する。
- ユーザーが差分を確認し、Acceptした場合のみ正本へ反映する。

### P-05: すべての変更を追跡可能にする

- Git diff / commit / Pull Request を前提とした変更管理を行う。
- 「誰が・何を・なぜ変えたか」を後から確認できる状態を維持する。

---

## 4. 対象ユーザー

### Primary Persona

#### 開発リーダー / PM / Tech Lead

- 小〜中規模ソフトウェア開発を管理する
- WBSを維持しつつ、実装チームとGitHub上で情報を共有したい
- AIを計画支援に使いたいが、AIによる破壊的変更は避けたい

### Secondary Persona

- 個人開発者
- 社内DX担当者
- AIエージェントを使う開発チーム
- 研修・PoCプロジェクトの進捗管理者

---

## 5. MVPスコープ

MVPでは以下を対象とする。

1. Markdown WBSの読み込み・保存
2. WBSスキーマ検証（Lint）
3. 機能別 / 工程別 / ステータス別集計
4. ダッシュボード表示
5. AIレビュー
6. AIによるPatch Proposal
7. PatchのAccept / Reject
8. Git diffを意識した変更表示
9. CSV / XLSXエクスポート
10. CLIによるLint / Summary / Review

---

## 6. WBS標準スキーマ

MVPで扱う基本列を以下とする。

| 列 | 型 | 必須 | 説明 |
|---|---|---:|---|
| id | string | Yes | 一意なタスクID。例: `T-001` |
| feature | string | Yes | 機能・対象領域 |
| phase | enum/string | Yes | 工程 |
| task | string | Yes | タスク名 |
| owner | string | No | 担当者 |
| estimate | number | Yes | 見積工数 |
| actual | number | Yes | 実績工数。未着手は0 |
| status | enum | Yes | `todo` / `doing` / `done` / `blocked` |
| note | string | No | 補足 |

### 6.1 工程の標準値

初期値として以下を推奨する。

- requirement
- design
- implementation
- test
- release

プロジェクト設定により追加・変更可能とする。

---

## 7. 機能要件

### FR-001: プロジェクト作成

ユーザーは新規WBSプロジェクトを作成できること。

受入条件:
- プロジェクト名を入力できる
- 初期 `wbs.md` を生成できる
- 標準工程・ステータスを初期設定できる

### FR-002: WBS読み込み

既存 `wbs.md` を読み込み、テーブルとして表示できること。

受入条件:
- Markdown Tableを解析できる
- 解析失敗時、行番号と原因を表示できる

### FR-003: WBS編集

ユーザーはWBSのタスクを追加・更新・削除できること。

受入条件:
- 表形式UIで編集できる
- 保存前にLintを実行できる
- 不正データがある場合、警告または保存拒否できる

### FR-004: WBS Lint

WBSの構造および値を決定論的に検証できること。

最低限検出する項目:
- ID重複
- 必須列不足
- 必須値欠落
- 列数不一致
- 数値列の不正値
- 不正ステータス
- 不正工程
- 未エスケープのMarkdown区切り文字
- 極端に大きいタスク見積

### FR-005: 工程抜け検出

機能 × 工程のマトリクスを生成し、工程抜け候補を検出できること。

例:
- 実装タスクはあるがテストタスクがない
- 設計なしで実装に進んでいる

### FR-006: 集計

以下を自動集計できること。

- 全体見積
- 全体実績
- 機能別工数
- 工程別工数
- 担当者別工数
- ステータス別件数
- Estimate / Actual差分

集計値はWBSに直接保持せず、その都度計算する。

### FR-007: ダッシュボード

WBSの状態を可視化できること。

最低限表示するもの:
- タスク総数
- 見積合計 / 実績合計
- 完了率
- 機能別工数
- 工程別工数
- Feature × Phase Matrix
- Lint Warning件数

### FR-008: AIレビュー

ユーザーは現在のWBSに対してAIレビューを実行できること。

AIレビュー項目:
- 工程抜け
- タスク粒度のばらつき
- 表記揺れ
- 大きすぎるタスク
- 見積の違和感
- 依存関係上の懸念
- 不足していそうなタスク

AIの指摘は `warning` / `suggestion` / `info` 等の構造化形式で返す。

### FR-009: AI Patch Proposal

自然言語要求から、AIがWBSの変更案を差分として生成できること。

例:

`「ログイン機能にパスワードリセットを追加して」`

に対して、追加対象タスクをPatchとして提案する。

### FR-010: Patch Accept / Reject

AIが生成したPatchをユーザーが確認し、Accept / Rejectできること。

受入条件:
- 変更前後の差分を確認できる
- 追加・更新・削除を識別できる
- 影響タスク数・見積差分を表示できる
- Accept前にLintを実行する

### FR-011: Git差分表示

変更内容をGit diffに近い形式で表示できること。

### FR-012: Export

以下の形式へエクスポートできること。

- Markdown
- CSV
- XLSX

### FR-013: CLI

最低限以下のCLIを提供する。

```bash
planlint lint wbs.md
planlint summary wbs.md
planlint review wbs.md
planlint export wbs.md --format csv
```

### FR-014: CI連携

GitHub Actions等からLintを実行できること。

受入条件:
- 正常時 exit code `0`
- 検証エラー時 exit code `1`
- CIログから原因が分かる

---

## 8. 非機能要件

### NFR-001: ポータビリティ

- ローカル環境で実行可能であること。
- 特定クラウドサービスを必須としない。

### NFR-002: AI Provider非依存

AI層はProvider Adapterを介し、以下を交換可能な構造とする。

- Ollama / OpenAI-compatible API
- OpenAI API
- その他将来追加されるProvider

### NFR-003: 決定性

以下はLLMに依存しないこと。

- パース
- Lint
- 集計
- ID検証
- 差分計算
- Export

### NFR-004: 性能

MVPの目標:
- 5,000タスク程度のWBSをローカル環境で実用的に操作可能
- Lint / Summaryは通常のPCで数秒以内を目標

### NFR-005: セキュリティ

- APIキーをWBSやGitへ保存しない
- `.env` 等のSecret管理を利用する
- AI Provider送信前に送信対象データを明示可能にする
- ローカルAIのみで完結できるモードを提供する

### NFR-006: 可観測性

- AIレビューのProvider / Model / Request IDを記録可能にする
- エラーは構造化ログとして出力する
- AIによる提案と人間による承認を区別して記録する

### NFR-007: テスタビリティ

- Parser / Validator / AggregatorはAIなしで単体テスト可能にする
- AI AdapterはMock可能にする

---

## 9. MVP対象外

初期MVPでは以下を対象外とする。

- 高度なガントチャート編集
- Jira / Backlog双方向同期
- リアルタイム共同編集
- 複雑なユーザー権限管理
- 課金
- リソース最適化アルゴリズム
- AIによる無承認の自動保存
- WBSをデータベースのみで管理する構成

---

## 10. 将来拡張

- `requirements.md` からWBSの初期生成
- GitHub Issue ↔ WBS連携
- Pull Request ↔ 実績工数連携
- Jira / Linear / Backlog Connector
- 依存関係グラフ
- Critical Path分析
- リスクスコアリング
- 遅延予測
- Agentによる定期レビュー
- プロジェクトテンプレート
- 複数WBS横断ダッシュボード

---

## 11. MVP完了条件

以下が一連の流れとして動作することをMVP完了条件とする。

1. `wbs.md` を読み込む
2. Parserが構造化データへ変換する
3. Validatorが不正値を検出する
4. Dashboardが集計結果を表示する
5. AIにレビューを要求する
6. AIが構造化された指摘またはPatchを返す
7. ユーザーがPatchをAccept / Rejectする
8. Accept時のみ `wbs.md` が更新される
9. 更新後に再Lint・再集計される
10. Gitで差分を確認できる

---

## 12. 成功指標

初期段階では以下をプロダクト評価指標とする。

- WBS変更時の手作業集計ゼロ
- 不正フォーマットのCI検出率
- AI提案がユーザー承認なしに正本へ反映される件数 = 0
- 工程抜け・ID重複・数値不正を自動検出できること
- 新規ユーザーがサンプルWBSを読み込み、Lint・集計・AIレビューまで実行できること
