import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import {
  API_BASE_URL,
  OFFLINE_HEALTH,
  RequestCancelledError,
  fetchHealth,
  recognizeVideo,
  translateContinuousVideo,
  type ContinuousSegmentResponse,
  type RecognitionResponse,
  type ServiceHealth,
} from "./api";

type Status = "ready" | "recording" | "processing" | "prediction" | "error";
type CaptureMode = "camera" | "upload";
type ClipTask = "fingerspelling" | "continuous_asl";
type AppMode = "clip" | "live";
type LiveWindowStatus = "queued" | "processing" | "complete" | "error" | "skipped";
type LiveMotionState = "waiting" | "signing" | "pausing";
type ServiceStatus = "checking" | "ready" | "not_ready" | "offline";
type EventName =
  | "recognition_started"
  | "recognition_completed"
  | "prediction_received"
  | "edit_started"
  | "text_modified"
  | "retry"
  | "confirm"
  | "undo"
  | "clear"
  | "task_completed"
  | "live_started"
  | "live_stopped"
  | "live_window_completed"
  | "live_window_skipped";
type InteractionEvent = { event: EventName; at: string; details?: Record<string, number | string> };
type LiveWindowView = {
  sequence: number;
  durationSeconds: number;
  state: LiveWindowStatus;
  model: string;
  prediction?: string;
  rawPrediction?: string;
  latencyMs?: number;
  message?: string;
};
type LiveWindowJob = {
  sequence: number;
  runId: number;
  file: File;
  hand: "left" | "right" | "auto";
  model: "bigru" | "openfs";
  llmCorrect: boolean;
};

const statusCopy: Record<Status, string> = {
  ready: "Ready for a clip",
  recording: "Recording from your camera",
  processing: "Finding hand shapes and decoding text",
  prediction: "Draft ready for your review",
  error: "Recognition needs attention",
};

const liveWindowStateCopy: Record<LiveWindowStatus, string> = {
  queued: "Queued",
  processing: "Recognizing",
  complete: "Done",
  error: "Failed",
  skipped: "Skipped",
};

const serviceStatusCopy: Record<ServiceStatus, string> = {
  checking: "Checking",
  ready: "Online",
  not_ready: "Needs setup",
  offline: "Offline",
};

/**
 * Fingerspelling (BiGRU/OpenFS via /predict) is hidden from the main UI; the product
 * focuses on continuous ASL. Set VITE_ENABLE_FINGERSPELLING=true to bring it back.
 * The backend /predict endpoint is unchanged.
 */
const FINGERSPELLING_ENABLED = import.meta.env.VITE_ENABLE_FINGERSPELLING === "true";
const MAX_LIVE_WORK = 2;
const MAX_LIVE_TIMELINE = 12;
const MIN_LIVE_WINDOW_SECONDS = 1.5;
const MIN_LIVE_WINDOW_BYTES = 2_048;
const LIVE_MOTION_SAMPLE_MS = 200;
const LIVE_IDLE_THRESHOLD_MS = 2_000;
const LIVE_MAX_WINDOW_MS = 115_000;
const LIVE_MOTION_RATIO_THRESHOLD = 0.025;
const LIVE_PIXEL_DELTA_THRESHOLD = 28;

/** Product mark: a clip cut into segments, with one segment in the data hue. */
function BrandMark() {
  return (
    <svg className="brand-mark" viewBox="0 0 22 22" aria-hidden="true">
      <rect x="1" y="7" width="6" height="8" rx="1.5" />
      <rect className="brand-mark-active" x="8" y="7" width="8" height="8" rx="1.5" />
      <rect x="17" y="7" width="4" height="8" rx="1.5" />
    </svg>
  );
}

function LandmarkMark() {
  const points = [
    [92, 25], [68, 30], [48, 43], [35, 58], [26, 71],
    [115, 36], [107, 55], [100, 72], [94, 88],
    [135, 53], [131, 74], [127, 94], [122, 112],
    [151, 76], [153, 97], [154, 116], [154, 134],
    [163, 102], [171, 120], [177, 138], [180, 156],
  ];
  const bones = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12], [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [17, 18], [18, 19], [19, 20], [0, 17]];
  return (
    <svg className="landmark-mark" viewBox="0 0 210 180" role="img" aria-label="Hand landmark guide">
      {bones.map(([a, b]) => <line key={`${a}-${b}`} x1={points[a][0]} y1={points[a][1]} x2={points[b][0]} y2={points[b][1]} />)}
      {points.map(([cx, cy], index) => <circle key={index} cx={cx} cy={cy} r={index === 0 ? 5 : 3.2} />)}
    </svg>
  );
}

function formatClock(milliseconds: number) {
  const seconds = Math.max(0, Math.floor(milliseconds / 1000));
  return `${Math.floor(seconds / 60).toString().padStart(2, "0")}:${(seconds % 60).toString().padStart(2, "0")}`;
}

type CapabilityState = "ready" | "missing" | "unknown";

function continuousLoadCopy(health: ServiceHealth) {
  if (health.continuousMode !== "warm") return "models load per request";
  if (health.continuousLoaded) return "models loaded";
  if (health.continuousWarmState === "starting") return "loading models…";
  if (health.continuousWarmState === "failed") return "warm-up failed, will retry on first clip";
  return "models load on first clip";
}

function CapabilityRow({ label, state, detail }: { label: string; state: CapabilityState; detail: string }) {
  const stateLabel = state === "ready" ? "Available" : state === "missing" ? "Unavailable" : "Unknown";
  return (
    <li className={`capability capability-${state}`}>
      <span className="capability-dot" aria-hidden="true" />
      <span className="capability-copy"><strong>{label}</strong><small>{detail}</small></span>
      <span className="capability-state">{stateLabel}</span>
    </li>
  );
}

function SegmentTimeline({
  segments,
  duration,
  activeIndex,
  onSeek,
}: {
  segments: ContinuousSegmentResponse[];
  duration: number;
  activeIndex: number | null;
  onSeek: (segment: ContinuousSegmentResponse) => void;
}) {
  if (!segments.length || duration <= 0) return null;
  return (
    <div className="segment-track" role="group" aria-label="Segment positions in the clip">
      {segments.map((segment, position) => {
        const left = Math.min(100, (segment.start_seconds / duration) * 100);
        const width = Math.max(0.8, Math.min(100 - left, ((segment.end_seconds - segment.start_seconds) / duration) * 100));
        return (
          <button
            key={segment.index}
            type="button"
            className={`segment-track-item ${activeIndex === segment.index ? "is-active" : ""}`}
            style={{ left: `${left}%`, width: `${width}%`, "--i": position } as CSSProperties}
            onClick={() => onSeek(segment)}
            aria-label={`Play segment ${position + 1}, ${segment.start_seconds.toFixed(1)} to ${segment.end_seconds.toFixed(1)} seconds`}
            title={`Segment ${position + 1}: ${segment.start_seconds.toFixed(1)}–${segment.end_seconds.toFixed(1)} s`}
          >
            <span aria-hidden="true">{position + 1}</span>
          </button>
        );
      })}
    </div>
  );
}

