import { predictSegment } from "./api.js";

const WINDOW_DURATION_MS = 6_000;
const WINDOW_STRIDE_MS = 4_000;
const MAX_PENDING_SEGMENTS = 2;
const MAX_CONCURRENT_WINDOWS = 2;

let active = false;
let activeTabId = null;
let activeStream = null;
let currentModel = "bigru";
let nextSequence = 1;
let sessionStartedAt = 0;
let windowScheduler = null;
let activeRecorders = new Map();
let pendingSegments = [];
let processingSegment = false;
let requestController = null;

function sendPanelMessage(message) {
  void chrome.runtime.sendMessage({ target: "sidepanel", ...message }).catch(() => undefined);
}

function notifyState(state, message = "", targetTabId = activeTabId) {
  sendPanelMessage({
    type: "CAPTURE_STATE",
    state,
    message,
    tabId: targetTabId,
    pendingCount: pendingSegments.length + (processingSegment ? 1 : 0),
    activeWindowCount: activeRecorders.size,
    windowDurationMs: WINDOW_DURATION_MS,
    windowStrideMs: WINDOW_STRIDE_MS,
  });
}

function chooseMimeType() {
  const candidates = [
    "video/webm;codecs=vp9",
    "video/webm;codecs=vp8",
    "video/webm",
  ];
  return candidates.find((type) => MediaRecorder.isTypeSupported(type)) || "";
}

function reportSkipped(sequence, reason) {
  sendPanelMessage({ type: "SEGMENT_SKIPPED", sequence, message: reason });
}

function failCapture(message) {
  const failedTabId = activeTabId;
  void stopCapture(true);
  sendPanelMessage({ type: "CAPTURE_STATE", state: "error", message, tabId: failedTabId });
}

function startWindowRecorder() {
  if (!active || !activeStream) return;
  if (activeRecorders.size >= MAX_CONCURRENT_WINDOWS) {
    reportSkipped(nextSequence++, "Bỏ qua cửa sổ vì capture đang bận; các cửa sổ sau sẽ tự tiếp tục.");
    return;
  }

  const mimeType = chooseMimeType();
  if (!mimeType) {
    failCapture("Chrome không hỗ trợ ghi đoạn video WebM trên máy này.");
    return;
  }

  const sequence = nextSequence++;
  const startedAtMs = Math.max(0, Date.now() - sessionStartedAt);
  const chunks = [];
  let recorder;
  try {
    recorder = new MediaRecorder(activeStream, { mimeType });
  } catch (error) {
    failCapture(error instanceof Error ? error.message : "Không thể tạo cửa sổ video.");
    return;
  }

  const entry = {
    recorder,
    sequence,
    startedAtMs,
    model: currentModel,
    stopTimer: null,
  };
  recorder.ondataavailable = (event) => {
    if (event.data && event.data.size > 0) chunks.push(event.data);
  };
  recorder.onerror = () => {
    if (!active) return;
    failCapture("Không thể ghi video từ tab. Capture đã dừng; hãy bắt đầu lại.");
  };
  recorder.onstop = () => {
    clearTimeout(entry.stopTimer);
    activeRecorders.delete(sequence);
    if (!active) return;

    const blob = new Blob(chunks, { type: mimeType });
    if (blob.size < 2_048) {
      reportSkipped(sequence, "Cửa sổ quá ngắn hoặc không có hình đủ để nhận dạng.");
      notifyState("capturing");
      return;
    }

    if (pendingSegments.length >= MAX_PENDING_SEGMENTS) {
      const dropped = pendingSegments.shift();
      if (dropped) {
        dropped.blob = null;
        reportSkipped(dropped.sequence, "Model đang xử lý chậm; bỏ cửa sổ cũ đang chờ để giữ bản dịch gần live hơn.");
      }
    }

    pendingSegments.push({ sequence, startedAtMs, blob, model: entry.model });
    sendPanelMessage({
      type: "SEGMENT_QUEUED",
      sequence,
      startedAtMs,
      model: entry.model,
      pendingCount: pendingSegments.length + (processingSegment ? 1 : 0),
    });
    notifyState("capturing");
    void processPendingSegments();
  };

  try {
    recorder.start(500);
    activeRecorders.set(sequence, entry);
    entry.stopTimer = setTimeout(() => {
      if (active && recorder.state === "recording") recorder.stop();
    }, WINDOW_DURATION_MS);
  } catch (error) {
    activeRecorders.delete(sequence);
    failCapture(error instanceof Error ? error.message : "Không thể bắt đầu ghi video.");
    return;
  }

  sendPanelMessage({
    type: "WINDOW_STARTED",
    sequence,
    startedAtMs,
    windowDurationMs: WINDOW_DURATION_MS,
    windowStrideMs: WINDOW_STRIDE_MS,
  });
  notifyState("capturing", "Đang lấy hình liên tục; extension tự gửi các cửa sổ video để nhận dạng.");
}

