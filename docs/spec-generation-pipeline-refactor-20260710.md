# 生成・一括露光パイプライン安定化 仕様

## 目的

シチュエーション一括生成の「100行生成できるが60行しか保存されない」不整合を解消し、シチュ集と生成処理を composition root から責務別モジュールへ分離する。既存の API、DOM 契約、ComfyUI payload、`user_data` 互換を維持しながら、同期・非同期生成の修正漏れを起こしにくくする。

## 現状と方針

- シチュ生成は最大100行だが、`situation_sets_store.py` は60行で無言切り捨てし、UIは送信前件数を保存件数として表示している。保存上限を100行へ統一し、101行以上は明示エラー、表示件数はbackend返却値を正とする。
- `app/main.py` にシチュ系schema/route、`app/static/js/main.js` に一括露光ロジックが戻っている。backendはrouter/schema、frontendはfeature factoryへ挙動不変で移す。
- `api/generation.py::generate()` の同期・非同期分岐でrequest準備が重複している。characterization testを先に追加し、共通の生成item準備serviceへ集約する。
- 静的assetのversion付きURL化は `app/responses.py` が双子repo共有対象で、既存twin driftもあるため今回の編集範囲外とし、core安定化後の別タスクにする。

## 変更可能ファイル

- `docs/spec-generation-pipeline-refactor-20260710.md`
- `app/situation_sets_store.py`
- `app/schemas/__init__.py`
- `app/schemas/situations.py`（新規）
- `app/api/situations.py`（新規）
- `app/main.py`
- `app/static/index.html`（cache-bust tokenのみ）
- `app/static/app.js`（cache-bust tokenのみ）
- `app/static/js/*.js`（feature移動とcache-bust token統一）
- `app/generation/__init__.py`（新規）
- `app/generation/service.py`（新規）
- `app/api/generation.py`
- `scripts/check_frontend_contracts.mjs`
- `tests/test_situation_sets_store.py`（新規）
- `tests/test_situations_api.py`（新規）
- `tests/test_generation_schemas.py`
- `tests/test_generation_service.py`（新規）

上記以外は変更しない。実装判断で追加が必要になった場合は、先に本仕様書を更新する。

## 実装ステップ

1. **意図的変更:** シチュ集を最大100行へ統一し、超過エラー、backend返却件数によるUI表示、store/API回帰テストを追加する。
2. **挙動不変の移動:** schema/routeを `app/schemas/situations.py` と `app/api/situations.py` へ移し、`main.py` はrouter登録と互換re-exportだけに戻す。
3. **挙動不変の移動:** 一括露光・LLMシチュ生成・txt入出力をfrontend featureへ移す。行解析は純粋helperへ分離し、既存ID/data-action/API bodyを維持する。
4. **characterization:** preview、同期、非同期1件/複数件、partial failure、prepared metadata、cache resetの生成契約をテストで固定する。
5. **挙動不変の共通化:** 同期・非同期生成のrequest item作成とreference/i2i/payload準備を `app/generation/service.py` に集約し、routeはsubmit/history/HTTP responseの調停へ縮小する。

各ステップを1コミットとし、意図的変更と純粋移動を同じコミットに混ぜない。

## 自己検査（完了の定義）

- 各ステップで `pwsh -File scripts/verify.ps1` がexit 0。
- frontend移動後に `node scripts/audit_frontend_move.mjs --base <step-base>` がexit 0。
- server/frontend配線変更後に `.venv\Scripts\python.exe scripts\smoke_check.py` がexit 0。
- 生成service変更後に `pwsh -File scripts/verify.ps1 -PayloadBase <step-base>` がexit 0かつpayload差分ゼロ。
- 隔離インスタンスのブラウザでログイン、一括リスト生成/保存/読込、通常露光と一括露光のAPI配線、console errorなしを確認。
- `tools/twin_sync_check.py` を実行し、今回変更したmanifest共有ファイルがないことと既存driftを区別して報告する。
- 大きめの実装完了前に `$self-review` と `codex-review` を通す。

## 触らない・壊さないもの

- `app/payload_builder.py`、`app/workflow/*`、ComfyUI node構造、prompt/payload内容は変更しない。
- 既存API path、request/response key、DOM `id`、`data-action`、`user_data` item schemaは維持する。意図的変更はシチュ集の最大行数と超過時エラーのみ。
- workflow inputs辞書を共有参照にしない。
- prompt-randomは複数itemへまとめて適用する現在の順序を維持する。
- async partial failureの「成功済みitemは返し、最初のbuild失敗で後続を止める」挙動を維持する。
- previewのreference upload policyとi2i upload policyは現状のまま固定する。
- `app/prompt_converter.py`、`app/responses.py`、双子repoは変更しない。
