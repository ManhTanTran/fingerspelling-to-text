import { correctRecognizedText, getRecognitionHealth } from "./api.js";

const $ = (id) => document.getElementById(id);
const elements = {
  captureBadge: $("capture-badge"),
  serviceBadge: $("service-badge"),
  pageTitle: $("page-title"),
  pageMessage: $("page-message"),
  refreshTabButton: $("refresh-tab-button"),
  modelSelect: $("model-select"),
  modelNote: $("model-note"),
  startButton: $("start-button"),
  stopButton: $("stop-button"),
  segmentClock: $("segment-clock"),
  captureMessage: $("capture-message"),
  draftCount: $("draft-count"),
  rawOutput: $("raw-output"),
  draftText: $("draft-text"),
  draftMeta: $("draft-meta"),
  useDraftButton: $("use-draft-button"),
  discardButton: $("discard-button"),
  requestMessage: $("request-message"),
  sentenceText: $("sentence-text"),
  sentenceCount: $("sentence-count"),
  copyButton: $("copy-button"),
  undoButton: $("undo-button"),
  clearButton: $("clear-button"),
};

const modelLabels = {
  bigru: "BiGRU-CTC · FSBoard",
  openfs: "OpenFS · thử nghiệm",
};
const YOUTUBE_ORIGINS = [
  "https://youtube.com/*",
  "https://www.youtube.com/*",
  "https://m.youtube.com/*",
];
const INVOKED_TAB_KEY = "youtubeFingerspellingInvokedTabId";
const MAX_SEGMENT_HISTORY = 100;

let activeTab = null;
let health = null;
let captureState = "stopped";
let captureMessage = "Bấm Bắt đầu để cho phép extension lấy hình từ tab hiện tại.";
let segmentStartedAt = 0;
let timerHandle = null;
let segments = new Map();
let activeDraftSequence = null;
let sentenceHistory = [];
let stabilityCandidate = "";
let stabilityCandidateCount = 0;
let lastCommittedCandidate = "";
let liveCommitQueue = Promise.resolve();

function isSupportedVideoUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" &&
      ["www.youtube.com", "m.youtube.com", "youtube.com"].includes(url.hostname) &&
      (url.pathname === "/watch" || url.pathname.startsWith("/shorts/"));
  } catch {
    return false;
  }
}

function setMessage(element, message, kind = "") {
  element.textContent = message;
  element.classList.toggle("is-error", kind === "error");
  element.classList.toggle("is-success", kind === "success");
}

function selectedModelIsAvailable() {
  const model = elements.modelSelect.value;
  if (!health || !health.models.includes(model)) return false;
  return health.ready || model === "openfs";
}

function updateControls() {
  const onYouTube = Boolean(activeTab && isSupportedVideoUrl(activeTab.url));
  const capturing = captureState === "capturing";
  elements.startButton.disabled = !onYouTube || capturing || !selectedModelIsAvailable();
  elements.stopButton.disabled = !capturing;
  elements.modelSelect.disabled = !health || health.models.length === 0;
  elements.useDraftButton.disabled = !hasCurrentCandidate();
  elements.discardButton.disabled = !hasCurrentDraft();
  elements.copyButton.disabled = elements.sentenceText.value.length === 0;
  elements.undoButton.disabled = sentenceHistory.length === 0;
  elements.clearButton.disabled = elements.sentenceText.value.length === 0;
}

function setCaptureState(state, message = "") {
  captureState = state;
  if (message) captureMessage = message;
  const labels = {
    stopped: ["Chưa chạy", "is-idle"],
    capturing: ["Đang live", "is-recording"],
    error: ["Có lỗi", "is-error"],
  };
  const [label, className] = labels[state] || labels.stopped;
  elements.captureBadge.textContent = label;
  elements.captureBadge.className = `status-badge ${className}`;
  setMessage(elements.captureMessage, captureMessage, state === "error" ? "error" : "");
  updateControls();
}

