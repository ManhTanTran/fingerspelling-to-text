export type PredictionResponse = {
  status: "success";
  prediction: string;
  raw_prediction?: string;
  correction_applied?: boolean;
  correction_status?: string;
  correction_model?: string | null;
  needs_review: null;
  processing_time_ms: number;
  latency_ms: number;
  model_version: string;
  device: string;
  input_duration_seconds: number;
  input_fps: number;
  input_width: number;
  input_height: number;
  input_frames: number;
  landmark_frames: number;
  hand_detection_rate: number;
  selected_hand: string;
  feature_dim: number;
  feature_shape: number[];
  preprocessing_pipeline: string;
  coordinate_adapter: string;
  coordinate_compatibility_verified: false;
  stage_timings_ms: Record<string, number>;
  upload_size_bytes: number;
  note: string;
};

export type ContinuousSegmentResponse = {
  index: number;
  start_frame: number;
  end_frame_exclusive: number;
  start_seconds: number;
  end_seconds: number;
  frame_count: number;
  sampled_frame_count: number;
  translation: string;
  boundary_score?: number | null;
  raw_translation?: string | null;
  video_review_decision?: "KEEP" | "REVISE" | "UNCERTAIN" | null;
  video_review_status?: "reviewed" | "unavailable" | null;
  video_review_suggestion?: string | null;
  video_review_reason?: string | null;
  video_review_latency_ms?: number | null;
};

export type ContinuousTranslationResponse = {
  status: "success";
  prediction: string;
  raw_prediction: string;
  correction_applied?: false;
  correction_model?: null;
  model_version: string;
  device: string;
  input_duration_seconds: number;
  input_fps: number;
  input_width: number;
  input_height: number;
  input_frames: number;
  segment_count: number;
  segments: ContinuousSegmentResponse[];
  video_review_enabled?: boolean;
  video_review_status?: "not_requested" | "complete" | "partial";
  video_review_model?: string | null;
  video_review_suggestion_count?: number;
  video_review_completed_count?: number;
  video_review_error_count?: number;
  video_review_cost_usd?: number | null;
  video_review_processing_time_ms?: number | null;
  processing_time_ms: number;
  latency_ms: number;
  stage_timings_ms: Record<string, number>;
  note: string;
};

export type RecognitionResponse = PredictionResponse | ContinuousTranslationResponse;

export type ApiError = { status: "error"; message: string; details?: unknown };

export type ServiceHealth = {
  reachable: boolean;
  videoInferenceReady: boolean;
  availableModels: string[];
  blockers: string[];
  openfsBlocker: string | null;
  continuousConfigured: boolean;
  continuousBlockers: string[];
  continuousPipeline: string | null;
  continuousPoseDevice: string | null;
  /** "warm" keeps models loaded between requests; "per_request" loads them every time. */
  continuousMode: string | null;
  continuousWarmState: string | null;
  continuousLoaded: boolean;
  textCorrectionEnabled: boolean;
  textCorrectionModel: string | null;
  videoReviewEnabled: boolean;
  videoReviewModel: string | null;
  /** True when the endpoint answered but does not look like this project's API. */
  unexpectedService: boolean;
};

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export const OFFLINE_HEALTH: ServiceHealth = {
  reachable: false,
  videoInferenceReady: false,
  availableModels: [],
  blockers: [],
  openfsBlocker: null,
  continuousConfigured: false,
  continuousBlockers: [],
  continuousPipeline: null,
  continuousPoseDevice: null,
  continuousMode: null,
  continuousWarmState: null,
  continuousLoaded: false,
  textCorrectionEnabled: false,
  textCorrectionModel: null,
  videoReviewEnabled: false,
  videoReviewModel: null,
  unexpectedService: false,
};

const isRecord = (value: unknown): value is Record<string, unknown> => value !== null && typeof value === "object";
const stringList = (value: unknown) => Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];

