import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// App reads VITE_ENABLE_FINGERSPELLING when the module loads, so each suite re-imports it.
let App: typeof import("./App").default;
async function loadApp(fingerspelling: boolean) {
  vi.stubEnv("VITE_ENABLE_FINGERSPELLING", fingerspelling ? "true" : "false");
  vi.resetModules();
  App = (await import("./App")).default;
}

const predictionPayload = {
  status: "success",
  prediction: "HELO WORLD",
  needs_review: null,
  processing_time_ms: 830,
  latency_ms: 830,
  model_version: "bigru_ctc_126d",
  device: "cpu",
  input_duration_seconds: 2,
  input_fps: 30,
  input_width: 640,
  input_height: 480,
  input_frames: 60,
  landmark_frames: 56,
  hand_detection_rate: 0.94,
  selected_hand: "right",
  feature_dim: 126,
  feature_shape: [60, 126],
  preprocessing_pipeline: "mediapipe_normalized_xyz_plus_frame_delta_126d",
  coordinate_adapter: "pixel_xy_preserve_z",
  coordinate_compatibility_verified: false,
  stage_timings_ms: { model_forward: 5, ctc_decode: 1 },
  upload_size_bytes: 64000,
  note: "Experimental output.",
};

function makeFetchMock(
  ...predictionResponses: Array<{
    ok: boolean;
    status: number;
    json: () => Promise<unknown>;
  }>
) {
  const responses = [...predictionResponses];
  return vi.fn(async (input: RequestInfo | URL) => {
    if (String(input).endsWith("/health")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({ status: "ok", video_inference_ready: true }),
      } as Response;
    }
    const response = responses.shift();
    if (!response) throw new Error("Unexpected request to the recognition service.");
    return response as unknown as Response;
  });
}

const continuousPayload = {
  status: "success", prediction: "Hello. Thank you", raw_prediction: "Hello. Thank you", processing_time_ms: 100,
  model_version: "DGS + Uni-Sign", device: "cpu", input_duration_seconds: 4, input_frames: 120, segment_count: 2,
  stage_timings_ms: {}, note: "Review this draft.",
  segments: [
    { index: 1, start_seconds: 0, end_seconds: 2, translation: "Hello.", frame_count: 60, sampled_frame_count: 60 },
    { index: 2, start_seconds: 2, end_seconds: 4, translation: "Thank you", frame_count: 300, sampled_frame_count: 256 },
  ],
};

function stubObjectUrls() {
  Object.defineProperty(URL, "createObjectURL", { configurable: true, value: vi.fn(() => "blob:sample") });
  Object.defineProperty(URL, "revokeObjectURL", { configurable: true, value: vi.fn() });
}

describe("Default mode: continuous ASL only", () => {
  beforeEach(async () => {
    stubObjectUrls();
    await loadApp(false);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it("hides fingerspelling controls and translates a clip with DGS + Uni-Sign", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith("/health")) {
        return { ok: true, json: async () => ({ video_inference_ready: true, available_models: ["bigru", "continuous_asl"], continuous_asl: { configured: true, blockers: [] }, text_correction: { enabled: true } }) } as Response;
      }
      return { ok: true, status: 200, json: async () => continuousPayload } as Response;
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    expect(await screen.findByText("DGS finds likely sentence boundaries across the whole clip")).toBeInTheDocument();
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Recognition model")).not.toBeInTheDocument();
    expect(screen.queryByText(/Suggest spelling fixes/)).not.toBeInTheDocument();
    expect(screen.queryByText(/BiGRU/)).not.toBeInTheDocument();
    expect(screen.queryByText("Live Lab (auto demo)")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Upload a clip" }));
    fireEvent.change(screen.getByLabelText("Upload MP4 or WebM video"), { target: { files: [new File(["video"], "sample.mp4", { type: "video/mp4" })] } });
    await user.click(screen.getByRole("button", { name: "Translate clip" }));
    expect(await screen.findByText("Segment translations (2)")).toBeVisible();
    expect(screen.getByRole("textbox", { name: "Edit predicted text" })).toHaveValue("Hello. Thank you");
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/continuous-translate"))).toBe(true);
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/predict"))).toBe(false);
  });

  it("disables translation and explains why when the pipeline is not configured", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, json: async () => ({ video_inference_ready: true, available_models: ["bigru"], continuous_asl: { configured: false, blockers: ["Uni-Sign checkpoint is missing"] } }) }) as Response));
    render(<App />);
    expect(await screen.findByText(/not available on the service: Uni-Sign checkpoint is missing/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Upload a clip" }));
    fireEvent.change(screen.getByLabelText("Upload MP4 or WebM video"), { target: { files: [new File(["video"], "sample.mp4", { type: "video/mp4" })] } });
    expect(screen.getByRole("button", { name: "Translate clip" })).toBeDisabled();
  });

  it("shows Live as planned without starting the camera", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", makeFetchMock());
    render(<App />);
    await user.click(screen.getByRole("tab", { name: /Live/ }));
    expect(screen.getByRole("heading", { name: "Live continuous ASL translation" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Start live" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Translate a clip instead" }));
    expect(screen.getByRole("tab", { name: /Clip/ })).toHaveAttribute("aria-selected", "true");
  });
});