function formatDuration(milliseconds) {
  const totalSeconds = Math.max(0, Math.floor(milliseconds / 1000));
  const minutes = Math.floor(totalSeconds / 60).toString().padStart(2, "0");
  const seconds = (totalSeconds % 60).toString().padStart(2, "0");
  return `${minutes}:${seconds}`;
}

function updateClock() {
  if (captureState !== "capturing" || !segmentStartedAt) {
    elements.segmentClock.textContent = "00:00";
    return;
  }
  elements.segmentClock.textContent = formatDuration(Date.now() - segmentStartedAt);
}

function startClock() {
  segmentStartedAt = Date.now();
  clearInterval(timerHandle);
  timerHandle = setInterval(updateClock, 250);
  updateClock();
}

function stopClock() {
  segmentStartedAt = 0;
  clearInterval(timerHandle);
  timerHandle = null;
  updateClock();
}

function unresolvedSegments() {
  return [...segments.values()]
    .filter((segment) => !["appended", "duplicate", "discarded"].includes(segment.state))
    .sort((left, right) => left.sequence - right.sequence);
}

function hasCurrentDraft() {
  const current = segments.get(activeDraftSequence);
  return Boolean(current && ["error", "empty", "candidate"].includes(current.state));
}

function hasCurrentCandidate() {
  return segments.get(activeDraftSequence)?.state === "candidate";
}