function App() {
  const [activeMode, setActiveMode] = useState<AppMode>("clip");
  const [status, setStatus] = useState<Status>("ready");
  const [captureMode, setCaptureMode] = useState<CaptureMode>("camera");
  const [serviceStatus, setServiceStatus] = useState<ServiceStatus>("checking");
  const [videoFile, setVideoFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [prediction, setPrediction] = useState<RecognitionResponse | null>(null);
  const [draftText, setDraftText] = useState("");
  const [confirmedText, setConfirmedText] = useState("");
  const [audienceDisplayOpen, setAudienceDisplayOpen] = useState(false);
  const [audienceFontSize, setAudienceFontSize] = useState(48);
  const [history, setHistory] = useState<string[]>([]);
  const [hand, setHand] = useState<"auto" | "left" | "right">("auto");
  const [model, setModel] = useState<"bigru" | "openfs">("bigru");
  const [openfsAvailable, setOpenfsAvailable] = useState(false);
  const [continuousAslAvailable, setContinuousAslAvailable] = useState(false);
  const [clipTask, setClipTask] = useState<ClipTask>(FINGERSPELLING_ENABLED ? "fingerspelling" : "continuous_asl");
  const [error, setError] = useState("");
  const [cameraError, setCameraError] = useState("");
  const [cameraOn, setCameraOn] = useState(false);
  const [consent, setConsent] = useState(false);
  const [events, setEvents] = useState<InteractionEvent[]>([]);
  const [copyMessage, setCopyMessage] = useState("");
  const [browserElapsedMs, setBrowserElapsedMs] = useState<number | null>(null);
  const [liveStarting, setLiveStarting] = useState(false);
  const [liveActive, setLiveActive] = useState(false);
  const [liveStopping, setLiveStopping] = useState(false);
  const [liveMotionState, setLiveMotionState] = useState<LiveMotionState>("waiting");
  const [liveQueueCount, setLiveQueueCount] = useState(0);
  const [liveElapsedMs, setLiveElapsedMs] = useState(0);
  const [liveDraftText, setLiveDraftText] = useState("");
  const [liveWindows, setLiveWindows] = useState<LiveWindowView[]>([]);
  const [liveError, setLiveError] = useState("");
  const [health, setHealth] = useState<ServiceHealth>(OFFLINE_HEALTH);
  const [llmCorrect, setLlmCorrect] = useState(true);
  const [processingElapsedMs, setProcessingElapsedMs] = useState(0);
  const [activeSegment, setActiveSegment] = useState<number | null>(null);
  const [notice, setNotice] = useState("");
  const [previewError, setPreviewError] = useState(false);
  const recognitionAbortRef = useRef<AbortController | null>(null);
  const processingStartedAtRef = useRef<number | null>(null);
  const selectedVideoRef = useRef<HTMLVideoElement>(null);
  const audienceDialogRef = useRef<HTMLDialogElement>(null);
  const segmentStopAtRef = useRef<number | null>(null);
  const liveLlmCorrectRef = useRef(true);
  const cameraRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const editStartedRef = useRef(false);
  const modelChoiceInitializedRef = useRef(false);
  const modelChoiceTouchedRef = useRef(false);
  const liveRecorderRef = useRef<MediaRecorder | null>(null);
  const liveStartedAtRef = useRef<number | null>(null);
  const liveWindowStartedAtRef = useRef<number | null>(null);
  const liveMotionRafRef = useRef<number | null>(null);
  const liveLastMotionAtRef = useRef<number | null>(null);
  const liveMotionHitCountRef = useRef(0);
  const liveBoundaryPendingRef = useRef(false);
  const liveMotionPendingRef = useRef(false);
  const liveActiveRef = useRef(false);
  const liveProcessingRef = useRef(false);
  const liveQueueRef = useRef<LiveWindowJob[]>([]);
  const liveRunIdRef = useRef(0);
  const liveSequenceRef = useRef(0);
  const liveFinalizeRunRef = useRef<number | null>(null);

  useEffect(() => {
    const dialog = audienceDialogRef.current;
    if (!dialog) return;
    if (audienceDisplayOpen && !dialog.open) dialog.showModal();
    if (!audienceDisplayOpen && dialog.open) dialog.close();
  }, [audienceDisplayOpen]);

  const attachCameraVideo = useCallback((element: HTMLVideoElement | null) => {
    cameraRef.current = element;
    if (element && streamRef.current) {
      element.srcObject = streamRef.current;
      void element.play().catch(() => undefined);
    }
  }, []);

  const checkService = useCallback(async () => {
    setServiceStatus("checking");
    const next = await fetchHealth();
    setHealth(next);
    if (!next.reachable) {
      setOpenfsAvailable(false);
      setContinuousAslAvailable(false);
      setServiceStatus("offline");
      return;
    }
    const hasOpenfs = next.availableModels.includes("openfs");
    const hasContinuousAsl = next.availableModels.includes("continuous_asl");
    setOpenfsAvailable(hasOpenfs);
    setContinuousAslAvailable(hasContinuousAsl);
    if (hasOpenfs && !modelChoiceInitializedRef.current && !modelChoiceTouchedRef.current) {
      setModel("openfs");
      modelChoiceInitializedRef.current = true;
    }
    if (!hasOpenfs) setModel((current) => current === "openfs" ? "bigru" : current);
    if (FINGERSPELLING_ENABLED && !hasContinuousAsl) setClipTask((current) => {
      if (current === "continuous_asl") setNotice("Continuous ASL became unavailable on the service, so the task was switched back to fingerspelling.");
      return "fingerspelling";
    });
    const ready = FINGERSPELLING_ENABLED ? next.videoInferenceReady : hasContinuousAsl;
    setServiceStatus(ready ? "ready" : "not_ready");
  }, []);

  const logEvent = useCallback((event: EventName, details?: InteractionEvent["details"]) => {
    if (!consent) return;
    setEvents((current) => [...current, { event, at: new Date().toISOString(), ...(details ? { details } : {}) }]);
  }, [consent]);

  useEffect(() => {
    if (cameraRef.current && streamRef.current) {
      cameraRef.current.srcObject = streamRef.current;
      void cameraRef.current.play().catch(() => undefined);
    }
  }, [cameraOn]);

  useEffect(() => {
    void checkService();
    const interval = window.setInterval(() => void checkService(), 30000);
    const onFocus = () => void checkService();
    window.addEventListener("focus", onFocus);
    return () => {
      window.clearInterval(interval);
      window.removeEventListener("focus", onFocus);
    };
  }, [checkService]);

  useEffect(() => {
    setPreviewError(false);
    if (!videoFile) {
      setPreviewUrl("");
      return;
    }
    const nextUrl = URL.createObjectURL(videoFile);
    setPreviewUrl(nextUrl);
    return () => URL.revokeObjectURL(nextUrl);
  }, [videoFile]);

  useEffect(() => () => {
    liveActiveRef.current = false;
    liveRunIdRef.current += 1;
    if (liveMotionRafRef.current !== null) window.cancelAnimationFrame(liveMotionRafRef.current);
    liveQueueRef.current = [];
    if (liveRecorderRef.current?.state === "recording") liveRecorderRef.current.stop();
    recorderRef.current?.stop();
    streamRef.current?.getTracks().forEach((track) => track.stop());
  }, []);

  useEffect(() => {
    if (!liveActive) {
      setLiveElapsedMs(0);
      return;
    }
    const updateElapsed = () => {
      const startedAt = liveStartedAtRef.current;
      setLiveElapsedMs(startedAt ? Date.now() - startedAt : 0);
    };
    updateElapsed();
    const interval = window.setInterval(updateElapsed, 250);
    return () => window.clearInterval(interval);
  }, [liveActive]);

  useEffect(() => {
    if (status !== "processing") return;
    const update = () => {
      const startedAt = processingStartedAtRef.current;
      setProcessingElapsedMs(startedAt ? performance.now() - startedAt : 0);
    };
    update();
    const interval = window.setInterval(update, 500);
    return () => window.clearInterval(interval);
  }, [status]);

  useEffect(() => () => recognitionAbortRef.current?.abort(), []);

  useEffect(() => {
    const closeServiceMenu = (event: Event) => {
      const menu = document.querySelector<HTMLDetailsElement>(".service-menu");
      if (!menu?.open) return;
      if (event instanceof KeyboardEvent) {
        if (event.key !== "Escape") return;
        menu.open = false;
        menu.querySelector("summary")?.focus();
        return;
      }
      if (!menu.contains(event.target as Node)) menu.open = false;
    };
    document.addEventListener("keydown", closeServiceMenu);
    document.addEventListener("pointerdown", closeServiceMenu);
    return () => {
      document.removeEventListener("keydown", closeServiceMenu);
      document.removeEventListener("pointerdown", closeServiceMenu);
    };
  }, []);

  const continuousSegments = prediction && "segments" in prediction ? prediction.segments : null;

  useEffect(() => {
    const video = selectedVideoRef.current;
    if (!video || !continuousSegments) {
      setActiveSegment(null);
      return;
    }
    const onTimeUpdate = () => {
      const time = video.currentTime;
      const current = continuousSegments.find((segment) => time >= segment.start_seconds && time < segment.end_seconds);
      setActiveSegment(current?.index ?? null);
      if (segmentStopAtRef.current !== null && time >= segmentStopAtRef.current) {
        segmentStopAtRef.current = null;
        video.pause();
      }
    };
    const onPause = () => { segmentStopAtRef.current = null; };
    video.addEventListener("timeupdate", onTimeUpdate);
    video.addEventListener("seeked", onTimeUpdate);
    video.addEventListener("pause", onPause);
    return () => {
      video.removeEventListener("timeupdate", onTimeUpdate);
      video.removeEventListener("seeked", onTimeUpdate);
      video.removeEventListener("pause", onPause);
    };
  }, [continuousSegments, previewUrl]);

  const playSegment = (segment: ContinuousSegmentResponse) => {
    const video = selectedVideoRef.current;
    if (!video) return;
    video.currentTime = segment.start_seconds;
    segmentStopAtRef.current = segment.end_seconds;
    setActiveSegment(segment.index);
    void video.play().catch(() => undefined);
  };

  const updateLiveWindow = (sequence: number, update: Partial<LiveWindowView>) => {
    setLiveWindows((current) => current.map((item) =>
      item.sequence === sequence ? { ...item, ...update } : item,
    ));
  };

  const addLiveWindow = (item: LiveWindowView) => {
    setLiveWindows((current) => [...current, item].slice(-MAX_LIVE_TIMELINE));
  };

  const processLiveQueue = async () => {
    if (liveProcessingRef.current) return;
    liveProcessingRef.current = true;
    try {
      while (liveQueueRef.current.length > 0) {
        const job = liveQueueRef.current.shift();
        if (!job || job.runId !== liveRunIdRef.current) continue;
        setLiveQueueCount(liveQueueRef.current.length + 1);
        updateLiveWindow(job.sequence, { state: "processing", message: "Sending segment to the local model…" });
        const startedAt = performance.now();
        try {
          const result = await recognizeVideo(job.file, job.hand, job.model, { llmCorrect: job.llmCorrect });
          const latencyMs = performance.now() - startedAt;
          if (job.runId === liveRunIdRef.current) {
            updateLiveWindow(job.sequence, {
              state: "complete",
              model: result.model_version,
              prediction: result.prediction,
              rawPrediction: result.correction_applied ? result.raw_prediction : undefined,
              latencyMs,
              message: result.prediction.trim() ? undefined : "The model returned an empty draft.",
            });
            const recognized = result.prediction.trim();
            if (recognized) {
              setLiveDraftText((current) => current ? `${current} ${recognized}` : recognized);
            }
            logEvent("live_window_completed", {
              sequence: job.sequence,
              latency_ms: Math.round(latencyMs),
              characters: result.prediction.length,
            });
          }
        } catch (cause) {
          if (job.runId === liveRunIdRef.current) {
            const message = cause instanceof Error ? cause.message : "The live segment could not be recognized.";
            updateLiveWindow(job.sequence, { state: "error", latencyMs: performance.now() - startedAt, message });
            setLiveError(message);
          }
        }
        if (job.runId === liveRunIdRef.current) {
          setLiveQueueCount(liveQueueRef.current.length);
        }
      }
    } finally {
      liveProcessingRef.current = false;
      setLiveQueueCount(liveQueueRef.current.length);
    }
  };

  const enqueueLiveWindow = (
    blob: Blob,
    durationSeconds: number,
    runId: number,
    modelSnapshot: "bigru" | "openfs",
    handSnapshot: "left" | "right" | "auto",
  ) => {
    if (runId !== liveRunIdRef.current) return;
    const sequence = ++liveSequenceRef.current;
    const modelLabel = modelSnapshot === "openfs" ? "OpenFS" : "BiGRU + CTC";
    if (durationSeconds < MIN_LIVE_WINDOW_SECONDS || blob.size < MIN_LIVE_WINDOW_BYTES) {
      addLiveWindow({
        sequence,
        durationSeconds,
        state: "skipped",
        model: modelLabel,
        message: "Window too short or empty; it was not sent to the model.",
      });
      logEvent("live_window_skipped", { sequence, reason: "too_short" });
      return;
    }

    const currentWork = liveQueueRef.current.length + (liveProcessingRef.current ? 1 : 0);
    if (currentWork >= MAX_LIVE_WORK) {
      addLiveWindow({
        sequence,
        durationSeconds,
        state: "skipped",
        model: modelLabel,
        message: "The model is behind. This segment was skipped to keep the queue bounded.",
      });
      logEvent("live_window_skipped", { sequence, reason: "queue_full" });
      return;
    }

    const mimeType = blob.type || "video/webm";
    const extension = mimeType.includes("mp4") ? "mp4" : "webm";
    const file = new File([blob], `live-segment-${sequence}.${extension}`, { type: mimeType });
    addLiveWindow({ sequence, durationSeconds, state: "queued", model: modelLabel });
    liveQueueRef.current.push({ sequence, runId, file, hand: handSnapshot, model: modelSnapshot, llmCorrect: liveLlmCorrectRef.current });
    setLiveQueueCount(liveQueueRef.current.length + (liveProcessingRef.current ? 1 : 0));
    void processLiveQueue();
  };

  const startLiveWindowRecorder = (
    stream: MediaStream,
    runId: number,
    modelSnapshot: "bigru" | "openfs",
    handSnapshot: "left" | "right" | "auto",
  ) => {
    if (!liveActiveRef.current || runId !== liveRunIdRef.current) return;
    if (liveRecorderRef.current && liveRecorderRef.current.state !== "inactive") return;
    if (typeof MediaRecorder === "undefined") {
      throw new Error("This browser cannot record live video. Use a browser with MediaRecorder support.");
    }
    const mimeType = ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm", "video/mp4"]
      .find((candidate) => MediaRecorder.isTypeSupported(candidate));
    if (!mimeType) throw new Error("This browser has no supported video recording format.");

    const chunks: Blob[] = [];
    const recorder = new MediaRecorder(stream, { mimeType });
    liveRecorderRef.current = recorder;
    const startedAt = Date.now();
    liveWindowStartedAtRef.current = startedAt;
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data);
    };
    recorder.onerror = () => {
      setLiveError("The browser stopped recording. Restart the live session.");
      stopLiveSession(false);
    };
    recorder.onstop = () => {
      if (liveRecorderRef.current === recorder) liveRecorderRef.current = null;
      const durationSeconds = (Date.now() - startedAt) / 1000;
      const blob = new Blob(chunks, { type: mimeType });
      const shouldContinue = liveActiveRef.current && runId === liveRunIdRef.current;
      const shouldFinalize = liveFinalizeRunRef.current === runId;
      const shouldSubmit = shouldContinue || shouldFinalize;
      const resumeAfterBoundary = liveMotionPendingRef.current;
      liveMotionPendingRef.current = false;
      liveBoundaryPendingRef.current = false;

      if (shouldSubmit) {
        enqueueLiveWindow(blob, durationSeconds, runId, modelSnapshot, handSnapshot);
      }
      if (shouldContinue && resumeAfterBoundary) {
        try {
          startLiveWindowRecorder(stream, runId, modelSnapshot, handSnapshot);
        } catch (cause) {
          liveActiveRef.current = false;
          setLiveActive(false);
          setLiveError(cause instanceof Error ? cause.message : "Live capture could not continue.");
        }
      }
      if (shouldFinalize) {
        liveFinalizeRunRef.current = null;
        setLiveStopping(false);
      }
    };

    recorder.start(250);
  };

  const stopLiveSession = (submitFinalWindow = true) => {
    const wasActive = liveActiveRef.current;
    const runId = liveRunIdRef.current;
    liveActiveRef.current = false;
    setLiveActive(false);
    const recorder = liveRecorderRef.current;
    const finalizing = Boolean(submitFinalWindow && wasActive && recorder);
    setLiveStopping(finalizing);
    liveMotionPendingRef.current = false;
    if (recorder) {
      liveFinalizeRunRef.current = submitFinalWindow && wasActive ? runId : null;
      if (recorder.state === "recording") recorder.stop();
    } else if (!submitFinalWindow) {
      liveFinalizeRunRef.current = null;
    }
    if (!finalizing) setLiveStopping(false);
    if (wasActive) logEvent("live_stopped");
  };

  const startLiveTranslation = async () => {
    if (liveActiveRef.current || liveStarting) return;
    if (liveProcessingRef.current || liveQueueRef.current.length > 0) {
      setLiveError("Wait for the previous session's accepted segments to finish before starting again.");
      return;
    }
    if (serviceStatus !== "ready" && !(model === "openfs" && openfsAvailable)) {
      setLiveError("Start the local recognition service before using Live mode.");
      return;
    }

    setLiveStarting(true);
    setLiveError("");
    try {
      let stream = streamRef.current;
      if (!stream || stream.getVideoTracks().every((track) => track.readyState !== "live")) {
        if (!navigator.mediaDevices?.getUserMedia) throw new Error("This browser does not provide webcam access.");
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false });
        streamRef.current = stream;
        setCameraOn(true);
      }
      liveRunIdRef.current += 1;
      const runId = liveRunIdRef.current;
      liveSequenceRef.current = 0;
      liveQueueRef.current = [];
      liveFinalizeRunRef.current = null;
      setLiveWindows([]);
      setLiveDraftText("");
      setLiveQueueCount(0);
      setLiveStopping(false);
      setLiveMotionState("waiting");
      liveWindowStartedAtRef.current = null;
      liveLastMotionAtRef.current = null;
      liveMotionHitCountRef.current = 0;
      liveBoundaryPendingRef.current = false;
      liveMotionPendingRef.current = false;
      liveStartedAtRef.current = Date.now();
      liveLlmCorrectRef.current = llmCorrect && health.textCorrectionEnabled;
      liveActiveRef.current = true;
      for (const track of stream.getVideoTracks()) {
        track.addEventListener("ended", () => {
          if (liveActiveRef.current && runId === liveRunIdRef.current) {
            setLiveError("The camera stream ended. Live capture has stopped.");
            stopLiveSession(false);
            streamRef.current = null;
            setCameraOn(false);
          }
        }, { once: true });
      }
      setLiveActive(true);
      logEvent("live_started", { model });
    } catch (cause) {
      liveActiveRef.current = false;
      setLiveActive(false);
      setLiveStopping(false);
      setLiveError(cause instanceof Error ? cause.message : "Could not start live capture.");
      if (streamRef.current?.getVideoTracks().every((track) => track.readyState !== "live")) {
        streamRef.current = null;
        setCameraOn(false);
      }
    } finally {
      setLiveStarting(false);
    }
  };

  useEffect(() => {
    if (!liveActive) {
      if (liveMotionRafRef.current !== null) window.cancelAnimationFrame(liveMotionRafRef.current);
      liveMotionRafRef.current = null;
      liveLastMotionAtRef.current = null;
      liveMotionHitCountRef.current = 0;
      liveBoundaryPendingRef.current = false;
      liveMotionPendingRef.current = false;
      setLiveMotionState("waiting");
      return;
    }

    const runId = liveRunIdRef.current;
    const stream = streamRef.current;
    if (!stream) {
      setLiveError("The webcam stream is unavailable. Restart live capture.");
      stopLiveSession(false);
      return;
    }
    const canvas = document.createElement("canvas");
    canvas.width = 96;
    canvas.height = 54;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    if (!context) {
      setLiveError("Motion detection could not initialize in this browser.");
      stopLiveSession(false);
      return;
    }

    const modelSnapshot = model;
    const handSnapshot = hand;
    let previousGray: Uint8Array | null = null;
    let lastSampleAt = 0;
    let rafId = 0;

    const sampleFrame = (timestamp: number) => {
      if (!liveActiveRef.current || runId !== liveRunIdRef.current) return;
      rafId = window.requestAnimationFrame(sampleFrame);
      liveMotionRafRef.current = rafId;
      if (timestamp - lastSampleAt < LIVE_MOTION_SAMPLE_MS) return;
      lastSampleAt = timestamp;

      const video = cameraRef.current;
      if (!video || video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA || !video.videoWidth || !video.videoHeight) return;

      let pixels: Uint8ClampedArray;
      try {
        context.drawImage(video, 0, 0, canvas.width, canvas.height);
        pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
      } catch {
        return;
      }

      const gray = new Uint8Array(canvas.width * canvas.height);
      for (let pixel = 0, offset = 0; pixel < gray.length; pixel += 1, offset += 4) {
        gray[pixel] = (pixels[offset] * 3 + pixels[offset + 1] * 6 + pixels[offset + 2]) / 10;
      }

      let motionDetected = false;
      if (previousGray) {
        let changedPixels = 0;
        for (let pixel = 0; pixel < gray.length; pixel += 1) {
          if (Math.abs(gray[pixel] - previousGray[pixel]) >= LIVE_PIXEL_DELTA_THRESHOLD) changedPixels += 1;
        }
        motionDetected = changedPixels / gray.length >= LIVE_MOTION_RATIO_THRESHOLD;
      }
      previousGray = gray;

      const now = Date.now();
      if (motionDetected) {
        liveMotionHitCountRef.current += 1;
        liveLastMotionAtRef.current = now;
      } else {
        liveMotionHitCountRef.current = 0;
      }

      const recorder = liveRecorderRef.current;
      const recording = recorder?.state === "recording";
      if (recording) {
        const startedAt = liveWindowStartedAtRef.current ?? now;
        const idleFor = now - (liveLastMotionAtRef.current ?? startedAt);
        if (now - startedAt >= LIVE_MAX_WINDOW_MS) {
          liveBoundaryPendingRef.current = true;
          liveMotionPendingRef.current = liveActiveRef.current;
          setLiveMotionState("pausing");
          recorder.stop();
        } else if (idleFor >= LIVE_IDLE_THRESHOLD_MS) {
          liveBoundaryPendingRef.current = true;
          setLiveMotionState("waiting");
          recorder.stop();
        } else if (motionDetected && liveMotionHitCountRef.current >= 2) {
          setLiveMotionState("signing");
        } else if (!motionDetected && liveLastMotionAtRef.current !== null) {
          setLiveMotionState("pausing");
        }
      } else if (liveBoundaryPendingRef.current) {
        if (motionDetected && liveMotionHitCountRef.current >= 2) {
          liveMotionPendingRef.current = true;
          setLiveMotionState("signing");
        }
      } else if (motionDetected && liveMotionHitCountRef.current >= 2) {
        setLiveMotionState("signing");
        try {
          startLiveWindowRecorder(stream, runId, modelSnapshot, handSnapshot);
        } catch (cause) {
          setLiveError(cause instanceof Error ? cause.message : "Live recording could not start.");
          stopLiveSession(false);
        }
      } else {
        setLiveMotionState("waiting");
      }
    };

    rafId = window.requestAnimationFrame(sampleFrame);
    liveMotionRafRef.current = rafId;
    return () => {
      window.cancelAnimationFrame(rafId);
      if (liveMotionRafRef.current === rafId) liveMotionRafRef.current = null;
      previousGray = null;
    };
  }, [liveActive]);

  const stopCamera = () => {
    if (liveActiveRef.current) stopLiveSession(false);
    if (recorderRef.current?.state === "recording") recorderRef.current.stop();
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    setCameraOn(false);
  };

  const chooseCaptureMode = (mode: CaptureMode) => {
    if (mode === captureMode || videoFile || status === "recording" || status === "processing") return;
    if (streamRef.current) stopCamera();
    setCaptureMode(mode);
    setPrediction(null);
    setDraftText("");
    setBrowserElapsedMs(null);
    setError("");
    setCameraError("");
    setStatus("ready");
  };

  const chooseClipTask = (next: ClipTask) => {
    if (next === clipTask || status === "processing" || status === "recording") return;
    setClipTask(next);
    setPrediction(null);
    setDraftText("");
    setBrowserElapsedMs(null);
    setError("");
    setNotice("");
    setStatus("ready");
  };

  const startCamera = async () => {
    setCameraError("");
    try {
      if (!navigator.mediaDevices?.getUserMedia) throw new Error("This browser does not provide webcam access.");
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false });
      streamRef.current = stream;
      setCameraOn(true);
    } catch (cause) {
      setCameraError(cause instanceof Error ? cause.message : "Camera access was denied.");
    }
  };

  const startRecording = () => {
    const stream = streamRef.current;
    if (!stream) {
      setCameraError("Start the camera before recording.");
      return;
    }
    if (typeof MediaRecorder === "undefined") {
      setCameraError("This browser cannot record video. Upload an MP4 or WebM clip instead.");
      return;
    }
    const mimeType = ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm", "video/mp4"]
      .find((candidate) => MediaRecorder.isTypeSupported(candidate));
    if (!mimeType) {
      setCameraError("No supported MP4 or WebM recording format was found. Upload a clip instead.");
      return;
    }
    try {
      chunksRef.current = [];
      const recorder = new MediaRecorder(stream, { mimeType });
      recorderRef.current = recorder;
      recorder.ondataavailable = (event) => { if (event.data.size > 0) chunksRef.current.push(event.data); };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: mimeType });
        const extension = mimeType.includes("webm") ? "webm" : "mp4";
        if (!blob.size) {
          setCameraError("The browser recorded an empty clip. Try again or upload a video.");
          setStatus("ready");
          return;
        }
        setVideoFile(new File([blob], `fingerspelling-${Date.now()}.${extension}`, { type: mimeType }));
        setPrediction(null);
        setBrowserElapsedMs(null);
        setDraftText("");
        setStatus("ready");
      };
      recorder.start(250);
      setStatus("recording");
    } catch (cause) {
      setCameraError(cause instanceof Error ? cause.message : "The browser could not start recording.");
    }
  };

  const stopRecording = () => {
    if (recorderRef.current?.state === "recording") recorderRef.current.stop();
  };

  const selectFile = (file?: File) => {
    if (!file) return;
    const supported = /\.(mp4|webm)$/i.test(file.name);
    if (!supported) {
      setError("Choose an MP4 or WebM video. Other formats are not accepted by the recognition service.");
      return;
    }
    setError("");
    setCameraError("");
    setCaptureMode("upload");
    setPrediction(null);
    setBrowserElapsedMs(null);
    setDraftText("");
    setVideoFile(file);
    setStatus("ready");
    if (streamRef.current) stopCamera();
  };

  const removeClip = () => {
    setVideoFile(null);
    setPrediction(null);
    setDraftText("");
    setBrowserElapsedMs(null);
    setError("");
    setStatus("ready");
  };

  const runRecognition = async () => {
    if (!videoFile || status === "processing") return;
    const hadPrediction = Boolean(prediction);
    const controller = new AbortController();
    recognitionAbortRef.current = controller;
    processingStartedAtRef.current = performance.now();
    setProcessingElapsedMs(0);
    setStatus("processing");
    setError("");
    setNotice("");
    setCopyMessage("");
    setBrowserElapsedMs(null);
    editStartedRef.current = false;
    logEvent(hadPrediction ? "retry" : "recognition_started", { source: "video", task: clipTask });
    try {
      const browserStarted = performance.now();
      const result = clipTask === "continuous_asl"
        ? await translateContinuousVideo(videoFile, { signal: controller.signal })
        : await recognizeVideo(videoFile, hand, model, {
          llmCorrect: llmCorrect && health.textCorrectionEnabled,
          signal: controller.signal,
        });
      setBrowserElapsedMs(performance.now() - browserStarted);
      setPrediction(result);
      setDraftText(result.prediction);
      setStatus("prediction");
      logEvent("recognition_completed", { elapsed_ms: Math.round(result.processing_time_ms) });
      logEvent("prediction_received", { characters: result.prediction.length });
    } catch (cause) {
      if (cause instanceof RequestCancelledError) {
        setStatus(hadPrediction ? "prediction" : "ready");
        setNotice("Stopped waiting for this result. The service may still finish the job in the background; its result will be ignored.");
        logEvent("recognition_completed", { outcome: "cancelled" });
        return;
      }
      const message = cause instanceof Error ? cause.message : "Recognition failed. Check the video and try again.";
      setError(message);
      setStatus("error");
      logEvent("recognition_completed", { outcome: "error" });
      void checkService();
    } finally {
      if (recognitionAbortRef.current === controller) recognitionAbortRef.current = null;
      processingStartedAtRef.current = null;
    }
  };

  const cancelRecognition = () => recognitionAbortRef.current?.abort();

  const confirmDraft = () => {
    const text = draftText.trim();
    if (!text) return;
    setHistory((current) => [...current, confirmedText]);
    setConfirmedText((current) => current ? `${current}\n${text}` : text);
    setDraftText("");
    setPrediction(null);
    setBrowserElapsedMs(null);
    setCopyMessage("");
    setStatus("ready");
    editStartedRef.current = false;
    logEvent("confirm", { characters: text.length });
    logEvent("task_completed");
  };

  const confirmLiveDraft = () => {
    const text = liveDraftText.trim();
    if (!text || liveActive || liveStarting || liveQueueCount > 0) return;
    setHistory((current) => [...current, confirmedText]);
    setConfirmedText((current) => current ? `${current}\n${text}` : text);
    setLiveDraftText("");
    logEvent("confirm", { source: "live", characters: text.length });
    logEvent("task_completed", { source: "live" });
  };

  const undo = () => {
    if (!history.length) return;
    setConfirmedText(history[history.length - 1]);
    setHistory((current) => current.slice(0, -1));
    logEvent("undo");
  };

  const clearAll = () => {
    stopLiveSession(false);
    liveRunIdRef.current += 1;
    liveQueueRef.current = [];
    liveFinalizeRunRef.current = null;
    setLiveQueueCount(0);
    setLiveWindows([]);
    setLiveDraftText("");
    setLiveError("");
    stopCamera();
    setHistory((current) => [...current, confirmedText]);
    setConfirmedText("");
    setDraftText("");
    setPrediction(null);
    setBrowserElapsedMs(null);
    setVideoFile(null);
    setError("");
    setCameraError("");
    setStatus("ready");
    editStartedRef.current = false;
    logEvent("clear");
  };

  const copyText = async () => {
    if (!confirmedText) return;
    try {
      await navigator.clipboard.writeText(confirmedText);
      setCopyMessage("Copied");
      return;
    } catch {
      // Fall back to a selection-based copy below.
    }
    const target = document.getElementById(activeMode === "clip" ? "confirmed-text" : "live-confirmed-text") as HTMLTextAreaElement | null;
    if (target) {
      target.focus();
      target.select();
      let copied = false;
      try {
        copied = document.execCommand("copy");
      } catch {
        copied = false;
      }
      setCopyMessage(copied ? "Copied" : "Text selected — press Ctrl+C (⌘C on Mac) to copy.");
      return;
    }
    setCopyMessage("Copy is unavailable in this browser context.");
  };

  const exportEvents = () => {
    const payload = new Blob([JSON.stringify(events, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(payload);
    const link = document.createElement("a");
    link.href = url;
    link.download = "fsboard-interaction-events.json";
    link.click();
    URL.revokeObjectURL(url);
  };

  const editDraft = (value: string) => {
    if (!editStartedRef.current) {
      logEvent("edit_started");
      editStartedRef.current = true;
    }
    setDraftText(value);
    logEvent("text_modified", { characters: value.length });
  };

  const editConfirmed = (value: string) => {
    setConfirmedText(value);
    setCopyMessage("");
    logEvent("text_modified", { characters: value.length });
  };

  const removeConfirmedPhrase = (phraseIndex: number) => {
    const phrases = confirmedText.split(/\n+/).filter((phrase) => phrase.trim());
    if (phraseIndex < 0 || phraseIndex >= phrases.length) return;
    phrases.splice(phraseIndex, 1);
    setHistory((current) => [...current, confirmedText]);
    const nextText = phrases.join("\n");
    setConfirmedText(nextText);
    logEvent("text_modified", { characters: nextText.length });
  };

  const downloadName = videoFile?.name ?? "No video selected";
  const confirmedPhrases = confirmedText.split(/\n+/).filter((phrase) => phrase.trim());
  const currentStep = prediction || confirmedText ? 2 : videoFile ? 1 : 0;
  const clipWorkflowSteps = [
    { title: "Add a clip", complete: Boolean(videoFile || prediction || confirmedText) },
    { title: clipTask === "continuous_asl" ? "Translate" : "Recognize", complete: Boolean(prediction || confirmedText) },
    { title: "Review", complete: Boolean(confirmedText) },
  ].map((step, index) => ({ ...step, current: index === currentStep }));
  const liveHasResults = liveWindows.some((item) => item.state === "complete");
  const liveCurrentStep = confirmedText ? 2 : liveHasResults || liveQueueCount > 0 ? 1 : 0;
  const liveWorkflowSteps = [
    { title: "Start live", complete: liveActive || liveHasResults || Boolean(liveDraftText) },
    { title: "Read segments", complete: liveHasResults || Boolean(liveDraftText) },
    { title: "Review", complete: Boolean(confirmedText) },
  ].map((step, index) => ({ ...step, current: index === liveCurrentStep }));
  const workflowSteps = activeMode === "clip" ? clipWorkflowSteps : liveWorkflowSteps;
  const modeSwitchLocked = liveStarting || liveActive || liveStopping || status === "recording" || status === "processing";
  const liveStatusText = liveStarting
    ? "Opening camera"
    : liveActive
      ? "Live capture running"
      : liveStopping
        ? "Finalizing current segment"
      : liveQueueCount > 0
        ? "Processing live segments"
        : liveError
          ? "Live mode needs attention"
          : "Live mode ready";
  const headingStatus = activeMode === "clip"
    ? (status === "processing" && clipTask === "continuous_asl" ? "Segmenting and translating the clip" : statusCopy[status])
    : FINGERSPELLING_ENABLED ? liveStatusText : "Not available yet";
  const headingStatusClass = activeMode === "clip"
    ? `status-${status}`
    : liveActive || liveStarting
      ? "status-recording"
      : liveStopping || liveQueueCount > 0
        ? "status-processing"
        : liveError
          ? "status-error"
          : "status-ready";
  const liveClock = formatClock(liveElapsedMs);
  const sampledSegments = continuousSegments?.filter((segment) => segment.sampled_frame_count < segment.frame_count).length ?? 0;
  const headingSubline = activeMode === "live"
    ? FINGERSPELLING_ENABLED
      ? "Sign continuously. Short pauses create draft segments; review the text before you keep it."
      : "Webcam translation with DGS + Uni-Sign is planned. Use Clip to translate a recording today."
    : status === "processing"
      ? `Translating ${downloadName}. Results arrive together when every segment is done.`
      : prediction && continuousSegments
        ? `${continuousSegments.length} ${continuousSegments.length === 1 ? "segment" : "segments"} in a ${prediction.input_duration_seconds.toFixed(1)} s clip · ${sampledSegments
          ? `${sampledSegments} shortened to ${continuousSegments.find((segment) => segment.sampled_frame_count < segment.frame_count)?.sampled_frame_count ?? 256} frames for Uni-Sign`
          : "every segment translated at full length"}`
        : prediction
          ? "Draft ready. Edit it, then confirm the text you want to keep."
          : status === "error"
            ? "The last attempt failed. The clip is kept, so you can retry."
            : videoFile
              ? `${downloadName} is ready to translate.`
              : confirmedText
                ? "Draft confirmed. Add another clip, or copy the final text."
                : clipTask === "continuous_asl"
                  ? "Upload one ASL sentence or a complete video. DGS proposes sentence segments and Uni-Sign builds an editable English transcript."
                  : "Upload or record a fingerspelling clip, review the model draft, then confirm the text you want to keep.";
  const liveMotionLabel = liveMotionState === "signing"
    ? "Movement detected"
    : liveMotionState === "pausing"
      ? "Waiting for pause"
      : "Waiting for movement";

  return (
    <main className="app-frame">
      <div className="app-shell" id="top">
        <header className="topbar">
          <a className="brand" href="#top" aria-label="FSboard home">
            <BrandMark />
            <span>FSboard</span>
          </a>
          <span className="topbar-scope">
            {!FINGERSPELLING_ENABLED || (activeMode === "clip" && clipTask === "continuous_asl")
              ? "ASL → English · DGS + Uni-Sign"
              : `Fingerspelling · ${model === "openfs" ? "OpenFS" : "BiGRU + CTC"}`}
          </span>
          <div className="topbar-right">
            <details className="service-menu">
              <summary className={`service-pill service-${serviceStatus}`} aria-label={`Recognition service: ${serviceStatusCopy[serviceStatus]}. Show model availability`}>
                <i aria-hidden="true" /><span aria-live="polite">{serviceStatusCopy[serviceStatus]}</span>
              </summary>
              <div className="service-panel">
                <div className="service-panel-heading">
                  <strong>Recognition service</strong>
                  <span className="service-endpoint">{API_BASE_URL}</span>
                </div>
                {!health.reachable ? (
                  <p className="service-panel-message">The service did not respond. Start FastAPI, then check again.</p>
                ) : health.unexpectedService ? (
                  <p className="service-panel-message">This address answered, but not with the FSboard API. Check <code>VITE_API_BASE_URL</code>.</p>
                ) : (
                  <ul className="capability-list">
                    <CapabilityRow
                      label="Continuous ASL (DGS + Uni-Sign)"
                      state={continuousAslAvailable ? "ready" : "missing"}
                      detail={continuousAslAvailable
                        ? `Clip only · ${continuousLoadCopy(health)}${health.continuousPoseDevice ? ` · pose on ${health.continuousPoseDevice.toUpperCase()}` : ""}`
                        : health.continuousBlockers[0] ?? "Not configured on the service"}
                    />
                    {FINGERSPELLING_ENABLED && (
                      <>
                        <CapabilityRow
                          label="BiGRU + CTC fingerspelling"
                          state={health.availableModels.includes("bigru") && health.videoInferenceReady ? "ready" : "missing"}
                          detail={health.blockers[0] ?? "Video clips · 126D MediaPipe features"}
                        />
                        <CapabilityRow
                          label="OpenFS fingerspelling"
                          state={openfsAvailable ? "ready" : "missing"}
                          detail={openfsAvailable ? "Video clips · experimental" : health.openfsBlocker ?? "Not loaded by the service"}
                        />
                        <CapabilityRow
                          label="Text suggestion (OpenRouter)"
                          state={health.textCorrectionEnabled ? "ready" : "missing"}
                          detail={health.textCorrectionEnabled ? `Fingerspelling only · ${health.textCorrectionModel ?? "model not reported"}` : "No API key configured"}
                        />
                      </>
                    )}
                  </ul>
                )}
                <div className="service-panel-actions">
                  <button className="text-button" type="button" onClick={() => void checkService()} disabled={serviceStatus === "checking"}>Check again</button>
                  <a className="quiet-link" href={`${API_BASE_URL}/health`} target="_blank" rel="noreferrer">Raw /health</a>
                </div>
              </div>
            </details>          </div>
        </header>

        <section className="page-heading" aria-labelledby="page-title">
          <div>
            <h1 id="page-title">ASL video translation</h1>
            <p>{headingSubline}</p>
          </div>
          <div className="page-heading-side">
            {(activeMode === "clip" || FINGERSPELLING_ENABLED) && (
              <ol className="step-track" aria-label="Video translation steps">
                {workflowSteps.map((step) => (
                  <li key={step.title} className={`${step.current ? "is-current" : ""} ${step.complete ? "is-complete" : ""}`} aria-current={step.current ? "step" : undefined}>
                    {step.title}
                  </li>
                ))}
              </ol>
            )}
            <span className={`page-state ${headingStatusClass}`} aria-live="polite">{headingStatus}</span>
          </div>
        </section>

        {activeMode === "clip" ? (
        <section className={`workbench ${prediction && status !== "processing" ? "has-result" : ""}`} id="clip-mode-panel" aria-labelledby="page-title" aria-label="ASL video translation workspace">
          <div className="capture-column">
            <div className="section-heading">
              <h2>Your clip</h2>
              {status === "recording" && <span className="recording-label"><i />Recording</span>}
            </div>

            {!FINGERSPELLING_ENABLED && !continuousAslAvailable && (
              <div className="task-banner is-unavailable">
                <small>{serviceStatus === "checking"
                  ? "Checking whether the service has the continuous ASL pipeline…"
                  : `Continuous ASL is not available on the service${health.continuousBlockers[0] ? `: ${health.continuousBlockers[0]}` : ". Open the status menu for details."}`}</small>
              </div>
            )}
            {FINGERSPELLING_ENABLED && (
            <fieldset className="task-picker" disabled={status === "processing" || status === "recording"}>
              <legend>What is in the clip?</legend>
              <label className={`task-option ${clipTask === "fingerspelling" ? "is-selected" : ""}`}>
                <input type="radio" name="clip-task" value="fingerspelling" checked={clipTask === "fingerspelling"} onChange={() => chooseClipTask("fingerspelling")} />
                <span><strong>Fingerspelling</strong><small>Letters spelled with one hand · FSBoard models</small></span>
              </label>
              <label className={`task-option ${clipTask === "continuous_asl" ? "is-selected" : ""} ${continuousAslAvailable ? "" : "is-unavailable"}`}>
                <input type="radio" name="clip-task" value="continuous_asl" checked={clipTask === "continuous_asl"} disabled={!continuousAslAvailable} onChange={() => chooseClipTask("continuous_asl")} aria-describedby="continuous-task-detail" />
                <span>
                  <strong>Continuous ASL → English <em>experimental</em></strong>
                  <small id="continuous-task-detail">{continuousAslAvailable ? "Signed sentences · split into segments, then translated" : "Not configured on the service"}</small>
                </span>
              </label>
            </fieldset>
            )}

            <div className="capture-mode-switch" role="group" aria-label="Choose a video input method" data-mode={captureMode === "upload" ? "upload" : "camera"}>
              <button className={captureMode === "camera" ? "is-selected" : ""} type="button" aria-pressed={captureMode === "camera"} onClick={() => chooseCaptureMode("camera")} disabled={status === "recording" || status === "processing" || Boolean(videoFile && captureMode !== "camera")}>Record with camera</button>
              <button className={captureMode === "upload" ? "is-selected" : ""} type="button" aria-pressed={captureMode === "upload"} onClick={() => chooseCaptureMode("upload")} disabled={status === "recording" || status === "processing" || Boolean(videoFile && captureMode !== "upload")}>Upload a clip</button>
            </div>
            {videoFile && <p className="capture-mode-note">Remove the current clip to switch input methods.</p>}

            <div className={`preview-frame ${cameraOn && !videoFile ? "preview-camera" : ""}`}>
              {videoFile && previewUrl ? (
                <>
                  <video key={previewUrl} ref={selectedVideoRef} className="selected-video" src={previewUrl} controls playsInline aria-label={`Selected clip: ${downloadName}`} onError={() => setPreviewError(true)} onLoadedData={() => setPreviewError(false)} />
                  {previewError && <p className="preview-error" role="status">This browser cannot play the clip's codec. Recognition still runs on the service; segment buttons will only move the playhead.</p>}
                </>
              ) : cameraOn ? (
                <video ref={attachCameraVideo} className="camera-video" autoPlay muted playsInline aria-label="Camera preview" />
              ) : (
                <div className="empty-preview">
                  <div className="landmark-disc"><LandmarkMark /></div>
                  <div>
                    <p>{clipTask === "continuous_asl" ? "Keep your upper body and both hands in frame" : "Keep one signing hand visible"}</p>
                    <span>{clipTask === "continuous_asl" ? "Face the camera in clear light; pose is read from the whole upper body." : "Frame the hand from wrist to fingertips in clear light."}</span>
                  </div>
                </div>
              )}
              {status === "processing" && <div className="processing-shade"><span className="spinner" aria-hidden="true" /><span>{clipTask === "continuous_asl" ? "Segmenting and translating…" : "Reading the movement"} · {formatClock(processingElapsedMs)}</span></div>}
              {status === "recording" && <span className="recording-indicator"><i />Recording</span>}
            </div>

            {continuousSegments && videoFile && prediction && (
              <SegmentTimeline
                segments={continuousSegments}
                duration={prediction.input_duration_seconds}
                activeIndex={activeSegment}
                onSeek={playSegment}
              />
            )}

            <div className="file-row">
              <span className="file-name" title={downloadName}>{downloadName}</span>
              {videoFile && <button className="text-button" type="button" onClick={removeClip} disabled={status === "processing"}>Remove clip</button>}
            </div>

            <div className="capture-actions">
              {captureMode === "camera" ? (
                !cameraOn ? (
                  <button className="button button-primary" type="button" onClick={() => void startCamera()}>Open camera</button>
                ) : status === "recording" ? (
                  <button className="button button-primary" type="button" onClick={stopRecording}>Stop recording</button>
                ) : (
                  <>
                    <button className="button button-primary" type="button" onClick={startRecording}>Start recording</button>
                    <button className="button button-secondary" type="button" onClick={stopCamera}>Close camera</button>
                  </>
                )
              ) : (
                <label className={`button ${videoFile ? "button-secondary" : "button-primary"} upload-button ${status === "processing" ? "is-disabled" : ""}`}>
                  {videoFile ? "Choose another clip" : "Choose video file"}
                  <input type="file" disabled={status === "processing"} accept="video/mp4,video/webm,.mp4,.webm" onChange={(event) => { selectFile(event.currentTarget.files?.[0]); event.currentTarget.value = ""; }} aria-label="Upload MP4 or WebM video" />
                </label>
              )}
              {captureMode === "camera" && <span className="capture-hint">Camera opens only when you choose.</span>}
            </div>
            {cameraError && <p className="inline-error" role="alert">{cameraError}</p>}

            {clipTask === "fingerspelling" && (
            <div className="clip-settings">
              {clipTask === "fingerspelling" ? (
                <>
                  <div className="hand-setting model-setting">
                    <label htmlFor="recognition-model">Recognition model</label>
                    <select id="recognition-model" disabled={status === "processing" || status === "recording"} value={model} onChange={(event) => { modelChoiceTouchedRef.current = true; setModel(event.currentTarget.value as typeof model); }}>
                      <option value="bigru">BiGRU + CTC · baseline</option>
                      {openfsAvailable && <option value="openfs">OpenFS · experimental</option>}
                    </select>
                  </div>
                  <div className="hand-setting">
                    <label htmlFor="hand-side">Signing hand</label>
                    <select id="hand-side" disabled={status === "processing" || status === "recording"} value={hand} onChange={(event) => setHand(event.currentTarget.value as typeof hand)}>
                      <option value="auto">Choose automatically</option>
                      <option value="left">Left hand</option>
                      <option value="right">Right hand</option>
                    </select>
                  </div>
                </>
              ) : null}
              <span className="format-note">MP4 or WebM · up to 100 MB · 120 seconds</span>
            </div>
            )}
            {clipTask === "fingerspelling" && health.textCorrectionEnabled && (
              <label className="toggle-row">
                <input type="checkbox" checked={llmCorrect} onChange={(event) => setLlmCorrect(event.currentTarget.checked)} disabled={status === "processing" || status === "recording"} />
                <span><strong>Suggest spelling fixes with OpenRouter</strong><small>Sends only the recognized text, never video. The raw model output stays visible.</small></span>
              </label>
            )}
            {clipTask === "fingerspelling" && model === "openfs" && <p className="model-note">OpenFS is experimental. Landmark extraction can take longer than the clip.</p>}
          </div>

          <section className="review-column" aria-label="Prediction and final text">
            <div className="review-heading">
              <div>
                <h2>Review</h2>
                <p>Play each segment against its translation, edit the draft, then confirm.</p>
              </div>
              {prediction && <span className="review-status">Needs review</span>}
            </div>

            <div className="editor-block">
              <section className="draft-panel" aria-labelledby="draft-heading">
                <div className="panel-heading">
                  <h3 id="draft-heading">Draft</h3>
                  {prediction && <span className="model-chip">{prediction.model_version}</span>}
                </div>
                {status !== "processing" && prediction ? (
                  <>
                    {"segments" in prediction ? (
                      <details className="raw-output">
                        <summary>Raw Uni-Sign output</summary>
                        <p className="original-prediction"><q>{prediction.raw_prediction || "(no text decoded)"}</q></p>
                      </details>
                    ) : (
                      <p className="original-prediction">Raw recognizer output: <q>{(prediction.raw_prediction ?? prediction.prediction) || "(no text decoded)"}</q></p>
                    )}
                    {prediction.correction_applied && <p className="original-prediction">OpenRouter suggestion ({prediction.correction_model}): <q>{prediction.prediction}</q></p>}
                    <label className="sr-only" htmlFor="draft-text">Edit predicted text</label>
                    <textarea
                      id="draft-text"
                      value={draftText}
                      onChange={(event) => editDraft(event.currentTarget.value)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
                          event.preventDefault();
                          confirmDraft();
                        }
                      }}
                      placeholder="Edit the prediction before confirming"
                      aria-describedby="draft-shortcut"
                    />
                    <p className="sr-only" id="draft-shortcut">Press Control and Enter to confirm the draft.</p>
                    <div className="prediction-meta">
                      <span>{("segments" in prediction)
                        ? `${prediction.segment_count} sentence segments · ${prediction.input_frames} frames · ${prediction.input_duration_seconds.toFixed(1)} s`
                        : `${prediction.input_frames} frames · ${prediction.input_duration_seconds.toFixed(1)} s · ${prediction.landmark_frames} hand frames · ${(prediction.hand_detection_rate * 100).toFixed(0)}% detection`}</span>
                      <span>{prediction.processing_time_ms.toFixed(0)} ms backend · {browserElapsedMs?.toFixed(0) ?? "—"} ms browser · {prediction.device}</span>
                    </div>
                    {"segments" in prediction && (
                      <details className="continuous-segment-details" open>
                        <summary>Segment translations ({prediction.segments.length})</summary>
                        {prediction.segments.length === 0 ? (
                          <p className="segment-empty">The segmenter returned no segments for this clip.</p>
                        ) : (
                          <ol className="continuous-segment-list">
                            {prediction.segments.map((segment, position) => (
                              <li key={segment.index} className={activeSegment === segment.index ? "is-active" : ""} style={{ "--i": position } as CSSProperties}>
                                <div className="segment-row-heading">
                                  <span className="segment-number">{position + 1}</span>
                                  <span>{segment.start_seconds.toFixed(1)}–{segment.end_seconds.toFixed(1)} s</span>
                                  <button className="text-button segment-play" type="button" onClick={() => playSegment(segment)} disabled={!previewUrl} aria-label={`Play segment ${position + 1} in the clip`}>Play</button>
                                </div>
                                <strong>{segment.translation || "(no text decoded)"}</strong>
                                <small>{segment.frame_count} frames · Uni-Sign used {segment.sampled_frame_count}{segment.sampled_frame_count < segment.frame_count ? " (sampled)" : ""}</small>
                              </li>
                            ))}
                          </ol>
                        )}
                      </details>
                    )}
                    <details className="timing-details">
                      <summary>Processing timings</summary>
                      <dl>{Object.entries(prediction.stage_timings_ms).map(([stage, milliseconds]) => <div key={stage}><dt>{stage.replaceAll("_", " ")}</dt><dd>{milliseconds.toFixed(1)} ms</dd></div>)}</dl>
                    </details>
                  </>
                ) : status === "processing" ? (
                  <div className="processing-panel" role="status" aria-live="polite">
                    <div className="processing-panel-heading">
                      <span className="spinner spinner-dark" aria-hidden="true" />
                      <strong>{clipTask === "continuous_asl" ? "Segmenting and translating" : "Recognizing fingerspelling"}</strong>
                      <span className="processing-clock">{formatClock(processingElapsedMs)}</span>
                    </div>
                    <div className="progress-indeterminate" aria-hidden="true"><span /></div>
                    <ol className="processing-stages">
                      {(clipTask === "continuous_asl"
                        ? ["Upload the clip", "DGS: pose and segment boundaries", "Uni-Sign: RTMPose pose", "Uni-Sign: per-segment translation"]
                        : ["Upload the clip", "Hand landmarks", "Recognizer and decoding", ...(llmCorrect && health.textCorrectionEnabled ? ["OpenRouter text suggestion"] : [])]
                      ).map((stage) => <li key={stage}>{stage}</li>)}
                    </ol>
                    <p>The service runs these steps in a single request and reports timings only when it finishes, so live stage progress is not available.</p>
                  </div>
                ) : (
                  <>
                    <div className="draft-empty">
                      <span className="empty-mark" aria-hidden="true" />
                      <div>
                        <strong>No draft yet</strong>
                        <p>{videoFile
                          ? `Press “${clipTask === "continuous_asl" ? "Translate clip" : "Recognize video"}” to create an editable draft.`
                          : "Add a clip first. You can edit the result before keeping it."}</p>
                      </div>
                    </div>
                    {clipTask === "continuous_asl" && (
                      <>
                        <dl className="pipeline-facts" aria-label="What happens to the clip">
                          <div><dt>Segments</dt><dd>DGS finds likely sentence boundaries across the whole clip</dd></div>
                          <div><dt>Translation</dt><dd>Uni-Sign translates each segment to English on its own</dd></div>
                          <div><dt>Accepted</dt><dd>MP4 or WebM · up to 100 MB · 120 s</dd></div>
                        </dl>
                        <p className="model-note">Processing takes longer than the clip itself, about 1.5–3× its length with the models loaded. All segments arrive together; boundaries are model estimates, not ground truth.</p>
                      </>
                    )}
                  </>
                )}
                {error && <p className="inline-error" role="alert">{error}</p>}
                {notice && <p className="inline-notice" role="status">{notice}</p>}
                <div className="draft-actions">
                  {status === "processing" ? (
                    <button className="button button-secondary" type="button" onClick={cancelRecognition}>Stop waiting</button>
                  ) : (
                    <button className="button button-primary" type="button" onClick={() => void runRecognition()} disabled={!videoFile || status === "recording" || serviceStatus === "offline" || (clipTask === "continuous_asl" && !continuousAslAvailable)}>
                      {prediction || status === "error"
                        ? "Retry recognition"
                        : clipTask === "continuous_asl" ? "Translate clip" : "Recognize video"}
                    </button>
                  )}
                  <button className="button button-secondary" type="button" onClick={confirmDraft} disabled={!draftText.trim() || !prediction || status === "processing"} aria-keyshortcuts="Control+Enter">Confirm text</button>
                </div>
                {!videoFile && status !== "processing" && <p className="action-hint">Add a clip to enable recognition.</p>}
                {videoFile && serviceStatus === "offline" && status !== "processing" && <p className="action-hint">The recognition service is offline. Start FastAPI, then use the status button to check again.</p>}
                {prediction && <p className="coordinate-warning">{"segments" in prediction
                  ? prediction.note
                  : "Feature compatibility with FSboard training data is not verified."}</p>}
              </section>

              <section className="confirmed-panel" aria-labelledby="final-heading">
                <div className="panel-heading">
                  <div><h3 id="final-heading">Final text</h3><p>Text you have confirmed</p></div>
                  <div className="final-heading-actions">
                    <span className="confirmed-count">{confirmedText.length} characters</span>
                    <button className="audience-display-trigger" type="button" onClick={() => setAudienceDisplayOpen(true)} disabled={!confirmedText.trim()}>
                      Show to audience
                    </button>
                  </div>
                </div>
                {confirmedPhrases.length > 0 && (
                  <div className="phrase-chips" aria-label="Confirmed phrases">
                    {confirmedPhrases.map((phrase, index) => (
                      <button className="phrase-chip" key={`${index}-${phrase}`} type="button" onClick={() => removeConfirmedPhrase(index)} aria-label={`Remove phrase: ${phrase}`} title="Remove this phrase">
                        <span>{phrase}</span><i aria-hidden="true">×</i>
                      </button>
                    ))}
                  </div>
                )}
                <label className="sr-only" htmlFor="confirmed-text">Edit final text</label>
                <textarea id="confirmed-text" value={confirmedText} onChange={(event) => editConfirmed(event.currentTarget.value)} placeholder="Confirmed phrases appear here. You can still edit this text." />
                <div className="confirmed-actions">
                  <button className="text-button" type="button" onClick={() => void copyText()} disabled={!confirmedText}>Copy text</button>
                  <span aria-live="polite">{copyMessage}</span>
                  <button className="text-button" type="button" onClick={undo} disabled={!history.length} title="Undo the last confirmed phrase or clear action">Undo</button>
                  <button className="text-button text-danger" type="button" onClick={clearAll} disabled={(!confirmedText && !draftText && !videoFile && !liveDraftText && !liveWindows.length) || liveActive || liveStarting || status === "processing" || status === "recording"}>Clear</button>
                </div>
              </section>
            </div>
          </section>
        </section>
        ) : !FINGERSPELLING_ENABLED ? (
          <section className="live-planned" id="live-mode-panel" role="tabpanel" aria-labelledby="live-mode-tab">
            <div className="live-planned-intro">
              <span className="live-planned-badge">Not available yet</span>
              <h2>Live continuous ASL translation</h2>
              <p>Live mode will use the same DGS + Uni-Sign models as Clip mode. It is not connected yet, so nothing here uses your camera.</p>
            </div>
            <div className="live-planned-grid">
              <section aria-labelledby="live-today-heading">
                <h3 id="live-today-heading">Available today</h3>
                <ol className="pipeline-steps">
                  <li><strong>Record or upload a clip</strong><span>Clip mode can record from the webcam, then send the whole clip</span></li>
                  <li><strong>DGS segmenter</strong><span>Finds likely sentence boundaries across the complete clip</span></li>
                  <li><strong>Uni-Sign translator</strong><span>Translates each segment; you review and confirm the draft</span></li>
                </ol>
              </section>
              <section aria-labelledby="live-planned-heading">
                <h3 id="live-planned-heading">Planned for Live</h3>
                <ol className="pipeline-steps">
                  <li><strong>Stream webcam frames</strong><span>Pose is extracted while you sign</span></li>
                  <li><strong>DGS closes a segment</strong><span>A boundary is emitted when a sentence appears to end</span></li>
                  <li><strong>Uni-Sign translates it</strong><span>Each closed segment is added to the draft for review</span></li>
                </ol>
                <p className="live-planned-note">Open question before this works: the current DGS setup estimates the number of sentences from the full clip length, which a live stream does not have yet.</p>
              </section>
            </div>
            <button className="button button-primary" type="button" onClick={() => setActiveMode("clip")}>Translate a clip instead</button>
          </section>
        ) : (
          <section className="workbench live-workbench" id="live-mode-panel" role="tabpanel" aria-labelledby="live-mode-tab" aria-label="Automatic live recognition workspace">
            <section className="capture-column live-capture-column" aria-labelledby="live-camera-heading">
              <div className="section-heading">
                <h2 id="live-camera-heading">Live camera</h2>
                {liveActive && <span className="recording-label"><i />Live</span>}
              </div>

              <div className={`preview-frame ${cameraOn ? "preview-camera" : ""}`}>
                {cameraOn ? (
                  <video ref={attachCameraVideo} className="camera-video" autoPlay muted playsInline aria-label="Live camera preview" />
                ) : (
                  <div className="empty-preview">
                    <div className="landmark-disc"><LandmarkMark /></div>
                    <div>
                      <p>Keep the signing hand in frame</p>
                      <span>Live mode captures video only; microphone audio is not requested.</span>
                    </div>
                  </div>
                )}
                {liveActive && <span className="recording-indicator"><i />LIVE · {liveClock}</span>}
              </div>

              <div className="live-settings" aria-live="polite">
                <div className="live-setting-copy">
                  <strong>Automatic segments</strong>
                  <span>Motion-based · not a sign or sentence detector</span>
                </div>
                <span className={`live-motion-badge live-motion-${liveMotionState}`}>
                  {liveActive ? liveMotionLabel : "Ready"}{liveActive && <span className="live-clock">{liveClock}</span>}
                </span>
              </div>

              <div className="live-model-settings">
                <label htmlFor="live-recognition-model">Recognition model</label>
                <select
                  id="live-recognition-model"
                  value={model}
                  onChange={(event) => { modelChoiceTouchedRef.current = true; setModel(event.currentTarget.value as typeof model); }}
                  disabled={liveActive || liveStarting || liveStopping || liveQueueCount > 0}
                >
                  <option value="bigru">BiGRU + CTC · baseline</option>
                  {openfsAvailable && <option value="openfs">OpenFS · experimental</option>}
                </select>
                <label htmlFor="live-hand-side">Signing hand</label>
                <select id="live-hand-side" value={hand} onChange={(event) => setHand(event.currentTarget.value as typeof hand)} disabled={liveActive || liveStarting || liveStopping}>
                  <option value="auto">Automatic</option>
                  <option value="left">Left</option>
                  <option value="right">Right</option>
                </select>
              </div>

              <div className="capture-actions live-actions">
                {!liveActive ? (
                  <button className="button button-primary" type="button" onClick={() => void startLiveTranslation()} disabled={liveStarting || liveStopping || liveQueueCount > 0}>
                    {liveStarting ? <><span className="button-spinner" /> Opening camera…</> : liveStopping ? "Finishing segment…" : "Start live"}
                  </button>
                ) : (
                  <button className="button button-primary" type="button" onClick={() => stopLiveSession(true)}>Stop live</button>
                )}
                {cameraOn && !liveActive && !liveStarting && <button className="button button-secondary" type="button" onClick={stopCamera}>Close camera</button>}
                <span className="capture-hint">The local model receives a segment after each detected pause.</span>
              </div>
              {liveError && <p className="inline-error" role="alert">{liveError}</p>}
              <section className="live-howto" aria-labelledby="live-howto-heading">
                <h3 id="live-howto-heading">How Live works today</h3>
                <dl className="live-facts">
                  <div>
                    <dt>Segment boundaries</dt>
                    <dd>Pixel movement in the browser. A segment starts on movement and ends after {LIVE_IDLE_THRESHOLD_MS / 1000} s of stillness (max {Math.round(LIVE_MAX_WINDOW_MS / 1000)} s). It does not understand signs or words.</dd>
                  </div>
                  <div>
                    <dt>Recognizer</dt>
                    <dd>{model === "openfs" ? "OpenFS" : "BiGRU + CTC"} fingerspelling model, one request to <code>/predict</code> per segment{health.textCorrectionEnabled && llmCorrect ? ", plus an OpenRouter text suggestion" : ""}.</dd>
                  </div>
                  <div>
                    <dt>Continuous ASL</dt>
                    <dd>Not connected to Live. DGS + Uni-Sign needs the whole clip, so use <button className="inline-link" type="button" onClick={() => setActiveMode("clip")} disabled={modeSwitchLocked}>Clip mode</button> for signed sentences.</dd>
                  </div>
                </dl>
                <p>Background movement can delay a boundary; a held handshape can end one early. Review every segment before keeping it.</p>
              </section>
              {health.textCorrectionEnabled && (
                <label className="toggle-row">
                  <input type="checkbox" checked={llmCorrect} onChange={(event) => setLlmCorrect(event.currentTarget.checked)} disabled={liveActive || liveStarting || liveStopping} />
                  <span><strong>Suggest spelling fixes with OpenRouter</strong><small>Sends only recognized text per segment, never video.</small></span>
                </label>
              )}
            </section>

            <section className="review-column live-review-column" aria-label="Live draft and final text">
              <div className="review-heading">
                <div>
                  <h2>Live draft</h2>
                  <p>Automatically detected segments appear here in order and remain editable.</p>
                </div>
                <span className="review-status">{liveActive ? "Capturing" : liveStopping ? "Finalizing" : liveQueueCount > 0 ? `${liveQueueCount} processing` : "Needs review"}</span>
              </div>

              <section className="draft-panel live-draft-panel" aria-labelledby="live-draft-heading">
                <div className="panel-heading">
                  <h3 id="live-draft-heading">Unconfirmed text</h3>
                  <span className="model-chip">{model === "openfs" ? "OpenFS" : "BiGRU + CTC"}</span>
                </div>
                <label className="sr-only" htmlFor="live-draft-text">Edit live draft</label>
                <textarea
                  id="live-draft-text"
                  value={liveDraftText}
                  onChange={(event) => {
                    setLiveDraftText(event.currentTarget.value);
                    logEvent("text_modified", { source: "live", characters: event.currentTarget.value.length });
                  }}
                  placeholder="Predictions from completed segments will be assembled here."
                  disabled={liveStarting && !liveDraftText}
                />
                <div className="live-draft-meta" aria-live="polite">
                  <span>{liveWindows.filter((item) => item.state === "complete").length} results · {liveWindows.filter((item) => item.state === "skipped").length} skipped</span>
                  <span>{liveQueueCount} pending</span>
                </div>
                <div className="draft-actions">
                  <button className="button button-primary" type="button" onClick={confirmLiveDraft} disabled={!liveDraftText.trim() || liveActive || liveStarting || liveStopping || liveQueueCount > 0}>Confirm live draft</button>
                </div>
                <p className="coordinate-warning">Feature compatibility with FSBoard training data is not verified.</p>
              </section>

              <section className="live-timeline-panel" aria-labelledby="live-timeline-heading">
                <div className="panel-heading">
                  <h3 id="live-timeline-heading">Segment timeline</h3>
                  <span className="model-chip">Auto-detected</span>
                </div>
                {liveWindows.length === 0 ? (
                  <div className="draft-empty"><span className="empty-mark" aria-hidden="true" /><div><strong>No segments yet</strong><p>Start live, then sign. A 2-second pause sends the segment to the recognizer.</p></div></div>
                ) : (
                  <ol className="live-timeline">
                    {liveWindows.map((item) => (
                      <li key={item.sequence} className={`live-window live-window-${item.state}`}>
                        <div className="live-window-heading">
                          <strong>Segment {item.sequence}</strong>
                          <span className={`live-window-state state-${item.state}`}>{item.durationSeconds.toFixed(1)} s · {liveWindowStateCopy[item.state]}</span>
                        </div>
                        {item.prediction && <p className="live-window-prediction">{item.prediction}</p>}
                        {item.rawPrediction !== undefined && item.rawPrediction !== item.prediction && <p className="live-window-message">Raw model output: <q>{item.rawPrediction || "(empty)"}</q></p>}
                        {item.message && <p className="live-window-message">{item.message}</p>}
                        <div className="live-window-meta">
                          <span>{item.model}</span>
                          {item.latencyMs !== undefined && <span>{item.latencyMs.toFixed(0)} ms</span>}
                        </div>
                      </li>
                    ))}
                  </ol>
                )}
              </section>

              <section className="confirmed-panel" aria-labelledby="live-final-heading">
                <div className="panel-heading">
                  <div><h3 id="live-final-heading">Final text</h3><p>Text you have confirmed</p></div>
                  <div className="final-heading-actions">
                    <span className="confirmed-count">{confirmedText.length} characters</span>
                    <button className="audience-display-trigger" type="button" onClick={() => setAudienceDisplayOpen(true)} disabled={!confirmedText.trim()}>
                      Show to audience
                    </button>
                  </div>
                </div>
                {confirmedPhrases.length > 0 && (
                  <div className="phrase-chips" aria-label="Confirmed phrases">
                    {confirmedPhrases.map((phrase, index) => (
                      <button className="phrase-chip" key={`${index}-${phrase}`} type="button" onClick={() => removeConfirmedPhrase(index)} aria-label={`Remove phrase: ${phrase}`} title="Remove this phrase">
                        <span>{phrase}</span><i aria-hidden="true">×</i>
                      </button>
                    ))}
                  </div>
                )}
                <label className="sr-only" htmlFor="live-confirmed-text">Edit final text</label>
                <textarea id="live-confirmed-text" value={confirmedText} onChange={(event) => editConfirmed(event.currentTarget.value)} placeholder="Confirmed text appears here." />
                <div className="confirmed-actions">
                  <button className="text-button" type="button" onClick={() => void copyText()} disabled={!confirmedText}>Copy text</button>
                  <span aria-live="polite">{copyMessage}</span>
                  <button className="text-button" type="button" onClick={undo} disabled={!history.length} title="Undo the last confirmed phrase or clear action">Undo</button>
                  <button className="text-button text-danger" type="button" onClick={clearAll} disabled={(!confirmedText && !liveDraftText && !liveWindows.length) || liveActive || liveStarting}>Clear</button>
                </div>
              </section>
            </section>
          </section>
        )}

        <dialog
          ref={audienceDialogRef}
          className="audience-dialog"
          aria-labelledby="audience-display-title"
          onCancel={(event) => {
            event.preventDefault();
            setAudienceDisplayOpen(false);
          }}
        >
          <header className="audience-display-header">
            <div>
              <h2 id="audience-display-title">Confirmed message</h2>
              <p>Show this translation to the person you’re speaking with.</p>
            </div>
            <div className="audience-display-controls" aria-label="Display controls">
              <button type="button" onClick={() => setAudienceFontSize((size) => Math.max(32, size - 8))} disabled={audienceFontSize <= 32} aria-label="Decrease text size">A−</button>
              <span aria-live="polite">{audienceFontSize}px</span>
              <button type="button" onClick={() => setAudienceFontSize((size) => Math.min(72, size + 8))} disabled={audienceFontSize >= 72} aria-label="Increase text size">A+</button>
              <button className="audience-display-close" type="button" onClick={() => setAudienceDisplayOpen(false)}>Close display</button>
            </div>
          </header>
          <div className="audience-message-frame">
            <p className="audience-message" style={{ "--audience-font-size": `${audienceFontSize}px` } as CSSProperties}>
              {confirmedText || "Your confirmed translation will appear here."}
            </p>
          </div>
          <footer className="audience-display-footer">
            <span>Confirmed translation</span>
            <span>Adjust text size for comfortable reading</span>
          </footer>
        </dialog>

        <footer className="privacy-footer">
          <div className="privacy-copy">
            <strong>Your video stays temporary.</strong>
            <span>The backend removes each uploaded video after processing. This page does not save video by default.</span>
          </div>
          <div className="event-consent">
            <label><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.currentTarget.checked)} /> Allow a local interaction log</label>
            <span>Only event names, times and character counts; never the video or text content.</span>
            {consent && <button className="text-button" type="button" onClick={exportEvents} disabled={!events.length}>Download {events.length} events</button>}
          </div>
        </footer>
      </div>
    </main>
  );
}

export default App;
