# 検証ランブック(大規模変更の回し方)

このrepo(および双子repo)で構造変更・リファクタ・大きめの機能追加を安全に進めるための工程表。2026-07のANIMA/SAA大規模リファクタ(モノリス分割・双子構造そろえ)で確立した型で、オーケストレーター(人・Claude・Codexのいずれ)が変わっても同じ手順で回せるように書いてある。

## 基本サイクル

**1ステップ = 1タスク = 1コミット。** 大きな変更は必ずステップに割り、各ステップ終了時点でアプリが動く状態を保つ。

```
仕様書を書く(docs/、$spec-first の型)
  → ステップ実装(挙動不変の移動と、意図的変更を混ぜない)
  → 検証階段(下記)を全部通す
  → 対象ファイルを列挙してコミット
  → 次のステップへ
```

仕様書には必ず「変更可能ファイルの列挙」「自己検査(完了の定義)」「触らないもの」を書く。実装中に仕様とズレたら先に仕様書を直す。

## 検証階段

上から順に。どれか一つでも落ちたら直してから次へ。

1. **`pwsh -File scripts/verify.ps1`**(フル: 構文+frontend契約+unittest)
   - 生成payloadに触れる変更は `-PayloadBase <変更前ref>` を付け、**差分が意図したケースだけ**に出ることを確認する(ゼロ差分が正しい変更ではゼロを確認)
   - 意図的にpayloadを変えたら: golden再生成(`UPDATE_GOLDEN=1` でunittest)→ golden diffが意図通りか目視 → 回帰マトリクス(`tools/payload_regression_check.py` の cases)に新ケースを追加
2. **`node scripts/audit_frontend_move.mjs --base <変更前ref>`**(フロントの移動リファクタ時)
   - 保存則: 変更前の全関数が現構成に残っているか。意図的リネームは完了報告で説明し `--allow-missing 旧名` を付ける
   - import配線: 全named importが解決するか
3. **`.venv\Scripts\python.exe scripts\smoke_check.py`**(サーバ/フロント配線に触れた時)
   - 使い捨て隔離インスタンス(127.0.0.1)を自動起動→静的アセット+ログイン+主要API→自動停止
   - **本番ポート(ANIMA=51031 / SAA=51032)には絶対に接続しない・killしない**(`run_*.bat` は既存プロセスをkillするので検証には使わない)
4. **ブラウザ実行検証**(読み込み経路・イベント配線・初期化順に触れた時)
   - playwrightスキル等で隔離インスタンスに対し: ログイン→タブ切替→対象機能の操作→コンソールエラーなし
   - 注意: 合成クリックが委譲リスナーに届かないツールがある。`element.dispatchEvent(new MouseEvent('click', {bubbles:true}))` が確実
   - UI操作の成否はDOMの見た目でなく**ネットワークタブのAPI呼び出し(200)で判定**するのが確実
5. **`tools/twin_sync_check.py`**(共有ファイルに触れた時)
   - DRIFTが出たら横展開の要否を判断。横展開したら**両repoで** `--update` してベースラインをコミット

## コミット規律

- 検証階段の通過が前提。通っていないものはコミットしない
- `git add` は対象ファイルを列挙(`git add -A` 禁止)
- メッセージ: 変更種別プレフィクス(feat/fix/refactor/test/docs/chore)+ 何をどう検証したかを本文に1〜2行
- revertしやすい粒度を保つ(1ステップ1コミットを崩さない)

## 環境の罠

- **sandbox化されたcodex exec内では unittest・node の子プロセス起動・pycache書込が失敗する**(EPERM/PermissionError)。フル検証はDesktopの対話セッション(承認モード)か、人間のターミナルで行う。exec委譲時は実装のみ+構文チェックに留め、検証は別途行う
- シェルのcwdはターンを跨ぐとリセットされることがある。スクリプト実行前に必ずrepoルートへ `cd`
- Python標準出力はcp932で落ちる → `PYTHONIOENCODING=utf-8`
- cache-bustトークン(`?v=`)はJS変更ステップごとに新値へ全箇所統一(check_static_import_tokens.mjs が検査)

## セルフレビュー

大きめのステップの完了前に、$self-review(新規 `codex exec --sandbox read-only` セッションに diff+仕様書+AGENTS.md だけ渡して審査)を通す。実装した本人の文脈を渡さないこと。sandbox制約で起動できない場合はその旨を完了報告に明記する。
