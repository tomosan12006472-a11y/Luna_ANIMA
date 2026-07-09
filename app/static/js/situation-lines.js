export function situationLinesFromText(rawText) {
  return String(rawText || "")
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line && !line.startsWith("#"));
}

export function applyBatchPrompt(basePrompt, line, mode) {
  if (mode === "replace") return line;
  const base = String(basePrompt || "").trim();
  return base ? `${base}, ${line}` : line;
}

export function situationProviderLabel(data = {}) {
  const provider = typeof data.provider === "object" ? data.provider?.provider : data.provider;
  const model = data.model || (typeof data.provider === "object" ? data.provider?.model : "");
  return `${provider || "provider"}:${model || "model"}`;
}

export function batchDownloadName(now = new Date()) {
  const pad = (number) => String(number).padStart(2, "0");
  return `situations_${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}.txt`;
}
