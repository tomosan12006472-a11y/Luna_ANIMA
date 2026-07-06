# Phase 1: 巨大モジュール分割(挙動不変・純粋な移動)

基準HEAD: d0c0f45。目的: `history_store.py`(1189行)/ `reference_modules.py`(924行)/ `js/history.js`(1335行)を意味単位のモジュールに分割し、後続のSAA横展開(Phase 2)の移植単位を小さくする。

**大原則: これはリファクタリングであり、1行たりとも挙動を変えない。** 関数のシグネチャ・ロジック・例外・戻り値・ログ文言は一切変更禁止。やってよいのは「移動」「import文の整理」「facadeでの再export」だけ。改善したい箇所を見つけても直さずコメントも足さず、完了報告で言及するに留める。

## 共通ルール

- 元ファイル(`app/history_store.py` / `app/reference_modules.py`)は**facadeとして残す**: 新パッケージから全public関数+テストが参照する私有関数を明示的にre-import(`from app.history.items import load_history_item, ...` 形式。`import *` 禁止)。既存の呼び出し元(`generation_prepare.py`, `main.py` 等)とテストは一切変更しない(P1-Bの例外2行を除く)。
- モジュールレベルの状態(ロックdict、キャッシュ変数)は**1つの新モジュールだけに置き**、他モジュールはそのモジュールをimportして参照する(コピーを作らない)。
- パッケージ内の相互importは絶対import(`from app.history.items import ...`)。循環importが発生したら設計が間違っているので、シンボルの配置を見直す(関数内importでの回避は禁止)。
- 各パッケージ完了ごとに自己検査(下記)を実行。

## P1-A: `app/history_store.py` → `app/history/` パッケージ

行範囲は基準HEAD時点の目安(±数行のズレは継ぎ目を優先して判断):

| 新モジュール | 内容 | 元の行範囲の目安 |
|---|---|---|
| `app/history/items.py` | パス解決・ロック・JsonStore・load/save/normalize・metrics sanitize・`public_image_url_for`・data-url画像保存・サムネイル(`save_generated_image`, `ensure_small_thumbnail`, `_extension_from_data_url`, `image_bytes_from_data_url` 含む) | 50-241, 470-521 |
| `app/history/listing.py` | ディレクトリ署名・revision・可視履歴キャッシュ(`_reset_history_cache_for_tests` 含む)・`list_history*`・`summarize_history` | 242-346 |
| `app/history/lite.py` | `_first_text`, `_model_short`, `_prompt_excerpt`, `_character_summary`, `lite_history_item` | 347-448 |
| `app/history/lifecycle.py` | pending判定群・`_prompt_random_collect_summary`・`enrich_history_item_from_payload`・`create_history_item`・`_hires_fix_summary`・`create_pending_history_item`・`complete_pending_history_item`・`update_pending_history_status` | 449-469, 522-844 |
| `app/history/public_save.py` | 透かし・public保存の全て(`_public_save_watermark_payload` 〜 ファイル末尾) | 845-末尾 |

- `app/history/__init__.py` は空でよい(re-exportはfacade側の責務)。
- facade `app/history_store.py` はテストが使う私有名も再export: `_reset_history_cache_for_tests`, `_history_item_store`, `_prompt_random_collect_summary`。

## P1-B: `app/reference_modules.py` → `app/reference/` パッケージ

| 新モジュール | 内容 | 目安 |
|---|---|---|
| `app/reference/sanitize.py` | `clamp_float`, `sanitize_reference_modules` | 62-80 |
| `app/reference/capabilities.py` | choices/capability探索・`reference_module_capabilities`・`reference_module_model_status`・`reference_setup_diagnostics` と、それらが呼ぶ私有ヘルパー群(`_background_reference_mapping` 含む) | 81-663 |
| `app/reference/apply.py` | `apply_outfit_reference_to_workflow`, `apply_pose_reference_to_workflow`, `apply_background_reference_to_workflow` と私有ヘルパー | 664-末尾 |

- **`app/reference/apply.py` はpayload生成の核。移動以外の変更は絶対禁止**(空行の整理すらしない)。
- **唯一許可するテスト変更**: `tests/test_reference_setup_diagnostics.py` の `mock.patch.object(reference_modules, "_background_reference_mapping", ...)` 2箇所(L114/L139付近)のpatch対象を新モジュール(`app.reference.capabilities`)に変更。それ以外のテストは1文字も変えない。

## P1-C: `js/history.js` → 純粋ヘルパーの抽出

- 新規 `app/static/js/history-summaries.js` を作り、`createHistoryFeature` 内のクロージャ変数(`state`, DOM参照, `api` 等)を**参照しない純粋関数だけ**を移す。候補: `isObject`, `historySources`, `historyObject`, `historyValue`, `shortText`, `numberText`, `onOff`, `warningsText`, `tagCount`, `officialLora*`, `promptRandomSummary`, `moduleStatus`, `moduleReason`, `referenceModulePart`, `referenceModulesSummary`, `backgroundReferenceSummary`, `hiresSummary`, `i2iSummary`, `dynamicPromptSummary`, `detailerPart`, `detailersSummary`(L665-870付近)。
- **判定規則: 移動候補がクロージャ変数を1つでも参照していたら、移さずその場に残す。** 書き換えて純粋化することは禁止。
- `history.js` からは named import で参照。**importのcache-bustトークンは既存と同一の `?v=v2.3-llama-autostart-20260704` を付ける**(`scripts/check_static_import_tokens.mjs` が全ファイル一致を検査する)。
- `index.html` は変更禁止(Claude所有)。moduleはESM importで読まれるためHTML変更は不要のはず。必要になった場合は作業を止めて報告。

## 自己検査(完了の定義)

各パッケージ完了ごとに以下を実行し、結果を完了報告に含める:

1. `pwsh -File scripts/verify.ps1 -Quick` が exit 0
2. import表面の維持確認:
   `.venv\Scripts\python.exe -c "from app import history_store as h; [getattr(h, n) for n in ['load_history_item','save_history_item','list_history_page','lite_history_item','create_history_item','create_pending_history_item','complete_pending_history_item','update_pending_history_status','copy_public_image','apply_watermark_image','_reset_history_cache_for_tests','_history_item_store','_prompt_random_collect_summary']]; print('HISTORY_FACADE_OK')"`
   `.venv\Scripts\python.exe -c "from app import reference_modules as r; [getattr(r, n) for n in ['sanitize_reference_modules','reference_module_capabilities','reference_module_model_status','reference_setup_diagnostics','apply_outfit_reference_to_workflow','apply_pose_reference_to_workflow','apply_background_reference_to_workflow','_background_reference_mapping']]; print('REFERENCE_FACADE_OK')"`
3. 完了報告に「各新モジュールの行数」と「移動せず残した関数とその理由」を列挙

フル検証(unittest+payload回帰)とコミットはClaude側が行う。