function renderDraft() {
  if (segments.size > MAX_SEGMENT_HISTORY) {
    const oldSequences = [...segments.keys()].sort((left, right) => left - right);
    while (segments.size > MAX_SEGMENT_HISTORY && oldSequences.length > 0) {
      const sequence = oldSequences.shift();
      if (sequence !== activeDraftSequence) segments.delete(sequence);
    }
  }
  const items = unresolvedSegments();
  const reviewableCount = items.filter((item) => ["error", "empty"].includes(item.state)).length;
  const pendingCount = items.filter((item) => ["queued", "processing", "candidate", "correcting"].includes(item.state)).length;
  elements.draftCount.textContent = `${reviewableCount} cần xem · ${pendingCount} đang chờ`;

  const latestAppended = [...segments.values()]
    .filter((segment) => ["appended", "duplicate"].includes(segment.state))
    .sort((left, right) => right.sequence - left.sequence)[0] || null;
  let current = activeDraftSequence === null ? null : segments.get(activeDraftSequence);
  if (!current || current.state === "discarded") {
    current = items[0] || latestAppended;
    activeDraftSequence = current?.sequence ?? null;
  }

  if (!current) {
    elements.rawOutput.textContent = "Kết quả model sẽ hiện ở đây.";
    elements.draftText.value = "";
    elements.draftText.disabled = true;
    elements.draftMeta.textContent = "Chưa có kết quả.";
    setMessage(elements.requestMessage, "");
  } else if (["appended", "duplicate", "candidate", "correcting"].includes(current.state)) {
    const prediction = current.result?.prediction?.trim() || "";
    const rawPrediction = String(current.result?.raw_prediction ?? prediction).trim();
    elements.rawOutput.textContent = current.result?.correction_applied
      ? `Cửa sổ ${current.sequence} · recognizer: “${rawPrediction}” · OpenRouter: “${prediction}”`
      : `Cửa sổ ${current.sequence}: ${rawPrediction}`;
    elements.draftText.disabled = false;
    elements.draftText.value = prediction;
    elements.draftText.dataset.sequence = String(current.sequence);
    const result = current.result;
    const model = result.model_version || current.model;
    const latency = Number.isFinite(result.latency_ms) ? `${Math.round(result.latency_ms)} ms` : "không có số đo";
    const frames = Number.isFinite(result.input_frames) ? `${result.input_frames} frame` : "không có số frame";
    const hands = Number.isFinite(result.hand_detection_rate)
      ? ` · phát hiện tay ${Math.round(result.hand_detection_rate * 100)}%`
      : "";
    const correctionModel = current.result.correction_applied && current.result.correction_model
      ? ` · hậu xử lý ${current.result.correction_model}`
      : "";
    const stabilityLabel = current.state === "candidate"
      ? ` · tạm thời ${stabilityCandidateCount}/2 cửa sổ giống nhau`
      : current.state === "correcting"
        ? " · ổn định, đang hoàn thiện chữ"
        : current.state === "duplicate"
          ? " · output lặp, đã bỏ qua"
          : " · đã ghép vào câu";
    elements.draftMeta.textContent = `${model}${correctionModel} · ${latency} · ${frames}${hands}${stabilityLabel}`;
    const correctionMessage = current.state === "candidate"
      ? "Chưa gọi LLM; đang đợi output ổn định qua cửa sổ tiếp theo."
      : current.result.correction_applied
        ? `OpenRouter đã gợi ý “${prediction}” từ output “${rawPrediction}”.`
        : current.result.correction_status === "unavailable"
          ? "OpenRouter không phản hồi; giữ output nhận dạng gốc."
          : current.result.correction_status === "disabled"
            ? "OpenRouter chưa cấu hình; giữ output nhận dạng gốc."
            : "Recognizer không đề xuất thay đổi; giữ output gốc.";
    const liveMessage = current.state === "candidate"
      ? `Bản nháp chưa ổn định; chờ thêm một cửa sổ nhận dạng tương tự trước khi ghép. ${correctionMessage}`
      : current.state === "correcting"
        ? "Đã có hai cửa sổ liên tiếp cho cùng một gợi ý; đang hỏi LLM sửa chữ rồi mới ghép."
        : current.state === "duplicate"
          ? "Output trùng cửa sổ đã ghép; bỏ qua để tránh nối lặp."
        : `${correctionMessage} Sửa câu trực tiếp hoặc dùng Hoàn tác.`;
    setMessage(elements.requestMessage, liveMessage, current.state === "appended" ? "success" : "");
  } else if (current.state === "error" || current.state === "empty") {
    elements.rawOutput.textContent = `Cửa sổ ${current.sequence}: không có prediction.`;
    elements.draftText.value = "";
    elements.draftText.disabled = true;
    elements.draftText.dataset.sequence = String(current.sequence);
    elements.draftMeta.textContent = current.model;
    setMessage(elements.requestMessage, current.message || "Model không trả về từ cho đoạn này.", "error");
  } else if (current.state === "skipped") {
    elements.rawOutput.textContent = `Cửa sổ ${current.sequence} đã được bỏ qua.`;
    elements.draftText.value = "";
    elements.draftText.disabled = true;
    elements.draftMeta.textContent = current.model || "live";
    setMessage(elements.requestMessage, current.message || "Model đang xử lý chậm; capture sẽ tự tiếp tục.");
  } else {
    elements.rawOutput.textContent = `Cửa sổ ${current.sequence} đang được gửi tới model…`;
    elements.draftText.value = "";
    elements.draftText.disabled = true;
    elements.draftText.dataset.sequence = String(current.sequence);
    elements.draftMeta.textContent = current.state === "processing" ? "Backend đang xử lý clip." : "Cửa sổ đang chờ.";
    setMessage(elements.requestMessage, "Output sẽ chờ ổn định qua cửa sổ kế tiếp trước khi ghép vào câu.");
  }
  updateControls();
}

function renderSentenceControls() {
  elements.sentenceCount.textContent = `${elements.sentenceText.value.length} ký tự`;
  updateControls();
}

