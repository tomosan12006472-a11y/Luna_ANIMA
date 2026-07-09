import {
  $,
  escapePathSegment,
  setValue,
  text,
  value,
} from "./dom.js?v=v2.9-sitsets100-20260710";

export function createSituationSetsFeature({
  api,
  state,
  UI = window.UI,
  errorMessage = (error) => error?.message || String(error),
} = {}) {
  function situationLinesFromText(rawText) {
    return String(rawText || "")
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter((line) => line && !line.startsWith("#"));
  }

  function situationSetAutoName(lines) {
    const firstLine = String(lines?.[0] || "").trim();
    const tags = firstLine.split(",").map((tag) => tag.trim()).filter(Boolean);
    let head = tags.slice(0, 3).join(" ") || firstLine || "シチュ集";
    if (tags.length > 3 || head.length > 32) head = `${head.slice(0, 32).trim()}...`;
    return `${head} ${lines.length}行`.slice(0, 60);
  }

  function promptSheetQueryField() {
    return $("#promptSheetQuery")?.closest(".field") || null;
  }

  function preparePromptSheet(message) {
    state.promptSheetMode = "situation_sets";
    state.promptSheetItems = [];
    state.promptSheetPage = { query: "", total: 0, limit: 50, hasMore: false };
    state.promptSheetEditingId = "";
    state.situationSets = [];
    text("#promptSheetTitle", "シチュ集");
    text("#promptSheetCount", "-");
    text("#promptSheetStatus", message);
    setValue("#promptSheetQuery", "");
    promptSheetQueryField()?.classList.add("hidden");
    $("#promptSheetEditor")?.classList.add("hidden");
    $("#promptSheetEditor")?.replaceChildren();
    $("#promptSheetList")?.classList.remove("hidden");
    $("#promptSheetList")?.replaceChildren();
  }

  function situationSetPreview(item) {
    const lines = Array.isArray(item?.lines) ? item.lines : [];
    return String(lines[0] || "").slice(0, 120);
  }

  function renderSituationSets(items = state.situationSets) {
    const root = $("#promptSheetList");
    if (!root) return;
    const situationSets = Array.isArray(items) ? items : [];
    root.replaceChildren();
    if (!situationSets.length) {
      const empty = document.createElement("p");
      empty.className = "hint";
      empty.textContent = "シチュ集はまだありません";
      root.appendChild(empty);
    } else {
      for (const item of situationSets) {
        const row = document.createElement("div");
        row.style.display = "grid";
        row.style.gridTemplateColumns = "minmax(0, 1fr) auto";
        row.style.alignItems = "stretch";
        row.style.gap = "8px";

        const apply = document.createElement("button");
        apply.type = "button";
        apply.dataset.situationSetId = item.id || "";
        apply.style.textAlign = "left";

        const label = document.createElement("span");
        label.textContent = item.name || "Untitled Situation Set";

        const summary = document.createElement("span");
        summary.className = "tag";
        const count = Number(item.line_count ?? (Array.isArray(item.lines) ? item.lines.length : 0));
        summary.textContent = `${count}行 · ${situationSetPreview(item)}`;
        apply.append(label, summary);

        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "ghost";
        remove.dataset.situationSetDeleteId = item.id || "";
        remove.textContent = "削除";

        row.append(apply, remove);
        root.appendChild(row);
      }
    }
    text("#promptSheetCount", String(situationSets.length));
    text("#promptSheetStatus", "");
  }

  async function saveSituationSet() {
    const lines = situationLinesFromText(value("#batchPrompts", ""));
    if (!lines.length) {
      UI.toast("保存するシチュ行がありません", "error");
      text("#batchStatus", "保存するシチュ行がありません");
      return;
    }
    const data = await api("/api/situation-sets", {
      method: "POST",
      body: JSON.stringify({
        name: situationSetAutoName(lines),
        lines,
      }),
    });
    state.situationSets = Array.isArray(data.items) ? data.items : state.situationSets;
    const savedCount = Number(data.item?.line_count ?? lines.length);
    text("#batchStatus", `${savedCount}行のシチュ集を保存しました`);
    UI.toast("シチュ集を保存しました");
    if (state.promptSheetMode === "situation_sets" && $("#promptSheet")?.classList.contains("is-open")) {
      renderSituationSets();
    }
  }

  async function openSituationSets() {
    preparePromptSheet("読み込み中...");
    UI.openSheet("#promptSheet");
    const data = await api("/api/situation-sets");
    state.situationSets = Array.isArray(data.items) ? data.items : [];
    renderSituationSets();
  }

  async function applySituationSet(situationSetId) {
    const item = (Array.isArray(state.situationSets) ? state.situationSets : [])
      .find((candidate) => String(candidate.id || "") === String(situationSetId || ""));
    const lines = Array.isArray(item?.lines) ? situationLinesFromText(item.lines.join("\n")) : [];
    if (!item || !lines.length) {
      UI.toast("シチュ集を読み込めませんでした", "error");
      return;
    }
    const current = value("#batchPrompts", "");
    let mode = "replace";
    if (current.trim()) {
      const choice = await UI.ask({
        title: "シチュ集を読み込みます",
        message: "既存の一括リストがあります。どう入れますか?",
        choices: [
          { label: "置き換え", value: "replace", kind: "primary" },
          { label: "末尾に追加", value: "append" },
        ],
      });
      if (!choice) return;
      mode = choice;
    }
    const block = lines.join("\n");
    setValue("#batchPrompts", mode === "append" ? `${current.replace(/\s+$/, "")}\n${block}` : block);
    text("#batchStatus", `${lines.length}行のシチュ集を読み込みました`);
    UI.closeSheets();
    UI.toast("シチュ集を読み込みました");
    try {
      const data = await api(`/api/situation-sets/${escapePathSegment(item.id)}/used`, {
        method: "POST",
        body: "{}",
      });
      if (data.item) {
        state.situationSets = state.situationSets.map((candidate) => candidate.id === data.item.id ? data.item : candidate);
      }
    } catch (error) {
      console.debug("situation set used update failed", error);
    }
  }

  async function deleteSituationSet(situationSetId) {
    if (!situationSetId) return;
    const item = (Array.isArray(state.situationSets) ? state.situationSets : [])
      .find((candidate) => String(candidate.id || "") === String(situationSetId || ""));
    const choice = await UI.ask({
      title: "削除しますか?",
      message: `${item?.name || "Untitled Situation Set"}\n${situationSetPreview(item)}`,
      choices: [{ label: "削除する", value: "yes", kind: "danger" }],
    });
    if (choice !== "yes") return;
    const data = await api(`/api/situation-sets/${escapePathSegment(situationSetId)}`, {
      method: "DELETE",
    });
    if (data.removed) state.situationSets = state.situationSets.filter((candidate) => candidate.id !== situationSetId);
    renderSituationSets();
    UI.toast(data.removed ? "削除しました" : "見つかりませんでした");
  }

  function bindEvents() {
    $("#promptSheetList")?.addEventListener("click", (event) => {
      if (state.promptSheetMode !== "situation_sets") return;
      const deleteTarget = event.target.closest("[data-situation-set-delete-id]");
      if (deleteTarget) {
        event.preventDefault();
        deleteSituationSet(deleteTarget.dataset.situationSetDeleteId).catch((error) => {
          text("#promptSheetStatus", errorMessage(error));
          UI.toast(errorMessage(error), "error");
        });
        return;
      }
      const row = event.target.closest("[data-situation-set-id]");
      if (!row) return;
      applySituationSet(row.dataset.situationSetId).catch((error) => {
        text("#promptSheetStatus", errorMessage(error));
        UI.toast(errorMessage(error), "error");
      });
    });
  }

  return {
    applySituationSet,
    deleteSituationSet,
    openSituationSets,
    renderSituationSets,
    saveSituationSet,
    bindEvents,
    actions: {
      "save-situation-set": () => saveSituationSet(),
      "open-situation-sets": () => openSituationSets(),
    },
  };
}
