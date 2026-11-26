import { useCallback, useEffect, useRef, useState } from "react";
import { recognizeVideo, translateContinuousVideo, type RecognitionResponse } from "./api";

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
  latencyMs?: number;
  message?: string;
};
type LiveWindowJob = {
  sequence: number;
  runId: number;
  file: File;
  hand: "left" | "right" | "auto";
  model: "bigru" | "openfs";
};

const statusCopy: Record<Status, string> = {
  ready: "Ready for a clip",
  recording: "Recording from your camera",
  processing: "Finding hand shapes and decoding text",
  prediction: "Draft ready for your review",
  error: "Recognition needs attention",
};

const serviceStatusCopy: Record<ServiceStatus, string> = {
  checking: "Checking",
  ready: "Online",
  not_ready: "Needs setup",
  offline: "Offline",
};

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const MAX_LIVE_WORK = 2;
const MAX_LIVE_TIMELINE = 12;
const MIN_LIVE_WINDOW_SECONDS = 1.5;
const MIN_LIVE_WINDOW_BYTES = 2_048;
const LIVE_MOTION_SAMPLE_MS = 200;
const LIVE_IDLE_THRESHOLD_MS = 2_000;
const LIVE_MAX_WINDOW_MS = 115_000;
const LIVE_MOTION_RATIO_THRESHOLD = 0.025;
const LIVE_PIXEL_DELTA_THRESHOLD = 28;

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
  const [history, setHistory] = useState<string[]>([]);
  const [hand, setHand] = useState<"auto" | "left" | "right">("auto");
  const [model, setModel] = useState<"bigru" | "openfs">("bigru");
  const [openfsAvailable, setOpenfsAvailable] = useState(false);
  const [continuousAslAvailable, setContinuousAslAvailable] = useState(false);
  const [clipTask, setClipTask] = useState<ClipTask>("fingerspelling");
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

  const attachCameraVideo = useCallback((element: HTMLVideoElement | null) => {
    cameraRef.current = element;
    if (element && streamRef.current) {
      element.srcObject = streamRef.current;
      void element.play().catch(() => undefined);
    }
  }, []);

  const checkService = useCallback(async () => {
    setServiceStatus("checking");
    try {
      const response = await fetch(`${API_BASE_URL}/health`);
      const payload: unknown = await response.json().catch(() => null);
      const ready = response.ok && payload !== null && typeof payload === "object" &&
        "video_inference_ready" in payload && payload.video_inference_ready === true;
      const availableModels = (() => {
        if (payload === null || typeof payload !== "object" || !("available_models" in payload)) return null;
        const candidate: unknown = payload.available_models;
        return Array.isArray(candidate) ? candidate as unknown[] : null;
      })();
      const hasOpenfs = availableModels?.includes("openfs") ?? false;
      const hasContinuousAsl = availableModels?.includes("continuous_asl") ?? false;
      if (availableModels !== null) setOpenfsAvailable(hasOpenfs);
      if (availableModels !== null) setContinuousAslAvailable(hasContinuousAsl);
      if (hasOpenfs && !modelChoiceInitializedRef.current && !modelChoiceTouchedRef.current) {
        setModel("openfs");
        modelChoiceInitializedRef.current = true;
      }
      setServiceStatus(ready ? "ready" : "not_ready");
    } catch {
      setServiceStatus("offline");
    }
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
    return () => window.clearInterval(interval);
  }, [checkService]);

  useEffect(() => {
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
          const result = await recognizeVideo(job.file, job.hand, job.model);
          const latencyMs = performance.now() - startedAt;
          if (job.runId === liveRunIdRef.current) {
            updateLiveWindow(job.sequence, {
              state: "complete",
              model: result.model_version,
              prediction: result.prediction,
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
    liveQueueRef.current.push({ sequence, runId, file, hand: handSnapshot, model: modelSnapshot });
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
    setStatus("processing");
    setError("");
    setCopyMessage("");
    setBrowserElapsedMs(null);
    editStartedRef.current = false;
    logEvent(prediction ? "retry" : "recognition_started", { source: "video" });
    try {
      const browserStarted = performance.now();
      const result = clipTask === "continuous_asl"
        ? await translateContinuousVideo(videoFile)
        : await recognizeVideo(videoFile, hand, model);
      setBrowserElapsedMs(performance.now() - browserStarted);
      setPrediction(result);
      setDraftText(result.prediction);
      setStatus("prediction");
      logEvent("recognition_completed", { elapsed_ms: Math.round(result.processing_time_ms) });
      logEvent("prediction_received", { characters: result.prediction.length });
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Recognition failed. Check the video and try again.";
      setError(message);
      setStatus("error");
      logEvent("recognition_completed", { outcome: "error" });
    }
  };

  const confirmDraft = () => {
    const text = draftText.trim();
    if (!text) return;
    setHistory((current) => [...current, confirmedText]);
    setConfirmedText((current) => current ? `${current}\n${text}` : text);
    setDraftText("");
    setPrediction(null);
    setBrowserElapsedMs(null);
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
    } catch {
      setCopyMessage("Copy is unavailable in this browser context.");
    }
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
    { title: "Add a clip", detail: "Record or upload", complete: Boolean(videoFile || prediction || confirmedText) },
    { title: "Create a draft", detail: "Run recognition", complete: Boolean(prediction || confirmedText) },
    { title: "Review and confirm", detail: "Keep the text you approve", complete: Boolean(confirmedText) },
  ].map((step, index) => ({ ...step, current: index === currentStep }));
  const liveHasResults = liveWindows.some((item) => item.state === "complete");
  const liveCurrentStep = confirmedText ? 2 : liveHasResults || liveQueueCount > 0 ? 1 : 0;
  const liveWorkflowSteps = [
    { title: "Start live", detail: "Open webcam", complete: liveActive || liveHasResults || Boolean(liveDraftText) },
    { title: "Read segments", detail: "Detect movement and pauses", complete: liveHasResults || Boolean(liveDraftText) },
    { title: "Review and confirm", detail: "Keep the text you approve", complete: Boolean(confirmedText) },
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
  const headingStatus = activeMode === "clip" ? statusCopy[status] : liveStatusText;
  const headingStatusClass = activeMode === "clip"
    ? `status-${status}`
    : liveActive || liveStarting
      ? "status-recording"
      : liveStopping || liveQueueCount > 0
        ? "status-processing"
        : liveError
          ? "status-error"
          : "status-ready";
  const elapsedLiveSeconds = Math.floor(liveElapsedMs / 1000);
  const liveClock = `${Math.floor(elapsedLiveSeconds / 60).toString().padStart(2, "0")}:${(elapsedLiveSeconds % 60).toString().padStart(2, "0")}`;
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
            <span className="brand-mark" aria-hidden="true"><i /><i /><i /><i /></span>
            <span>FSboard</span>
          </a>
          <div className="topbar-right">
            <span className="model-pill">
              {activeMode === "clip" && clipTask === "continuous_asl"
                ? "DGS + Uni-Sign"
                : model === "openfs" ? "OpenFS" : "BiGRU + CTC"}
              <span>{activeMode === "clip" && clipTask === "continuous_asl"
                ? "ASL"
                : model === "openfs" ? "42D" : "126D"}</span>
            </span>
            <button className={`service-pill service-${serviceStatus}`} type="button" onClick={() => void checkService()} title="Check the local recognition service" aria-live="polite">
              <i />{serviceStatusCopy[serviceStatus]}
            </button>
            <a className="quiet-link" href={`${API_BASE_URL}/health`} target="_blank" rel="noreferrer">Service details</a>
            <a className="quiet-link" href="/?demo=live">Live Lab · demo tự động</a>
          </div>
        </header>

        <section className="page-heading" aria-labelledby="page-title">
          <div>
            <h1 id="page-title">Sign-to-text workspace</h1>
            <p>{activeMode === "clip"
              ? "Upload or record a signing clip, review the model draft, then confirm the text you want to keep."
          : "Sign continuously. Short pauses create draft segments; review the text before you keep it."}</p>
          </div>
          <span className={`page-state ${headingStatusClass}`} aria-live="polite">{headingStatus}</span>
        </section>

        <nav className="app-mode-tabs" role="tablist" aria-label="Choose translation mode">
          <button
            id="clip-mode-tab"
            className={activeMode === "clip" ? "is-active" : ""}
            type="button"
            role="tab"
            aria-selected={activeMode === "clip"}
            aria-controls="clip-mode-panel"
            disabled={modeSwitchLocked}
            onClick={() => setActiveMode("clip")}
          >
            <strong>Clip</strong><span>Upload or record a signing clip</span>
          </button>
          <button
            id="live-mode-tab"
            className={activeMode === "live" ? "is-active" : ""}
            type="button"
            role="tab"
            aria-selected={activeMode === "live"}
            aria-controls="live-mode-panel"
            disabled={modeSwitchLocked}
            onClick={() => setActiveMode("live")}
          >
            <strong>Live</strong><span>Automatic segments from webcam signing</span>
          </button>
        </nav>

        <nav className="workflow-steps" aria-label={activeMode === "clip" ? "Clip recognition workflow" : "Live recognition workflow"}>
          {workflowSteps.map((step) => (
            <div key={step.title} className={`workflow-step ${step.current ? "is-current" : ""} ${step.complete ? "is-complete" : ""}`} aria-current={step.current ? "step" : undefined}>
              <span className="workflow-mark" aria-hidden="true" />
              <span className="workflow-copy"><strong>{step.title}</strong><small>{step.detail}</small></span>
            </div>
          ))}
        </nav>

        {activeMode === "clip" ? (
        <section className="workbench" id="clip-mode-panel" role="tabpanel" aria-labelledby="clip-mode-tab" aria-label="Clip recognition workspace">
          <div className="capture-column">
            <div className="section-heading">
              <h2>Your clip</h2>
              {status === "recording" && <span className="recording-label"><i />Recording</span>}
            </div>

            <div className="capture-mode-switch" role="group" aria-label="Choose a video input method">
              <button className={captureMode === "camera" ? "is-selected" : ""} type="button" aria-pressed={captureMode === "camera"} onClick={() => chooseCaptureMode("camera")} disabled={status === "recording" || status === "processing" || Boolean(videoFile && captureMode !== "camera")}>Record with camera</button>
              <button className={captureMode === "upload" ? "is-selected" : ""} type="button" aria-pressed={captureMode === "upload"} onClick={() => chooseCaptureMode("upload")} disabled={status === "recording" || status === "processing" || Boolean(videoFile && captureMode !== "upload")}>Upload a clip</button>
            </div>
            {videoFile && <p className="capture-mode-note">Remove the current clip to switch input methods.</p>}

            <div className={`preview-frame ${cameraOn && !videoFile ? "preview-camera" : ""}`}>
              {videoFile && previewUrl ? (
                <video key={previewUrl} className="selected-video" src={previewUrl} controls playsInline />
              ) : cameraOn ? (
                <video ref={attachCameraVideo} className="camera-video" autoPlay muted playsInline aria-label="Camera preview" />
              ) : (
                <div className="empty-preview">
                  <div className="landmark-disc"><LandmarkMark /></div>
                  <div>
                    <p>Keep one signing hand visible</p>
                    <span>Frame the hand from wrist to fingertips in clear light.</span>
                  </div>
                </div>
              )}
              {status === "processing" && <div className="processing-shade"><span className="spinner" /><span>Reading the movement</span></div>}
              {status === "recording" && <span className="recording-indicator"><i />Recording</span>}
            </div>

            <div className="file-row">
              <span className="file-name" title={downloadName}>{downloadName}</span>
              {videoFile && <button className="text-button" type="button" onClick={removeClip}>Remove clip</button>}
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
                <label className="button button-primary upload-button">
                  {videoFile ? "Choose another clip" : "Choose video file"}
                  <input type="file" accept="video/mp4,video/webm,.mp4,.webm" onChange={(event) => { selectFile(event.currentTarget.files?.[0]); event.currentTarget.value = ""; }} aria-label="Upload MP4 or WebM video" />
                </label>
              )}
              {captureMode === "camera" && <span className="capture-hint">Camera opens only when you choose.</span>}
            </div>
            {cameraError && <p className="inline-error" role="alert">{cameraError}</p>}

            <div className="clip-settings">
              <div className="hand-setting model-setting">
                <label htmlFor="clip-task">Recognition task</label>
                <select
                  id="clip-task"
                  value={clipTask}
                  onChange={(event) => {
                    const next = event.currentTarget.value as ClipTask;
                    setClipTask(next);
                    setPrediction(null);
                    setDraftText("");
                    setStatus("ready");
                  }}
                  disabled={status === "processing" || status === "recording"}
                >
                  <option value="fingerspelling">Fingerspelling · FSBoard</option>
                  <option value="continuous_asl" disabled={!continuousAslAvailable}>
                    Continuous ASL → English{continuousAslAvailable ? " · experimental" : " · not configured"}
                  </option>
                </select>
              </div>
              {clipTask === "fingerspelling" ? (
                <>
                  <div className="hand-setting model-setting">
                    <label htmlFor="recognition-model">Recognition model</label>
                    <select id="recognition-model" value={model} onChange={(event) => { modelChoiceTouchedRef.current = true; setModel(event.currentTarget.value as typeof model); }}>
                      <option value="bigru">BiGRU + CTC · baseline</option>
                      {openfsAvailable && <option value="openfs">OpenFS · experimental</option>}
                    </select>
                  </div>
                  <div className="hand-setting">
                    <label htmlFor="hand-side">Signing hand</label>
                    <select id="hand-side" value={hand} onChange={(event) => setHand(event.currentTarget.value as typeof hand)}>
                      <option value="auto">Choose automatically</option>
                      <option value="left">Left hand</option>
                      <option value="right">Right hand</option>
                    </select>
                  </div>
                </>
              ) : (
                <p className="model-note continuous-asl-note">
                  DGS/How2Sign predicts sentence cuts; Uni-Sign translates each cut. Full-clip processing may take a few minutes.
                </p>
              )}
              <span className="format-note">MP4 or WebM · up to 100 MB · 120 seconds</span>
            </div>
            {clipTask === "fingerspelling" && model === "openfs" && <p className="model-note">OpenFS is experimental. Landmark extraction can take longer than the clip.</p>}
          </div>

          <section className="review-column" aria-label="Prediction and final text">
            <div className="review-heading">
              <div>
                <h2>Review your text</h2>
                <p>Model output stays editable until you confirm it.</p>
              </div>
              {prediction && <span className="review-status">Needs review</span>}
            </div>

            <div className="editor-block">
              <section className="draft-panel" aria-labelledby="draft-heading">
                <div className="panel-heading">
                  <h3 id="draft-heading">Draft</h3>
                  {prediction && <span className="model-chip">{prediction.model_version}</span>}
                </div>
                {prediction ? (
                  <>
                    <p className="original-prediction">{("segments" in prediction) ? "Raw Uni-Sign output:" : "Raw recognizer output:"} <q>{(prediction.raw_prediction ?? prediction.prediction) || "(no text decoded)"}</q></p>
                    {prediction.correction_applied && <p className="original-prediction">OpenRouter suggestion ({prediction.correction_model}): <q>{prediction.prediction}</q></p>}
                    <label className="sr-only" htmlFor="draft-text">Edit predicted text</label>
                    <textarea id="draft-text" value={draftText} onChange={(event) => editDraft(event.currentTarget.value)} placeholder="Edit the prediction before confirming" />
                    <div className="prediction-meta">
                      <span>{("segments" in prediction)
                        ? `${prediction.segment_count} sentence segments · ${prediction.input_frames} frames · ${prediction.input_duration_seconds.toFixed(1)} s`
                        : `${prediction.input_frames} frames · ${prediction.input_duration_seconds.toFixed(1)} s · ${prediction.landmark_frames} hand frames · ${(prediction.hand_detection_rate * 100).toFixed(0)}% detection`}</span>
                      <span>{prediction.processing_time_ms.toFixed(0)} ms backend · {browserElapsedMs?.toFixed(0) ?? "—"} ms browser · {prediction.device}</span>
                    </div>
                    {"segments" in prediction && (
                      <details className="continuous-segment-details">
                        <summary>Sentence-by-sentence translations ({prediction.segments.length})</summary>
                        <ol className="continuous-segment-list">
                          {prediction.segments.map((segment) => (
                            <li key={segment.index}>
                              <span>{segment.start_seconds.toFixed(1)}–{segment.end_seconds.toFixed(1)} s</span>
                              <strong>{segment.translation || "(no text decoded)"}</strong>
                              <small>{segment.frame_count} frames · Uni-Sign sampled {segment.sampled_frame_count}</small>
                            </li>
                          ))}
                        </ol>
                      </details>
                    )}
                    <details className="timing-details">
                      <summary>Processing timings</summary>
                      <dl>{Object.entries(prediction.stage_timings_ms).map(([stage, milliseconds]) => <div key={stage}><dt>{stage.replaceAll("_", " ")}</dt><dd>{milliseconds.toFixed(1)} ms</dd></div>)}</dl>
                    </details>
                  </>
                ) : (
                  <div className="draft-empty">
                    <span className="empty-mark" aria-hidden="true" />
                    <div><strong>No draft yet</strong><p>Add a clip and run recognition. You can edit the result before keeping it.</p></div>
                  </div>
                )}
                {error && <p className="inline-error" role="alert">{error}</p>}
                <div className="draft-actions">
                  <button className="button button-primary" type="button" onClick={() => void runRecognition()} disabled={!videoFile || status === "processing" || status === "recording"}>
                    {status === "processing" ? <><span className="button-spinner" /> Recognizing…</> : prediction || status === "error" ? "Retry recognition" : "Recognize video"}
                  </button>
                  <button className="button button-secondary" type="button" onClick={confirmDraft} disabled={!draftText.trim() || !prediction}>Confirm text</button>
                </div>
                {prediction && <p className="coordinate-warning">{"segments" in prediction
                  ? prediction.note
                  : "Feature compatibility with FSboard training data is not verified."}</p>}
              </section>

              <section className="confirmed-panel" aria-labelledby="final-heading">
                <div className="panel-heading">
                  <div><h3 id="final-heading">Final text</h3><p>Text you have confirmed</p></div>
                  <span className="confirmed-count">{confirmedText.length} characters</span>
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
                  <button className="text-button text-danger" type="button" onClick={clearAll} disabled={(!confirmedText && !draftText && !videoFile && !liveDraftText && !liveWindows.length) || liveActive || liveStarting}>Clear</button>
                </div>
              </section>
            </div>
          </section>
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
                  <span>Start on movement · finish after 2 seconds without movement</span>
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
              <p className="live-scope-note">Boundaries use visible pixel movement, not sign or word meaning. A still hand can end a segment after 2 seconds; background movement can delay it. Review predictions before keeping them.</p>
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
                          <span>{item.durationSeconds.toFixed(1)}s · {item.state}</span>
                        </div>
                        {item.prediction && <p className="live-window-prediction">{item.prediction}</p>}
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
                  <span className="confirmed-count">{confirmedText.length} characters</span>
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

        <footer className="privacy-footer">
          <div className="privacy-copy">
            <strong>Your video stays temporary.</strong>
            <span>The backend removes each uploaded clip or live segment after processing. This page does not save video by default.</span>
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
