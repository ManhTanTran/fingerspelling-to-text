import { useEffect, useRef, useState } from "react";
import { LiveTranscript } from "./liveTranscript";
import "./live-demo.css";

const API = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
type Row = { id: number; end: number; origin: number; text: string; ms: number; shape: number[]; rate: number; note: string };
type Job = { blob: Blob; origin: number; end: number; final: boolean; run: number; model: string };

export default function LiveDemo() {
  const [models, setModels] = useState<string[]>([]);
  const [model, setModel] = useState("bigru");
  const [source, setSource] = useState("/demo/sample.mp4");
  const [sourceName, setSourceName] = useState("FSBoard · jose mullen");
  const [active, setActive] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("Chọn video mẫu hoặc video của bạn, rồi bấm Bắt đầu.");
  const [draft, setDraft] = useState("");
  const [assembled, setAssembled] = useState("");
  const [rows, setRows] = useState<Row[]>([]);
  const [history, setHistory] = useState<string[]>([]);
  const [llm, setLlm] = useState(false);
  const [rotation, setRotation] = useState(0);
  const [maxSize, setMaxSize] = useState(720);
  const [elapsed, setElapsed] = useState(0);
  const video = useRef<HTMLVideoElement>(null);
  const run = useRef(0);
  const recording = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const capturing = useRef(false);
  const queue = useRef<Job[]>([]);
  const processing = useRef(false);
  const controller = useRef<AbortController | null>(null);
  const engines = useRef(new Map<number, LiveTranscript>());
  const text = useRef("");
  const evidence = useRef<Row[]>([]);
  const seq = useRef(0);
  const objectUrl = useRef<string | null>(null);
  const sessionModel = useRef("bigru");
  const sessionLlm = useRef(false);
  const wallStart = useRef(0);
  const drawing = useRef<number | null>(null);

  useEffect(() => {
    let mounted = true;
    fetch(`${API}/health`).then((r) => r.json()).then((h) => {
      if (!mounted) return;
      const available = h.available_models || [];
      setModels(available);
      if (available.includes("openfs")) setModel("openfs");
      if (!available.length) setMessage("API chưa nạp model. Kiểm tra backend trước khi chạy.");
    }).catch(() => { if (mounted) setMessage("Không kết nối được API local tại 127.0.0.1:8000."); });
    return () => {
      mounted = false;
      run.current++;
      capturing.current = false;
      queue.current = [];
      controller.current?.abort();
      if (recording.current?.state !== "inactive") recording.current?.stop();
      stream.current?.getTracks().forEach((track) => track.stop());
      if (drawing.current !== null) cancelAnimationFrame(drawing.current);
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
    };
  }, []);

  const append = (value: string) => {
    if (!value.trim()) return;
    setHistory((items) => [...items, text.current]);
    text.current = [text.current.trimEnd(), value.trim()].filter(Boolean).join(" ");
    setAssembled(text.current);
  };

  const pump = async () => {
    if (processing.current) return;
    processing.current = true;
    setBusy(true);
    try {
      while (queue.current.length) {
        const job = queue.current.shift()!;
        if (job.run !== run.current) continue;
        const abort = new AbortController();
        controller.current = abort;
        const timeout = window.setTimeout(() => abort.abort(), 90_000);
        try {
          const form = new FormData();
          form.append("file", job.blob, "live-prefix.webm");
          form.append("model", job.model);
          form.append("llm_correct", "false");
          const before = performance.now();
          const response = await fetch(`${API}/predict`, { method: "POST", body: form, signal: abort.signal });
          const result = await response.json();
          if (!response.ok || result.status !== "success") throw new Error(result.message || `HTTP ${response.status}`);
          if (job.run !== run.current) continue;
          const engine = engines.current.get(job.origin) || new LiveTranscript();
          engines.current.set(job.origin, engine);
          const observed = engine.observe(result.prediction, job.end - job.origin, job.final);
          const row: Row = { id: ++seq.current, end: job.end, origin: job.origin, text: result.prediction,
            ms: performance.now() - before, shape: result.feature_shape, rate: result.hand_detection_rate,
            note: observed.conflict ? "Model sửa phần đã chốt: tạm khóa tự ghép buffer này." :
              observed.delta ? `Tự ghép: ${observed.delta}` : job.final ? "Đã hết nguồn; đuôi chưa ổn định cần xem lại." : "Bản nháp đang thay đổi." };
          evidence.current.push(row);
          setRows(evidence.current.slice(-30));
          setDraft(observed.draft);
          setMessage(row.note);
          if (observed.delta.trim()) {
            let value = observed.delta;
            if (sessionLlm.current) {
              setMessage("Phần đầu đã ổn định; đang xin gợi ý sửa chính tả…");
              try {
                const correction = await fetch(`${API}/correct-text`, { method: "POST", signal: abort.signal,
                  headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: value.trim() }) });
                const corrected = await correction.json();
                if (!correction.ok || typeof corrected.text !== "string") throw new Error("LLM không phản hồi hợp lệ");
                value = corrected.text || value;
                row.note += ` · LLM (${corrected.correction_status}): ${value}`;
              } catch {
                row.note += " · LLM không khả dụng; giữ nguyên output gốc.";
              }
            }
            if (job.run === run.current) { append(value); setRows([...evidence.current.slice(-30)]); setMessage(row.note); }
          }
        } catch (error) {
          if (job.run === run.current) {
            setMessage(`Nhận dạng thất bại: ${error instanceof Error ? error.message : String(error)}`);
            // Một lỗi tạo khoảng trống bằng chứng: lần sau bắt đầu tích lũy lại.
            engines.current.delete(job.origin);
          }
        } finally { window.clearTimeout(timeout); }
      }
    } finally {
      processing.current = false;
      controller.current = null;
      setBusy(false);
    }
  };

  const recordBuffer = (media: MediaStream, session: number, origin: number) => {
    if (!capturing.current || session !== run.current) return;
    const mimeType = ["video/webm;codecs=vp8", "video/webm"].find((type) => MediaRecorder.isTypeSupported(type));
    if (!mimeType) throw new Error("Trình duyệt chưa hỗ trợ ghi WebM.");
    const recorder = new MediaRecorder(media, { mimeType });
    recording.current = recorder;
    const chunks: Blob[] = [];
    const started = performance.now();
    let closing = false;
    let lastEnd = -1;
    const timestamp = () => video.current?.srcObject ? (performance.now() - wallStart.current) / 1000 : (video.current?.currentTime || 0);
    const snapshot = (final: boolean) => {
      const end = timestamp();
      if (session !== run.current || end - origin < 1 || end <= lastEnd || !chunks.length) return;
      lastEnd = end;
      if (queue.current.length) {
        if (queue.current[0].origin !== origin) {
          setMessage("Model đang chậm; bỏ qua snapshot của buffer mới để giữ kết quả buffer trước.");
          return;
        }
        queue.current = [];
        setMessage("Model đang chậm; thay snapshot đang chờ bằng ngữ cảnh mới nhất cùng buffer.");
      }
      queue.current.push({ blob: new Blob(chunks, { type: mimeType }), origin, end, final, run: session, model: sessionModel.current });
      void pump();
    };
    recorder.ondataavailable = (event) => {
      if (event.data.size) chunks.push(event.data);
      if (!closing) snapshot(false);
    };
    recorder.onstop = () => {
      window.clearInterval(tick);
      snapshot(!capturing.current);
      if (session !== run.current) return;
      if (capturing.current) {
        // Giới hạn tính toán, không tự diễn giải là hết từ/câu.
        setMessage("Đổi buffer sau 12 giây; đuôi chưa ổn định không được tự ghép.");
        recordBuffer(media, session, timestamp());
      } else {
        media.getTracks().forEach((track) => track.stop());
        recording.current = null;
      }
    };
    recorder.onerror = () => { setMessage("Không ghi được video. Hãy dừng và thử lại."); stop(); };
    recorder.start();
    const tick = window.setInterval(() => {
      if (recorder.state !== "recording") return;
      setElapsed(timestamp());
      if (!capturing.current || performance.now() - started >= 12_000) { closing = true; recorder.stop(); }
      else recorder.requestData();
    }, 2000);
    // User Stop phải đánh dấu final trước ondataavailable cuối.
    (recorder as MediaRecorder & { finish?: () => void }).finish = () => {
      closing = true;
      if (recorder.state !== "inactive") recorder.stop();
    };
  };

  const stop = () => {
    capturing.current = false;
    setActive(false);
    (recording.current as (MediaRecorder & { finish?: () => void }) | null)?.finish?.();
    video.current?.pause();
    if (drawing.current !== null) cancelAnimationFrame(drawing.current);
    stream.current?.getTracks().forEach((track) => track.stop());
  };

  const start = async (camera = false) => {
    if (capturing.current || processing.current) return;
    const session = ++run.current;
    engines.current.clear(); queue.current = []; evidence.current = []; seq.current = 0;
    setRows([]); setDraft(""); setElapsed(0);
    sessionModel.current = model; sessionLlm.current = llm;
    try {
      const player = video.current!;
      let media: MediaStream;
      if (camera) {
        media = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
        if (session !== run.current) { media.getTracks().forEach((track) => track.stop()); return; }
        player.srcObject = media;
      } else {
        player.srcObject = null;
        player.currentTime = 0;
        await player.play();
        const capture = (player as HTMLVideoElement & { captureStream?: () => MediaStream }).captureStream;
        if (!capture) throw new Error("Dùng Chrome/Edge để phát lại video vào model.");
        media = capture.call(player);
        if (!media.getVideoTracks().length) throw new Error("Video chưa có hình để capture. Hãy thử lại.");
      }
      wallStart.current = performance.now();
      capturing.current = true; setActive(true);
      await player.play();
      const width = player.videoWidth, height = player.videoHeight;
      if (!width || !height) throw new Error("Video chưa có kích thước. Hãy thử lại.");
      const rotated = Math.abs(rotation) === 90;
      const outWidth = rotated ? height : width, outHeight = rotated ? width : height;
      const scale = Math.min(1, maxSize / Math.max(outWidth, outHeight));
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(2, Math.round(outWidth * scale / 2) * 2);
      canvas.height = Math.max(2, Math.round(outHeight * scale / 2) * 2);
      const context = canvas.getContext("2d");
      if (!context) throw new Error("Không thể chuẩn bị khung hình video.");
      const draw = () => {
        if (!capturing.current || session !== run.current) return;
        context.save(); context.translate(canvas.width / 2, canvas.height / 2);
        context.rotate(rotation * Math.PI / 180);
        context.drawImage(player, -width * scale / 2, -height * scale / 2, width * scale, height * scale);
        context.restore(); drawing.current = requestAnimationFrame(draw);
      };
      draw();
      const output = canvas.captureStream(30);
      stream.current = media;
      recordBuffer(output, session, 0);
      setMessage("Đang chạy API thật; mỗi snapshot giữ cùng điểm bắt đầu trong một buffer.");
    } catch (error) {
      capturing.current = false; setActive(false);
      stream.current?.getTracks().forEach((track) => track.stop());
      setMessage(error instanceof Error ? error.message : String(error));
    }
  };

  const clear = () => {
    run.current++; capturing.current = false; queue.current = []; controller.current?.abort();
    (recording.current as (MediaRecorder & { finish?: () => void }) | null)?.finish?.();
    stream.current?.getTracks().forEach((track) => track.stop()); video.current?.pause();
    if (drawing.current !== null) cancelAnimationFrame(drawing.current);
    engines.current.clear(); setActive(false); setDraft(""); setRows([]); evidence.current = [];
    text.current = ""; setAssembled(""); setHistory([]); setMessage("Đã xóa và vô hiệu hóa kết quả của phiên cũ.");
  };

  const download = () => {
    const blob = new Blob([JSON.stringify({ source: sourceName, model: sessionModel.current,
      feature_compatibility: "FEATURE_PARITY_NOT_VERIFIED", results: evidence.current, assembled: text.current }, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob); const a = document.createElement("a"); a.href = url; a.download = "live-demo-evidence.json"; a.click(); URL.revokeObjectURL(url);
  };

  return <main className="live-demo-shell">
    <header className="demo-top"><a href="/">FSboard / Clip & camera</a><span>LIVE LAB · THỬ NGHIỆM</span><span className="demo-api">{models.length ? `API sẵn sàng · ${models.join(", ")}` : "Đang kiểm tra API"}</span></header>
    <div className="demo-title"><div><p className="demo-eyebrow">Từ chuyển động đến bản nháp</p><h1>Đánh vần liên tục.<br />Xem chữ dần xuất hiện.</h1><p>Phát video hoặc mở webcam một lần. Model cập nhật bản nháp; phần ổn định tự ghép vào văn bản.</p></div><div className="demo-session"><i className={active ? "on" : ""} />{active ? "Đang nhận hình" : busy ? "Đang xử lý phần cuối" : "Sẵn sàng thử"}<strong>{elapsed.toFixed(1)}s</strong></div></div>
    <div className="demo-grid"><section className="demo-card"><div className="demo-card-title"><h2>01 / Nguồn video</h2><span>Video local · không thu âm</span></div>
      <video ref={video} src={source} muted playsInline controls={!active} onEnded={stop} onPause={() => { if (capturing.current) stop(); }} />
      <p className="demo-source">{sourceName}</p>
      <div className="demo-form"><label>Model<select value={model} disabled={active || busy} onChange={(e) => setModel(e.target.value)}>{models.map((m) => <option key={m} value={m}>{m === "openfs" ? "OpenFS · 42D" : "BiGRU-CTC · 126D"}</option>)}</select></label><label>Video của bạn<input type="file" accept="video/mp4,video/webm" disabled={active || busy} onChange={(e) => {
        const file = e.target.files?.[0]; if (!file) return;
        if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
        objectUrl.current = URL.createObjectURL(file); setSource(objectUrl.current); setSourceName(file.name); setRotation(0);
        if (video.current) video.current.srcObject = null;
      }} /></label></div>
      <div className="demo-form"><label>Xoay khung hình<select value={rotation} disabled={active || busy} onChange={(e) => setRotation(Number(e.target.value))}><option value={0}>Không xoay</option><option value={-90}>90° ngược chiều kim đồng hồ</option><option value={90}>90° cùng chiều kim đồng hồ</option><option value={180}>180°</option></select></label><label>Cạnh dài tối đa<select value={maxSize} disabled={active || busy} onChange={(e) => setMaxSize(Number(e.target.value))}><option value={720}>720 px · thử nghiệm</option><option value={1080}>1080 px · thử nghiệm</option><option value={4096}>Giữ kích thước gốc</option></select></label></div>
      <label className="demo-check"><input type="checkbox" checked={llm} disabled={active || busy} onChange={(e) => setLlm(e.target.checked)} />Dùng LLM sửa phần đã ổn định (gửi văn bản qua OpenRouter)</label>
      <div className="demo-actions"><button className="button button-primary" disabled={!models.length || active || busy} onClick={() => void start()}>Bắt đầu với video</button><button className="button button-secondary" disabled={!models.length || active || busy} onClick={() => void start(true)}>Mở webcam</button><button className="button button-secondary" disabled={!active} onClick={stop}>Dừng</button></div>
      <p className="demo-note">Đây là tái giải mã buffer, chưa phải model streaming causal. Không dịch câu ASL tự nhiên. Model yếu có thể trả bản nháp sai dù tìm thấy tay.</p>
    </section><section className="demo-card demo-output"><div className="demo-card-title"><h2>02 / Chữ đang xuất hiện</h2><span>{busy ? "Model đang xử lý…" : "Bản nháp"}</span></div>
      <p role="status" aria-atomic="true" className="demo-status">{message}</p>
      <label htmlFor="demo-draft">Đuôi chưa ổn định · có thể sửa</label><textarea id="demo-draft" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Kết quả thật từ model sẽ hiện tại đây…" />
      <button className="text-button" disabled={!draft.trim() || active || busy} onClick={() => { append(draft); setDraft(""); setMessage("Đã ghép bản nháp do bạn duyệt."); }}>Giữ phần này sau khi xem lại</button>
      <div className="demo-card-title"><h2>03 / Văn bản đã ghép</h2><span>Tự ghép phần ổn định · vẫn cần xem lại</span></div>
      <label className="sr-only" htmlFor="demo-assembled">Sửa văn bản đã ghép</label><textarea id="demo-assembled" className="demo-assembled" value={assembled} onChange={(e) => { text.current = e.target.value; setAssembled(e.target.value); setHistory([]); }} placeholder="Phần đầu ổn định qua nhiều lần nhận dạng sẽ tự xuất hiện…" />
      <div className="demo-actions"><button className="button button-secondary" disabled={!history.length} onClick={() => { const last = history.at(-1)!; text.current = last; setAssembled(last); setHistory(history.slice(0, -1)); }}>Undo</button><button className="button button-secondary" onClick={clear}>Clear & dừng phiên</button><button className="button button-secondary" disabled={!rows.length} onClick={download}>Tải kết quả JSON</button></div>
      <p className="coordinate-warning">FEATURE_PARITY_NOT_VERIFIED · Ổn định qua cửa sổ không đồng nghĩa nhận dạng đúng.</p>
    </section></div>
    <section className="demo-card demo-evidence"><div className="demo-card-title"><h2>Lịch sử nhận dạng thực tế</h2><span>Không dùng mock · chỉ nguyên từ mới được tự ghép</span></div>
      {!rows.length ? <p>Chưa có kết quả. Bắt đầu video để xem thời điểm, output gốc và độ trễ của từng snapshot.</p> : <div className="demo-table-wrap"><table><thead><tr><th>Ngữ cảnh</th><th>Raw model output</th><th>Features / tay</th><th>API</th><th>Xử lý</th></tr></thead><tbody>{rows.map((row) => <tr key={row.id}><td>{row.origin.toFixed(1)}–{row.end.toFixed(1)}s</td><td>{row.text || "∅"}</td><td>({row.shape?.join(", ")}) · {Number.isFinite(row.rate) && row.rate >= 0 && row.rate <= 1 ? `${Math.round(row.rate * 100)}%` : "tỷ lệ tay không hợp lệ"}</td><td>{Math.round(row.ms)} ms</td><td>{row.note}</td></tr>)}</tbody></table></div>}
    </section>
  </main>;
}
