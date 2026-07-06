export function isObject(value) {
  return value && typeof value === "object" && !Array.isArray(value);
}

export function historySources(item = {}) {
  return [item, item.request_data, item.request, item.metadata].filter(isObject);
}

export function historyObject(item, key) {
  for (const source of historySources(item)) {
    if (isObject(source[key])) return source[key];
  }
  return {};
}

export function historyValue(item, key, fallback = "") {
  for (const source of historySources(item)) {
    const next = source[key];
    if (next !== undefined && next !== null && next !== "") return next;
  }
  return fallback;
}

export function shortText(value, limit = 96) {
  const raw = Array.isArray(value) ? value.join(", ") : String(value ?? "");
  const compact = raw.replace(/\s+/g, " ").trim();
  if (!compact) return "";
  return compact.length > limit ? `${compact.slice(0, Math.max(0, limit - 3))}...` : compact;
}

export function numberText(value) {
  if (value === null || value === undefined || value === "") return "-";
  const number = Number(value);
  if (!Number.isFinite(number)) return String(value);
  return Number.isInteger(number) ? String(number) : String(Math.round(number * 1000) / 1000);
}

export function onOff(value) {
  return value ? "ON" : "OFF";
}

export function warningsText(value, limit = 96) {
  const list = Array.isArray(value) ? value : value ? [value] : [];
  return shortText(list.filter(Boolean).join("; "), limit);
}

export function tagCount(tags) {
  return String(tags || "").split(",").map((tag) => tag.trim()).filter(Boolean).length;
}

export function officialLoraPresetSummary(item = {}) {
  const preset = shortText(historyValue(item, "official_lora_preset", ""), 40);
  return preset || "-";
}

export function officialLoraPart(label, data = {}) {
  const source = isObject(data) ? data : {};
  const parts = [`${label} ${onOff(source.enabled)}`];
  if (source.strength !== undefined) parts.push(numberText(source.strength));
  if (source.version) parts.push(`version ${source.version}`);
  if (source.preset_applied !== undefined) parts.push(`preset ${source.preset_applied ? "yes" : "no"}`);
  if (source.found === false) parts.push("missing");
  return parts.join(" ");
}

export function officialLorasSummary(item = {}) {
  const official = historyObject(item, "official_loras");
  if (!Object.keys(official).length) return "not recorded";
  return [
    officialLoraPart("Highres", official.highres),
    officialLoraPart("Turbo", official.turbo),
    officialLoraPart("ColorFix", official.colorfix),
  ].join("; ");
}

export function promptRandomSummary(item = {}) {
  const data = historyObject(item, "prompt_random_collect");
  if (!Object.keys(data).length) return "not recorded";
  if (!data.enabled) return "OFF";
  const strategy = isObject(data.generation_strategy) ? data.generation_strategy : {};
  const provider = isObject(data.provider) ? data.provider : {};
  const generatedItem = isObject(data.generated_item) ? data.generated_item : {};
  const generatedTags = String(data.generated_tags || generatedItem.tags || "").trim();
  const fallback = strategy.fallback === true;
  const fallbackReason = warningsText(strategy.errors || strategy.reason || data.fallback_reason || data.warning, 72);
  const providerText = shortText([provider.provider, provider.model].filter(Boolean).join(" / "), 44);
  const parts = [
    `ON ${data.mode || "-"}`,
    `strategy ${strategy.mode || "-"}`,
    `fallback ${fallback ? "yes" : "no"}`,
  ];
  if (providerText) parts.push(`provider ${providerText}`);
  if (fallback && fallbackReason) parts.push(`reason ${fallbackReason}`);
  if (generatedItem.title) parts.push(`item ${shortText(generatedItem.title, 36)}`);
  if (generatedTags) parts.push(`${tagCount(generatedTags)} tags: ${shortText(generatedTags, 72)}`);
  if (data.instruction) parts.push(`instruction ${shortText(data.instruction, 56)}`);
  return parts.join("; ");
}

