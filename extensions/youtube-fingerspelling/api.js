const API_BASE_URL = "http://127.0.0.1:8000";
const REQUEST_TIMEOUT_MS = 180_000;

async function fetchWithTimeout(url, options = {}) {
  const { signal: externalSignal, ...fetchOptions } = options;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  const abortFromExternal = () => controller.abort(externalSignal?.reason);
  if (externalSignal?.aborted) {
    abortFromExternal();
  } else {
    externalSignal?.addEventListener("abort", abortFromExternal, { once: true });
  }
  try {
    return await fetch(url, {
      ...fetchOptions,
      credentials: "omit",
      cache: "no-store",
      signal: controller.signal,
    });
  } finally {
    clearTimeout(timeout);
    externalSignal?.removeEventListener("abort", abortFromExternal);
  }
}

function responseMessage(payload, fallback) {
  if (payload && typeof payload === "object" && typeof payload.message === "string") {
    return payload.message;
  }
  if (payload && typeof payload === "object" && typeof payload.detail === "string") {
    return payload.detail;
  }
  return fallback;
}

export async function getRecognitionHealth() {
  let response;
  try {
    response = await fetchWithTimeout(`${API_BASE_URL}/health`);
  } catch (error) {
    if (error?.name === "AbortError") {
      throw new Error("Dịch vụ nhận dạng mất quá nhiều thời gian để phản hồi.");
    }
    throw new Error("Không kết nối được dịch vụ local tại 127.0.0.1:8000. Hãy khởi động FastAPI.");
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok || !payload || typeof payload !== "object") {
    throw new Error(responseMessage(payload, `Dịch vụ trả HTTP ${response.status}.`));
  }
  return {
    ready: payload.video_inference_ready === true,
    models: Array.isArray(payload.available_models)
      ? payload.available_models.filter((model) => typeof model === "string")
      : [],
    blockers: Array.isArray(payload.blockers) ? payload.blockers : [],
    textCorrection: payload.text_correction && typeof payload.text_correction === "object"
      ? payload.text_correction
      : { enabled: false, model: null, status: "not_configured" },
  };
}

export async function predictSegment(blob, model, signal) {
  if (!(blob instanceof Blob) || blob.size === 0) {
    throw new Error("Đoạn video rỗng. Hãy phát video thêm một lúc rồi thử lại.");
  }
  if (blob.size > 100_000_000) {
    throw new Error("Đoạn video vượt quá giới hạn 100 MB. Hãy chọn đoạn ngắn hơn.");
  }

  const body = new FormData();
  body.append("file", blob, "youtube-segment.webm");
  body.append("model", model);
  body.append("llm_correct", "false");

  let response;
  try {
    response = await fetchWithTimeout(`${API_BASE_URL}/predict`, {
      method: "POST",
      body,
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    if (error?.name === "AbortError") {
      throw new Error("Nhận dạng quá thời gian chờ. Hãy thử một đoạn ngắn hơn.");
    }
    throw new Error("Mất kết nối với dịch vụ local trong lúc nhận dạng.");
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(responseMessage(payload, `Nhận dạng thất bại (HTTP ${response.status}).`));
  }
  if (!payload || payload.status !== "success" || typeof payload.prediction !== "string") {
    throw new Error("Dịch vụ trả về kết quả không hợp lệ. Hãy kiểm tra phiên bản backend.");
  }
  return payload;
}

export async function correctRecognizedText(text, signal) {
  const rawText = String(text || "").trim();
  if (!rawText) {
    return {
      text: rawText,
      correction_applied: false,
      correction_status: "unchanged",
      correction_model: null,
    };
  }

  let response;
  try {
    response = await fetchWithTimeout(`${API_BASE_URL}/correct-text`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: rawText }),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    if (error?.name === "AbortError") {
      throw new Error("Gợi ý sửa chữ quá thời gian chờ.");
    }
    throw new Error("Không kết nối được dịch vụ sửa chữ local.");
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok || !payload || typeof payload.text !== "string") {
    throw new Error(responseMessage(payload, `Sửa chữ thất bại (HTTP ${response.status}).`));
  }
  return payload;
}
