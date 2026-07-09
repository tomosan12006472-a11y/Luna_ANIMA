# ANIMA_claude — エージェント向け作業契約

ComfyUI向けスマホ画像生成パネル(暗室UI)。port 51031 / PIN env `ANIMA_CLAUDE_PIN` / cookie `anima_claude_session`。ユーザーはiPhone実機+Tailscale経由で使用。

## 完了の定義

**「実装完了」= `pwsh -File scripts/verify.ps1` が exit 0。** 通ることを自分で確認してから完了報告する。ユーザーに動作確認を頼む前に必ず実行。

- 通常セッション: `pwsh -File scripts/verify.ps1`(フル: 構文+frontend契約+unittest、約20秒)
- 生成payloadに触れる変更(app/workflow/, app/payload_builder.py, app/*_adapter.py 等): さらに `-PayloadBase <変更前のref>` でpayload回帰を実行
- **Claude Codeからの委譲タスクで「実装のみ」と指定された場合: `-Quick` のみ実行可**(unittestはsandboxで停滞した実績あり。フル検証はClaude側が行う)

## UI編集の境界

- `app/static/index.html` / `styles.css` / `ui.js` は固定の所有禁止ファイルではない。タスクに必要なら編集してよい。
- ただし既存の `id` / `data-action` / `data-*` 契約は、意図した仕様変更でない限り維持する。UI配線を触ったら `scripts/check_frontend_contracts.mjs` と `scripts/verify.ps1` で確認する。
- 実装領域の中心は `app/static/js/*`(配線モジュール群)、`app/static/app.js`、`app/*.py`。大きめの見た目変更は目的・検証観点を先に明文化する。

## このrepo固有の罠(実バグの教訓)

- **ComfyUIワークフロー構築でinputs辞書を参照渡ししない。必ず新規dictを作る。** 参照共有→破壊的変更の伝播→「キューに入るが完成しない」事故の実績(Hires.fix latent branch)
- 静的アセットのcache-bustトークン(`?v=...`)は全ファイル一致が契約。更新時は index.html / app.js / js/* を全部揃える(check_static_import_tokens.mjs が検知)
- storeファイル(user_data/*.json)の読み書きは既存storeのロックパターン(commit 2b4afea 系)を厳守。素朴なread-modify-writeはお気に入り消失事故の原因

## payload互換はこのアプリの仕様の核

意図的にpayloadを変える機能追加では: 変更前に `tools/payload_regression_check.py --base HEAD` を回す → 実装 → 再実行して**意図したケースだけ**差分が出ることを確認 → `anima_cases()` のマトリクスに新機能のケースを追加する。

## 双子repoとの同期

`D:\AI\SAA_claude` と共有ファイルを持つ(一覧は `tools/twin_sync_manifest.json`)。**manifest記載のファイルを変更したら、横展開が必要かを完了報告で必ず言及**すること。片側だけの変更は `tools/twin_sync_check.py` がDRIFTとして検知する(横展開完了後にClaude側が `--update` でベースラインを更新する)。

## 作法

- テストはstdlib unittestのみ。**依存追加・pip install・venv作成は禁止**(既存の.venvを使う)
- 一時ファイルはrepo直下でなくOSのTEMPへ
- `git add -A` 禁止。**単独作業(対話セッション)では、docs/verification-runbook.md の検証階段を全て通過させた上で、対象ファイルを列挙してコミットしてよい**。Claude Codeからの委譲タスク(「実装のみ」指定)ではコミットしない
- 大規模変更の工程は `docs/verification-runbook.md` に従う(1ステップ=1コミット、検証階段、隔離インスタンスでのsmoke、双子同期)
