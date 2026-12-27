# AI-Native WBS Studio — 日本語ガイド

**Markdownで計画し、コードで検証し、自分で承認する。**

[English / セットアップと全機能](../README.md) · [要件](requirements.md) · [基本設計](basic-design.md)

WBSの正本は `wbs.md` です。Web UIでタスクを編集し、Lintと工数集計を確認できます。AIの変更案はdry runと差分・影響の確認を経て、利用者がAcceptするまで保存されません。通常の手動編集は別の操作です。

## まずサンプルで試す

Python 3.11以上、Node.js 22（CIの使用版）、npmを準備し、[英語READMEのQuick start](../README.md#quick-start)を順に実行します。APIとWeb UIを別のターミナルで起動し、`http://localhost:3000` を開きます。APIは既定で `examples` を対象にします。

既定のAIは決定論的なmockです。モデルの実行・ダウンロードなしで、サンプルWBS、Lint、集計、変更案の確認を試せます。これは実LLMの品質を示すデモではありません。

## 現在の範囲

- 実装済みのMVP：Parser、Lint、工数集計、差分・Patch、CSV/XLSX、CLI、FastAPI、Next.js UI、Git連携。
- AI接続：OllamaまたはOpenAI互換エンドポイントを任意で設定できます。外部へ接続する場合はタスク内容の送信先とデータ方針を確認してください。
- ローカル利用を前提とするMVPです。APIを外部公開せず、会社資料や秘密を含まないサンプルで開始してください。
- ダッシュボードとエクスポートは派生物です。`wbs.md` を正本として管理します。

検証入口と詳しい制約は[英語README](../README.md#development-harness)を参照してください。