export function moduleStatus(data = {}) {
  if (!data.enabled) return "OFF";
  if (data.applied === true) return "applied";
  if (data.apply_to_payload === false || data.applied === false) return "skipped";
  return "enabled";
}

export function moduleReason(data = {}) {
  return shortText(data.unsupported_reason || warningsText(data.warnings, 72), 72);
}

export function referenceModulePart(label, data = {}) {
  const source = isObject(data) ? data : {};
  const parts = [`${label} ${moduleStatus(source)}`];
  const reason = moduleReason(source);
  if (reason) parts.push(reason);
  return parts.join(" ");
}

export function referenceModulesSummary(item = {}) {
  const modules = historyObject(item, "reference_modules");
  if (!Object.keys(modules).length) return "not recorded";
  return [
    referenceModulePart("Outfit", modules.outfit),
    referenceModulePart("Pose", modules.pose),
    referenceModulePart("BG", modules.background),
  ].join("; ");
}

export function backgroundReferenceSummary(item = {}) {
  const modules = historyObject(item, "reference_modules");
  const background = isObject(modules.background) ? modules.background : {};
  if (!Object.keys(background).length) return "not recorded";
  if (!background.enabled) return "OFF";
  const parts = [
    moduleStatus(background),
    background.mode || "-",
    `strength ${numberText(background.strength)}`,
    `range ${numberText(background.start_at)}-${numberText(background.end_at)}`,
    `resize ${background.resize_mode || "-"}`,
  ];
  if (background.image_name) parts.push(`image ${shortText(background.image_name, 36)}`);
  if (background.apply_to_payload !== undefined) parts.push(`apply_to_payload ${background.apply_to_payload ? "true" : "false"}`);
  const reason = moduleReason(background);
  if (reason) parts.push(`reason ${reason}`);
  return parts.join("; ");
}

export function hiresSummary(item = {}) {
  const hires = historyObject(item, "hires_fix");
  if (!Object.keys(hires).length) return "not recorded";
  if (!hires.enabled) return "OFF";
  const target = hires.target_width || hires.target_height
    ? `${hires.target_width || "-"}x${hires.target_height || "-"}`
    : `${hires.final_width || "-"}x${hires.final_height || "-"}`;
  const parts = [`ON ${hires.mode || "-"}`, `factor ${numberText(hires.factor ?? hires.upscale_factor)}`, `target ${target}`];
  if (hires.applied !== undefined) parts.push(hires.applied ? "applied" : "skipped");
  return parts.join("; ");
}

export function i2iSummary(item = {}) {
  const i2i = historyObject(item, "image_to_image");
  if (!Object.keys(i2i).length) return "not recorded";
  if (!i2i.enabled) return "OFF";
  const parts = [`ON denoise ${numberText(i2i.denoise)}`, `resize ${i2i.resize_mode || "-"}`];
  if (i2i.applied !== undefined) parts.push(i2i.applied ? "applied" : "skipped");
  if (i2i.apply_to_payload === false) parts.push("apply_to_payload false");
  if (i2i.unsupported_reason) parts.push(shortText(i2i.unsupported_reason, 72));
  return parts.join("; ");
}

export function dynamicPromptSummary(item = {}) {
  const dynamicPrompt = historyObject(item, "dynamic_prompt");
  if (!Object.keys(dynamicPrompt).length) return "not recorded";
  return onOff(dynamicPrompt.enabled !== false);
}

