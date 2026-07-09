import { existsSync, readFileSync, readdirSync } from "node:fs";
import path from "node:path";

const root = process.cwd();
const failures = [];
const fileCache = new Map();

function relative(file) {
  return path.relative(root, file).replaceAll(path.sep, "/");
}

function collectFiles(dir, predicate) {
  if (!existsSync(dir)) return [];
  const entries = readdirSync(dir, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...collectFiles(fullPath, predicate));
    } else if (entry.isFile() && predicate(fullPath)) {
      files.push(fullPath);
    }
  }
  return files;
}

function readRelative(file) {
  const fullPath = path.join(root, file);
  if (!existsSync(fullPath)) {
    failures.push(`${file}: file is missing`);
    return "";
  }
  if (!fileCache.has(file)) fileCache.set(file, readFileSync(fullPath, "utf8"));
  return fileCache.get(file);
}

function escapeRegExp(value) {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function fail(file, message) {
  failures.push(`${file}: ${message}`);
}

function requireRegex(file, regex, label) {
  const content = readRelative(file);
  if (!regex.test(content)) fail(file, `missing ${label}`);
}

function requireIncludes(file, needle, label = needle) {
  const content = readRelative(file);
  if (!content.includes(needle)) fail(file, `missing ${label}`);
}

function requireAnyIncludes(files, needle, label = needle) {
  if (!files.some((file) => readRelative(file).includes(needle))) {
    fail(files.join(", "), `missing ${label}`);
  }
}

function extractElementInner(file, tag, id) {
  const content = readRelative(file);
  const pattern = new RegExp(`<${tag}\\b[^>]*\\bid="${escapeRegExp(id)}"[^>]*>([\\s\\S]*?)<\\/${tag}>`);
  const match = content.match(pattern);
  if (!match) {
    fail(file, `missing ${tag}#${id}`);
    return "";
  }
  return match[1];
}

function extractDataValuesFromElement(file, tag, id, attr) {
  const inner = extractElementInner(file, tag, id);
  return Array.from(inner.matchAll(new RegExp(`${escapeRegExp(attr)}="([^"]+)"`, "g")), (match) => match[1]);
}

function extractSelectOptionValues(file, selectId) {
  const inner = extractElementInner(file, "select", selectId);
  return Array.from(inner.matchAll(/<option\b[^>]*\bvalue="([^"]*)"/g), (match) => match[1]);
}

function requireList(file, label, actual, expected) {
  if (actual.join("|") !== expected.join("|")) {
    fail(file, `${label} expected ${expected.join(", ")} but found ${actual.join(", ") || "(none)"}`);
  }
}

const staticJsFiles = collectFiles(path.join(root, "app", "static", "js"), (file) => file.endsWith(".js"))
  .map(relative)
  .sort((left, right) => left.localeCompare(right));
const staticJsBundle = staticJsFiles.map((file) => readRelative(file)).join("\n");
const actionTargetBundle = [
  readRelative("app/static/index.html"),
  staticJsBundle,
].join("\n");

const factoryContracts = [
  ["app/static/js/assist-hub.js", ["createAssistHubFeature"]],
  ["app/static/js/app-shell.js", ["createAppShell"]],
  ["app/static/js/actions.js", ["registerActions", { name: "dispatchAction", async: true }]],
  ["app/static/js/api.js", ["createApiClient"]],
  ["app/static/js/batch-exposure.js", ["createBatchExposureFeature"]],
  ["app/static/js/characters.js", ["createCharacterFeature"]],
  ["app/static/js/detailers.js", ["createDetailerFeature"]],
  ["app/static/js/dynamic-prompt.js", ["createDynamicPromptFeature"]],
  ["app/static/js/generation-actions.js", ["createGenerationActionsFeature"]],
  ["app/static/js/generation-form.js", ["createGenerationFormFeature"]],
  ["app/static/js/history.js", ["createHistoryFeature"]],
  ["app/static/js/history-reuse.js", ["createHistoryReuseFeature"]],
  ["app/static/js/history-text.js", ["createHistoryTextFeature"]],
  ["app/static/js/history-reuse-data.js", ["createHistoryReuseDataFeature"]],
  ["app/static/js/history-request.js", ["createHistoryRequestFeature"]],
  ["app/static/js/i2i.js", ["createI2iFeature"]],
  ["app/static/js/loras.js", ["createLoraFeature"]],
  ["app/static/js/positive-prompts.js", ["createPositivePromptsFeature"]],
  ["app/static/js/prompt-converter.js", ["createPromptConverterFeature"]],
  ["app/static/js/prompt-dictionary.js", ["createPromptDictionaryFeature"]],
  ["app/static/js/prompt-library.js", ["createPromptLibraryFeature"]],
  ["app/static/js/prompt-library-utils.js", ["createPositivePromptHelpers"]],
  ["app/static/js/prompt-presets.js", ["createPromptPresetsFeature"]],
  ["app/static/js/prompt-random.js", ["createPromptRandomUi"]],
  ["app/static/js/queue.js", ["createQueueFeature"]],
  ["app/static/js/recipes.js", ["createRecipesFeature"]],
  ["app/static/js/reference.js", ["createReferenceFeature"]],
  ["app/static/js/settings.js", ["createSettingsFeature"]],
  ["app/static/js/situation-sets.js", ["createSituationSetsFeature"]],
  ["app/static/js/tuning-controls.js", ["createTuningControlsFeature"]],
];

for (const [file, names] of factoryContracts) {
  for (const contract of names) {
    const name = typeof contract === "string" ? contract : contract.name;
    const asyncPrefix = typeof contract === "object" && contract.async ? "async\\s+" : "(?:async\\s+)?";
    requireRegex(file, new RegExp(`export\\s+${asyncPrefix}function\\s+${escapeRegExp(name)}\\s*\\(`), `factory export ${name}`);
  }
}

for (const file of staticJsFiles) {
  requireRegex(file, /^(?![\s\S]*\bexport\s+default\b)[\s\S]*$/, "no default export");
}

const actionContracts = [
  "login",
  "preview",
  "payload-preview-close",
  "generate",
  "frame-reuse",
  "frame-to-i2i",
  "frame-face-detail",
  "frame-hand-detail",
  "frame-variations",
  "save-auto-prompts",
  "add-lora",
  "refresh-lora-catalog",
  "remove-lora",
  "duplicate-lora",
  "move-lora-up",
  "move-lora-down",
  "official-lora-preset-apply",
  "official-turbo-apply-recommended",
  "tuning-snapshot",
  "tuning-restore",
  "lora-enable-all",
  "lora-disable-all",
  "reference-enable-all",
  "reference-disable-all",
  "detailers-enable-all",
  "detailers-disable-all",
  "assist-disable-all",
  "assist-restore",
  "comfy-restart",
  "comfy-restart-status",
  "signature-image-clear",
  "prompt-random-status",
  "prompt-random-favorite-apply",
  "prompt-random-favorite-save",
  "prompt-random-favorite-delete",
  "history-refresh",
  "contact-search",
  "contact-search-clear",
  "load-more",
  "frame-favorite",
  "frame-public-save",
  "frame-share",
  "open-queue",
  "queue-refresh",
  "queue-interrupt",
  "i2i-upload",
  "i2i-clear",
  "outfit-upload",
  "outfit-clear",
  "pose-upload",
  "pose-clear",
  "background-upload",
  "background-clear",
  "background-apply-mode-defaults",
  "save-defaults",
  "reset-defaults",
  "reload-models",
  "reload-ui",
  "prompt-convert",
  "prompt-converter-status",
  "save-positive-fav",
  "open-positive-favs",
  "open-templates",
  "load-more-prompts",
  "save-recipe",
  "open-recipes",
  "dynamic-wildcards",
  "dynamic-preview",
  "situation-generate",
  "batch-download",
  "save-situation-set",
  "open-situation-sets",
  "batch-expose",
  "random-slot",
  "clear-slot",
  "toggle-character-favorites",
  "load-more-characters",
  "toggle-favorite-slot",
  "close-sheet",
];

function hasActionTarget(action) {
  const escaped = escapeRegExp(action);
  return [
    new RegExp(`data-action=["']${escaped}["']`),
    new RegExp(`dataset\\.action\\s*=\\s*["']${escaped}["']`),
    new RegExp(`\\[data-action=["']${escaped}["']\\]`),
  ].some((regex) => regex.test(actionTargetBundle));
}

function hasActionHandler(action) {
  const escaped = escapeRegExp(action);
  return [
    new RegExp(`(?:["']${escaped}["']|\\b${escaped}\\b)\\s*:`),
    new RegExp(`action\\s*={2,3}\\s*["']${escaped}["']`),
  ].some((regex) => regex.test(staticJsBundle));
}

for (const action of actionContracts) {
  if (!hasActionTarget(action)) fail("app/static/index.html, app/static/js", `missing data-action target ${action}`);
  if (!hasActionHandler(action)) fail("app/static/js", `missing action handler ${action}`);
}

const apiPathContracts = [
  ["app/static/js/app-shell.js", "/api/login"],
  ["app/static/js/app-shell.js", "/api/bootstrap"],
  ["app/static/js/generation-actions.js", "/api/payload/preview"],
  ["app/static/js/generation-actions.js", "/api/generate"],
  ["app/static/js/history.js", "/api/history"],
  ["app/static/js/queue.js", "/api/queue"],
  ["app/static/js/queue.js", "/api/queue/cancel"],
  ["app/static/js/queue.js", "/api/queue/interrupt"],
  ["app/static/js/i2i.js", "/api/i2i/upload"],
  ["app/static/js/i2i.js", "/api/i2i/from-history"],
  ["app/static/js/reference.js", "/api/reference-modules/upload"],
  ["app/static/js/loras.js", "/api/loras/catalog"],
  ["app/static/js/loras.js", "/api/loras/catalog/refresh"],
  ["app/static/js/settings.js", "/api/settings"],
  ["app/static/js/settings.js", "/api/settings/reset"],
  ["app/static/js/settings.js", "/api/diagnostics"],
  ["app/static/js/settings.js", "/api/system/comfyui/restart-capability"],
  ["app/static/js/settings.js", "/api/system/comfyui/restart"],
  ["app/static/js/settings.js", "/api/system/comfyui/restart-status"],
  ["app/static/js/settings.js", "/api/signatures/upload"],
  ["app/static/js/history.js", "/public-save/status"],
  ["app/static/js/main.js", "/api/models"],
  ["app/static/js/prompt-dictionary.js", "/api/prompt-dictionary/status"],
  ["app/static/js/prompt-dictionary.js", "/api/prompt-dictionary/search"],
  ["app/static/js/prompt-converter.js", "/api/prompt-converter/status"],
  ["app/static/js/prompt-converter.js", "/api/prompt-converter/convert"],
  ["app/static/js/batch-exposure.js", "/api/prompts/situations"],
  ["app/static/js/batch-exposure.js", "/api/generate"],
  ["app/static/js/situation-sets.js", "/api/situation-sets"],
  ["app/static/js/prompt-random.js", "/api/prompt-random-collect/status"],
  ["app/static/js/positive-prompts.js", "/api/prompts/positive-favorites"],
  ["app/static/js/positive-prompts.js", "/api/prompts/positive-templates"],
  ["app/static/js/recipes.js", "/api/recipes"],
  ["app/static/js/dynamic-prompt.js", "/api/dynamic-prompts/wildcards"],
  ["app/static/js/dynamic-prompt.js", "/api/dynamic-prompts/preview"],
  ["app/static/js/characters.js", "/api/catalog"],
  ["app/static/js/characters.js", "/api/favorites"],
  ["app/static/js/detailers.js", "/api/face-detailer/postprocess"],
  ["app/static/js/detailers.js", "/api/hand-detailer/postprocess"],
];

for (const [file, apiPath] of apiPathContracts) {
  requireIncludes(file, apiPath, `API path ${apiPath}`);
}
requireIncludes(
  "app/static/js/situation-sets.js",
  "data.item?.line_count",
  "saved situation count from backend response",
);

const situationLineModule = await import(
  `data:text/javascript;base64,${Buffer.from(readRelative("app/static/js/situation-lines.js"), "utf8").toString("base64")}`,
);
const parsedSituationLines = situationLineModule.situationLinesFromText("# memo\n beach, sunset \n\ncity, rain");
if (parsedSituationLines.join("|") !== "beach, sunset|city, rain") {
  fail("app/static/js/situation-lines.js", "situation line parsing behavior changed");
}
if (situationLineModule.applyBatchPrompt("portrait", "city, rain", "append") !== "portrait, city, rain") {
  fail("app/static/js/situation-lines.js", "batch append behavior changed");
}
if (situationLineModule.applyBatchPrompt("portrait", "city, rain", "replace") !== "city, rain") {
  fail("app/static/js/situation-lines.js", "batch replace behavior changed");
}
if (situationLineModule.batchDownloadName(new Date(2026, 0, 2, 3, 4)) !== "situations_20260102_0304.txt") {
  fail("app/static/js/situation-lines.js", "batch download naming behavior changed");
}

const generationRatingValues = ["safe", "sensitive", "nsfw", "explicit"];
requireList(
  "app/static/index.html",
  "generation rating values",
  extractDataValuesFromElement("app/static/index.html", "div", "ratingSeg", "data-rating"),
  generationRatingValues,
);
requireList(
  "app/static/index.html",
  "history search rating options",
  extractSelectOptionValues("app/static/index.html", "contactSearchRating"),
  ["", ...generationRatingValues],
);

const requestBuilderFiles = [
  "app/static/js/generation-form.js",
  "app/static/js/loras.js",
  "app/static/js/history-request.js",
  "app/static/js/generation-actions.js",
  "app/static/js/history-reuse-data.js",
  "app/static/js/reference.js",
  "app/static/js/history.js",
  "app/static/js/history-summaries.js",
  "app/static/js/detailers.js",
];
const payloadKeys = [
  "workflow_mode",
  "character1",
  "character2",
  "character3",
  "original_character",
  "rating",
  "rating_prompt_overrides",
  "quality_preset",
  "quality_prompt_overrides",
  "positive_prompt",
  "negative_prompt",
  "negative_prompt_raw",
  "negative_prompt_mode",
  "model",
  "text_encoder",
  "vae",
  "width",
  "height",
  "steps",
  "cfg",
  "shift",
  "sampler",
  "scheduler",
  "seed",
  "seed_mode",
  "sampler_mode",
  "official_loras",
  "official_lora_preset",
  "preset",
  "preset_applied",
  "colorfix",
  "loras",
  "enabled",
  "generation_strategy",
  "unsupported_reason",
  "apply_to_payload",
  "applied",
  "count",
  "wait",
  "dynamic_prompt",
  "reset_comfy_cache",
  "comfy_cache_reset",
  "prompt_random_collect",
  "hires_fix",
  "reference_assist",
  "image_to_image",
  "face_detailer",
  "hand_detailer",
  "bbox_threshold",
  "min_area_ratio",
  "max_area_ratio",
  "max_detections",
  "runaway_guard_enabled",
  "runaway_max_candidates",
  "runaway_action",
  "reference_modules",
  "background",
];

// These hints are deliberately string-based; future snapshot tests can tighten values.
for (const key of payloadKeys) {
  requireAnyIncludes(requestBuilderFiles, key, `payload key hint ${key}`);
}

const domIds = [
  "#positivePrompt",
  "#negativePrompt",
  "#payloadPreviewPanel",
  "#payloadPreview",
  "#promptSheet",
  "#recipeSheet",
  "#dictQuery",
  "#dictResults",
  "#promptConvertSource",
  "#promptConvertResult",
  "#promptWorkbenchSummary",
  "#charSearch",
  "#charResults",
  "#charSlots",
  "#favRow",
  "#i2iStatus",
  "#refModStatus",
  "#backgroundEnabled",
  "#backgroundMode",
  "#backgroundStrength",
  "#backgroundStart",
  "#backgroundEnd",
  "#backgroundResize",
  "#backgroundPreview",
  "#officialLoraPresetSelect",
  "#officialLoraPresetStatus",
  "#assistHubSummary",
  "#officialLoraSummary",
  "#officialColorfixEnabled",
  "#officialColorfixStrength",
  "#loraSlotSummary",
  "#quickControlsSummary",
  "#tuningQuickStatus",
  "#resetComfyCache",
  "#comfyCacheResetStatus",
  "#advancedAssistSummary",
  "#comfyRestartBadge",
  "#comfyRestartStatus",
  "#comfyRestartButton",
  "#publicSaveFinishEnabled",
  "#publicSaveFinishPreset",
  "#publicSaveFinishStatus",
  "#watermarkMode",
  "#signatureImageUpload",
  "#signatureImagePreview",
  "#signatureImageClear",
  "#signatureScale",
  "#referenceSetupBadge",
  "#referenceSetupSummary",
  "#referenceSetupMeta",
  "#frameActionStatus",
  "#historyDebugPanel",
  "#historyDebugMeta",
  "#queueStatus",
  "#settingsStatus",
  "#fdEnabled",
  "#fdPreset",
  "#fdSamplerMode",
  "#fdSamplerSelect",
  "#fdSchedulerSelect",
  "#fdBbox",
  "#fdMinAreaRatio",
  "#fdMaxAreaRatio",
  "#fdMaxDetections",
  "#fdRunawayGuard",
  "#fdRunawayMaxCandidates",
  "#fdRunawayAction",
  "#hdEnabled",
  "#hdPreset",
  "#hdSamplerMode",
  "#hdSamplerSelect",
  "#hdSchedulerSelect",
  "#hdBbox",
  "#hdMinAreaRatio",
  "#hdMaxAreaRatio",
  "#hdMaxDetections",
  "#hdRunawayGuard",
  "#hdRunawayMaxCandidates",
  "#hdRunawayAction",
];

for (const selector of domIds) {
  if (!staticJsBundle.includes(selector)) fail("app/static/js", `missing DOM id contract ${selector}`);
}

const stateKeys = [
  "state.slots",
  "state.detailItem",
  "state.i2i",
  "state.refmod",
  "state.appSettings",
  "state.defaults",
  "state.promptSheetItems",
  "state.recipes",
];

for (const key of stateKeys) {
  if (!staticJsBundle.includes(key)) fail("app/static/js", `missing state key contract ${key}`);
}

if (failures.length) {
  console.error("frontend contract check failed:");
  for (const failure of failures) console.error(`- ${failure}`);
  process.exit(1);
}

console.log(`checked frontend contracts: ${factoryContracts.length} factory files, ${actionContracts.length} actions, ${apiPathContracts.length} API paths, ${payloadKeys.length} payload keys`);
