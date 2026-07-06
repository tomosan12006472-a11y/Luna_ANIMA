"""smoke_check.py — 隔離インスタンスを起動してHTTPレベルのsmoke testを行う。

使い方(repoルートから):

    .venv\\Scripts\\python.exe scripts\\smoke_check.py            # 起動→検査→停止まで自動
    .venv\\Scripts\\python.exe scripts\\smoke_check.py --port 51043

検査内容: 静的アセット配信 / PINログイン / 認証済みAPI群(bootstrap, models,
favorites, history, diagnostics)が全て200を返すこと。
本番サーバ(既定ポート)には接続しない。127.0.0.1限定の使い捨てインスタンスを使う。

これはHTTP+認証+配線の検査であり、JS実行時の検査ではない。フロントエンドの
大きな変更後は docs/verification-runbook.md のブラウザ検証も行うこと。

終了コード: 0 = 全チェック合格 / 1 = 失敗あり / 2 = 起動失敗
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PIN = os.environ.get("SMOKE_PIN", "2197")


def wait_ready(opener, base: str, timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with opener.open(base + "/", timeout=3) as res:
                if res.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def check(opener, name: str, url: str, *, data: bytes | None = None, headers: dict | None = None) -> bool:
    req = urllib.request.Request(url, data=data, headers=headers or {})
    try:
        with opener.open(req, timeout=15) as res:
            ok = res.status == 200
            print(f"[{'PASS' if ok else 'FAIL'}] {name} -> {res.status}")
            return ok
    except Exception as error:
        print(f"[FAIL] {name} -> {error}")
        return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=51042)
    args = parser.parse_args()
    base = f"http://127.0.0.1:{args.port}"

    py = REPO_ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        print("[FAIL] .venv not found")
        return 2

    # 検査用PINをサーバ側へ明示注入(repo毎の環境変数名の差を吸収し、ユーザー環境に依存しない)
    env = dict(
        os.environ,
        PYTHONIOENCODING="utf-8",
        LUNA_ANIMA_PIN=PIN,
        ANIMA_CLAUDE_PIN=PIN,
        LUNA_SDXL_PIN=PIN,
        SAA_CLAUDE_PIN=PIN,
    )
    server = subprocess.Popen(
        [str(py), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(args.port)],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    results: list[bool] = []
    try:
        if not wait_ready(opener, base):
            print("[FAIL] server did not become ready")
            return 2

        results.append(check(opener, "index", base + "/"))
        # 静的アセット: index.htmlから実トークン付きの参照を拾って検査
        with opener.open(base + "/", timeout=10) as res:
            html = res.read().decode("utf-8", "replace")
        import re

        for m in re.finditer(r'(?:src|href)="(/static/[^"]+)"', html):
            results.append(check(opener, f"static {m.group(1).split('?')[0]}", base + m.group(1)))

        results.append(
            check(
                opener,
                "login",
                base + "/api/login",
                data=json.dumps({"pin": PIN}).encode(),
                headers={"Content-Type": "application/json"},
            )
        )
        for name, path_ in [
            ("bootstrap", "/api/bootstrap"),
            ("models", "/api/models"),
            ("favorites", "/api/favorites"),
            ("history", "/api/history?view=list&limit=3&offset=0&filter=all"),
            ("diagnostics", "/api/diagnostics"),
        ]:
            results.append(check(opener, name, base + path_))
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()

    ok = all(results) and bool(results)
    print(f"SMOKE {'OK' if ok else 'FAILED'} ({sum(results)}/{len(results)})")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