describe("Fingerspelling mode (VITE_ENABLE_FINGERSPELLING=true)", () => {
  beforeEach(async () => {
    stubObjectUrls();
    await loadApp(true);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it("keeps model draft separate until the user confirms, then supports undo and clear", async () => {
    const user = userEvent.setup();
    const fetchMock = makeFetchMock({ ok: true, status: 200, json: async () => predictionPayload });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    await user.click(screen.getByRole("button", { name: "Upload a clip" }));
    const file = new File(["video"], "signing-sample.mp4", { type: "video/mp4" });
    fireEvent.change(screen.getByLabelText("Upload MP4 or WebM video"), { target: { files: [file] } });
    await user.click(screen.getByRole("button", { name: "Recognize video" }));

    expect(await screen.findByText("HELO WORLD", { selector: "q" })).toBeInTheDocument();
    const draft = screen.getByRole("textbox", { name: "Edit predicted text" });
    expect(draft).toHaveValue("HELO WORLD");
    expect(screen.getByRole("textbox", { name: "Edit final text" })).toHaveValue("");
    const predictionCalls = fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/predict"));
    expect(predictionCalls).toHaveLength(1);
    expect(predictionCalls[0][0]).toBe("http://127.0.0.1:8000/predict");

    await user.clear(draft);
    await user.type(draft, "HELLO WORLD");
    await user.click(screen.getByRole("button", { name: "Confirm text" }));
    const finalText = screen.getByRole("textbox", { name: "Edit final text" });
    expect(finalText).toHaveValue("HELLO WORLD");
    expect(screen.queryByRole("textbox", { name: "Edit predicted text" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Undo" }));
    expect(finalText).toHaveValue("");
    await user.click(screen.getByRole("button", { name: "Clear" }));
    expect(screen.getByText("No video selected")).toBeInTheDocument();
  });

  it("shows API errors and lets the user retry the selected clip", async () => {
    const user = userEvent.setup();
    const fetchMock = makeFetchMock(
      { ok: false, status: 400, json: async () => ({ status: "error", message: "No hand landmarks were found." }) },
      { ok: true, status: 200, json: async () => predictionPayload },
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    await user.click(screen.getByRole("button", { name: "Upload a clip" }));
    fireEvent.change(screen.getByLabelText("Upload MP4 or WebM video"), {
      target: { files: [new File(["video"], "sample.webm", { type: "video/webm" })] },
    });
    await user.click(screen.getByRole("button", { name: "Recognize video" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No hand landmarks were found.");

    await user.click(screen.getByRole("button", { name: "Retry recognition" }));
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Edit predicted text" })).toHaveValue("HELO WORLD"));
    expect(fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/predict"))).toHaveLength(2);
  });

  it("shows continuous ASL segments and protects the clip while processing", async () => {
    const user = userEvent.setup();
    let finish!: (value: Response) => void;
    const pending = new Promise<Response>((resolve) => { finish = resolve; });
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith("/health")) return { ok: true, json: async () => ({ video_inference_ready: true, available_models: ["bigru", "continuous_asl"] }) } as Response;
      return pending;
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    await waitFor(() => expect(screen.getByRole("radio", { name: /Continuous ASL/ })).toBeEnabled());
    await user.click(screen.getByRole("radio", { name: /Continuous ASL/ }));
    await user.click(screen.getByRole("button", { name: "Upload a clip" }));
    fireEvent.change(screen.getByLabelText("Upload MP4 or WebM video"), { target: { files: [new File(["video"], "sample.mp4", { type: "video/mp4" })] } });
    await user.click(screen.getByRole("button", { name: "Translate clip" }));
    expect(screen.getByRole("button", { name: "Remove clip" })).toBeDisabled();
    expect(screen.getByLabelText("Upload MP4 or WebM video")).toBeDisabled();
    expect(screen.getByRole("radio", { name: /Fingerspelling/ })).toBeDisabled();
    expect(screen.getByText("Segmenting and translating the clip")).toBeInTheDocument();
    expect(screen.getByText("DGS: pose and segment boundaries")).toBeInTheDocument();
    finish({ ok: true, json: async () => ({ status: "success", prediction: "Hello. Thank you", raw_prediction: "Hello. Thank you", processing_time_ms: 100, model_version: "DGS + Uni-Sign", device: "cpu", input_duration_seconds: 4, input_frames: 120, segment_count: 2, stage_timings_ms: {}, segments: [{ index: 1, start_seconds: 0, end_seconds: 2, translation: "Hello.", frame_count: 60, sampled_frame_count: 60 }, { index: 2, start_seconds: 2, end_seconds: 4, translation: "Thank you", frame_count: 300, sampled_frame_count: 256 }], note: "Review this draft." }) } as Response);
    expect(await screen.findByText("Segment translations (2)")).toBeVisible();
    expect(screen.getByText("0.0–2.0 s")).toBeVisible();
    expect(screen.getByText("300 frames · Uni-Sign used 256 (sampled)")).toBeVisible();
    expect(screen.getByRole("button", { name: "Play segment 2 in the clip" })).toBeEnabled();
    expect(screen.getByRole("group", { name: "Segment positions in the clip" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Edit predicted text" })).toHaveValue("Hello. Thank you");
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/continuous-translate"))).toBe(true);
  });

  it("lets the user stop waiting for a slow request and keeps the clip", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).endsWith("/health")) {
        return Promise.resolve({ ok: true, json: async () => ({ video_inference_ready: true, available_models: ["bigru"] }) } as Response);
      }
      return new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    await user.click(screen.getByRole("button", { name: "Upload a clip" }));
    fireEvent.change(screen.getByLabelText("Upload MP4 or WebM video"), { target: { files: [new File(["video"], "slow.mp4", { type: "video/mp4" })] } });
    await user.click(screen.getByRole("button", { name: "Recognize video" }));
    await user.click(screen.getByRole("button", { name: "Stop waiting" }));
    expect(await screen.findByText(/Stopped waiting for this result/)).toBeInTheDocument();
    expect(screen.getByText("slow.mp4")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Recognize video" })).toBeEnabled();
  });

  it("explains unavailable models and sends the text-suggestion choice", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith("/health")) {
        return { ok: true, json: async () => ({
          video_inference_ready: true,
          available_models: ["bigru"],
          openfs: { loaded: false, blocker: "OpenFS checkpoint is missing" },
          continuous_asl: { configured: false, blockers: ["Uni-Sign checkpoint is missing"] },
          text_correction: { enabled: true, model: "test-model" },
        }) } as Response;
      }
      return { ok: true, status: 200, json: async () => predictionPayload } as Response;
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    expect(await screen.findByText("OpenFS checkpoint is missing")).toBeInTheDocument();
    expect(screen.getByText("Uni-Sign checkpoint is missing")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /Continuous ASL/ })).toBeDisabled();

    await user.click(screen.getByRole("checkbox", { name: /Suggest spelling fixes/ }));
    await user.click(screen.getByRole("button", { name: "Upload a clip" }));
    fireEvent.change(screen.getByLabelText("Upload MP4 or WebM video"), { target: { files: [new File(["video"], "a.mp4", { type: "video/mp4" })] } });
    await user.click(screen.getByRole("button", { name: "Recognize video" }));
    await screen.findByRole("textbox", { name: "Edit predicted text" });
    const predictCall = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/predict")) as unknown as [string, RequestInit];
    expect((predictCall[1].body as FormData).get("llm_correct")).toBe("false");
  });

  it("describes how Live segments are produced", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", makeFetchMock());
    render(<App />);
    await user.click(screen.getByRole("tab", { name: /Live/ }));
    expect(screen.getByRole("heading", { name: "How Live works today" })).toBeInTheDocument();
    expect(screen.getByText(/Pixel movement in the browser/)).toBeInTheDocument();
    expect(screen.getByText(/Not connected to Live/)).toBeInTheDocument();
  });

});