export function detailerPart(label, data = {}) {
  const source = isObject(data) ? data : {};
  if (!Object.keys(source).length) return `${label} not recorded`;
  const parts = [`${label} ${onOff(source.enabled)}`];
  if (source.mode) parts.push(source.mode);
  if (source.preset) parts.push(`preset ${source.preset}`);
  if (source.sampler || source.scheduler) parts.push(`${source.sampler || "-"} ${source.scheduler || "-"}`);
  if (source.bbox_threshold !== undefined) parts.push(`bbox ${Number(source.bbox_threshold).toFixed(2)}`);
  if (source.max_detections !== undefined) parts.push(`max ${source.max_detections}`);
  if (source.runaway_guard_enabled !== undefined) {
    parts.push(source.runaway_guard_enabled ? `guard ${source.runaway_action || "on"}` : "guard OFF");
  }
  if (source.candidates_detected !== undefined && source.candidates_detected !== null) parts.push(`${source.candidates_detected} detected`);
  if (source.candidates_processed !== undefined && source.candidates_processed !== null) parts.push(`${source.candidates_processed} processed`);
  if (source.elapsed_seconds !== undefined && source.elapsed_seconds !== null) parts.push(`${Number(source.elapsed_seconds).toFixed(1)}s`);
  if (source.applied !== undefined) parts.push(source.applied ? "applied" : "skipped");
  const reason = shortText(source.skip_reason || source.unsupported_reason || warningsText(source.warnings, 56), 56);
  if (reason) parts.push(reason);
  return parts.join(" ");
}

export function detailersSummary(item = {}) {
  return [
    detailerPart("Face", historyObject(item, "face_detailer")),
    detailerPart("Hand", historyObject(item, "hand_detailer")),
  ].join("; ");
}

export function generationAssistSummary(item = {}) {
  const markers = [];
  const preset = officialLoraPresetSummary(item);
  if (preset !== "-" && preset !== "off") markers.push(`preset ${preset}`);
  const official = historyObject(item, "official_loras");
  if (["highres", "turbo", "colorfix"].some((key) => Boolean(official[key]?.enabled))) markers.push("official LoRA");
  if (historyObject(item, "prompt_random_collect").enabled) markers.push("ランダム補完");
  const modules = historyObject(item, "reference_modules");
  if (["outfit", "pose", "background"].some((key) => Boolean(modules[key]?.enabled))) markers.push("参照モジュール");
  if (historyObject(item, "hires_fix").enabled) markers.push("高解像");
  if (historyObject(item, "image_to_image").enabled) markers.push("下絵");
  if (historyObject(item, "face_detailer").enabled || historyObject(item, "hand_detailer").enabled) markers.push("補正");
  if (historyObject(item, "dynamic_prompt").enabled !== undefined) markers.push("動的プロンプト");
  return markers.length ? markers.join("; ") : "no assist recorded";
}

export function generationMetricSeconds(value) {
  const seconds = Number(value);
  if (!Number.isFinite(seconds)) return "";
  return `${seconds.toFixed(2)}s`;
}

export function generationMetricsSummary(item = {}) {
  const metrics = item?.generation_metrics && typeof item.generation_metrics === "object"
    ? item.generation_metrics
    : {};
  const parts = [
    ["total", metrics.total_seconds],
    ["wait", metrics.queue_wait_seconds],
    ["submit", metrics.submit_seconds],
    ["fetch", metrics.image_fetch_seconds],
  ].map(([label, value]) => {
    const seconds = generationMetricSeconds(value);
    return seconds ? `${label} ${seconds}` : "";
  }).filter(Boolean);
  return parts.length ? parts.join(" · ") : "not recorded";
}

export function comfyCacheResetSummary(item = {}) {
  const data = historyObject(item, "comfy_cache_reset");
  if (!Object.keys(data).length) return "not recorded";
  if (data.applied) {
    return data.status ? `applied · status ${data.status}` : "applied";
  }
  if (data.skipped) {
    return `skipped${data.reason ? `: ${shortText(data.reason, 64)}` : ""}`;
  }
  if (data.requested && (data.reason || data.error)) {
    const detail = shortText(data.reason || data.error, 72);
    return `requested but failed${detail ? `: ${detail}` : ""}`;
  }
  if (data.requested) return "requested";
  return "not requested";
}