async function getActiveTab() {
  const stored = await chrome.storage.session.get(INVOKED_TAB_KEY);
  if (Number.isInteger(stored[INVOKED_TAB_KEY])) {
    try {
      const invokedTab = await chrome.tabs.get(stored[INVOKED_TAB_KEY]);
      if (invokedTab.active && isSupportedVideoUrl(invokedTab.url)) return invokedTab;
    } catch {
      // Fall back to the active tab if the previously invoked tab has closed.
    }
  }
  const [lastFocusedTab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  const [panelWindowTab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return [lastFocusedTab, panelWindowTab].find((tab) => tab && isSupportedVideoUrl(tab.url)) ||
    lastFocusedTab || panelWindowTab || null;
}

function renderTabContext() {
  const supported = Boolean(activeTab && isSupportedVideoUrl(activeTab.url));
  elements.pageTitle.textContent = supported
    ? (activeTab.title || "Video YouTube đang mở")
    : !activeTab
      ? "Không lấy được tab đang mở"
      : !activeTab.url
        ? "Trình duyệt chưa cấp URL tab cho extension"
        : "Tab hiện tại chưa được hỗ trợ";
  elements.pageMessage.textContent = supported
    ? "Đã nhận video. Nếu Bắt đầu báo lỗi quyền, bấm biểu tượng extension trên thanh công cụ ở tab này rồi thử lại."
    : !activeTab
      ? "Bấm biểu tượng extension ngay trên tab YouTube rồi chọn Làm mới tab."
      : !activeTab.url
        ? "Bấm Cấp quyền YouTube để Edge cho phép extension đọc URL video; capture chỉ bắt đầu khi bạn bấm Bắt đầu."
        : "Tab extension đang thấy không phải video YouTube. Chuyển sang tab /watch hoặc /shorts rồi bấm Cấp quyền YouTube & làm mới.";
  updateControls();
}

async function refreshTabContext() {
  activeTab = await getActiveTab();
  renderTabContext();
}

function renderHealth() {
  if (!health) {
    elements.serviceBadge.textContent = "Không kết nối";
    elements.serviceBadge.className = "service-badge is-error";
    elements.modelSelect.replaceChildren(new Option("Chưa có model", ""));
    elements.modelNote.textContent = "Hãy khởi động FastAPI tại 127.0.0.1:8000 rồi tải lại panel.";
    updateControls();
    return;
  }

  const previousModel = elements.modelSelect.value;
  elements.modelSelect.replaceChildren();
  for (const model of health.models) {
    elements.modelSelect.add(new Option(modelLabels[model] || model, model));
  }
  if (health.models.length === 0) {
    elements.modelSelect.add(new Option("Không có model khả dụng", ""));
  } else if (health.models.includes(previousModel)) {
    elements.modelSelect.value = previousModel;
  }

  const availableWithDependencies = health.ready || health.models.includes("openfs");
  elements.serviceBadge.textContent = availableWithDependencies ? "API local sẵn sàng" : "API chưa sẵn sàng";
  elements.serviceBadge.className = `service-badge ${availableWithDependencies ? "is-ready" : "is-error"}`;
  if (health.models.includes("openfs") && !health.ready) {
    elements.modelNote.textContent = `OpenFS đã nạp. BiGRU cần đủ checkpoint, MediaPipe và dependencies${health.blockers.length ? ` (${health.blockers.join("; ")})` : ""}.`;
  } else if (health.blockers.length) {
    elements.modelNote.textContent = `API báo thiếu: ${health.blockers.join("; ")}`;
  } else {
    const correction = health.textCorrection?.enabled
      ? `Tự sửa từ: ${health.textCorrection.model}.`
      : "OpenRouter chưa cấu hình; sẽ nối output recognizer nguyên bản.";
    elements.modelNote.textContent = `MiCT-RANet chưa được tích hợp. ${correction}`;
  }
  updateControls();
}

async function refreshHealth() {
  try {
    health = await getRecognitionHealth();
    renderHealth();
  } catch (error) {
    health = null;
    renderHealth();
    setMessage(elements.captureMessage, error instanceof Error ? error.message : "Không kết nối được API local.", "error");
  }
}

async function sendToWorker(message) {
  const response = await chrome.runtime.sendMessage({ target: "service-worker", ...message });
  if (!response?.ok) throw new Error(response?.message || "Extension không xử lý được yêu cầu.");
  return response;
}

function normalizePrediction(value) {
  return String(value || "").trim().replace(/\s+/g, " ").toLocaleLowerCase();
}

function enqueueStablePrediction(segment, rawPrediction) {
  segment.state = "correcting";
  liveCommitQueue = liveCommitQueue.then(async () => {
    let correction;
    try {
      correction = await correctRecognizedText(rawPrediction);
    } catch {
      correction = {
        text: rawPrediction,
        correction_applied: false,
        correction_status: "unavailable",
        correction_model: health?.textCorrection?.model || null,
      };
    }

    const finalText = String(correction.text || rawPrediction).trim() || rawPrediction;
    segment.result = {
      ...segment.result,
      raw_prediction: segment.result?.raw_prediction || rawPrediction,
      prediction: finalText,
      correction_applied: correction.correction_applied === true,
      correction_status: correction.correction_status || "unchanged",
      correction_model: correction.correction_model || null,
    };
    segment.state = "appended";
    segment.message = "Gợi ý ổn định đã được nối vào câu.";

    const previousText = elements.sentenceText.value;
    sentenceHistory.push(previousText);
    const separator = previousText && !/\s$/.test(previousText) && !/^\s/.test(finalText) ? " " : "";
    elements.sentenceText.value = `${previousText}${separator}${finalText}`;
    renderSentenceControls();
    renderDraft();
  }).catch((error) => {
    segment.state = "error";
    segment.message = error instanceof Error ? error.message : "Không thể hoàn thiện gợi ý live.";
    renderDraft();
  });
}

async function restoreCaptureState() {
  try {
    const status = await sendToWorker({ type: "GET_CAPTURE_STATUS" });
    if (status.active && activeTab?.id === status.tabId) {
      if (status.model && [...elements.modelSelect.options].some((option) => option.value === status.model)) {
        elements.modelSelect.value = status.model;
      }
      setCaptureState("capturing", "Phiên live trên tab này vẫn đang chạy; các cửa sổ được gửi tự động.");
      startClock();
    }
  } catch {
    // A missing offscreen document means there is no active session to restore.
  }
}

function handleExtensionMessage(message) {
  if (message?.target !== "sidepanel") return;
  switch (message.type) {
    case "CAPTURE_STATE":
      if (activeTab?.id !== message.tabId && message.state !== "stopped") return;
      if (message.state === "capturing") {
        if (captureState !== "capturing") startClock();
        setCaptureState("capturing", message.message || captureMessage);
      } else {
        stopClock();
        setCaptureState(message.state || "stopped", message.message || "");
      }
      break;
    case "SEGMENT_QUEUED": {
      const sequence = message.sequence;
      segments.set(sequence, { sequence, state: "queued", model: message.model || elements.modelSelect.value });
      activeDraftSequence ??= sequence;
      startClock();
      renderDraft();
      break;
    }
    case "SEGMENT_PROCESSING": {
      const segment = segments.get(message.sequence) || {
        sequence: message.sequence,
        model: elements.modelSelect.value,
      };
      segment.state = "processing";
      segments.set(segment.sequence, segment);
      const visibleDraft = segments.get(activeDraftSequence);
      if (!visibleDraft || ["error", "empty", "skipped", "discarded"].includes(visibleDraft.state)) {
        activeDraftSequence = segment.sequence;
      }
      renderDraft();
      break;
    }
    case "SEGMENT_RESULT": {
      const segment = segments.get(message.sequence) || {
        sequence: message.sequence,
        model: elements.modelSelect.value,
      };
      segment.result = message.result;
      segment.editedText = message.result?.prediction ?? "";
      const prediction = String(message.result?.prediction ?? "").trim();
      if (!prediction) {
        segment.state = "empty";
        segment.message = "Model không trả về chữ cho cửa sổ này; câu đã ghép được giữ nguyên.";
        stabilityCandidate = "";
        stabilityCandidateCount = 0;
        lastCommittedCandidate = "";
        activeDraftSequence = message.sequence;
      } else {
        const signature = normalizePrediction(prediction);
        if (signature === stabilityCandidate) {
          stabilityCandidateCount += 1;
        } else {
          stabilityCandidate = signature;
          stabilityCandidateCount = 1;
          lastCommittedCandidate = "";
        }
        activeDraftSequence = message.sequence;
        if (stabilityCandidateCount >= 2 && signature !== lastCommittedCandidate) {
          lastCommittedCandidate = signature;
          segment.state = "correcting";
          enqueueStablePrediction(segment, prediction);
        } else if (signature === lastCommittedCandidate) {
          segment.state = "duplicate";
          segment.message = "Gợi ý trùng cửa sổ trước; không nối lặp vào câu.";
        } else {
          segment.state = "candidate";
        }
      }
      segments.set(segment.sequence, segment);
      renderDraft();
      break;
    }
    case "SEGMENT_ERROR": {
      const segment = segments.get(message.sequence) || {
        sequence: message.sequence,
        model: elements.modelSelect.value,
      };
      segment.state = "error";
      segment.message = message.message || "Không nhận dạng được đoạn video.";
      segments.set(segment.sequence, segment);
      activeDraftSequence = segment.sequence;
      setCaptureState("capturing", "Live vẫn tiếp tục; cửa sổ tiếp theo sẽ được gửi tự động.");
      renderDraft();
      break;
    }
    case "SEGMENT_SKIPPED": {
      const segment = {
        sequence: message.sequence,
        model: elements.modelSelect.value,
        state: "skipped",
        message: message.message || "Cửa sổ đã được bỏ qua để giữ hàng đợi ngắn.",
      };
      segments.set(segment.sequence, segment);
      if (activeDraftSequence === null) activeDraftSequence = segment.sequence;
      setMessage(elements.captureMessage, segment.message);
      renderDraft();
      break;
    }
    default:
      break;
  }
}

async function startCapture() {
  try {
    await refreshTabContext();
    if (!activeTab?.id || !isSupportedVideoUrl(activeTab.url)) {
      throw new Error("Hãy mở video YouTube trước khi bắt đầu.");
    }
    await refreshHealth();
    if (!selectedModelIsAvailable()) {
      throw new Error("Model đang chọn chưa sẵn sàng. Kiểm tra trạng thái API local.");
    }
    const streamId = await chrome.tabCapture.getMediaStreamId({ targetTabId: activeTab.id });
    if (!streamId) throw new Error("Chrome không cấp được quyền lấy hình từ tab.");
    await sendToWorker({
      type: "START_CAPTURE",
      tabId: activeTab.id,
      tabUrl: activeTab.url,
      streamId,
      model: elements.modelSelect.value,
    });
    segments = new Map();
    activeDraftSequence = null;
    stabilityCandidate = "";
    stabilityCandidateCount = 0;
    lastCommittedCandidate = "";
    elements.draftText.dataset.sequence = "";
    startClock();
    setCaptureState("capturing", "Đang lấy hình video; âm thanh không được thu hoặc gửi.");
    renderDraft();
  } catch (error) {
    const message = error instanceof Error ? error.message : "Không thể bắt đầu capture.";
    setCaptureState("error", message.includes("Extension has not been invoked")
      ? "Hãy mở panel bằng biểu tượng extension trên thanh công cụ khi tab YouTube đang hoạt động, rồi bấm Bắt đầu lại."
      : message);
  }
}

async function stopCapture() {
  const currentDraft = segments.get(activeDraftSequence);
  if (currentDraft?.state === "candidate") {
    const signature = normalizePrediction(currentDraft.result?.prediction);
    if (signature && signature !== lastCommittedCandidate) {
      lastCommittedCandidate = signature;
      enqueueStablePrediction(currentDraft, currentDraft.result.prediction);
    }
  }
  try {
    await sendToWorker({ type: "STOP_CAPTURE", tabId: activeTab?.id });
  } catch (error) {
    setMessage(elements.captureMessage, error instanceof Error ? error.message : "Không thể dừng capture.", "error");
  }
  stopClock();
  setCaptureState("stopped", "Đã dừng live. Câu đã ghép vẫn được giữ trong panel.");
}

function useCurrentDraft() {
  const segment = segments.get(activeDraftSequence);
  const prediction = String(segment?.result?.prediction || "").trim();
  const signature = normalizePrediction(prediction);
  if (!segment || segment.state !== "candidate" || !signature) return;
  lastCommittedCandidate = signature;
  enqueueStablePrediction(segment, prediction);
  renderDraft();
}

function discardDraft() {
  const segment = segments.get(activeDraftSequence);
  if (!segment) return;
  const wasCandidate = segment.state === "candidate";
  const signature = normalizePrediction(segment.result?.prediction);
  segment.state = "discarded";
  segments.set(segment.sequence, segment);
  if (wasCandidate && signature === stabilityCandidate) {
    stabilityCandidate = "";
    stabilityCandidateCount = 0;
    lastCommittedCandidate = "";
  }
  activeDraftSequence = null;
  renderDraft();
}

function undoSentence() {
  if (sentenceHistory.length === 0) return;
  elements.sentenceText.value = sentenceHistory.pop();
  renderSentenceControls();
}

function clearSentence() {
  elements.sentenceText.value = "";
  sentenceHistory = [];
  renderSentenceControls();
}

async function copySentence() {
  try {
    await navigator.clipboard.writeText(elements.sentenceText.value);
    setMessage(elements.requestMessage, "Đã sao chép câu vào clipboard.", "success");
  } catch {
    setMessage(elements.requestMessage, "Chrome chưa cấp quyền clipboard. Hãy chọn và sao chép văn bản thủ công.", "error");
  }
}

elements.startButton.addEventListener("click", () => void startCapture());
elements.stopButton.addEventListener("click", () => void stopCapture());
elements.useDraftButton.addEventListener("click", useCurrentDraft);
elements.refreshTabButton.addEventListener("click", async () => {
  try {
    const granted = await chrome.permissions.request({ origins: YOUTUBE_ORIGINS });
    if (!granted) {
      elements.pageMessage.textContent = "Edge chưa cấp quyền YouTube. Cho phép quyền rồi bấm lại để nhận diện video.";
      return;
    }
    await refreshTabContext();
  } catch (error) {
    elements.pageMessage.textContent = error instanceof Error
      ? `Không xin được quyền YouTube: ${error.message}`
      : "Không xin được quyền đọc URL YouTube.";
  }
});
elements.discardButton.addEventListener("click", discardDraft);
elements.undoButton.addEventListener("click", undoSentence);
elements.clearButton.addEventListener("click", clearSentence);
elements.copyButton.addEventListener("click", () => void copySentence());
elements.modelSelect.addEventListener("change", updateControls);
elements.sentenceText.addEventListener("input", () => {
  // Treat manual edits as the new baseline so Undo cannot erase user-entered text.
  sentenceHistory = [];
  renderSentenceControls();
});

chrome.runtime.onMessage.addListener(handleExtensionMessage);
chrome.tabs.onActivated.addListener(() => {
  void refreshTabContext();
});
chrome.tabs.onUpdated.addListener((_tabId, changeInfo) => {
  if (changeInfo.url || changeInfo.status === "complete") {
    void refreshTabContext();
  }
});
window.addEventListener("focus", () => void refreshTabContext());
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) void refreshTabContext();
});

setInterval(() => void refreshHealth(), 30_000);
void Promise.all([refreshTabContext(), refreshHealth()]).then(() => restoreCaptureState());
renderDraft();
renderSentenceControls();
