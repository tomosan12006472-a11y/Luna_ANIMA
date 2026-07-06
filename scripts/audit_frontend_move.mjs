// audit_frontend_move.mjs — フロントエンド移動リファクタの保存則+配線監査
//
// 使い方:
//   node scripts/audit_frontend_move.mjs --base <変更前のgit-ref>
//
// 検査内容:
//   1. 保存則: base時点の app/static 配下(js)に存在した全 `function 名前(` 宣言が、
//      現在のツリーのどこかに残っているか(消えた関数=移動漏れ or 無断削除の疑い)。
//      意図的なリネームは失格になるので、完了報告で説明した上で --allow-missing 名前 を付ける。
//   2. 配線: 現在の js モジュール間の import { ... } from "./x.js?v=..." が全て解決するか
//      (ファイル実在+named exportの存在)。
//
// 終了コード: 0 = 合格 / 1 = 失格 / 2 = 実行エラー
import { execSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import path from "node:path";

const args = process.argv.slice(2);
function argValue(name) {
  const i = args.indexOf(name);
  return i >= 0 ? args[i + 1] : null;
}
const base = argValue("--base");
const allowMissing = new Set(args.flatMap((a, i) => (a === "--allow-missing" ? [args[i + 1]] : [])));
if (!base) {
  console.error("usage: node scripts/audit_frontend_move.mjs --base <git-ref> [--allow-missing name]...");
  process.exit(2);
}

const root = process.cwd();
const jsDir = path.join(root, "app", "static", "js");

function gitShow(ref, file) {
  try {
    return execSync(`git show ${ref}:${file}`, { encoding: "utf8", maxBuffer: 64e6 });
  } catch {
    return "";
  }
}

// base時点の対象ファイル一覧(app/static配下の.js)
const baseFiles = execSync(`git ls-tree -r --name-only ${base} app/static`, { encoding: "utf8" })
  .split(/\r?\n/)
  .filter((f) => f.endsWith(".js"));
const baseText = baseFiles.map((f) => gitShow(base, f)).join("\n");
const baseNames = [...new Set([...baseText.matchAll(/(?:^|\s)(?:async )?function ([a-zA-Z0-9_]+)\s*\(/gm)].map((m) => m[1]))];

// 現在のツリー
const nowFiles = [];
if (existsSync(jsDir)) {
  for (const entry of readdirSync(jsDir)) {
    if (entry.endsWith(".js")) nowFiles.push(path.join(jsDir, entry));
  }
}
const appJsPath = path.join(root, "app", "static", "app.js");
if (existsSync(appJsPath)) nowFiles.push(appJsPath);
const uiJsPath = path.join(root, "app", "static", "ui.js");
if (existsSync(uiJsPath)) nowFiles.push(uiJsPath);
const nowText = nowFiles.map((f) => readFileSync(f, "utf8")).join("\n");

let failed = false;

// 1. 保存則
const missing = baseNames.filter((n) => !allowMissing.has(n) && !nowText.includes(`function ${n}(`));
console.log(`base(${base}) functions: ${baseNames.length} / current files: ${nowFiles.length}`);
if (missing.length) {
  failed = true;
  console.log(`MISSING (moved away or deleted): ${missing.join(", ")}`);
} else {
  console.log("conservation: all base functions still present");
}

// 2. import配線
let wiringErrors = 0;
for (const f of nowFiles) {
  const src = readFileSync(f, "utf8");
  for (const [, names, spec] of src.matchAll(/import \{([^}]*)\} from "([^"]+)"/g)) {
    const clean = spec.replace(/^\.\//, "").replace(/^\/static\/js\//, "").split("?")[0];
    const target = path.join(jsDir, clean);
    if (!existsSync(target)) {
      console.log(`MISSING FILE: ${spec} (imported in ${path.relative(root, f)})`);
      wiringErrors += 1;
      continue;
    }
    const t = readFileSync(target, "utf8");
    const exported = new Set(
      [...t.matchAll(/export (?:async )?(?:function|const|let) ([$a-zA-Z0-9_]+)/g)].map((x) => x[1]),
    );
    for (const rawName of names.split(",").map((s) => s.trim()).filter(Boolean)) {
      const name = rawName.split(" as ")[0].trim();
      if (!exported.has(name) && !new RegExp(`export\\s*\\{[^}]*\\b${name}\\b`).test(t)) {
        console.log(`UNRESOLVED: ${name} from ${spec} (imported in ${path.relative(root, f)})`);
        wiringErrors += 1;
      }
    }
  }
}
if (wiringErrors) failed = true;
else console.log("wiring: all imports resolve");

console.log(failed ? "AUDIT FAILED" : "AUDIT OK");
process.exit(failed ? 1 : 0);
