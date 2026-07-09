import {
  $,
  setValue,
  text,
  value,
} from "./dom.js?v=v2.10-batchmodule-20260710";
import {
  applyBatchPrompt,
  batchDownloadName,
  situationLinesFromText,
  situationProviderLabel,
} from "./situation-lines.js?v=v2.10-batchmodule-20260710";

export function createBatchExposureFeature({
  api,
  state,
  UI = window.UI,
  errorMessage = (error) => error?.message || String(error),
  collectRequest,
  generationActions,
  history,
} = {}) {
  function batchPromptLines() {
    return situationLinesFromText(value("#batchPrompts", ""));
  }

  async function confirmBatchExpose(count) {
    if (count <= 10) return true;
    const choice = await UI.ask({
      title: "一括露光",
      message: `${count}枚を順に露光します`,
      choices: [{ label: `${count}枚 露光する`, value: "yes", kind: "primary" }],
    });
    return choice === "yes";
  }

  async function applySituationLines(theme, data = {}) {
    const lines = Array.isArray(data.lines) ? data.lines.map((line) => String(line || "").trim()).filter(Boolean) : [];
    if (!lines.length) {
      UI.toast("生成されたシチュエーション行がありません", "error");
      text("#batchStatus", "生成されたシチュエーション行がありません");
      return false;
    }
    const block = [`# ${theme} / ${situationProviderLabel(data)}`, ...lines].join("\n");
    const current = value("#batchPrompts", "");
    let mode = "replace";
    if (current.trim()) {
      const choice = await UI.ask({
        title: "一括露光テキスト",
        message: "既存の内容があります。生成結果をどう入れますか?",
        choices: [
          { label: "置換", value: "replace", kind: "primary" },
          { label: "末尾に追加", value: "append" },
        ],
      });
      if (!choice) return null;
      mode = choice;
    }
    setValue("#batchPrompts", mode === "append" ? `${current.replace(/\s+$/, "")}\n${block}` : block);
    text("#batchStatus", `${lines.length}行を受信 — 「この一覧で露光」で1行1枚ずつ生成します。保存するには『★ シチュ集を保存』`);
    return true;
  }

  async function generateSituations() {
    const theme = value("#situationTheme", "").trim();
    if (!theme) {
      UI.toast("テーマを入力してください", "error");
      text("#batchStatus", "テーマを入力してください");
      return;
    }
    const button = document.querySelector('[data-action="situation-generate"]');
    button?.setAttribute("disabled", "disabled");
    text("#batchStatus", "LLMで生成中…");
    try {
      const data = await api("/api/prompts/situations", {
        method: "POST",
        body: JSON.stringify({
          theme,
          count: Number(value("#situationCount", "8")) || 8,
          rating: UI.segValue("#ratingSeg", "rating") || "safe",
          notes: "",
        }),
      });
      const applied = await applySituationLines(theme, data);
      if (applied) UI.toast("シチュエーションを生成しました");
      else if (applied === null) text("#batchStatus", "キャンセルしました");
    } catch (error) {
      const message = errorMessage(error);
      text("#batchStatus", message);
      UI.toast(message, "error");
    } finally {
      button?.removeAttribute("disabled");
    }
  }

  function downloadBatchPrompts() {
    const content = value("#batchPrompts", "");
    if (!content.trim()) {
      UI.toast("保存する一括テキストがありません", "error");
      text("#batchStatus", "保存する一括テキストがありません");
      return;
    }
    const url = URL.createObjectURL(new Blob([content], { type: "text/plain;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = batchDownloadName();
    document.body.append(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    text("#batchStatus", `${link.download} を保存しました`);
  }

  async function batchExpose() {
    const lines = batchPromptLines();
    if (!lines.length) {
      UI.toast("露光する行がありません", "error");
      text("#batchStatus", "露光する行がありません");
      return;
    }
    if (!generationActions.canSubmitGenerateRequest()) return;
    if (!(await confirmBatchExpose(lines.length))) {
      text("#batchStatus", "キャンセルしました");
      return;
    }

    const mode = value("#batchMode", "append");
    const baseRequest = collectRequest();
    const baseSeed = Number(baseRequest.seed);
    const shouldOffsetSeed = baseRequest.seed_mode === "fixed" && Number.isFinite(baseSeed) && baseSeed >= 0;
    const button = document.querySelector('[data-action="batch-expose"]');
    button?.setAttribute("disabled", "disabled");
    text("#batchStatus", `0/${lines.length} 投入済み`);

    for (let index = 0; index < lines.length; index += 1) {
      const request = collectRequest();
      request.positive_prompt = applyBatchPrompt(request.positive_prompt, lines[index], mode);
      request.count = 1;
      if (shouldOffsetSeed && request.seed_mode === "fixed") request.seed = baseSeed + index;

      try {
        const data = await api("/api/generate", {
          method: "POST",
          body: JSON.stringify(request),
        });
        generationActions.assertGenerateQueued(data);
        if (request.reset_comfy_cache) {
          generationActions.finishComfyCacheResetStatus(data, request);
        }
        text("#batchStatus", `${index + 1}/${lines.length} 投入済み`);
      } catch (error) {
        const message = `${index + 1}行目で停止: ${errorMessage(error)}`;
        text("#batchStatus", message);
        UI.toast(message, "error");
        UI.safelight("error");
        button?.removeAttribute("disabled");
        return;
      }
    }

    button?.removeAttribute("disabled");
    UI.toast(`${lines.length}枚 露光しました`);
    UI.safelight("developing", `${lines.length} FRAMES DEVELOPING`);
    state.pollHadActive = true;
    await history.loadContact(true, { preserveLoadedWindow: true, reason: "batch-expose" });
  }

  function readBatchFile(input = $("#batchFile")) {
    const file = input?.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      setValue("#batchPrompts", String(reader.result || ""));
      text("#batchStatus", `${file.name} を読み込みました`);
    };
    reader.onerror = () => {
      text("#batchStatus", "txtを読み込めませんでした");
      UI.toast("txtを読み込めませんでした", "error");
    };
    reader.readAsText(file);
  }

  async function generateFromExposeButton(target) {
    if (target?.id === "exposeBtn") {
      const lines = batchPromptLines();
      if (lines.length) {
        const choice = await UI.ask({
          title: "一括リストがあります",
          message: `道具→一括に ${lines.length}行 のリストがあります。どちらで露光しますか?`,
          choices: [
            { label: `一覧で露光(${lines.length}枚)`, value: "batch", kind: "primary" },
            { label: "通常露光(リストは使わない)", value: "single" },
          ],
        });
        if (choice === "batch") {
          await batchExpose();
          return;
        }
        if (choice !== "single") return;
      }
    }
    await generationActions.generate();
  }

  function bindEvents() {
    $("#batchFile")?.addEventListener("change", (event) => readBatchFile(event.target));
  }

  return {
    batchExpose,
    batchPromptLines,
    bindEvents,
    downloadBatchPrompts,
    generateFromExposeButton,
    generateSituations,
    readBatchFile,
    actions: {
      "situation-generate": () => generateSituations(),
      "batch-download": () => downloadBatchPrompts(),
      "batch-expose": () => batchExpose(),
    },
  };
}