async function processPendingSegments() {
  if (processingSegment || !active) return;
  processingSegment = true;

  try {
    while (active && pendingSegments.length > 0) {
      const segment = pendingSegments.shift();
      if (!segment) continue;
      requestController = new AbortController();
      sendPanelMessage({
        type: "SEGMENT_PROCESSING",
        sequence: segment.sequence,
        startedAtMs: segment.startedAtMs,
        pendingCount: pendingSegments.length + 1,
      });

      try {
        const result = await predictSegment(segment.blob, segment.model, requestController.signal);
        if (active) {
          sendPanelMessage({
            type: "SEGMENT_RESULT",
            sequence: segment.sequence,
            startedAtMs: segment.startedAtMs,
            result,
          });
        }
      } catch (error) {
        if (active && error?.name !== "AbortError") {
          sendPanelMessage({
            type: "SEGMENT_ERROR",
            sequence: segment.sequence,
            startedAtMs: segment.startedAtMs,
            message: error instanceof Error ? error.message : "Không nhận dạng được cửa sổ video.",
          });
        }
      } finally {
        segment.blob = null;
        requestController = null;
        notifyState(active ? "capturing" : "stopped");
      }
    }
  } finally {
    processingSegment = false;
    notifyState(active ? "capturing" : "stopped");
  }
}

async function beginCapture({ tabId, streamId, model }) {
  if (active) throw new Error("Capture hiện đã chạy.");
  if (!Number.isInteger(tabId) || typeof streamId !== "string" || !streamId) {
    throw new Error("Thiếu thông tin tab hoặc luồng video.");
  }

  const stream = await navigator.mediaDevices.getUserMedia({
    audio: false,
    video: {
      mandatory: {
        chromeMediaSource: "tab",
        chromeMediaSourceId: streamId,
      },
    },
  });
  const videoTracks = stream.getVideoTracks();
  if (videoTracks.length === 0) {
    stream.getTracks().forEach((track) => track.stop());
    throw new Error("Chrome không trả về hình ảnh video từ tab.");
  }

  active = true;
  activeTabId = tabId;
  activeStream = stream;
  currentModel = typeof model === "string" ? model : "bigru";
  nextSequence = 1;
  sessionStartedAt = Date.now();
  activeRecorders = new Map();
  pendingSegments = [];
  processingSegment = false;
  videoTracks.forEach((track) => {
    track.addEventListener("ended", () => {
      if (active) void stopCapture(true);
    }, { once: true });
  });

  startWindowRecorder();
  if (!active) throw new Error("Không thể mở cửa sổ video đầu tiên.");
  windowScheduler = setInterval(startWindowRecorder, WINDOW_STRIDE_MS);
  notifyState("capturing", "Live đã chạy: cửa sổ 6 giây, tự cập nhật mỗi 4 giây.");
}

async function stopCapture(discardPending = true) {
  const stoppedTabId = activeTabId;
  active = false;
  clearInterval(windowScheduler);
  windowScheduler = null;
  pendingSegments.forEach((segment) => { segment.blob = null; });
  pendingSegments = [];
  requestController?.abort();
  requestController = null;

  for (const entry of activeRecorders.values()) {
    clearTimeout(entry.stopTimer);
    if (entry.recorder.state === "recording") entry.recorder.stop();
  }
  activeRecorders.clear();

  if (activeStream) activeStream.getTracks().forEach((track) => track.stop());
  activeStream = null;
  activeTabId = null;
  sessionStartedAt = 0;
  notifyState("stopped", discardPending
    ? "Đã dừng capture và xóa các cửa sổ chưa xử lý."
    : "Capture đã dừng.", stoppedTabId);
  return { ok: true };
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.target !== "offscreen") return undefined;

  const action = (async () => {
    switch (message.type) {
      case "CAPTURE_START":
        await beginCapture(message);
        return { ok: true };
      case "CAPTURE_STATUS":
        return {
          ok: true,
          active,
          tabId: activeTabId,
          model: currentModel,
          pendingCount: pendingSegments.length + (processingSegment ? 1 : 0),
          activeWindowCount: activeRecorders.size,
          windowDurationMs: WINDOW_DURATION_MS,
          windowStrideMs: WINDOW_STRIDE_MS,
        };
      case "CAPTURE_STOP":
        return stopCapture(message.discardPending !== false);
      default:
        return { ok: false, message: "Lệnh capture không được hỗ trợ." };
    }
  })();

  action.then(sendResponse).catch((error) => {
    sendResponse({
      ok: false,
      message: error instanceof Error ? error.message : "Không thể xử lý luồng video.",
    });
  });
  return true;
});