/** Parses GET /health defensively; missing fields are treated as unavailable. */
export function parseHealth(payload: unknown, ok: boolean): ServiceHealth {
  if (!isRecord(payload)) return { ...OFFLINE_HEALTH, reachable: true, unexpectedService: true };
  const continuous = isRecord(payload.continuous_asl) ? payload.continuous_asl : {};
  const openfs = isRecord(payload.openfs) ? payload.openfs : {};
  const correction = isRecord(payload.text_correction) ? payload.text_correction : {};
  const videoReview = isRecord(payload.video_review) ? payload.video_review : {};
  return {
    reachable: true,
    videoInferenceReady: ok && payload.video_inference_ready === true,
    availableModels: stringList(payload.available_models),
    blockers: stringList(payload.blockers),
    openfsBlocker: typeof openfs.blocker === "string" ? openfs.blocker : null,
    continuousConfigured: continuous.configured === true,
    continuousBlockers: stringList(continuous.blockers),
    continuousPipeline: typeof continuous.pipeline === "string" ? continuous.pipeline : null,
    continuousPoseDevice: typeof continuous.pose_device === "string" ? continuous.pose_device : null,
    continuousMode: typeof continuous.mode === "string" ? continuous.mode : null,
    continuousWarmState: typeof continuous.warm_state === "string" ? continuous.warm_state : null,
    continuousLoaded: continuous.loaded === true,
    textCorrectionEnabled: correction.enabled === true,
    textCorrectionModel: typeof correction.model === "string" ? correction.model : null,
    videoReviewEnabled: videoReview.enabled === true,
    videoReviewModel: typeof videoReview.model === "string" ? videoReview.model : null,
    unexpectedService: !("video_inference_ready" in payload),
  };
}

export async function fetchHealth(signal?: AbortSignal): Promise<ServiceHealth> {
  try {
    const response = await fetch(`${API_BASE_URL}/health`, { signal });
    const payload: unknown = await response.json().catch(() => null);
    return parseHealth(payload, response.ok);
  } catch {
    return OFFLINE_HEALTH;
  }
}

function describeHttpError(status: number, payload: unknown, fallback: string): string {
  const serverMessage = isRecord(payload) && typeof payload.message === "string" ? payload.message : "";
  const hint: Record<number, string> = {
    400: "The video could not be processed.",
    413: "The video is larger than the 100 MB upload limit.",
    415: "Only MP4 or WebM videos are accepted.",
    422: "The request was rejected by the service.",
    503: "The model needed for this task is not available on the service.",
  };
  if (serverMessage) return hint[status] && status !== 400 ? `${hint[status]} ${serverMessage}` : serverMessage;
  return hint[status] ?? `${fallback} (HTTP ${status}).`;
}

function isAbort(cause: unknown) {
  return cause instanceof DOMException && cause.name === "AbortError";
}

export class RequestCancelledError extends Error {
  constructor() {
    super("Request cancelled.");
    this.name = "RequestCancelledError";
  }
}

export async function recognizeVideo(
  file: File,
  hand: "left" | "right" | "auto" = "auto",
  model: "bigru" | "openfs" = "bigru",
  options: { llmCorrect?: boolean; signal?: AbortSignal } = {},
): Promise<PredictionResponse> {
  const body = new FormData();
  body.append("file", file, file.name);
  if (hand !== "auto") body.append("hand", hand);
  body.append("model", model);
  if (options.llmCorrect !== undefined) body.append("llm_correct", options.llmCorrect ? "true" : "false");

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/predict`, { method: "POST", body, signal: options.signal });
  } catch (cause) {
    if (isAbort(cause)) throw new RequestCancelledError();
    throw new Error(`Cannot reach the recognition service at ${API_BASE_URL}. Start FastAPI and try again.`);
  }

  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(describeHttpError(response.status, payload, "Recognition failed"));
  }
  if (
    !payload ||
    typeof payload !== "object" ||
    !("status" in payload) || payload.status !== "success" ||
    !("prediction" in payload) || typeof payload.prediction !== "string" ||
    !("processing_time_ms" in payload) || typeof payload.processing_time_ms !== "number"
  ) {
    throw new Error("Recognition service returned an invalid response. Check that the backend is up to date.");
  }
  return payload as PredictionResponse;
}

export async function translateContinuousVideo(
  file: File,
  options: { videoReview?: boolean; signal?: AbortSignal } = {},
): Promise<ContinuousTranslationResponse> {
  const body = new FormData();
  body.append("file", file, file.name);
  if (options.videoReview) body.append("video_review", "true");

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/continuous-translate`, { method: "POST", body, signal: options.signal });
  } catch (cause) {
    if (isAbort(cause)) throw new RequestCancelledError();
    throw new Error(`Cannot reach the continuous ASL service at ${API_BASE_URL}. Start FastAPI and try again.`);
  }

  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(describeHttpError(response.status, payload, "Continuous ASL translation failed"));
  }
  if (
    !payload || typeof payload !== "object" ||
    !("status" in payload) || payload.status !== "success" ||
    !("prediction" in payload) || typeof payload.prediction !== "string" ||
    !("segments" in payload) || !Array.isArray(payload.segments) ||
    !("processing_time_ms" in payload) || typeof payload.processing_time_ms !== "number"
  ) {
    throw new Error("Continuous ASL service returned an invalid response. Check that FastAPI is up to date.");
  }
  return payload as ContinuousTranslationResponse;
}
