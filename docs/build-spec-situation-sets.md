# build-spec — シチュ集ライブラリ(お気に入りシチュ一括生成)

目的: 一括露光テキスト(#batchPrompts の中身)を **名前付きで保存・呼び出し** できる資産にする。レシピ(recipes_store.py)と完全に同じパターンで実装。生成→編集→保存の流れ。

## backend

### 1. `app/situation_sets_store.py`(新規)
`app/recipes_store.py` を**逐語的な雛形**にして作る(JsonStore・RLock・_load/_save_unlocked・0.05s retry・atomic の作法をそのまま踏襲):
- `APP_SCOPE = "anima"` / `SITUATION_SETS_PATH = ROOT_DIR / "user_data" / "situation_sets_anima.json"` / `_SITUATION_SETS_LOCK = RLock()`
- item schema: `{id: "sitset_<stamp>_<hex>", name: str(<=60), lines: list[str], line_count: int, created_at, updated_at, used_count, last_used_at}`
  - lines は空行・#コメント行を除いた行のみ(保存時にサニタイズ)、各行 <=400字、最大60行。
- 公開関数(recipesと同名対応): `list_situation_sets()`(updated_at降順) / `add_situation_set(name, lines)` / `update_situation_set(id, *, name=None, lines=None)`(名前変更・上書き用) / `delete_situation_set(id)` / `mark_situation_set_used(id)`。

### 2. `app/main.py` ルート(既存recipesルート群と同じ形・要認証・cookie=anima_claude_session)
- GET `/api/situation-sets` → `{ok, items, count}`
- POST `/api/situation-sets` body `{name, lines: [...] または text: "改行区切り"}`(textが来たら行分割してlines化)→ 201 `{ok, item}`
- PUT `/api/situation-sets/{id}` body `{name?, lines?/text?}` → `{ok, item}`(名前だけ/中身だけの更新可)
- DELETE `/api/situation-sets/{id}` → `{ok, removed}`
- POST `/api/situation-sets/{id}/used` → `{ok, item}`
- Pydanticモデルは既存 `RecipeRequest` のスタイルで `SituationSetRequest`。main.py は routes登録も既存recipesと同じ関数分割流儀に合わせる。

## frontend(道具→一括パネル)

### 3. index.html(#promptToolsBatch 内に追加、既存class流儀)
- 一括テキストボックスの操作ボタン行に2つ追加: `data-action="save-situation-set"`「★ シチュ集を保存」/ `data-action="open-situation-sets"`「シチュ集を開く」
- 呼び出しは既存の**プロンプトライブラリ用シート**(お気に入り/テンプレートで使っている汎用シート)を流用してよい。専用シートを新設する場合は #situationSetSheet を frameSheet/recipeSheet と同じ構造(grab/backdrop/close-sheet/リスト/status)で作る。

### 4. js配線(既存 recipes.js / prompt-library.js の流儀を踏襲。新規 situation-sets.js を作り main.js から登録)
- save-situation-set: #batchPrompts の中身から有効行(空・#除く)を作る。0行→toast(error)。名前は `UI.ask` を使わず、先頭行から自動命名(先頭行の最初の3タグ+行数、例『beach sunrise... 8行』)を初期値にしつつ、既存の命名UIが無ければ自動名で即保存+toast『シチュ集を保存しました』。POST /api/situation-sets。
- open-situation-sets: GET → シート/リストに各item(name + `line_count行` + 先頭行プレビュー)。行タップで **確認して置換/末尾に追加**(既存の一括テキストが非空なら `UI.ask({choices:[{label:'置き換え',value:'replace',kind:'primary'},{label:'末尾に追加',value:'append'}]})`、空なら即置換)→ #batchPrompts へ流し込み→ POST /used → シート閉じ→toast。各行に削除ボタン(`UI.ask` 破壊確認→DELETE→再描画)。
- 命名変更UIは今回は最小(自動名でよい)。将来の拡張余地としてPUTは用意だけする。

### 5. LLMネタ出しとの接続(既存 situation-generate の直後導線)
- situation-generate 成功時の #batchStatus 文言に「保存するには『★ シチュ集を保存』」を追記(生成→編集→保存の流れを明示)。機能追加のみ、既存挙動は変えない。

## 制約・検証

- 既存 ID/data-action の**削除・変更ゼロ(追加のみ)**。集合チェックで確認し報告。
- ui.js 変更禁止。新規Python依存禁止。buster更新(`?v=v2.7-sitsets-<date>`、現行トークンをgrepして全箇所同数置換)。
- backend変更が payload生成に一切触れないこと(生成系ファイルを触らない)→ 触っていなければ payload回帰は自明にPASS。
- Codex自己検査: `node --check` 全JS / `py_compile`(新規・変更py)/ ID集合チェック / `scripts/verify.ps1 -Quick` 相当。unittest・サーバ起動・curl・git は実行しない(Claude側)。repo直下一時ファイル禁止。
- 実装→保存→報告(変更要約+ID集合+自己検査結果)→終了。
