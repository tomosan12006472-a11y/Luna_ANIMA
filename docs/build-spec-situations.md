# build-spec — シチュ一括生成(ローカルLLM→一括露光txt)

目的: 「一括露光」(#batchPrompts)に流し込む1行1シチュエーションのプロンプト列を、**既存のローカルLLM配管(app/prompt_converter.py)** で生成する。テーマを入れる→N行のdanbooruタグ行が一括テキストボックスに入る→そのまま露光 or .txt保存。

## backend

1. `app/prompt_converter.py` の既存機構(設定sanitize / `_json_request` / provider正規化 / status+auto_start)を**再利用**し、新関数 `generate_situation_lines(settings, *, theme: str, count: int, rating: str, notes: str) -> dict` を追加(置き場所は同モジュール内でよい。肥大を避けたければ `app/situation_writer.py` に分離し converter のヘルパーをimport)。
   - chat/completions(OpenAI互換)を1回呼ぶ。temperature 0.9 / max_tokens は count×40 目安。
   - **system prompt(この文面を使う。品質の核なので勝手に要約しない)**:
     「あなたはdanbooruタグ形式の画像生成プロンプト職人です。テーマ『{theme}』のシチュエーションを{count}行、1行につき1シチュエーションで出力してください。各行は英語小文字のdanbooruタグをカンマ区切りで6〜12個: 場所、時間帯/光、ポーズ、表情、服装、構図(close-up/upper body/full body等)の要素を含めること。キャラクター名・画風タグ・品質タグ(masterpiece等)・rating系タグは書かない(システム側で付与済み)。内容はrating={rating}の範囲に収める。行頭に番号・記号・引用符を付けない。タグ以外の説明文を出力しない。{count}行で、場所・時間帯・距離感が偏らないよう散らすこと。」
     notes(任意の追加指示)があれば「追加の制約: {notes}」をsystem末尾に足す。
   - 応答のparse: 行分割→trim→空行/コードフェンス/番号prefix(`1.` `-` `*`)除去→count行に切り詰め。0行なら `{ok:false, message}`。
   - 戻り値 `{ok, lines: [...], provider, model}`。LLM未起動時はconverterのstatus/auto_start既存挙動に合わせ、起動不可なら分かりやすいmessageで `{ok:false}`。
2. `app/main.py` にルート追加(要認証、既存converterルートの形式に合わせる): POST `/api/prompts/situations` body `{theme(必須1-200字), count(1-20既定8), rating, notes}` → 上記関数。ratingが空ならリクエストbodyのratingを必須にせず "safe"。

## frontend(道具→一括パネルに追記)

3. `#promptToolsBatch` パネル先頭に追加(既存class流儀):
   - input `#situationTheme`(placeholder=テーマ例: 夏祭りデート / 雨の帰り道)
   - select `#situationCount`(4/8/12/20、既定8)
   - ghostボタン `data-action="situation-generate"`「ローカルLLMでネタ出し」
   - ghostボタン `data-action="batch-download"`「.txt保存」
4. 配線(js/、既存モジュール構成に従う):
   - situation-generate: theme空→toast(error)。rating=構図のratingSeg現在値を自動使用。実行中はボタンdisabled+`#batchStatus`「LLMで生成中…」。POST → 成功: linesを`#batchPrompts`へ。既存内容が非空なら `UI.ask`(置換/末尾に追加)。1行目の前にコメント行 `# {theme} / {provider}:{model}` を付ける。失敗: messageをtoast(error)。
   - batch-download: `#batchPrompts`の内容をBlob(text/plain;charset=utf-8)にして `situations_{yyyymmdd_HHmm}.txt` 名でaタグdownload。空ならtoast(error)。
5. 既定ルール: 既存ID/data-actionの削除・変更ゼロ(追加のみ、集合チェック報告)。ui.js変更禁止。buster更新(`?v=v2.5-situations-<date>`、全箇所=現行トークンをgrepして同数置換)。

## 検証(Codex自己検査→Claude最終)

- `node --check` 全JS / `py_compile`(変更py)/ ID集合チェック(追加のみ)/ `scripts/verify.ps1 -Quick` が exit 0。
- unittest・サーバ起動・curl・git操作は実行しない(Claude側)。repo直下一時ファイル禁止。
