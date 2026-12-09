// The editor is the heavy part of the page. The cards do not need it.
// These three files stay off the first load and arrive, in this order,
// the first time something actually opens Edit.
const EDITOR_SCRIPTS = ["keyframes.js", "keyframes-motion.js", "timeline.js"];
let _editorLoader = null;

function _staticSrc(file) {
  const sample = document.querySelector('script[src*="app.js"]');
  if (!sample) return "/static/" + file;
  return sample.src.replace(/app\.js(\?.*)?$/, file + "$1");
}

function _loadScript(src) {
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = src;
    s.onload = () => resolve();
    s.onerror = () => reject(new Error("Could not load " + src));
    document.body.appendChild(s);
  });
}

function loadEditor() {
  if (window.__openTimelineEditorImpl) return Promise.resolve();
  if (_editorLoader) return _editorLoader;
  _editorLoader = (async () => {
    for (const file of EDITOR_SCRIPTS) await _loadScript(_staticSrc(file));
    if (!window.__openTimelineEditorImpl) {
      throw new Error("timeline.js loaded without the editor");
    }
  })().catch((err) => {
    _editorLoader = null;
    throw err;
  });
  return _editorLoader;
}
window.loadEditor = loadEditor;

window.openTimelineEditor = function (seed, opts) {
  return loadEditor()
    .then(() => window.__openTimelineEditorImpl(seed, opts))
    .catch((err) => {
      alert("The editor didn't load. Refresh and try again.\n\n" + ((err && err.message) || err));
      throw err;
    });
};

window.ensureTimelineInit = function (opts) {
  return loadEditor().then(() => window.__ensureTimelineInitImpl(opts));
};

// ---- Filler-word detection ----
// Single-word fillers + the start tokens of two-word fillers ("you" needs a
// trailing "know", "i" needs a trailing "mean"). The detector handles the
// multi-word cases by peeking at the next word.
const _FILLER_SINGLE = new Set([
  "um", "uh", "uhh", "uhm", "umm", "er", "erm",
  "ah", "ahh", "hm", "hmm", "mm", "mhm",
  "like", "basically", "literally", "actually",
  "kinda", "sorta", "anyway", "anyways",
  "okay", "ok", "right", "well",
]);
const _FILLER_PAIRS = [
  // [first, second]  → "you know", "i mean", "sort of", "kind of"
  ["you", "know"],
  ["i", "mean"],
  ["sort", "of"],
  ["kind", "of"],
];
function _stripWord(s) {
  return (s || "").toLowerCase().replace(/[^a-z']/g, "");
}
function _detectFillerIndices(words) {
  // Returns a Set of indices into *words* that the user could safely cut.
  // Two-word fillers contribute BOTH indices.
  const flagged = new Set();
  if (!words || !words.length) return flagged;
  for (let i = 0; i < words.length; i++) {
    const w = _stripWord(words[i].word);
    if (!w) continue;
    if (_FILLER_SINGLE.has(w)) {
      // Filler-only when it stands on its own — guard against false positives
      // like "I like that" by checking word duration and surrounding gap. A
      // real filler "like" usually clocks <300 ms; semantic "like" is longer.
      // For an MVP we just flag all matches and let the user review.
      flagged.add(i);
      continue;
    }
    if (i + 1 < words.length) {
      const next = _stripWord(words[i + 1].word);
      for (const [a, b] of _FILLER_PAIRS) {
        if (w === a && next === b) {
          flagged.add(i);
          flagged.add(i + 1);
          break;
        }
      }
    }
  }
  return flagged;
}
function _updateFillerBanner(words) {
  const banner = $("fillerBanner");
  const countEl = $("fillerCount");
  if (!banner || !countEl) return;
  const flagged = _detectFillerIndices(words);
  if (flagged.size === 0) {
    banner.classList.add("hidden");
    return;
  }
  banner.classList.remove("hidden");
  countEl.textContent = `${flagged.size} filler word${flagged.size === 1 ? "" : "s"} detected`;
}

// Hook the filler banner update into the existing phrase-list render path.
// The button itself is wired below renderPhraseList.

// ---- Punchword heuristic (mirrors _is_punchword_candidate in app.py) ----
// Used by the transcript editor to mark which words will be auto-emphasised
// in the burn. Keep this list in sync with _PUNCHWORD_STOPLIST in app.py.
const _PUNCHWORD_STOPLIST = new Set([
  "a","an","the","and","or","but","if","then","else","so","because",
  "as","at","by","for","from","in","into","of","off","on","onto","out",
  "over","to","up","with","without","is","am","are","was","were","be",
  "been","being","do","does","did","done","have","has","had","having",
  "i","me","my","we","us","our","you","your","he","him","his","she",
  "her","it","its","they","them","their","this","that","these","those",
  "what","which","who","whom","whose","when","where","why","how","not",
  "no","yes","there","here","than","too","very","just","also","only",
  "any","all","some","each","every","other","another","again","once",
  "more","most","such","much","many","few","like","go","goes","get","got",
  "make","made","know","see","say","said","can","could","will","would",
  "should","may","might","must","shall","let","yeah","ok","okay","um",
  "uh","oh","well",
]);

function _isPunchwordCandidate(raw) {
  raw = (raw || "").trim();
  if (!raw) return false;
  if (/\d/.test(raw)) return true;
  const clean = raw.replace(/[^A-Za-z']/g, "");
  if (!clean) return false;
  if (_PUNCHWORD_STOPLIST.has(clean.toLowerCase())) return false;
  if (raw[0] === raw[0].toUpperCase() && raw !== raw.toUpperCase() &&
      /[a-z]/.test(raw)) {
    return true; // mid-sentence proper-noun cue
  }
  return clean.length >= 6;
}

function _selectGroupPunchwordIndices(group, maxPerGroup = 2) {
  const candidates = [];
  for (let i = 0; i < group.length; i++) {
    const text = (group[i].word || "").toString();
    if (_isPunchwordCandidate(text)) {
      const visibleLen = text.replace(/[^A-Za-z0-9']/g, "").length;
      candidates.push([-visibleLen, i]);
    }
  }
  candidates.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  return new Set(candidates.slice(0, maxPerGroup).map(c => c[1]));
}

// ---- Color themes ----
// Each theme also defines an *accent* used for non-active "punchword"
// emphasis (long words, numbers, proper nouns). Picked to contrast with
// both the primary and highlight without colliding with either.
const THEMES = [
  { name: "Classic",   primary: "#FFFFFF", highlight: "#FFD60A", outline: "#000000", accent: "#FF6B35" },
  { name: "TikTok",    primary: "#FFFFFF", highlight: "#00F2EA", outline: "#000000", accent: "#FF4D8F" },
  { name: "Fire",      primary: "#FFFFFF", highlight: "#FF4D4D", outline: "#1a0000", accent: "#FFD60A" },
  { name: "Neon",      primary: "#00FF88", highlight: "#FF00FF", outline: "#000000", accent: "#00CFFF" },
  { name: "Mint",      primary: "#FFFFFF", highlight: "#7CFFB2", outline: "#0a1f14", accent: "#FFB347" },
  { name: "Sunset",    primary: "#FFE4B5", highlight: "#FF6B35", outline: "#2a0f00", accent: "#FFD60A" },
  { name: "Mono",      primary: "#FFFFFF", highlight: "#AAAAAA", outline: "#000000", accent: "#666666" },
];

// Preset emoji rules — keyword and matching emoji
const EMOJI_PRESETS = [
  { keyword: "fire",    emoji: "🔥" },
  { keyword: "love",    emoji: "❤️" },
  { keyword: "money",   emoji: "💰" },
  { keyword: "laugh",   emoji: "😂" },
  { keyword: "wow",     emoji: "😮" },
  { keyword: "win",     emoji: "🏆" },
  { keyword: "sad",     emoji: "😢" },
  { keyword: "cool",    emoji: "😎" },
  { keyword: "crazy",   emoji: "🤯" },
  { keyword: "go",      emoji: "🚀" },
];

// ---- Element refs ----
const $ = (id) => document.getElementById(id);
const drop = $("drop"), fileInput = $("file"), fn = $("filename");
const sizeEl = $("size"), sizeVal = $("sizeVal");
const owEl = $("outlineWidth"), owVal = $("owVal");
const posEl = $("posY"), posVal = $("posVal");
const groupEl = $("group"), groupVal = $("groupVal");
const primaryEl = $("primary"), highlightEl = $("highlight"), outlineEl = $("outlineColor");
const accentEl = $("accent");
const go = $("go"), progress = $("progress"), barFill = $("barFill"), statusText = $("statusText");
const retryTranscribeBtn = $("retryTranscribeBtn");
const redropVideoBtn = $("redropVideoBtn");
const retryTranscribeHint = $("retryTranscribeHint");
const result = $("result"), player = $("player"), dl = $("dl");
const editor = $("editor"), rowCount = $("rowCount");
const renderBtn = $("renderBtn"), reEditBtn = $("reEditBtn");
const retranscribeBtn = $("retranscribeBtn");
const exportSrtBtn = $("exportSrtBtn");
const exportVttBtn = $("exportVttBtn");
const emojiRulesList = $("emojiRulesList"), addRuleBtn = $("addRuleBtn");
const emojiPresetsDiv = $("emojiPresets");
const previewWrap = $("audioPreviewWrap"), previewBtn = $("previewAudio");
const audioPreviewArea = $("audioPreviewArea"), audioPlayer = $("audioPlayer");
const audioPreviewStatus = $("audioPreviewStatus");
const sourcePlayer = $("sourcePlayer");
const phraseListEl = $("phraseList");

let currentFile = null;
let currentJobId = null;
let currentWords = []; // original words from transcription [{word, start, end}]
let audioBlobUrl = null;
let draftSaveTimer = null;
// While an upload/transcribe is in flight, never bounce back to the empty
// landing page — refreshJobsList used to see 0 localStorage IDs mid-upload
// and hide the progress UI (looked like 1–5% then "Choose a video to start").
let _ingestBusy = 0;
let _progressPhase = null; // "upload" | "transcribe" | null

// ---- Edit-tab undo / redo (transcript + style + emoji rules) ----
const EDIT_MAX_UNDO = 40;
let editUndoStack = [];
let editRedoStack = [];
let editHistSuspended = false;
let editHistoryArmed = false;

function editTabActive() {
  const btn = document.querySelector('.main-tab[data-tab="edit"]');
  return !!(btn && btn.classList.contains("active"));
}

function captureEditSnapshot() {
  const words = (typeof collectEditedWords === "function")
    ? collectEditedWords({ silent: true })
    : [];
  return JSON.stringify({
    words: words.length ? words : (currentWords || []),
    style: (typeof getStyle === "function") ? getStyle() : {},
    emoji_rules: (typeof getEmojiRules === "function") ? getEmojiRules() : {},
  });
}

function clearEditHistory() {
  editUndoStack = [];
  editRedoStack = [];
  editHistoryArmed = false;
  updateEditHistoryButtons();
}

function pushEditHistory() {
  if (editHistSuspended || !currentJobId) return;
  const snap = captureEditSnapshot();
  if (editUndoStack.length && editUndoStack[editUndoStack.length - 1] === snap) return;
  editUndoStack.push(snap);
  if (editUndoStack.length > EDIT_MAX_UNDO) editUndoStack.shift();
  editRedoStack = [];
  updateEditHistoryButtons();
}

function armEditHistory() {
  if (editHistSuspended || editHistoryArmed || !currentJobId) return;
  pushEditHistory();
  editHistoryArmed = true;
}

function disarmEditHistory() {
  editHistoryArmed = false;
}

function restoreEditSnapshot(snap) {
  if (!snap) return;
  const d = JSON.parse(snap);
  editHistSuspended = true;
  currentWords = _sanitizeWords(d.words || []);
  if (d.style && typeof applyStyle === "function") applyStyle(d.style);
  if (d.emoji_rules && typeof applyEmojiRules === "function") applyEmojiRules(d.emoji_rules);
  renderPhraseList(currentWords);
  updateRowCount();
  if (typeof updateFontPreview === "function") updateFontPreview();
  editHistSuspended = false;
  scheduleDraftSave();
  updateEditHistoryButtons();
}

function undoEdit() {
  if (!editUndoStack.length) return;
  editRedoStack.push(captureEditSnapshot());
  restoreEditSnapshot(editUndoStack.pop());
}

function redoEdit() {
  if (!editRedoStack.length) return;
  editUndoStack.push(captureEditSnapshot());
  restoreEditSnapshot(editRedoStack.pop());
}

function updateEditHistoryButtons() {
  const u = $("editUndoBtn");
  const r = $("editRedoBtn");
  if (u) u.disabled = !editUndoStack.length;
  if (r) r.disabled = !editRedoStack.length;
}

function bindEditHistoryArming(el) {
  if (!el) return;
  el.addEventListener("pointerdown", armEditHistory);
  el.addEventListener("focus", armEditHistory);
  el.addEventListener("pointerup", disarmEditHistory);
  el.addEventListener("blur", disarmEditHistory);
}

document.addEventListener("DOMContentLoaded", () => {
  const u = $("editUndoBtn");
  const r = $("editRedoBtn");
  if (u) u.onclick = () => undoEdit();
  if (r) r.onclick = () => redoEdit();
  updateEditHistoryButtons();
});

document.addEventListener("keydown", (e) => {
  if (!editTabActive() || !currentJobId) return;
  const mod = e.metaKey || e.ctrlKey;
  if (!mod) return;
  const key = e.key.toLowerCase();
  if (key === "z") {
    e.preventDefault();
    if (e.shiftKey) redoEdit();
    else undoEdit();
  } else if (key === "y") {
    e.preventDefault();
    redoEdit();
  }
});

// ---- Audio engine tab state ----
// "ffmpeg" or "auphonic". Defaults to ffmpeg; only switches if tabs are present.
let activeAudioTab = "ffmpeg";

const ffmpegTabContent     = $("ffmpegTabContent");
const auphonicTabContent   = $("auphonicTabContent");    // null when auphonic_enabled=false
const elevenlabsTabContent = $("elevenlabsTabContent");  // null when elevenlabs_enabled=false
const dolbyTabContent      = $("dolbyTabContent");       // null when dolby_enabled=false
const audioTabsEl          = $("audioTabs");             // null when no AI provider enabled

const audioTabContents = {
  ffmpeg: ffmpegTabContent,
  auphonic: auphonicTabContent,
  elevenlabs: elevenlabsTabContent,
  dolby: dolbyTabContent,
};

function showAudioTabContent(name) {
  for (const [key, el] of Object.entries(audioTabContents)) {
    if (!el) continue;
    el.classList.toggle("hidden", key !== name);
  }
}

if (audioTabsEl) {
  audioTabsEl.addEventListener("click", (e) => {
    const btn = e.target.closest(".audio-tab");
    if (!btn) return;
    const tab = btn.dataset.tab;
    if (tab === activeAudioTab) return;
    activeAudioTab = tab;
    audioTabsEl.querySelectorAll(".audio-tab").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    showAudioTabContent(tab);
    updateAudioPreviewVisibility();
    scheduleDraftSave();
  });
}

// ---- Auphonic presets ----
const AUPHONIC_PRESETS = {
  interview:    { speech_isolation: true,  adaptive_leveler: true,  noise_hum_reduction: true,  highpass: true,  loudness_lufs: -16 },
  podcast:      { speech_isolation: true,  adaptive_leveler: true,  noise_hum_reduction: true,  highpass: true,  loudness_lufs: -16 },
  storytelling: { speech_isolation: true,  adaptive_leveler: true,  noise_hum_reduction: false, highpass: true,  loudness_lufs: -14 },
  cleanroom:    { speech_isolation: false, adaptive_leveler: true,  noise_hum_reduction: false, highpass: false, loudness_lufs: -16 },
};

// State for preset-only fields (no direct toggles in UI)
let auphonicNoiseHumReduction = true;
let auphonicHighpass = true;

function applyAuphonicPreset(name) {
  const p = AUPHONIC_PRESETS[name];
  if (!p) return;
  const si  = $("auphonicSpeechIsolation");
  const al  = $("auphonicAdaptiveLeveler");
  const ld  = $("auphonicLoudness");
  if (si)  si.checked  = p.speech_isolation;
  if (al)  al.checked  = p.adaptive_leveler;
  if (ld)  ld.value    = p.loudness_lufs !== null ? String(p.loudness_lufs) : "";
  auphonicNoiseHumReduction = p.noise_hum_reduction;
  auphonicHighpass          = p.highpass;
  // Mark active preset button
  if (auphonicTabContent) {
    auphonicTabContent.querySelectorAll(".auphonic-preset-btn").forEach(b => {
      b.classList.toggle("active", b.dataset.preset === name);
    });
  }
  scheduleDraftSave();
}

// Apply default preset on load (Interview) — only if elements exist
if ($("auphonicSpeechIsolation")) {
  applyAuphonicPreset("interview");
  auphonicTabContent.querySelectorAll(".auphonic-preset-btn").forEach(btn => {
    btn.addEventListener("click", () => applyAuphonicPreset(btn.dataset.preset));
  });
}

// ---- Audio toggle visibility ----
// The audio preview panel lives inside the editor section (available after transcription).
// Filter null in case any checkbox is omitted from the rendered HTML
// (e.g. by a Jinja conditional). Without the filter a missing element would
// throw on .addEventListener / .checked and crash the rest of init.
const audioCheckboxes = ["noiseReduction", "voiceBoost", "loudnessNorm", "voiceClarity"]
  .map($)
  .filter(Boolean);

function updateAudioPreviewVisibility() {
  if (activeAudioTab !== "ffmpeg") {
    // Auphonic mode: no preview panel
    previewWrap.classList.add("hidden");
    audioPreviewArea.classList.add("hidden");
    return;
  }
  const anyOn = audioCheckboxes.some(cb => cb.checked);
  if (anyOn && currentJobId) {
    previewWrap.classList.remove("hidden");
  } else {
    previewWrap.classList.add("hidden");
    audioPreviewArea.classList.add("hidden");
  }
}

audioCheckboxes.forEach(cb => cb.addEventListener("change", updateAudioPreviewVisibility));

// ---- Instagram Pro preset ----
$("instagramPreset").onclick = () => {
  pushEditHistory();
  $("noiseReduction").checked = true;
  $("voiceBoost").checked = true;
  $("loudnessNorm").checked = true;
  $("voiceClarity").checked = true;
  updateAudioPreviewVisibility();
  scheduleDraftSave();
};

// ---- Themes ----
const themesDiv = $("themes");
THEMES.forEach((t, i) => {
  const b = document.createElement("div");
  b.className = "theme" + (i === 0 ? " active" : "");
  b.textContent = t.name;
  b.onclick = () => {
    pushEditHistory();
    document.querySelectorAll(".theme").forEach(x => x.classList.remove("active"));
    b.classList.add("active");
    primaryEl.value = t.primary;
    highlightEl.value = t.highlight;
    outlineEl.value = t.outline;
    if (accentEl && t.accent) accentEl.value = t.accent;
    scheduleDraftSave();
  };
  themesDiv.appendChild(b);
});

// ---- Viral Presets click handler ----
const VIRAL_PRESETS = {
  hormozi: { font: "Montserrat Thin Black", size: 64, primary: "#FFFFFF", highlight: "#FFD60A", accent: "#00FF88", outline: "#000000", outlineWidth: 4, allCaps: true, shadow: 2 },
  mrbeast: { font: "Integral CF", fontFallback: "Anton", size: 68, primary: "#FFFFFF", highlight: "#00F2EA", accent: "#FF0055", outline: "#000000", outlineWidth: 5, allCaps: true, shadow: 3 },
  neon:    { font: "Bebas Neue", size: 72, primary: "#00FF88", highlight: "#FF00FF", accent: "#00CFFF", outline: "#110022", outlineWidth: 3, allCaps: true, shadow: 2 },
  karaoke: { font: "DM Sans", size: 56, primary: "#F8FAFC", highlight: "#6366F1", accent: "#EC4899", outline: "#0F172A", outlineWidth: 2, allCaps: false, shadow: 1 },
};

document.querySelectorAll("#viralPresets .theme").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#viralPresets .theme").forEach(x => x.classList.remove("active"));
    btn.classList.add("active");
    const presetKey = btn.dataset.preset;
    const p = VIRAL_PRESETS[presetKey];
    if (!p) return;
    const fontEl = $("font");
    if (fontEl) fontEl.value = resolveAvailableFont(p.font, p.fontFallback);
    if (sizeEl) { sizeEl.value = p.size; sizeVal.textContent = p.size; }
    if (primaryEl) primaryEl.value = p.primary;
    if (highlightEl) highlightEl.value = p.highlight;
    if (accentEl) accentEl.value = p.accent;
    if (outlineEl) outlineEl.value = p.outline;
    if (owEl) { owEl.value = p.outlineWidth; owVal.textContent = p.outlineWidth; }
    const capsEl = $("allCaps");
    if (capsEl) capsEl.checked = p.allCaps;
    // #shadow is a checkbox and getStyle() reads .checked, so assigning
    // .value here silently did nothing and every preset's shadow was lost.
    // The preset's number is a depth the style model doesn't carry, so any
    // non-zero value means "shadow on".
    const shadowEl = $("shadow");
    if (shadowEl) shadowEl.checked = !!p.shadow;
    scheduleDraftSave();
  });
});

// ---- Live labels ----
sizeEl.oninput  = () => { sizeVal.textContent = sizeEl.value; scheduleDraftSave(); };
owEl.oninput    = () => { owVal.textContent = owEl.value; scheduleDraftSave(); };
posEl.oninput   = () => { posVal.textContent = posEl.value + "%"; scheduleDraftSave(); };
(function wireHookControls() {
  const hd = $("hookDuration");
  const hv = $("hookDurationVal");
  if (hd) {
    hd.oninput = () => {
      if (hv) hv.textContent = (parseFloat(hd.value) || 2.5).toFixed(1) + "s";
      scheduleDraftSave();
    };
  }
  ["hookFont", "headlineBanner", "hookFullBanner"].forEach((id) => {
    const el = $(id);
    if (!el) return;
    el.addEventListener("input", scheduleDraftSave);
    el.addEventListener("change", scheduleDraftSave);
  });
})();
groupEl.oninput = () => {
  pushEditHistory();
  const edited = collectEditedWords({ silent: true });
  if (edited.length) currentWords = edited;
  groupVal.textContent = groupEl.value;
  renderPhraseList(currentWords);
  updateRowCount();
  scheduleDraftSave();
};

["font", "primary", "highlight", "accent", "outlineColor", "allCaps", "shadow", "smoothTimings", "punchwordEmphasis", "reframeEnabled"].forEach(id => {
  const el = $(id);
  if (!el) return;
  bindEditHistoryArming(el);
  el.addEventListener("input", scheduleDraftSave);
  el.addEventListener("change", scheduleDraftSave);
});
[sizeEl, owEl, posEl].forEach(bindEditHistoryArming);

// ---- Font preview ----
// Pull a list of TTF/OTF files from the backend and inject @font-face rules
// so the dropdown values render in their actual typeface inside the preview.
// Filename → CSS font-family is best-effort: we strip the extension, replace
// dashes/underscores with spaces, and let the browser pick by exact match
// against the dropdown's option values. Anything that doesn't match falls
// back to the platform sans (still useful for size/color/outline checks).
// Track which subtitle families have actually finished downloading. The
// preview's canvas.measureText() silently falls back to the system default
// (much wider) until the real TTF lands, so we kick off explicit loads and
// re-render the preview the moment the active family becomes available.
const _loadedSubtitleFonts = new Set();

// Families whose UI name does not normalise to their filename stem. The name
// inside the TTF is what libass matches server-side, so these UI values are
// correct and must NOT be renamed -- only the browser-side filename lookup
// needs the hint. "Montserrat Thin Black" is genuinely the family name inside
// Montserrat-Black.ttf; without this entry that face never registered an
// @font-face, so the preview measured a system face while the render used
// Montserrat.
const FONT_FILE_ALIASES = {
  "Montserrat Thin Black": "Montserrat-Black.ttf",
};

// UI family names that resolved to a file on disk. Fonts offered in the
// dropdown but not bundled (the commercial faces noted in fonts/README.md)
// stay out, so the dropdown can disable them instead of letting the user pick
// one that silently falls back to a system face in preview AND render.
const _availableSubtitleFonts = new Set();

async function _registerSubtitleFonts() {
  let fonts = [];
  try {
    const res = await fetch("/list-fonts");
    fonts = (await res.json()).fonts || [];
  } catch { return; }
  const wanted = Array.from(document.querySelectorAll("#font option"))
    .map(o => o.value);
  const norm = s => s.toLowerCase().replace(/[-_\s]+/g, "");
  const styleEl = document.createElement("style");
  let css = "";
  const resolved = [];
  for (const family of wanted) {
    const target = norm(family);
    const alias = FONT_FILE_ALIASES[family];
    const match = (alias && fonts.includes(alias)) ? alias : fonts.find(f => {
      const stem = f.replace(/\.[^.]+$/, "");
      return norm(stem) === target || norm(stem).includes(target) || target.includes(norm(stem));
    });
    if (!match) continue;
    _availableSubtitleFonts.add(family);
    resolved.push(family);
    const url = `/fonts/${encodeURIComponent(match)}`;
    css += `@font-face { font-family: ${JSON.stringify(family)}; src: url("${url}"); font-display: swap; }\n`;
  }
  // Install the @font-face rules BEFORE asking for the downloads. Calling
  // document.fonts.load() first resolves against a family the document does
  // not have yet: it succeeds immediately, fetches nothing, and leaves
  // _loadedSubtitleFonts empty -- so no subtitle font was ever downloaded and
  // the preview went on measuring a system face, which is the race the
  // explicit load exists to prevent.
  styleEl.textContent = css;
  document.head.appendChild(styleEl);
  _markUnavailableFontOptions();
  if (!(document.fonts && document.fonts.load)) return;
  await Promise.all(resolved.map(family =>
    document.fonts.load(`16px "${family}"`).then(faces => {
      // load() resolves with the matching faces; an empty array means the
      // family still is not known, so do not claim it is ready.
      if (!faces || !faces.length) return;
      _loadedSubtitleFonts.add(family);
      // If the user is currently looking at this family, re-measure.
      if ($("font") && $("font").value === family) {
        updateFontPreview();
      }
    }).catch(() => { /* missing or malformed TTF -> silent fallback */ })
  ));
}

// Grey out the fonts that are not on disk. Driven by /list-fonts rather than a
// hardcoded list, so dropping a TTF into fonts/ re-enables its option without
// a code change. If /list-fonts fails, the set stays empty and this never
// runs, so a transient error cannot disable the whole dropdown.
function _markUnavailableFontOptions() {
  const suffix = " (not installed)";
  document.querySelectorAll("#font option").forEach(o => {
    const ok = _availableSubtitleFonts.has(o.value);
    o.disabled = !ok;
    if (!ok && !o.textContent.endsWith(suffix)) o.textContent += suffix;
  });
}

// First candidate family that is actually on disk. Presets name the face they
// were designed around even when it is a commercial font this repo cannot
// ship; falling back to a bundled face beats rendering in a silent substitute.
function resolveAvailableFont(...candidates) {
  for (const c of candidates) {
    if (c && _availableSubtitleFonts.has(c)) return c;
  }
  return candidates.find(Boolean) || "";
}
_registerSubtitleFonts();

const fontPreviewWord = $("fontPreviewWord");
const fontPreviewText = $("fontPreviewText");
const fontPreviewStage = $("fontPreviewStage");
let _fontPreviewMeasureCtx = null;

// Burn-canvas dimensions for the active job. Defaults to 1080×1920 (9:16
// short-form) until the backend reports the real ones; updated on every job
// switch and whenever Quality Boost toggles. The preview frame's aspect ratio
// and font scaling key off these so the preview matches the actual render.
let _previewCanvas = { w: 1080, h: 1920, qualityBoost: false };

async function refreshPreviewCanvas(jobId) {
  if (!jobId) return;
  try {
    const res = await fetch(`/job-canvas/${jobId}`);
    if (!res.ok) return;
    const data = await res.json();
    if (data.error) return;
    _previewCanvas = {
      w: data.burn_width || 1080,
      h: data.burn_height || 1920,
      qualityBoost: !!data.quality_boost,
    };
    if (fontPreviewStage) {
      fontPreviewStage.style.aspectRatio = `${_previewCanvas.w} / ${_previewCanvas.h}`;
      // Lock the long-edge cap so wide videos don't blow out the panel.
      fontPreviewStage.style.maxWidth =
        _previewCanvas.w >= _previewCanvas.h ? "320px" : "220px";
      // Drop in a representative frame from the source so the user sees the
      // subtitle landing on actual footage. Cache-bust per session only —
      // the backend regenerates when the source mtime changes.
      fontPreviewStage.style.backgroundImage = `url(/job-poster/${jobId}.jpg)`;
      fontPreviewStage.style.backgroundSize = "cover";
      fontPreviewStage.style.backgroundPosition = "center";
      fontPreviewStage.classList.add("has-poster");
    }
    updateFontPreview();
  } catch { /* offline / unknown job — keep defaults */ }
}

function _hexToRgb(hex) {
  const m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex || "");
  return m ? [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)] : [0, 0, 0];
}

function updateFontPreview() {
  if (!fontPreviewWord) return;
  const family = $("font").value;
  const size = parseInt(sizeEl.value, 10) || 56;
  const primary = primaryEl.value;
  const outlineColor = outlineEl.value;
  const outlineWidth = parseInt(owEl.value, 10) || 0;
  const allCaps = $("allCaps").checked;
  const shadow = $("shadow").checked;
  const posY = parseInt(posEl.value, 10) || 85;
  const text = (fontPreviewText && fontPreviewText.value.trim()) || "Wait for it…";

  // Scale font-size from the burn canvas (after any Quality Boost upscale)
  // to the preview frame's pixel height so size/position look proportionally
  // honest for THIS job's actual output, not a hard-coded 1080-tall canvas.
  const stageH = fontPreviewStage ? fontPreviewStage.clientHeight : 240;
  const stageW = fontPreviewStage ? fontPreviewStage.clientWidth : 135;
  const canvasH = _previewCanvas.h || 1080;
  const previewSize = Math.max(10, Math.round(size * (stageH / canvasH)));
  // Mirror the renderer's behaviour: words wider than the 78% safe area get
  // hyphen-broken across lines instead of being shrunk. Use canvas
  // measureText so the break math matches the actual font's pixel width
  // (heavy slab fonts are way wider than a flat 0.55-per-char estimate).
  const safeW = stageW * 0.78;
  const measure = (() => {
    if (!_fontPreviewMeasureCtx) {
      _fontPreviewMeasureCtx = document
        .createElement("canvas")
        .getContext("2d");
    }
    const ctx = _fontPreviewMeasureCtx;
    const allCapsBool = $("allCaps").checked;
    // No weight override here — see CSS comment on .font-preview-word. Most
    // display fonts ship one weight; faking 900 makes measureText report
    // 25–30% wider than the actual ASS render produces.
    ctx.font = `${previewSize}px "${family}", "Arial Black", sans-serif`;
    return (s) => ctx.measureText(allCapsBool ? s.toUpperCase() : s).width;
  })();
  // Mirrors NO_SHRINK_MAX_CHARS in app.py — words this length or shorter
  // are never broken or shrunk even if they brush the safe area.
  const NO_BREAK_MAX_CHARS = 15;
  function hyphenateWord(w) {
    if (w.length <= NO_BREAK_MAX_CHARS) return w;
    if (measure(w) <= safeW) return w;
    // Find the minimum number of lines N such that the word can be split
    // into N roughly-even chunks where every chunk (with its trailing
    // hyphen, except the last) fits the safe area. Greedy max-pack would
    // give "INTERNAT-/IONALIZ-/ATION" (3 lines, last too short); even
    // splits at N=2 gives "INTERNATI-/ONALIZATION" if that fits.
    function fitsAt(n) {
      for (let k = 0; k < n; k++) {
        const start = Math.floor((w.length * k) / n);
        const end = Math.floor((w.length * (k + 1)) / n);
        const piece = w.slice(start, end) + (k < n - 1 ? "-" : "");
        if (measure(piece) > safeW) return false;
      }
      return true;
    }
    let n = 2;
    while (n < w.length && !fitsAt(n)) n += 1;
    const out = [];
    for (let k = 0; k < n; k++) {
      const start = Math.floor((w.length * k) / n);
      const end = Math.floor((w.length * (k + 1)) / n);
      out.push(w.slice(start, end) + (k < n - 1 ? "-" : ""));
    }
    return out.join("\n");
  }
  const wrapped = (text || "")
    .split(/\s+/)
    .map(hyphenateWord)
    .join(" ");

  fontPreviewWord.style.fontFamily = `"${family}", "Arial Black", sans-serif`;
  fontPreviewWord.style.fontSize = `${previewSize}px`;
  fontPreviewWord.style.color = primary;
  fontPreviewWord.style.textTransform = allCaps ? "uppercase" : "none";
  fontPreviewWord.style.top = `${posY}%`;
  // Push lines apart so a thick text-shadow outline on one line doesn't
  // overlap the outline of the next line and merge into a black blob.
  // Each pixel of outline needs roughly 2× the room (top + bottom).
  const previewOutline = Math.round(outlineWidth * (stageH / canvasH));
  const extraGap = (previewOutline * 2) / Math.max(1, previewSize);
  fontPreviewWord.style.lineHeight = (1.1 + extraGap).toFixed(3);

  // Build a multi-direction text-shadow stack to mimic libass's outline +
  // optional drop shadow. Browsers have no true text-stroke, and the outline
  // width has to be scaled from 1080-canvas pixels to preview pixels or it
  // visually overwhelms the smaller preview text.
  const layers = [];
  if (previewOutline > 0) {
    const w = previewOutline;
    for (let dx = -w; dx <= w; dx++) {
      for (let dy = -w; dy <= w; dy++) {
        if (dx === 0 && dy === 0) continue;
        layers.push(`${dx}px ${dy}px 0 ${outlineColor}`);
      }
    }
  }
  if (shadow) {
    const [r, g, b] = _hexToRgb(outlineColor);
    layers.push(`3px 4px 6px rgba(${r}, ${g}, ${b}, 0.65)`);
  }
  fontPreviewWord.style.textShadow = layers.join(", ");
  fontPreviewWord.style.whiteSpace = "pre-line";
  fontPreviewWord.textContent = wrapped;
}

// Wire every style control to update the preview live, in addition to the
// draft-save path that's already attached.
["font", "size", "primary", "outlineColor", "outlineWidth", "allCaps", "shadow", "posY"].forEach(id => {
  const el = $(id);
  if (!el) return;
  el.addEventListener("input", updateFontPreview);
  el.addEventListener("change", updateFontPreview);
});
// Repaint the transcript when the accent color or punchword toggle change
// — those decide which words get tinted.
if (accentEl) {
  accentEl.addEventListener("input", () => {
    if (currentWords && currentWords.length) renderPhraseList(currentWords);
  });
}
if ($("punchwordEmphasis")) {
  $("punchwordEmphasis").addEventListener("change", () => {
    if (currentWords && currentWords.length) renderPhraseList(currentWords);
  });
}

if ($("font")) {
  // When the dropdown switches families, force a font load before measuring.
  $("font").addEventListener("change", async () => {
    const fam = $("font").value;
    if (document.fonts && document.fonts.load && !_loadedSubtitleFonts.has(fam)) {
      try {
        await document.fonts.load(`16px "${fam}"`);
        _loadedSubtitleFonts.add(fam);
      } catch { /* fallback */ }
      updateFontPreview();
    }
  });
}
if (fontPreviewText) fontPreviewText.addEventListener("input", updateFontPreview);
// Quality Boost upscales the burn canvas — re-fetch dimensions when toggled.
if ($("qualityBoost")) {
  $("qualityBoost").addEventListener("change", () => {
    if (currentJobId) refreshPreviewCanvas(currentJobId);
  });
}
// Theme buttons mutate primary/outline directly via .value = …, which doesn't
// fire input events — so refresh after click.
document.addEventListener("click", (e) => {
  if (e.target && e.target.classList && e.target.classList.contains("theme")) {
    setTimeout(updateFontPreview, 0);
  }
});
updateFontPreview();

// Wire the ElevenLabs sliders so their pill labels update live.
const elevenWet = $("elevenWetMix");
const elevenGain = $("elevenGain");
if (elevenWet) {
  elevenWet.oninput = () => {
    $("elevenWetMixVal").textContent = elevenWet.value + "%";
    scheduleDraftSave();
  };
}
if (elevenGain) {
  elevenGain.oninput = () => {
    const v = parseFloat(elevenGain.value);
    $("elevenGainVal").textContent = (v > 0 ? "+" : "") + v + " dB";
    scheduleDraftSave();
  };
}

const dolbySpeechIso = $("dolbySpeechIsolation");
if (dolbySpeechIso) {
  dolbySpeechIso.oninput = () => {
    $("dolbySpeechIsolationVal").textContent = dolbySpeechIso.value;
    scheduleDraftSave();
  };
}

const auphonicWetEl = $("auphonicWetMix");
if (auphonicWetEl) {
  auphonicWetEl.oninput = () => {
    $("auphonicWetMixVal").textContent = auphonicWetEl.value + "%";
    scheduleDraftSave();
  };
}
const auphonicGainEl = $("auphonicGain");
if (auphonicGainEl) {
  auphonicGainEl.oninput = () => {
    const v = parseFloat(auphonicGainEl.value);
    $("auphonicGainVal").textContent = (v > 0 ? "+" : "") + v + " dB";
    scheduleDraftSave();
  };
}

const audioOffsetEl = $("audioOffset");
function _updateAudioOffsetLabel() {
  if (!audioOffsetEl) return;
  const v = parseFloat(audioOffsetEl.value);
  const sign = v > 0 ? "+" : "";
  $("audioOffsetVal").textContent = sign + v.toFixed(2) + "s";
}
if (audioOffsetEl) {
  audioOffsetEl.oninput = () => {
    _updateAudioOffsetLabel();
    scheduleDraftSave();
  };
}

["noiseReduction", "voiceBoost", "loudnessNorm", "voiceClarity", "auphonicSpeechIsolation", "auphonicAdaptiveLeveler", "auphonicLoudness", "elevenVoiceBoost", "elevenLoudnessNorm", "elevenVoiceClarity", "dolbyContentType", "dolbyNoiseReduction", "dolbyDynamics", "dolbyLoudness"].forEach(id => {
  const el = $(id);
  if (!el) return;
  el.addEventListener("change", scheduleDraftSave);
});

// ---- Drag & drop ----
// No click handler here: the drop zone's inner element is a <label for="file">,
// so the browser opens the picker itself. Calling fileInput.click() as well
// would fire the picker twice.
if (drop) {
  ["dragenter", "dragover"].forEach(ev =>
    drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add("hover"); }));
  ["dragleave", "drop"].forEach(ev =>
    drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove("hover"); }));
  drop.addEventListener("drop", e => {
    if (e.dataTransfer.files.length) handleFiles(e.dataTransfer.files);
  });
}
if (fileInput) {
  fileInput.onchange = () => { if (fileInput.files.length) handleFiles(fileInput.files); };
}

// Mirrors ALLOWED_EXT in app.py. The server rejects anything else with a 400,
// so screen for it here and say so rather than letting the upload fail.
const ACCEPTED_VIDEO_EXT = ["mp4", "mov", "mkv", "webm", "avi", "m4v"];

// The server identifies uploads by extension too, so a phone file that
// arrives without a usable one is refused at both ends. When the browser
// tells us the MIME type we can supply the matching extension ourselves.
const MIME_TO_EXT = {
  "video/mp4": "mp4",
  "video/quicktime": "mov",
  "video/x-quicktime": "mov",
  "video/x-matroska": "mkv",
  "video/webm": "webm",
  "video/avi": "avi",
  "video/x-msvideo": "avi",
  "video/x-m4v": "m4v",
  "video/m4v": "m4v",
};

function videoExtOf(f) {
  const parts = (f.name || "").split(".");
  return parts.length > 1 ? parts.pop().toLowerCase() : "";
}

function isAcceptedVideo(f) {
  if (ACCEPTED_VIDEO_EXT.includes(videoExtOf(f))) return true;
  // iOS and some Android pickers hand over names the server won't recognise
  // ("capturedvideo", "image.mov" variants, or no extension at all), so trust
  // the MIME type when it maps onto a format we support.
  return !!MIME_TO_EXT[(f.type || "").toLowerCase()];
}

// Give the file a name the server will accept, without touching its bytes.
function normalizeVideoFile(f) {
  if (ACCEPTED_VIDEO_EXT.includes(videoExtOf(f))) return f;
  const ext = MIME_TO_EXT[(f.type || "").toLowerCase()];
  if (!ext) return f;
  const base = (f.name || "video").replace(/\.[^.]*$/, "") || "video";
  try {
    return new File([f], `${base}.${ext}`, { type: f.type });
  } catch (e) {
    return f;   // very old browsers: send it as-is and let the server answer
  }
}

/** Does this drop look like recap material rather than one video to caption? */
function _looksLikeRecapDrop(all) {
  const images = all.filter((f) => /^image\//.test(f.type || "") ||
    /\.(jpe?g|png|webp|gif|bmp|heic|heif)$/i.test(f.name || ""));
  const videos = all.filter(isAcceptedVideo);
  // Any photos at all, or a pile of clips — neither fits "transcribe one video".
  return images.length > 0 || videos.length >= 4;
}

/** True while the welcome screen ("What are you making?") is what is showing. */
function _onWelcomeScreen() {
  const empty = document.getElementById("emptyState");
  return !!empty && !empty.classList.contains("hidden");
}

/** Hand a drop off to the Recap importer instead of rejecting it. */
function _divertToRecapImport(all) {
  try { localStorage.setItem("recapMode", "1"); } catch (e) { /* ignore */ }
  const empty = document.getElementById("emptyState");
  const shell = document.getElementById("appShell");
  const header = document.getElementById("appHeader");
  if (empty) empty.classList.add("hidden");
  if (shell) shell.classList.remove("hidden");
  if (header) header.classList.remove("hidden");
  if (typeof showStudioPiece === "function") showStudioPiece("recap");
  else setActiveTab("compilation");
  const panel = document.getElementById("recapReelPanel");
  if (panel && panel.scrollIntoView) panel.scrollIntoView({ block: "start" });
  const dt = new DataTransfer();
  all.forEach((f) => { try { dt.items.add(f); } catch (e) { /* ignore */ } });
  if (typeof recapImportFiles === "function") recapImportFiles(dt.files);
}

function handleFiles(files) {
  const all = Array.from(files);
  const videos = all.filter(isAcceptedVideo).map(normalizeVideoFile);

  // Photos and big piles of clips are recap material, not something to
  // transcribe. Offer the right door instead of an error the user has to
  // recover from by re-dragging everything.
  // A handful of videos on the welcome screen is looked at first (below),
  // and that look can recommend Recap itself -- so it is not asked here.
  // Photos, or more than the look takes at once, still get the question.
  const lookFirst = _onWelcomeScreen() && videos.length === all.length &&
    videos.length > 0 && videos.length <= TPL_MAX_VIDEOS;
  if (!lookFirst && _looksLikeRecapDrop(all)) {
    const images = all.length - videos.length;
    const ok = confirm(
      `This looks like recap material — ${all.length} file(s)` +
      (images > 0 ? `, including ${images} photo(s)` : "") + ".\n\n" +
      "OK = import them for an event recap (bulk, no transcription).\n" +
      "Cancel = " + (videos.length
        ? `transcribe the ${videos.length} video(s) one at a time instead.`
        : "do nothing (photos can't be transcribed).")
    );
    if (ok) { _divertToRecapImport(all); return; }
    if (!videos.length) return;
  }

  if (!videos.length) {
    const names = all.map(f => f.name).join(", ");
    alert(all.length
      ? `Can't use ${names}.\n\nSupported formats: ${ACCEPTED_VIDEO_EXT.join(", ")}.` +
        "\n\nBuilding an event recap? Open the Recap card and drop the photos there."
      : "Please select video files.");
    return;
  }
  const skipped = all.filter(f => !isAcceptedVideo(f));
  if (skipped.length) {
    alert(`Skipping ${skipped.map(f => f.name).join(", ")} — supported formats are ${ACCEPTED_VIDEO_EXT.join(", ")}.`);
  }

  // On the welcome screen nothing has been chosen yet, so a video -- or a
  // few -- is a question: "what is this, what should I make?", not an
  // instruction to caption it. Answer the question first; every template is
  // still offered there. Inside the app (the Ingest drop zone) a drop means
  // what it always meant.
  if (videos.length <= TPL_MAX_VIDEOS && _onWelcomeScreen() && typeof openTemplateSetup === "function") {
    const dropped = videos.map((f) => ({ kind: "file", file: f, name: f.name }));
    const open = document.getElementById("tplSetup");
    if (open && !open.hidden && _tplSetupKey && TEMPLATE_SETUPS[_tplSetupKey]) {
      // A template's window is already up: the drop is for that template.
      if (_tplSetupBusy) return;
      _tplSetupFiles = TEMPLATE_SETUPS[_tplSetupKey].multi
        ? _tplSetupFiles.concat(dropped).slice(0, TPL_MAX_VIDEOS) : dropped.slice(0, 1);
      if (document.getElementById("tplSetupFiles")) { _tplRenderFileList(); return; }
    }
    if (openTemplateSetup("auto", { files: dropped, start: true })) return;
  }

  // Large files often fail on Replit as one long POST (proxy timeout → "network error").
  // Warn for any big video, not only iPhone MOVs; chunked upload handles the rest.
  const bigFile = videos.find((f) => f.size > 80 * 1024 * 1024);
  if (bigFile) {
    const mb = Math.round(bigFile.size / (1024 * 1024));
    const name = (bigFile.name || "").toLowerCase();
    const isPhoneMov = name.endsWith(".mov") || name.endsWith(".m4v");
    const ok = confirm(
      `"${bigFile.name}" is ~${mb} MB.\n\n` +
      "Studio will upload in small chunks (more reliable than one long transfer). " +
      "Keep this tab open until the bar hits 100%.\n\n" +
      (isPhoneMov
        ? "Tip: iPhone → export Most Compatible / H.264 MP4 is often much smaller.\n\n"
        : "Tip: a 1080p H.264 MP4 of the same clip is usually far smaller and still sharp enough for captions.\n\n") +
      "OK = upload now.\nCancel = compress first, then try again."
    );
    if (!ok) return;
  }

  // Leave the empty hero immediately so the user sees Ingest progress.
  _ingestBusy += 1;
  const emptyEl = document.getElementById("emptyState");
  const shellEl = document.getElementById("appShell");
  const headerEl = document.getElementById("appHeader");
  if (emptyEl) emptyEl.classList.add("hidden");
  if (shellEl) shellEl.classList.remove("hidden");
  if (headerEl) headerEl.classList.remove("hidden");

  // Always auto-start upload + transcription on drop/pick. Staging a file and
  // waiting for "Transcribe" looked broken once the user already had jobs
  // (filename appeared, nothing happened).
  currentFile = null;
  if (fn) {
    fn.textContent = videos.length === 1
      ? `Uploading ${videos[0].name}…`
      : `Uploading ${videos.length} videos…`;
  }
  const emptyStatus = $("emptyPickStatus");
  if (emptyStatus) {
    emptyStatus.textContent = videos.length === 1
      ? `Uploading ${videos[0].name}…`
      : `Uploading ${videos.length} videos…`;
  }
  if (go) go.disabled = true;
  // Show Ingest + progress bar right away (don't wait for XHR to start).
  if (typeof setActiveTab === "function") setActiveTab("ingest");
  if (result) result.classList.add("hidden");
  if (editor) editor.classList.add("hidden");
  if (progress) {
    progress.classList.remove("hidden");
    if (barFill) barFill.style.width = "3%";
    if (statusText) {
      statusText.textContent = videos.length === 1
        ? `Uploading ${videos[0].name}…`
        : `Uploading ${videos.length} videos…`;
    }
  }

  Promise.all(videos.map((f, idx) => uploadAndTranscribe(f, getPreCleanFlag(), idx === 0)))
    .then(ids => {
      const ok = ids.filter(Boolean).length;
      const failed = ids.length - ok;
      if (fn) {
        if (!ok) fn.textContent = "Upload failed — see the error above.";
        else if (failed) fn.textContent = `${ok} uploaded, ${failed} failed — transcribing…`;
        else fn.textContent = ids.length === 1
          ? `${videos[0].name} — transcribing…`
          : `${ok} videos uploaded — transcribing…`;
      }
      if (go) go.disabled = false;
    })
    .finally(() => {
      _ingestBusy = Math.max(0, _ingestBusy - 1);
      // Re-evaluate empty vs shell now that the in-flight gate dropped.
      renderJobsList();
    });
}
// Expose for the early empty-state script in index.html.
window.handleFiles = handleFiles;

function getPreCleanFlag() {
  // Pre-clean checkbox removed from Ingest — never denoise on upload/retranscribe
  // from this UI. Backend still accepts pre_clean if a client sends it.
  return false;
}

// Stable palette for SPEAKER_00…N (Host/Guest first, then extras).
const DEFAULT_SPEAKER_PALETTE = [
  "#FFD700", "#00E5FF", "#a3be8c", "#b48ead", "#d08770",
  "#88c0d0", "#bf616a", "#5e81ac", "#ebcb8b", "#c084fc",
];

function defaultSpeakerColor(speakerId, index) {
  const m = /SPEAKER_(\d+)/i.exec(String(speakerId || ""));
  const i = m ? parseInt(m[1], 10) : (Number.isFinite(index) ? index : 0);
  return DEFAULT_SPEAKER_PALETTE[Math.abs(i) % DEFAULT_SPEAKER_PALETTE.length];
}

function speakerLabel(speakerId) {
  if (speakerId === "SPEAKER_00") return "Host";
  if (speakerId === "SPEAKER_01") return "Guest";
  const m = /SPEAKER_(\d+)/i.exec(String(speakerId || ""));
  if (m) return `Speaker ${parseInt(m[1], 10) + 1}`;
  return speakerId || "Speaker";
}

function collectSpeakerColors() {
  const out = {};
  document.querySelectorAll("[data-speaker-color]").forEach((inp) => {
    const id = inp.dataset.speakerColor;
    if (id && inp.value) out[id] = inp.value;
  });
  // Legacy Host/Guest ids (kept in sync with SPEAKER_00/01).
  if ($("hostColor") && !out.SPEAKER_00) out.SPEAKER_00 = $("hostColor").value;
  if ($("guestColor") && !out.SPEAKER_01) out.SPEAKER_01 = $("guestColor").value;
  return out;
}
function colorForSpeaker(speakerId, index) {
  if (!speakerId) return defaultSpeakerColor("SPEAKER_00", index);
  const map = collectSpeakerColors();
  if (map[speakerId]) return map[speakerId];
  if (speakerId === "SPEAKER_00" && map.Host) return map.Host;
  if (speakerId === "SPEAKER_01" && map.Guest) return map.Guest;
  return defaultSpeakerColor(speakerId, index);
}

function syncSpeakerColorPickers(speakerIds) {
  const wrap = $("speakerColorPickers");
  if (!wrap) return;
  const ids = (speakerIds || []).filter(Boolean);
  // Always keep at least Host + Guest slots so branding works before Analyze.
  const ensured = ids.length ? ids.slice() : ["SPEAKER_00", "SPEAKER_01"];
  if (!ensured.includes("SPEAKER_00")) ensured.unshift("SPEAKER_00");
  if (!ensured.includes("SPEAKER_01") && ensured.length === 1) ensured.push("SPEAKER_01");
  const existing = collectSpeakerColors();
  // #speakerColorsEnabled lives inside this wrap, so clearing it destroyed the
  // enable toggle -- after which getStyle() found no checkbox and reported
  // speaker_colors as {} forever, silently dropping them from every render.
  // Keep the node and put it back.
  const toggle = wrap.querySelector("#speakerColorsEnabled");
  const wasEnabled = toggle ? toggle.checked : true;
  if (toggle) toggle.remove();
  wrap.innerHTML = "";
  ensured.forEach((id, i) => {
    const label = document.createElement("label");
    label.style.cssText = "display:flex;align-items:center;gap:6px;font-size:.84rem";
    const name = document.createElement("span");
    name.textContent = speakerLabel(id);
    const inp = document.createElement("input");
    inp.type = "color";
    inp.dataset.speakerColor = id;
    if (id === "SPEAKER_00") inp.id = "hostColor";
    if (id === "SPEAKER_01") inp.id = "guestColor";
    inp.value = existing[id] || defaultSpeakerColor(id, i);
    inp.style.cssText =
      "width:32px;height:28px;padding:0;border:1px solid #3b4252;border-radius:6px;background:transparent;cursor:pointer";
    inp.addEventListener("input", () => {
      const cards = document.querySelectorAll("#ingestSpeakerCards .speaker-card");
      cards.forEach((card) => {
        const sid = card.dataset.speakerId;
        const color = colorForSpeaker(sid);
        const pill = card.querySelector(".speaker-pill");
        if (pill) {
          pill.style.background = color + "33";
          pill.style.color = color;
          pill.style.borderColor = color + "88";
        }
      });
      if (currentWords && currentWords.some((w) => w.speaker) && phraseListEl) {
        renderPhraseList(currentWords);
      }
    });
    label.appendChild(name);
    label.appendChild(inp);
    wrap.appendChild(label);
  });
  if (toggle) {
    toggle.checked = wasEnabled;
    wrap.appendChild(toggle);
  }
}

// ---- Helpers: collect style / audio ----
/** Caption look is canonical (font_name, primary_color, …). Timeline / AI packs
 *  may still send short aliases (font, primary). Merge so burns + seeds agree. */
function normalizeCaptionStyle(style) {
  if (!style || typeof style !== "object") return {};
  const out = Object.assign({}, style);
  const map = [
    ["font", "font_name"],
    ["size", "font_size"],
    ["primary", "primary_color"],
    ["highlight", "highlight_color"],
    ["accent", "accent_color"],
    ["outline", "outline_color"],
    ["group", "group_size"],
  ];
  for (const [short, long] of map) {
    if ((out[long] == null || out[long] === "") && out[short] != null && out[short] !== "") {
      out[long] = out[short];
    }
    if ((out[short] == null || out[short] === "") && out[long] != null && out[long] !== "") {
      out[short] = out[long];
    }
  }
  return out;
}

function styleHasCaptionFields(style) {
  if (!style || typeof style !== "object") return false;
  return !!(
    style.font_name || style.font || style.primary_color || style.primary ||
    style.font_size || style.size || style.highlight_color || style.highlight
  );
}

/** Current Caption look from the Branding panel (always the export source). */
function captionLookStyle() {
  return normalizeCaptionStyle(typeof getStyle === "function" ? getStyle() : {});
}

async function flushCaptionLookToJob() {
  if (!currentJobId || typeof saveDraftNow !== "function") return captionLookStyle();
  try { await saveDraftNow(); } catch { /* best-effort */ }
  return captionLookStyle();
}

function getStyle() {
  const speakerColorsEnabled = $("speakerColorsEnabled") && $("speakerColorsEnabled").checked;
  const bgMusicDuck = $("bgMusicDuck") ? $("bgMusicDuck").checked : false;
  const bgMusicIntensity = $("bgMusicDuckIntensity") ? $("bgMusicDuckIntensity").value : "medium";
  const duckRatioMap = { gentle: 4, medium: 8, aggressive: 16 };
  return {
    font_name:       $("font").value,
    font_size:       parseInt(sizeEl.value, 10),
    primary_color:   primaryEl.value,
    highlight_color: highlightEl.value,
    accent_color:    accentEl ? accentEl.value : "#FF6B35",
    outline_color:   outlineEl.value,
    outline_width:   parseInt(owEl.value, 10),
    shadow:          $("shadow").checked ? 1 : 0,
    position_y:      parseInt(posEl.value, 10),
    all_caps:        $("allCaps").checked,
    group_size:      parseInt(groupEl.value, 10),
    smooth_timings:  $("smoothTimings") ? $("smoothTimings").checked : true,
    punchword_emphasis: $("punchwordEmphasis") ? $("punchwordEmphasis").checked : true,
    quality_boost:   $("qualityBoost") ? $("qualityBoost").checked : false,
    headline_banner: $("headlineBanner") ? $("headlineBanner").value.trim() : "",
    hook_font: $("hookFont") ? $("hookFont").value : "Bebas Neue",
    hook_duration: $("hookDuration") ? parseFloat($("hookDuration").value) || 2.5 : 2.5,
    hook_mode: ($("hookFullBanner") && $("hookFullBanner").checked) ? "banner" : "hook",
    hook_title: (function () {
      const text = $("headlineBanner") ? $("headlineBanner").value.trim() : "";
      if (!text) return null;
      return {
        text,
        font: $("hookFont") ? $("hookFont").value : "Bebas Neue",
        duration_sec: $("hookDuration") ? parseFloat($("hookDuration").value) || 2.5 : 2.5,
        mode: ($("hookFullBanner") && $("hookFullBanner").checked) ? "banner" : "hook",
      };
    })(),
    speaker_colors: speakerColorsEnabled ? collectSpeakerColors() : {},
    reframe: {
      enabled:      $("reframeEnabled") ? $("reframeEnabled").checked : false,
      top_panel:    $("reframeTopSelect") ? $("reframeTopSelect").value : "active",
      bottom_panel: $("reframeBottomSelect") ? $("reframeBottomSelect").value : "full",
    },
    punch_zoom: {
      enabled: $("punchZoomEnabled") ? $("punchZoomEnabled").checked : false,
      intensity: $("punchZoomIntensity") ? $("punchZoomIntensity").value : "med",
    },
    tighten_silences: {
      enabled:    $("tightenEnabled") ? $("tightenEnabled").checked : false,
      max_gap:    $("tightenMaxGap") ? parseFloat($("tightenMaxGap").value) : 1.0,
      target_gap: $("tightenTargetGap") ? parseFloat($("tightenTargetGap").value) : 0.3,
      crossfade:  $("tightenCrossfade") ? $("tightenCrossfade").checked : false,
      preserved_gap_starts: (typeof _tPreservedCache !== "undefined") ? _tPreservedCache.slice() : [],
    },
    bg_music: {
      enabled:   !!window._bgMusicUploaded,
      volume_db: $("bgMusicVolume") ? parseInt($("bgMusicVolume").value, 10) : -12,
      duck:      bgMusicDuck,
      duck_ratio: duckRatioMap[bgMusicIntensity] || 8,
    },
  };
}

function _audioOffsetSec() {
  const el = $("audioOffset");
  return el ? parseFloat(el.value) : 0;
}

function getAudio() {
  const offset = _audioOffsetSec();
  if (activeAudioTab === "auphonic") {
    const loudnessVal = $("auphonicLoudness") ? $("auphonicLoudness").value : "-16";
    const wet = $("auphonicWetMix");
    const gain = $("auphonicGain");
    return {
      provider:            "auphonic",
      speech_isolation:    $("auphonicSpeechIsolation") ? $("auphonicSpeechIsolation").checked : false,
      adaptive_leveler:    $("auphonicAdaptiveLeveler") ? $("auphonicAdaptiveLeveler").checked : true,
      noise_hum_reduction: auphonicNoiseHumReduction,
      highpass:            auphonicHighpass,
      loudness_lufs:       loudnessVal !== "" ? parseInt(loudnessVal, 10) : null,
      // Post-process knobs (excluded from cache key — adjust freely):
      wet_mix:             wet ? parseInt(wet.value, 10) : 100,
      output_gain_db:      gain ? parseFloat(gain.value) : 0,
      offset_seconds:      offset,
    };
  }
  if (activeAudioTab === "elevenlabs") {
    const wet = $("elevenWetMix");
    const gain = $("elevenGain");
    return {
      provider:       "elevenlabs",
      wet_mix:        wet ? parseInt(wet.value, 10) : 100,
      output_gain_db: gain ? parseFloat(gain.value) : 0,
      post_filters: {
        voice_boost:   $("elevenVoiceBoost") ? $("elevenVoiceBoost").checked : false,
        loudness_norm: $("elevenLoudnessNorm") ? $("elevenLoudnessNorm").checked : true,
        voice_clarity: $("elevenVoiceClarity") ? $("elevenVoiceClarity").checked : false,
      },
      offset_seconds: offset,
    };
  }
  if (activeAudioTab === "dolby") {
    const lufsRaw = $("dolbyLoudness") ? $("dolbyLoudness").value : "-14";
    return {
      provider:             "dolby",
      content_type:         $("dolbyContentType") ? $("dolbyContentType").value : "social_media",
      speech_isolation:     $("dolbySpeechIsolation") ? parseInt($("dolbySpeechIsolation").value, 10) : 50,
      noise_reduction:      $("dolbyNoiseReduction") ? $("dolbyNoiseReduction").value : "medium",
      dynamics:             $("dolbyDynamics") ? $("dolbyDynamics").value : "low",
      loudness_target_lufs: lufsRaw !== "" ? parseInt(lufsRaw, 10) : null,
      offset_seconds:       offset,
    };
  }
  return {
    provider:        "ffmpeg",
    noise_reduction: $("noiseReduction").checked,
    voice_boost:     $("voiceBoost").checked,
    loudness_norm:   $("loudnessNorm").checked,
    voice_clarity:   $("voiceClarity").checked,
    offset_seconds:  offset,
  };
}

// ---- Preview Audio (uses server-side job file — no re-upload) ----
previewBtn.onclick = async () => {
  if (!currentJobId) return;
  const audio = getAudio();

  previewBtn.disabled = true;
  previewBtn.textContent = "Processing…";
  audioPreviewArea.classList.add("hidden");
  audioPreviewStatus.textContent = "";

  try {
    const res = await fetch("/preview-audio", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_id: currentJobId, audio }),
    });
    if (!res.ok) {
      const err = await res.json();
      audioPreviewStatus.textContent = "Error: " + (err.error || "Unknown error");
      audioPreviewArea.classList.remove("hidden");
      return;
    }
    const blob = await res.blob();
    if (audioBlobUrl) { URL.revokeObjectURL(audioBlobUrl); }
    audioBlobUrl = URL.createObjectURL(blob);
    audioPlayer.src = audioBlobUrl;
    audioPreviewStatus.textContent = "First 30 seconds of enhanced audio";
    audioPreviewArea.classList.remove("hidden");
  } catch (e) {
    audioPreviewStatus.textContent = "Request failed: " + e.message;
    audioPreviewArea.classList.remove("hidden");
  } finally {
    previewBtn.disabled = false;
    previewBtn.innerHTML = "&#9654; Preview first 30 s";
  }
};

// ---- Emoji rules ----
function addEmojiRule(keyword = "", emoji = "") {
  const row = document.createElement("div");
  row.className = "emoji-rule-row";

  const kwInput = document.createElement("input");
  kwInput.type = "text";
  kwInput.className = "emoji-input keyword";
  kwInput.placeholder = "keyword (e.g. fire)";
  kwInput.value = keyword;

  const emojiInput = document.createElement("input");
  emojiInput.type = "text";
  emojiInput.className = "emoji-input emoji-field";
  emojiInput.placeholder = "emoji";
  emojiInput.value = emoji;

  const removeBtn = document.createElement("button");
  removeBtn.className = "emoji-remove-btn";
  removeBtn.title = "Remove rule";
  removeBtn.textContent = "×";
  removeBtn.onclick = () => {
    pushEditHistory();
    row.remove();
    scheduleDraftSave();
  };

  row.appendChild(kwInput);
  row.appendChild(emojiInput);
  row.appendChild(removeBtn);
  emojiRulesList.appendChild(row);

  bindEditHistoryArming(kwInput);
  bindEditHistoryArming(emojiInput);
  kwInput.addEventListener("input", scheduleDraftSave);
  emojiInput.addEventListener("input", scheduleDraftSave);
  kwInput.focus();
}

function getEmojiRules() {
  const rules = {};
  emojiRulesList.querySelectorAll(".emoji-rule-row").forEach(row => {
    const kw = row.querySelector(".keyword").value.trim().toLowerCase();
    const em = row.querySelector(".emoji-field").value.trim();
    if (kw && em) rules[kw] = em;
  });
  return rules;
}

function applyStyle(style = {}) {
  style = normalizeCaptionStyle(style);
  if (!style || typeof style !== "object") return;
  if (style.font_name) $("font").value = style.font_name;
  if (style.font_size) sizeEl.value = style.font_size;
  if (style.primary_color) primaryEl.value = style.primary_color;
  if (style.highlight_color) highlightEl.value = style.highlight_color;
  if (style.accent_color && accentEl) accentEl.value = style.accent_color;
  if (style.outline_color) outlineEl.value = style.outline_color;
  if (style.outline_width !== undefined) owEl.value = style.outline_width;
  if (style.position_y !== undefined) posEl.value = style.position_y;
  if (style.all_caps !== undefined) $("allCaps").checked = !!style.all_caps;
  if (style.shadow !== undefined) $("shadow").checked = !!style.shadow;
  if (style.group_size) groupEl.value = style.group_size;
  if (style.smooth_timings !== undefined && $("smoothTimings")) {
    $("smoothTimings").checked = !!style.smooth_timings;
  }
  if (style.punchword_emphasis !== undefined && $("punchwordEmphasis")) {
    $("punchwordEmphasis").checked = !!style.punchword_emphasis;
  }
  if (style.reframe && $("reframeEnabled")) {
    // Only honor a saved enabled=true if the analysis cache still exists —
    // refreshReframeStatus() may flip it off if /reframe-status returns
    // not-ready. Until then, restore the user's previous choice.
    $("reframeEnabled").checked = !!style.reframe.enabled;
  }
  if (style.quality_boost !== undefined && $("qualityBoost")) {
    $("qualityBoost").checked = !!style.quality_boost;
  }
  if (style.tighten_silences && $("tightenEnabled")) {
    const ts = style.tighten_silences;
    $("tightenEnabled").checked = !!ts.enabled;
    if ($("tightenMaxGap") && ts.max_gap !== undefined) {
      $("tightenMaxGap").value = ts.max_gap;
      const lbl = $("tightenMaxGapVal");
      if (lbl) lbl.textContent = parseFloat(ts.max_gap).toFixed(1) + "s";
    }
    if ($("tightenTargetGap") && ts.target_gap !== undefined) {
      $("tightenTargetGap").value = ts.target_gap;
      const lbl = $("tightenTargetGapVal");
      if (lbl) lbl.textContent = parseFloat(ts.target_gap).toFixed(2) + "s";
    }
    const ctrls = $("tightenControls");
    if (ctrls) ctrls.classList.toggle("hidden", !ts.enabled);
    if (Array.isArray(ts.preserved_gap_starts)) {
      _tPreservedCache = ts.preserved_gap_starts.slice();
    }
    if ($("tightenCrossfade") && ts.crossfade !== undefined) {
      $("tightenCrossfade").checked = !!ts.crossfade;
    }
  }
  sizeVal.textContent = sizeEl.value;
  owVal.textContent = owEl.value;
  posVal.textContent = posEl.value + "%";
  groupVal.textContent = groupEl.value;
  document.querySelectorAll(".theme").forEach(x => x.classList.remove("active"));
}

function applyAudio(audio = {}) {
  if (!audio || typeof audio !== "object") return;
  let restoredTab = "ffmpeg";
  if (audio.provider === "auphonic" && auphonicTabContent) restoredTab = "auphonic";
  else if (audio.provider === "elevenlabs" && elevenlabsTabContent) restoredTab = "elevenlabs";
  else if (audio.provider === "dolby" && dolbyTabContent) restoredTab = "dolby";
  activeAudioTab = restoredTab;
  if (audioTabsEl) {
    audioTabsEl.querySelectorAll(".audio-tab").forEach(b => {
      b.classList.toggle("active", b.dataset.tab === activeAudioTab);
    });
    showAudioTabContent(activeAudioTab);
  }
  $("noiseReduction").checked = !!audio.noise_reduction;
  $("voiceBoost").checked = !!audio.voice_boost;
  $("loudnessNorm").checked = !!audio.loudness_norm;
  $("voiceClarity").checked = !!audio.voice_clarity;
  if ($("elevenWetMix") && audio.provider === "elevenlabs") {
    const wm = audio.wet_mix !== undefined ? audio.wet_mix : 100;
    $("elevenWetMix").value = wm;
    $("elevenWetMixVal").textContent = wm + "%";
    const gn = audio.output_gain_db !== undefined ? audio.output_gain_db : 0;
    $("elevenGain").value = gn;
    $("elevenGainVal").textContent = (gn > 0 ? "+" : "") + gn + " dB";
    const pf = audio.post_filters || {};
    $("elevenVoiceBoost").checked = !!pf.voice_boost;
    $("elevenLoudnessNorm").checked = pf.loudness_norm !== false;
    $("elevenVoiceClarity").checked = !!pf.voice_clarity;
  }
  if (audioOffsetEl && audio.offset_seconds !== undefined) {
    audioOffsetEl.value = audio.offset_seconds;
    _updateAudioOffsetLabel();
  }
  if ($("dolbyContentType") && audio.provider === "dolby") {
    if (audio.content_type) $("dolbyContentType").value = audio.content_type;
    if (audio.speech_isolation !== undefined) {
      $("dolbySpeechIsolation").value = audio.speech_isolation;
      $("dolbySpeechIsolationVal").textContent = audio.speech_isolation;
    }
    if (audio.noise_reduction) $("dolbyNoiseReduction").value = audio.noise_reduction;
    if (audio.dynamics) $("dolbyDynamics").value = audio.dynamics;
    $("dolbyLoudness").value = audio.loudness_target_lufs !== null && audio.loudness_target_lufs !== undefined
      ? String(audio.loudness_target_lufs) : "";
  }
  if ($("auphonicSpeechIsolation") && audio.provider === "auphonic") {
    $("auphonicSpeechIsolation").checked = !!audio.speech_isolation;
    $("auphonicAdaptiveLeveler").checked = audio.adaptive_leveler !== false;
    $("auphonicLoudness").value = audio.loudness_lufs !== null && audio.loudness_lufs !== undefined ? String(audio.loudness_lufs) : "";
    auphonicNoiseHumReduction = !!audio.noise_hum_reduction;
    auphonicHighpass = !!audio.highpass;
    if ($("auphonicWetMix")) {
      const wm = audio.wet_mix !== undefined ? audio.wet_mix : 100;
      $("auphonicWetMix").value = wm;
      $("auphonicWetMixVal").textContent = wm + "%";
    }
    if ($("auphonicGain")) {
      const gn = audio.output_gain_db !== undefined ? audio.output_gain_db : 0;
      $("auphonicGain").value = gn;
      $("auphonicGainVal").textContent = (gn > 0 ? "+" : "") + gn + " dB";
    }
  }
  updateAudioPreviewVisibility();
}

function applyEmojiRules(rules = {}) {
  if (!rules || typeof rules !== "object") return;
  emojiRulesList.innerHTML = "";
  Object.entries(rules).forEach(([keyword, emoji]) => addEmojiRule(keyword, emoji));
}

function _sanitizeWords(words) {
  // Strip any phantom gap-marker entries that may have leaked into a saved
  // draft from earlier builds (before .gap-row was excluded from
  // collectEditedWords). A real word has a non-empty word string and a
  // numeric start/end. Gap markers start with ✂ or ⏸.
  if (!Array.isArray(words)) return [];
  return words.filter(w => {
    if (!w || typeof w !== "object") return false;
    const text = String(w.word || "").trim();
    if (!text) return false;
    if (text.startsWith("✂") || text.startsWith("⏸")) return false;
    if (text.includes("Cutting silence") || text.includes("Pause kept")) return false;
    const s = parseFloat(w.start), e = parseFloat(w.end);
    if (!Number.isFinite(s) || !Number.isFinite(e)) return false;
    return true;
  });
}

function collectEditedWords(options = {}) {
  // Only iterate REAL transcript phrase rows. Gap-marker rows share the
  // .phrase-row class for layout but must NOT be saved as words.
  const rows = phraseListEl.querySelectorAll(".phrase-row:not(.gap-row)");
  const editedWords = [];
  rows.forEach(row => {
    const text = row.querySelector(".phrase-text").textContent.trim();
    if (!text) return;
    const start     = parseFloat(row.dataset.start);
    const end       = parseFloat(row.dataset.end);
    const origTimes = JSON.parse(row.dataset.words || "[]");
    const words     = text.split(/\s+/).filter(Boolean);
    if (!words.length) return;

    if (words.length === origTimes.length) {
      words.forEach((word, i) => {
        const entry = { word, start: origTimes[i].s, end: origTimes[i].e };
        if (origTimes[i].sp) entry.speaker = origTimes[i].sp;
        editedWords.push(entry);
      });
    } else {
      const duration = Math.max(0, end - start);
      const wordDur  = duration / words.length;
      // Preserve dominant speaker for the row when word count changes.
      const rowSp = row.dataset.speaker || null;
      words.forEach((word, i) => {
        const entry = {
          word,
          start: start + i * wordDur,
          end:   start + (i + 1) * wordDur,
        };
        if (rowSp) entry.speaker = rowSp;
        else if (origTimes[i] && origTimes[i].sp) entry.speaker = origTimes[i].sp;
        editedWords.push(entry);
      });
    }
  });

  if (!editedWords.length && !options.silent) {
    alert("No subtitle phrases to render — please keep at least one row.");
  }
  return editedWords;
}

function scheduleDraftSave() {
  if (!currentJobId) return;
  clearTimeout(draftSaveTimer);
  draftSaveTimer = setTimeout(saveDraftNow, 500);
}

async function saveDraftNow() {
  if (!currentJobId) return;
  const editedWords = collectEditedWords({ silent: true });
  if (editedWords.length) currentWords = editedWords;
  localStorage.setItem("subtitleBurner:lastJobId", currentJobId);
  try {
    await fetch("/save-draft", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: currentJobId,
        words: editedWords.length ? editedWords : currentWords,
        style: getStyle(),
        audio: getAudio(),
        emoji_rules: getEmojiRules(),
      }),
    });
  } catch (e) {
  }
}

// Populate preset chips
EMOJI_PRESETS.forEach(p => {
  const btn = document.createElement("button");
  btn.className = "emoji-preset";
  btn.textContent = `${p.emoji} ${p.keyword}`;
  btn.title = `Add rule: "${p.keyword}" → ${p.emoji}`;
  btn.onclick = () => {
    const existing = Array.from(emojiRulesList.querySelectorAll(".keyword"))
      .map(el => el.value.trim().toLowerCase());
    if (!existing.includes(p.keyword)) {
      pushEditHistory();
      addEmojiRule(p.keyword, p.emoji);
      scheduleDraftSave();
    }
  };
  emojiPresetsDiv.appendChild(btn);
});

addRuleBtn.onclick = () => {
  pushEditHistory();
  addEmojiRule();
};

// XHR rather than fetch purely for upload progress — fetch cannot report how
// much of a request body has been sent, and phone uploads are slow enough
// that the difference between "working" and "frozen" has to be visible.
function _uploadWithProgress(fd, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/transcribe-only");
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total);
    };
    xhr.onload = () => {
      let data = null;
      try {
        data = JSON.parse(xhr.responseText);
      } catch (err) {
        // Flask serves HTML for errors; surface the status, not a parse error.
        reject(new Error(`Server returned ${xhr.status} instead of JSON.`));
        return;
      }
      if (xhr.status >= 400 || (data && data.error)) {
        const msg = (data && data.error) || `Upload failed (${xhr.status}).`;
        if (xhr.status === 413) {
          reject(new Error(msg + " Try compressing to H.264 MP4, or refresh — large files now use chunked upload."));
        } else {
          reject(new Error(msg));
        }
      } else {
        resolve(data);
      }
    };
    xhr.onerror = () => reject(new Error(
      "Network error during upload — connection dropped or the host timed out a long transfer. " +
      "Retry (large files auto-chunk), or export a smaller H.264 MP4 first."
    ));
    xhr.onabort = () => reject(new Error("Upload cancelled."));
    xhr.send(fd);
  });
}

// Files above this size use chunked/resumable upload so Replit/CDN proxies
// don't kill a multi-minute single POST with a vague "network error".
const CHUNK_UPLOAD_THRESHOLD = 24 * 1024 * 1024;

function _putChunk(uploadId, index, blob, attempt) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", `/upload/chunk/${encodeURIComponent(uploadId)}`);
    xhr.setRequestHeader("X-Chunk-Index", String(index));
    xhr.setRequestHeader("X-Chunk-Bytes", String(blob.size));
    xhr.setRequestHeader("Content-Type", "application/octet-stream");
    xhr.onload = () => {
      let data = null;
      try { data = JSON.parse(xhr.responseText); } catch (err) { data = null; }
      if (xhr.status >= 400 || (data && data.error)) {
        reject(new Error((data && data.error) || `Chunk ${index} failed (${xhr.status})`));
      } else {
        resolve(data || { ok: true });
      }
    };
    xhr.onerror = () => reject(new Error(`Network error on chunk ${index}`));
    xhr.onabort = () => reject(new Error("Upload cancelled."));
    xhr.send(blob);
  }).catch(async (err) => {
    if ((attempt || 0) >= 3) throw err;
    await new Promise((r) => setTimeout(r, 400 * Math.pow(2, attempt || 0)));
    return _putChunk(uploadId, index, blob, (attempt || 0) + 1);
  });
}

async function _uploadChunked(file, preClean, onProgress, opts) {
  const intent = (opts && opts.intent) || "transcribe";
  const initRes = await fetch("/upload/init", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      filename: file.name || "video.mp4",
      size: file.size,
      pre_clean: !!preClean,
      intent,
      project_id: (opts && opts.projectId) || "",
    }),
  });
  let initData = null;
  try { initData = await initRes.json(); } catch (err) { initData = null; }
  if (!initRes.ok || !initData || !initData.upload_id) {
    throw new Error((initData && initData.error) || `Could not start upload (${initRes.status})`);
  }
  const uploadId = initData.upload_id;
  const chunkSize = Math.max(1024 * 1024, Number(initData.chunk_size) || (8 * 1024 * 1024));
  const total = file.size;
  let uploaded = 0;
  let index = 0;
  for (let start = 0; start < total; start += chunkSize, index += 1) {
    const end = Math.min(total, start + chunkSize);
    const blob = file.slice(start, end);
    await _putChunk(uploadId, index, blob, 0);
    uploaded = end;
    if (onProgress) onProgress(uploaded / total);
  }
  const fin = await fetch(`/upload/finish/${encodeURIComponent(uploadId)}`, { method: "POST" });
  let data = null;
  try { data = await fin.json(); } catch (err) { data = null; }
  if (!fin.ok || !data || data.error) {
    throw new Error((data && data.error) || `Could not finish upload (${fin.status})`);
  }
  return data;
}

// ---- Phase 1: Transcribe ----
async function uploadAndTranscribe(file, preClean, makeActive = false) {
  // Show the bar before the request starts. fetch() reports no upload
  // progress, so a phone video used to sit on a blank screen for the whole
  // transfer with nothing to show it was working.
  if (makeActive) {
    result.classList.add("hidden");
    editor.classList.add("hidden");
    progress.classList.remove("hidden");
    _progressPhase = "upload";
    // Upload phase uses 0–40% of the bar; transcription takes 40–100%.
    barFill.style.width = "3%";
    const mb = file.size ? Math.round(file.size / (1024 * 1024)) : null;
    statusText.textContent = mb && mb >= 24
      ? `Uploading ${file.name || "video"} (~${mb} MB, chunked)…`
      : "Uploading " + (file.name || "video") + "…";
    if (typeof setActiveTab === "function") setActiveTab("ingest");
  }

  const onFrac = (frac) => {
    if (!makeActive || _progressPhase !== "upload") return;
    const pct = 3 + Math.round(Math.max(0, Math.min(1, frac)) * 37); // 3→40
    barFill.style.width = pct + "%";
    statusText.textContent = frac >= 1
      ? "Upload complete — extracting audio & transcribing…"
      : `Uploading… ${Math.round(frac * 100)}%`;
  };

  try {
    let job;
    if (file.size >= CHUNK_UPLOAD_THRESHOLD) {
      job = await _uploadChunked(file, preClean, onFrac);
    } else {
      const fd = new FormData();
      fd.append("video", file);
      if (preClean) fd.append("pre_clean", "true");
      job = await _uploadWithProgress(fd, onFrac);
    }

    addJobToList(job.job_id);
    if (makeActive) {
      currentJobId = job.job_id;
      currentFile = null; // consumed — don't re-upload on accidental Transcribe click
      _progressPhase = "transcribe";
      barFill.style.width = "42%";
      const mi = job.media_info || {};
      const bits = [
        mi.is_hevc ? "HEVC" : (mi.video_codec || null),
        mi.audio_codec ? `audio:${mi.audio_codec}` : (mi.has_audio === false ? "audio:none" : null),
        mi.size ? `${Math.round(mi.size / 1024)} KB on server` : null,
        mi.duration ? `${Number(mi.duration).toFixed(1)}s` : null,
      ].filter(Boolean);
      statusText.textContent = bits.length
        ? `Server received file (${bits.join(" · ")}) — extracting audio & transcribing…`
        : "Starting transcription…";
      if (mi.has_audio === false) {
        statusText.textContent += " Warning: no audio stream detected — if this fails, Re-drop the original.";
      }
      pollTranscription(job.job_id);
    }
    refreshJobsList();
    return job.job_id;
  } catch (e) {
    if (makeActive) {
      _progressPhase = null;
      showError("Upload failed: " + e.message);
      go.disabled = false;
    } else {
      console.error("Upload failed for", file.name, e);
      if (window.__studioError) {
        window.__studioError(`Upload failed for ${file.name}: ${e.message}`);
      }
    }
    return null;
  }
}

go.onclick = async () => {
  // No staged file: either a job is already in flight / ready / failed.
  // Never claim "already transcribed" for an error job — that dead-ends the flow.
  if (!currentFile) {
    const meta = currentJobId ? (jobsById[currentJobId] || {}) : null;
    const st = meta && meta.status;
    if (currentJobId && st === "error") {
      const redo = confirm(
        "This video failed transcription (it is NOT ready to edit).\n\n" +
        "OK = Retry Whisper on the file already on the server.\n" +
        "Cancel = close this, then use “Re-drop video” or drop the file again."
      );
      if (redo) {
        go.disabled = true;
        try {
          await startRetranscribe(currentJobId, { label: "Retrying transcription…" });
        } finally {
          go.disabled = false;
        }
      }
      return;
    }
    if (currentJobId && (st === "transcribing" || st === "queued" || st === "re-transcribing" || st === "extracting audio")) {
      alert("Still working on this video — wait for transcription to finish (or pick it under Your videos).");
      return;
    }
    if (currentJobId && (meta.has_words || st === "awaiting_edit" || st === "done" || st === "timeline_edit")) {
      const again = confirm(
        "This video is already transcribed.\n\n" +
        "OK = open it for editing.\n" +
        "Cancel = stay here (drop a new file to upload another, or use Re-transcribe in the editor)."
      );
      if (again) switchToJob(currentJobId, { force: true, tab: "ingest" });
      return;
    }
    alert("Drop a video first, then click Transcribe.");
    return;
  }
  go.disabled = true;
  _ingestBusy += 1;
  const emptyEl = document.getElementById("emptyState");
  const shellEl = document.getElementById("appShell");
  const headerEl = document.getElementById("appHeader");
  if (emptyEl) emptyEl.classList.add("hidden");
  if (shellEl) shellEl.classList.remove("hidden");
  if (headerEl) headerEl.classList.remove("hidden");
  try {
    await uploadAndTranscribe(currentFile, getPreCleanFlag(), true);
  } finally {
    _ingestBusy = Math.max(0, _ingestBusy - 1);
    renderJobsList();
  }
};

async function pollTranscription(jobId) {
  let s;
  try {
    const res = await fetch("/status/" + jobId);
    if (res.status === 404) {
      showError("Job is no longer available on the server. Please re-upload.");
      go.disabled = false;
      return;
    }
    s = await res.json();
  } catch (e) {
    showError("Connection error — retrying…");
    setTimeout(() => pollTranscription(jobId), 3000);
    return;
  }

  // If the user switched to another job while we were polling, drop this
  // poller — the new job's poller (or the periodic /jobs refresh) takes over.
  if (currentJobId && currentJobId !== jobId) return;

  _progressPhase = "transcribe";
  // Map server 0–100 onto the remaining bar (40–100) so we never jump backwards
  // into the upload band (which looked like 1%↔5% thrashing).
  const serverPct = Math.max(0, Math.min(100, Number(s.progress) || 0));
  const uiPct = 40 + Math.round(serverPct * 0.6);
  barFill.style.width = uiPct + "%";

  if (s.status === "awaiting_edit") {
    _progressPhase = null;
    barFill.style.width = "100%";
    statusText.textContent = "Transcription complete!";
    if (retryTranscribeBtn) retryTranscribeBtn.classList.add("hidden");
    if (redropVideoBtn) redropVideoBtn.classList.add("hidden");
    if (retryTranscribeHint) retryTranscribeHint.classList.add("hidden");
    if (fn) fn.textContent = "";   // clear the "…transcribing" upload label
    currentWords = _sanitizeWords(s.words);
    setTimeout(() => {
      if (currentJobId !== jobId) return;
      progress.classList.add("hidden");
      go.disabled = false;
      showEditor(currentWords, s);
    }, 600);
    return;
  }

  if (s.status === "error") {
    _progressPhase = null;
    if (typeof setActiveTab === "function") setActiveTab("ingest");
    showError("Transcription error: " + s.error, {
      allowRetry: true,
      jobId: jobId,
      mediaInfo: s.media_info || null,
    });
    go.disabled = false;
    return;
  }

  // Live status: "extracting audio" / "transcribing" with % so a 2‑min clip
  // never looks frozen at 30% for minutes.
  const label = capitalize(s.status || "transcribing");
  statusText.textContent = `${label}… ${serverPct}%`;
  if (retryTranscribeBtn) retryTranscribeBtn.classList.add("hidden");
  if (redropVideoBtn) redropVideoBtn.classList.add("hidden");
  if (retryTranscribeHint) retryTranscribeHint.classList.add("hidden");
  setTimeout(() => pollTranscription(jobId), 1500);
}

// ---- Phrase timeline / editable subtitle list ----
function renderPhraseList(words) {
  phraseListEl.innerHTML = "";
  _updateFillerBanner(words);
  if (!words || !words.length) return;

  // Pull the latest scan results so we can interleave gap markers inline.
  // Empty array if the user hasn't scanned yet — in that case the list
  // renders identically to before.
  const gaps = Array.isArray(_tLastGaps) ? _tLastGaps.slice() : [];
  let gapIdx = 0;

  const groupSize = parseInt(groupEl.value, 10) || 3;
  const fillerIdxs = _detectFillerIndices(words);
  // Re-key fillerIdxs from word-index → group-relative index per-group so the
  // inner render loop can mark them cheaply without recomputing the heuristic.

  const insertGapsUpTo = (nextPhraseStart) => {
    // Insert every gap whose start time falls before this phrase begins.
    // We do NOT skip intra-phrase gaps: the user wants to see all detected
    // pauses regardless of where they fall relative to phrase grouping.
    // A gap inside a phrase (between word 1 and word 2 of the same phrase)
    // appears just before the NEXT phrase starts — close enough to the
    // actual position for visual scanning.
    while (gapIdx < gaps.length && gaps[gapIdx].start < nextPhraseStart) {
      phraseListEl.appendChild(_buildInlineGapRow(gaps[gapIdx++]));
    }
  };

  for (const card of captionWordGroups(words, groupSize)) {
    const i = card.from;
    const group = card.words;
    if (!group.length) continue;

    insertGapsUpTo(group[0].start);

    const row = document.createElement("div");
    row.className = "phrase-row";
    row.dataset.start = group[0].start;
    row.dataset.end   = group[group.length - 1].end;
    row.dataset.words = JSON.stringify(group.map(w => ({
      s: w.start, e: w.end, sp: w.speaker || null,
    })));

    // Dominant speaker for this phrase → left rail color (Host/Guest).
    const spCounts = {};
    group.forEach((w) => {
      if (w.speaker) spCounts[w.speaker] = (spCounts[w.speaker] || 0) + 1;
    });
    const dominantSp = Object.keys(spCounts).sort((a, b) => spCounts[b] - spCounts[a])[0] || "";
    if (dominantSp) {
      row.dataset.speaker = dominantSp;
      row.classList.add("has-speaker");
      const rail = colorForSpeaker(dominantSp);
      row.style.borderLeftColor = rail;
      row.style.boxShadow = `inset 3px 0 0 ${rail}`;
    }

    // Timestamp label
    const timeEl = document.createElement("span");
    timeEl.className = "phrase-time";
    timeEl.textContent = fmtTime(group[0].start);
    timeEl.title = "Seek to " + fmtTime(group[0].start)
      + (dominantSp ? ` · ${speakerLabel(dominantSp)}` : "");

    // Editable text — punchwords (long words / numbers / proper nouns)
    // are wrapped in a span tinted with the user's accent color so the
    // user can see at a glance which words will be auto-emphasised in the
    // burn. The wrap is purely visual; textContent strips it, so editing
    // and word-collection behave identically to plain text.
    const textEl = document.createElement("span");
    textEl.className = "phrase-text";
    textEl.contentEditable = "true";
    textEl.spellcheck = false;
    const punchEnabled = $("punchwordEmphasis") ? $("punchwordEmphasis").checked : true;
    const punchIdxs = punchEnabled ? _selectGroupPunchwordIndices(group) : new Set();
    const accentColor = accentEl ? accentEl.value : "#FF6B35";
    const escapeHtml = (s) => s.replace(/[&<>"']/g, c => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;",
    }[c]));
    textEl.innerHTML = group.map((w, j) => {
      const safe = escapeHtml(w.word || "");
      const absoluteIdx = i + j;
      const isFiller = fillerIdxs.has(absoluteIdx);
      if (isFiller) {
        return `<span class="filler-word" title="Filler word — click 'Remove all' above to strip">${safe}</span>`;
      }
      if (punchIdxs.has(j)) {
        return `<span class="punchword" style="color:${accentColor}">${safe}</span>`;
      }
      if (w.speaker) {
        const sc = colorForSpeaker(w.speaker);
        return `<span class="speaker-word" style="color:${sc}" title="${speakerLabel(w.speaker)}">${safe}</span>`;
      }
      return safe;
    }).join(" ");
    textEl.addEventListener("keydown", e => {
      if (e.key === "Enter") { e.preventDefault(); textEl.blur(); }
    });
    bindEditHistoryArming(textEl);
    textEl.addEventListener("input", scheduleDraftSave);

    // Delete row button
    const delBtn = document.createElement("button");
    delBtn.className = "phrase-del";
    delBtn.textContent = "×";
    delBtn.title = "Remove this phrase";
    delBtn.onclick = (e) => {
      e.stopPropagation();
      pushEditHistory();
      row.remove();
      updateRowCount();
      scheduleDraftSave();
    };

    // Row click → seek video; skip when clicking text (for editing) or delete button
    row.onclick = (e) => {
      if (textEl.contains(e.target) || delBtn.contains(e.target)) return;
      sourcePlayer.currentTime = parseFloat(row.dataset.start);
      if (sourcePlayer.paused) sourcePlayer.play();
      highlightPhraseRow(row);
    };

    row.appendChild(timeEl);
    row.appendChild(textEl);
    row.appendChild(delBtn);

    phraseListEl.appendChild(row);
  }

  // Trailing gaps that fall after the last phrase (rare but possible).
  while (gapIdx < gaps.length) {
    phraseListEl.appendChild(_buildInlineGapRow(gaps[gapIdx++]));
  }
}

// One-click filler cleanup: drop every flagged word from currentWords,
// re-render, and persist. Optionally apply AI Trim (real keep-range cuts)
// via the timeline — Captions AI Trim parity.
const fillerCleanBtn = $("fillerCleanBtn");
if (fillerCleanBtn) {
  fillerCleanBtn.onclick = async () => {
    if (!currentWords || !currentWords.length) return;
    const flagged = _detectFillerIndices(currentWords);
    if (flagged.size === 0) return;
    const cutVideo = confirm(
      `Remove ${flagged.size} filler word${flagged.size === 1 ? "" : "s"}?\n\n` +
      `OK = remove from captions AND open AI Edit with AI Trim (cuts audio/video).\n` +
      `Cancel = captions only (audio unchanged).`
    );
    pushEditHistory();
    // Always strip from captions first.
    const cutRanges = [];
    flagged.forEach((i) => {
      const w = currentWords[i];
      if (!w) return;
      cutRanges.push([Number(w.start), Number(w.end)]);
    });
    currentWords = currentWords.filter((_, i) => !flagged.has(i));
    renderPhraseList(currentWords);
    updateRowCount();
    if (typeof scheduleDraftSave === "function") scheduleDraftSave();
    if (cutVideo && currentJobId && typeof window.openAiEditPlanForJob === "function") {
      window.openAiEditPlanForJob(currentJobId, {
        label: (jobsById[currentJobId] && jobsById[currentJobId].filename) || "AI Trim",
      });
    }
  };
}

function _buildInlineGapRow(g) {
  const row = document.createElement("div");
  row.className = "phrase-row gap-row" + (g.preserved ? " preserved" : "");

  const timeEl = document.createElement("span");
  timeEl.className = "phrase-time gap-time";
  timeEl.textContent = `${g.duration.toFixed(1)}s`;
  timeEl.title = `Gap at ${fmtTime(g.start)} — click to listen`;

  const textEl = document.createElement("span");
  textEl.className = "phrase-text gap-label";
  const _gapRange = `${fmtTime(g.start)} → ${fmtTime(g.end)}`;
  const tasteBit = g.taste_sentiment
    ? ` · ${g.taste_sentiment}`
    : "";
  textEl.textContent = g.preserved
    ? `⏸ Pause kept${tasteBit} (${_gapRange})`
    : `✂ Cutting silence (${_gapRange})`;
  if (g.taste_reason) {
    textEl.title = g.taste_reason;
  }

  const label = document.createElement("label");
  label.className = "gap-toggle";
  label.title = g.taste_reason
    ? `Taste: ${g.taste_reason}`
    : "Tick to PRESERVE this pause";
  const cb = document.createElement("input");
  cb.type = "checkbox";
  cb.checked = !!g.preserved;
  cb.dataset.gapStart = g.start.toFixed(1);
  cb.onclick = (e) => e.stopPropagation();
  cb.onchange = () => {
    const set = _tGetPreservedSet();
    const key = Math.round(parseFloat(cb.dataset.gapStart) * 10) / 10;
    if (cb.checked) set.add(key); else set.delete(key);
    _tCommitPreservedSet(set);
    g.preserved = cb.checked;
    row.classList.toggle("preserved", cb.checked);
    textEl.textContent = cb.checked
      ? `⏸ Pause kept${tasteBit} (${_gapRange})`
      : `✂ Cutting silence (${_gapRange})`;
    // Refresh summary numbers from server.
    if (typeof _tFetchPreview === "function") _tFetchPreview(false);
  };
  label.appendChild(cb);
  const lblTxt = document.createElement("span");
  lblTxt.textContent = "Keep";
  label.appendChild(lblTxt);

  row.appendChild(timeEl);
  row.appendChild(textEl);
  row.appendChild(label);

  // Click on the row body (not the checkbox) → seek source player to the gap
  row.onclick = (e) => {
    if (e.target.closest("input,label")) return;
    if (sourcePlayer && sourcePlayer.src) {
      try {
        sourcePlayer.currentTime = Math.max(0, g.start - 0.5);
        sourcePlayer.play().catch(() => {});
      } catch (_) {}
    }
  };

  return row;
}

function updateRowCount() {
  // Count real phrases only — gap markers share .phrase-row for layout.
  const n = phraseListEl.querySelectorAll(".phrase-row:not(.gap-row)").length;
  rowCount.textContent = n + " phrase" + (n !== 1 ? "s" : "");
}

function highlightPhraseRow(target) {
  phraseListEl.querySelectorAll(".phrase-row").forEach(r => r.classList.remove("active"));
  if (target) target.classList.add("active");
}

// Sync phrase list highlight and live WYSIWYG overlay as the source video plays
sourcePlayer.addEventListener("timeupdate", () => {
  const t = sourcePlayer.currentTime;
  const rows = Array.from(phraseListEl.querySelectorAll(".phrase-row:not(.gap-row)"));
  let activeRow = null;
  for (let i = 0; i < rows.length; i++) {
    const start = parseFloat(rows[i].dataset.start);
    const nextStart = i < rows.length - 1 ? parseFloat(rows[i + 1].dataset.start) : Infinity;
    if (t >= start && t < nextStart) { activeRow = rows[i]; break; }
  }
  if (activeRow && !activeRow.classList.contains("active")) {
    highlightPhraseRow(activeRow);
    activeRow.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  // Render Live WYSIWYG Subtitle Overlay on video stage
  const overlay = $("liveCaptionOverlay");
  if (overlay && currentWords && currentWords.length) {
    const currentWord = currentWords.find(w => t >= w.start && t <= w.end);
    if (currentWord) {
      const activeText = currentWord.word;
      const highlightColor = highlightEl ? highlightEl.value : "#FFD60A";
      const fontVal = $("font") ? $("font").value : "Outfit";
      overlay.style.fontFamily = `'${fontVal}', sans-serif`;
      overlay.innerHTML = `<span>${activeText.replace(/</g, "&lt;")}</span>`;
      overlay.style.display = "block";
      const span = overlay.querySelector("span");
      if (span) {
        span.className = "word-active";
        span.style.color = highlightColor;
      }
    } else {
      overlay.style.display = "none";
    }
  }
});

function fmtTime(sec) {
  const m = Math.floor(sec / 60);
  const s = (sec % 60).toFixed(1).padStart(4, "0");
  return `${m}:${s}`;
}

let _proxyWatchTimer = null;
/** Reload #sourcePlayer once the H.264 edit proxy is ready (HEVC → playable). */
function _watchEditProxy(jobId) {
  if (_proxyWatchTimer) {
    clearInterval(_proxyWatchTimer);
    _proxyWatchTimer = null;
  }
  if (!jobId || !sourcePlayer) return;
  let tries = 0;
  _proxyWatchTimer = setInterval(async () => {
    tries += 1;
    if (tries > 40 || currentJobId !== jobId) {
      clearInterval(_proxyWatchTimer);
      _proxyWatchTimer = null;
      return;
    }
    try {
      const res = await fetch("/status/" + jobId);
      if (!res.ok) return;
      const s = await res.json();
      if (s.edit_proxy) {
        const t = sourcePlayer.currentTime || 0;
        sourcePlayer.src = "/raw-upload/" + jobId + "?proxy=1&t=" + Date.now();
        sourcePlayer.addEventListener("loadedmetadata", () => {
          try { sourcePlayer.currentTime = t; } catch { /* ignore */ }
        }, { once: true });
        clearInterval(_proxyWatchTimer);
        _proxyWatchTimer = null;
      }
    } catch { /* ignore */ }
  }, 3000);
}

function showEditor(words, saved = {}) {
  // Never present an empty Transcript Cut as "ready" — that produced the
  // black player + "0 phrases" + "No active job" dead-end.
  if (!currentJobId || !Array.isArray(words) || !words.length) {
    if (editor) editor.classList.add("hidden");
    if (typeof setActiveTab === "function") setActiveTab("ingest");
    const meta = currentJobId ? (jobsById[currentJobId] || {}) : null;
    if (meta && meta.status === "error") {
      showError("Transcription error: " + (meta.error || "unknown"), {
        allowRetry: true,
        jobId: currentJobId,
        mediaInfo: meta.media_info || null,
      });
    } else {
      showError(
        "No transcript yet. Drop a video on Ingest and wait for Whisper to finish.",
        { allowRetry: false }
      );
    }
    return;
  }

  if (retranscribeBtn) retranscribeBtn.disabled = false;
  if (saved.style) applyStyle(saved.style);
  if (saved.audio) applyAudio(saved.audio);
  if (saved.emoji_rules) applyEmojiRules(saved.emoji_rules);

  // Reveal the Result tab if this job already has a finished render.
  if (saved && saved.output) {
    const resultBtn = document.getElementById("tabResult");
    if (resultBtn) resultBtn.classList.remove("hidden");
  }

  // Load the original uploaded video into the source player.
  // For HEVC iPhone MOVs Chrome-on-Windows is often black until the H.264
  // edit proxy lands — keep refreshing briefly until /raw-upload serves it.
  sourcePlayer.src = "/raw-upload/" + currentJobId + "?t=" + Date.now();
  if (typeof _watchEditProxy === "function") _watchEditProxy(currentJobId);

  // Populate the editable subtitle list
  currentWords = words;
  renderPhraseList(words);
  updateRowCount();
  clearEditHistory();

  // Show audio preview panel if any enhancement is enabled
  updateAudioPreviewVisibility();

  editor.classList.remove("hidden");
  localStorage.setItem("subtitleBurner:lastJobId", currentJobId);

  // After first transcription, stay on Ingest with ready CTAs (Phase 1 shell).
  // Edit words / Caption look / Shorts / Timeline are explicit next actions.
  const jobDur = _jobDurationFromWords(words);
  const isLongForm = jobDur >= 240;
  const longBadge = $("hlLongFormBadge");
  if (longBadge) longBadge.style.display = isLongForm ? "" : "none";

  const landOn = (saved && saved._landOn) || "ingest";
  // Legacy "transcript" / Edit Words landings redirect to Timeline.
  if (landOn === "transcript" || landOn === "editor") {
    if (typeof window.openTimelineEditor === "function" && currentJobId) {
      window.openTimelineEditor(currentJobId);
    } else {
      setActiveTab("editor");
    }
  } else {
    setActiveTab("ingest");
  }
  if (typeof updateAiEditNudge === "function") updateAiEditNudge(false);
  if (landOn !== "transcript" && landOn !== "editor" && typeof updateReadyActions === "function") {
    updateReadyActions();
    const ready = $("readyActions");
    if (ready) ready.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  // Restore prior AI Shorts suggestions if the job already has them.
  if (Array.isArray(saved.clip_suggestions) && saved.clip_suggestions.length && typeof renderHighlights === "function") {
    renderHighlights(saved.clip_suggestions, saved.clip_format || "auto");
    if (hlStatus) {
      hlStatus.textContent = `${saved.clip_suggestions.length} short${saved.clip_suggestions.length === 1 ? "" : "s"} ready — Open in Timeline or Export clip.`;
    }
  }

  // Auto-Generate Shorts after upload removed from Ingest — use AI Shorts tab /
  // ready "Find Shorts" only.
}

function _jobDurationFromWords(words) {
  if (!words || !words.length) return 0;
  try {
    return Math.max(0, Number(words[words.length - 1].end) || 0);
  } catch {
    return 0;
  }
}

async function maybeAutoGenerateShorts(jobId, opts) {
  opts = opts || {};
  const cb = $("autoGenerateShorts");
  const force = !!opts.force;
  if (!force && (!cb || !cb.checked)) return;
  if (!jobId) return;
  if ($("hlGeminiDisabled")) {
    if (hlStatus) hlStatus.textContent = "Auto-Generate Shorts needs GEMINI_API_KEY.";
    return;
  }
  // Already have suggestions (restored from job).
  if (hlResults && hlResults.children.length) {
    if (hlStatus) {
      hlStatus.textContent = `⚡ ${hlResults.children.length} short${hlResults.children.length === 1 ? "" : "s"} ready — open AI Shorts when you want them.`;
    }
    if (opts.switchTab) setActiveTab("highlights");
    return;
  }

  if (hlStatus) hlStatus.textContent = "⚡ Auto-generating shorts…";
  if (hlFindBtn) hlFindBtn.disabled = true;
  try {
    const format = (hlFormatEl && hlFormatEl.value) || "auto";
    const num = (hlCountEl && parseInt(hlCountEl.value, 10)) || 5;
    const durations = Array.from(document.querySelectorAll(".hl-dur:checked"))
      .map((el) => parseInt(el.value, 10))
      .filter((n) => !isNaN(n));
    const res = await fetch("/auto-process-job", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: jobId,
        format,
        num_clips: num,
        target_durations: durations.length ? durations : [30, 60],
      }),
    });
    const data = await res.json();
    if (!res.ok || data.error) throw new Error(data.error || res.statusText);
    const clips = data.clips || [];
    renderHighlights(clips, format);
    if (hlStatus) {
      hlStatus.textContent = clips.length
        ? `⚡ Auto-generated ${clips.length} short${clips.length === 1 ? "" : "s"}. Open in Timeline or Export clip.`
        : "Auto-generate returned no clips — try Find highlights with different lengths.";
    }
    const badge = document.querySelector('.main-tab[data-tab="highlights"]');
    if (badge && clips.length) {
      badge.title = `${clips.length} shorts ready`;
    }
    if (opts.switchTab && clips.length) setActiveTab("highlights");
    try { await refreshReframeStatus(); } catch { /* optional */ }
  } catch (e) {
    if (hlStatus) hlStatus.textContent = "Auto-generate failed: " + e.message;
  } finally {
    if (hlFindBtn && !$("hlGeminiDisabled")) hlFindBtn.disabled = false;
  }
}

// ---- Phase 2: Render ----
// (legacy maybeAutoGenerateShorts replaced above; keep render wiring)
renderBtn.onclick = async () => {
  if (typeof window.runInstantExport === "function") {
    return window.runInstantExport({ forceJobRender: true });
  }
  const editedWords = collectEditedWords({ silent: true });
  const words = editedWords.length ? editedWords : (currentWords || []);
  if (!words.length) {
    alert("No subtitle phrases to render — upload and wait for transcript ready.");
    return;
  }

  const emojiRules = getEmojiRules();
  currentWords = words;
  saveDraftNow();

  result.classList.add("hidden");
  progress.classList.remove("hidden");
  renderBtn.disabled = true;
  barFill.style.width = "5%";
  statusText.textContent = "Sending to renderer…";

  try {
    const res = await fetch("/render", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: currentJobId,
        words,
        style: getStyle(),
        audio: getAudio(),
        emoji_rules: emojiRules,
      }),
    });
    const job = await res.json();
    if (job.error) throw new Error(job.error);
    pollRender(job.job_id);
  } catch (e) {
    showError("Render failed: " + e.message);
    renderBtn.disabled = false;
  }
};

async function pollRender(jobId) {
  let s;
  try {
    const res = await fetch("/status/" + jobId);
    if (res.status === 404) {
      // Only surface if this is still the active job.
      if (!currentJobId || currentJobId === jobId) {
        showError("Job is no longer available on the server. Please re-upload.");
        renderBtn.disabled = false;
      }
      return;
    }
    s = await res.json();
  } catch (e) {
    setTimeout(() => pollRender(jobId), 3000);
    return;
  }

  const isActive = !currentJobId || currentJobId === jobId;
  if (isActive) {
    barFill.style.width = (s.progress || 10) + "%";
    statusText.textContent = capitalize(s.status) + "… " + (s.progress != null ? (s.progress + "%") : "");
  }

  if (s.status === "done") {
    // Always wire download for the finished job — long renders often finish
    // after the user browsed away; still surface the file when they return
    // or when Instant Export left Ingest waiting.
    if (typeof window.showExportDone === "function") {
      window.showExportDone(s.output, { jobId, force: isActive });
    } else if (isActive) {
      barFill.style.width = "100%";
      progress.classList.add("hidden");
      result.classList.remove("hidden");
      player.src = "/preview/" + s.output;
      dl.href = "/download/" + s.output;
      renderBtn.disabled = false;
      result.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    if (renderBtn) renderBtn.disabled = false;
    return;
  }

  if (s.status === "error") {
    if (isActive) {
      showError("Render error: " + s.error);
      renderBtn.disabled = false;
    }
    return;
  }

  // Keep polling even if the user switched jobs — long (>2.5 min) encodes
  // must not be abandoned by the UI.
  setTimeout(() => pollRender(jobId), 2000);
}

// "Edit transcript again" — open Edit words panel
reEditBtn.onclick = () => {
  result.classList.add("hidden");
  if (typeof openEditWords === "function") openEditWords();
  else {
    setActiveTab("transcript");
    editor.scrollIntoView({ behavior: "smooth", block: "start" });
  }
};

// "Re-transcribe" — discard current words and re-run Whisper on the video.
// Useful when timestamps have drifted from the actual frames (typically when
// the job's video file is itself the output of a previous render/clip op).
if (retranscribeBtn) {
  retranscribeBtn.onclick = async () => {
    if (!currentJobId) return;
    const ok = confirm(
      "Re-transcribe this video? Your current transcript edits will be discarded and replaced with a fresh Whisper pass."
    );
    if (!ok) return;
    retranscribeBtn.disabled = true;
    const okRun = await startRetranscribe(currentJobId);
    if (!okRun) retranscribeBtn.disabled = false;
  };
}

// Caption export — backend builds the SRT/VTT from the latest stored words
// in jobs.db. If the user has uncommitted transcript edits in the editor,
// flush them via saveDraftNow first so the export reflects what's on
// screen, not the last persisted state.
async function _downloadCaptions(ext) {
  if (!currentJobId) {
    alert("Open a transcribed video first.");
    return;
  }
  if (typeof saveDraftNow === "function") {
    try { await saveDraftNow(); } catch { /* best-effort */ }
  }
  const url = `/export-captions/${currentJobId}.${ext}`;
  // Use a hidden anchor click so the Content-Disposition header drives the
  // filename instead of forcing one we'd guess wrong.
  const a = document.createElement("a");
  a.href = url;
  a.style.display = "none";
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}
if (exportSrtBtn) exportSrtBtn.onclick = () => _downloadCaptions("srt");
if (exportVttBtn) exportVttBtn.onclick = () => _downloadCaptions("vtt");

// Interview-reframe analysis. POSTs to /analyze-reframe, then polls the
// dedicated /reframe-status endpoint until ready. Once ready, the
// "Apply 9:16 reframe on next render" checkbox enables.
const reframeAnalyzeBtn = $("reframeAnalyzeBtn");
const reframeSwapBtn    = $("reframeSwapBtn");
const reframeEnabled    = $("reframeEnabled");
const reframeStatus     = $("reframeStatus");
let _reframePollTimer = null;

// One caption card: up to `size` words, and never two people's words.
//
// It used to be a plain cut every N words. When one person finished on the
// second word of a card, the next person's first word was put on the end
// of it -- one row under the first person's name, and reassigning the row
// dragged that word along. The card now breaks where the speaker changes.
// Words with no speaker never force a break. app.py's group_words is the
// same rule for the burned captions; a test holds the two together.
//
// Returns [{from: index of the first word, words: [...]}].
function captionWordGroups(words, size) {
  const n = Math.max(1, Number(size) || 3);
  const out = [];
  let cur = null;
  let who = "";
  (words || []).forEach((w, i) => {
    const sp = (w && w.speaker) || "";
    if (!cur || cur.words.length >= n || (sp && who && sp !== who)) {
      cur = { from: i, words: [] };
      out.push(cur);
      who = "";
    }
    cur.words.push(w);
    if (sp) who = sp;
  });
  return out;
}
window.captionWordGroups = captionWordGroups;

// What the detection actually did, in one line.
//
// The count on its own is not enough to act on: 2 and 3 look identical as
// numbers, and the whole reason this exists is that 2 was wrong. Saying
// which pass produced the answer -- and what the other pass found -- turns
// it from a verdict into evidence you can disagree with.
// What the listening step found (speaker_listen.py): a model that hears the
// clip says who speaks each line, and the voice analyser is the second
// opinion. Said in full, because "2 speakers" alone cannot be judged.
function describeSpeakerListening(l) {
  if (!l) return "";
  if (!l.used) {
    return l.why
      ? ` · could not listen to the clip (${l.why}), so this is the voice analyser alone`
      : "";
  }
  const people = Array.isArray(l.people) ? l.people : [];
  const n = people.length;
  const who = people
    .map((p) => String((p && p.description) || "").trim())
    .filter(Boolean)
    .map((d) => (d.length > 60 ? d.slice(0, 57) + "…" : d));
  const compared = (Number(l.agree) || 0) + (Number(l.differ) || 0);
  let second = "";
  if (compared) {
    second = ` · the voice analyser agreed on ${l.agree} of ${compared} lines`;
  } else if (Number(l.voice_people) && Number(l.voice_people) !== n) {
    second = ` · the voice analyser heard ${l.voice_people} ` +
             `${Number(l.voice_people) === 1 ? "voice" : "voices"} and could ` +
             `not tell these people apart`;
  }
  const check = Number(l.to_check)
    ? ` · ${l.to_check} line${Number(l.to_check) === 1 ? "" : "s"} marked “?” to check`
    : "";
  return ` — listened to the clip (${l.sent || "sound"}) and heard ${n} ` +
         `${n === 1 ? "person" : "people"} talking` +
         (who.length ? `: ${who.join("; ")}` : "") + second + check;
}
window.describeSpeakerListening = describeSpeakerListening;

function describeSpeakerDetection(det) {
  if (det && det.listen && det.listen.used) return describeSpeakerListening(det.listen);
  const notHeard = det && det.listen ? describeSpeakerListening(det.listen) : "";
  return describeSpeakerPasses(det) + notHeard;
}

function describeSpeakerPasses(det) {
  if (!det || det.mode !== "auto" || !Array.isArray(det.passes)) return "";
  // Labels that held almost none of the talking are fragments of someone
  // else's voice; they were joined to that person rather than counted.
  // Others were checked against the transcript: a voice that never holds a
  // sentence of its own (music, a sound effect, a slip mid-sentence).
  const folded = Array.isArray(det.folded) ? det.folded : [];
  const nWords = folded.filter((f) => f && f.why === "words").length;
  const nFold = folded.length - nWords;
  const fold =
    (nFold ? ` · ${nFold} short fragment${nFold === 1 ? "" : "s"} joined to the nearest speaker` : "") +
    (nWords ? ` · ${nWords} stray voice${nWords === 1 ? "" : "s"} that never held a sentence ` +
              `(music or a slip) joined to the nearest speaker` : "");
  // The picture set a limit on a short clip: everyone seen, plus one
  // voice off camera.
  const seenN = Number(det.seen_people) || 0;
  const limit = det.picture_limit
    ? ` · listened for at most ${det.picture_limit}: the picture shows ` +
      `${seenN} ${seenN === 1 ? "person" : "people"} talking`
    : "";
  // Stopped at the limit is not the same as counted. Say which it was.
  if (det.confidence === "capped") {
    return ` — this is your limit of ${det.ceiling}, not a count: it would ` +
           `have gone higher. Set Speakers to Auto, or pick the real number` + fold;
  }
  const counts = det.passes.map((p) => p.speaker_count);
  if (det.passes.length < 2) {
    // One pass on purpose: the sound never goes quiet, and the sensitive
    // passes split a voice on the music under it.
    const bed = det.sound_bed
      ? " — music or noise runs under the voices, so only the normal pass was used" : "";
    return bed + fold + limit;
  }
  // The picture was the tie-break: the sensitive passes agreed on more
  // voices than there are people to be seen, so the normal pass was kept.
  if (det.confidence === "picture") {
    const seen = Number(det.seen_people) || 0;
    return ` — the sensitive passes heard ${Math.max(...counts)} voices, but the ` +
           `picture shows ${seen} ${seen === 1 ? "person" : "people"}, so this is ` +
           `the normal pass` + fold + limit;
  }
  // Plain words. "split_more found 4" is the parameter name leaking out.
  const WORDS = { normal: "normal", split: "sensitive",
                  split_more: "most sensitive", merge: "merged" };
  const others = det.passes
    .filter((p) => p.sensitivity !== (det.chosen && det.chosen.sensitivity))
    .map((p) => `${WORDS[p.sensitivity] || p.sensitivity} found ` +
                `${p.capped ? "at least " : ""}${p.speaker_count}`)
    .join(", ");
  const agreed = new Set(counts).size === 1;
  if (agreed) return ` — held steady across ${det.passes.length} passes` + fold + limit;
  const doubt = det.confidence === "uncertain"
    ? " — the passes disagreed, so this is the normal pass; treat it as a best guess" : "";
  return ` — ${others}${doubt}` + fold + limit;
}
window.describeSpeakerDetection = describeSpeakerDetection;

function renderIngestSpeakerCards(stats) {
  const wrap = $("ingestSpeakerCards");
  if (!wrap) return;
  const breakdown = (stats && stats.speaker_breakdown) || [];
  if (!breakdown.length) {
    wrap.innerHTML =
      `<p id="ingestSpeakerEmpty" class="muted" style="font-size:.78rem;line-height:1.5;margin:0 0 8px;padding:10px;background:rgba(30,41,59,0.4);border-radius:8px;border:1px solid rgba(255,255,255,0.06)">` +
      `No speakers yet. Click <strong>Analyze</strong> (or Analyze on Transcript Cut) — live cards appear after diarization. Auto-Generate Shorts is Gemini-only and does not run speakers.` +
      `</p>`;
    return;
  }
  const ts = Date.now();
  syncSpeakerColorPickers(breakdown.map((s) => s.id));
  wrap.innerHTML = "";
  breakdown.forEach((spk, i) => {
    const color = colorForSpeaker(spk.id, i);
    const card = document.createElement("div");
    card.className = "speaker-card";
    card.dataset.speakerId = spk.id;
    const avatar = document.createElement("img");
    avatar.className = "speaker-avatar";
    avatar.alt = spk.label || spk.id;
    avatar.src = currentJobId
      ? `/reframe-speaker-avatar/${currentJobId}/${encodeURIComponent(spk.id)}?t=${ts}`
      : "";
    avatar.onerror = () => { avatar.style.display = "none"; };

    const meta = document.createElement("div");
    meta.style.cssText = "flex:1;min-width:0";
    meta.innerHTML =
      `<div style="font-weight:600;font-size:0.85rem">${spk.label || speakerLabel(spk.id)}</div>` +
      `<div style="font-size:0.74rem;color:#94a3b8">${spk.speech_pct}% speech · ${spk.speech_sec}s · ${spk.id}</div>`;

    const pill = document.createElement("span");
    pill.className = "speaker-pill";
    pill.textContent = spk.label || speakerLabel(spk.id);
    pill.style.cssText =
      `background:${color}33;color:${color};border:1px solid ${color}88`;

    card.appendChild(avatar);
    card.appendChild(meta);
    card.appendChild(pill);
    wrap.appendChild(card);
  });
}

async function refreshReframeStatus() {
  if (!currentJobId) return;
  try {
    const res = await fetch(`/reframe-status/${currentJobId}`);
    const data = await res.json();
    if (data.ready && data.stats) {
      if (reframeStatus) {
        const faceStatus = data.stats.faces_status || (data.stats.faces_skipped ? "skipped" : "ok");
        const faceHits = data.stats.face_hit_frames;
        let faceNote = "";
        if (faceStatus === "skipped") {
          // The warning now names the installed mediapipe and the pin, which
          // is something you can act on. "Check mediapipe" in a title
          // tooltip nobody hovers was the reason the deploy stayed broken.
          const why = String(data.stats.faces_warning || "").trim();
          faceNote = why
            ? ` · faces skipped, speakers still OK — ${
                why.length > 140 ? why.slice(0, 137) + "…" : why}`
            : " · faces skipped (speakers still OK — check mediapipe)";
        } else if (faceStatus === "no_detections") {
          faceNote = " · 0 faces found (detector ran — try Re-analyze / better light)";
        } else if (typeof faceHits === "number") {
          faceNote = `, ${faceHits}/${data.stats.face_samples || 0} frames with faces`;
        } else {
          faceNote = `, ${data.stats.face_samples || 0} face samples`;
        }
        reframeStatus.textContent =
          `✓ ${data.stats.speaker_count} speakers${faceNote}` +
          describeSpeakerDetection(data.stats.speaker_detection);
        reframeStatus.style.color = "";
        if (data.stats.faces_warning && faceStatus !== "ok" && reframeStatus) {
          reframeStatus.title = String(data.stats.faces_warning);
        }      }
      if (reframeEnabled) {
        reframeEnabled.disabled = false;
        reframeEnabled.checked = true; // Auto-check when analysis is ready!
      }
      if (reframeAnalyzeBtn) reframeAnalyzeBtn.textContent = "Re-analyze";
      refreshReframePreview();
      refreshSpeakerAvatars();
      renderIngestSpeakerCards(data.stats);
      const ingestBtn = $("ingestAnalyzeBtn");
      if (ingestBtn) ingestBtn.textContent = "Re-analyze";
      // Stamp word.speaker + refresh Transcript Cut coloring.
      try {
        await fetch(`/stamp-speakers/${currentJobId}`, { method: "POST" });
        const st = await fetch(`/status/${currentJobId}`).then((r) => r.json());
        if (Array.isArray(st.words) && st.words.length) {
          currentWords = _sanitizeWords(st.words);
          if (phraseListEl && !phraseListEl.closest(".hidden")) {
            renderPhraseList(currentWords);
            updateRowCount();
          }
        }
      } catch { /* optional */ }
    } else {
      if (reframeStatus) reframeStatus.textContent = "Not analysed yet";
      if (reframeEnabled) {
        reframeEnabled.disabled = true;
        reframeEnabled.checked = false;
      }
      if (reframeAnalyzeBtn) reframeAnalyzeBtn.textContent = "Analyze speakers + faces";
      const box = $("reframePreviewBox");
      if (box) box.style.display = "none";
      const spkBox = $("reframeSpeakerBox");
      if (spkBox) spkBox.style.display = "none";
      renderIngestSpeakerCards(null);
      const ingestBtn = $("ingestAnalyzeBtn");
      if (ingestBtn) ingestBtn.textContent = "Analyze";
    }
  } catch { /* offline — silent */ }
}

// What the two Analyze controls mean, in one place -- Ingest Analyze and the
// Timeline's "Analyze whole edit" both send this, so they cannot drift.
//
// Worth stating because it is the thing that was misread: "Up to N" sends
// max_speakers, which is a permissive RANGE. The clustering still chooses
// its own number inside it, so "Up to 6" never asked for 6. "Exactly N"
// sends num_speakers, which forces the split -- right once you know the
// answer, wrong while you are still asking what it is.
function analyzeSpeakerOptions() {
  const body = {};
  const sel = document.getElementById("analyzeMaxSpeakers");
  const raw = sel && sel.value ? String(sel.value) : "";
  if (raw.startsWith("exact:")) {
    const n = parseInt(raw.slice(6), 10);
    if (n > 0) body.num_speakers = n;
  } else if (raw) {
    const n = parseInt(raw, 10);
    if (n > 0) { body.max_speakers = n; body.min_speakers = 1; }
  }
  // "auto" is the default on both sides, so sending it is redundant -- but
  // sending it anyway means the request says what it wants rather than
  // relying on two defaults agreeing. They disagreed once already, which is
  // how "Up to 6" came to mean something nobody intended.
  const sens = document.getElementById("analyzeSensitivity");
  if (sens && sens.value) body.sensitivity = sens.value;
  return body;
}
window.analyzeSpeakerOptions = analyzeSpeakerOptions;

async function startReframeAnalyze(triggerBtn, opts) {
  opts = opts || {};
  const jobId = opts.jobId || currentJobId;
  const onStatus = typeof opts.onStatus === "function" ? opts.onStatus : null;
  const onProgress = typeof opts.onProgress === "function" ? opts.onProgress : null;
  // Soft cap — pyannote can be slow on CPU, but 30min with no ready/error is a hung worker.
  const MAX_MS = Number(opts.maxMs) > 0 ? Number(opts.maxMs) : 18 * 60 * 1000;
  const STUCK_MS = Number(opts.stuckMs) > 0 ? Number(opts.stuckMs) : 4 * 60 * 1000;
  if (!jobId) {
    alert("Select a Main clip in Timeline (or a transcribed video), then click Analyze speakers.");
    return Promise.reject(new Error("No job selected"));
  }
  // Prefer the Timeline-selected source when Analyze is launched from Timeline.
  if (opts.jobId) currentJobId = opts.jobId;
  if (triggerBtn) triggerBtn.disabled = true;
  if (reframeAnalyzeBtn) reframeAnalyzeBtn.disabled = true;
  const ingestBtn = $("ingestAnalyzeBtn");
  const tlBtn = $("tlAnalyzeBtn");
  const tlAllBtn = $("tlAnalyzeAllBtn");
  if (ingestBtn) {
    ingestBtn.disabled = true;
    ingestBtn.textContent = "Analysing…";
  }
  if (tlBtn && tlBtn !== triggerBtn) {
    tlBtn.disabled = true;
    tlBtn.textContent = "Analysing…";
  }
  if (tlAllBtn && tlAllBtn !== triggerBtn) tlAllBtn.disabled = true;
  if (reframeAnalyzeBtn) reframeAnalyzeBtn.textContent = "Analysing…";
  if (reframeSwapBtn) reframeSwapBtn.style.display = "none";
  if (reframeStatus) {
    reframeStatus.style.color = "";
    reframeStatus.textContent = "Starting…";
  }
  if (onStatus) onStatus("Starting…");
  if (onProgress) onProgress(3);
  // Ensure the empty/status node exists even after cards were rendered.
  let empty = $("ingestSpeakerEmpty");
  const cardsWrap = $("ingestSpeakerCards");
  if (!empty && cardsWrap) {
    cardsWrap.innerHTML =
      `<p id="ingestSpeakerEmpty" class="muted" style="font-size:.78rem;line-height:1.5;margin:0 0 8px;padding:10px;background:rgba(30,41,59,0.4);border-radius:8px;border:1px solid rgba(255,255,255,0.06)"></p>`;
    empty = $("ingestSpeakerEmpty");
  }
  if (empty) empty.textContent = "Analysing speakers… (GPU if available; CPU uses multi-core on Linux)";

  const unlockAnalyzeBtns = () => {
    if (reframeAnalyzeBtn) reframeAnalyzeBtn.disabled = false;
    if (ingestBtn) ingestBtn.disabled = false;
    if (tlBtn) {
      tlBtn.disabled = false;
      if (!tlBtn.textContent || /analys/i.test(tlBtn.textContent)) tlBtn.textContent = "Analyze speakers";
    }
    if (tlAllBtn) tlAllBtn.disabled = false;
  };

  if (_reframePollTimer) {
    clearInterval(_reframePollTimer);
    _reframePollTimer = null;
  }

  try {
    const res = await fetch("/analyze-reframe", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.assign({ job_id: jobId },
                                         analyzeSpeakerOptions())),
    });
    let data = null;
    try {
      data = await res.json();
    } catch (_) {
      throw new Error(
        res.status === 404
          ? "Analyze endpoint missing — restart the app after pulling."
          : `Server returned ${res.status} (not JSON). Restart the Studio server.`
      );
    }
    if (!res.ok || (data && data.error)) {
      let msg = (data && data.error) || `Analyze failed (${res.status})`;
      if (data && data.deps) {
        const d = data.deps;
        msg += `\n\nDeps in this process:\n` +
          `• HF_TOKEN: ${d.hf_token ? "present" : "MISSING"}\n` +
          `• pyannote: ${d.pyannote}\n` +
          `• mediapipe: ${d.mediapipe}` +
          (d.faces_ok === false ? "\n(Face crops optional — speakers should still work after update.)" : "");
      }
      throw new Error(msg);
    }
    const deviceHint = data.diarization_device ? ` · ${data.diarization_device}` : "";
    if (data.faces_note) {
      if (reframeStatus) reframeStatus.textContent = data.faces_note;
      if (empty) empty.textContent = data.faces_note;
      if (onStatus) onStatus(data.faces_note);
    }
    const startMsg = `Analysing speakers + faces${deviceHint}…`;
    if (reframeStatus) reframeStatus.textContent = startMsg;
    if (empty) empty.textContent = startMsg;
    if (onStatus) onStatus(startMsg);
    if (onProgress) onProgress(8);
    if (data.faces_note && empty) {
      empty.textContent = `Analysing speakers${deviceHint}… (${data.faces_note})`;
    }

    return await new Promise((resolve, reject) => {
      let pollFails = 0;
      const startedAt = Date.now();
      let lastProgress = -1;
      let lastProgressAt = Date.now();
      _reframePollTimer = setInterval(async () => {
        try {
          const elapsed = Date.now() - startedAt;
          if (elapsed > MAX_MS) {
            clearInterval(_reframePollTimer);
            _reframePollTimer = null;
            unlockAnalyzeBtns();
            const msg = "Analyze timed out after ~" + Math.round(MAX_MS / 60000)
              + " min — worker may be stuck. Stop+Run, check HF_TOKEN / pyannote access, then try again.";
            if (reframeStatus) { reframeStatus.textContent = "❌ " + msg; reframeStatus.style.color = "#ff8a8a"; }
            if (empty) empty.textContent = msg;
            if (onStatus) onStatus("❌ " + msg);
            if (ingestBtn) ingestBtn.textContent = "Analyze";
            if (reframeAnalyzeBtn) reframeAnalyzeBtn.textContent = "Analyze speakers + faces";
            reject(new Error(msg));
            return;
          }
          const statusRes = await fetch(`/reframe-status/${jobId}`);
          let r = null;
          try {
            r = await statusRes.json();
          } catch (_) {
            pollFails += 1;
            if (pollFails >= 5) {
              clearInterval(_reframePollTimer);
              _reframePollTimer = null;
              unlockAnalyzeBtns();
              if (ingestBtn) ingestBtn.textContent = "Analyze";
              if (reframeAnalyzeBtn) reframeAnalyzeBtn.textContent = "Analyze speakers + faces";
              const msg = "Lost contact with server while analysing — try Analyze again.";
              if (empty) empty.textContent = msg;
              if (onStatus) onStatus(msg);
              reject(new Error(msg));
            }
            return;
          }
          pollFails = 0;
          if (r.ready) {
            clearInterval(_reframePollTimer);
            _reframePollTimer = null;
            if (onProgress) onProgress(100);
            await refreshReframeStatus();
            unlockAnalyzeBtns();
            if (tlBtn) tlBtn.textContent = "Re-analyze";
            if (reframeEnabled) {
              reframeEnabled.disabled = false;
              reframeEnabled.checked = true;
            }
            if (onStatus) {
              const n = (r.stats && r.stats.speaker_count) || "?";
              onStatus(`✓ ${n} speakers — Host/Guest colors apply in transcript`);
            }
            if (typeof window.onTimelineAnalyzeReady === "function") {
              try { window.onTimelineAnalyzeReady(jobId, r); } catch (_) { /* optional */ }
            }
            resolve(r);
          } else if (r.error) {
            clearInterval(_reframePollTimer);
            _reframePollTimer = null;
            if (reframeStatus) {
              reframeStatus.textContent = `❌ ${r.error}`;
              reframeStatus.style.color = "#ff8a8a";
            }
            if (empty) empty.textContent = "Analyze failed: " + r.error;
            if (onStatus) onStatus("❌ " + r.error);
            unlockAnalyzeBtns();
            if (ingestBtn) ingestBtn.textContent = "Analyze";
            if (reframeAnalyzeBtn) reframeAnalyzeBtn.textContent = "Analyze speakers + faces";
            reject(new Error(r.error));
          } else if (r.status) {
            const pct = r.progress != null ? Number(r.progress) : null;
            if (pct != null && onProgress) onProgress(pct);
            const listening = /diariz|still listening|analysing speakers|how many people|pass \d/i.test(r.status || "");
            if (pct != null && pct !== lastProgress) {
              lastProgress = pct;
              lastProgressAt = Date.now();
            } else if (listening) {
              // This pass sits on one number on purpose. A frozen percent
              // is not a dead worker. The overall timer still applies.
              lastProgressAt = Date.now();
            } else if (Date.now() - lastProgressAt > STUCK_MS) {
              clearInterval(_reframePollTimer);
              _reframePollTimer = null;
              unlockAnalyzeBtns();
              const msg = "Analyze stuck at " + (lastProgress >= 0 ? lastProgress + "%" : r.status)
                + " for ~" + Math.round(STUCK_MS / 60000)
                + " min. Often HF gated model / missing chromium deps — Stop+Run and check Analyze deps.";
              if (reframeStatus) { reframeStatus.textContent = "❌ " + msg; reframeStatus.style.color = "#ff8a8a"; }
              if (empty) empty.textContent = msg;
              if (onStatus) onStatus("❌ " + msg);
              if (ingestBtn) ingestBtn.textContent = "Analyze";
              if (reframeAnalyzeBtn) reframeAnalyzeBtn.textContent = "Analyze speakers + faces";
              reject(new Error(msg));
              return;
            }
            const msg = `${r.status}${pct != null ? ` (${pct}%)` : ""}`;
            if (reframeStatus) reframeStatus.textContent = msg;
            if (empty) empty.textContent = msg;
            if (onStatus) onStatus(msg);
          }
        } catch (pollErr) {
          pollFails += 1;
          if (pollFails >= 5) {
            clearInterval(_reframePollTimer);
            _reframePollTimer = null;
            unlockAnalyzeBtns();
            if (ingestBtn) ingestBtn.textContent = "Analyze";
            const msg = "Analyze poll failed: " + (pollErr.message || pollErr);
            if (empty) empty.textContent = msg;
            if (onStatus) onStatus(msg);
            reject(pollErr);
          }
        }
      }, 1500);
    });
  } catch (e) {
    if (reframeStatus) {
      reframeStatus.textContent = "Error: " + e.message;
      reframeStatus.style.color = "#ff8a8a";
    }
    unlockAnalyzeBtns();
    if (ingestBtn) ingestBtn.textContent = "Analyze";
    if (reframeAnalyzeBtn) reframeAnalyzeBtn.textContent = "Analyze speakers + faces";
    if (empty) empty.textContent = "Analyze failed: " + e.message;
    if (onStatus) onStatus("Error: " + e.message);
    if (!opts.quietAlert) alert("Analyze failed:\n\n" + e.message);
    throw e;
  }
}

window.startReframeAnalyze = startReframeAnalyze;

if (reframeAnalyzeBtn) {
  reframeAnalyzeBtn.onclick = () => startReframeAnalyze(reframeAnalyzeBtn);
}
const ingestAnalyzeBtn = $("ingestAnalyzeBtn");
if (ingestAnalyzeBtn) {
  ingestAnalyzeBtn.onclick = () => startReframeAnalyze(ingestAnalyzeBtn);
}
// Backup: event delegation in case the Ingest button node is recreated.
document.addEventListener("click", (e) => {
  const btn = e.target && e.target.closest && e.target.closest("#ingestAnalyzeBtn");
  if (!btn) return;
  // Prefer the direct handler; this catches cases where onclick was wiped.
  if (btn.onclick) return;
  e.preventDefault();
  startReframeAnalyze(btn);
});

// Live-tint Ingest speaker pills + Transcript phrase colors when pickers change.
// (Dynamic pickers wire their own input handlers in syncSpeakerColorPickers.)
document.addEventListener("input", (e) => {
  const t = e.target;
  if (!t || !t.dataset || !t.dataset.speakerColor) return;
  if (t.id !== "hostColor" && t.id !== "guestColor") return;
  // Host/Guest legacy fields may still exist before first Analyze expand.
  const cards = document.querySelectorAll("#ingestSpeakerCards .speaker-card");
  cards.forEach((card) => {
    const sid = card.dataset.speakerId;
    const color = colorForSpeaker(sid);
    const pill = card.querySelector(".speaker-pill");
    if (pill) {
      pill.style.background = color + "33";
      pill.style.color = color;
      pill.style.borderColor = color + "88";
    }
  });
  if (currentWords && currentWords.some((w) => w.speaker) && phraseListEl) {
    renderPhraseList(currentWords);
  }
});

function refreshSpeakerAvatars() {
  const spkBox = $("reframeSpeakerBox");
  if (!currentJobId || !spkBox) return;
  const ts = Date.now();
  const spk0 = $("spk0Avatar");
  const spk1 = $("spk1Avatar");
  if (spk0) spk0.src = `/reframe-speaker-avatar/${currentJobId}/SPEAKER_00?t=${ts}`;
  if (spk1) spk1.src = `/reframe-speaker-avatar/${currentJobId}/SPEAKER_01?t=${ts}`;
  spkBox.style.display = "block";
}

async function handleSwapSpeakerVoices() {
  if (!currentJobId) return;
  const btn = $("reframeSwapDiarBtn");
  if (btn) { btn.disabled = true; btn.textContent = "Swapping…"; }
  try {
    const res = await fetch("/reframe-swap-speakers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_id: currentJobId }),
    });
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    if (reframeStatus) reframeStatus.textContent = "✓ Speaker voices swapped";
    refreshSpeakerAvatars();
    refreshReframePreview();
    refreshReframeStatus();
  } catch (e) {
    if (reframeStatus) reframeStatus.textContent = "❌ Swap failed: " + e.message;
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "⇄ Swap Speaker Voices"; }
  }
}

const reframeSwapDiarBtn = $("reframeSwapDiarBtn");
if (reframeSwapDiarBtn) reframeSwapDiarBtn.onclick = handleSwapSpeakerVoices;

function refreshReframePreview() {
  const box = $("reframePreviewBox");
  if (!currentJobId || !box) return;
  const topVal = $("reframeTopSelect") ? $("reframeTopSelect").value : "active";
  const botVal = $("reframeBottomSelect") ? $("reframeBottomSelect").value : "full";
  const ts = Date.now();
  const topImg = $("reframeTopImg");
  const botImg = $("reframeBottomImg");
  if (topImg) topImg.src = `/reframe-preview-crop/${currentJobId}/top?top=${topVal}&bottom=${botVal}&t=${ts}`;
  if (botImg) botImg.src = `/reframe-preview-crop/${currentJobId}/bottom?top=${topVal}&bottom=${botVal}&t=${ts}`;
  
  const labels = {
    active: "🗣️ Active Speaker (Auto Zoom)",
    left:   "👤 Speaker 1 (Left Person)",
    right:  "👤 Speaker 2 (Right Person)",
    full:   "📹 Original Wide Video",
  };
  const topDesc = $("reframeTopDesc");
  const botDesc = $("reframeBottomDesc");
  if (topDesc) topDesc.textContent = labels[topVal] || topVal;
  if (botDesc) botDesc.textContent = labels[botVal] || botVal;
  box.style.display = "block";
}

function handleReframeSwap() {
  const topEl = $("reframeTopSelect");
  const botEl = $("reframeBottomSelect");
  if (topEl && botEl) {
    const tmp = topEl.value;
    topEl.value = botEl.value;
    botEl.value = tmp;
    refreshReframePreview();
  }
}

const reframeSwapBtnCard = $("reframeSwapBtnCard");
if (reframeSwapBtnCard) reframeSwapBtnCard.onclick = handleReframeSwap;

const reframeTopSelect = $("reframeTopSelect");
if (reframeTopSelect) reframeTopSelect.onchange = () => refreshReframePreview();

const reframeBottomSelect = $("reframeBottomSelect");
if (reframeBottomSelect) reframeBottomSelect.onchange = () => refreshReframePreview();

// Refresh reframe panel state whenever a job is switched in / out.
if (typeof window !== "undefined") {
  window.addEventListener("subtitleBurner:jobChanged", refreshReframeStatus);
}

// ---- Utilities ----
function capitalize(s) {
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
}

function _mediaNeedsRedrop(mediaInfo, errMsg) {
  if (!mediaInfo && !errMsg) return false;
  const msg = String(errMsg || "").toLowerCase();
  if (
    msg.includes("incomplete") ||
    msg.includes("truncated") ||
    msg.includes("nearly empty") ||
    msg.includes("unreadable") ||
    msg.includes("could not extract audio") ||
    msg.includes("could not read audio") ||
    msg.includes("source video missing")
  ) {
    return true;
  }
  if (mediaInfo && mediaInfo.has_audio === false) {
    return true;
  }
  if (msg.includes("no audio")) return true;
  return false;
}

function showError(msg, opts) {
  opts = opts || {};
  progress.classList.remove("hidden");
  const readyBox = $("readyActions");
  if (readyBox) readyBox.classList.add("hidden");
  const media = opts.mediaInfo || null;
  let text = msg;
  if (media) {
    const kb = Math.round((media.size || 0) / 1024);
    const bits = [
      kb ? `${kb} KB on server` : null,
      media.has_audio ? "audio:yes" : "audio:no",
      media.has_video ? "video:yes" : "video:no",
      media.video_codec ? `v:${media.video_codec}` : null,
      media.audio_codec ? `a:${media.audio_codec}` : (media.has_audio === false ? "a:none" : null),
      media.is_hevc ? "HEVC" : null,
      media.duration ? `${Number(media.duration).toFixed(1)}s` : null,
    ].filter(Boolean);
    if (bits.length) text += `  [${bits.join(" · ")}]`;
    if (media.is_hevc && !media.has_audio) {
      text += " — HEVC iPhone files often play on Drive (re-encoded) but Windows needs codecs; Re-drop the full original if transfer was cut off.";
    }
  }
  statusText.textContent = text;
  barFill.style.width = "0%";
  const jobId = opts.jobId || currentJobId;
  const showRetry = !!opts.allowRetry && !!jobId;
  const needsRedrop = showRetry && _mediaNeedsRedrop(media, msg);
  if (retryTranscribeBtn) {
    // Prefer re-drop when server file has no audio — Retry will fail the same way.
    retryTranscribeBtn.classList.toggle("hidden", !showRetry || needsRedrop);
    retryTranscribeBtn.disabled = false;
    if (showRetry) retryTranscribeBtn.dataset.jobId = jobId;
  }
  if (redropVideoBtn) {
    redropVideoBtn.classList.toggle("hidden", !showRetry);
    redropVideoBtn.disabled = false;
    if (showRetry) redropVideoBtn.dataset.jobId = jobId;
    if (needsRedrop) {
      redropVideoBtn.classList.remove("btn-secondary");
      redropVideoBtn.classList.add("btn-primary");
      retryTranscribeBtn && retryTranscribeBtn.classList.add("hidden");
    } else {
      redropVideoBtn.classList.add("btn-secondary");
      redropVideoBtn.classList.remove("btn-primary");
    }
  }
  if (retryTranscribeHint) {
    retryTranscribeHint.classList.toggle("hidden", !showRetry);
    if (needsRedrop) {
      retryTranscribeHint.textContent =
        "The file on the server has no readable audio (often a cut-off iPhone .MOV upload). Use Re-drop video and wait until upload reaches 100%.";
    } else {
      retryTranscribeHint.textContent =
        "Retry re-runs Whisper on the file already uploaded. If it fails again with “no audio,” use Re-drop video.";
    }
  }
}

/** Re-run Whisper on a job already on the server (clears the error tag). */
async function startRetranscribe(jobId, opts) {
  opts = opts || {};
  if (!jobId) return false;
  try {
    const res = await fetch("/retranscribe", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: jobId,
        pre_clean: typeof getPreCleanFlag === "function" ? getPreCleanFlag() : false,
      }),
    });
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    currentJobId = jobId;
    localStorage.setItem("subtitleBurner:lastJobId", jobId);
    if (jobsById[jobId]) {
      jobsById[jobId].status = "re-transcribing";
      jobsById[jobId].error = null;
    }
    renderJobsList();
    editor.classList.add("hidden");
    result.classList.add("hidden");
    progress.classList.remove("hidden");
    if (retryTranscribeBtn) retryTranscribeBtn.classList.add("hidden");
    if (redropVideoBtn) redropVideoBtn.classList.add("hidden");
    if (retryTranscribeHint) retryTranscribeHint.classList.add("hidden");
    barFill.style.width = "30%";
    statusText.textContent = opts.label || "Re-transcribing…";
    pollTranscription(jobId);
    return true;
  } catch (e) {
    alert("Re-transcribe failed: " + e.message);
    return false;
  }
}

if (retryTranscribeBtn) {
  retryTranscribeBtn.onclick = async () => {
    const jobId = retryTranscribeBtn.dataset.jobId || currentJobId;
    if (!jobId) return;
    retryTranscribeBtn.disabled = true;
    await startRetranscribe(jobId, { label: "Retrying transcription…" });
    retryTranscribeBtn.disabled = false;
  };
}

/** Replace the broken server file on an error job, then re-run Whisper. */
async function replaceAndTranscribe(jobId, file) {
  if (!jobId || !file) return null;
  const fd = new FormData();
  fd.append("job_id", jobId);
  fd.append("video", file);
  if (getPreCleanFlag()) fd.append("pre_clean", "true");

  progress.classList.remove("hidden");
  if (retryTranscribeBtn) retryTranscribeBtn.classList.add("hidden");
  if (redropVideoBtn) redropVideoBtn.classList.add("hidden");
  if (retryTranscribeHint) retryTranscribeHint.classList.add("hidden");
  _progressPhase = "upload";
  barFill.style.width = "3%";
  statusText.textContent = "Re-uploading " + (file.name || "video") + "…";

  const job = await new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/replace-and-transcribe");
    xhr.upload.onprogress = (e) => {
      if (!e.lengthComputable || _progressPhase !== "upload") return;
      const pct = 3 + Math.round(Math.max(0, Math.min(1, e.loaded / e.total)) * 37);
      barFill.style.width = pct + "%";
      statusText.textContent = e.loaded / e.total >= 1
        ? "Upload complete — starting transcription…"
        : `Re-uploading… ${Math.round((e.loaded / e.total) * 100)}%`;
    };
    xhr.onload = () => {
      let data = null;
      try { data = JSON.parse(xhr.responseText); }
      catch (err) { reject(new Error(`Server returned ${xhr.status}`)); return; }
      if (xhr.status >= 400 || (data && data.error)) {
        reject(new Error((data && data.error) || `Replace failed (${xhr.status})`));
      } else resolve(data);
    };
    xhr.onerror = () => reject(new Error("Network error during re-upload."));
    xhr.send(fd);
  });

  currentJobId = jobId;
  localStorage.setItem("subtitleBurner:lastJobId", jobId);
  if (jobsById[jobId]) {
    jobsById[jobId].status = "re-transcribing";
    jobsById[jobId].error = null;
    jobsById[jobId].filename = file.name;
  }
  renderJobsList();
  _progressPhase = "transcribe";
  barFill.style.width = "42%";
  statusText.textContent = "Starting transcription…";
  pollTranscription(jobId);
  return jobId;
}

if (redropVideoBtn) {
  redropVideoBtn.onclick = () => {
    const jobId = redropVideoBtn.dataset.jobId || currentJobId;
    if (!jobId) return;
    pickFileAndReplace(jobId);
  };
}

/** Open a file picker and replace the source on *jobId*, then re-transcribe. */
function pickFileAndReplace(jobId) {
  if (!jobId) return;
  const input = document.createElement("input");
  input.type = "file";
  input.accept = ACCEPTED_VIDEO_EXT.map((e) => "." + e).join(",");
  input.onchange = async () => {
    const file = input.files && input.files[0];
    if (!file) return;
    if (redropVideoBtn) redropVideoBtn.disabled = true;
    _ingestBusy += 1;
    if (typeof setActiveTab === "function") setActiveTab("ingest");
    try {
      await replaceAndTranscribe(jobId, file);
    } catch (e) {
      showError("Re-drop failed: " + e.message, {
        allowRetry: true,
        jobId: jobId,
      });
    } finally {
      if (redropVideoBtn) redropVideoBtn.disabled = false;
      _ingestBusy = Math.max(0, _ingestBusy - 1);
      renderJobsList();
    }
  };
  input.click();
}

// =====================================================================
// Multi-video sidebar
// =====================================================================
//
// State:
//   localStorage["subtitleBurner:jobIds"]      JSON array, newest first
//   localStorage["subtitleBurner:lastJobId"]   single id (kept for backward-compat)
//
// In-memory:
//   jobsById      { jobId -> last /jobs summary record } for sidebar rendering

const jobsPanel = $("jobsPanel");
const jobsListEl = $("jobsList");
const jobsCountEl = $("jobsCount");
let jobsById = {};

// Caption look helpers for Timeline + Instant Export (Phase 3 plumbing).
window.normalizeCaptionStyle = normalizeCaptionStyle;
window.styleHasCaptionFields = styleHasCaptionFields;
window.captionLookStyle = captionLookStyle;
window.applyStyle = applyStyle;
window.updateFontPreview = updateFontPreview;
window.flushCaptionLookToJob = flushCaptionLookToJob;
window.getStyle = getStyle;
window.getAudio = getAudio;
Object.defineProperty(window, "currentJobId", {
  get() { return currentJobId; },
  configurable: true,
});
Object.defineProperty(window, "jobsById", {
  get() { return jobsById; },
  configurable: true,
});

function _loadJobIds() {
  try {
    const raw = localStorage.getItem("subtitleBurner:jobIds");
    if (raw) {
      const arr = JSON.parse(raw);
      if (Array.isArray(arr)) return arr.filter(x => typeof x === "string");
    }
  } catch (e) {}
  // Fall back to legacy single-id key
  const legacy = localStorage.getItem("subtitleBurner:lastJobId");
  return legacy ? [legacy] : [];
}

function _saveJobIds(ids) {
  localStorage.setItem("subtitleBurner:jobIds", JSON.stringify(ids));
}

function addJobToList(jobId) {
  if (!jobId) return;
  const ids = _loadJobIds();
  if (!ids.includes(jobId)) {
    ids.unshift(jobId);
    _saveJobIds(ids);
  }
}

function removeJobFromList(jobId) {
  const ids = _loadJobIds().filter(x => x !== jobId);
  _saveJobIds(ids);
  delete jobsById[jobId];
  if (currentJobId === jobId) {
    currentJobId = null;
    localStorage.removeItem("subtitleBurner:lastJobId");
    editor.classList.add("hidden");
    result.classList.add("hidden");
  }
  renderJobsList();
}
window.removeJobFromList = removeJobFromList;
window.addJobToList = addJobToList;

function _statusBadgeClass(status) {
  if (!status) return "";
  if (status === "done") return "done";
  if (status === "error") return "error";
  if (status.includes("rendering") || status.includes("burn") || status.includes("remuxing")) return "rendering";
  if (status === "transcribing" || status === "queued") return status;
  return "transcribing";
}

function renderJobsList() {
  const ids = _loadJobIds();
  // Toggle empty-state vs app-shell here — single source of truth.
  // Keep the shell visible while an upload is in flight even before the
  // job id lands in localStorage (otherwise the 4s /jobs poll bounces the
  // user back to "Choose a video to start").
  //
  // Recap mode counts as "has work" even with zero transcription jobs. A
  // recap is built from imported photos/clips that never become jobs, so
  // keying the shell purely off job ids bounced the user out of the recap
  // tool every poll — the feature was unreachable without first
  // transcribing an unrelated video.
  const showShell = ids.length > 0 || _ingestBusy > 0 || _recapModeActive();
  const emptyEl = document.getElementById("emptyState");
  const shellEl = document.getElementById("appShell");
  const headerEl = document.getElementById("appHeader");
  if (emptyEl) emptyEl.classList.toggle("hidden", showShell);
  if (shellEl) shellEl.classList.toggle("hidden", !showShell);
  // Hide sticky Studio header on welcome screen so it can't cover the CTA.
  if (headerEl) headerEl.classList.toggle("hidden", !showShell);
  if (!ids.length) {
    if (jobsPanel) jobsPanel.classList.add("hidden");
    return;
  }
  if (jobsPanel) jobsPanel.classList.remove("hidden");
  if (jobsCountEl) jobsCountEl.textContent = ids.length === 1 ? "1 video" : `${ids.length} videos`;
  if (!jobsListEl) return;
  jobsListEl.innerHTML = "";
  ids.forEach(jobId => {
    const meta = jobsById[jobId] || {};
    const div = document.createElement("div");
    div.className = "job-item" + (jobId === currentJobId ? " active" : "");
    div.dataset.jobId = jobId;

    const name = document.createElement("div");
    name.className = "job-name";
    name.textContent = meta.filename || jobId.slice(0, 8) + "…";
    div.appendChild(name);

    const status = document.createElement("span");
    status.className = "job-status " + _statusBadgeClass(meta.status);
    let label = meta.status || "loading";
    if (label === "awaiting_edit") label = "ready";
    status.textContent = label;
    div.appendChild(status);

    const rename = document.createElement("button");
    rename.className = "job-rename";
    rename.textContent = "✎";
    rename.title = "Rename";
    rename.onclick = async (e) => {
      e.stopPropagation();
      const current = meta.filename || "";
      const next = prompt("Rename this video:", current);
      if (next === null) return;
      const trimmed = next.trim();
      if (!trimmed || trimmed === current) return;
      try {
        const res = await fetch("/rename-job", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ job_id: jobId, filename: trimmed }),
        });
        const j = await res.json();
        if (j.error) throw new Error(j.error);
        if (jobsById[jobId]) jobsById[jobId].filename = trimmed;
        renderJobsList();
      } catch (err) {
        alert("Rename failed: " + err.message);
      }
    };
    div.appendChild(rename);

    if (meta.video_available) {
      const toTl = document.createElement("button");
      toTl.className = "job-rename job-to-timeline";
      toTl.textContent = "Open in Timeline";
      toTl.title = "Open in Timeline with this clip";
      toTl.onclick = (e) => {
        e.stopPropagation();
        // timeline.js loads after app.js, so guard at click time, not render.
        if (typeof window.openTimelineEditor === "function") window.openTimelineEditor(jobId);
        else alert("Editor is still loading — try again in a second.");
      };
      div.appendChild(toTl);
    }

    if (meta.has_words || meta.status === "awaiting_edit" || meta.status === "done") {
      const editWords = document.createElement("button");
      editWords.className = "job-rename job-edit-words";
      editWords.textContent = "Edit in Timeline";
      editWords.title = "Open Timeline transcript — phrases, fillers, speakers";
      editWords.onclick = (e) => {
        e.stopPropagation();
        if (typeof window.openTimelineEditor === "function") window.openTimelineEditor(jobId);
        else switchToJob(jobId, { force: true, tab: "editor" });
      };
      div.appendChild(editWords);
    }

    if (meta.status === "error") {
      const errTitle = meta.error || "Transcription failed";
      const needsDrop = _mediaNeedsRedrop(null, errTitle) || !meta.video_available;
      if (meta.video_available && !needsDrop) {
        const retry = document.createElement("button");
        retry.className = "job-rename job-retry";
        retry.textContent = "↻ Retry";
        retry.title = errTitle + " — re-run Whisper without re-uploading";
        retry.onclick = async (e) => {
          e.stopPropagation();
          retry.disabled = true;
          await startRetranscribe(jobId, { label: "Retrying transcription…" });
        };
        div.appendChild(retry);
      }
      const redrop = document.createElement("button");
      redrop.className = "job-rename job-redrop";
      redrop.textContent = "↑ Re-drop";
      redrop.title = needsDrop
        ? errTitle + " — replace the server file with a full re-upload"
        : "Replace this upload and re-transcribe";
      redrop.onclick = (e) => {
        e.stopPropagation();
        pickFileAndReplace(jobId);
      };
      div.appendChild(redrop);
    }

    const del = document.createElement("button");
    del.className = "job-delete";
    del.textContent = "✕";
    del.title = "Remove from list";
    del.onclick = (e) => {
      e.stopPropagation();
      if (confirm(`Remove "${meta.filename || jobId.slice(0, 8)}" from your list?`)) {
        removeJobFromList(jobId);
      }
    };
    div.appendChild(del);

    div.onclick = () => switchToJob(jobId);
    jobsListEl.appendChild(div);
  });
}

async function switchToJob(jobId, opts) {
  opts = opts || {};
  // Allow re-opening the same job (e.g. Compilation "Open job") so the UI
  // still navigates to Transcript even when currentJobId already matches.
  if (currentJobId === jobId && !opts.force) {
    if (opts.tab) setActiveTab(opts.tab);
    return;
  }
  if (saveDraftNow && currentJobId && currentJobId !== jobId) await saveDraftNow();
  try {
    const res = await fetch("/status/" + jobId);
    if (res.status === 404) {
      removeJobFromList(jobId);
      return;
    }
    if (!res.ok) return;
    const s = await res.json();
    currentJobId = jobId;
    localStorage.setItem("subtitleBurner:lastJobId", jobId);
    refreshPreviewCanvas(jobId);
    window.dispatchEvent(new CustomEvent("subtitleBurner:jobChanged"));
    if (s.words && s.words.length) {
      currentWords = _sanitizeWords(s.words);
      const landOn = opts.tab === "transcript" || opts.tab === "branding" || opts.tab === "highlights" || opts.tab === "editor"
        ? opts.tab
        : "ingest";
      // showEditor only understands ingest vs transcript for landing; other tabs set after.
      showEditor(currentWords, Object.assign({}, s, {
        _landOn: (landOn === "transcript") ? "transcript" : "ingest",
      }));
      if (s.output && s.status === "done") {
        result.classList.remove("hidden");
        player.src = "/preview/" + s.output;
        dl.href = "/download/" + s.output;
      } else {
        result.classList.add("hidden");
      }
      if (landOn !== "ingest" && landOn !== "transcript") {
        setActiveTab(landOn);
      }
    } else if (s.status === "error") {
      editor.classList.add("hidden");
      result.classList.add("hidden");
      if (typeof setActiveTab === "function") setActiveTab(opts.tab || "ingest");
      showError(
        "Transcription error: " + (s.error || "unknown"),
        {
          // Always allow recovery UI — Re-drop works even if the prior file is gone.
          allowRetry: true,
          jobId: jobId,
          mediaInfo: s.media_info || null,
        }
      );
    } else {
      // Still transcribing — show the progress UI for this job
      editor.classList.add("hidden");
      result.classList.add("hidden");
      progress.classList.remove("hidden");
      if (retryTranscribeBtn) retryTranscribeBtn.classList.add("hidden");
      if (redropVideoBtn) redropVideoBtn.classList.add("hidden");
      if (retryTranscribeHint) retryTranscribeHint.classList.add("hidden");
      barFill.style.width = (s.progress || 10) + "%";
      statusText.textContent = capitalize(s.status || "loading") + "…";
      pollTranscription(jobId);
      setActiveTab(opts.tab || "ingest");
    }
    renderJobsList();
    if (typeof updateReadyActions === "function") updateReadyActions();
  } catch (e) {
    console.error("switchToJob failed", e);
  }
}

async function refreshJobsList() {
  try {
    const res = await fetch("/jobs");
    if (!res.ok) return;
    const data = await res.json();
    const validIds = new Set();
    (data.jobs || []).forEach(j => {
      jobsById[j.job_id] = j;
      validIds.add(j.job_id);
    });
    // Drop any localStorage IDs the server no longer knows about.
    const ids = _loadJobIds();
    const filtered = ids.filter(id => validIds.has(id));
    if (filtered.length !== ids.length) {
      _saveJobIds(filtered);
      if (currentJobId && !validIds.has(currentJobId)) {
        currentJobId = null;
        localStorage.removeItem("subtitleBurner:lastJobId");
      }
    }
    renderJobsList();
  } catch (e) {
    console.error("refreshJobsList failed", e);
  }
}

async function initJobs() {
  await refreshJobsList();
  // Auto-restore the most recently active job. Error jobs open Ingest with
  // Retry / Re-drop — skipping them left users staring at a red badge only.
  const lastId = localStorage.getItem("subtitleBurner:lastJobId");
  if (lastId && jobsById[lastId]) {
    const meta = jobsById[lastId];
    if (meta.status === "error") {
      await switchToJob(lastId, { force: true, tab: "ingest" });
    } else if (meta.status === "done" || meta.video_available !== false) {
      await switchToJob(lastId);
    }
  }
  // Poll for status updates of in-progress jobs every 4 seconds.
  setInterval(refreshJobsList, 4000);
}

initJobs();

// =====================================================================
// AI Highlights — Gemini-driven clip suggestions
// =====================================================================

const hlFindBtn = $("hlFindBtn");
const hlResults = $("hlResults");
const hlStatus = $("hlStatus");
const hlFormatEl = $("hlFormat");
const hlDurationEl = $("hlDuration");
const hlCountEl = $("hlCount");

function _fmtTime(t) {
  // mm:ss (no decimals) — used for status displays and queue rows
  const tt = Math.max(0, Math.floor(t || 0));
  const mm = Math.floor(tt / 60).toString().padStart(2, "0");
  const ss = (tt % 60).toString().padStart(2, "0");
  return `${mm}:${ss}`;
}

function _fmtTimeFine(t) {
  // m:ss.s — used for editable time inputs where 0.1s precision matters
  const sign = (t || 0) < 0 ? "-" : "";
  let v = Math.abs(t || 0);
  const m = Math.floor(v / 60);
  const s = v - m * 60;
  return `${sign}${m}:${s.toFixed(1).padStart(4, "0")}`;
}

function _parseTime(str) {
  // Accept either "m:ss.s" / "m:ss" or plain seconds. Return null if invalid.
  if (str === null || str === undefined) return null;
  const s = String(str).trim();
  if (!s) return null;
  if (s.includes(":")) {
    const parts = s.split(":");
    if (parts.length !== 2) return null;
    const m = parseFloat(parts[0]);
    const sec = parseFloat(parts[1]);
    if (isNaN(m) || isNaN(sec) || sec < 0) return null;
    return m * 60 + sec;
  }
  const v = parseFloat(s);
  return isNaN(v) || v < 0 ? null : v;
}

// Tint palette for clips that overlap each other (≥90% by shorter clip).
// Singleton clips (group_id null) keep the default card background.
const HL_GROUP_TINTS = [
  "rgba(108, 92, 255, 0.16)",   // purple
  "rgba(255, 149, 85, 0.16)",   // orange
  "rgba(124, 217, 138, 0.14)",  // green
  "rgba(255, 215, 102, 0.14)",  // gold
  "rgba(102, 204, 220, 0.14)",  // cyan
  "rgba(255, 130, 180, 0.14)",  // pink
];

function renderHighlights(clips, format) {
  hlResults.innerHTML = "";
  if (!clips.length) {
    hlStatus.textContent = "No suggestions returned. Try a different format or longer transcript.";
    return;
  }
  // Count groups that have ≥2 members for a friendlier summary.
  const groupSet = new Set(clips.filter(c => c.group_id !== null && c.group_id !== undefined).map(c => c.group_id));
  const overlapNote = groupSet.size > 0
    ? ` · ${groupSet.size} overlap group${groupSet.size === 1 ? "" : "s"}`
    : "";
  hlStatus.textContent = `${clips.length} suggestion${clips.length === 1 ? "" : "s"} (${format})${overlapNote} · earliest first`;

  clips.forEach((c, idx) => {
    const card = document.createElement("div");
    card.className = "hl-card";
    if (c.group_id !== null && c.group_id !== undefined) {
      card.style.background = HL_GROUP_TINTS[c.group_id % HL_GROUP_TINTS.length];
      card.dataset.groupId = c.group_id;
    }

    // ---- Mutable per-card state so the user can nudge boundaries ----
    let editedStart = c.start_time;
    let editedEnd = c.end_time;
    let editedTitle = c.title || "Untitled clip";
    let editedQuote = c.hook_quote || "";
    let previewStopHandler = null;

    const title = document.createElement("div");
    title.className = "hl-title";
    // Index prefix sits outside the editable element so renumbering on
    // re-renders doesn't get baked into the user's edit.
    const indexLabel = document.createElement("span");
    indexLabel.textContent = `${idx + 1}. `;
    indexLabel.style.opacity = "0.7";
    title.appendChild(indexLabel);
    const titleText = document.createElement("strong");
    titleText.textContent = editedTitle;
    titleText.contentEditable = "true";
    titleText.spellcheck = false;
    titleText.title = "Click to rename";
    titleText.style.cursor = "text";
    titleText.style.outline = "none";
    titleText.style.borderBottom = "1px dashed rgba(255,255,255,0.18)";
    titleText.addEventListener("input", () => {
      editedTitle = titleText.textContent.trim() || "Untitled clip";
    });
    titleText.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); titleText.blur(); }
    });
    title.appendChild(titleText);
    if (Array.isArray(c.who) && c.who.length) {
      const who = document.createElement("span");
      who.className = "hl-who";
      who.textContent = c.who.join(" & ");
      title.appendChild(who);
    }
    const dur = document.createElement("span");
    dur.className = "hl-time";
    const updateDurLabel = () =>
      dur.textContent = `${(editedEnd - editedStart).toFixed(1)}s`;
    updateDurLabel();
    title.appendChild(dur);
    if (c.group_id !== null && c.group_id !== undefined) {
      const badge = document.createElement("span");
      badge.className = "hl-overlap-badge";
      badge.style.background = HL_GROUP_TINTS[c.group_id % HL_GROUP_TINTS.length];
      badge.textContent = `Overlap #${c.group_id + 1}`;
      badge.title = "This clip shares ≥90% of its content with another clip flagged with the same color/number.";
      title.appendChild(badge);
    }
    card.appendChild(title);

    // ---- Viral Score Badge + Category Tag (from enhanced Gemini response) ----
    if (c.viral_score || c.category || c.suggested_headline) {
      const metaRow = document.createElement("div");
      metaRow.style.cssText = "display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:6px 0 2px";
      if (c.viral_score != null) {
        const scoreBadge = document.createElement("span");
        const score = parseInt(c.viral_score, 10);
        const scoreColor = score >= 80 ? "#ff4444" : score >= 60 ? "#ff9500" : score >= 40 ? "#ffd60a" : "#8892b0";
        scoreBadge.style.cssText = `display:inline-flex;align-items:center;gap:4px;font-size:.76rem;font-weight:700;color:${scoreColor};background:${scoreColor}18;padding:2px 8px;border-radius:12px;border:1px solid ${scoreColor}44`;
        scoreBadge.textContent = `🔥 ${score}`;
        scoreBadge.title = "Viral potential score (0-100)";
        metaRow.appendChild(scoreBadge);
      }
      if (c.category) {
        const catBadge = document.createElement("span");
        const catIcons = { founder_story: "📖", product_spotlight: "🎯", business_advice: "💡", festival_vibe: "🎪" };
        const catLabels = { founder_story: "Founder Story", product_spotlight: "Product Spotlight", business_advice: "Business Advice", festival_vibe: "Festival Vibe" };
        catBadge.style.cssText = "display:inline-flex;align-items:center;gap:4px;font-size:.76rem;color:#a0b0c8;background:#1e2535;padding:2px 8px;border-radius:12px;border:1px solid #2d3a50";
        catBadge.textContent = `${catIcons[c.category] || "🏷"} ${catLabels[c.category] || c.category}`;
        metaRow.appendChild(catBadge);
      }
      if (c.suggested_headline) {
        const headlineBadge = document.createElement("span");
        headlineBadge.style.cssText = "font-size:.76rem;color:#8892b0;font-style:italic";
        headlineBadge.textContent = `💬 "${c.suggested_headline}"`;
        headlineBadge.title = "AI-suggested headline for this clip";
        metaRow.appendChild(headlineBadge);
      }
      card.appendChild(metaRow);
    }

    // Hook quote — editable too. Always render the row so the user can add
    // a quote even when Gemini didn't supply one.
    const quote = document.createElement("div");
    quote.className = "hl-quote";
    quote.contentEditable = "true";
    quote.spellcheck = false;
    quote.title = "Click to edit the hook quote";
    quote.style.cursor = "text";
    quote.style.outline = "none";
    quote.dataset.placeholder = "(no hook quote — click to add)";
    quote.textContent = editedQuote ? `"${editedQuote}"` : "";
    quote.addEventListener("focus", () => {
      // Strip surrounding quotes while editing so the user only types the
      // content, not the punctuation. Re-applied on blur.
      const t = quote.textContent.trim();
      if (t.startsWith("\"") && t.endsWith("\"")) {
        quote.textContent = t.slice(1, -1);
      }
    });
    quote.addEventListener("input", () => {
      editedQuote = quote.textContent.trim();
    });
    quote.addEventListener("blur", () => {
      const t = quote.textContent.trim();
      editedQuote = t;
      quote.textContent = t ? `"${t}"` : "";
    });
    quote.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); quote.blur(); }
    });
    card.appendChild(quote);

    if (c.reason) {
      const reason = document.createElement("div");
      reason.className = "hl-reason";
      reason.textContent = c.reason;
      card.appendChild(reason);
    }

    // ---- Editable start/end time inputs ----
    const timeRow = document.createElement("div");
    timeRow.className = "hl-time-edit";

    // Text inputs that accept either "m:ss.s" or plain seconds. Internal
    // state stays in seconds so downstream code (FFmpeg, /clip-from-job)
    // doesn't change.
    const mkInput = (val, onChange) => {
      const i = document.createElement("input");
      i.type = "text";
      i.value = _fmtTimeFine(val);
      i.style.fontFamily = "ui-monospace, monospace";
      i.oninput = () => {
        const v = _parseTime(i.value);
        if (v !== null) onChange(v);
      };
      return i;
    };

    const startLabel = document.createElement("label");
    startLabel.textContent = "Start ";
    const startInput = mkInput(editedStart, v => {
      editedStart = v;
      updateDurLabel();
    });
    startLabel.appendChild(startInput);
    timeRow.appendChild(startLabel);

    const endLabel = document.createElement("label");
    endLabel.textContent = "End ";
    const endInput = mkInput(editedEnd, v => {
      editedEnd = v;
      updateDurLabel();
    });
    endLabel.appendChild(endInput);
    timeRow.appendChild(endLabel);

    card.appendChild(timeRow);

    // ---- Action buttons (Phase 2 verb set, fixed order) ----
    // Preview → Open in Timeline → AI Edit… → Export clip → Add to compilation
    const actions = document.createElement("div");
    actions.className = "hl-actions";

    const previewBtn = document.createElement("button");
    previewBtn.textContent = "Preview";
    previewBtn.title = "Play and nudge this range";
    previewBtn.onclick = () => {
      openPreviewEditor({
        title: editedTitle,
        hookQuote: editedQuote,
        start: editedStart,
        end: editedEnd,
        onUpdate: (newStart, newEnd) => {
          editedStart = newStart;
          editedEnd = newEnd;
          startInput.value = _fmtTimeFine(newStart);
          endInput.value = _fmtTimeFine(newEnd);
          updateDurLabel();
        },
      });
    };
    actions.appendChild(previewBtn);

    const openTlBtn = document.createElement("button");
    openTlBtn.className = "primary hl-open-timeline";
    openTlBtn.textContent = "Open in Timeline";
    openTlBtn.title = "Put this range on the Timeline (Main track)";
    openTlBtn.onclick = () => {
      if (editedEnd <= editedStart) {
        alert("End time must be greater than start time.");
        return;
      }
      if (typeof window.openTimelineEditor === "function") {
        window.openTimelineEditor(currentJobId, {
          in: editedStart,
          out: editedEnd,
          newProject: true,
          replace: true,
        });
      } else {
        alert("Timeline is not available yet — try again in a second.");
      }
    };
    actions.appendChild(openTlBtn);

    const aiEditBtn = document.createElement("button");
    aiEditBtn.className = "hl-ai-edit";
    aiEditBtn.textContent = "AI Edit…";
    aiEditBtn.title = "Advanced: style + intensity → seeded Timeline project";
    aiEditBtn.onclick = () => {
      if (editedEnd <= editedStart) {
        alert("End time must be greater than start time.");
        return;
      }
    openAiEditPlan({
      source_job_id: currentJobId,
      start_time: editedStart,
      end_time: editedEnd,
      label: editedTitle || "highlight",
      find_story: true,
    });
    };
    actions.appendChild(aiEditBtn);

    const exportBtn = document.createElement("button");
    exportBtn.textContent = "Export clip";
    exportBtn.title = "Trim this range into a standalone video job";
    exportBtn.onclick = async () => {
      if (editedEnd <= editedStart) {
        alert("End time must be greater than start time.");
        return;
      }
      exportBtn.disabled = true;
      exportBtn.textContent = "Exporting…";
      try {
        const style = await flushCaptionLookToJob();
        const res = await fetch("/clip-from-job", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            source_job_id: currentJobId,
            start_time: editedStart,
            end_time: editedEnd,
            label: editedTitle || "highlight",
            style,
          }),
        });
        const j = await res.json();
        if (j.error) throw new Error(j.error);
        addJobToList(j.job_id);
        await refreshJobsList();
        await switchToJob(j.job_id, { force: true, tab: "ingest" });
      } catch (e) {
        alert("Could not export clip: " + e.message);
        exportBtn.disabled = false;
        exportBtn.textContent = "Export clip";
      }
    };
    actions.appendChild(exportBtn);

    const addBtn = document.createElement("button");
    addBtn.textContent = "Add to compilation";
    addBtn.title = "Queue this clip for the Compilation tab";
    addBtn.onclick = () => {
      if (editedEnd <= editedStart) {
        alert("End time must be greater than start time.");
        return;
      }
      addToCompileQueue({
        source_job_id: currentJobId,
        source_filename: (jobsById[currentJobId] && jobsById[currentJobId].filename) || "",
        start_time: editedStart,
        end_time: editedEnd,
        hook_quote: editedQuote,
        title: editedTitle,
      });
      addBtn.textContent = "✓ Added";
      addBtn.disabled = true;
      setTimeout(() => {
        addBtn.disabled = false;
        addBtn.textContent = "Add to compilation";
      }, 1500);
    };
    actions.appendChild(addBtn);

    card.appendChild(actions);
    hlResults.appendChild(card);
  });
}

// Ranges already shown to the user — fed back as avoid_ranges so "More
// options" returns a different batch instead of the same top picks.
let _hlAvoidRanges = [];
const hlMoreBtn = $("hlMoreBtn");

// What the setup window was told makes a good clip, and the exact numbers
// asked for there. Used by the next search and by "More options" after it.
let _hlPurpose = "";
let _hlAsked = null;

async function _runFindHighlights({ avoid }) {
  if (!requireReadyTranscript("AI Shorts")) return;
  const asked = _hlAsked && _hlAsked.job_id === currentJobId ? _hlAsked : null;
  const durations = asked ? [asked.clip_sec]
    : Array.from(document.querySelectorAll(".hl-dur:checked")).map(el => parseInt(el.value, 10));
  if (!durations.length) {
    alert("Pick at least one target length.");
    return;
  }
  hlFindBtn.disabled = true;
  if (hlMoreBtn) hlMoreBtn.disabled = true;
  hlStatus.textContent = avoid && avoid.length ? "Looking for different moments…" : "Asking Gemini…";
  hlResults.innerHTML = "";
  try {
    const res = await fetch("/suggest-clips", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: currentJobId,
        format: hlFormatEl.value,
        target_durations: durations,
        num_clips: asked ? asked.count : parseInt(hlCountEl.value, 10),
        avoid_ranges: avoid || [],
        purpose: asked ? _hlPurpose : "",
      }),
    });
    const raw = await res.text();
    let data = null;
    try {
      data = JSON.parse(raw);
    } catch {
      throw new Error(
        res.status === 404
          ? "Shorts API not found — restart the app after pulling the latest branch."
          : res.status >= 500
            ? "Server error while finding highlights (often missing GEMINI_API_KEY or Gemini timeout). Check Replit secrets."
            : `Shorts response was not JSON (HTTP ${res.status}).`
      );
    }
    if (!res.ok || data.error) throw new Error(data.error || `HTTP ${res.status}`);
    const clips = data.clips || [];
    renderHighlights(clips, data.format || hlFormatEl.value);
    if (clips.length) {
      // Say what the choice was based on, so a set of clips cut on
      // questions is not mistaken for one the AI picked.
      const notes = [];
      if (data.source === "rules") {
        notes.push("picked from the questions and pauses in the transcript, because the AI model could not be asked");
      } else if (data.format_from === "analysis") {
        notes.push("clipped as " + String(data.format).replace("_", " ") + ", from the first look at the video");
      }
      if (notes.length) hlStatus.textContent += " \u00b7 " + notes.join(" \u00b7 ");
    }
    // Accumulate every range we've shown so the next "More options" excludes them all.
    for (const c of clips) {
      _hlAvoidRanges.push([c.start_time, c.end_time]);
    }
    if (hlMoreBtn) hlMoreBtn.style.display = clips.length ? "" : "none";
    if (clips.length === 0 && avoid && avoid.length) {
      hlStatus.textContent = "No more distinct moments — Gemini ran out of fresh material.";
    }
  } catch (e) {
    hlStatus.textContent = "Error: " + e.message;
  } finally {
    hlFindBtn.disabled = false;
    if (hlMoreBtn) hlMoreBtn.disabled = false;
  }
}

if (hlFindBtn) {
  hlFindBtn.onclick = () => {
    _hlAvoidRanges = [];
    _runFindHighlights({ avoid: [] });
  };
}
if (hlMoreBtn) {
  hlMoreBtn.onclick = () => _runFindHighlights({ avoid: _hlAvoidRanges.slice() });
}

function _fmtMidformClock(sec) {
  const s = Math.max(0, Number(sec) || 0);
  const m = Math.floor(s / 60);
  const r = Math.round(s - m * 60);
  return m + ":" + String(r).padStart(2, "0");
}

async function _openMidformVersion(version, baseGoal) {
  const segs = (version && version.segments) || [];
  if (!segs.length) {
    alert("That version has no segments.");
    return;
  }
  const goal = Number(version.goal_duration) || baseGoal || 90;
  const packed = Number(version.packed_duration) || 0;
  try {
    saveCompileQueue(segs.map((s) => ({
      source_job_id: s.source_job_id || currentJobId,
      start_time: s.start_time,
      end_time: s.end_time,
      title: s.title || "",
      hook_quote: s.hook_quote || "",
      source_filename: (jobsById[currentJobId] && jobsById[currentJobId].filename) || "",
      role: s.role || "",
    })));
    if (typeof renderCompileQueue === "function") renderCompileQueue();
    if (compileLabelEl) {
      compileLabelEl.value = (version.title || version.label || "Mid-form") + " (~" + Math.round(goal) + "s)";
    }
  } catch (e) {
    console.warn("[midform] queue seed failed", e);
  }
  if (typeof window.openTimelineEditor !== "function") {
    alert(
      `${version.label || "Version"} ready (${_fmtMidformClock(packed)}). Timeline still loading — use Compilation → Send to timeline.`
    );
    return;
  }
  await window.openTimelineEditor(null, {
    clips: segs.map((s) => ({
      source_job_id: s.source_job_id || currentJobId,
      start_time: s.start_time,
      end_time: s.end_time,
    })),
    replace: true,
    newProject: true,
    label: (version.title || version.label || "Mid-form") + ` (${_fmtMidformClock(packed)})`,
    canvas: "16x9",
    longForm: true,
  });
}

function _renderMidformVersions(payload) {
  const host = $("hlMidformVersions");
  if (!host) return;
  const versions = (payload && payload.versions) || [];
  host.innerHTML = "";
  if (!versions.length) {
    host.style.display = "none";
    host.classList.add("hidden");
    return;
  }
  host.classList.remove("hidden");
  host.style.display = "flex";

  const head = document.createElement("div");
  head.style.cssText = "display:flex;justify-content:space-between;gap:8px;align-items:baseline;flex-wrap:wrap";
  head.innerHTML =
    `<strong style="color:#c8c0ff">A/B mid-form versions</strong>` +
    `<span class="muted" style="font-size:.78rem">Same story · different hook / pacing · pick one to open in Timeline</span>`;
  host.appendChild(head);
  if (payload.throughline) {
    const tl = document.createElement("p");
    tl.className = "muted";
    tl.style.cssText = "margin:0;font-size:.8rem";
    tl.textContent = payload.throughline;
    host.appendChild(tl);
  }

  versions.forEach((v) => {
    const card = document.createElement("div");
    card.style.cssText = "padding:12px 14px;background:#181c28;border:1px solid #3b4252;border-radius:10px;display:flex;gap:12px;align-items:center;flex-wrap:wrap";
    const meta = document.createElement("div");
    meta.style.cssText = "flex:1;min-width:180px";
    const packed = Number(v.packed_duration) || 0;
    const goal = Number(v.goal_duration) || 0;
    const delta = Number(v.delta_sec) || (packed - goal);
    meta.innerHTML =
      `<div style="font-weight:700;color:#fff">${String(v.label || v.id || "Version").replace(/</g, "&lt;")}` +
      ` <span class="pill" style="font-size:.72rem;margin-left:6px">${_fmtMidformClock(packed)}</span></div>` +
      `<div class="muted" style="font-size:.78rem;margin-top:2px">goal ${_fmtMidformClock(goal)} · ${(delta >= 0 ? "+" : "") + Math.round(delta)}s · ${v.segment_count || (v.segments || []).length} beats</div>` +
      (v.blurb ? `<div class="muted" style="font-size:.74rem;margin-top:4px">${String(v.blurb).replace(/</g, "&lt;")}</div>` : "") +
      (v.title ? `<div style="font-size:.8rem;margin-top:4px;color:#c8c0ff">${String(v.title).replace(/</g, "&lt;")}</div>` : "");
    card.appendChild(meta);
    const openBtn = document.createElement("button");
    openBtn.type = "button";
    openBtn.className = "btn btn-primary";
    openBtn.style.cssText = "background:linear-gradient(135deg,#9785ff,#6c5cff);color:#fff";
    openBtn.textContent = "Open in Timeline";
    openBtn.onclick = () => _openMidformVersion(v, payload.base_goal);
    card.appendChild(openBtn);
    host.appendChild(card);
  });
}

async function runMakeMidformVersions() {
  if (!requireReadyTranscript("Mid-form A/B versions")) return;
  const goalEl = $("hlMidformGoal");
  const goal = goalEl ? parseInt(goalEl.value, 10) : 90;
  const btn = $("hlMidformVersionsBtn");
  const singleBtn = $("hlMidformBtn");
  if (btn) btn.disabled = true;
  if (singleBtn) singleBtn.disabled = true;
  if (hlFindBtn) hlFindBtn.disabled = true;
  if (hlStatus) {
    hlStatus.textContent = `Building Punchy / Story / Deep versions (base ~${goal}s)…`;
  }
  try {
    const res = await fetch("/midform-versions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: currentJobId,
        target_duration: goal,
        format: (hlFormatEl && hlFormatEl.value) || "interview",
        refresh_shorts: !(hlResults && hlResults.querySelectorAll(".hl-card").length >= 3),
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.error) {
      throw new Error((data && data.error) || `HTTP ${res.status}`);
    }
    const versions = data.versions || [];
    if (versions.length < 2) {
      throw new Error("Need at least 2 distinct versions — try Find highlights first, then retry.");
    }
    window._midformVersions = data;
    _renderMidformVersions(data);
    if (hlStatus) {
      const bits = versions.map((v) =>
        `${v.label || v.id} ${_fmtMidformClock(v.packed_duration)}`
      );
      hlStatus.innerHTML =
        `<strong>${versions.length} versions</strong> · ${bits.join(" · ")}` +
        (data.throughline ? `<br><span class="muted">${String(data.throughline).replace(/</g, "&lt;")}</span>` : "") +
        (data.gemini_warning ? `<br><span class="muted">${String(data.gemini_warning).replace(/</g, "&lt;")}</span>` : "");
    }
  } catch (e) {
    if (hlStatus) hlStatus.textContent = "A/B mid-form failed: " + e.message;
  } finally {
    if (btn && !$("hlGeminiDisabled")) btn.disabled = false;
    if (singleBtn && !$("hlGeminiDisabled")) singleBtn.disabled = false;
    if (hlFindBtn && !$("hlGeminiDisabled")) hlFindBtn.disabled = false;
  }
}

async function runMakeMidform() {
  if (!requireReadyTranscript("Mid-form episode")) return;
  const goalEl = $("hlMidformGoal");
  const goal = goalEl ? parseInt(goalEl.value, 10) : 90;
  const btn = $("hlMidformBtn");
  const verBtn = $("hlMidformVersionsBtn");
  if (btn) btn.disabled = true;
  if (verBtn) verBtn.disabled = true;
  if (hlFindBtn) hlFindBtn.disabled = true;
  // Re-clicks regenerate: keep hook→intro→body→closer, swap beats.
  const regenerating = !!window._lastMidformFingerprint;
  if (hlStatus) {
    hlStatus.textContent = regenerating
      ? `Regenerating mid-form (same arc, new beats · goal ~${goal}s)…`
      : `Building mid-form (hook → intro? → body → closer · goal ~${goal}s)…`;
  }
  const host = $("hlMidformVersions");
  if (host) { host.style.display = "none"; host.classList.add("hidden"); host.innerHTML = ""; }
  try {
    const res = await fetch("/midform-episode", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: currentJobId,
        target_duration: goal,
        format: (hlFormatEl && hlFormatEl.value) || "interview",
        regenerate: regenerating,
        avoid_fingerprints: window._midformAvoidFingerprints || undefined,
        // Refresh pool when we have few/no Shorts yet
        refresh_shorts: !(_hlAvoidRanges && _hlAvoidRanges.length) && !(
          hlResults && hlResults.querySelectorAll(".hl-card").length >= 3
        ),
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.error) {
      throw new Error((data && data.error) || `HTTP ${res.status}`);
    }
    const segs = data.segments || [];
    if (!segs.length) throw new Error("No segments returned");

    if (data.fingerprint) {
      window._lastMidformFingerprint = data.fingerprint;
      window._midformAvoidFingerprints = (window._midformAvoidFingerprints || [])
        .concat([data.fingerprint])
        .slice(-8);
    }

    // Mirror plan into the compilation queue for optional Compile bake.
    try {
      saveCompileQueue(segs.map((s) => ({
        source_job_id: s.source_job_id || currentJobId,
        start_time: s.start_time,
        end_time: s.end_time,
        title: s.title || "",
        hook_quote: s.hook_quote || "",
        source_filename: (jobsById[currentJobId] && jobsById[currentJobId].filename) || "",
        role: s.role || "",
      })));
      if (typeof renderCompileQueue === "function") renderCompileQueue();
      if (compileLabelEl) {
        compileLabelEl.value = (data.title || "Mid-form") + " (~" + goal + "s)";
      }
    } catch (e) {
      console.warn("[midform] queue seed failed", e);
    }

    const packed = Number(data.packed_duration) || 0;
    const delta = Number(data.delta_sec) || (packed - goal);
    const deltaLabel = (delta >= 0 ? "+" : "") + delta.toFixed(0) + "s vs goal";
    const arc = (segs.map((s) => s.role || "body").filter(Boolean)).join(" → ");
    if (hlStatus) {
      hlStatus.innerHTML =
        `<strong>${_fmtMidformClock(packed)}</strong> packed` +
        ` · goal ${_fmtMidformClock(goal)} (${deltaLabel})` +
        ` · ${segs.length} beat${segs.length === 1 ? "" : "s"}` +
        (data.regenerated ? ` · <em>regenerated</em>` : "") +
        (arc ? `<br><span class="muted">Arc: ${arc}</span>` : "") +
        (data.throughline ? `<br><span class="muted">${String(data.throughline).replace(/</g, "&lt;")}</span>` : "") +
        (data.engine === "heuristic" ? `<br><span class="muted">Heuristic pack (${data.gemini_warning ? "Gemini unavailable" : "fallback"})</span>` : "");
    }

    // Show the chosen beats in the Shorts gallery when possible.
    try {
      const rolePrefix = { hook: "Hook · ", grand_intro: "Intro · ", closer: "Closer · ", body: "" };
      renderHighlights(segs.map((s) => ({
        start_time: s.start_time,
        end_time: s.end_time,
        title: (rolePrefix[s.role] || "") + (s.title || "Beat"),
        hook_quote: s.hook_quote || "",
        reason: data.throughline || data.why || "Mid-form beat",
        viral_score: s.role === "hook" ? 95 : (s.role === "closer" ? 80 : 70),
        category: "midform",
      })), (hlFormatEl && hlFormatEl.value) || "interview");
    } catch (e) { /* non-fatal */ }

    await _openMidformVersion({
      label: "Story",
      title: data.title || "Mid-form",
      goal_duration: goal,
      packed_duration: packed,
      segments: segs,
    }, goal);
  } catch (e) {
    if (hlStatus) hlStatus.textContent = "Mid-form failed: " + e.message;
  } finally {
    if (btn && !$("hlGeminiDisabled")) btn.disabled = false;
    if (verBtn && !$("hlGeminiDisabled")) verBtn.disabled = false;
    if (hlFindBtn && !$("hlGeminiDisabled")) hlFindBtn.disabled = false;
  }
}

const hlMidformBtn = $("hlMidformBtn");
if (hlMidformBtn) hlMidformBtn.onclick = () => runMakeMidform();
const hlMidformVersionsBtn = $("hlMidformVersionsBtn");
if (hlMidformVersionsBtn) hlMidformVersionsBtn.onclick = () => runMakeMidformVersions();

// =====================================================================
// AI Edit plan modal — style + intensity → seeded timeline project
// =====================================================================
let _aiEditCtx = null;
let _aiEditPackId = "default";
let _aiEditRecCuts = []; // full recommended cuts from preview

function _syncAiEditScopeUi() {
  const fullEl = $("aiEditScopeFull");
  const clipEl = $("aiEditScopeClip");
  const createClipEl = $("aiEditCreateClip");
  const scopeLabel = $("aiEditScopeLabel");
  const isFull = !!(fullEl && fullEl.checked) || !!( _aiEditCtx && _aiEditCtx.full_video );
  if (fullEl && clipEl && _aiEditCtx) {
    // If opened from a highlight window, allow clip scope; otherwise force full.
    const hasWindow = _aiEditCtx.end_time != null && _aiEditCtx.start_time != null
      && Number(_aiEditCtx.end_time) > Number(_aiEditCtx.start_time);
    clipEl.disabled = !hasWindow && !_aiEditCtx.allow_clip_scope;
    if (_aiEditCtx.full_video || !hasWindow) {
      fullEl.checked = true;
      if (clipEl) clipEl.checked = false;
    }
  }
  const useFull = !!(fullEl && fullEl.checked);
  if (createClipEl) {
    if (useFull) createClipEl.checked = false;
  }
  if (scopeLabel) {
    scopeLabel.textContent = useFull
      ? "Find the story a stranger would repeat, then cut the whole video"
      : "Find the story in this window, then cut to it";
  }
}

const MOTION_FORMAT_LABEL = {
  interview: "Interview",
  vendor_interview: "Vendor interview",
  event_recap: "Event recap",
  comedy: "Comedy",
  recap: "Event recap",
  vendor: "Vendor interview",
};

function shortsMotionFormat() {
  const el = $("hlFormat");
  const v = el ? String(el.value || "").toLowerCase() : "";
  if (v === "auto") return "auto";
  return MOTION_FORMAT_LABEL[v] ? v : "";
}

let _aiEditRetelling = null;

function renderRetellingChoices(candidates) {
  const host = $("aiEditOutline");
  if (!host) return;
  host.innerHTML = "";
  (candidates || []).forEach((c) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "tl-chip-btn";
    btn.style.display = "block";
    btn.style.width = "100%";
    btn.style.textAlign = "left";
    btn.style.whiteSpace = "normal";
    btn.style.margin = "6px 0";
    const beats = c.beats || {};
    const lines = ["situation", "turn", "consequence"].map((role) => beats[role]).filter(Boolean);
    btn.textContent = (c.audience || "Someone") + " — " + (c.retelling || "")
      + (lines.length ? "\n" + lines.join(" · ") : "");
    btn.onclick = () => {
      _aiEditRetelling = c;
      host.querySelectorAll("button").forEach((b) => { b.style.borderColor = ""; });
      btn.style.borderColor = "#FFD60A";
      const gen = $("aiEditGenerate");
      if (gen) {
        gen.disabled = false;
        gen.textContent = "Cut to this story";
      }
      const status = $("aiEditStatus");
      if (status) {
        status.textContent = "This cut keeps the situation, the turn, and the consequence. Everything else stays out.";
      }
    };
    host.appendChild(btn);
  });
}

async function seeWhoIsSpeaking(jobId, status) {
  if (status) status.textContent = "Seeing who is speaking…";
  try {
    const cur = await fetch("/reframe-status/" + jobId);
    const have = await cur.json();
    if (have && have.ready) {
      await fetch("/stamp-speakers/" + jobId, { method: "POST" });
      const n = (have.stats && have.stats.speaker_count) || 0;
      return n ? (n + " people.") : "Speakers are labeled.";
    }
  } catch { /* fall through and start */ }
  let started = null;
  try {
    const res = await fetch("/analyze-reframe", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_id: jobId }),
    });
    started = await res.json();
    if (!res.ok) {
      return "Couldn't read speakers (" + (started.error || "unavailable") + "). Using the words.";
    }
  } catch (e) {
    return "Couldn't read speakers. Using the words.";
  }
  const deadline = Date.now() + 120000;
  while (Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 2000));
    try {
      const res = await fetch("/reframe-status/" + jobId);
      const body = await res.json();
      if (body && body.ready) {
        await fetch("/stamp-speakers/" + jobId, { method: "POST" });
        const n = (body.stats && body.stats.speaker_count) || 0;
        return n ? (n + " people.") : "Speakers are labeled.";
      }
      if (body && body.error) return "Speakers didn't finish. Using the words.";
    } catch { /* keep polling */ }
  }
  return "Still reading speakers. Using the words for now.";
}

async function findAiEditRetelling() {
  if (!_aiEditCtx) return;
  const btn = $("aiEditRetell");
  const status = $("aiEditStatus");
  _aiEditRetelling = null;
  const gen = $("aiEditGenerate");
  if (gen) {
    gen.textContent = (_aiEditCtx && _aiEditCtx.find_story) ? "Cut to this story" : "Create project";
    if (_aiEditCtx && _aiEditCtx.find_story) gen.disabled = true;
  }
  if (btn) btn.disabled = true;
  if (status) status.textContent = "Seeing who is speaking…";
  let peopleNote = "";
  try {
    peopleNote = await seeWhoIsSpeaking(_aiEditCtx.source_job_id, status);
    if (status) status.textContent = (peopleNote ? peopleNote + " " : "") + "Finding the story…";
    const full = _aiEditIsFullScope();
    const res = await fetch("/retellings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: _aiEditCtx.source_job_id,
        start_time: full ? 0 : _aiEditCtx.start_time,
        end_time: full ? undefined : _aiEditCtx.end_time,
      }),
    });
    const data = await res.json();
    if (!res.ok || data.error) throw new Error(data.error || res.statusText);
    renderRetellingChoices(data.candidates || []);
    if (status) status.textContent = (peopleNote ? peopleNote + " " : "") + "Pick the story. Each beat will name its own tool.";
  } catch (e) {
    if (status) status.textContent = "Could not find a story: " + e.message;
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function openAiEditPlan(ctx) {
  _aiEditCtx = ctx || null;
  _aiEditRecCuts = [];
  _aiEditRetelling = null;
  const gen = $("aiEditGenerate");
  const storyDoor = !!(_aiEditCtx && _aiEditCtx.find_story);
  if (gen) {
    gen.disabled = storyDoor;
    gen.textContent = storyDoor ? "Cut to this story" : "Create project";
  }
  const modal = $("aiEditModal");
  if (!modal || !_aiEditCtx) return;
  modal.classList.toggle("is-story-door", storyDoor);
  if (!_aiEditCtx.format) {
    const lane = shortsMotionFormat();
    if (lane) _aiEditCtx.format = lane;
  }
  const laneEl = $("aiEditLane");
  if (laneEl && storyDoor) {
    laneEl.hidden = true;
    laneEl.textContent = "";
  } else if (laneEl) {
    const label = MOTION_FORMAT_LABEL[_aiEditCtx.format];
    const isAuto = _aiEditCtx.format === "auto";
    laneEl.hidden = !label && !isAuto;
    laneEl.textContent = isAuto
      ? "Auto reads the words and locks graphics to interview, recap, or comedy. A line that does not fit stays on the face."
      : (label
        ? `${label} locks the graphics to that lane. A line that does not fit stays on the face.`
        : "");
  }
  modal.classList.remove("hidden");
  modal.setAttribute("aria-hidden", "false");

  const purposeEl = $("aiEditPurpose");
  if (purposeEl) purposeEl.value = _aiEditCtx.purpose || purposeEl.value || "";

  const createClipEl = $("aiEditCreateClip");
  if (createClipEl) {
    // Full-video edits stay on the source job. Short highlight chops can create a child job.
    const preferClip = !_aiEditCtx.full_video
      && _aiEditCtx.create_clip !== false
      && (_aiEditCtx.start_time != null && _aiEditCtx.end_time != null
          && Number(_aiEditCtx.end_time) - Number(_aiEditCtx.start_time) < 180);
    createClipEl.checked = preferClip;
  }
  const fullEl = $("aiEditScopeFull");
  const clipEl = $("aiEditScopeClip");
  if (fullEl && clipEl) {
    if (_aiEditCtx.full_video || _aiEditCtx.end_time == null) {
      fullEl.checked = true;
      clipEl.checked = false;
    } else {
      clipEl.checked = true;
      fullEl.checked = false;
    }
  }
  _syncAiEditScopeUi();

  const status = $("aiEditCutsPreview");
  if (status) status.textContent = storyDoor ? "" : "Loading style packs…";
  const outline = $("aiEditOutline");
  if (outline) {
    outline.innerHTML = "";
    outline.classList.remove("has-cuts");
  }
  // Prefer CapCut → AI Edit pack mapping when set on AI Shorts.
  const fromCapcut = window._preferredAiEditPack
    || (window._pendingCapcutTemplate && window._pendingCapcutTemplate.ai_edit_pack)
    || null;
  if (fromCapcut) _aiEditPackId = fromCapcut;

  await renderAiEditPacks();
  if (storyDoor) findAiEditRetelling();
}


// The review sheet needs somewhere visible to render when it is opened
// from the picker rather than from the Look tab. One element, created
// once, parked directly under the grid.
function _learnHost(grid) {
  let el = document.getElementById("aiEditLearnHost");
  if (!el) {
    el = document.createElement("div");
    el.id = "aiEditLearnHost";
    el.className = "ai-edit-learn-host";
  }
  if (grid && grid.parentElement && el.parentElement !== grid.parentElement) {
    grid.parentElement.insertBefore(el, grid.nextSibling);
  }
  return el;
}


// Pulled out of openAiEditPlan so it can be re-run: learning a look adds a
// pack, and making someone reload to see their own work is the kind of
// small lie that makes a feature feel broken.
async function renderAiEditPacks() {
  const status = $("aiEditStatus");
  try {
    const res = await fetch("/ai-edit/style-packs");
    const data = await res.json();
    const packs = data.packs || [];
    const host = $("aiEditPacks");
    if (host) {
      host.innerHTML = "";
      packs.forEach((p) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "ai-edit-pack" + (p.id === _aiEditPackId ? " active" : "");
        btn.dataset.pack = p.id;
        btn.innerHTML = `<strong>${p.label}</strong><span>${p.blurb || ""}</span>`;
        btn.onclick = () => {
          _aiEditPackId = p.id;
          host.querySelectorAll(".ai-edit-pack").forEach((el) => el.classList.toggle("active", el.dataset.pack === p.id));
          previewAiEditCuts();
        };
        host.appendChild(btn);
      });
      if (!packs.find((p) => p.id === _aiEditPackId) && packs[0]) {
        _aiEditPackId = packs[0].id;
      }
      host.querySelectorAll(".ai-edit-pack").forEach((el) => el.classList.toggle("active", el.dataset.pack === _aiEditPackId));

      // Making a look belongs where looks are chosen. It shipped only in
      // Library → Look, three levels deep, which is exactly where someone
      // deciding "which look do I want" is not standing.
      const learn = document.createElement("button");
      learn.type = "button";
      learn.className = "ai-edit-pack ai-edit-pack-learn";
      learn.id = "aiEditLearnPack";
      // No data-pack on purpose: the active-state sweep above keys off it,
      // so a card without one can never be mistaken for a chosen pack.
      learn.innerHTML =
        "<strong>\uFF0B Learn from a reel\u2026</strong>" +
        "<span>Measure a reel you like and keep it as a look</span>";
      learn.onclick = () => {
        if (typeof window.openLearnLook !== "function") return;
        window.openLearnLook(_learnHost(host), (saved) => {
          if (saved && saved.id) _aiEditPackId = saved.id;
          renderAiEditPacks();
        });
      };
      host.appendChild(learn);
    }
    await previewAiEditCuts();
  } catch (e) {
    if (status) status.textContent = "Could not load style packs: " + e.message;
  }
}

function closeAiEditPlan() {
  const modal = $("aiEditModal");
  if (!modal) return;
  if (typeof window.learnLookReturnHome === "function") {
    window.learnLookReturnHome();
  }
  modal.classList.add("hidden");
  modal.setAttribute("aria-hidden", "true");
  _aiEditCtx = null;
  _aiEditRecCuts = [];
}

function _fmtCutTime(t) {
  const v = Math.max(0, Number(t) || 0);
  const m = Math.floor(v / 60);
  const s = (v - m * 60).toFixed(1);
  return `${m}:${s.padStart(4, "0")}`;
}

function renderAiEditOutline(rec) {
  const outline = $("aiEditOutline");
  if (!outline) return;
  const cuts = (rec && rec.cuts) || [];
  _aiEditRecCuts = cuts.map((c) => [Number(c[0]), Number(c[1])]);
  if (!_aiEditRecCuts.length) {
    outline.innerHTML = "";
    outline.classList.remove("has-cuts");
    return;
  }
  outline.classList.add("has-cuts");
  const details = (rec && rec.cut_details) || [];
  let html = `<div class="ai-edit-outline-head">
    <span>Outline · recommended cuts (uncheck to keep)</span>
    <button type="button" class="tl-chip-btn" id="aiEditRestoreCuts">Restore all</button>
  </div>`;
  _aiEditRecCuts.forEach((c, i) => {
    const dur = (c[1] - c[0]).toFixed(1);
    const d = details[i] || {};
    const kind = d.kind === "silence" ? "silence" : "filler";
    const ctx = (d.context_before || d.context_after)
      ? `${d.context_before || ""} … ${d.context_after || ""}`.trim()
      : kind;
    html += `<label class="ai-edit-cut-row">
      <input type="checkbox" class="ai-edit-cut-check" data-idx="${i}" checked>
      <span><span class="cut-meta">${_fmtCutTime(c[0])}–${_fmtCutTime(c[1])} · ${dur}s · ${kind}</span><br>${ctx}</span>
    </label>`;
  });
  outline.innerHTML = html;
  const restore = $("aiEditRestoreCuts");
  if (restore) {
    restore.onclick = () => {
      outline.querySelectorAll(".ai-edit-cut-check").forEach((cb) => { cb.checked = true; });
    };
  }
}

function selectedAiEditCuts() {
  const outline = $("aiEditOutline");
  if (!outline || !_aiEditRecCuts.length) return _aiEditRecCuts.slice();
  const selected = [];
  outline.querySelectorAll(".ai-edit-cut-check").forEach((cb) => {
    if (!cb.checked) return;
    const i = parseInt(cb.dataset.idx, 10);
    if (!isNaN(i) && _aiEditRecCuts[i]) selected.push(_aiEditRecCuts[i]);
  });
  return selected;
}

function _aiEditIsFullScope() {
  const fullEl = $("aiEditScopeFull");
  if (fullEl) return !!fullEl.checked;
  return !!(_aiEditCtx && _aiEditCtx.full_video);
}

async function previewAiEditCuts() {
  if (!_aiEditCtx) return;
  const el = $("aiEditCutsPreview");
  if (!el) return;
  el.textContent = "Estimating recommended cuts…";
  try {
    const full = _aiEditIsFullScope();
    const body = {
      job_id: _aiEditCtx.source_job_id,
      start_time: full ? 0 : _aiEditCtx.start_time,
      end_time: full ? undefined : _aiEditCtx.end_time,
    };
    const res = await fetch("/recommended-cuts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    const st = data.stats || {};
    el.textContent = (full ? "Full video · " : "Window · ")
      + `Recommended AI Trim: ${st.cut_count || 0} cut(s) · ~${st.seconds_removed || 0}s removed`
      + (data.filler_count ? ` · ${data.filler_count} filler word(s)` : "")
      + ((data.silence_gaps || []).length ? ` · ${(data.silence_gaps || []).length} silence gap(s)` : "");
    renderAiEditOutline(data);
  } catch (e) {
    el.textContent = "Cut preview unavailable: " + e.message;
    renderAiEditOutline({ cuts: [] });
  }
}

async function runAiEditGenerate() {
  if (!_aiEditCtx) return;
  const btn = $("aiEditGenerate");
  const status = $("aiEditStatus");
  if (btn) { btn.disabled = true; btn.textContent = "Creating…"; }
  if (status) status.textContent = _aiEditRetelling
    ? "Cutting to that story…"
    : "Building AI Edit project…";
  try {
    if (_aiEditRetelling) {
      const fullStory = _aiEditIsFullScope();
      const storyRes = await fetch("/retelling/apply", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          job_id: _aiEditCtx.source_job_id,
          start_time: fullStory ? 0 : _aiEditCtx.start_time,
          end_time: fullStory ? undefined : _aiEditCtx.end_time,
          candidate: _aiEditRetelling,
        }),
      });
      const story = await storyRes.json();
      if (!storyRes.ok || story.error) throw new Error(story.error || storyRes.statusText);
      closeAiEditPlan();
      if (typeof window.openTimelineEditor === "function") {
        await window.openTimelineEditor(story.job_id, {
          newProject: true,
          replace: true,
          seedTimeline: story.timeline,
          label: story.label || "Retelling",
        });
      } else {
        alert("Timeline Editor is not available.");
      }
      return;
    }
    const intensity = ($("aiEditIntensity") && $("aiEditIntensity").value) || "med";
    const applyCuts = !($("aiEditApplyCuts") && !$("aiEditApplyCuts").checked);
    const full = _aiEditIsFullScope();
    const createClip = !full && !($("aiEditCreateClip") && !$("aiEditCreateClip").checked);
    const insertMedia = !($("aiEditInsertMedia") && !$("aiEditInsertMedia").checked);
    const purpose = ($("aiEditPurpose") && $("aiEditPurpose").value || "").trim();
    const cuts = applyCuts ? selectedAiEditCuts() : [];
    const res = await fetch("/ai-edit-seed", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source_job_id: _aiEditCtx.source_job_id,
        start_time: full ? 0 : _aiEditCtx.start_time,
        end_time: full ? undefined : _aiEditCtx.end_time,
        full_video: full,
        label: _aiEditCtx.label || (full ? "Full-video AI Edit" : "AI Edit"),
        purpose: purpose || undefined,
        style_pack: _aiEditPackId,
        intensity,
        apply_cuts: applyCuts,
        create_clip: createClip,
        insert_media: insertMedia,
        cuts,
        format: _aiEditCtx.format || undefined,
        // A named lane, or Auto, uses the beat sheet. Any graphic stays on the old pass.
        smart: !!(_aiEditCtx.format && (
          _aiEditCtx.format === "auto" || MOTION_FORMAT_LABEL[_aiEditCtx.format])),
        use_llm: false,
      }),
    });
    const data = await res.json();
    if (!res.ok || data.error) throw new Error(data.error || res.statusText);
    if (data.clip_job_id) {
      try {
        addJobToList(data.clip_job_id);
        await refreshJobsList();
      } catch { /* non-fatal */ }
    }
    closeAiEditPlan();
    if (typeof window.openTimelineEditor === "function") {
      await window.openTimelineEditor(data.job_id, {
        newProject: true,
        replace: true,
        seedTimeline: data.timeline,
        mediaHints: data.media_hints || (data.timeline && data.timeline.media_hints),
        label: data.label || "AI Edit",
      });
    } else {
      alert("Timeline Editor is not available.");
    }
    if (data.warning) console.warn("[ai-edit]", data.warning);
  } catch (e) {
    if (status) status.textContent = "Error: " + e.message;
    alert("AI Edit failed: " + e.message);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = _aiEditRetelling ? "Cut to this story" : "Create project";
    }
  }
}

(function wireAiEditModal() {
  const close = () => closeAiEditPlan();
  if ($("aiEditClose")) $("aiEditClose").onclick = close;
  if ($("aiEditCancel")) $("aiEditCancel").onclick = close;
  if ($("aiEditGenerate")) $("aiEditGenerate").onclick = () => runAiEditGenerate();
  if ($("aiEditRetell")) $("aiEditRetell").onclick = () => findAiEditRetelling();
  const modal = $("aiEditModal");
  if (modal) {
    modal.addEventListener("click", (e) => {
      if (e.target === modal) close();
    });
  }
  const applyCutsEl = $("aiEditApplyCuts");
  if (applyCutsEl) {
    applyCutsEl.addEventListener("change", () => {
      const outline = $("aiEditOutline");
      if (!outline) return;
      outline.style.opacity = applyCutsEl.checked ? "1" : "0.45";
      outline.querySelectorAll(".ai-edit-cut-check").forEach((cb) => {
        cb.disabled = !applyCutsEl.checked;
      });
    });
  }
  // AI Edit whole current job (full video) — ready panel / AI Shorts.
  window.openAiEditPlanForJob = function (jobId, opts) {
    opts = opts || {};
    const full = opts.full_video !== false && opts.end_time == null;
    openAiEditPlan({
      source_job_id: jobId || currentJobId,
      start_time: full ? 0 : (opts.start_time != null ? opts.start_time : 0),
      end_time: full ? null : opts.end_time,
      full_video: full,
      label: opts.label || (full ? "Full-video AI Edit" : "AI Edit"),
      purpose: opts.purpose || "",
      create_clip: opts.create_clip === true ? true : false,
      allow_clip_scope: !!opts.allow_clip_scope,
      find_story: opts.find_story === true,
    });
  };

  const scopeFull = $("aiEditScopeFull");
  const scopeClip = $("aiEditScopeClip");
  const onScopeChange = () => {
    _syncAiEditScopeUi();
    previewAiEditCuts();
  };
  if (scopeFull) scopeFull.addEventListener("change", onScopeChange);
  if (scopeClip) scopeClip.addEventListener("change", onScopeChange);
})();

function openAiEditFullFromReady(findStory) {
  if (!requireReadyTranscript(findStory ? "Find the story" : "AI Edit")) return;
  if (typeof window.openAiEditPlanForJob !== "function") {
    alert("AI Edit is still loading — try again in a second.");
    return;
  }
  window.openAiEditPlanForJob(currentJobId, {
    full_video: true,
    find_story: findStory === true,
    label: (jobsById[currentJobId] && jobsById[currentJobId].filename) || "Full-video AI Edit",
  });
}

function updateAiEditNudge(_isLongForm) {
  // AI Edit nudge stays on AI Shorts only — never on Edit Words / ready panel.
  const nudge = $("aiEditNudge");
  if (nudge) nudge.classList.add("hidden");
}
const aiEditNudgeBtn = $("aiEditNudgeBtn");
if (aiEditNudgeBtn) {
  aiEditNudgeBtn.onclick = () => {
    if (!currentJobId) return;
    if (typeof window.openAiEditPlanForJob === "function") {
      window.openAiEditPlanForJob(currentJobId, {
        full_video: true,
        label: (jobsById[currentJobId] && jobsById[currentJobId].filename) || "Full-video AI Edit",
      });
    }
  };
}

// =====================================================================
// Compilation queue
// =====================================================================

const COMPILE_QUEUE_KEY = "subtitleBurner:compilationQueue";
const compilePanel = $("compilePanel");
const compileListEl = $("compileList");
const compileCountEl = $("compileCount");
const compileGoBtn = $("compileGoBtn");
const compileClearBtn = $("compileClearBtn");
const compileLabelEl = $("compileLabel");
const compileStatus = $("compileStatus");

function loadCompileQueue() {
  try {
    const raw = localStorage.getItem(COMPILE_QUEUE_KEY);
    if (raw) {
      const arr = JSON.parse(raw);
      if (Array.isArray(arr)) return arr;
    }
  } catch (e) {}
  return [];
}

function saveCompileQueue(q) {
  localStorage.setItem(COMPILE_QUEUE_KEY, JSON.stringify(q));
}

function addToCompileQueue(item) {
  const q = loadCompileQueue();
  q.push(item);
  saveCompileQueue(q);
  renderCompileQueue();
}

function removeFromCompileQueue(idx) {
  const q = loadCompileQueue();
  q.splice(idx, 1);
  saveCompileQueue(q);
  renderCompileQueue();
}

function renderCompileQueue() {
  if (!compilePanel) return;
  // Panel itself always stays visible inside the Compilation tab; only the
  // list contents and the action buttons reflect the current queue state.
  compilePanel.classList.remove("hidden");
  const q = loadCompileQueue();
  // Update the tab nav badge in lockstep.
  document.querySelectorAll('.tpl-card[data-tpl="compilation"] .tpl-cap').forEach((el) => {
    el.textContent = q.length
      ? (q.length + " clip" + (q.length === 1 ? "" : "s") + " waiting")
      : "Stitch clips you already picked";
  });
  const totalDur = q.reduce((s, c) => s + (c.end_time - c.start_time), 0);
  compileCountEl.textContent = q.length
    ? `${q.length} clip${q.length === 1 ? "" : "s"} · ~${Math.round(totalDur)}s total`
    : "0 clips";
  if (compileGoBtn) compileGoBtn.disabled = !q.length;
  if (compileClearBtn) compileClearBtn.disabled = !q.length;
  const compileToTl = $("compileToTimelineBtn");
  if (compileToTl) compileToTl.disabled = !q.length;

  compileListEl.innerHTML = "";
  if (!q.length) {
    const hint = document.createElement("p");
    hint.className = "muted";
    hint.style.cssText = "text-align:center;padding:24px 12px;font-size:.9rem";
    hint.innerHTML = "Nothing queued yet. On <strong>AI Shorts</strong>, click <strong>Add to compilation</strong> on the clips you want to stitch together.";
    compileListEl.appendChild(hint);
    return;
  }
  q.forEach((item, idx) => {
    const row = document.createElement("div");
    row.className = "compile-item";
    if (item.source_available === false) row.classList.add("compile-missing");
    row.draggable = true;
    row.dataset.idx = String(idx);

    const grip = document.createElement("span");
    grip.className = "compile-grip";
    grip.title = "Drag to reorder";
    grip.textContent = "⋮⋮";
    row.appendChild(grip);

    const meta = document.createElement("div");
    meta.className = "compile-meta";
    const src = document.createElement("div");
    src.className = "compile-source";

    // Static prefix: `<idx>. <filename> · ` — index renumbers on reorder so
    // it lives outside the editable element, otherwise the edit cursor
    // would land in dead text.
    const prefix = document.createElement("span");
    const roleBit = item.arc_role ? `[${item.arc_role}] ` : "";
    const srcName = item.source_label || item.source_filename || (item.source_job_id || "").slice(0, 8) + "…";
    prefix.textContent = `${idx + 1}. ${roleBit}${srcName} · `;
    src.appendChild(prefix);

    // Editable title — persisted to localStorage immediately so the new
    // value flows into /compile-clips and is restored on page reload.
    const titleSpan = document.createElement("span");
    titleSpan.className = "compile-title-edit";
    titleSpan.contentEditable = "true";
    titleSpan.spellcheck = false;
    titleSpan.draggable = false;
    titleSpan.title = "Click to rename this clip";
    titleSpan.textContent = item.title || "highlight";
    titleSpan.addEventListener("input", () => {
      const q = loadCompileQueue();
      if (q[idx]) {
        q[idx] = { ...q[idx], title: titleSpan.textContent.trim() || "highlight" };
        saveCompileQueue(q);
      }
    });
    titleSpan.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); titleSpan.blur(); }
    });
    src.appendChild(titleSpan);

    if (item.source_available === false) {
      const missing = document.createElement("span");
      missing.textContent = " ⚠ source missing";
      missing.style.color = "#ff8a8a";
      src.appendChild(missing);
    }
    meta.appendChild(src);

    // Editable hook quote — always shown so the user can add one even when
    // the highlight didn't have one.
    const quote = document.createElement("div");
    quote.className = "compile-quote";
    quote.contentEditable = "true";
    quote.spellcheck = false;
    quote.draggable = false;
    quote.title = "Click to edit the hook quote";
    quote.dataset.placeholder = "(no hook quote — click to add)";
    quote.textContent = item.hook_quote ? `"${item.hook_quote}"` : "";
    quote.addEventListener("focus", () => {
      const t = quote.textContent.trim();
      if (t.startsWith("\"") && t.endsWith("\"")) quote.textContent = t.slice(1, -1);
    });
    quote.addEventListener("input", () => {
      const q = loadCompileQueue();
      if (q[idx]) {
        q[idx] = { ...q[idx], hook_quote: quote.textContent.trim() };
        saveCompileQueue(q);
      }
    });
    quote.addEventListener("blur", () => {
      const t = quote.textContent.trim();
      quote.textContent = t ? `"${t}"` : "";
    });
    quote.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); quote.blur(); }
    });
    meta.appendChild(quote);
    row.appendChild(meta);

    // Inline editable start/end. Persists to localStorage on every input
    // so re-renders, drag-reorders, and the eventual /compile-clips POST
    // all see the latest times. Format is m:ss.s — same as the highlight
    // cards — so muscle memory carries over.
    const time = document.createElement("span");
    time.className = "compile-time";
    const durLabel = document.createElement("span");
    durLabel.className = "compile-duration";
    const refreshDur = () => {
      const cur = loadCompileQueue()[idx];
      if (!cur) return;
      const dur = cur.end_time - cur.start_time;
      durLabel.textContent = `${dur.toFixed(1)}s`;
      // Flag invalid ranges (end ≤ start) on the row so the user notices
      // before hitting Compile, where the backend would reject the clip.
      const invalid = !(dur > 0);
      row.classList.toggle("compile-invalid", invalid);
      durLabel.title = invalid ? "End must be greater than start" : "";
    };
    const mkTimeInput = (val, onChange) => {
      const i = document.createElement("input");
      i.type = "text";
      i.value = _fmtTimeFine(val);
      i.className = "compile-time-input";
      i.draggable = false;
      i.addEventListener("click", (ev) => ev.stopPropagation());
      i.addEventListener("input", () => {
        const v = _parseTime(i.value);
        if (v === null) return;
        onChange(v);
      });
      return i;
    };
    const startIn = mkTimeInput(item.start_time, (v) => {
      const cur = loadCompileQueue();
      if (!cur[idx]) return;
      cur[idx] = { ...cur[idx], start_time: v };
      saveCompileQueue(cur);
      refreshDur();
    });
    const endIn = mkTimeInput(item.end_time, (v) => {
      const cur = loadCompileQueue();
      if (!cur[idx]) return;
      cur[idx] = { ...cur[idx], end_time: v };
      saveCompileQueue(cur);
      refreshDur();
    });
    time.appendChild(startIn);
    const arrow = document.createElement("span");
    arrow.textContent = "→";
    arrow.style.opacity = "0.6";
    arrow.style.padding = "0 4px";
    time.appendChild(arrow);
    time.appendChild(endIn);
    time.appendChild(durLabel);
    refreshDur();
    row.appendChild(time);

    const previewBtn = document.createElement("button");
    previewBtn.textContent = "▶";
    previewBtn.className = "compile-preview";
    previewBtn.title = "Preview just this clip";
    previewBtn.disabled = item.source_available === false;
    previewBtn.onclick = (e) => {
      e.stopPropagation();
      previewCompileItem(idx);
    };
    row.appendChild(previewBtn);

    const rm = document.createElement("button");
    rm.textContent = "✕";
    rm.className = "compile-remove";
    rm.title = "Remove from queue";
    rm.onclick = () => removeFromCompileQueue(idx);
    row.appendChild(rm);

    row.addEventListener("dragstart", (e) => {
      row.classList.add("dragging");
      e.dataTransfer.effectAllowed = "move";
      // Firefox refuses to start a drag without setData.
      e.dataTransfer.setData("text/plain", String(idx));
    });
    row.addEventListener("dragend", () => {
      row.classList.remove("dragging");
      compileListEl.querySelectorAll(".compile-item.drop-target")
        .forEach(el => el.classList.remove("drop-target", "drop-above", "drop-below"));
    });

    row.addEventListener("dragover", (e) => {
      const dragging = compileListEl.querySelector(".compile-item.dragging");
      if (!dragging || dragging === row) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "move";
      const r = row.getBoundingClientRect();
      const above = (e.clientY - r.top) < r.height / 2;
      row.classList.add("drop-target");
      row.classList.toggle("drop-above", above);
      row.classList.toggle("drop-below", !above);
    });
    row.addEventListener("dragleave", () => {
      row.classList.remove("drop-target", "drop-above", "drop-below");
    });
    row.addEventListener("drop", (e) => {
      e.preventDefault();
      const fromIdx = parseInt(e.dataTransfer.getData("text/plain"), 10);
      if (Number.isNaN(fromIdx) || fromIdx === idx) return;
      const r = row.getBoundingClientRect();
      const above = (e.clientY - r.top) < r.height / 2;
      let toIdx = above ? idx : idx + 1;
      if (fromIdx < toIdx) toIdx -= 1;
      reorderCompileQueue(fromIdx, toIdx);
    });

    compileListEl.appendChild(row);
  });
}

function reorderCompileQueue(fromIdx, toIdx) {
  const q = loadCompileQueue();
  if (fromIdx < 0 || fromIdx >= q.length) return;
  if (toIdx < 0) toIdx = 0;
  if (toIdx > q.length - 1) toIdx = q.length - 1;
  if (fromIdx === toIdx) return;
  const [moved] = q.splice(fromIdx, 1);
  q.splice(toIdx, 0, moved);
  saveCompileQueue(q);
  renderCompileQueue();
}

// Preview a single queued item by reusing the Edit-tab preview-editor
// (sourcePlayer + start/end stop-handler). Switches the player's source if
// the clip belongs to a different job than the one currently loaded, and
// wires onUpdate so any timing nudges in the panel persist back to the
// compilation queue's localStorage entry.
function previewCompileItem(idx) {
  const q = loadCompileQueue();
  const item = q[idx];
  if (!item) return;
  if (item.source_available === false) {
    alert("This clip's source video is missing — can't preview.");
    return;
  }
  const targetSrc = `/raw-upload/${item.source_job_id}`;
  const sameSrc = sourcePlayer && sourcePlayer.src.endsWith(targetSrc);
  if (!sameSrc && sourcePlayer) sourcePlayer.src = targetSrc;
  openPreviewEditor({
    title: item.title || "highlight",
    hookQuote: item.hook_quote || "",
    start: item.start_time,
    end: item.end_time,
    onUpdate: (newStart, newEnd) => {
      const cur = loadCompileQueue();
      if (!cur[idx]) return;
      cur[idx] = { ...cur[idx], start_time: newStart, end_time: newEnd };
      saveCompileQueue(cur);
      renderCompileQueue();
    },
  });
}

// Sequence-play every queued clip in order through the source player. Skips
// items whose source is missing. Uses the Edit-tab player so the user gets
// the standard scrubber + audio. Clips from different jobs work because we
// switch the player's src between segments.
let _compileSequenceActive = false;
let _compileSequenceCancel = null;

async function previewCompileAll() {
  if (_compileSequenceActive) {
    if (_compileSequenceCancel) _compileSequenceCancel();
    return;
  }
  const q = loadCompileQueue();
  const playable = q.filter(it => it.source_available !== false);
  if (!playable.length) {
    alert("Queue is empty (or all clips have missing sources).");
    return;
  }
  showStudioPiece("compilation");
  await new Promise(r => requestAnimationFrame(r));
  _compileSequenceActive = true;
  const btn = $("compilePreviewAllBtn");
  if (btn) btn.textContent = "⏹ Stop preview";

  let cancelled = false;
  _compileSequenceCancel = () => { cancelled = true; sourcePlayer.pause(); };

  try {
    for (let i = 0; i < playable.length; i++) {
      if (cancelled) break;
      const it = playable[i];
      const src = `/raw-upload/${it.source_job_id}`;
      if (!sourcePlayer.src.endsWith(src)) {
        sourcePlayer.src = src;
        // Wait for the new source to be seekable.
        await new Promise(resolve => {
          const ready = () => {
            sourcePlayer.removeEventListener("loadedmetadata", ready);
            resolve();
          };
          sourcePlayer.addEventListener("loadedmetadata", ready);
        });
      }
      sourcePlayer.currentTime = it.start_time;
      try { await sourcePlayer.play(); } catch { /* autoplay blocked? */ }
      // Wait for end of segment OR cancellation.
      await new Promise(resolve => {
        const onTime = () => {
          if (cancelled || sourcePlayer.currentTime >= it.end_time) {
            sourcePlayer.pause();
            sourcePlayer.removeEventListener("timeupdate", onTime);
            resolve();
          }
        };
        sourcePlayer.addEventListener("timeupdate", onTime);
      });
    }
  } finally {
    _compileSequenceActive = false;
    _compileSequenceCancel = null;
    if (btn) btn.textContent = "▶ Preview all";
  }
}

const compilePreviewAllBtn = $("compilePreviewAllBtn");
if (compilePreviewAllBtn) {
  compilePreviewAllBtn.onclick = previewCompileAll;
}

function sendCompileQueueToTimeline() {
  const q = loadCompileQueue().filter((it) => it.source_available !== false);
  if (!q.length) {
    alert("Queue is empty (or all clips have missing sources).");
    return;
  }
  if (typeof window.openTimelineEditor !== "function") {
    alert("Editor is still loading — try again in a second.");
    return;
  }
  window.openTimelineEditor(null, {
    clips: q.map((it) => ({
      source_job_id: it.source_job_id,
      start_time: it.start_time,
      end_time: it.end_time,
      source_label: it.source_label || it.source_filename || "",
      theme: it.theme || "",
      arc_role: it.arc_role || "",
      title: it.title || "",
      hook_quote: it.hook_quote || "",
    })),
    replace: true,
    newProject: true,
  });
}

const compileToTimelineBtn = $("compileToTimelineBtn");
if (compileToTimelineBtn) {
  compileToTimelineBtn.onclick = sendCompileQueueToTimeline;
}

if (compileGoBtn) {
  compileGoBtn.onclick = async () => {
    const q = loadCompileQueue();
    if (!q.length) return;
    compileGoBtn.disabled = true;
    compileStatus.textContent = "Stitching clips…";
    try {
      const res = await fetch("/compile-clips", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          clips: q.map(c => ({
            source_job_id: c.source_job_id,
            start_time: c.start_time,
            end_time: c.end_time,
            title: c.title || "",
            hook_quote: c.hook_quote || "",
            source_filename: c.source_filename || "",
            source_label: c.source_label || "",
            theme: c.theme || "",
            arc_role: c.arc_role || "",
          })),
          label: (compileLabelEl.value || "compilation").trim(),
        }),
      });
      const j = await res.json();
      if (j.error) throw new Error(j.error);
      compileStatus.textContent = `✓ Compiled ${j.segments} clip${j.segments === 1 ? "" : "s"} into one MP4` +
        (j.duration ? ` (${Number(j.duration).toFixed(1)}s)` : "") +
        (j.canvas ? ` · ${j.canvas}` : "") + ".";
      // Clear the queue and switch to the new compilation job.
      saveCompileQueue([]);
      renderCompileQueue();
      compileLabelEl.value = "";
      addJobToList(j.job_id);
      await refreshJobsList();
      refreshPastCompiles();
      await switchToJob(j.job_id);
      // Close the Captions-style loop: offer Timeline as the edit surface.
      if (typeof window.openTimelineEditor === "function") {
        const goTl = confirm(
          `Compiled ${j.segments} highlight${j.segments === 1 ? "" : "s"} into ONE video.\n\n` +
          `Open in Timeline to edit captions / effects / Render?\n\n` +
          `Tip: leave Detect shots alone unless you want to split the compilation back into scenes.`
        );
        if (goTl) {
          window.openTimelineEditor(j.job_id, { replace: true, newProject: true });
        }
      }
    } catch (e) {
      compileStatus.textContent = "Error: " + e.message;
    } finally {
      compileGoBtn.disabled = false;
    }
  };
}

if (compileClearBtn) {
  compileClearBtn.onclick = () => {
    if (!loadCompileQueue().length) return;
    if (confirm("Clear all clips from the compilation queue?")) {
      saveCompileQueue([]);
      renderCompileQueue();
    }
  };
}

renderCompileQueue();

// ---- Multi-interview: shared themes across uploaded jobs ----
const multiJobListEl = $("multiInterviewJobList");
const multiThemesEl = $("multiInterviewThemes");
const multiArcEl = $("multiInterviewArc");
const multiStatusEl = $("multiInterviewStatus");
const multiGoalEl = $("multiInterviewGoal");
let _multiLastPlan = null;
let _multiAvoidFingerprints = [];

function _jobReadyForMulti(j) {
  if (!j || !j.job_id) return false;
  const st = String(j.status || "");
  return st === "awaiting_edit" || st === "done" || st === "ready" || !!j.has_words || (j.word_count || 0) > 0;
}

// Who each source video features, by job id: read from the words when the
// videos were looked at, or typed into "Who is this?". A clip cut from that
// video is then labelled with the person rather than the file name.
const _castNames = {};

function _sourceLabelForJob(jobId, fallback) {
  if (jobId && _castNames[jobId]) return _castNames[jobId];
  const j = (jobsById && jobsById[jobId]) || null;
  const fname = (j && j.filename) || fallback || String(jobId || "").slice(0, 8);
  return String(fname).replace(/\.[^.]+$/, "");
}

function _queueClipFromPlan(c, extras) {
  extras = extras || {};
  return {
    source_job_id: c.source_job_id,
    source_filename: c.source_filename || "",
    source_label: c.source_label || _sourceLabelForJob(c.source_job_id, c.source_filename),
    start_time: c.start_time,
    end_time: c.end_time,
    title: c.title || extras.theme || "",
    hook_quote: c.hook_quote || "",
    theme: c.theme || extras.theme || "",
    reason: c.reason || "",
    arc_role: c.arc_role || extras.arc_role || "",
    // The alternating 1.0 / 1.15 scale is decided server-side, where the
    // ordering is. Without carrying it here the queue would drop it and the
    // relay would render as a flat run of hard cuts.
    relay_zoom: !!c.relay_zoom,
  };
}

function renderMultiInterviewJobs() {
  if (!multiJobListEl) return;
  const list = Object.values(jobsById || {}).filter(_jobReadyForMulti);
  // This list is redrawn every time the jobs list refreshes, which is every
  // few seconds. Rebuilding it from nothing unticked whatever had been
  // ticked -- by hand or by a template handing its videos over -- so the
  // ticks are carried across the redraw.
  const ticked = new Set(Array.from(multiJobListEl.querySelectorAll(".multi-interview-job"))
    .filter((b) => b.checked).map((b) => b.value));
  multiJobListEl.innerHTML = "";
  if (!list.length) {
    multiJobListEl.innerHTML = `<p class="muted" style="font-size:.84rem;margin:0">No transcribed videos yet. Upload 2+ interviews on <strong>Ingest</strong>, wait until ready, then refresh.</p>`;
    return;
  }
  list.sort((a, b) => (b.created_at || 0) - (a.created_at || 0));
  list.forEach((j) => {
    const row = document.createElement("label");
    row.style.cssText = "display:flex;align-items:center;gap:8px;padding:6px 8px;background:#12151f;border:1px solid #2a2f3a;border-radius:8px;font-size:.84rem;cursor:pointer";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.className = "multi-interview-job";
    cb.value = j.job_id;
    cb.checked = ticked.has(j.job_id);
    const name = document.createElement("span");
    name.style.flex = "1";
    name.textContent = j.filename || j.job_id.slice(0, 8);
    const meta = document.createElement("span");
    meta.className = "muted";
    meta.style.fontSize = ".72rem";
    meta.textContent = j.status || "";
    row.appendChild(cb);
    row.appendChild(name);
    row.appendChild(meta);
    multiJobListEl.appendChild(row);
  });
}

function renderMultiInterviewArc(plan) {
  if (!multiArcEl) return;
  multiArcEl.innerHTML = "";
  const arc = (plan && plan.arc) || [];
  if (!arc.length) return;
  const card = document.createElement("div");
  card.style.cssText = "padding:12px;background:#0f172a;border:1px solid #3b82f6;border-radius:10px";
  const head = document.createElement("div");
  head.style.cssText = "display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;align-items:flex-start";
  const title = document.createElement("div");
  const total = plan.arc_total_s != null ? Number(plan.arc_total_s) : arc.reduce((s, b) => s + (b.end_time - b.start_time), 0);
  const goal = plan.goal_sec != null ? Number(plan.goal_sec) : 90;
  // A relay is not an arc and must not describe itself as one: it is a
  // handful of one-word answers measured in tenths of a second, so a
  // "~2s / 90s goal" readout would look like a failure.
  const isRelay = plan && plan.mode === "relay";
  title.innerHTML = (isRelay
      ? `<strong>Relay cut</strong>`
        + `<span class="muted" style="font-size:.78rem;margin-left:8px">`
        + `rapid consensus · ${arc.length} smash cut(s) · ${total.toFixed(1)}s total</span>`
      : `<strong>Story arc</strong>`
        + `<span class="muted" style="font-size:.78rem;margin-left:8px">hook → answers → closer · ~${Math.round(total)}s / ${Math.round(goal)}s goal</span>`)
    + (plan.throughline ? `<div class="muted" style="font-size:.78rem;margin-top:4px">${escHtml(plan.throughline)}</div>` : "");
  const useBtn = document.createElement("button");
  useBtn.className = "btn btn-primary";
  useBtn.type = "button";
  useBtn.style.cssText = "background:linear-gradient(135deg,#3b82f6,#6366f1);color:#fff";
  useBtn.textContent = isRelay
    ? `＋ Use relay (${arc.length} cuts)`
    : `＋ Use arc (${arc.length} clips)`;
  useBtn.onclick = () => {
    arc.forEach((c) => addToCompileQueue(_queueClipFromPlan(c)));
    useBtn.textContent = isRelay ? "✓ Relay queued" : "✓ Arc queued";
    useBtn.disabled = true;
    if (multiStatusEl) {
      multiStatusEl.textContent = isRelay
        ? `Queued ${arc.length} smash cut(s) (${total.toFixed(1)}s). Send to timeline below.`
        : `Queued ${arc.length}-beat arc (~${Math.round(total)}s).`;
    }
  };
  head.appendChild(title);
  head.appendChild(useBtn);
  card.appendChild(head);
  const list = document.createElement("ol");
  list.style.cssText = "margin:10px 0 0;padding-left:20px;font-size:.8rem;color:#a8b0c0";
  arc.forEach((c) => {
    const li = document.createElement("li");
    const role = (c.arc_role || "beat").replace(/_/g, " ");
    const label = c.source_label || c.source_filename || String(c.source_job_id || "").slice(0, 8);
    li.innerHTML = `<strong style="text-transform:capitalize;color:#93c5fd">${escHtml(role)}</strong>`
      + ` · ${escHtml(label)} · ${Number(c.start_time).toFixed(1)}s–${Number(c.end_time).toFixed(1)}s`
      + (c.hook_quote ? `<div style="opacity:.85">“${escHtml(c.hook_quote)}”</div>` : "");
    list.appendChild(li);
  });
  card.appendChild(list);
  multiArcEl.appendChild(card);
}

function renderMultiInterviewThemes(themes) {
  if (!multiThemesEl) return;
  multiThemesEl.innerHTML = "";
  if (!themes || !themes.length) {
    if (!_multiLastPlan || !(_multiLastPlan.arc || []).length) {
      multiThemesEl.innerHTML = `<p class="muted" style="font-size:.84rem">No shared themes found. Try more interviews or a broader topic set.</p>`;
    }
    return;
  }
  const browse = document.createElement("p");
  browse.className = "muted";
  browse.style.cssText = "font-size:.8rem;margin:0 0 6px";
  browse.textContent = "Browse themes (optional) — add individual question clusters:";
  multiThemesEl.appendChild(browse);
  themes.forEach((th, idx) => {
    const card = document.createElement("div");
    card.style.cssText = "padding:12px;background:#12151f;border:1px solid #2a2f3a;border-radius:10px";
    const head = document.createElement("div");
    head.style.cssText = "display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;align-items:flex-start";
    const title = document.createElement("div");
    title.innerHTML = `<strong>${escHtml(th.theme || ("Theme " + (idx + 1)))}</strong>`
      + (th.question ? `<div class="muted" style="font-size:.78rem;margin-top:4px">${escHtml(th.question)}</div>` : "");
    const addBtn = document.createElement("button");
    addBtn.className = "btn btn-secondary";
    addBtn.type = "button";
    addBtn.textContent = `＋ Add ${ (th.clips || []).length } clip(s) to queue`;
    addBtn.onclick = () => {
      (th.clips || []).forEach((c) => {
        addToCompileQueue(_queueClipFromPlan(c, { theme: th.theme || "" }));
      });
      addBtn.textContent = "✓ Added";
      addBtn.disabled = true;
      if (multiStatusEl) multiStatusEl.textContent = `Queued theme “${th.theme || ""}”.`;
    };
    head.appendChild(title);
    head.appendChild(addBtn);
    card.appendChild(head);
    const list = document.createElement("ul");
    list.style.cssText = "margin:10px 0 0;padding-left:18px;font-size:.8rem;color:#a8b0c0";
    (th.clips || []).forEach((c) => {
      const li = document.createElement("li");
      const fname = c.source_label || c.source_filename || String(c.source_job_id || "").slice(0, 8);
      li.textContent = `${fname}: ${Number(c.start_time).toFixed(1)}s–${Number(c.end_time).toFixed(1)}s`
        + (c.hook_quote ? ` — “${c.hook_quote}”` : "");
      list.appendChild(li);
    });
    card.appendChild(list);
    multiThemesEl.appendChild(card);
  });
}

function escHtml(s) {
  return String(s || "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[ch]));
}

async function runMultiInterviewPlan(opts) {
  opts = opts || {};
  const relay = opts.mode === "relay";
  const ids = Array.from(document.querySelectorAll(".multi-interview-job:checked")).map((el) => el.value);
  // A relay needs one long interview with several speakers, or several
  // clips. An arc needs at least two interviews to cross between.
  const need = relay ? 1 : 2;
  if (ids.length < need) {
    alert(relay
      ? "Select at least 1 transcribed interview."
      : "Select at least 2 transcribed interviews.");
    return;
  }
  const planBtn = $("multiInterviewPlanBtn");
  const regenBtn = $("multiInterviewRegenBtn");
  if (planBtn) planBtn.disabled = true;
  if (regenBtn) regenBtn.disabled = true;
  const goal = multiGoalEl ? Number(multiGoalEl.value) || 90 : 90;
  if (multiStatusEl) {
    multiStatusEl.textContent = relay
      ? "Finding the one-word answers…"
      : (opts.regenerate ? "Regenerating arc (new beats)…"
                         : "Planning story arc with Gemini…");
  }
  try {
    const body = {
      job_ids: ids,
      format: "interview",
      goal_sec: goal,
    };
    if (relay) body.mode = "relay";
    if (opts.regenerate && _multiAvoidFingerprints.length) {
      body.avoid_fingerprints = _multiAvoidFingerprints.slice(-6);
    }
    const res = await fetch("/multi-interview/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    _multiLastPlan = data;
    if (data.fingerprint) {
      _multiAvoidFingerprints.push(data.fingerprint);
      if (_multiAvoidFingerprints.length > 8) _multiAvoidFingerprints.shift();
    }
    renderMultiInterviewArc(data);
    renderMultiInterviewThemes(data.themes || []);
    if (relay) {
      if (multiStatusEl) {
        const n = (data.arc || []).length;
        multiStatusEl.textContent = n
          ? `Relay ready · ${n} smash cut(s) · ${(data.arc_total_s || 0).toFixed(1)}s`
            + ` · from ${data.candidates || 0} anchor(s) · pad ${data.pad_s}s`
          : "No anchors found.";
      }
      return;
    }
    if (multiStatusEl) {
      const arcN = (data.arc || []).length;
      multiStatusEl.textContent = arcN
        ? `Arc ready · ${arcN} beat(s) · ~${Math.round(data.arc_total_s || 0)}s`
          + (data.theme_count ? ` · ${data.theme_count} theme(s)` : "")
        : `Found ${data.theme_count || 0} theme(s), ${data.clip_count || 0} clip(s).`;
    }
  } catch (e) {
    if (multiStatusEl) multiStatusEl.textContent = "Error: " + e.message;
    alert("Multi-interview plan failed: " + e.message);
  } finally {
    if (planBtn) planBtn.disabled = false;
    if (regenBtn) regenBtn.disabled = !_multiLastPlan;
  }
}

const multiRefreshBtn = $("multiInterviewRefreshBtn");
if (multiRefreshBtn) {
  multiRefreshBtn.onclick = async () => {
    await refreshJobsList();
    renderMultiInterviewJobs();
  };
}
const multiPlanBtn = $("multiInterviewPlanBtn");
if (multiPlanBtn) {
  multiPlanBtn.onclick = () => runMultiInterviewPlan({ regenerate: false });
}
const multiRelayBtn = $("multiInterviewRelayBtn");
if (multiRelayBtn) {
  multiRelayBtn.onclick = () => runMultiInterviewPlan({ mode: "relay" });
}
const multiRegenBtn = $("multiInterviewRegenBtn");
if (multiRegenBtn) {
  multiRegenBtn.onclick = () => runMultiInterviewPlan({ regenerate: true });
}

renderMultiInterviewJobs();
// Keep the checklist fresh when the jobs list refreshes.
const _origRefreshJobsList = refreshJobsList;
refreshJobsList = async function () {
  const r = await _origRefreshJobsList.apply(this, arguments);
  try { renderMultiInterviewJobs(); } catch (e) { /* ignore */ }
  try { _deliverPendingTemplate(); } catch (e) { /* ignore */ }
  try { if (typeof renderRecapImport === "function") renderRecapImport(); } catch (e) { /* ignore */ }
  try { if (typeof renderRecapScenes === "function") renderRecapScenes(); } catch (e) { /* ignore */ }
  return r;
};

// ---- Recap Reel (event / space montage template) ----
// Scenes are capped (5); SOURCES ARE NOT. A scene splits its beats evenly
// between every source assigned to it, so one long video can't swallow it.
const RECAP_MAX_SCENES = 5;
let _recapScenes = [];
let _recapAssets = [];
let _recapFlashKeys = [];      // "asset:ID" stills sent straight to the opener
let _recapTraySel = new Set(); // tray selection (keys)
let _recapTrayAnchor = -1;     // shift-click range anchor
let _recapShowAssigned = false;
let _recapShowLibrary = false; // false = only this recap's imports
let _recapImportRows = [];     // [{name, pct, status, error}]

/** Batch id tagging this recap's imports, so 50 event files don't get lost
 *  in the shared asset library alongside B-roll and AI photos. Reuses the
 *  existing asset `project_id` field, which /list-assets already filters on. */
function _recapBatchId() {
  let id = "";
  try { id = localStorage.getItem("recapBatchId") || ""; } catch (e) { id = ""; }
  if (!/^[a-f0-9]{32}$/.test(id)) {
    id = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()))
      .replace(/[^a-f0-9]/g, "").padEnd(32, "0").slice(0, 32);
    try { localStorage.setItem("recapBatchId", id); } catch (e) { /* ignore */ }
  }
  return id;
}

function _recapNewBatch() {
  if (!confirm("Start a fresh import batch? Media already imported stays on the server — it just moves out of this tray.")) return;
  try { localStorage.removeItem("recapBatchId"); } catch (e) { /* ignore */ }
  _recapBatchId();
  _recapImportRows = [];
  _recapTraySel.clear();
  _recapFlashKeys = [];
  _recapScenes.forEach((sc) => { sc.sourceKeys = []; });
  _recapLoadAssets().then(() => { renderRecapImport(); renderRecapScenes(); });
}

/** Event footage often has no transcript — any job with a video file is fair game. */
function _jobReadyForRecap(j) {
  if (!j || !j.job_id) return false;
  if (j.video_available === true) return true;
  if (j.video_available === false) return false;
  return _jobReadyForMulti(j);
}

function _recapNewScene(n) {
  return {
    id: "scene_" + Date.now().toString(36) + "_" + n,
    name: "Scene " + n,
    target_sec: 10,
    sourceKeys: [], // "job:ID" | "asset:ID"
  };
}

function _recapEnsureScenes() {
  if (!_recapScenes.length) {
    _recapScenes = [_recapNewScene(1), _recapNewScene(2)];
  }
}

async function _recapLoadAssets() {
  try {
    if (typeof refreshJobsList === "function") {
      try { await refreshJobsList(); } catch (e) { /* best-effort */ }
    }
    const res = await fetch("/list-assets?project_id=" + encodeURIComponent(_recapBatchId()));
    const data = await res.json();
    _recapAssets = (data.assets || []).filter((a) => {
      if (!a || !(a.kind === "image" || a.kind === "video" || a.kind === "gif")) return false;
      // Default view is THIS recap's import batch. The whole library is one
      // toggle away for reusing a logo / photo from earlier work.
      return _recapShowLibrary ? true : !!a.in_project;
    });
  } catch (e) {
    _recapAssets = [];
  }
}

/** Every usable source, transcribed job or bulk-imported asset, one shape. */
function _recapAllItems() {
  const items = [];
  Object.values(jobsById || {}).filter(_jobReadyForRecap).forEach((j) => {
    items.push({
      key: "job:" + j.job_id,
      kind: "video",
      label: j.filename || j.job_id.slice(0, 8),
      thumb: null,
      transcribed: true,
    });
  });
  (_recapAssets || []).forEach((a) => {
    items.push({
      key: "asset:" + a.asset_id,
      kind: a.kind === "video" ? "video" : "image",
      label: a.filename || a.asset_id.slice(0, 8),
      thumb: "/asset-thumb/" + a.asset_id,
      transcribed: false,
    });
  });
  return items;
}

/** key -> where it's assigned ("Flash" | scene name), or null. */
function _recapAssignmentMap() {
  const map = new Map();
  _recapFlashKeys.forEach((k) => map.set(k, "⚡ Flash"));
  _recapScenes.forEach((sc, i) => {
    (sc.sourceKeys || []).forEach((k) => map.set(k, sc.name || "Scene " + (i + 1)));
  });
  return map;
}

function _recapUnassign(key) {
  _recapFlashKeys = _recapFlashKeys.filter((k) => k !== key);
  _recapScenes.forEach((sc) => {
    sc.sourceKeys = (sc.sourceKeys || []).filter((k) => k !== key);
  });
}

/** Move the tray selection into a scene index, or "flash". */
function _recapAssignSelection(target) {
  if (!_recapTraySel.size) {
    alert("Select media in the tray first (click, or shift-click for a range).");
    return;
  }
  _recapEnsureScenes();
  const keys = Array.from(_recapTraySel);
  if (target === "flash") {
    const skipped = keys.filter((k) => {
      const it = _recapAllItems().find((x) => x.key === k);
      return !it || it.kind !== "image" || !k.startsWith("asset:");
    });
    keys.forEach((k) => {
      const it = _recapAllItems().find((x) => x.key === k);
      if (!it || it.kind !== "image" || !k.startsWith("asset:")) return;
      _recapUnassign(k);
      _recapFlashKeys.push(k);
    });
    if (skipped.length) {
      alert(
        skipped.length + " item(s) skipped — the Photo Flash opener takes photos only. " +
        "Video goes in a scene (tick “Include stills from videos” to pull frames from it)."
      );
    }
  } else {
    const sc = _recapScenes[target];
    if (!sc) return;
    const set = new Set(sc.sourceKeys || []);
    keys.forEach((k) => { _recapUnassign(k); set.add(k); });
    sc.sourceKeys = Array.from(set);
  }
  _recapTraySel.clear();
  _recapTrayAnchor = -1;
  renderRecapImport();
  renderRecapScenes();
}

// ---- Bulk import: chunked, resumable, NO transcription ----
async function recapImportFiles(fileList) {
  const files = Array.from(fileList || []);
  if (!files.length) return;
  const startIdx = _recapImportRows.length;
  files.forEach((f) => _recapImportRows.push({ name: f.name, pct: 0, status: "queued" }));
  renderRecapImport();

  let cursor = 0;
  const CONCURRENCY = 3;
  const worker = async () => {
    while (cursor < files.length) {
      const i = cursor++;
      const file = files[i];
      const row = _recapImportRows[startIdx + i];
      row.status = "uploading";
      try {
        await _uploadChunked(file, false, (frac) => {
          row.pct = Math.round(frac * 100);
          renderRecapImport();
        }, { intent: "recap_asset", projectId: _recapBatchId() });
        row.pct = 100;
        row.status = "done";
      } catch (e) {
        row.status = "error";
        row.error = (e && e.message) || String(e);
      }
      renderRecapImport();
    }
  };
  await Promise.all(Array.from({ length: Math.min(CONCURRENCY, files.length) }, worker));
  await _recapLoadAssets();
  renderRecapImport();
  renderRecapScenes();
}

/** Repaint selection state without rebuilding the tray (keeps scroll + speed). */
function _recapSyncTraySelection() {
  const host = $("recapImportBody");
  if (!host) return;
  host.querySelectorAll("[data-recap-key]").forEach((tile) => {
    tile.style.borderColor = _recapTraySel.has(tile.dataset.recapKey) ? "#f59e0b" : "#2a2f3a";
  });
  const lab = host.querySelector("[data-recap-sendlabel]");
  if (lab) {
    lab.textContent = _recapTraySel.size
      ? `Send ${_recapTraySel.size} selected \u2192`
      : "Select media, then send \u2192";
  }
  host.querySelectorAll("[data-recap-assign]").forEach((b) => {
    b.disabled = !_recapTraySel.size;
  });
  const selAll = host.querySelector("[data-recap-selectall]");
  if (selAll) {
    const total = host.querySelectorAll("[data-recap-key]").length;
    selAll.textContent = (_recapTraySel.size === total && total) ? "Clear selection" : "Select all";
  }
}

function renderRecapImport() {
  const host = $("recapImportBody");
  if (!host) return;
  // Preserve where the user was scrolled when a rebuild IS necessary
  // (assignment, import, filter change).
  const prevGrid = host.querySelector("[data-recap-grid]");
  const prevScroll = prevGrid ? prevGrid.scrollTop : 0;
  host.innerHTML = "";

  // Upload progress rows (only while something is in flight / recently failed)
  const active = _recapImportRows.filter((r) => r.status !== "done");
  if (_recapImportRows.length) {
    const done = _recapImportRows.filter((r) => r.status === "done").length;
    const bar = document.createElement("div");
    bar.style.cssText = "margin-bottom:8px;font-size:.76rem";
    bar.innerHTML = `<span class="muted">Imported ${done}/${_recapImportRows.length}</span>`;
    host.appendChild(bar);
    active.slice(0, 8).forEach((r) => {
      const row = document.createElement("div");
      row.style.cssText = "display:flex;align-items:center;gap:8px;font-size:.74rem;margin-bottom:3px";
      const nm = document.createElement("span");
      nm.style.cssText = "flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#c8cdd3";
      nm.textContent = r.name;
      const st = document.createElement("span");
      st.className = "muted";
      st.textContent = r.status === "error" ? ("✕ " + (r.error || "failed")) : (r.pct + "%");
      if (r.status === "error") st.style.color = "#f87171";
      row.appendChild(nm);
      row.appendChild(st);
      host.appendChild(row);
    });
  }

  // Tray
  const items = _recapAllItems();
  const assigned = _recapAssignmentMap();
  const shown = _recapShowAssigned ? items : items.filter((it) => !assigned.has(it.key));
  const head = document.createElement("div");
  head.style.cssText = "display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:6px 0";
  head.innerHTML =
    `<strong style="font-size:.84rem;color:#fbbf24">` +
    (_recapShowAssigned ? "All media" : "Unassigned") +
    ` (${shown.length})</strong>`;
  const selAll = document.createElement("button");
  selAll.type = "button";
  selAll.className = "btn btn-secondary btn-sm";
  selAll.style.cssText = "font-size:.72rem;padding:3px 8px";
  selAll.dataset.recapSelectall = "1";
  selAll.textContent = _recapTraySel.size === shown.length && shown.length ? "Clear selection" : "Select all";
  selAll.onclick = () => {
    if (_recapTraySel.size === shown.length && shown.length) _recapTraySel.clear();
    else shown.forEach((it) => _recapTraySel.add(it.key));
    _recapSyncTraySelection();
  };
  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "btn btn-secondary btn-sm";
  toggle.style.cssText = "font-size:.72rem;padding:3px 8px";
  toggle.textContent = _recapShowAssigned ? "Hide assigned" : "Show assigned";
  toggle.onclick = () => { _recapShowAssigned = !_recapShowAssigned; renderRecapImport(); };
  const libBtn = document.createElement("button");
  libBtn.type = "button";
  libBtn.className = "btn btn-secondary btn-sm";
  libBtn.style.cssText = "font-size:.72rem;padding:3px 8px";
  libBtn.textContent = _recapShowLibrary ? "This recap only" : "Whole library";
  libBtn.title = "Switch between just this recap's imports and every asset on the server.";
  libBtn.onclick = async () => {
    _recapShowLibrary = !_recapShowLibrary;
    await _recapLoadAssets();
    renderRecapImport();
  };
  const newBatch = document.createElement("button");
  newBatch.type = "button";
  newBatch.className = "btn btn-secondary btn-sm";
  newBatch.style.cssText = "font-size:.72rem;padding:3px 8px";
  newBatch.textContent = "New recap";
  newBatch.title = "Clear the tray and scene assignments to start a different event recap.";
  newBatch.onclick = () => _recapNewBatch();
  head.appendChild(selAll);
  head.appendChild(toggle);
  head.appendChild(libBtn);
  head.appendChild(newBatch);
  host.appendChild(head);

  if (!shown.length) {
    const empty = document.createElement("div");
    empty.className = "muted";
    empty.style.fontSize = ".78rem";
    empty.textContent = items.length
      ? "Everything is assigned. “Show assigned” to move things around."
      : "Drop photos and videos above — they import without transcription.";
    host.appendChild(empty);
  } else {
    const grid = document.createElement("div");
    grid.dataset.recapGrid = "1";
    grid.style.cssText =
      "display:grid;grid-template-columns:repeat(auto-fill,minmax(84px,1fr));gap:6px;max-height:220px;overflow:auto;padding:2px";
    shown.forEach((it, i) => {
      const tile = document.createElement("button");
      tile.type = "button";
      const sel = _recapTraySel.has(it.key);
      const where = assigned.get(it.key);
      tile.style.cssText =
        "position:relative;padding:0;height:64px;border-radius:8px;overflow:hidden;cursor:pointer;" +
        "background:#1a1e2a;border:2px solid " + (sel ? "#f59e0b" : "#2a2f3a") + ";";
      tile.title = it.label + (where ? ` — in ${where}` : "");
      if (it.thumb) {
        const img = document.createElement("img");
        img.src = it.thumb;
        img.loading = "lazy";
        img.style.cssText = "width:100%;height:100%;object-fit:cover;display:block";
        img.onerror = () => { img.remove(); };
        tile.appendChild(img);
      }
      const cap = document.createElement("span");
      cap.style.cssText =
        "position:absolute;left:0;right:0;bottom:0;padding:2px 4px;font-size:.62rem;line-height:1.2;" +
        "background:rgba(10,12,18,.82);color:#c8cdd3;overflow:hidden;text-overflow:ellipsis;white-space:nowrap";
      cap.textContent = (it.kind === "video" ? "🎬 " : "🖼 ") + it.label;
      tile.appendChild(cap);
      if (where) {
        const badge = document.createElement("span");
        badge.style.cssText =
          "position:absolute;top:2px;right:2px;padding:1px 4px;border-radius:5px;font-size:.6rem;" +
          "background:rgba(245,158,11,.9);color:#1a1206;font-weight:600";
        badge.textContent = where.replace("⚡ ", "⚡");
        tile.appendChild(badge);
      }
      tile.dataset.recapKey = it.key;
      tile.onclick = (ev) => {
        if (ev.shiftKey && _recapTrayAnchor >= 0) {
          const [a, b] = [_recapTrayAnchor, i].sort((x, y) => x - y);
          for (let k = a; k <= b; k++) _recapTraySel.add(shown[k].key);
        } else {
          if (_recapTraySel.has(it.key)) _recapTraySel.delete(it.key);
          else _recapTraySel.add(it.key);
          _recapTrayAnchor = i;
        }
        // Restyle in place — never re-render, or the grid jumps to the top.
        _recapSyncTraySelection();
      };
      grid.appendChild(tile);
    });
    host.appendChild(grid);
    // Restore scroll after the rebuild so the view doesn't jump.
    if (prevScroll) grid.scrollTop = prevScroll;
  }

  // Assignment buttons
  const actions = document.createElement("div");
  actions.style.cssText = "display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:8px";
  const lab = document.createElement("span");
  lab.className = "muted";
  lab.style.fontSize = ".76rem";
  lab.dataset.recapSendlabel = "1";
  lab.textContent = _recapTraySel.size ? `Send ${_recapTraySel.size} selected →` : "Select media, then send →";
  actions.appendChild(lab);
  _recapEnsureScenes();
  _recapScenes.forEach((sc, i) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "btn btn-secondary btn-sm";
    b.style.cssText = "font-size:.72rem;padding:3px 8px";
    b.textContent = sc.name || "Scene " + (i + 1);
    b.dataset.recapAssign = "1";
    b.disabled = !_recapTraySel.size;
    b.onclick = () => _recapAssignSelection(i);
    actions.appendChild(b);
  });
  const fb = document.createElement("button");
  fb.type = "button";
  fb.className = "btn btn-secondary btn-sm";
  fb.style.cssText = "font-size:.72rem;padding:3px 8px;border-color:#f59e0b;color:#fbbf24";
  fb.textContent = "⚡ Photo Flash";
  fb.dataset.recapAssign = "1";
  fb.disabled = !_recapTraySel.size;
  fb.title = "Photos only — these become the stills the camera shutter fires over.";
  fb.onclick = () => _recapAssignSelection("flash");
  actions.appendChild(fb);
  host.appendChild(actions);

  // Flash pool summary
  const flashLine = document.createElement("div");
  flashLine.className = "muted";
  flashLine.style.cssText = "font-size:.74rem;margin-top:6px";
  flashLine.textContent = _recapFlashKeys.length
    ? `⚡ Photo Flash pool: ${_recapFlashKeys.length} photo(s) assigned.`
    : "⚡ Photo Flash pool is empty — it will fall back to photos you put in scenes.";
  host.appendChild(flashLine);
}

/** Repaint one scene card's beat math in place (no DOM rebuild, no focus loss). */
function _recapPaintSceneMath(sc, el) {
  if (!el) return;
  const hang = parseFloat(($("recapHangSec") && $("recapHangSec").value) || "1") || 1;
  const known = new Set(_recapAllItems().map((it) => it.key));
  const keys = (sc.sourceKeys || []).filter((k) => known.has(k));
  const target = Number.isFinite(Number(sc.target_sec)) ? Number(sc.target_sec) : 10;
  if (target < 2 || target > 120) {
    el.innerHTML = `<span style="color:#fbbf24">Scene length must be 2–120s.</span>`;
    return;
  }
  const n = Math.max(1, Math.round(target / hang));
  if (!keys.length) {
    el.innerHTML = `<span style="color:#f87171">No media assigned</span> — ${n} beats waiting.`;
    return;
  }
  if (keys.length > n) {
    const dropped = keys.length - n;
    el.innerHTML =
      `${keys.length} sources · ${n} beats (${target}s ÷ ${hang}s hang) · ` +
      `<strong style="color:#fbbf24">${n} appear, 1 beat each — ${dropped} won’t fit.</strong> ` +
      `Lower Hang or raise scene length to include them.`;
    return;
  }
  const per = Math.floor(n / keys.length);
  const rem = n % keys.length;
  const spread = rem ? `${per}–${per + 1}` : String(per);
  el.innerHTML =
    `${keys.length} sources · ${n} beats (${target}s ÷ ${hang}s hang) · ` +
    `<strong style="color:#4ade80">all ${keys.length} appear, ${spread} beat(s) each.</strong>`;
}

function renderRecapScenes() {
  const host = $("recapScenes");
  if (!host) return;
  _recapEnsureScenes();
  host.innerHTML = "";
  const items = _recapAllItems();
  const byKey = new Map(items.map((it) => [it.key, it]));
  const hang = parseFloat(($("recapHangSec") && $("recapHangSec").value) || "1") || 1;

  _recapScenes.forEach((sc, idx) => {
    const card = document.createElement("div");
    card.style.cssText = "padding:12px;background:#12151f;border:1px solid #2a2f3a;border-radius:10px;";

    const head = document.createElement("div");
    head.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px";
    const nameInp = document.createElement("input");
    nameInp.type = "text";
    nameInp.value = sc.name || ("Scene " + (idx + 1));
    nameInp.maxLength = 60;
    nameInp.style.cssText = "flex:1;min-width:120px;padding:6px 8px;background:#1a1e2a;border:1px solid #2a2f3a;color:#e8eaee;border-radius:8px;font-size:.86rem";
    nameInp.oninput = () => { sc.name = nameInp.value; };
    // Rebuild the tray's "send to scene" buttons on blur, not per keystroke.
    nameInp.onblur = () => renderRecapImport();
    const durLab = document.createElement("label");
    durLab.className = "muted";
    durLab.style.cssText = "font-size:.8rem;display:flex;align-items:center;gap:6px";
    durLab.textContent = "Scene length";
    const durInp = document.createElement("input");
    durInp.type = "number";
    durInp.min = "2";
    durInp.max = "120";
    durInp.step = "1";
    durInp.value = String(sc.target_sec || 10);
    durInp.title = "Total seconds this scene covers. Raise Hang (top) to make each cut longer — this field alone only adds more cuts.";
    durInp.style.cssText = "width:64px;padding:4px 6px;background:#1a1e2a;border:1px solid #2a2f3a;color:#e8eaee;border-radius:6px";
    durInp.oninput = () => {
      // Do NOT clamp mid-typing: rewriting the field's value while the user
      // is between keystrokes fights the caret. Clamp on blur instead.
      const v = parseFloat(durInp.value);
      sc.target_sec = Number.isFinite(v) ? v : sc.target_sec;
      _recapPaintSceneMath(sc, mathEl);
    };
    durInp.onblur = () => {
      const v = parseFloat(durInp.value);
      sc.target_sec = Number.isFinite(v) ? Math.max(2, Math.min(120, v)) : 10;
      durInp.value = String(sc.target_sec);
      _recapPaintSceneMath(sc, mathEl);
    };
    const sec = document.createElement("span");
    sec.className = "muted";
    sec.style.fontSize = ".8rem";
    sec.textContent = "s total";
    const rm = document.createElement("button");
    rm.type = "button";
    rm.className = "btn btn-secondary btn-sm";
    rm.textContent = "Remove";
    rm.disabled = _recapScenes.length <= 1;
    rm.onclick = () => {
      if (_recapScenes.length <= 1) return;
      _recapScenes.splice(idx, 1);
      renderRecapScenes();
      renderRecapImport();
    };
    head.appendChild(nameInp);
    durLab.appendChild(durInp);
    head.appendChild(durLab);
    head.appendChild(sec);
    head.appendChild(rm);
    card.appendChild(head);

    // Sources on this scene that still resolve to real media.
    const keys = (sc.sourceKeys || []).filter((k) => byKey.has(k));

    // ---- Live beat math: what this scene will actually produce ----
    const mathEl = document.createElement("div");
    mathEl.style.cssText = "font-size:.74rem;margin-bottom:8px;color:#94a3b8";
    _recapPaintSceneMath(sc, mathEl);
    card.appendChild(mathEl);

    // ---- Assigned media chips ----
    const media = document.createElement("div");
    media.style.cssText = "display:flex;flex-wrap:wrap;gap:4px;max-height:120px;overflow:auto";
    if (!keys.length) {
      media.innerHTML = `<span class="muted" style="font-size:.76rem">Select media in the tray above and send it here.</span>`;
    }
    keys.forEach((k) => {
      const it = byKey.get(k);
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "btn btn-secondary btn-sm";
      chip.style.cssText = "font-size:.7rem;padding:3px 7px";
      chip.textContent = (it.kind === "video" ? "🎬 " : "🖼 ") + it.label.slice(0, 28) + " ✕";
      chip.title = "Remove from this scene";
      chip.onclick = () => {
        sc.sourceKeys = (sc.sourceKeys || []).filter((x) => x !== k);
        renderRecapScenes();
        renderRecapImport();
      };
      media.appendChild(chip);
    });
    card.appendChild(media);
    host.appendChild(card);
  });
}

function _recapCollectPayload() {
  _recapEnsureScenes();
  const scenes = [];
  _recapScenes.forEach((sc) => {
    const sources = [];
    (sc.sourceKeys || []).forEach((key) => {
      if (key.startsWith("job:")) sources.push({ job_id: key.slice(4) });
      else if (key.startsWith("asset:")) sources.push({ asset_id: key.slice(6) });
    });
    if (!sources.length) return;
    scenes.push({
      id: sc.id,
      name: sc.name || "Scene",
      target_sec: Math.max(2, Math.min(120, Number(sc.target_sec) || 10)),
      sources,
    });
  });
  const flashOn = !!($("recapFlashEnabled") && $("recapFlashEnabled").checked);
  return {
    label: ($("recapLabel") && $("recapLabel").value.trim()) || "Recap Reel",
    canvas: ($("recapCanvas") && $("recapCanvas").value) || "9x16",
    hang_sec: parseFloat(($("recapHangSec") && $("recapHangSec").value) || "1") || 1,
    photo_flash: {
      enabled: flashOn,
      duration_sec: parseFloat(($("recapFlashDur") && $("recapFlashDur").value) || "3") || 3,
      count: parseInt(($("recapFlashCount") && $("recapFlashCount").value) || "12", 10) || 12,
      include_video_stills: !($("recapFlashVideoStills") && !$("recapFlashVideoStills").checked),
      // The camera shutter sound. Fires over the Photo Flash stills only —
      // it is not a scene effect.
      shutter_sfx: !($("recapFlashShutter") && !$("recapFlashShutter").checked),
      sources: _recapFlashKeys
        .filter((k) => k.startsWith("asset:"))
        .map((k) => ({ asset_id: k.slice(6) })),
    },
    scenes,
  };
}

/** Keep the shutter box honest: it can only do anything when Flash is on. */
function _recapSyncShutterGate() {
  const flash = $("recapFlashEnabled");
  const shutter = $("recapFlashShutter");
  const label = $("recapShutterLabel");
  const hint = $("recapShutterHint");
  if (!flash || !shutter) return;
  const on = !!flash.checked;
  shutter.disabled = !on;
  if (label) label.style.opacity = on ? "1" : ".45";
  if (hint) hint.textContent = on ? "" : "— enable Photo Flash to use";
}

async function runRecapApply() {
  const status = $("recapStatus");
  const btn = $("recapApplyBtn");
  const payload = _recapCollectPayload();
  if (!payload.scenes.length) {
    alert("Assign media to at least one scene first.");
    return;
  }
  if (btn) btn.disabled = true;
  if (status) status.textContent = "Planning evenly split beats…";
  try {
    const res = await fetch("/recap-reel/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.error) {
      throw new Error((data && data.error) || ("HTTP " + res.status));
    }
    if (!data.seedTimeline || !data.seedTimeline.tracks || !(data.seedTimeline.tracks.main || []).length) {
      throw new Error("Plan returned no clips.");
    }
    if (typeof window.openTimelineEditor !== "function") {
      throw new Error("Timeline still loading — try again in a second.");
    }
    if (status) status.textContent = "Plan ready — review it.";
    const go = await showRecapPreview(data, payload);
    if (!go) {
      if (status) status.textContent = "Cancelled — nothing sent to the Timeline.";
      return;
    }
    await window.openTimelineEditor(null, {
      seedTimeline: data.seedTimeline,
      newProject: true,
      label: data.label || payload.label,
      canvas: payload.canvas,
    });
    if (typeof window.unifyTimelineColorGrades === "function") {
      try { window.unifyTimelineColorGrades(); } catch (e) { /* optional */ }
    }
    const st = data.stats || {};
    let msg = `Seeded ${st.clip_count || 0} beats (~${st.total_sec || "?"}s)`;
    if (st.hang_sec) msg += ` · hang ${st.hang_sec}s`;
    if (st.flash_count) msg += ` · flash ${st.flash_count} stills`;
    if (payload.photo_flash.enabled && payload.photo_flash.shutter_sfx) {
      const gotShutter = (data.seedTimeline.tracks.music || []).some(
        (m) => m.source === "recap_shutter");
      msg += gotShutter ? " · 🔊 shutter" : " · ⚠ no shutter";
    }
    if (status) {
      status.textContent = msg;
      // Surface EVERY warning, not just the first — a scene warning used to
      // bury "shutter sound could not be generated" and it read as silence
      // with no explanation.
      const warn = $("recapWarnings");
      if (warn) {
        warn.innerHTML = "";
        (data.warnings || []).forEach((w) => {
          const li = document.createElement("div");
          li.style.cssText = "font-size:.76rem;color:#fbbf24;margin-top:3px";
          li.textContent = "⚠ " + w;
          warn.appendChild(li);
        });
      }
      if ((data.warnings || []).length) console.warn("[recap]", data.warnings);
    }
    if (typeof setActiveTab === "function") setActiveTab("editor");
  } catch (e) {
    if (status) status.textContent = "Recap failed: " + (e.message || e);
    alert("Recap Reel failed: " + (e.message || e));
  } finally {
    if (btn) btn.disabled = false;
  }
}

/** Local HTML escape — `esc` lives in timeline.js's scope, not this one. */
function _recapEsc(v) {
  return String(v == null ? "" : v).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[ch]));
}

/** Review popup: storyboard + beat math + audible shutter, before committing. */
function showRecapPreview(data, payload) {
  return new Promise((resolve) => {
    const seed = data.seedTimeline || {};
    const tracks = seed.tracks || {};
    const main = tracks.main || [];
    const music = tracks.music || [];
    const st = data.stats || {};
    const recap = seed.recap || {};

    const back = document.createElement("div");
    back.style.cssText =
      "position:fixed;inset:0;background:rgba(6,8,12,.82);z-index:9999;display:flex;" +
      "align-items:center;justify-content:center;padding:20px";
    const box = document.createElement("div");
    box.style.cssText =
      "background:#12151f;border:1px solid #2a2f3a;border-radius:14px;max-width:900px;width:100%;" +
      "max-height:88vh;overflow:auto;padding:20px 22px;box-shadow:0 20px 60px rgba(0,0,0,.6)";

    const flash = main.filter((c) => c.arc_role === "flash");
    const scene = main.filter((c) => c.arc_role !== "flash");
    let html = `<h2 style="margin:0 0 4px">Preview — ${_recapEsc(data.label || "Recap Reel")}</h2>` +
      `<p class="muted" style="margin:0 0 14px;font-size:.84rem">` +
      `${st.clip_count || 0} beats · ~${st.total_sec || "?"}s · hang ${st.hang_sec || "?"}s` +
      (flash.length ? ` · ⚡ ${flash.length} flash stills` : "") +
      `</p>`;

    (data.warnings || []).forEach((w) => {
      html += `<div style="font-size:.78rem;color:#fbbf24;margin-bottom:4px">⚠ ${_recapEsc(w)}</div>`;
    });

    (recap.scenes || []).forEach((sc) => {
      const all = sc.used_source_count >= sc.source_count;
      html += `<div style="font-size:.78rem;color:#94a3b8;margin-top:8px">` +
        `<strong style="color:#e8eaee">${_recapEsc(sc.name)}</strong> — ${sc.beat_count} beats from ` +
        `${sc.used_source_count}/${sc.source_count} sources, ${sc.beats_per_source} each ` +
        (all ? `<span style="color:#4ade80">(all appear)</span>`
             : `<span style="color:#fbbf24">(${sc.source_count - sc.used_source_count} won\u2019t fit)</span>`) +
        `</div>`;
    });

    html += `<div style="margin-top:14px;font-size:.78rem;color:#c8cdd3">Shot order</div>`;
    html += `<div id="recapPvStrip" style="display:flex;gap:4px;overflow-x:auto;padding:8px 2px;margin-bottom:6px"></div>`;
    if (music.length) {
      html += `<div style="margin-top:6px"><button type="button" id="recapPvAudio" class="btn btn-secondary btn-sm" ` +
        `style="font-size:.76rem">🔊 Hear the shutter bed</button> ` +
        `<span class="muted" style="font-size:.74rem">${flash.length} clicks over the opener</span></div>`;
    } else if (payload.photo_flash && payload.photo_flash.enabled && payload.photo_flash.shutter_sfx) {
      html += `<div style="margin-top:6px;font-size:.78rem;color:#f87171">⚠ Shutter was requested but no bed was produced.</div>`;
    }
    html += `<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:18px">` +
      `<button type="button" id="recapPvBack" class="btn btn-secondary">← Keep editing</button>` +
      `<button type="button" id="recapPvGo" class="btn btn-primary" ` +
      `style="background:linear-gradient(135deg,#f59e0b,#ea580c);color:#fff">Send to Timeline →</button></div>`;
    box.innerHTML = html;
    back.appendChild(box);
    document.body.appendChild(back);

    // Storyboard thumbnails in playback order.
    const strip = box.querySelector("#recapPvStrip");
    main.slice(0, 80).forEach((c, i) => {
      const cell = document.createElement("div");
      cell.style.cssText =
        "flex:0 0 auto;width:54px;height:74px;border-radius:6px;overflow:hidden;position:relative;" +
        "background:#1a1e2a;border:1px solid " + (c.arc_role === "flash" ? "#f59e0b" : "#2a2f3a");
      if (c.asset_id) {
        const img = document.createElement("img");
        img.src = "/asset-thumb/" + c.asset_id;
        img.loading = "lazy";
        img.style.cssText = "width:100%;height:100%;object-fit:cover";
        img.onerror = () => img.remove();
        cell.appendChild(img);
      } else {
        const t = document.createElement("div");
        t.style.cssText = "font-size:.6rem;color:#94a3b8;padding:4px;line-height:1.2";
        t.textContent = "🎬 " + String(c.source_label || "clip").slice(0, 14);
        cell.appendChild(t);
      }
      const n = document.createElement("span");
      n.style.cssText = "position:absolute;left:2px;bottom:2px;font-size:.58rem;color:#e8eaee;" +
        "background:rgba(8,10,16,.8);padding:0 3px;border-radius:3px";
      n.textContent = i + 1;
      cell.appendChild(n);
      cell.title = (c.arc_role === "flash" ? "Flash still " : "Beat ") + (i + 1) +
        " · " + (c.source_label || "");
      strip.appendChild(cell);
    });
    if (main.length > 80) {
      const more = document.createElement("div");
      more.className = "muted";
      more.style.cssText = "flex:0 0 auto;align-self:center;font-size:.72rem;padding:0 6px";
      more.textContent = `+${main.length - 80} more`;
      strip.appendChild(more);
    }

    let audio = null;
    const audioBtn = box.querySelector("#recapPvAudio");
    if (audioBtn && music[0] && music[0].asset_id) {
      audioBtn.onclick = () => {
        if (audio && !audio.paused) { audio.pause(); audioBtn.textContent = "🔊 Hear the shutter bed"; return; }
        audio = new Audio("/asset/" + music[0].asset_id);
        audio.play().catch(() => {});
        audioBtn.textContent = "⏹ Stop";
        audio.onended = () => { audioBtn.textContent = "🔊 Hear the shutter bed"; };
      };
    }

    const close = (val) => {
      try { if (audio) audio.pause(); } catch (e) {}
      back.remove();
      document.removeEventListener("keydown", onKey);
      resolve(val);
    };
    const onKey = (e) => { if (e.key === "Escape") close(false); };
    document.addEventListener("keydown", onKey);
    box.querySelector("#recapPvBack").onclick = () => close(false);
    box.querySelector("#recapPvGo").onclick = () => close(true);
    back.onclick = (e) => { if (e.target === back) close(false); };
  });
}

async function initRecapReelPanel() {
  if (!$("recapReelPanel")) return;
  _recapEnsureScenes();
  await _recapLoadAssets();
  renderRecapImport();
  renderRecapScenes();

  const addBtn = $("recapAddSceneBtn");
  if (addBtn) {
    addBtn.onclick = () => {
      if (_recapScenes.length >= RECAP_MAX_SCENES) {
        alert("Max " + RECAP_MAX_SCENES + " scenes.");
        return;
      }
      _recapScenes.push(_recapNewScene(_recapScenes.length + 1));
      renderRecapScenes();
      renderRecapImport();
    };
  }
  const refreshBtn = $("recapRefreshMediaBtn");
  if (refreshBtn) {
    refreshBtn.onclick = async () => {
      await _recapLoadAssets();
      renderRecapImport();
      renderRecapScenes();
    };
  }

  // ---- Bulk import drop zone ----
  const drop = $("recapDropZone");
  const picker = $("recapFilePicker");
  if (drop && picker) {
    drop.onclick = () => picker.click();
    picker.onchange = () => {
      recapImportFiles(picker.files);
      picker.value = "";
    };
    ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => {
      e.preventDefault();
      drop.style.borderColor = "#f59e0b";
      drop.style.background = "#1c1a12";
    }));
    ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => {
      e.preventDefault();
      drop.style.borderColor = "#2a2f3a";
      drop.style.background = "#12151f";
    }));
    drop.addEventListener("drop", (e) => {
      e.preventDefault();
      const dt = e.dataTransfer;
      if (dt && dt.files && dt.files.length) recapImportFiles(dt.files);
    });
  }

  const hangSel = $("recapHangSec");
  if (hangSel) hangSel.onchange = () => renderRecapScenes();


  const flashEn = $("recapFlashEnabled");
  if (flashEn) flashEn.onchange = () => _recapSyncShutterGate();
  _recapSyncShutterGate();

  const applyBtn = $("recapApplyBtn");
  if (applyBtn) applyBtn.onclick = () => runRecapApply();
  const fd = $("recapFlashDur");
  const fdv = $("recapFlashDurVal");
  if (fd) fd.oninput = () => { if (fdv) fdv.textContent = (parseFloat(fd.value) || 3).toFixed(1) + "s"; };
  const fc = $("recapFlashCount");
  const fcv = $("recapFlashCountVal");
  if (fc) fc.oninput = () => { if (fcv) fcv.textContent = String(parseInt(fc.value, 10) || 12); };
}

initRecapReelPanel();

// ---- Past compilations: list, load-back-into-queue, archive/unhide ----
const pastCompilesListEl = $("pastCompilesList");
const pastCompilesCountEl = $("pastCompilesCount");
const pastCompilesShowArchivedEl = $("pastCompilesShowArchived");

function _fmtCompileDate(ts) {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleString(undefined, {
    month: "short", day: "numeric",
    hour: "numeric", minute: "2-digit",
  });
}

async function setCompilationArchived(jobId, archived) {
  const res = await fetch(`/archive-compilation/${jobId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ archived: !!archived }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok || data.error) {
    throw new Error((data && data.error) || `HTTP ${res.status}`);
  }
  return data;
}

async function refreshPastCompiles() {
  if (!pastCompilesListEl) return;
  let comps = [];
  try {
    const res = await fetch("/list-compilations");
    const data = await res.json();
    comps = data.compilations || [];
  } catch (e) {
    pastCompilesListEl.innerHTML = `<div class="muted" style="padding:12px">Couldn't load: ${e.message}</div>`;
    return;
  }
  const showArchived = !!(pastCompilesShowArchivedEl && pastCompilesShowArchivedEl.checked);
  const archivedCount = comps.filter((c) => c.archived).length;
  const visible = comps.filter((c) => showArchived || !c.archived);
  if (pastCompilesCountEl) {
    const bits = [];
    if (visible.length) bits.push(`${visible.length} shown`);
    else bits.push(showArchived ? "none" : "none active");
    if (archivedCount) bits.push(`${archivedCount} archived`);
    pastCompilesCountEl.textContent = bits.join(" · ");
  }
  pastCompilesListEl.innerHTML = "";
  if (!visible.length) {
    const hint = document.createElement("div");
    hint.className = "muted";
    hint.style.cssText = "text-align:center;padding:20px 12px;font-size:.88rem";
    hint.textContent = comps.length && !showArchived
      ? "All compilations are archived. Enable “Show archived” to restore one."
      : "No past compilations yet. After your first Compile, it'll show up here so you can edit and re-render.";
    pastCompilesListEl.appendChild(hint);
    return;
  }
  visible.forEach(c => {
    const card = document.createElement("div");
    card.className = "past-compile-card";
    if (c.archived) {
      card.style.opacity = "0.72";
      card.style.borderStyle = "dashed";
    }
    const head = document.createElement("div");
    head.className = "past-compile-head";
    const label = document.createElement("strong");
    label.textContent = (c.label || c.filename || "compilation") + (c.archived ? " (archived)" : "");
    head.appendChild(label);
    const meta = document.createElement("span");
    meta.className = "muted";
    meta.style.fontSize = ".78rem";
    meta.textContent = `${c.segment_count} clip${c.segment_count === 1 ? "" : "s"} · ${Number(c.total_duration || 0).toFixed(1)}s · ${_fmtCompileDate(c.created_at)}`;
    head.appendChild(meta);
    card.appendChild(head);

    const actions = document.createElement("div");
    actions.className = "past-compile-actions";

    const editBtn = document.createElement("button");
    editBtn.textContent = "✎ Edit clips";
    editBtn.className = "btn btn-secondary";
    editBtn.onclick = () => loadCompilationIntoQueue(c.job_id);
    actions.appendChild(editBtn);

    const openBtn = document.createElement("button");
    openBtn.textContent = "Open job";
    openBtn.className = "btn";
    openBtn.title = "Open this compiled job on Transcript Cut";
    openBtn.onclick = async () => {
      await switchToJob(c.job_id, { force: true, tab: "transcript" });
    };
    actions.appendChild(openBtn);

    const archBtn = document.createElement("button");
    archBtn.type = "button";
    archBtn.className = "btn btn-secondary";
    archBtn.textContent = c.archived ? "Unarchive" : "Archive";
    archBtn.title = c.archived
      ? "Show this compilation in the list again"
      : "Hide from this list (keeps files & sources)";
    archBtn.onclick = async () => {
      archBtn.disabled = true;
      try {
        await setCompilationArchived(c.job_id, !c.archived);
        await refreshPastCompiles();
      } catch (e) {
        alert("Archive failed: " + (e.message || e));
        archBtn.disabled = false;
      }
    };
    actions.appendChild(archBtn);

    card.appendChild(actions);
    pastCompilesListEl.appendChild(card);
  });
}

if (pastCompilesShowArchivedEl) {
  pastCompilesShowArchivedEl.addEventListener("change", () => {
    refreshPastCompiles().catch(() => {});
  });
}

async function loadCompilationIntoQueue(jobId) {
  let data;
  try {
    const res = await fetch(`/load-compilation/${jobId}`);
    data = await res.json();
    if (data.error) throw new Error(data.error);
  } catch (e) {
    alert("Couldn't load: " + e.message);
    return;
  }
  const existing = loadCompileQueue();
  if (existing.length) {
    const ok = confirm(
      `The compilation queue has ${existing.length} clip${existing.length === 1 ? "" : "s"} in it. Replace with the ${data.clips.length}-clip recipe from "${data.label}"?`
    );
    if (!ok) return;
  }
  const missing = data.clips.filter(c => !c.source_available).length;
  const restored = data.clips.map(c => ({
    source_job_id: c.source_job_id,
    source_filename: c.source_filename || "",
    start_time: c.start_time,
    end_time: c.end_time,
    title: c.title || "",
    hook_quote: c.hook_quote || "",
    source_available: c.source_available,
  }));
  saveCompileQueue(restored);
  renderCompileQueue();
  if (compileLabelEl && data.label) compileLabelEl.value = data.label;
  if (compileStatus) {
    compileStatus.textContent = missing
      ? `Loaded ${restored.length} clips. ⚠️ ${missing} clip${missing === 1 ? "" : "s"} can't be re-rendered (source video missing) — remove them before compiling.`
      : `Loaded ${restored.length} clips from "${data.label}". Edit and hit Compile to render a new version.`;
  }
}

refreshPastCompiles();

// =====================================================================
// One window per card. Recap, Interviews, and Compilation used to be
// stacked on a Projects tab. The tab is gone; each card opens only itself.
function showStudioPiece(piece) {
  const host = document.querySelector('[data-tab-group="compilation"]');
  if (host) host.dataset.piece = piece || "compilation";
  setActiveTab("compilation");
  const panelId = {
    recap: "recapReelPanel",
    interviews: "multiInterviewPanel",
    compilation: "compilePanel",
  }[piece];
  const panel = panelId && document.getElementById(panelId);
  if (panel && panel.scrollIntoView) {
    setTimeout(() => panel.scrollIntoView({ block: "start" }), 0);
  }
}
window.showStudioPiece = showStudioPiece;

// Layout shell: empty state, tab switching
// =====================================================================

const emptyState = $("emptyState");
const appShell = $("appShell");
const mainTabs = $("mainTabs");
const tabContents = document.querySelectorAll("[data-tab-group]");
const tabResultBtn = $("tabResult");
const compileBadge = $("compileBadge");
const emptyDropBtn = $("emptyDropBtn");

/** Land on the template the user picked on Home, once media is ready.
 *  Without this a card that needs footage would open the picker and then
 *  strand the user on Ingest with no idea where their template went. */
function _deliverPendingTemplate() {
  let want = "";
  try { want = localStorage.getItem("pendingTemplate") || ""; } catch (e) { return; }
  if (!want) return;
  const route = (window.TEMPLATE_ROUTES || {})[want];
  if (!route || !hasReadyTranscript()) return;
  try { localStorage.removeItem("pendingTemplate"); } catch (e) { /* ignore */ }
  if (typeof setActiveTab === "function") setActiveTab(route.tab);
  if (route.panel) {
    const el = document.getElementById(route.panel);
    if (el && el.scrollIntoView) el.scrollIntoView({ block: "start" });
  }
}

/** The most recent upload that actually has a transcript behind it. */
function _latestReadyJobId() {
  const ids = (typeof _loadJobIds === "function") ? _loadJobIds() : [];
  for (const id of ids) {
    const m = jobsById[id];
    if (!m) continue;
    if (m.video_available === false) continue;
    if (m.has_words || m.status === "awaiting_edit" || m.status === "done") return id;
  }
  return null;
}

/** Back to the gallery. Reachable from every screen — the app used to be a
 *  one-way door: once the shell appeared there was no route back to Home. */
function goHome() {
  try { localStorage.removeItem("pendingTemplate"); } catch (e) { /* ignore */ }
  const empty = $("emptyState");
  const shell = $("appShell");
  const header = $("appHeader");
  const hasWork = (typeof _loadJobIds === "function" ? _loadJobIds().length : 0) > 0;
  if (hasWork) {
    // With work in progress, Home is the Studio gallery inside the shell —
    // so the jobs list and everything else stays one tap away.
    if (typeof setActiveTab === "function") setActiveTab("ingest");
    const g = document.getElementById("mobileHomeTemplates") || document.getElementById("templateGrid");
    if (g && g.scrollIntoView) g.scrollIntoView({ block: "start", behavior: "smooth" });
    return;
  }
  if (shell) shell.classList.add("hidden");
  if (header) header.classList.add("hidden");
  if (empty) empty.classList.remove("hidden");
}
window.goHome = goHome;

function hasReadyTranscript() {
  return !!(currentJobId && Array.isArray(currentWords) && currentWords.length);
}

/** Recap mode: the user came in to build an event recap, not caption a video.
 *  Persisted so a refresh doesn't dump them back on the welcome screen. */
function _recapModeActive() {
  try { return localStorage.getItem("recapMode") === "1"; } catch (e) { return false; }
}
function setRecapMode(on) {
  try {
    if (on) localStorage.setItem("recapMode", "1");
    else localStorage.removeItem("recapMode");
  } catch (e) { /* ignore */ }
}
window._recapModeActive = _recapModeActive;
window.setRecapMode = setRecapMode;

function requireReadyTranscript(actionLabel) {
  if (hasReadyTranscript()) return true;
  const meta = currentJobId ? (jobsById[currentJobId] || {}) : null;
  if (meta && meta.status === "error") {
    alert(
      (actionLabel || "That step") +
      " needs a finished transcript.\n\nThis video failed transcription — go to Ingest and use Re-drop video (or Retry)."
    );
    if (typeof setActiveTab === "function") setActiveTab("ingest");
    switchToJob(currentJobId, { force: true, tab: "ingest" });
    return false;
  }
  alert(
    (actionLabel || "That step") +
    " needs a transcribed video first.\n\nDrop a video on Ingest and wait until it shows ready (not error)."
  );
  if (typeof setActiveTab === "function") setActiveTab("ingest");
  return false;
}

function setActiveTab(tab) {
  // Tabs that only make sense after Whisper produced words.
  //
  // `compilation` is deliberately NOT in this list. It hosts the Recap Reel
  // template, whose whole point is bulk-importing photos and video that are
  // never transcribed — gating it behind "wait for Whisper" made the recap
  // bulk-import pathway unreachable without first transcribing an unrelated
  // video. The panels inside that tab which do need words (multi-interview
  // reel, clip queue) render their own empty states.
  const needsTranscript = {
    transcript: "Edit words",
    highlights: "Shorts",
    style: "Style",
    branding: "Caption look",
    editor: "Edit",
    result: "Result",
  };
  // A recap seeds a real Timeline project out of imported media and never
  // produces words, so the Timeline tab cannot demand a transcript or the
  // recap Apply lands the user back on Ingest with their finished cut
  // invisible behind "Timeline unlocks after Whisper finishes."
  const exemptFromTranscript = (tab === "editor") && _recapModeActive();
  if (needsTranscript[tab] && !hasReadyTranscript() && !exemptFromTranscript) {
    // If footage IS already transcribed, don't lock the door — open the tab
    // on the most recent ready video. Being told "unlocks after Whisper" while
    // seven transcribed videos sit in the list is the locked-door feeling.
    const candidate = _latestReadyJobId();
    if (candidate && typeof switchToJob === "function") {
      switchToJob(candidate, { force: true, tab });
      return;
    }
    const wanted = needsTranscript[tab];
    tab = "ingest";
    const statusEl = $("statusText");
    const prog = $("progress");
    if (prog) prog.classList.remove("hidden");
    if (statusEl) {
      const errMeta = currentJobId ? (jobsById[currentJobId] || {}) : null;
      statusEl.textContent = (errMeta && errMeta.status === "error")
        ? `${wanted} is locked — this video failed transcription. Use Re-drop video below.`
        : `${wanted} unlocks after Whisper finishes. Drop a video on Ingest (wait for ready, not error).`;
    }
  }

  // Primary story steps: 1 Ingest → 2 Style → 3 Edit → 4 Export.
  // transcript/branding are secondary panels (Edit words / Caption look);
  // AI Shorts and Compilation are side trips with no step number.
  const stepMap = {
    ingest: "1",
    transcript: "1",
    style: "2",
    branding: "2",
    editor: "3",
    export: "4",
    result: "4",
  };
  const step = stepMap[tab];

  document.querySelectorAll(".main-tab").forEach(b => {
    const isSecondary = b.classList.contains("main-tab-secondary");
    const isMatch = b.dataset.tab === tab;
    b.classList.toggle("active", isMatch);
    // Reveal secondary nav chips only while that panel is open.
    if (isSecondary) {
      b.classList.toggle("hidden", !isMatch);
    }
  });

  document.body.classList.toggle("tab-editor-active", tab === "editor");
  if (typeof window.refreshMobileContextTools === "function") {
    try { window.refreshMobileContextTools(); } catch (e) { /* optional */ }
  }

  document.querySelectorAll(".step-badge").forEach(b => {
    b.classList.toggle("active", b.dataset.step === step);
  });

  document.querySelectorAll(".tab-content, [data-tab-group]").forEach(c => {
    if (c.dataset.tabGroup) {
      const isMatch = c.dataset.tabGroup === tab;
      c.classList.toggle("hidden", !isMatch);
      c.classList.toggle("active", isMatch);
      c.style.display = isMatch ? "block" : "none";
      if (isMatch) {
        // Ensure core shells inside the tab are visible. Leave ephemeral
        // panels (preview editor, filler banner, jobs empty) alone.
        ["editor", "transcriptEditor", "highlightsPanel", "compilePanel"].forEach((id) => {
          const el = c.querySelector("#" + id);
          if (el) el.classList.remove("hidden");
        });
      }
    }
  });

  if (tab === "editor" && typeof window.ensureTimelineInit === "function") {
    // Skip auto-open when Shorts/Compilation is about to seed a fresh project;
    // otherwise ensureInit races and reloads an older single-clip timeline.
    if (!window._tlDeferAutoOpen) {
      window.ensureTimelineInit();
    }
  }

  if (typeof updateReadyActions === "function") updateReadyActions();
  document.dispatchEvent(new CustomEvent("studio:tab", { detail: { tab } }));
}

// Used by timeline.js openTimelineEditor / other modules.
window.setActiveTab = setActiveTab;

function updateReadyActions() {
  const box = $("readyActions");
  if (!box) return;
  const ready = hasReadyTranscript();
  box.classList.toggle("hidden", !ready);
  const hint = $("readyActionsHint");
  const longBtn = $("readyOpenLongFormBtn");
  const words = (typeof currentWords !== "undefined" && currentWords) ||
    (jobsById[currentJobId] && jobsById[currentJobId].words) || [];
  const dur = typeof _jobDurationFromWords === "function" ? _jobDurationFromWords(words) : 0;
  const isLong = dur >= 240;
  if (longBtn) {
    longBtn.classList.toggle("hidden", !ready || !isLong);
    if (isLong) longBtn.classList.remove("btn-secondary");
  }
  if (hint && ready) {
    const name = (jobsById[currentJobId] && jobsById[currentJobId].filename) || "This video";
    hint.textContent = isLong
      ? `${name} is transcribed (${Math.round(dur / 60)} min). Find the story, or open it as a long-form edit.`
      : `${name} is transcribed. Find the story a stranger would repeat.`;
  }
}

function openEditWords() {
  // Edit Words page retired as the primary surface — phrase editing lives in Timeline.
  openTimelineFromReady();
}

function openCaptionLook() {
  // Caption look + audio live in Timeline → Look now.
  if (typeof window.openTimelineLook === "function") {
    window.openTimelineLook();
    return;
  }
  if (typeof window.openTimelineEditor === "function" && currentJobId) {
    window.openTimelineEditor(currentJobId);
  } else if (typeof setActiveTab === "function") {
    setActiveTab("editor");
  }
  setTimeout(() => {
    if (typeof window.openTimelineLook === "function") window.openTimelineLook();
  }, 50);
}

function openStyle() {
  if (!requireReadyTranscript("Style")) return;
  setActiveTab("style");
}

function openFindShorts() {
  if (!requireReadyTranscript("AI Shorts")) return;
  setActiveTab("highlights");
}

function openTimelineFromReady() {
  if (!requireReadyTranscript("Timeline")) return;
  if (typeof window.openTimelineEditor === "function" && currentJobId) {
    window.openTimelineEditor(currentJobId);
  } else {
    setActiveTab("editor");
  }
}

function openLongFormFromReady() {
  if (!requireReadyTranscript("Long-form Timeline")) return;
  if (typeof window.openTimelineEditor === "function" && currentJobId) {
    window.openTimelineEditor(currentJobId, {
      longForm: true,
      canvas: "16x9",
      newProject: true,
      replace: true,
      label: "Long-form edit",
    });
  } else {
    setActiveTab("editor");
  }
}

window.openEditWords = openEditWords;
window.openCaptionLook = openCaptionLook;
window.openLongFormFromReady = openLongFormFromReady;
window.openStyle = openStyle;

[
  ["readyStyleBtn", openStyle],
  ["captionLookToStyle", (e) => { if (e) e.preventDefault(); openStyle(); }],
  ["readyCaptionLookBtn", openCaptionLook],
  ["readyFindShortsBtn", openFindShorts],
  ["readyOpenTimelineBtn", openTimelineFromReady],
  ["readyOpenLongFormBtn", openLongFormFromReady],
  ["readyFindStoryBtn", () => openAiEditFullFromReady(true)],
  ["readyAiEditFullBtn", () => openAiEditFullFromReady(false)],
  ["hlAiEditFullBtn", () => openAiEditFullFromReady(true)],
  ["transcriptBackIngestBtn", () => setActiveTab("ingest")],
  ["transcriptCaptionLookBtn", openCaptionLook],
  ["brandingBackIngestBtn", () => setActiveTab("ingest")],
].forEach(([id, fn]) => {
  const el = $(id);
  if (el) el.onclick = fn;
});

// Timeline toolbar Captions / Audio / Look (elements may appear after timeline.js mounts).
document.addEventListener("click", (e) => {
  const caps = e.target && e.target.closest && e.target.closest("#tlCaptionsBtn");
  const aud = e.target && e.target.closest && e.target.closest("#tlAudioBtn");
  const look = e.target && e.target.closest && e.target.closest("#tlCaptionLookBtn");
  if (!caps && !aud && !look) return;
  if (typeof window.setActiveTab === "function") window.setActiveTab("editor");
  if (aud && typeof window.jumpTimelineLook === "function") {
    window.jumpTimelineLook("audio");
    return;
  }
  if (typeof window.jumpTimelineLook === "function") {
    window.jumpTimelineLook("captions");
    return;
  }
  openCaptionLook();
});

if (mainTabs) {
  mainTabs.addEventListener("click", (e) => {
    const btn = e.target.closest(".main-tab");
    if (!btn || btn.classList.contains("hidden")) return;
    if (btn.dataset.tab) setActiveTab(btn.dataset.tab);
  });
}

const workflowSteps = document.getElementById("workflowSteps");
if (workflowSteps) {
  workflowSteps.addEventListener("click", (e) => {
    // The header row is built from .main-tab buttons (data-tab); an older build
    // used .step-badge (data-step). Support both so the top nav actually works.
    const tabBtn = e.target.closest(".main-tab");
    if (tabBtn && tabBtn.dataset.tab) { setActiveTab(tabBtn.dataset.tab); return; }
    const badge = e.target.closest(".step-badge");
    if (!badge || !badge.dataset.step) return;
    const stepToTab = {
      "1": "ingest",
      "2": "style",
      "3": "editor",
      "4": "export",
    };
    const tab = stepToTab[badge.dataset.step];
    if (tab) setActiveTab(tab);
  });
}

// Empty-state #emptyFile is wired by an early inline script in index.html
// (so the picker works even if something later in this file throws).
// It calls window.handleFiles — do not attach a second change listener here.

// Allow drag-and-drop anywhere on the page in the empty state.
document.addEventListener("dragover", (e) => {
  if (!emptyState || emptyState.classList.contains("hidden")) return;
  e.preventDefault();
});
document.addEventListener("drop", (e) => {
  if (!emptyState || emptyState.classList.contains("hidden")) return;
  if (e.dataTransfer && e.dataTransfer.files.length) {
    e.preventDefault();
    handleFiles(e.dataTransfer.files);
  }
});

// Reveal Result tab when a render completes; auto-switch when the user is on
// Transcript (caption burn) so output surfaces. Leave them alone on Shorts /
// Compilation / Timeline.
if (result && tabResultBtn) {
  const obs = new MutationObserver(() => {
    if (result.classList.contains("hidden")) return;
    tabResultBtn.classList.remove("hidden");
    const activeTabBtn = mainTabs && mainTabs.querySelector(".main-tab.active");
    const tab = activeTabBtn && activeTabBtn.dataset.tab;
    if (tab === "transcript" || tab === "branding") {
      setActiveTab("result");
    }
  });
  obs.observe(result, { attributes: true, attributeFilter: ["class"] });
}

// Ensure only Ingest is visible on first paint (other tabs ship with content
// that used to stack because they lacked `.hidden`).
setActiveTab("ingest");

// Initial render — hooks now live inline inside renderJobsList /
// renderCompileQueue / showEditor instead of via function-wrapping.
renderJobsList();
renderCompileQueue();

// =====================================================================
// Highlight preview-edit panel (lives below the source player on Edit tab)
// =====================================================================
//
// User clicks ▶ Preview on a Highlights card → switches to the Edit tab
// and opens this panel under the source video. The panel mirrors the card:
// editable Start/End (mm:ss.s), Add to compilation, Export clip — plus
// Replay and Save & back. Edits live-sync to the Highlights card so both
// representations stay aligned.

let _activePreview = null;       // { title, hookQuote, start, end, onUpdate }
let _previewStopHandler = null;  // timeupdate listener for auto-pause

function _peClearStopHandler() {
  if (_previewStopHandler && sourcePlayer) {
    sourcePlayer.removeEventListener("timeupdate", _previewStopHandler);
  }
  _previewStopHandler = null;
}

function _peGetTimes() {
  const s = _parseTime($("previewEditStart").value);
  const e = _parseTime($("previewEditEnd").value);
  return { s, e, valid: s !== null && e !== null && e > s };
}

function _peUpdateDur() {
  const dur = $("previewEditDur");
  if (!dur) return;
  const t = _peGetTimes();
  dur.textContent = t.valid ? (t.e - t.s).toFixed(1) + "s" : "—";
}

function _peSyncToCard() {
  // Live-propagate panel changes back to the Highlights card so both
  // representations stay aligned no matter where the user edits.
  if (!_activePreview || typeof _activePreview.onUpdate !== "function") return;
  const t = _peGetTimes();
  if (!t.valid) return;
  _activePreview.onUpdate(t.s, t.e);
}

function _peSetStatus(msg, ok = true) {
  const el = $("previewEditStatus");
  if (!el) return;
  el.textContent = msg || "";
  el.style.color = ok ? "#9aa0a6" : "#ff8a8a";
}

function _pePlay() {
  const target = sourcePlayer;
  if (!target || !target.src) return;
  const t = _peGetTimes();
  if (!t.valid) return;
  _peClearStopHandler();
  try {
    target.currentTime = t.s;
    target.play();
    _previewStopHandler = () => {
      if (target.currentTime >= t.e) {
        target.pause();
        _peClearStopHandler();
      }
    };
    target.addEventListener("timeupdate", _previewStopHandler);
    target.scrollIntoView({ behavior: "smooth", block: "center" });
  } catch (err) { /* ignore play() rejections */ }
}

function openPreviewEditor(clip) {
  const panel = $("previewEditPanel");
  if (!panel) return;
  _activePreview = clip;
  $("previewEditTitle").textContent = clip.title || "Untitled clip";
  $("previewEditHook").textContent = clip.hookQuote ? `"${clip.hookQuote}"` : "";
  $("previewEditStart").value = _fmtTimeFine(clip.start);
  $("previewEditEnd").value = _fmtTimeFine(clip.end);
  _peSetStatus("");
  _peUpdateDur();
  panel.classList.remove("hidden");

  // Preview panel + #sourcePlayer live on the Transcript tab — not Shorts.
  setActiveTab("transcript");
  // Defer play+scroll until the tab switch's display change has applied.
  requestAnimationFrame(() => {
    panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
    _pePlay();
  });
}

function closePreviewEditor() {
  _peClearStopHandler();
  _activePreview = null;
  const panel = $("previewEditPanel");
  if (panel) panel.classList.add("hidden");
}

// Inputs: live duration update + live sync back to the Highlights card.
const _peStart = $("previewEditStart");
const _peEnd = $("previewEditEnd");
function _peOnInput() {
  _peUpdateDur();
  _peSyncToCard();
}
if (_peStart) _peStart.oninput = _peOnInput;
if (_peEnd) _peEnd.oninput = _peOnInput;

// Buttons.
const _peReplay = $("previewEditReplay");
if (_peReplay) _peReplay.onclick = _pePlay;

const _peClose = $("previewEditClose");
if (_peClose) _peClose.onclick = closePreviewEditor;

const _peSave = $("previewEditSave");
if (_peSave) {
  _peSave.onclick = () => {
    const t = _peGetTimes();
    if (!t.valid) {
      _peSetStatus("Invalid times. End must be greater than start.", false);
      return;
    }
    _peSyncToCard();
    closePreviewEditor();
    setActiveTab("highlights");
  };
}

const _peAdd = $("previewEditAdd");
if (_peAdd) {
  _peAdd.onclick = () => {
    if (!_activePreview || !currentJobId) return;
    const t = _peGetTimes();
    if (!t.valid) {
      _peSetStatus("Invalid times. End must be greater than start.", false);
      return;
    }
    _peSyncToCard();
    addToCompileQueue({
      source_job_id: currentJobId,
      source_filename: (jobsById[currentJobId] && jobsById[currentJobId].filename) || "",
      start_time: t.s,
      end_time: t.e,
      hook_quote: _activePreview.hookQuote || "",
      title: _activePreview.title || "",
    });
    _peSetStatus(`✓ Added to compilation queue (${(t.e - t.s).toFixed(1)}s).`);
  };
}

const _peToTimeline = $("previewEditToTimeline");
if (_peToTimeline) {
  _peToTimeline.onclick = () => {
    if (!_activePreview || !currentJobId) return;
    const t = _peGetTimes();
    if (!t.valid) {
      _peSetStatus("Invalid times. End must be greater than start.", false);
      return;
    }
    _peSyncToCard();
    if (typeof window.openTimelineEditor !== "function") {
      alert("Timeline is still loading — try again in a second.");
      return;
    }
    window.openTimelineEditor(currentJobId, {
      in: t.s,
      out: t.e,
      newProject: true,
      replace: true,
    });
  };
}

const _peAiEdit = $("previewEditAiEdit");
if (_peAiEdit) {
  _peAiEdit.onclick = () => {
    if (!_activePreview || !currentJobId) return;
    const t = _peGetTimes();
    if (!t.valid) {
      _peSetStatus("Invalid times. End must be greater than start.", false);
      return;
    }
    _peSyncToCard();
    openAiEditPlan({
      source_job_id: currentJobId,
      start_time: t.s,
      end_time: t.e,
      label: (_activePreview && _activePreview.title) || "highlight",
      find_story: true,
    });
  };
}

const editToTimelineBtn = $("editToTimelineBtn");
if (editToTimelineBtn) {
  editToTimelineBtn.onclick = () => {
    if (!currentJobId) {
      alert("No active video. Transcribe a video first.");
      return;
    }
    if (typeof window.openTimelineEditor !== "function") {
      alert("Editor is still loading — try again in a second.");
      return;
    }
    window.openTimelineEditor(currentJobId);
  };
}

const aiEditJobBtn = $("aiEditJobBtn");
if (aiEditJobBtn) {
  aiEditJobBtn.onclick = () => {
    if (!currentJobId) {
      alert("No active video. Transcribe a video first.");
      return;
    }
    if (typeof window.openAiEditPlanForJob === "function") {
      window.openAiEditPlanForJob(currentJobId, {
        label: (jobsById[currentJobId] && jobsById[currentJobId].filename) || "AI Edit",
      });
    } else {
      alert("AI Edit is still loading — try again in a second.");
    }
  };
}

const _peMakeClip = $("previewEditMakeClip");
if (_peMakeClip) {
  _peMakeClip.onclick = async () => {
    if (!_activePreview || !currentJobId) return;
    const t = _peGetTimes();
    if (!t.valid) {
      _peSetStatus("Invalid times. End must be greater than start.", false);
      return;
    }
    _peSyncToCard();
    _peMakeClip.disabled = true;
    _peSetStatus("Exporting clip…");
    try {
      const style = await flushCaptionLookToJob();
      const res = await fetch("/clip-from-job", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          source_job_id: currentJobId,
          start_time: t.s,
          end_time: t.e,
          label: _activePreview.title || "highlight",
          style,
        }),
      });
      const j = await res.json();
      if (j.error) throw new Error(j.error);
      addJobToList(j.job_id);
      await refreshJobsList();
      closePreviewEditor();
      await switchToJob(j.job_id, { force: true, tab: "ingest" });
    } catch (err) {
      _peSetStatus("Could not export clip: " + err.message, false);
    } finally {
      _peMakeClip.disabled = false;
    }
  };
}

// =====================================================================
// Tighten silences (Style panel) — UI wiring
// =====================================================================

const _tEnabled = $("tightenEnabled");
const _tControls = $("tightenControls");
const _tMaxGap = $("tightenMaxGap");
const _tTargetGap = $("tightenTargetGap");
const _tMaxGapLbl = $("tightenMaxGapVal");
const _tTargetGapLbl = $("tightenTargetGapVal");
const _tPreviewBtn = $("tightenPreviewBtn");
const _tTasteBtn = $("tightenTasteBtn");
const _tPreviewSummary = $("tightenPreviewSummary");
const _tGapListEl = $("tightenGapList");
let _tLastGaps = [];
let _tTasteOn = false;

if (_tEnabled && _tControls) {
  _tEnabled.addEventListener("change", () => {
    _tControls.classList.toggle("hidden", !_tEnabled.checked);
    scheduleDraftSave();
  });
}
if (_tMaxGap && _tMaxGapLbl) {
  _tMaxGap.oninput = () => {
    _tMaxGapLbl.textContent = parseFloat(_tMaxGap.value).toFixed(1) + "s";
    scheduleDraftSave();
  };
}
if (_tTargetGap && _tTargetGapLbl) {
  _tTargetGap.oninput = () => {
    _tTargetGapLbl.textContent = parseFloat(_tTargetGap.value).toFixed(2) + "s";
    scheduleDraftSave();
  };
}

const _tCrossfade = $("tightenCrossfade");
if (_tCrossfade) {
  _tCrossfade.addEventListener("change", () => {
    if (typeof scheduleDraftSave === "function") scheduleDraftSave();
  });
}

function _tFmtTime(t) {
  const tt = Math.max(0, t || 0);
  const m = Math.floor(tt / 60);
  const s = (tt - m * 60).toFixed(1);
  return `${m}:${s.padStart(4, "0")}`;
}

function _tEscapeHTML(s) {
  const d = document.createElement("div");
  d.textContent = s || "";
  return d.innerHTML;
}

function _tGetPreservedSet() {
  const arr = (getStyle().tighten_silences || {}).preserved_gap_starts || [];
  return new Set(arr.map(x => Math.round(parseFloat(x) * 10) / 10));
}

function _tCommitPreservedSet(set) {
  // Round-trip through getStyle() / setter — we shadow into a global the
  // getStyle() reader honours, then schedule a draft save.
  _tPreservedCache = Array.from(set);
  if (typeof scheduleDraftSave === "function") scheduleDraftSave();
}

let _tPreservedCache = [];

function _tRenderSummary(stats) {
  if (!_tPreviewSummary) return;
  if (!stats || stats.gaps_total === 0) {
    _tPreviewSummary.style.color = "#9aa0a6";
    _tPreviewSummary.textContent =
      `No gaps longer than ${_tMaxGap.value}s found. Try lowering the threshold.`;
    return;
  }
  const cut = stats.total_cut || 0;
  const orig = stats.original_duration || 0;
  const newd = stats.new_duration || 0;
  const pct = orig > 0 ? Math.round((cut / orig) * 100) : 0;
  const preserved = stats.gaps_total - stats.gaps_cut;
  const tasteN = stats.taste_protected || 0;
  const preservedNote = preserved > 0 ? `, ${preserved} preserved` : "";
  const tasteNote = tasteN > 0 ? ` · ${tasteN} taste-protected` : "";
  _tPreviewSummary.style.color = "#7cd98a";
  _tPreviewSummary.textContent =
    `${stats.gaps_cut} cut${preservedNote}${tasteNote} → ${cut.toFixed(1)}s removed (${pct}% tighter). New length ≈ ${newd.toFixed(1)}s (was ${orig.toFixed(1)}s).`;
}

function _tRenderGapList(gaps) {
  if (!_tGapListEl) return;
  _tGapListEl.innerHTML = "";
  if (!gaps || !gaps.length) return;

  const helper = document.createElement("p");
  helper.className = "muted";
  helper.style.cssText = "font-size:.78rem;margin:0 0 6px";
  helper.textContent = "Each row is a gap that would be cut. Tick to PRESERVE the pause (e.g. a comedic beat). Click any row to seek the source player to that moment.";
  _tGapListEl.appendChild(helper);

  gaps.forEach(g => {
    const row = document.createElement("div");
    row.className = "tighten-gap-row" + (g.preserved ? " preserved" : "");

    const left = document.createElement("div");
    left.className = "tighten-gap-meta";
    const time = document.createElement("div");
    time.className = "tighten-gap-time";
    time.textContent = `${_tFmtTime(g.start)} · ${g.duration.toFixed(1)}s gap`;
    left.appendChild(time);
    const ctx = document.createElement("div");
    ctx.className = "tighten-gap-ctx";
    const before = (g.context_before || "").trim();
    const after = (g.context_after || "").trim();
    ctx.innerHTML = before
      ? `<span>“…${_tEscapeHTML(before)}”</span> <span class="tighten-gap-arrow">→</span> <span>“${_tEscapeHTML(after)}…”</span>`
      : `<span>“${_tEscapeHTML(after)}…”</span>`;
    left.appendChild(ctx);
    if (g.taste_reason || g.taste_sentiment) {
      const tasteEl = document.createElement("div");
      tasteEl.className = "muted";
      tasteEl.style.cssText = "font-size:.72rem;margin-top:2px";
      const tag = g.taste_sentiment ? `[${g.taste_sentiment}] ` : "";
      tasteEl.textContent = tag + (g.taste_reason || (g.preserved ? "Protected" : "Cut"));
      left.appendChild(tasteEl);
    }
    row.appendChild(left);

    const label = document.createElement("label");
    label.className = "tighten-gap-toggle";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = !!g.preserved;
    cb.dataset.gapStart = g.start.toFixed(1);
    cb.onchange = (e) => {
      e.stopPropagation();
      const set = _tGetPreservedSet();
      const key = Math.round(parseFloat(cb.dataset.gapStart) * 10) / 10;
      if (cb.checked) set.add(key); else set.delete(key);
      _tCommitPreservedSet(set);
      row.classList.toggle("preserved", cb.checked);
      _tFetchPreview(false);
    };
    label.appendChild(cb);
    const lblTxt = document.createElement("span");
    lblTxt.textContent = "Preserve";
    label.appendChild(lblTxt);
    row.appendChild(label);

    row.onclick = (e) => {
      if (e.target.closest("input,label")) return;
      if (sourcePlayer && sourcePlayer.src) {
        try {
          sourcePlayer.currentTime = Math.max(0, g.start - 0.5);
          sourcePlayer.play().catch(() => {});
          sourcePlayer.scrollIntoView({ behavior: "smooth", block: "center" });
        } catch (_) {}
      }
    };

    _tGapListEl.appendChild(row);
  });
}

async function _tFetchPreview(showLoading, opts) {
  opts = opts || {};
  const useTaste = opts.taste_protect === true || _tTasteOn;
  if (!currentJobId) {
    if (_tPreviewSummary) _tPreviewSummary.textContent = "Open a transcribed video first.";
    return;
  }
  if (showLoading && _tPreviewBtn) {
    _tPreviewBtn.disabled = true;
    if (_tTasteBtn) _tTasteBtn.disabled = true;
    if (_tPreviewSummary) {
      _tPreviewSummary.textContent = useTaste
        ? "Scanning gaps + scoring taste beats…"
        : "Scanning gaps…";
    }
  }
  try {
    const preserved = (getStyle().tighten_silences || {}).preserved_gap_starts || [];
    const res = await fetch("/preview-tightening", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: currentJobId,
        max_gap: parseFloat(_tMaxGap.value),
        target_gap: parseFloat(_tTargetGap.value),
        preserved_gap_starts: preserved,
        taste_protect: !!useTaste,
      }),
    });
    const j = await res.json();
    if (j.error) throw new Error(j.error);
    _tLastGaps = j.gaps || [];
    // Persist auto-protected starts so Enable on render keeps them.
    if (useTaste && Array.isArray(j.preserved_gap_starts)) {
      const set = new Set(
        (preserved || []).map((x) => Math.round(parseFloat(x) * 10) / 10)
      );
      j.preserved_gap_starts.forEach((t) => {
        set.add(Math.round(parseFloat(t) * 10) / 10);
      });
      _tCommitPreservedSet(set);
    }
    _tRenderSummary(j.stats);
    if (_tGapListEl && typeof _tRenderGapList === "function") {
      _tRenderGapList(_tLastGaps);
    }
    // Inline: re-render the transcript phrase list so gap markers appear
    // between phrases at their actual time positions.
    if (Array.isArray(currentWords) && currentWords.length) {
      renderPhraseList(currentWords);
    }
  } catch (e) {
    if (_tPreviewSummary) {
      _tPreviewSummary.style.color = "#ff8a8a";
      _tPreviewSummary.textContent = "Error: " + e.message;
    }
  } finally {
    if (showLoading && _tPreviewBtn) _tPreviewBtn.disabled = false;
    if (_tTasteBtn) _tTasteBtn.disabled = false;
  }
}

if (_tPreviewBtn) _tPreviewBtn.onclick = () => {
  _tTasteOn = false;
  _tFetchPreview(true, { taste_protect: false });
};
if (_tTasteBtn) {
  _tTasteBtn.onclick = () => {
    _tTasteOn = true;
    _tFetchPreview(true, { taste_protect: true });
  };
}

// Re-scan automatically if the user changes thresholds AFTER an initial scan.
function _tMaybeReScan() {
  if (Array.isArray(_tLastGaps) && _tLastGaps.length >= 0 &&
      _tPreviewSummary && _tPreviewSummary.textContent.trim() !== "") {
    _tFetchPreview(false, { taste_protect: _tTasteOn });
  }
}
if (_tMaxGap) _tMaxGap.addEventListener("change", _tMaybeReScan);
if (_tTargetGap) _tTargetGap.addEventListener("change", _tMaybeReScan);

// ===========================================================================
//  NEW FEATURES — Studio Logger, Bg Music, Speaker Colors, Clip Assembly
// ===========================================================================

// ---- StudioLogger initialisation ----
if (window.StudioLogger) {
  StudioLogger.init();
  StudioLogger.enableFetchLogging();
  // Attach to the source video player once the DOM is ready
  const _slVideo = $("sourcePlayer");
  if (_slVideo) StudioLogger.attachMediaElement(_slVideo);
}

// ---- Speaker Color Row: show when reframe analysis completes ----
(function() {
  const _scRow = $("speakerColorRow");
  if (!_scRow) return;
  // Watch for the reframe checkbox becoming enabled (analysis completed)
  const _reframeCheck = $("reframeEnabled");
  if (_reframeCheck) {
    const _scObserver = new MutationObserver(() => {
      if (!_reframeCheck.disabled) { _scRow.style.display = "flex"; }
    });
    _scObserver.observe(_reframeCheck, { attributes: true, attributeFilter: ["disabled"] });
  }
})();

// ---- Headline Banner: live WYSIWYG preview ----
(function() {
  const bannerInput = $("headlineBanner");
  const overlay = $("liveCaptionOverlay");
  if (!bannerInput || !overlay) return;
  let bannerDiv = document.createElement("div");
  bannerDiv.id = "headlineBannerOverlay";
  bannerDiv.style.cssText = "position:absolute;top:5%;left:50%;transform:translateX(-50%);background:rgba(0,0,0,0.65);color:#fff;font-weight:700;font-size:.78rem;padding:4px 14px;border-radius:14px;white-space:nowrap;display:none;z-index:20;backdrop-filter:blur(6px);letter-spacing:.02em";
  overlay.parentElement.appendChild(bannerDiv);
  bannerInput.addEventListener("input", () => {
    const txt = bannerInput.value.trim();
    if (txt) { bannerDiv.textContent = "📍 " + txt; bannerDiv.style.display = "block"; }
    else { bannerDiv.style.display = "none"; }
  });
})();

// ---- Background Music upload handler ----
window._bgMusicUploaded = false;
(function() {
  const fileInput = $("bgMusicFile");
  const uploadBtn = $("bgMusicUploadBtn");
  const statusEl = $("bgMusicStatus");
  const nameEl = $("bgMusicFileName");
  const volSlider = $("bgMusicVolume");
  const volVal = $("bgMusicVolVal");
  if (!fileInput || !uploadBtn) return;

  fileInput.addEventListener("change", () => {
    const f = fileInput.files[0];
    if (f) {
      uploadBtn.disabled = false;
      if (nameEl) nameEl.textContent = f.name;
      if (window.StudioLogger) StudioLogger.action("bgMusicFile", "selected", f.name);
    } else {
      uploadBtn.disabled = true;
      if (nameEl) nameEl.textContent = "";
    }
  });

  if (volSlider && volVal) {
    volSlider.addEventListener("input", () => { volVal.textContent = volSlider.value + " dB"; });
  }

  uploadBtn.addEventListener("click", async () => {
    if (!currentJobId) { alert("No active job. Upload a video first."); return; }
    const f = fileInput.files[0];
    if (!f) return;
    uploadBtn.disabled = true;
    uploadBtn.textContent = "Uploading…";
    if (statusEl) statusEl.textContent = "";
    try {
      const fd = new FormData();
      fd.append("job_id", currentJobId);
      fd.append("music", f);
      const res = await fetch("/upload-bg-music", { method: "POST", body: fd });
      const j = await res.json();
      if (j.error) throw new Error(j.error);
      window._bgMusicUploaded = true;
      uploadBtn.textContent = "✓ Uploaded";
      if (statusEl) statusEl.textContent = `Ready: ${j.path} — also used on Timeline ▶ Render`;
      if (window.StudioLogger) StudioLogger.action("bgMusicUpload", "success", j.path);
      // Hint Timeline: Caption Look bed will mix on Timeline Render via fallback.
    } catch (e) {
      uploadBtn.textContent = "⬆ Upload music";
      uploadBtn.disabled = false;
      if (statusEl) { statusEl.textContent = "Error: " + e.message; statusEl.style.color = "#ff8a8a"; }
      if (window.StudioLogger) StudioLogger.error("bgMusicUpload", e, 0, "Music upload failed");
    }
  });
})();

// ---- Clip Assembly Bar (multi-segment editor) ----
const _clipAssembly = [];

function _addClipToAssembly(seg) {
  _clipAssembly.push({ ...seg, id: Date.now() + Math.random() });
  _renderAssemblyBar();
}

function _nudgeAssemblySeg(i, which, delta) {
  const seg = _clipAssembly[i];
  if (!seg) return;
  const minDur = 0.5;
  if (which === "start") {
    const next = Math.max(0, seg.start + delta);
    if (seg.end - next < minDur) return;
    seg.start = Math.round(next * 10) / 10;
  } else {
    const next = Math.max(seg.start + minDur, seg.end + delta);
    seg.end = Math.round(next * 10) / 10;
  }
  _renderAssemblyBar();
  if (window.StudioLogger) {
    StudioLogger.clip("segment_trimmed", `${String.fromCharCode(65 + i)} ${seg.start.toFixed(1)}–${seg.end.toFixed(1)}s`);
  }
}

function _renderAssemblyBar() {
  const bar = $("clipAssemblyBar");
  const track = $("clipSegmentTrack");
  const countEl = $("clipAssemblyCount");
  if (!bar || !track) return;

  if (_clipAssembly.length === 0) {
    bar.classList.add("hidden");
    return;
  }
  bar.classList.remove("hidden");
  if (countEl) countEl.textContent = _clipAssembly.length + " segment" + (_clipAssembly.length !== 1 ? "s" : "");

  track.innerHTML = "";
  const segColors = ["#5e81ac", "#a3be8c", "#b48ead", "#d08770", "#88c0d0", "#ebcb8b"];
  const chipCss = "background:transparent;border:1px solid currentColor;border-radius:4px;color:inherit;font-size:.68rem;cursor:pointer;padding:1px 4px;line-height:1.2;opacity:0.85";
  _clipAssembly.forEach((seg, i) => {
    const block = document.createElement("div");
    const dur = (seg.end - seg.start).toFixed(1);
    const bg = segColors[i % segColors.length];
    block.style.cssText = `display:flex;align-items:center;gap:5px;padding:6px 8px;background:${bg}22;border:1px solid ${bg};border-radius:6px;font-size:.78rem;color:${bg};cursor:grab;user-select:none;white-space:nowrap;flex-shrink:0`;
    block.draggable = true;
    block.dataset.idx = i;

    // Drag-to-reorder
    block.addEventListener("dragstart", e => { e.dataTransfer.setData("text/plain", String(i)); block.style.opacity = "0.5"; });
    block.addEventListener("dragend", () => { block.style.opacity = "1"; });
    block.addEventListener("dragover", e => e.preventDefault());
    block.addEventListener("drop", e => {
      e.preventDefault();
      const fromIdx = parseInt(e.dataTransfer.getData("text/plain"), 10);
      if (isNaN(fromIdx) || fromIdx === i) return;
      const [moved] = _clipAssembly.splice(fromIdx, 1);
      _clipAssembly.splice(i, 0, moved);
      _renderAssemblyBar();
      if (window.StudioLogger) StudioLogger.clip("reordered", `Moved segment ${fromIdx} → ${i}`);
    });

    const mkTrim = (label, title, which, delta) => {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = label;
      b.title = title;
      b.style.cssText = chipCss;
      b.onclick = (e) => { e.stopPropagation(); _nudgeAssemblySeg(i, which, delta); };
      // Don't start a drag from trim chips.
      b.addEventListener("mousedown", (e) => e.stopPropagation());
      b.draggable = false;
      return b;
    };

    block.appendChild(mkTrim("−2s", "Start 2s earlier", "start", -2));
    block.appendChild(mkTrim("+2s", "Start 2s later", "start", 2));

    const label = document.createElement("span");
    label.innerHTML = `<strong>${String.fromCharCode(65 + i)}</strong> ${_fmtTimeFine(seg.start)}–${_fmtTimeFine(seg.end)} <span style="opacity:0.6">(${dur}s)</span>`;
    block.appendChild(label);

    block.appendChild(mkTrim("−2s", "End 2s earlier", "end", -2));
    block.appendChild(mkTrim("+2s", "End 2s later", "end", 2));

    // Remove button
    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.textContent = "✕";
    removeBtn.title = "Remove this segment";
    removeBtn.style.cssText = "background:transparent;border:none;color:#bf616a;font-size:.82rem;cursor:pointer;padding:0 2px;line-height:1";
    removeBtn.onclick = (e) => {
      e.stopPropagation();
      _clipAssembly.splice(i, 1);
      _renderAssemblyBar();
      if (window.StudioLogger) StudioLogger.clip("segment_removed", `Segment ${String.fromCharCode(65 + i)} removed`);
    };
    block.appendChild(removeBtn);

    track.appendChild(block);
  });
}

// Clip Assembly: Preview sequence (virtual playlist) + Timeline handoff
(function() {
  const previewBtn = $("clipAssemblyPreview");
  const clearBtn = $("clipAssemblyClear");
  const exportBtn = $("clipAssemblyExport");
  const toTlBtn = $("clipAssemblyToTimeline");
  if (!previewBtn || !clearBtn) return;

  let _playingAssembly = false;
  let _assemblyRaf = null;

  previewBtn.addEventListener("click", () => {
    const video = $("sourcePlayer");
    if (!video || _clipAssembly.length === 0) return;
    if (_playingAssembly) {
      _playingAssembly = false;
      video.pause();
      if (_assemblyRaf) cancelAnimationFrame(_assemblyRaf);
      previewBtn.textContent = "▶ Preview sequence";
      return;
    }

    // Player lives on Transcript — switch there so preview is visible.
    setActiveTab("transcript");
    _playingAssembly = true;
    previewBtn.textContent = "⏸ Stop preview";
    let segIdx = 0;
    requestAnimationFrame(() => {
      video.currentTime = _clipAssembly[0].start;
      video.play().catch(() => {});
    });

    function tick() {
      if (!_playingAssembly) return;
      const seg = _clipAssembly[segIdx];
      if (!seg) { _playingAssembly = false; previewBtn.textContent = "▶ Preview sequence"; return; }
      if (video.currentTime >= seg.end) {
        segIdx++;
        if (segIdx >= _clipAssembly.length) {
          _playingAssembly = false;
          video.pause();
          previewBtn.textContent = "▶ Preview sequence";
          return;
        }
        video.currentTime = _clipAssembly[segIdx].start;
      }
      _assemblyRaf = requestAnimationFrame(tick);
    }
    tick();
    if (window.StudioLogger) StudioLogger.clip("assembly_preview", `${_clipAssembly.length} segments`);
  });

  clearBtn.addEventListener("click", () => {
    _clipAssembly.length = 0;
    _renderAssemblyBar();
    if (window.StudioLogger) StudioLogger.clip("assembly_cleared", "all segments removed");
  });

  if (toTlBtn) {
    toTlBtn.addEventListener("click", () => {
      if (_clipAssembly.length === 0) return;
      if (!currentJobId) { alert("No active job."); return; }
      if (typeof window.openTimelineEditor !== "function") {
        alert("Timeline Editor is not available.");
        return;
      }
      const clips = _clipAssembly.map((s) => ({
        source_job_id: currentJobId,
        start_time: s.start,
        end_time: s.end,
      }));
      window.openTimelineEditor(null, { clips, replace: true, newProject: true });
      if (window.StudioLogger) StudioLogger.clip("assembly_to_timeline", `${clips.length} segments`);
    });
  }

  if (exportBtn) {
    exportBtn.addEventListener("click", async () => {
      if (_clipAssembly.length === 0) return;
      if (!currentJobId) { alert("No active job."); return; }
      exportBtn.disabled = true;
      exportBtn.textContent = "Exporting…";
      try {
        const segments = _clipAssembly.map(s => ({ start_time: s.start, end_time: s.end, title: s.title }));
        const res = await fetch("/compile-clips", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            clips: segments.map(s => ({
              source_job_id: currentJobId,
              source_filename: (jobsById[currentJobId] && jobsById[currentJobId].filename) || "",
              start_time: s.start_time,
              end_time: s.end_time,
              title: s.title,
            })),
            label: "Assembled Short",
          }),
        });
        const j = await res.json();
        if (j.error) throw new Error(j.error);
        await refreshJobsList();
        await switchToJob(j.job_id);
        if (window.StudioLogger) StudioLogger.clip("assembly_exported", `job: ${j.job_id}`);
      } catch (e) {
        alert("Export failed: " + e.message);
        if (window.StudioLogger) StudioLogger.error("assembly_export", e, 0, "Export failed");
      } finally {
        exportBtn.disabled = false;
        exportBtn.textContent = "🚀 Export assembled short";
      }
    });
  }
})();

// ---- Smart Export Engine (Header + mobile Export) ----
(function() {
  let _exportBusy = false;

  function activeStudioTab() {
    const activeTabBtn = document.querySelector("#mainTabs .main-tab.active")
      || document.querySelector(".workflow-steps .main-tab.active")
      || document.querySelector(".main-tab.active");
    return activeTabBtn ? activeTabBtn.getAttribute("data-tab") : "ingest";
  }

  function showExportProgress(msg, opts) {
    opts = opts || {};
    // Timeline exports stay on the editor — switching to Ingest mid-render made
    // people download the wrong / older Instant Export MP4 (or audio remux).
    if (!opts.stayOnTab && typeof setActiveTab === "function") setActiveTab("ingest");
    if (progress) progress.classList.remove("hidden");
    if (result) result.classList.add("hidden");
    if (barFill) barFill.style.width = "8%";
    if (statusText) statusText.textContent = msg || "Exporting…";
    try {
      (progress || statusText)?.scrollIntoView?.({ behavior: "smooth", block: "center" });
    } catch (e) { /* ignore */ }
  }

  function showExportProgressUpdate(s) {
    if (!s) return;
    if (progress) progress.classList.remove("hidden");
    if (barFill) barFill.style.width = Math.max(8, Number(s.progress) || 10) + "%";
    if (statusText) {
      statusText.textContent = capitalize(s.status || "Rendering") + "… "
        + (s.progress != null ? (s.progress + "%") : "");
    }
  }

  function showDownloadReadyBanner(output, opts) {
    if (!output) return;
    opts = opts || {};
    const id = "studioDownloadBanner";
    let ban = document.getElementById(id);
    if (!ban) {
      ban = document.createElement("div");
      ban.id = id;
      ban.style.cssText =
        "position:fixed;left:12px;right:12px;bottom:72px;z-index:10050;" +
        "background:#161a24;border:1px solid #3b82f6;border-radius:12px;" +
        "padding:12px 14px;box-shadow:0 12px 40px rgba(0,0,0,.45);" +
        "display:flex;flex-wrap:wrap;gap:10px;align-items:center;" +
        "font-size:14px;color:#fff";
      document.body.appendChild(ban);
    }
    const url = "/download/" + encodeURIComponent(String(output).replace(/^\/+/, ""))
      + "?t=" + Date.now();
    const label = opts.polish
      ? "Polish ready — this is the hygiene cut (silence/zooms/B-roll), not Instant Export."
      : opts.timeline
      ? "Timeline export ready — full edited video (not Instant Export / audio-only)."
      : "Export ready — tap Download to save the MP4.";
    ban.innerHTML =
      `<span style="flex:1;min-width:140px;line-height:1.35">${label}</span>` +
      `<a class="btn btn-primary" href="${url}" download style="text-decoration:none;white-space:nowrap">⬇ Download MP4</a>` +
      `<button type="button" class="btn btn-secondary" data-dismiss style="white-space:nowrap">Dismiss</button>`;
    const dismiss = ban.querySelector("[data-dismiss]");
    if (dismiss) dismiss.onclick = () => ban.remove();
  }

  function triggerVideoDownload(output, opts) {
    if (!output) return;
    opts = opts || {};
    const name = String(output).split("/").pop() || "export.mp4";
    const url = "/download/" + encodeURIComponent(name) + "?t=" + Date.now();
    try {
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      a.rel = "noopener";
      a.style.display = "none";
      document.body.appendChild(a);
      a.click();
      setTimeout(() => a.remove(), 500);
    } catch (e) { /* iOS may block programmatic click after async */ }
    showDownloadReadyBanner(output, opts);
  }
  window.triggerVideoDownload = triggerVideoDownload;
  window.showDownloadReadyBanner = showDownloadReadyBanner;

  function showExportDone(output, opts) {
    opts = opts || {};
    if (!output) return;
    const isMobile = !!(window.matchMedia && window.matchMedia("(max-width: 900px)").matches);
    // Desktop Instant Export lands on Ingest where the classic download link lives.
    // Timeline / mobile stay put so the user downloads the correct file.
    if (!opts.stayOnTab && !opts.timeline && !isMobile && typeof setActiveTab === "function") {
      setActiveTab("ingest");
    }
    if (barFill) barFill.style.width = "100%";
    if (progress) progress.classList.add("hidden");
    if (result) result.classList.remove("hidden");
    if (player) {
      player.src = "/preview/" + output + "?t=" + Date.now();
      try { player.load(); } catch (e) { /* ignore */ }
    }
    if (dl) {
      dl.href = "/download/" + output + "?t=" + Date.now();
      dl.setAttribute("download", String(output).split("/").pop() || "export.mp4");
    }
    if (renderBtn) renderBtn.disabled = false;
    if (statusText) {
      statusText.textContent = opts.timeline
        ? "Done — Timeline MP4 ready"
        : "Done — download ready";
    }
    try {
      result?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    } catch (e) { /* ignore */ }
    // Render makes the video; it does not take it. Downloading on every
    // render drops a file in your Downloads folder for every iteration,
    // and most renders are iterations. The banner carries the button.
    showDownloadReadyBanner(output, { timeline: !!opts.timeline });
  }

  window.showExportProgressUpdate = showExportProgressUpdate;
  window.showExportDone = showExportDone;

  async function renderCurrentJobDirect() {
    if (!currentJobId) throw new Error("No active video.");
    const edited = (typeof collectEditedWords === "function")
      ? collectEditedWords({ silent: true })
      : [];
    const words = (edited && edited.length) ? edited : (currentWords || []);
    if (!words.length) {
      throw new Error("No transcript words to burn. Wait until Ingest shows ready.");
    }
    currentWords = words;
    if (typeof flushCaptionLookToJob === "function") {
      try { await flushCaptionLookToJob(); } catch (e) { /* best-effort */ }
    }
    const style = typeof getStyle === "function" ? getStyle() : {};
    const audio = typeof getAudio === "function" ? getAudio() : {};
    const emojiRules = typeof getEmojiRules === "function" ? getEmojiRules() : [];
    showExportProgress("Sending Instant Export…");
    if (renderBtn) renderBtn.disabled = true;
    const res = await fetch("/render", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: currentJobId,
        words,
        style,
        audio,
        emoji_rules: emojiRules,
      }),
    });
    const job = await res.json();
    if (!res.ok || job.error) throw new Error(job.error || ("HTTP " + res.status));
    pollRender(job.job_id);
  }

  window.runInstantExport = async function runInstantExport(opts) {
    opts = opts || {};
    if (_exportBusy) return;
    _exportBusy = true;
    const headerBtn = $("headerExportBtn");
    const readyBtn = $("readyInstantExportBtn");
    const mobileBtn = $("mobileExportBtn");
    const prevHeader = headerBtn ? headerBtn.textContent : "";
    try {
      if (headerBtn) { headerBtn.disabled = true; headerBtn.textContent = "Exporting…"; }
      if (readyBtn) readyBtn.disabled = true;
      if (mobileBtn) mobileBtn.disabled = true;

      // A Timeline project with Main clips can always be exported — that path
      // bakes the edit and needs no words. Only the captions-only source-job
      // export genuinely requires a transcript.
      const _hasMainNow = !!(window.timelineHasMainClips && window.timelineHasMainClips());
      if (!_hasMainNow && typeof hasReadyTranscript === "function" && !hasReadyTranscript()) {
        alert(
          "Nothing to export yet.\n\n" +
          "Instant Export bakes captions onto a transcribed video — drop one on Ingest " +
          "and wait for ready.\n\n" +
          "Building a recap? Assign media to a scene and press Apply first; " +
          "Export then renders your Timeline (no transcription needed)."
        );
        if (typeof setActiveTab === "function") setActiveTab("ingest");
        return;
      }

      if (window.StudioLogger) StudioLogger.action("instantExport", "click", activeStudioTab());

      if (typeof flushCaptionLookToJob === "function" && currentJobId) {
        try { await flushCaptionLookToJob(); } catch (e) { /* best-effort */ }
      }

      const tabName = activeStudioTab();

      // Prefer Timeline bake whenever a project has Main clips — even if the
      // user is on Caption look / Ingest. Instant Export of the source job is
      // captions-only and is NOT the edited Timeline.
      const hasMain = !!(window.timelineHasMainClips && window.timelineHasMainClips());
      if (!opts.forceJobRender && hasMain && typeof window.renderTimelineVideo === "function") {
        if (typeof setActiveTab === "function" && tabName !== "editor") {
          setActiveTab("editor");
        }
        showExportProgress("Rendering Timeline… (full edited video)", { stayOnTab: true });
        const s = await window.renderTimelineVideo();
        if (s && s.output) {
          showExportDone(s.output, {
            jobId: s.job_id || (window.tl && window.tl.job_id),
            stayOnTab: true,
            timeline: true,
          });
        }
        return;
      }

      if (tabName === "highlights") {
        const batchBtn = $("batchExportBtn");
        if (batchBtn && !batchBtn.disabled) {
          batchBtn.click();
          return;
        }
      }

      if ($("clipAssemblyBar") && !$("clipAssemblyBar").classList.contains("hidden")) {
        const expAss = $("clipAssemblyExport");
        if (expAss && !expAss.disabled) {
          expAss.click();
          return;
        }
      }

      // Default: burn current job captions → MP4 (no Timeline Main clips).
      await renderCurrentJobDirect();
    } catch (e) {
      alert("Instant Export failed: " + (e && e.message ? e.message : e));
      if (renderBtn) renderBtn.disabled = false;
      if (progress) progress.classList.add("hidden");
    } finally {
      _exportBusy = false;
      if (headerBtn) { headerBtn.disabled = false; headerBtn.textContent = prevHeader || "Export"; }
      if (readyBtn) readyBtn.disabled = false;
      if (mobileBtn) mobileBtn.disabled = false;
    }
  };

  const headerBtn = $("headerExportBtn");
  if (headerBtn) {
    headerBtn.addEventListener("click", () => window.runInstantExport());
  }
  const readyExport = $("readyInstantExportBtn");
  if (readyExport) {
    readyExport.addEventListener("click", () => window.runInstantExport({ forceJobRender: true }));
  }
})();

// ---- Batch Export All Shorts Handler ----
(function() {
  const batchBtn = $("batchExportBtn");
  if (!batchBtn) return;

  batchBtn.addEventListener("click", async () => {
    if (!currentJobId) { alert("No active job. Upload a video first."); return; }
    
    // Collect highlight cards from DOM or state
    const cards = document.querySelectorAll(".hl-card");
    if (!cards || cards.length === 0) {
      alert("No clip suggestions available yet. Click 'Find highlights' first!");
      return;
    }

    batchBtn.disabled = true;
    batchBtn.textContent = "⏳ Generating ZIP Batch…";

    try {
      const clipsToRender = [];
      cards.forEach(card => {
        const titleEl = card.querySelector(".hl-title strong");
        const inputs = card.querySelectorAll(".hl-time-edit input");
        let start = 0, end = 0;
        if (inputs.length >= 2) {
          start = _parseTime(inputs[0].value) || 0;
          end = _parseTime(inputs[1].value) || 0;
        }
        if (end > start) {
          clipsToRender.push({
            start_time: start,
            end_time: end,
            title: titleEl ? titleEl.textContent.trim() : "Viral Short",
            headline: $("headlineBanner") ? $("headlineBanner").value.trim() : "",
          });
        }
      });

      if (clipsToRender.length === 0) throw new Error("No valid clips found to export.");

      const style = await flushCaptionLookToJob();
      const res = await fetch("/batch-render-clips", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          source_job_id: currentJobId,
          clips: clipsToRender,
          style: style,
          format_zip: true,
        }),
      });

      const j = await res.json();
      if (j.error) throw new Error(j.error);

      // Trigger automatic browser download of ZIP
      if (j.download_url) {
        const a = document.createElement("a");
        a.href = j.download_url;
        a.download = j.zip_filename || "viral_shorts_batch.zip";
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
      }

      batchBtn.textContent = "✓ Batch Exported (ZIP)!";
      if (window.StudioLogger) StudioLogger.net("POST", "/batch-render-clips", 200, 0, clipsToRender.length);
      setTimeout(() => {
        batchBtn.disabled = false;
        batchBtn.textContent = "🚀 Batch Export All Shorts (ZIP / MP4)";
      }, 3000);
    } catch (e) {
      alert("Batch export failed: " + e.message);
      batchBtn.disabled = false;
      batchBtn.textContent = "🚀 Batch Export All Shorts (ZIP / MP4)";
      if (window.StudioLogger) StudioLogger.error("batchExport", e, 0, "Batch export failed");
    }
  });
})();

// ---- CapCut Viral Templates (rich packs from server CAPCUT_TEMPLATES) ----
const CAPCUT_TEMPLATES = (typeof window !== "undefined" && window.CAPCUT_TEMPLATES && Object.keys(window.CAPCUT_TEMPLATES).length)
  ? window.CAPCUT_TEMPLATES
  : {
      podcast_interview: {
        canvas: "9x16", font: "Montserrat Thin Black", size: 64,
        primary: "#FFFFFF", highlight: "#FFD60A", accent: "#00FF88", group: 2,
        headline: "Mind-Blowing Secret", viral_preset: "hormozi", speaker_colors: true,
        speaker_color_map: { SPEAKER_00: "#FFD700", SPEAKER_01: "#00E5FF" },
        reframe: { enabled: true, top_panel: "active", bottom_panel: "full" },
        punch_zoom: { enabled: false }, auto_overlays: false, broll_mode: "auto",
        broll_placement: "pip", broll_scope: "full",
      },
      capcut_reels: {
        canvas: "9x16", font: "Integral CF", size: 68,
        primary: "#FFFFFF", highlight: "#00F2EA", accent: "#FF0055", group: 1,
        headline: "", viral_preset: "mrbeast", speaker_colors: false,
        punch_zoom: { enabled: true, intensity: "med" }, auto_overlays: true,
        broll_mode: "auto", broll_placement: "pip", broll_scope: "full",
      },
      product_spotlight: {
        canvas: "9x16", font: "Anton", size: 72,
        primary: "#00FF88", highlight: "#FF00FF", accent: "#00CFFF", group: 3,
        headline: "📍 Featured Product", viral_preset: "neon", speaker_colors: false,
        punch_zoom: { enabled: true, intensity: "high" }, color_grade: "warm",
        auto_overlays: true, broll_mode: "auto", broll_placement: "center",
        broll_scope: "selected",
      },
      cinematic_vlog: {
        canvas: "16x9", font: "DM Sans", size: 56,
        primary: "#F8FAFC", highlight: "#6366F1", accent: "#EC4899", group: 4,
        headline: "", viral_preset: "karaoke", speaker_colors: false,
        punch_zoom: { enabled: false },
        ken_burns: { enabled: true, direction: "in", intensity: "low" },
        color_grade: "cinematic", auto_overlays: false, broll_mode: "auto",
        broll_placement: "center", broll_scope: "playhead",
      },
      capcut_always: {
        label: "Always · Photo Match",
        ai_edit_pack: "default",
        canvas: "9x16", font: "Montserrat Thin Black", size: 62,
        primary: "#FFFFFF", highlight: "#FFE566", accent: "#FF6B9A", group: 2,
        headline: "", viral_preset: "hormozi", speaker_colors: false,
        punch_zoom: { enabled: false },
        ken_burns: { enabled: true, direction: "in", intensity: "med" },
        color_grade: "warm", auto_overlays: true, photo_match: true,
        use_ai_photos: false, broll_mode: "photo", broll_placement: "center",
        broll_scope: "full",
        brand_kit: { apply_logo: true, apply_colors: true, caption_preset: "hormozi" },
      },
    };

window._activeCapcutKey = window._activeCapcutKey || "podcast_interview";

function _setSelectOptionValue(sel, value) {
  if (!sel || value == null) return;
  const font = String(value);
  if ([...sel.options].some((o) => o.value === font)) {
    sel.value = font;
    return;
  }
  const soft = [...sel.options].find((o) =>
    o.value.toLowerCase().includes(font.split(" ")[0].toLowerCase())
  );
  if (soft) sel.value = soft.value;
}

function applyCapcutTemplateToUi(tKey, opts) {
  opts = opts || {};
  const t = CAPCUT_TEMPLATES[tKey];
  if (!t) return null;
  window._activeCapcutKey = tKey;
  window._pendingCapcutTemplate = t;

  // Caption recipes no longer select a pacing pack. There is one look.
  const aiPack = "default";
  t.ai_edit_pack = aiPack;
  if (typeof _aiEditPackId !== "undefined") {
    try { _aiEditPackId = aiPack; } catch (e) { /* optional */ }
  }
  window._preferredAiEditPack = aiPack;

  if ($("font")) _setSelectOptionValue($("font"), t.font);
  if ($("group") && t.group != null) {
    $("group").value = t.group;
    if ($("groupVal")) $("groupVal").textContent = t.group;
  }
  if ($("size") && t.size != null) {
    $("size").value = t.size;
    if ($("sizeVal")) $("sizeVal").textContent = t.size;
  }
  if ($("headlineBanner") && t.headline != null) $("headlineBanner").value = t.headline;
  if ($("speakerColorsEnabled")) $("speakerColorsEnabled").checked = !!t.speaker_colors;
  if (t.speaker_color_map && typeof syncSpeakerColorPickers === "function") {
    try {
      syncSpeakerColorPickers(Object.keys(t.speaker_color_map));
      Object.entries(t.speaker_color_map).forEach(([id, color]) => {
        const inp = document.querySelector(`[data-speaker-color="${id}"]`);
        if (inp && color) inp.value = color;
      });
    } catch (e) { /* optional */ }
  }

  if (t.punch_zoom) {
    if ($("punchZoomEnabled")) $("punchZoomEnabled").checked = !!t.punch_zoom.enabled;
    if ($("punchZoomIntensity") && t.punch_zoom.intensity) {
      $("punchZoomIntensity").value = t.punch_zoom.intensity;
    }
  } else if ($("punchZoomEnabled")) {
    $("punchZoomEnabled").checked = false;
  }

  if (t.reframe) {
    if ($("reframeEnabled")) $("reframeEnabled").checked = !!t.reframe.enabled;
    if ($("reframeTopSelect") && t.reframe.top_panel) $("reframeTopSelect").value = t.reframe.top_panel;
    if ($("reframeBottomSelect") && t.reframe.bottom_panel) $("reframeBottomSelect").value = t.reframe.bottom_panel;
  }

  const preset = t.viral_preset || ({
    podcast_interview: "hormozi",
    capcut_reels: "mrbeast",
    product_spotlight: "neon",
    cinematic_vlog: "karaoke",
    capcut_always: "hormozi",
  })[tKey];
  const presetBtn = preset
    ? document.querySelector(`#viralPresets .theme[data-preset="${preset}"]`)
    : null;
  if (presetBtn && !opts.skipPresetClick) {
    presetBtn.click();
  } else {
    if ($("primary") && t.primary) $("primary").value = t.primary;
    if ($("highlight") && t.highlight) $("highlight").value = t.highlight;
    if ($("accent") && t.accent) $("accent").value = t.accent;
  }

  // Re-apply pack-specific colors/fonts after viral preset may overwrite them.
  if ($("primary") && t.primary) $("primary").value = t.primary;
  if ($("highlight") && t.highlight) $("highlight").value = t.highlight;
  if ($("accent") && t.accent) $("accent").value = t.accent;
  if ($("font")) _setSelectOptionValue($("font"), t.font);
  if ($("group") && t.group != null) {
    $("group").value = t.group;
    if ($("groupVal")) $("groupVal").textContent = t.group;
  }

  const hint = $("capcutTemplateHint");
  if (hint) {
    if (tKey === "capcut_always" || t.photo_match) {
      hint.innerHTML = "<strong>" + (t.label || tKey) + "</strong> → AI Edit pack <strong>"
        + aiPack + "</strong>. "
        + "Matches stills to spoken keywords (stock or Gemini AI photos) with Ken Burns. "
        + "Run <strong>Find highlights</strong>, then <strong>AI Edit…</strong>.";
    } else {
      hint.innerHTML = "<strong>" + (t.label || tKey) + "</strong> → AI Edit pack <strong>"
        + aiPack + "</strong>. "
        + "Find highlights, then <strong>AI Edit…</strong> on a card for cuts/zooms. "
        + "Caption Look stays for fonts/colors/brand only.";
    }
  }

  if (typeof scheduleDraftSave === "function") scheduleDraftSave();
  if (typeof updateFontPreview === "function") updateFontPreview();
  return t;
}

window.applyCapcutTemplateToUi = applyCapcutTemplateToUi;

const capcutTemplateEl = document.getElementById("capcutTemplate");
if (capcutTemplateEl) {
  capcutTemplateEl.addEventListener("change", () => {
    applyCapcutTemplateToUi(capcutTemplateEl.value);
  });
}

// ---- Custom Brand Preset Saver ----
// A saved look now goes to the SERVER as a style pack, not only to this
// browser's localStorage. That matters for two reasons: localStorage dies with
// the cache and is invisible to every other device, and a server-side pack
// shows up in the AI Edit pack picker beside Default, so a look you
// kept can drive a whole edit instead of only the caption controls.
// localStorage is still written, as a fallback for when the save fails.
window.saveCustomBrandPreset = async function (name) {
  let style = {};
  try {
    style = typeof getStyle === "function" ? getStyle() : {};
  } catch (e) {
    brandPresetNote("Could not read the current settings: " + e.message);
    return null;
  }
  if (!style || !Object.keys(style).length) {
    brandPresetNote("There are no caption settings to save yet.");
    return null;
  }

  // Keep the local copy regardless, so a server failure costs nothing.
  try { localStorage.setItem("_customBrandPreset", JSON.stringify(style)); } catch (e) {}

  let label = (name && name !== "custom") ? String(name) : "";
  if (!label) {
    label = (window.prompt("Name this look (it will appear in the AI Edit packs):",
                           "My look") || "").trim();
    if (!label) { brandPresetNote("Saved in this browser only (no name given)."); return null; }
  }

  try {
    const res = await fetch("/style-packs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ label: label, style: style }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.error) {
      throw new Error(data.error || ("HTTP " + res.status));
    }
    brandPresetNote('Saved as "' + label + '" — it is now one of the AI Edit packs.');
    return data.id || null;
  } catch (e) {
    console.error("Failed to save style pack", e);
    brandPresetNote("Saved in this browser only — the server refused: " + e.message);
    return null;
  }
};

/** Saved packs from the server, newest first. [] on any failure. */
window.listSavedStylePacks = async function () {
  try {
    const res = await fetch("/style-packs");
    if (!res.ok) return [];
    const data = await res.json();
    return (data.packs || []).filter((p) => p.source && p.source !== "builtin");
  } catch (e) {
    return [];
  }
};

window.deleteSavedStylePack = async function (id) {
  try {
    const res = await fetch("/style-packs/" + encodeURIComponent(id), { method: "DELETE" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.error) throw new Error(data.error || ("HTTP " + res.status));
    brandPresetNote("Deleted.");
    return true;
  } catch (e) {
    brandPresetNote("Could not delete it: " + e.message);
    return false;
  }
};

const saveBrandPresetBtn = $("saveBrandPresetBtn");
if (saveBrandPresetBtn) {
  saveBrandPresetBtn.onclick = async () => {
    saveBrandPresetBtn.disabled = true;
    try { await window.saveCustomBrandPreset(); }
    finally { saveBrandPresetBtn.disabled = false; }
  };
}
const loadBrandPresetBtn = $("loadBrandPresetBtn");
if (loadBrandPresetBtn) {
  loadBrandPresetBtn.onclick = () => window.loadCustomBrandPreset();
}

// Brand logo (Branding tab) — upload once, apply with Apply → Timeline.
window._brandLogoAssetId = window._brandLogoAssetId || null;

(function wireBrandLogo() {
  const input = $("brandLogoInput");
  const clearBtn = $("brandLogoClearBtn");
  const status = $("brandLogoStatus");
  const preview = $("brandLogoPreview");
  if (!input) return;

  const setUi = (assetId, note) => {
    window._brandLogoAssetId = assetId || null;
    if (status) status.textContent = note || (assetId ? `Logo ready (${assetId.slice(0, 8)}…)` : "Optional — applied when you hit Apply → Timeline");
    if (preview) {
      if (assetId) {
        preview.src = "/asset/" + assetId + "?t=" + Date.now();
        preview.style.display = "inline-block";
      } else {
        preview.removeAttribute("src");
        preview.style.display = "none";
      }
    }
  };

  input.addEventListener("change", async () => {
    const file = input.files && input.files[0];
    if (!file) return;
    if (status) status.textContent = "Uploading logo…";
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch("/upload-asset", { method: "POST", body: fd });
      const j = await res.json();
      if (!res.ok || j.error) throw new Error(j.error || res.statusText);
      setUi(j.asset_id, "Logo uploaded — Apply → Timeline to place it");
      if (window.StudioLogger) StudioLogger.clip("brand_logo_upload", j.asset_id);
    } catch (e) {
      setUi(null, "Logo upload failed: " + e.message);
      alert("Logo upload failed: " + e.message);
    } finally {
      input.value = "";
    }
  });

  if (clearBtn) {
    clearBtn.onclick = () => setUi(null, "Logo cleared");
  }
})();

async function applyBrandingToTimeline() {
  // Caption Look → Timeline: look/brand only (not storytelling cuts).
  const style = typeof flushCaptionLookToJob === "function"
    ? await flushCaptionLookToJob()
    : (typeof captionLookStyle === "function" ? captionLookStyle() : getStyle());
  if (typeof window.ensureTimelineInit === "function") {
    await window.ensureTimelineInit();
  }
  if (typeof window.openTimelineEditor === "function" && currentJobId) {
    const needOpen = !(window.timelineHasMainClips && window.timelineHasMainClips());
    if (needOpen) {
      await window.openTimelineEditor(currentJobId);
    }
  }
  if (typeof window.applyTimelineBranding !== "function") {
    alert("Timeline Editor is not available.");
    return;
  }
  const opts = {};
  if (window._brandLogoAssetId) {
    opts.logo = {
      asset_id: window._brandLogoAssetId,
      x: 0.04, y: 0.04, w: 0.18, opacity: 0.9,
    };
  }
  window.applyTimelineBranding(style, opts);
  setActiveTab("editor");
  if (window.StudioLogger) {
    StudioLogger.clip("branding_to_timeline", "look only" + (opts.logo ? " + logo" : ""));
  }
}

const applyBrandingToTimelineBtn = $("applyBrandingToTimelineBtn");
if (applyBrandingToTimelineBtn) {
  applyBrandingToTimelineBtn.onclick = () => {
    applyBrandingToTimeline().catch((e) => alert("Could not apply branding: " + e.message));
  };
}

// One table maps each style key to the control holding it. getStyle() reads
// the controls; this writes them back. Driving both ends from one list is how
// a saved preset stops silently losing settings: the previous loader restored
// 8 of the ~24 keys getStyle() produces, so position, caps, shadow, grouping,
// quality boost, the hook settings, punch zoom and silence tightening were all
// dropped on every load without a word.
const STYLE_CONTROLS = [
  // [style key, element id, kind, value-label id, label suffix]
  ["font_name",           "font",              "value"],
  ["font_size",           "size",              "number",  "sizeVal"],
  ["primary_color",       "primary",           "value"],
  ["highlight_color",     "highlight",         "value"],
  ["accent_color",        "accent",            "value"],
  ["outline_color",       "outlineColor",      "value"],
  ["outline_width",       "outlineWidth",      "number",  "owVal"],
  ["shadow",              "shadow",            "checked"],
  ["position_y",          "posY",              "number",  "posVal", "%"],
  ["all_caps",            "allCaps",           "checked"],
  ["group_size",          "group",             "number",  "groupVal"],
  ["smooth_timings",      "smoothTimings",     "checked"],
  ["punchword_emphasis",  "punchwordEmphasis", "checked"],
  ["quality_boost",       "qualityBoost",      "checked"],
  ["headline_banner",     "headlineBanner",    "value"],
  ["hook_font",           "hookFont",          "value"],
  ["hook_duration",       "hookDuration",      "number"],
];

// Nested blocks, which the flat table cannot express. bg_music is deliberately
// absent: it hangs off an uploaded file, so restoring its numbers without the
// audio would be a lie. speaker_colors is handled separately because the
// speaker list is dynamic, hook_mode because it is derived from a checkbox
// rather than stored on one, and hook_title because it is computed.
const NESTED_STYLE_CONTROLS = [
  ["reframe",          "enabled",      "reframeEnabled",      "checked"],
  ["reframe",          "top_panel",    "reframeTopSelect",    "value"],
  ["reframe",          "bottom_panel", "reframeBottomSelect", "value"],
  ["punch_zoom",       "enabled",      "punchZoomEnabled",    "checked"],
  ["punch_zoom",       "intensity",    "punchZoomIntensity",  "value"],
  ["tighten_silences", "enabled",      "tightenEnabled",      "checked"],
  ["tighten_silences", "max_gap",      "tightenMaxGap",       "value"],
  ["tighten_silences", "target_gap",   "tightenTargetGap",    "value"],
  ["tighten_silences", "crossfade",    "tightenCrossfade",    "checked"],
];

// The on-page banner, which a phone can actually see, falling back to alert()
// if the banner script has not loaded. The old code used alert() even for
// success, which is three taps on a phone to dismiss.
function brandPresetNote(msg) {
  if (window.__studioNote) window.__studioNote(msg);
  else alert(msg);
}

function applyStyleToControls(style) {
  const missing = [];
  STYLE_CONTROLS.forEach(([key, id, kind, labelId, suffix]) => {
    if (style[key] === undefined || style[key] === null) return;
    const el = document.getElementById(id);
    if (!el) { missing.push(key); return; }
    if (kind === "checked") el.checked = !!style[key];
    else el.value = style[key];
    if (labelId) {
      const lab = document.getElementById(labelId);
      if (lab) lab.textContent = style[key] + (suffix || "");
    }
  });
  NESTED_STYLE_CONTROLS.forEach(([key, sub, id, kind]) => {
    const block = style[key];
    if (!block || block[sub] === undefined || block[sub] === null) return;
    const el = document.getElementById(id);
    if (!el) { missing.push(key + "." + sub); return; }
    if (kind === "checked") el.checked = !!block[sub];
    else el.value = block[sub];
  });
  // hook_mode is derived from a checkbox rather than stored on one.
  if (style.hook_mode !== undefined && document.getElementById("hookFullBanner")) {
    document.getElementById("hookFullBanner").checked = style.hook_mode === "banner";
  }
  // Speaker colours: the speaker list is dynamic, so the pickers are built
  // from the saved keys before their values are written.
  const sc = style.speaker_colors;
  const scOn = document.getElementById("speakerColorsEnabled");
  if (sc && Object.keys(sc).length > 0 && scOn) {
    scOn.checked = true;
    if (typeof syncSpeakerColorPickers === "function") {
      syncSpeakerColorPickers(Object.keys(sc));
    }
    Object.entries(sc).forEach(([id, color]) => {
      const inp = document.querySelector('[data-speaker-color="' + id + '"]');
      if (inp && color) inp.value = color;
    });
  }
  return missing;
}

window.loadCustomBrandPreset = async function () {
  // Server-side packs first: they survive a cleared cache and are the ones
  // the AI Edit picker shows, so loading anything else would be confusing.
  let style = null;
  try {
    const res = await fetch("/style-packs");
    if (res.ok) {
      const body = await res.json();
      const saved = body.saved || {};
      const ids = Object.keys(saved);
      if (ids.length === 1) {
        style = saved[ids[0]].style || null;
      } else if (ids.length > 1) {
        const menu = ids.map((id, i) => (i + 1) + ") " + (saved[id].label || id)).join("\n");
        const pick = window.prompt("Which look?\n" + menu, "1");
        const idx = parseInt(pick, 10) - 1;
        if (!(idx >= 0 && idx < ids.length)) return;   // cancelled
        style = saved[ids[idx]].style || null;
      }
    }
  } catch (e) {
    // Fall through to the browser copy.
  }

  let data = style ? JSON.stringify(style) : null;
  if (!data) {
    try {
      data = localStorage.getItem("_customBrandPreset");
    } catch (e) {
      brandPresetNote("Couldn't read saved presets in this browser.");
      return;
    }
  }
  if (!data) { brandPresetNote("No saved brand preset yet."); return; }
  try {
    const missing = applyStyleToControls(JSON.parse(data));
    if (typeof scheduleDraftSave === "function") scheduleDraftSave();
    if (typeof updateFontPreview === "function") updateFontPreview();
    brandPresetNote(missing.length
      ? "Brand preset loaded (" + missing.length + " setting(s) had no control)."
      : "Brand preset loaded.");
  } catch (e) {
    console.error("Failed to load preset", e);
    brandPresetNote("Couldn't load the brand preset: " + e.message);
  }
};

// ---- Auto-Fetch B-Roll & Overlays (legacy branding button, if present) ----
const autoFetchOverlaysBtn = document.getElementById("autoFetchOverlaysBtn");
if (autoFetchOverlaysBtn) {
  autoFetchOverlaysBtn.addEventListener("click", async () => {
    try {
      autoFetchOverlaysBtn.disabled = true;
      autoFetchOverlaysBtn.textContent = "Fetching...";
      if (typeof window.ensureTimelineInit === "function") {
        await window.ensureTimelineInit();
      }
      if (typeof window.addOverlayClip !== "function") {
        throw new Error("Timeline overlays are not available yet.");
      }
      const body = {
        job_id: currentJobId || undefined,
        words: (typeof currentWords !== "undefined" && currentWords.length) ? currentWords : undefined,
        budget: 5,
        mode: "auto",
        placement: "pip",
      };
      const res = await fetch("/fetch-auto-overlays", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (data.error) throw new Error(data.error);
      const list = data.overlays || [];
      for (const overlay of list) {
        await window.addOverlayClip(overlay);
      }
      if (typeof setActiveTab === "function") setActiveTab("editor");
      alert(list.length
        ? `Added ${list.length} keyword overlay${list.length === 1 ? "" : "s"} to the Timeline.`
        : "No keyword moments found to overlay.");
    } catch (e) {
      alert("Failed to fetch overlays: " + e.message);
    } finally {
      autoFetchOverlaysBtn.disabled = false;
      autoFetchOverlaysBtn.textContent = "Auto-Fetch B-Roll & Overlays";
    }
  });
}

// ---- Template setup windows -----------------------------------------
// A card opens one of these. Media is chosen INSIDE the window and the
// upload runs here with progress, so the template stays in charge from tap
// to Timeline. Previously a card fired a bare file picker and left the user
// on Ingest with Instant Export as the loudest button on screen.
const TEMPLATE_SETUPS = {
  // Not a template: the door for "I have a video, tell me what it is". It
  // uploads and transcribes like the others, then shows what was found and
  // which of the templates below fit, instead of building anything itself.
  auto: {
    title: "\u2728 Start with your video",
    lead: "Add one video or several. They are listened to and looked at first, then you choose what to make.",
    multi: true,
    fields: [],
    // Videos already in the app are listed open, to be ticked, rather than
    // behind a button: here choosing the footage is the whole of the form.
    pickOpen: true,
    goLabel: "See what this is \u2192",
    goLabelMany: "See what these are \u2192",
    busyLabel: "Working\u2026",
  },
  tocamera: {
    title: "🎤 To camera",
    lead: "One take, cut down and captioned. Add the video, say what it's for.",
    multi: false,
    fields: [
      { key: "brief", type: "textarea", label: "What do you want out of this video?",
        placeholder: "e.g. keep the story about the first event, cut the rambling intro, land on the invite",
        hint: "This guides the cut, not just the captions. Leave blank for a straight tidy-up." },
      { key: "target_sec", type: "number", label: "Target length (seconds)", value: 60, min: 15, max: 600 },
      { key: "tighten", type: "check", label: "Remove long pauses and filler", value: true },
    ],
  },
  interviews: {
    title: "🎙 Interviews",
    lead: "Different people, one reel. Add each interview and set who's who.",
    multi: true,
    fields: [
      { key: "brief", type: "textarea", label: "What's the piece about?",
        placeholder: "e.g. what the neighbourhood wants from the new development",
        hint: "Used to pick which answers earn their place." },
      { key: "arrange", type: "select", label: "Arrange by", value: "topic",
        options: [["topic", "Topic — group similar answers"], ["order", "The order I added them"]] },
      { key: "target_sec", type: "number", label: "Target length (seconds)", value: 90, min: 20, max: 900 },
    ],
    perFile: { key: "speaker", label: "Who is this?", placeholder: "Name" },
  },
  session: {
    title: "📹 Session",
    lead: "One sitting recorded across several takes. Add them in the order they happened.",
    multi: true,
    fields: [
      { key: "brief", type: "textarea", label: "What should the finished piece cover?",
        placeholder: "e.g. the walkthrough from arrival to the rooftop, skip the retakes",
        hint: "Used to drop duplicate takes and keep the through-line." },
      { key: "arrange", type: "select", label: "Order", value: "chronological",
        options: [["chronological", "Chronological — as recorded"], ["order", "The order I added them"]] },
      { key: "drop_retakes", type: "check", label: "Drop obvious retakes of the same line", value: true },
      { key: "target_sec", type: "number", label: "Target length (seconds)", value: 120, min: 20, max: 1800 },
    ],
  },
  shorts: {
    title: "⚡ Shorts",
    lead: "One video, many clips. Add the video and say how many you want.",
    multi: false,
    fields: [
      { key: "brief", type: "textarea", label: "What makes a good clip here?",
        placeholder: "e.g. moments where she explains why the venue matters",
        hint: "Optional. Guides which moments get picked." },
      { key: "count", type: "number", label: "How many clips", value: 5, min: 1, max: 20 },
      { key: "clip_sec", type: "number", label: "Roughly how long each (seconds)", value: 30, min: 10, max: 180 },
    ],
  },
};

// The server looks at up to this many videos at once.
const TPL_MAX_VIDEOS = 12;

let _tplSetupKey = null;
let _tplSetupFiles = [];
let _tplSetupBusy = false;
// Values a suggestion filled in for THIS video. They sit over the saved
// ones for one opening only: "5 clips" suggested for a 9-minute interview
// must not become the default for the next 40-second clip.
let _tplSetupPreset = null;
// What the video was found to be, when the window was opened from a
// suggestion. Lets the settings say where their numbers came from, and
// offers the way back to the other suggestions.
let _tplSetupFrom = null;
// The last "what this is" answer, so going back does not ask again.
let _tplLastVerdict = null;

/** Clips already in the app with a transcript behind them. */
function _tplExistingClips() {
  const ids = (typeof _loadJobIds === "function") ? _loadJobIds() : [];
  const out = [];
  ids.forEach((id) => {
    const m = jobsById[id];
    if (!m || m.video_available === false) return;
    if (!(m.has_words || m.status === "awaiting_edit" || m.status === "done")) return;
    if (m.is_timeline) return;
    out.push({ job_id: id, name: m.filename || id.slice(0, 8) });
  });
  return out;
}

function _tplCfgKey(key) { return "templateConfig:" + key; }

function _tplLoadCfg(key) {
  try { return JSON.parse(localStorage.getItem(_tplCfgKey(key)) || "{}") || {}; }
  catch (e) { return {}; }
}
function _tplSaveCfg(key, cfg) {
  try { localStorage.setItem(_tplCfgKey(key), JSON.stringify(cfg)); } catch (e) { /* ignore */ }
}

/**
 * Open a template's setup window.
 *
 * opts.files  -- videos to start with ({kind:"file"|"job", ...}), so a drop
 *                on the welcome screen or a suggestion never asks twice.
 * opts.preset -- values for this opening only (see _tplSetupPreset).
 * opts.from   -- the verdict that led here, when a suggestion did.
 * opts.start  -- begin straight away; the video is already chosen.
 */
function openTemplateSetup(key, opts) {
  const spec = TEMPLATE_SETUPS[key];
  if (!spec) return false;
  opts = opts || {};
  const box = $("tplSetup");
  if (!box) return false;
  _tplSetupKey = key;
  _tplSetupFiles = Array.isArray(opts.files)
    ? opts.files.filter(Boolean).slice(0, spec.multi ? TPL_MAX_VIDEOS : 1) : [];
  _tplSetupPreset = (opts.preset && typeof opts.preset === "object") ? opts.preset : null;
  _tplSetupFrom = opts.from || null;
  _tplSetupBusy = false;
  $("tplSetupTitle").textContent = spec.title;
  $("tplSetupLead").textContent = spec.lead;
  const status = $("tplSetupStatus");
  if (status) { status.hidden = true; status.textContent = ""; }
  const go = $("tplSetupGo");
  if (go) { go.hidden = false; go.disabled = false; go.textContent = spec.goLabel || "Build →"; }
  _tplRenderSetupBody();
  box.hidden = false;
  if (opts.start && _tplSetupFiles.length) runTemplateBuild();
  return true;
}

// ---- How this kind of video is edited --------------------------------------
// One profile per template, kept on the server for every video of that kind:
// pace, caption look, who gets a name plate, and which cues earn a graphic.
let _tplProfiles = null;
let _tplProfileOpen = false;

async function _tplLoadProfiles(force) {
  if (_tplProfiles && !force) return _tplProfiles;
  try {
    const r = await fetch("/type-profiles");
    const data = await r.json();
    if (r.ok && data && data.profiles) _tplProfiles = data;
  } catch (e) { /* the setup works without it */ }
  return _tplProfiles;
}

function _tplProfileSummary(p) {
  const on = p.rules.filter((r) => r.on);
  const plates = on.some((r) => r.id === "name_plate");
  const cues = on.filter((r) => r.id !== "name_plate").length;
  return [p.pace.charAt(0).toUpperCase() + p.pace.slice(1) + " pace",
    plates ? "name plates on" : "no name plates",
    cues + (cues === 1 ? " graphic cue" : " graphic cues")].join(" · ");
}

function _tplProfileHtml(all, p) {
  const esc = _recapEsc;
  const opt = (v, t, cur) => `<option value="${esc(v)}"${v === cur ? " selected" : ""}>${esc(t)}</option>`;
  const plates = p.rules.some((r) => r.id === "name_plate" && r.on);
  let h = `<details${_tplProfileOpen ? " open" : ""}><summary>` +
    `<span class="tpl-profile-title">How ${esc(p.phrase)} are edited</span>` +
    `<span class="tpl-profile-sum">${esc(_tplProfileSummary(p))}</span></summary>`;
  h += `<div class="tpl-profile-body">`;
  h += `<div class="tpl-profile-note">${p.notes.map(esc).join(" ")}</div>`;
  h += `<div class="tpl-profile-head">Cadence</div>` +
    `<div class="tpl-profile-row"><label>Pace</label><select data-prof="pace">` +
    Object.entries(all.paces).map(([v, t]) => opt(v, t, p.pace)).join("") + `</select></div>` +
    `<div class="tpl-profile-row"><label>Longest pause left in</label>` +
    `<input type="number" data-prof="pause_keep_s" min="0.25" max="3" step="0.05" value="${p.pause_keep_s}"><span class="unit">seconds</span></div>` +
    `<div class="tpl-profile-row"><label>Graphics, at most</label>` +
    `<input type="number" data-prof="graphics_per_min" min="0" max="12" step="0.5" value="${p.graphics_per_min}"><span class="unit">a minute</span></div>`;
  h += `<div class="tpl-profile-head">Branding</div>` +
    `<div class="tpl-profile-row"><label>Caption look</label><select data-prof="caption_look">` +
    opt("", "Leave as it is", p.caption_look) +
    all.caption_looks.map((c) => opt(c.key, c.name, p.caption_look)).join("") + `</select></div>` +
    `<div class="tpl-profile-row"><label>Name plates for</label><select data-prof="plate_who"${plates ? "" : " disabled"}>` +
    Object.entries(all.plate_who).map(([v, t]) => opt(v, t, p.plate_who)).join("") + `</select></div>` +
    `<div class="tpl-profile-row"><label>Name plate style</label><select data-prof="plate_look"${plates ? "" : " disabled"}>` +
    all.plate_looks.map((l) => opt(l.look, l.title, p.plate_look)).join("") + `</select></div>`;
  h += `<div class="tpl-profile-head">When a graphic belongs</div><ul class="tpl-profile-rules">` +
    p.rules.map((r) => `<li><label><input type="checkbox" data-prof-rule="${esc(r.id)}"${r.on ? " checked" : ""}>` +
      `<span><b>${esc(r.name)}</b><em>${esc(r.when)}</em></span></label></li>`).join("") + `</ul>`;
  h += `<div class="tpl-profile-foot"><span>Kept for all ${esc(p.phrase)} from now on.</span>` +
    (p.changed.length ? `<button type="button" class="tpl-from-back" data-prof-reset>Back to the defaults</button>` : "") +
    `</div></div></details>`;
  return h;
}

async function _tplShowProfile(key) {
  const host = $("tplProfile");
  if (!host) return;
  const all = await _tplLoadProfiles();
  // The window may have moved on while the profiles were being fetched.
  if (!all || !all.profiles[key] || _tplSetupKey !== key || !$("tplProfile")) return;
  const p = all.profiles[key];
  host.innerHTML = _tplProfileHtml(all, p);
  const det = host.querySelector("details");
  if (det) det.ontoggle = () => { _tplProfileOpen = det.open; };
  const save = async (body) => {
    try {
      const r = await fetch("/type-profiles/" + key, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await r.json();
      if (r.ok && data.profile) all.profiles[key] = data.profile;
    } catch (e) { /* shown as unchanged on the redraw */ }
    _tplShowProfile(key);
  };
  host.querySelectorAll("[data-prof]").forEach((el) => {
    el.onchange = () => save({ [el.dataset.prof]: el.type === "number" ? Number(el.value) : el.value });
  });
  host.querySelectorAll("[data-prof-rule]").forEach((el) => {
    el.onchange = () => save({
      rules_on: Array.from(host.querySelectorAll("[data-prof-rule]"))
        .filter((c) => c.checked).map((c) => c.dataset.profRule),
    });
  });
  const reset = host.querySelector("[data-prof-reset]");
  if (reset) reset.onclick = () => save({ reset: true });
}

function closeTemplateSetup() {
  if (_tplSetupBusy) {
    if (!confirm("An upload is still running. Close anyway?")) return;
  }
  const box = $("tplSetup");
  if (box) box.hidden = true;
  _tplSetupKey = null;
  _tplSetupFiles = [];
  _tplSetupBusy = false;
  _tplSetupPreset = null;
  _tplSetupFrom = null;
}

function _tplRenderSetupBody() {
  const spec = TEMPLATE_SETUPS[_tplSetupKey];
  const host = $("tplSetupBody");
  if (!spec || !host) return;
  const cfg = Object.assign({}, _tplLoadCfg(_tplSetupKey), _tplSetupPreset || {});

  const ready = _tplExistingClips();
  let html = "";
  if (_tplSetupFrom) {
    html += `<div class="tpl-from">` +
      `<span>Suggested for ${_tplSetupFiles.length > 1 ? "these videos" : "this video"}` +
      (_tplSetupFrom.label ? ` \u2014 <b>${_recapEsc(_tplSetupFrom.label)}</b>` : "") +
      `. The numbers below are a starting point; change anything.</span>` +
      (_tplLastVerdict ? `<button type="button" class="tpl-from-back" id="tplFromBack">\u2190 Other options</button>` : "") +
      `</div>`;
  }
  html += `<div class="tpl-field"><label>${spec.multi ? "Your videos" : "Your video"}</label>` +
    `<div class="tpl-drop" id="tplSetupDrop">` +
    `<div style="font-size:1.3rem">🎬</div>` +
    `<div style="font-size:.86rem;color:#e8eaee;font-weight:600">` +
    (spec.multi ? "Choose videos" : "Choose a video") + `</div>` +
    `<div class="hint">They'll be transcribed here — you won't be sent anywhere to do it.</div>` +
    `</div>`;
  // Footage already in the app should never have to be uploaded twice. These
  // are transcribed already, so picking one skips the wait entirely.
  if (ready.length) {
    const open = !!spec.pickOpen;
    html += `<button type="button" class="btn btn-secondary btn-sm" id="tplUseExisting" ` +
      `style="margin-top:7px;font-size:.78rem;width:100%">` +
      (open ? `Already in the app (${ready.length}) \u2014 tick the ones to use`
            : `\u21bb Use a clip already in the app (${ready.length})`) + `</button>` +
      `<div id="tplExistingList" class="tpl-existing"${open ? "" : " hidden"}></div>`;
  }
  html += `<ul class="tpl-files" id="tplSetupFiles"></ul></div>`;

  spec.fields.forEach((f) => {
    const val = cfg[f.key] != null ? cfg[f.key] : f.value;
    html += `<div class="tpl-field"><label for="tplf_${f.key}">${f.label}</label>`;
    if (f.type === "textarea") {
      html += `<textarea id="tplf_${f.key}" data-tplf="${f.key}" placeholder="${f.placeholder || ""}">${val != null ? String(val) : ""}</textarea>`;
    } else if (f.type === "number") {
      html += `<input type="number" id="tplf_${f.key}" data-tplf="${f.key}" value="${val}" min="${f.min}" max="${f.max}">`;
    } else if (f.type === "select") {
      html += `<select id="tplf_${f.key}" data-tplf="${f.key}">` +
        f.options.map(([v, t]) => `<option value="${v}"${v === val ? " selected" : ""}>${t}</option>`).join("") +
        `</select>`;
    } else if (f.type === "check") {
      html += `<label class="tl-prop-inline" style="font-size:.84rem;color:#c8cdd3">` +
        `<input type="checkbox" data-tplf="${f.key}"${val ? " checked" : ""}> ${f.label}</label>`;
    }
    if (f.hint) html += `<div class="hint">${f.hint}</div>`;
    html += `</div>`;
  });
  if (_tplSetupKey !== "auto") html += `<div id="tplProfile" class="tpl-profile"></div>`;
  host.innerHTML = html;
  _tplRenderFileList();
  _tplShowProfile(_tplSetupKey);

  const back = $("tplFromBack");
  if (back) back.onclick = () => _tplReopenVerdict();

  const useEx = $("tplUseExisting");
  if (useEx) {
    useEx.onclick = () => {
      const box = $("tplExistingList");
      if (!box) return;
      if (box.hasAttribute("hidden")) box.removeAttribute("hidden");
      else box.setAttribute("hidden", "");
      _tplRenderExistingList();
    };
  }
  _tplRenderExistingList();

  const drop = $("tplSetupDrop");
  if (drop) {
    drop.onclick = () => {
      const inp = document.createElement("input");
      inp.type = "file";
      inp.accept = "video/*,.mp4,.mov,.mkv,.webm,.avi,.m4v";
      inp.multiple = !!spec.multi;
      inp.onchange = () => {
        const picked = Array.from(inp.files || []);
        const wrapped = picked.map((f) => ({ kind: "file", file: f, name: f.name }));
        _tplSetupFiles = spec.multi
          ? _tplSetupFiles.concat(wrapped).slice(0, TPL_MAX_VIDEOS) : wrapped.slice(0, 1);
        _tplRenderFileList();
      };
      inp.click();
    };
  }
}

/** The videos already in the app, each a tick box. Several can be ticked
 *  where the template takes several; where it takes one, a tick replaces. */
function _tplRenderExistingList() {
  const spec = TEMPLATE_SETUPS[_tplSetupKey];
  const box = $("tplExistingList");
  if (!spec || !box || box.hasAttribute("hidden")) return;
  const clips = _tplExistingClips();
  const picked = (id) => _tplSetupFiles.findIndex((f) => f.kind === "job" && f.job_id === id);
  box.innerHTML = "";
  if (spec.multi && clips.length > 1) {
    const all = document.createElement("button");
    all.type = "button";
    all.className = "tpl-existing-all";
    const every = clips.every((c) => picked(c.job_id) >= 0);
    all.textContent = every ? "Clear all" : "Select all";
    all.onclick = () => {
      if (_tplSetupBusy) return;
      if (every) {
        _tplSetupFiles = _tplSetupFiles.filter((f) => f.kind !== "job");
      } else {
        clips.forEach((c) => {
          if (picked(c.job_id) < 0 && _tplSetupFiles.length < TPL_MAX_VIDEOS) {
            _tplSetupFiles.push({ kind: "job", job_id: c.job_id, name: c.name });
          }
        });
      }
      _tplRenderFileList();
    };
    box.appendChild(all);
  }
  clips.forEach((c) => {
    const on = picked(c.job_id) >= 0;
    const row = document.createElement("button");
    row.type = "button";
    row.className = "tpl-existing-row" + (on ? " on" : "");
    row.setAttribute("role", "checkbox");
    row.setAttribute("aria-checked", on ? "true" : "false");
    row.dataset.jobId = c.job_id;
    row.innerHTML = `<span class="tick">${on ? "\u2713" : ""}</span>` +
      `<span class="nm">${_recapEsc(c.name)}</span>` +
      `<span class="muted" style="font-size:.7rem">transcribed</span>`;
    row.onclick = () => {
      if (_tplSetupBusy) return;
      const at = picked(c.job_id);
      if (at >= 0) {
        _tplSetupFiles.splice(at, 1);
      } else {
        const item = { kind: "job", job_id: c.job_id, name: c.name };
        if (!spec.multi) {
          _tplSetupFiles = [item];
        } else if (_tplSetupFiles.length >= TPL_MAX_VIDEOS) {
          _tplStatus(`Up to ${TPL_MAX_VIDEOS} videos at once.`);
          return;
        } else {
          _tplSetupFiles.push(item);
        }
      }
      // One video wanted and one chosen: the list has done its job.
      if (!spec.multi && !spec.pickOpen) box.setAttribute("hidden", "");
      _tplRenderFileList();
    };
    box.appendChild(row);
  });
}

function _tplRenderFileList() {
  const spec = TEMPLATE_SETUPS[_tplSetupKey];
  const host = $("tplSetupFiles");
  if (!host || !spec) return;
  // The ticks and the list are two views of the same choice.
  _tplRenderExistingList();
  const goBtn = $("tplSetupGo");
  if (goBtn && !_tplSetupBusy && spec.goLabelMany) {
    goBtn.textContent = _tplSetupFiles.length > 1 ? spec.goLabelMany : (spec.goLabel || "Build \u2192");
  }
  host.innerHTML = "";
  _tplSetupFiles.forEach((f, i) => {
    const li = document.createElement("li");
    const ord = document.createElement("span");
    ord.className = "ord";
    ord.textContent = String(i + 1);
    const nm = document.createElement("span");
    nm.className = "nm";
    nm.textContent = f.name;
    li.appendChild(ord);
    li.appendChild(nm);
    if (f.kind === "job") {
      const badge = document.createElement("span");
      badge.textContent = "in app";
      badge.style.cssText = "font-size:.62rem;color:#4ade80;border:1px solid #2f5245;" +
        "border-radius:20px;padding:1px 6px;white-space:nowrap";
      badge.title = "Already transcribed — no upload needed";
      li.appendChild(badge);
    }
    if (spec.perFile) {
      const sp = document.createElement("input");
      sp.type = "text";
      sp.placeholder = spec.perFile.placeholder || "";
      sp.dataset.tplSpeaker = String(i);
      // What was typed in this window wins; otherwise the name the words
      // gave for this video, there to be corrected rather than typed.
      if (f.who == null && f.kind === "job" && _castNames[f.job_id]) f.who = _castNames[f.job_id];
      sp.value = f.who || "";
      sp.oninput = () => { f.who = sp.value; };
      sp.style.cssText = "width:110px;padding:3px 6px;background:#1a1e2a;border:1px solid #2a2f3a;color:#e8eaee;border-radius:6px;font-size:.76rem";
      li.appendChild(sp);
    }
    if (spec.multi && i > 0) {
      const up = document.createElement("button");
      up.type = "button";
      up.title = "Move earlier";
      up.textContent = "↑";
      up.onclick = () => {
        const t = _tplSetupFiles[i - 1];
        _tplSetupFiles[i - 1] = _tplSetupFiles[i];
        _tplSetupFiles[i] = t;
        _tplRenderFileList();
      };
      li.appendChild(up);
    }
    const rm = document.createElement("button");
    rm.type = "button";
    rm.title = "Remove";
    rm.textContent = "✕";
    rm.onclick = () => { _tplSetupFiles.splice(i, 1); _tplRenderFileList(); };
    li.appendChild(rm);
    host.appendChild(li);
  });
  if (!_tplSetupFiles.length) {
    host.innerHTML = `<li style="opacity:.6">Nothing added yet</li>`;
  }
}

function _tplCollectConfig() {
  const cfg = {};
  document.querySelectorAll("#tplSetupBody [data-tplf]").forEach((el) => {
    const k = el.dataset.tplf;
    cfg[k] = el.type === "checkbox" ? !!el.checked
      : (el.type === "number" ? (parseFloat(el.value) || 0) : el.value);
  });
  const speakers = [];
  document.querySelectorAll("#tplSetupFiles [data-tpl-speaker]").forEach((el) => {
    speakers[parseInt(el.dataset.tplSpeaker, 10)] = el.value.trim();
  });
  if (speakers.length) cfg.speakers = speakers;
  return cfg;
}

function _tplStatus(msg) {
  const el = $("tplSetupStatus");
  if (!el) return;
  el.hidden = false;
  el.textContent = msg;
}

/** Upload + transcribe inside the window, then hand off to the destination. */
async function runTemplateBuild() {
  const key = _tplSetupKey;
  const spec = TEMPLATE_SETUPS[key];
  if (!spec) return;
  if (!_tplSetupFiles.length) {
    alert(spec.multi ? "Add at least one video first." : "Add a video first.");
    return;
  }
  const cfg = _tplCollectConfig();
  cfg._files = _tplSetupFiles.map((f) => f.name);
  _tplSaveCfg(key, cfg);

  const go = $("tplSetupGo");
  _tplSetupBusy = true;
  if (go) { go.disabled = true; go.textContent = spec.busyLabel || "Building…"; }

  const jobIds = [];
  try {
    for (let i = 0; i < _tplSetupFiles.length; i++) {
      const item = _tplSetupFiles[i];
      // Library picks are already on the server with a transcript — nothing
      // to upload, nothing to wait for.
      if (item.kind === "job") {
        jobIds.push(item.job_id);
        continue;
      }
      const f = item.file;
      _tplStatus(`Uploading ${i + 1} of ${_tplSetupFiles.length} — ${item.name}`);
      const res = await _uploadChunked(f, false, (frac) => {
        _tplStatus(`Uploading ${i + 1} of ${_tplSetupFiles.length} — ${item.name} · ${Math.round(frac * 100)}%`);
      }, { intent: "transcribe" });
      if (res && res.job_id) {
        jobIds.push(res.job_id);
        try {
          const ids = JSON.parse(localStorage.getItem("subtitleBurner:jobIds") || "[]");
          if (Array.isArray(ids) && ids.indexOf(res.job_id) < 0) {
            ids.unshift(res.job_id);
            localStorage.setItem("subtitleBurner:jobIds", JSON.stringify(ids));
          }
          localStorage.setItem("subtitleBurner:lastJobId", res.job_id);
        } catch (e) { /* ignore */ }
      }
    }
    // Wait for transcripts so the user lands on a tool that can actually work.
    for (let i = 0; i < jobIds.length; i++) {
      _tplStatus(`Transcribing ${i + 1} of ${jobIds.length}…`);
      await _tplWaitForWords(jobIds[i]);
    }
    if (key === "auto") {
      // Nothing is built here. The window stays open and turns into the
      // answer: what this is, and which templates fit it.
      const items = jobIds.map((id, i) => ({
        kind: "job", job_id: id, name: (_tplSetupFiles[i] || {}).name || id.slice(0, 8),
      }));
      _tplStatus("Looking at the video\u2026");
      await _tplSuggestPath(items);
      return;
    }
    cfg.job_ids = jobIds;
    _tplSaveCfg(key, cfg);
    // The kind of video this is being made as decides how it is edited, so
    // a template opened straight from the gallery says so as well. One
    // reached through "Start with your video" has already said it.
    if (!_tplSetupFrom) {
      fetch("/suggest-path/choose", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ template: key, job_ids: jobIds, recommended: false }),
      }).catch(() => { /* the edit does not wait on it */ });
    }
    if (spec.perFile && Array.isArray(cfg.speakers)) {
      // "Who is this?" used to be collected and then dropped. It is now the
      // name the clip is labelled with and the name the AI is told to use.
      await Promise.all(jobIds.map((id, i) => {
        const name = (cfg.speakers[i] || "").trim();
        if (name) _castNames[id] = name; else delete _castNames[id];
        return fetch("/cast/" + id, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ main_name: name }),
        }).catch(() => { /* the edit does not wait on a label */ });
      }));
    }
    _tplStatus("Ready — opening your edit.");
    _tplSetupBusy = false;
    closeTemplateSetup();
    _tplHandOff(key, cfg);
  } catch (e) {
    _tplSetupBusy = false;
    if (go) { go.disabled = false; go.textContent = spec.goLabel || "Build →"; }
    _tplStatus("Failed: " + ((e && e.message) || e));
  }
}

// ---- What this video is, and what to make of it -------------------------
// The order used to be: pick a template, then add a video. This is the other
// order. The server reads the transcript and a few frames and answers with
// what it found and a ranked list; every other template stays one tap away,
// because the recommendation is a starting point and the person decides.

const _TPL_CONFIDENCE = {
  high: "Sure of this",
  medium: "Fairly sure",
  low: "A best guess",
};

function _tplMeta(key) {
  const list = window.STUDIO_TEMPLATES || [];
  return list.find((t) => t.key === key) || { key, glyph: "", name: key, cap: "" };
}

/** The suggested numbers, in words, so they are seen before they are used. */
function _tplPresetWords(template, preset) {
  const p = preset || {};
  const bits = [];
  if (template === "shorts") {
    if (p.count) bits.push(p.count + (p.count === 1 ? " clip" : " clips"));
    if (p.clip_sec) bits.push("about " + p.clip_sec + "s each");
  } else if (p.target_sec) {
    bits.push("about " + p.target_sec + "s long");
  }
  return bits.join(" \u00b7 ");
}

async function _tplSuggestPath(items) {
  let result = null;
  let failed = "";
  try {
    const r = await fetch("/suggest-path", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_ids: items.map((it) => it.job_id) }),
    });
    const j = await r.json().catch(() => ({}));
    if (!r.ok || j.error) throw new Error(j.error || ("Server said " + r.status));
    result = j;
  } catch (e) {
    // The video is uploaded and transcribed either way. Not knowing what it
    // is must not cost the person their upload: every template is offered.
    failed = (e && e.message) || String(e);
  }
  _tplSetupBusy = false;
  ((result && result.clips) || []).forEach((c) => {
    const who = _tplFeatured(c.cast);
    if (c.job_id && who) _castNames[c.job_id] = who;
  });
  _tplLastVerdict = { result, items, failed };
  _tplRenderVerdict();
}

function _tplReopenVerdict() {
  if (!_tplLastVerdict) return;
  const box = $("tplSetup");
  if (!box) return;
  _tplSetupKey = "auto";
  _tplSetupFiles = _tplLastVerdict.items.slice();
  _tplSetupPreset = null;
  _tplSetupFrom = null;
  _tplSetupBusy = false;
  $("tplSetupTitle").textContent = TEMPLATE_SETUPS.auto.title;
  box.hidden = false;
  _tplRenderVerdict();
}

function _tplRenderVerdict() {
  const host = $("tplSetupBody");
  const state = _tplLastVerdict;
  if (!host || !state) return;
  const result = state.result;
  const det = (result && result.detected) || null;
  const go = $("tplSetupGo");
  if (go) go.hidden = true;
  const status = $("tplSetupStatus");
  if (status) { status.hidden = true; status.textContent = ""; }
  const name = (state.items[0] || {}).name || "";
  $("tplSetupLead").textContent = state.items.length > 1
    ? state.items.length + " videos" : name;

  const clips1 = (result && result.clips) || [];
  let html = "";
  if (state.parent) {
    html += `<button type="button" class="tpl-from-back" id="tplVerdictUp" style="margin-top:10px">` +
      `\u2190 All ${state.parent.items.length} videos</button>`;
  }
  if (det) {
    const conf = _TPL_CONFIDENCE[det.confidence] || "";
    html += `<div class="tpl-verdict">` +
      `<div class="tpl-verdict-kicker">This looks like</div>` +
      `<div class="tpl-verdict-label">${_recapEsc(det.label)}` +
      (conf ? `<span class="tpl-conf tpl-conf-${_recapEsc(det.confidence)}">${conf}</span>` : "") +
      `</div>`;
    if ((det.facts || []).length) {
      html += `<div class="tpl-verdict-facts">` +
        det.facts.map((f) => `<span>${_recapEsc(f)}</span>`).join("") + `</div>`;
    }
    if (det.summary) html += `<p class="tpl-verdict-summary">${_recapEsc(det.summary)}</p>`;
    if (clips1.length === 1) html += _tplCastHtml(clips1[0].cast);
    if ((det.based_on || []).length) {
      html += `<div class="tpl-verdict-basis">Going by ${_recapEsc(_tplJoinWords(det.based_on))}.</div>`;
    }
    (det.missing || []).forEach((m) => {
      html += `<div class="tpl-verdict-missing">${_recapEsc(m)}</div>`;
    });
    html += `</div>`;
  } else {
    html += `<div class="tpl-verdict"><div class="tpl-verdict-label">Your video is ready</div>` +
      `<div class="tpl-verdict-missing">It could not be worked out what kind of video this is` +
      (state.failed ? ` (${_recapEsc(state.failed)})` : "") +
      `. It is uploaded and transcribed, so pick what to make.</div></div>`;
  }
  ((result && result.notes) || []).forEach((n) => {
    html += `<div class="tpl-verdict-missing" style="margin-top:8px">${_recapEsc(n)}</div>`;
  });

  const clips = (result && result.clips) || [];
  if (clips.length > 1) {
    html += `<div class="tpl-field"><label>The videos</label><ul class="tpl-clips">`;
    clips.forEach((c, i) => {
      const v = c.verdict || {};
      const who = _tplFeatured(c.cast);
      html += `<li><span class="nm">${_recapEsc(c.name || (state.items[i] || {}).name || "")}</span>` +
        `<span class="kind">${_recapEsc([who, v.label, _tplLength(c.duration)].filter(Boolean).join(" \u00b7 "))}</span>` +
        `<button type="button" class="tpl-from-back" data-solo="${i}" ` +
        `title="See what to make from this one alone">Just this one \u2192</button></li>`;
    });
    html += `</ul></div>`;
  }

  const suggestions = (result && result.suggestions) || [];
  if (suggestions.length) {
    html += `<div class="tpl-field"><label>What to make of ${state.items.length > 1 ? "them" : "it"}</label>`;
    suggestions.forEach((s, i) => {
      const meta = _tplMeta(s.template);
      const nums = _tplPresetWords(s.template, s.preset);
      html += `<button type="button" class="tpl-path${s.recommended ? " tpl-path-rec" : ""}" data-path-i="${i}">` +
        (s.recommended ? `<span class="tpl-path-tag">Recommended</span>` : "") +
        `<span class="tpl-path-title">${meta.glyph ? meta.glyph + " " : ""}${_recapEsc(s.title)}</span>` +
        `<span class="tpl-path-why">${_recapEsc(s.why || "")}</span>` +
        `<span class="tpl-path-meta">${_recapEsc([nums, "opens " + meta.name].filter(Boolean).join(" \u00b7 "))}</span>` +
        `</button>`;
    });
    html += `</div>`;
  }
  const others = result ? (result.others || [])
    : (window.STUDIO_TEMPLATES || []).map((t) => t.key);
  if (others.length) {
    html += `<div class="tpl-field"><label>${suggestions.length ? "Or something else" : "What to make"}</label>` +
      `<div class="tpl-others">` +
      others.map((k) => {
        const meta = _tplMeta(k);
        return `<button type="button" class="btn btn-secondary btn-sm" data-path-other="${_recapEsc(k)}" ` +
          `title="${_recapEsc(meta.cap)}">${meta.glyph} ${_recapEsc(meta.name)}</button>`;
      }).join("") + `</div></div>`;
  }
  host.innerHTML = html;

  const up = $("tplVerdictUp");
  if (up) up.onclick = () => { _tplLastVerdict = state.parent; _tplSetupFiles = state.parent.items.slice(); _tplRenderVerdict(); };
  host.querySelectorAll("[data-solo]").forEach((el) => {
    el.onclick = () => _tplSoloVerdict(parseInt(el.dataset.solo, 10));
  });
  host.querySelectorAll("[data-path-i]").forEach((el) => {
    el.onclick = () => {
      const s = suggestions[parseInt(el.dataset.pathI, 10)];
      if (s) _tplTakePath(s.template, s.preset || {}, !!s.recommended);
    };
  });
  host.querySelectorAll("[data-path-other]").forEach((el) => {
    el.onclick = () => _tplTakePath(el.dataset.pathOther, {}, false);
  });
}

/** The person a clip features, if the words named one clearly. */
function _tplFeatured(cast) {
  const c = cast || {};
  if (c.typed) return c.typed;
  const p = (c.people || []).find((x) => x.name === c.featured);
  return p && p.sure ? p.name : "";
}

/** "Who's in it": the names found, and the head count where it is known. */
function _tplCastHtml(cast) {
  const c = cast || {};
  const people = c.people || [];
  const count = c.count || {};
  if (!people.length && !count.note) return "";
  let html = `<div class="tpl-cast">`;
  if (people.length) {
    html += `<div class="tpl-cast-head">Who\u2019s in it</div>`;
    people.forEach((p) => {
      const bits = [p.role, p.title].filter(Boolean).join(", ");
      html += `<div class="tpl-cast-row"><b>${_recapEsc(p.name)}</b>` +
        (bits ? ` <span class="muted">${_recapEsc(bits)}</span>` : "") +
        (p.sure ? "" : ` <span class="tpl-cast-unsure">less certain</span>`) +
        (p.quote ? `<div class="tpl-cast-quote">\u201c${_recapEsc(p.quote)}\u201d</div>` : "") +
        `</div>`;
    });
  }
  if (count.note) html += `<div class="tpl-verdict-missing">${_recapEsc(count.note)}</div>`;
  return html + `</div>`;
}

function _tplLength(seconds) {
  const d = parseFloat(seconds) || 0;
  if (d <= 0) return "";
  return d < 60 ? Math.round(d) + " sec" : (d / 60).toFixed(1).replace(/\.0$/, "") + " min";
}

/** One video out of a set, with its own verdict and its own options. The
 *  server already answered for each clip, so nothing is asked again. */
function _tplSoloVerdict(i) {
  const state = _tplLastVerdict;
  const clip = state && state.result && (state.result.clips || [])[i];
  if (!clip || !state.items[i]) return;
  const suggestions = clip.suggestions || [];
  const used = suggestions.map((s) => s.template);
  _tplLastVerdict = {
    result: {
      detected: clip.verdict, suggestions, clips: [clip], notes: [],
      others: (window.STUDIO_TEMPLATES || []).map((t) => t.key).filter((k) => used.indexOf(k) < 0),
    },
    items: [state.items[i]], failed: "", parent: state,
  };
  _tplSetupFiles = _tplLastVerdict.items.slice();
  _tplRenderVerdict();
}

function _tplJoinWords(list) {
  const a = (list || []).slice();
  if (a.length <= 1) return a.join("");
  return a.slice(0, -1).join(", ") + " and " + a[a.length - 1];
}

/** Go down the chosen path with the video already in hand. */
async function _tplTakePath(template, preset, recommended) {
  const state = _tplLastVerdict;
  if (!state || !state.items.length) return;
  const items = state.items.slice();
  const jobIds = items.map((it) => it.job_id);
  // Recorded so the per-type rules (cadence, graphics) can later know what
  // each video was treated as. Losing the note must not block the edit.
  fetch("/suggest-path/choose", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ job_ids: jobIds, template, recommended: !!recommended }),
  }).catch(() => { /* best-effort */ });
  try { localStorage.setItem("activeTemplate", template); } catch (e) { /* ignore */ }

  // Templates with settings of their own: open them with the video loaded
  // and the suggested numbers filled in. Nothing is uploaded again.
  if (TEMPLATE_SETUPS[template]) {
    const det = state.result && state.result.detected;
    openTemplateSetup(template, {
      files: items, preset,
      from: { label: det ? det.label : "" },
    });
    return;
  }

  if (template === "recap") {
    // Recap takes footage as tray assets, not as transcribed jobs. The
    // server puts the same file in the tray, so there is no second upload.
    _tplStatus("Adding it to the recap\u2026");
    try {
      for (const id of jobIds) {
        const r = await fetch("/suggest-path/to-recap", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ job_id: id, project_id: _recapBatchId() }),
        });
        const j = await r.json().catch(() => ({}));
        if (!r.ok || j.error) throw new Error(j.error || ("Server said " + r.status));
      }
    } catch (e) {
      _tplStatus("Could not add it to the recap: " + ((e && e.message) || e));
      return;
    }
    try { localStorage.setItem("recapMode", "1"); } catch (e) { /* ignore */ }
  }

  closeTemplateSetup();
  const empty = $("emptyState");
  const shell = $("appShell");
  const header = $("appHeader");
  if (empty) empty.classList.add("hidden");
  if (shell) shell.classList.remove("hidden");
  if (header) header.classList.remove("hidden");
  if (template === "recap") {
    if (typeof refreshJobsList === "function") { try { refreshJobsList(); } catch (e) { /* ignore */ } }
    if (typeof showStudioPiece === "function") showStudioPiece("recap");
    if (typeof _recapLoadAssets === "function") {
      try { await _recapLoadAssets(); } catch (e) { /* the tray refreshes itself */ }
    }
    const panel = document.getElementById("recapReelPanel");
    if (panel && panel.scrollIntoView) panel.scrollIntoView({ block: "start" });
    return;
  }
  // Interviews and Compilation choose their videos from the app's list;
  // the hand-off opens the panel and ticks the ones that came from here.
  _tplHandOff(template, { job_ids: jobIds });
}

function _tplWaitForWords(jobId, timeoutMs) {
  const limit = timeoutMs || 30 * 60 * 1000;
  const t0 = Date.now();
  return new Promise((resolve, reject) => {
    const tick = async () => {
      if (Date.now() - t0 > limit) return reject(new Error("Transcription timed out"));
      let s = null;
      try {
        const r = await fetch("/status/" + jobId);
        if (r.status === 404) {
          // The job vanished (server restart, cleared storage). Say so now
          // rather than spinning until the timeout.
          return reject(new Error("That upload is no longer on the server — add it again."));
        }
        s = await r.json();
      } catch (e) { /* transient network — keep polling */ }
      if (s && s.status === "error") return reject(new Error(s.error || "Transcription failed"));
      if (s && (s.has_words || (Array.isArray(s.words) && s.words.length) ||
                s.status === "awaiting_edit" || s.status === "done")) return resolve(s);
      setTimeout(tick, 2500);
    };
    tick();
  });
}

/** Where a finished setup goes. Never to Export — the way out is the edit. */
function _tplHandOff(key, cfg) {
  const route = (window.TEMPLATE_ROUTES || {})[key] || {};
  const jobId = (cfg.job_ids || [])[0] || null;
  try { localStorage.removeItem("pendingTemplate"); } catch (e) { /* ignore */ }
  if (typeof refreshJobsList === "function") { try { refreshJobsList(); } catch (e) { /* ignore */ } }
  // Seed the AI Edit brief where the backend already understands it.
  if (cfg.brief) {
    const el = $("aiEditPurpose");
    if (el) el.value = cfg.brief;
  }
  // Make the built job the ACTIVE one before switching tabs. The Timeline and
  // Shorts tabs are transcript-gated; arriving without currentJobId set sends
  // the user straight back to Ingest, which is the exact stranding this whole
  // setup window exists to stop.
  if (jobId && typeof switchToJob === "function") {
    // switchToJob loads the words, which is what lets the transcript-gated
    // tabs actually open. openTimelineEditor does NOT switch tabs on its own,
    // so calling it alone left the user sitting on Ingest.
    Promise.resolve()
      .then(() => switchToJob(jobId, { force: true, tab: route.tab || "editor" }))
      .then(() => {
        // switchToJob only honours transcript/branding/highlights/editor as a
        // landing tab and silently falls back to Ingest for anything else.
        // A piece (Recap, Interviews, Compilation) opens that window alone.
        if (route.piece && typeof showStudioPiece === "function") showStudioPiece(route.piece);
        else if (typeof setActiveTab === "function") setActiveTab(route.tab || "editor");
        const look = ((_tplProfiles && _tplProfiles.profiles[key]) || {}).caption_look;
        if (look && typeof applyCapcutTemplateToUi === "function") {
          try { applyCapcutTemplateToUi(look); } catch (e) { /* the edit still opens */ }
        }
        if (route.tab === "editor" && typeof window.openTimelineEditor === "function") {
          return window.openTimelineEditor(jobId);
        }
        if (key === "shorts") _tplProposeShorts(jobId, cfg);
      })
      .catch(() => {
        if (route.piece && typeof showStudioPiece === "function") showStudioPiece(route.piece);
        else if (typeof setActiveTab === "function") setActiveTab(route.tab || "editor");
      });
  } else if (route.piece && typeof showStudioPiece === "function") {
    showStudioPiece(route.piece);
  } else if (typeof setActiveTab === "function") {
    setActiveTab(route.tab || "editor");
  }
  if (route.panel) {
    const el = document.getElementById(route.panel);
    if (el && el.scrollIntoView) setTimeout(() => el.scrollIntoView({ block: "start" }), 300);
  }
  // Every job id is already in hand here — the setup uploaded each file and
  // waited for every transcript. Then only the first was used, and the other
  // videos the app had just finished processing sat there unticked, waiting
  // to be found and checked by hand. For "upload several and go" that was
  // the whole friction.
  _tplPreselectMultiJobs(cfg.job_ids || []);
}

/** Shorts: the numbers were asked for in the setup, so propose the clips
 *  on arrival instead of leaving an empty tab and a button to find. */
function _tplProposeShorts(jobId, cfg) {
  if (typeof _runFindHighlights !== "function" || !jobId) return;
  const count = Math.max(1, Math.min(12, parseInt(cfg.count, 10) || 5));
  const clipSec = Math.max(5, Math.min(180, parseInt(cfg.clip_sec, 10) || 30));
  _hlAsked = { job_id: jobId, count: count, clip_sec: clipSec };
  _hlPurpose = String(cfg.brief || "").trim();
  // Show the same numbers on the tab's own controls, as near as they go.
  const nearest = (els, want) => els.reduce((best, el) =>
    (!best || Math.abs(parseInt(el.value, 10) - want) < Math.abs(parseInt(best.value, 10) - want)) ? el : best, null);
  const boxes = Array.from(document.querySelectorAll(".hl-dur"));
  const box = nearest(boxes, clipSec);
  boxes.forEach((el) => { el.checked = el === box; });
  if (hlCountEl) {
    const opt = nearest(Array.from(hlCountEl.options), count);
    if (opt) hlCountEl.value = opt.value;
  }
  // Touching the tab's own controls afterwards goes back to reading them.
  boxes.concat(hlCountEl ? [hlCountEl] : []).forEach((el) => {
    el.addEventListener("change", () => { _hlAsked = null; }, { once: true });
  });
  _hlAvoidRanges = [];
  _runFindHighlights({ avoid: [] });
}

/** Tick the boxes for the jobs this setup just built. */
function _tplPreselectMultiJobs(jobIds) {
  if (!Array.isArray(jobIds) || jobIds.length < 1) return;
  const want = new Set(jobIds.filter(Boolean));
  if (!want.size) return;
  // The list is drawn by the jobs poller, so it may not exist yet. Try a
  // few times rather than once, and stop as soon as the rows are there.
  let tries = 0;
  const tick = () => {
    if (typeof renderMultiInterviewJobs === "function") {
      try { renderMultiInterviewJobs(); } catch (e) { /* ignore */ }
    }
    const boxes = Array.from(document.querySelectorAll(".multi-interview-job"));
    const hit = boxes.filter((b) => want.has(b.value));
    hit.forEach((b) => { b.checked = true; });
    if (hit.length >= want.size || ++tries > 12) return;
    setTimeout(tick, 700);
  };
  tick();
}

// Back to the gallery, from the header.
(function wireHomeButton() {
  const b = document.getElementById("backHomeBtn");
  if (b) b.onclick = () => goHome();
})();

// Wire the window once.
(function wireTemplateSetup() {
  const box = $("tplSetup");
  if (!box) return;
  box.addEventListener("click", (ev) => {
    if (ev.target && ev.target.dataset && ev.target.dataset.tplClose) closeTemplateSetup();
  });
  const go = $("tplSetupGo");
  if (go) go.onclick = () => runTemplateBuild();
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && box && !box.hidden) closeTemplateSetup();
  });
})();

window.openTemplateSetup = openTemplateSetup;
window.TEMPLATE_SETUPS = TEMPLATE_SETUPS;

// ---- Learn a look from a reference reel --------------------------------
// The analysis separates three kinds of answer and the UI has to keep them
// apart, or a guess arrives looking like a measurement and every later
// video quietly inherits it.
(function wireLearnLook() {
  const btn = document.getElementById("learnLookBtn");
  const file = document.getElementById("learnLookFile");
  const panel = document.getElementById("learnLookPanel");
  if (!btn || !file || !panel) return;

  const fill = document.getElementById("learnLookFill");
  const stage = document.getElementById("learnLookStage");
  const sheet = document.getElementById("learnLookSheet");
  const title = document.getElementById("learnLookTitle");
  const closeBtn = document.getElementById("learnLookClose");
  let refId = null;
  // Where the panel lives when nobody has borrowed it. There is ONE panel,
  // moved rather than duplicated: two copies would mean two elements with
  // the same ids, and every getElementById in here would start answering
  // about whichever came first in the document.
  const home = panel.parentElement;
  let onSaved = null;
  // kind -> asset_id. A device with no entry stays unbound, which is a
  // measurement worth keeping: the rate was real even if there is no card
  // for it yet.
  let deviceBinds = {};
  let stillAssets = [];

  // The input must never sit inside a hidden subtree. It shipped as a
  // sibling of the button inside the Caption-look root -- which the
  // Timeline hides when that tab is not showing -- so opening the flow
  // from the pack picker called .click() on a display:none input and
  // nothing happened at all. It is absolutely positioned and 1px, so its
  // place in the document is irrelevant to everything except whether it
  // can be clicked.
  if (file.parentElement !== document.body) document.body.appendChild(file);

  function returnHome() {
    panel.hidden = true;
    if (home && panel.parentElement !== home) home.appendChild(panel);
  }

  const PROV = {
    measured: ["measured", "m", "A number out of the file. No model."],
    judged: ["a guess", "j", "Gemini named this from the frames."],
    needs_confirmation: ["needs you", "a", "Cannot be read off pixels."],
  };

  function setProgress(pct, text) {
    if (fill) fill.style.width = Math.max(0, Math.min(100, pct)) + "%";
    if (stage) stage.textContent = text || "";
  }

  if (closeBtn) closeBtn.onclick = returnHome;
  btn.onclick = () => { onSaved = null; returnHome(); file.click(); };

  // Opened from somewhere else -- the AI Edit pack picker, where someone
  // is already choosing a look and so is the obvious place to make one.
  // Whoever borrowed the panel has to give it back when their surface
  // goes away. Without this, closing the AI Edit modal after saving leaves
  // the panel parked inside it, and Library -> Look comes up empty.
  window.learnLookReturnHome = returnHome;

  window.openLearnLook = function (host, savedCb) {
    onSaved = typeof savedCb === "function" ? savedCb : null;
    if (host && panel.parentElement !== host) host.appendChild(panel);
    file.click();
  };

  file.onchange = async () => {
    const f = file.files && file.files[0];
    file.value = "";
    if (!f) return;
    panel.hidden = false;
    if (sheet) sheet.innerHTML = "";
    if (title) title.textContent = "Reading " + f.name;
    setProgress(3, "uploading…");

    const fd = new FormData();
    fd.append("file", f);
    fd.append("label", f.name.replace(/\.[^.]+$/, ""));
    let started;
    try {
      const res = await fetch("/reference/analyze", { method: "POST", body: fd });
      started = await res.json();
      if (!res.ok || started.error) throw new Error(started.error || res.status);
    } catch (e) {
      setProgress(100, "Could not start: " + ((e && e.message) || e));
      return;
    }
    refId = started.reference_id;

    // Poll. The analysis decodes the video twice plus a vision call, so a
    // synchronous request would be cut off on anything long.
    const deadline = Date.now() + 10 * 60 * 1000;
    for (;;) {
      if (Date.now() > deadline) {
        setProgress(100, "still running after 10 minutes — reopen this later");
        return;
      }
      await new Promise((r) => setTimeout(r, 1200));
      let st;
      try {
        st = await (await fetch("/reference/" + refId)).json();
      } catch (e) { continue; }
      if (st.error && !st.ready) {
        setProgress(100, "Analysis failed: " + st.error);
        return;
      }
      if (st.ready) { renderSheet(st.record); return; }
      setProgress(st.progress || 5, st.stage || "working…");
    }
  };

  function row(label, value, prov, how) {
    const [chip, cls] = PROV[prov] || ["", ""];
    const d = document.createElement("div");
    d.className = "ll-row ll-" + (cls || "m");
    d.innerHTML =
      '<span class="ll-label"></span>' +
      '<span class="ll-chip">' + chip + "</span>" +
      '<span class="ll-value"></span>' +
      (how ? '<p class="ll-how"></p>' : "");
    d.querySelector(".ll-label").textContent = label;
    d.querySelector(".ll-value").textContent = value;
    if (how) d.querySelector(".ll-how").textContent = how;
    return d;
  }

  async function loadStills() {
    try {
      const d = await (await fetch("/list-assets")).json();
      stillAssets = (d.assets || []).filter((a) => a.kind === "image");
    } catch (e) { stillAssets = []; }
  }

  // The half a reference cannot give you. It can measure HOW OFTEN a card
  // appears and a model can name WHAT KIND it is, but neither can reproduce
  // the card: a design is not recoverable from pixels, and a model asked to
  // redraw one invents the wording. So the card is designed once -- in Canva
  // or anywhere else -- and bound here, and the edit places it at the rate
  // the reel taught it.
  function deviceRow(d) {
    const r = row(d.kind.replace(/_/g, " "), d.per_min + " / min", "judged",
      "placed with " + d.op + " — bind the picture it should use:");
    const wrap = document.createElement("div");
    wrap.className = "ll-bind";

    const sel = document.createElement("select");
    sel.className = "ll-bind-pick";
    sel.setAttribute("aria-label", "Picture for " + d.kind);
    function fillOptions(selected) {
      sel.innerHTML = "";
      const none = document.createElement("option");
      none.value = "";
      none.textContent = "no picture — just remember the rate";
      sel.appendChild(none);
      stillAssets.forEach((a) => {
        const o = document.createElement("option");
        o.value = a.asset_id;
        o.textContent = a.filename || a.keyword || a.asset_id.slice(0, 8);
        sel.appendChild(o);
      });
      sel.value = selected || deviceBinds[d.kind] || "";
    }
    fillOptions();
    sel.onchange = () => {
      if (sel.value) deviceBinds[d.kind] = sel.value;
      else delete deviceBinds[d.kind];
    };

    // Canva (and every other design tool) hands back a download URL for an
    // export. Pasting it here is the whole integration: no OAuth app, no
    // token refresh, no export polling — and it works for any image host.
    const imp = document.createElement("button");
    imp.type = "button";
    imp.className = "btn btn-secondary btn-xs";
    imp.textContent = "Paste a link…";
    imp.title = "Paste a Canva (or any) image export URL";
    imp.onclick = async () => {
      const url = (window.prompt(
        "Paste the image URL (a Canva export link works):") || "").trim();
      if (!url) return;
      imp.disabled = true;
      const was = imp.textContent;
      imp.textContent = "importing…";
      try {
        const res = await fetch("/import-asset-url", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url: url, source: "canva" }),
        });
        const got = await res.json();
        if (!res.ok || got.error) throw new Error(got.error || res.status);
        stillAssets.unshift({
          asset_id: got.asset_id, kind: "image",
          filename: got.filename || "imported",
        });
        deviceBinds[d.kind] = got.asset_id;
        fillOptions(got.asset_id);
        imp.textContent = was;
      } catch (e) {
        // Say what came back. A link that has expired or needs a sign-in is
        // the common case and it is not obvious from looking at the URL.
        window.alert("Could not import that link: " + ((e && e.message) || e));
        imp.textContent = was;
      }
      imp.disabled = false;
    };

    wrap.appendChild(sel);
    wrap.appendChild(imp);
    r.appendChild(wrap);
    return r;
  }

  function renderSheet(rec) {
    setProgress(100, "");
    const pack = rec.pack || {};
    const prov = rec.provenance || {};
    const st = pack.style || {};
    if (title) title.textContent = "What it found in " + (rec.source || "the reel");
    sheet.innerHTML = "";

    const p = pack.pacing;
    if (p) {
      sheet.appendChild(row("Shot length", p.median_shot_s + "s", prov.pacing,
        p.shots + " shots over " + p.duration_s + "s · " +
        p.cuts_per_min + " cuts a minute"));
    }
    if (pack.palette && pack.palette.accent) {
      sheet.appendChild(row("Highlight", pack.palette.accent, prov.highlight,
        "the most saturated minority colour across the sampled frames"));
    }
    if (st.position_y != null) {
      sheet.appendChild(row("Caption position", st.position_y + "% down",
        prov.position_y, "the band of the frame that changes between frames"));
    }
    if (st.group != null) {
      sheet.appendChild(row("Words at a time", String(st.group), prov.group,
        pack.caption_look || ""));
    }
    if (pack.loudness_i != null) {
      sheet.appendChild(row("Loudness", pack.loudness_i + " LUFS",
        prov.loudness_i, "your exports already target −14"));
    }
    deviceBinds = {};
    const devices = pack.devices || [];
    if (devices.length) {
      const hold = document.createElement("div");
      sheet.appendChild(hold);
      devices.forEach((d) => hold.appendChild(deviceRow(d)));
      // Fetch the pictures after the rows are up, then refill the pickers —
      // a sheet that waited on a list request to show anything would look
      // like the analysis had stalled.
      loadStills().then(() => {
        hold.innerHTML = "";
        devices.forEach((d) => hold.appendChild(deviceRow(d)));
      });
    }

    // The font: offered, never asserted.
    let fontPick = null;
    (rec.unresolved || []).forEach((u) => {
      if (u.field !== "font") return;
      const d = row("Font", "not set", "needs_confirmation",
        "A font cannot be read off pixels. It looks like a " +
        String(u.category).replace(/_/g, " ") + " — pick the closest one you have:");
      const wrap = document.createElement("div");
      wrap.className = "ll-fonts";
      (u.choices || []).forEach((name) => {
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = name;
        b.onclick = () => {
          fontPick = name;
          wrap.querySelectorAll("button").forEach((x) =>
            x.setAttribute("aria-pressed", x === b ? "true" : "false"));
          d.querySelector(".ll-value").textContent = name;
        };
        wrap.appendChild(b);
      });
      d.appendChild(wrap);
      sheet.appendChild(d);
    });

    (rec.notes || []).forEach((n) => {
      const el = document.createElement("p");
      el.className = "ll-note";
      el.textContent = n;
      sheet.appendChild(el);
    });

    const actions = document.createElement("div");
    actions.className = "ll-actions";
    const keep = document.createElement("button");
    keep.type = "button";
    keep.className = "btn btn-primary btn-sm";
    keep.textContent = "Keep this as a look";
    keep.onclick = async () => {
      keep.disabled = true;
      const name = (window.prompt("Name this look:",
        pack.label || "From a reel") || "").trim();
      if (!name) { keep.disabled = false; return; }
      try {
        const r = await fetch("/reference/" + refId + "/keep", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            label: name, style: fontPick ? { font: fontPick } : {},
            devices: Object.keys(deviceBinds).map((k) => ({
              kind: k, asset_id: deviceBinds[k],
            })),
          }),
        });
        const d = await r.json();
        if (!r.ok || d.error) throw new Error(d.error || r.status);
        setProgress(100, 'Saved as "' + name + '" — it is now one of the AI Edit packs.');
        sheet.innerHTML = "";
        // Whoever opened this may be showing a list the new pack belongs
        // in. Telling them beats making them reload to see their own work.
        if (onSaved) { try { onSaved(d); } catch (err) {} }
      } catch (e) {
        setProgress(100, "Could not save: " + ((e && e.message) || e));
        keep.disabled = false;
      }
    };
    const drop = document.createElement("button");
    drop.type = "button";
    drop.className = "btn btn-secondary btn-sm";
    drop.textContent = "Throw it away";
    drop.onclick = returnHome;
    actions.appendChild(keep);
    actions.appendChild(drop);
    sheet.appendChild(actions);
  }
})();
