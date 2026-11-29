"""Điều phối DGS sentence segmentation và Uni-Sign translation qua worker riêng."""
from __future__ import annotations

import collections
import itertools
import json
import logging
import os
import queue
import subprocess
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any


LOGGER = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[3]
_EOF = object()


def _env_flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off", ""}


class _WarmWorker:
    """A long-lived worker process that keeps one model loaded between requests.

    Speaks the line-delimited JSON protocol in ``scripts/_worker_protocol.py``. If the
    process dies or a request times out, the process is killed and restarted lazily on
    the next request.
    """

    def __init__(self, name: str, command: list[str], *, env: dict[str, str], start_timeout: float) -> None:
        self.name = name
        self.command = command
        self.env = env
        self.start_timeout = start_timeout
        self.ready_info: dict[str, Any] | None = None
        self._process: subprocess.Popen[str] | None = None
        self._messages: queue.Queue[Any] = queue.Queue()
        self._stderr_tail: collections.deque[str] = collections.deque(maxlen=60)
        self._lock = threading.Lock()
        self._ids = itertools.count(1)

    @property
    def alive(self) -> bool:
        return self._process is not None and self._process.poll() is None and self.ready_info is not None

    def _read_stdout(self, process: subprocess.Popen[str], messages: queue.Queue[Any]) -> None:
        assert process.stdout is not None
        for line in process.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                messages.put(json.loads(line))
            except json.JSONDecodeError:
                LOGGER.debug("%s worker stdout: %s", self.name, line)
        messages.put(_EOF)

    def _read_stderr(self, process: subprocess.Popen[str]) -> None:
        assert process.stderr is not None
        for line in process.stderr:
            line = line.rstrip()
            if line:
                self._stderr_tail.append(line)
                LOGGER.debug("%s worker: %s", self.name, line)

    def _start_locked(self) -> None:
        self._kill_locked()
        self._messages = queue.Queue()
        self._stderr_tail.clear()
        LOGGER.info("Starting warm %s worker", self.name)
        process = subprocess.Popen(
            self.command,
            cwd=PROJECT_ROOT,
            env=self.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        self._process = process
        threading.Thread(target=self._read_stdout, args=(process, self._messages), daemon=True).start()
        threading.Thread(target=self._read_stderr, args=(process,), daemon=True).start()
        message = self._next_message(self.start_timeout, "start")
        if message.get("event") != "ready":
            self._kill_locked()
            raise ContinuousAslPipelineError(f"{self.name} worker sent an unexpected first message.")
        self.ready_info = {key: value for key, value in message.items() if key != "event"}
        LOGGER.info("Warm %s worker ready: %s", self.name, self.ready_info)

    def _next_message(self, timeout: float, stage: str) -> dict[str, Any]:
        try:
            message = self._messages.get(timeout=timeout)
        except queue.Empty:
            self._kill_locked()
            raise ContinuousAslPipelineError(f"{self.name} worker timed out during {stage}.") from None
        if message is _EOF:
            tail = "\n".join(self._stderr_tail)
            LOGGER.error("%s worker exited during %s:\n%s", self.name, stage, tail)
            self._kill_locked()
            raise ContinuousAslPipelineError(f"{self.name} worker stopped unexpectedly. Check the backend log.")
        return message

    def _kill_locked(self) -> None:
        process, self._process = self._process, None
        self.ready_info = None
        if process is not None and process.poll() is None:
            process.kill()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                LOGGER.warning("%s worker did not exit after kill", self.name)

    def ensure_started(self) -> None:
        with self._lock:
            if not self.alive:
                self._start_locked()

    def request(self, payload: dict[str, Any], *, timeout: float) -> dict[str, Any]:
        with self._lock:
            if not self.alive:
                self._start_locked()
            assert self._process is not None and self._process.stdin is not None
            request_id = next(self._ids)
            try:
                self._process.stdin.write(json.dumps({**payload, "id": request_id}, ensure_ascii=False) + "\n")
                self._process.stdin.flush()
            except OSError as exc:
                self._kill_locked()
                raise ContinuousAslPipelineError(f"{self.name} worker is not accepting requests.") from exc
            while True:
                message = self._next_message(timeout, str(payload.get("cmd")))
                if message.get("id") == request_id:
                    break
                LOGGER.warning("%s worker sent an unmatched message: %s", self.name, message)
        if not message.get("ok"):
            error = str(message.get("error") or "worker error")
            if message.get("input_error"):
                raise ValueError(error)
            LOGGER.error("%s worker failed: %s", self.name, error)
            raise ContinuousAslPipelineError(f"{self.name} worker failed: {error}")
        return message.get("result") or {}

    def close(self) -> None:
        with self._lock:
            process = self._process
            if process is not None and process.poll() is None and process.stdin is not None:
                try:
                    process.stdin.close()
                    process.wait(timeout=15)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            self._kill_locked()


def _path_setting(
    explicit: str | Path | None,
    env_name: str,
    default: str | Path,
    project_root: Path,
) -> Path:
    value = explicit or os.environ.get(env_name) or default
    path = Path(value).expanduser()
    return path if path.is_absolute() else project_root / path


@dataclass(frozen=True)
class ContinuousAslResult:
    status: str
    prediction: str
    raw_prediction: str
    model_version: str
    device: str
    input_duration_seconds: float
    input_fps: float
    input_width: int
    input_height: int
    input_frames: int
    segment_count: int
    segments: list[dict[str, Any]]
    processing_time_ms: float
    latency_ms: float
    stage_timings_ms: dict[str, float]
    note: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "prediction": self.prediction,
            "raw_prediction": self.raw_prediction,
            "model_version": self.model_version,
            "device": self.device,
            "input_duration_seconds": self.input_duration_seconds,
            "input_fps": self.input_fps,
            "input_width": self.input_width,
            "input_height": self.input_height,
            "input_frames": self.input_frames,
            "segment_count": self.segment_count,
            "segments": self.segments,
            "processing_time_ms": self.processing_time_ms,
            "latency_ms": self.latency_ms,
            "stage_timings_ms": self.stage_timings_ms,
            "note": self.note,
        }


class ContinuousAslPipelineError(RuntimeError):
    """Worker process failed or returned invalid output."""


class ContinuousAslService:
    """Small interface for full-video segmentation followed by sentence translation."""

    def __init__(
        self,
        *,
        project_root: str | Path = PROJECT_ROOT,
        dgs_runtime_python: str | Path | None = None,
        dgs_checkpoint: str | Path | None = None,
        unisign_runtime_python: str | Path | None = None,
        unisign_root: str | Path | None = None,
        unisign_checkpoint: str | Path | None = None,
        max_duration_seconds: float = 120.0,
        max_pixels: int = 16_777_216,
        timeout_seconds: float = 1800.0,
        warm_workers: bool | None = None,
        worker_start_timeout_seconds: float = 600.0,
    ) -> None:
        root = Path(project_root).resolve()
        sibling = root.parent
        self.config_path = root / "configs" / "continuous_asl.json"
        self.segmenter_worker = root / "scripts" / "segment_continuous_asl.py"
        self.translator_worker = root / "scripts" / "translate_continuous_segments_unisign.py"
        self.dgs_checkpoint = _path_setting(
            dgs_checkpoint,
            "FSBOARD_DGS_SEGMENTER_CHECKPOINT",
            sibling / "finetune_how2sign_dgs_100" / "checkpoints" / "dgs_asl_1100_warmstart_run_011",
            root,
        )
        fallback_dgs_python = Path(r"D:\how2sign_dgs_finetune_100_runtime\venv\Scripts\python.exe")
        local_dgs_python = root / ".venv-p4" / "Scripts" / "python.exe"
        self.dgs_runtime_python = _path_setting(
            dgs_runtime_python,
            "FSBOARD_DGS_RUNTIME_PYTHON",
            fallback_dgs_python if fallback_dgs_python.is_file() else local_dgs_python,
            root,
        )

        default_unisign_root = root / "test_assets" / "model_tests" / "unisign"
        self.unisign_root = _path_setting(
            unisign_root, "FSBOARD_UNISIGN_ROOT", default_unisign_root, root
        )
        self.unisign_runtime_python = _path_setting(
            unisign_runtime_python,
            "FSBOARD_UNISIGN_RUNTIME_PYTHON",
            self.unisign_root / ".venv" / "Scripts" / "python.exe",
            root,
        )
        self.unisign_checkpoint = _path_setting(
            unisign_checkpoint,
            "FSBOARD_UNISIGN_CHECKPOINT",
            self.unisign_root / "weights" / "how2sign_pose_only_slt.pth",
            root,
        )
        self.max_duration_seconds = float(max_duration_seconds)
        self.max_pixels = int(max_pixels)
        self.timeout_seconds = float(timeout_seconds)
        self.pose_device = os.environ.get("FSBOARD_UNISIGN_POSE_DEVICE", "cuda").strip().lower() or "cuda"
        # The Windows setup vendors an ONNX Runtime GPU build under <unisign>/ort-gpu; Linux and
        # Docker install onnxruntime-gpu into the Uni-Sign runtime instead.
        self.vendored_ort = _env_flag("FSBOARD_UNISIGN_VENDORED_ORT", os.name == "nt")
        # Warm mode keeps both models loaded in long-lived workers and runs DGS pose
        # extraction in parallel with RTMPose. Set FSBOARD_CONTINUOUS_WARM=0 to use the
        # original one-process-per-request path.
        self.warm_workers = _env_flag("FSBOARD_CONTINUOUS_WARM", True) if warm_workers is None else warm_workers
        self.worker_start_timeout_seconds = float(worker_start_timeout_seconds)
        # Run DGS (Holistic) and RTMPose pose extraction at the same time. Both are partly
        # CPU-bound, so on some machines sequential is faster; measure before changing.
        self.parallel_pose = _env_flag("FSBOARD_CONTINUOUS_PARALLEL", True)
        self._warm_state = "not_started"
        self._warm_error: str | None = None
        self._warm_lock = threading.Lock()
        self._job_lock = threading.Lock()
        self._dgs_worker: _WarmWorker | None = None
        self._unisign_worker: _WarmWorker | None = None

    def _worker_env(self) -> dict[str, str]:
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        return env

    def _workers(self) -> tuple[_WarmWorker, _WarmWorker]:
        with self._warm_lock:
            if self._dgs_worker is None or self._unisign_worker is None:
                env = self._worker_env()
                self._dgs_worker = _WarmWorker(
                    "DGS segmenter",
                    [
                        str(self.dgs_runtime_python), str(self.segmenter_worker), "--serve",
                        "--checkpoint", str(self.dgs_checkpoint),
                        "--config", str(self.config_path),
                    ],
                    env=env,
                    start_timeout=self.worker_start_timeout_seconds,
                )
                self._unisign_worker = _WarmWorker(
                    "Uni-Sign translator",
                    [
                        str(self.unisign_runtime_python), str(self.translator_worker), "--serve",
                        "--unisign-root", str(self.unisign_root),
                        "--checkpoint", str(self.unisign_checkpoint),
                        "--pose-device", self.pose_device,
                    ],
                    env=env,
                    start_timeout=self.worker_start_timeout_seconds,
                )
            return self._dgs_worker, self._unisign_worker

    def warm_up(self) -> None:
        """Start both workers (in parallel) so the first request does not pay model loading."""
        if not self.warm_workers or not self.health_info()["configured"]:
            return
        self._warm_state = "starting"
        self._warm_error = None
        dgs, unisign = self._workers()
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(dgs.ensure_started), pool.submit(unisign.ensure_started)]
                for future in futures:
                    future.result()
        except Exception as exc:  # noqa: BLE001 - reported through /health, retried per request
            self._warm_state = "failed"
            self._warm_error = str(exc)
            LOGGER.exception("Continuous ASL warm-up failed; workers will retry on the next request")
            return
        self._warm_state = "ready"

    def start_warm_up_in_background(self) -> None:
        if self.warm_workers and self.health_info()["configured"]:
            threading.Thread(target=self.warm_up, name="continuous-asl-warm-up", daemon=True).start()

    def close(self) -> None:
        for worker in (self._dgs_worker, self._unisign_worker):
            if worker is not None:
                worker.close()

    def health_info(self) -> dict[str, Any]:
        blockers = []
        for path, label in (
            (self.config_path, "continuous ASL configuration"),
            (self.segmenter_worker, "DGS segmenter worker"),
            (self.translator_worker, "Uni-Sign worker"),
            (self.dgs_runtime_python, "DGS Python runtime"),
            (self.dgs_checkpoint / "model.safetensors", "fine-tuned DGS checkpoint"),
            (self.unisign_runtime_python, "Uni-Sign Python runtime"),
            (self.unisign_root / "source" / "models.py", "Uni-Sign source"),
            (self.unisign_checkpoint, "Uni-Sign checkpoint"),
            *(
                [(self.unisign_root / "ort-gpu" / "onnxruntime" / "__init__.py", "ONNX Runtime GPU package")]
                if self.vendored_ort
                else []
            ),
        ):
            if not path.is_file():
                blockers.append(f"{label} is missing")
        workers = (self._dgs_worker, self._unisign_worker)
        loaded = self.warm_workers and all(worker is not None and worker.alive for worker in workers)
        return {
            "configured": not blockers,
            "loaded": loaded,
            "mode": "warm" if self.warm_workers else "per_request",
            "warm_state": self._warm_state if self.warm_workers else "disabled",
            "warm_error": self._warm_error,
            "pipeline": "How2Sign DGS segmenter → Uni-Sign How2Sign pose-only",
            # "auto" resolves inside the worker; report what it actually chose once it is up.
            "pose_device": (
                str((self._unisign_worker.ready_info or {}).get("pose_device", self.pose_device))
                if self._unisign_worker is not None and self._unisign_worker.alive
                else self.pose_device
            ),
            "blockers": blockers,
            "note": (
                "Models stay loaded in isolated workers; DGS and RTMPose pose extraction run in parallel."
                if self.warm_workers
                else "Models load in isolated workers when a video is submitted."
            ),
        }

    def _run_worker(self, command: list[str], *, env: dict[str, str], stage: str) -> None:
        try:
            completed = subprocess.run(
                command,
                cwd=PROJECT_ROOT,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ContinuousAslPipelineError(f"{stage} vượt quá thời gian chờ inference.") from exc
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "worker exited without a message")[-4000:]
            LOGGER.error(
                "Continuous ASL %s failed (worker exit code %s): %s",
                stage,
                completed.returncode,
                detail,
            )
            input_error = next(
                (line.partition("INPUT_ERROR:")[2].strip() for line in detail.splitlines() if "INPUT_ERROR:" in line),
                None,
            )
            if input_error:
                raise ValueError(input_error)
            raise ContinuousAslPipelineError(f"{stage} thất bại. Xem log backend để biết chi tiết.")

    def predict_path(self, path: str | Path) -> ContinuousAslResult:
        if not self.health_info()["configured"]:
            raise ContinuousAslPipelineError("Chưa cấu hình đủ runtime/checkpoint cho pipeline ASL liên tục.")
        video = Path(path).resolve()
        if not video.is_file():
            raise FileNotFoundError(video)
        if self.warm_workers:
            with self._job_lock:
                return self._predict_warm(video)
        return self._predict_per_request(video)

    def _predict_warm(self, video: Path) -> ContinuousAslResult:
        dgs, unisign = self._workers()
        overall_started = time.perf_counter()
        key = uuid.uuid4().hex

        def run_segmenter() -> tuple[dict[str, Any], float]:
            started = time.perf_counter()
            result = dgs.request(
                {
                    "cmd": "segment",
                    "video": str(video),
                    "max_duration_seconds": self.max_duration_seconds,
                    "max_pixels": self.max_pixels,
                },
                timeout=self.timeout_seconds,
            )
            return result, (time.perf_counter() - started) * 1000

        def run_pose() -> tuple[dict[str, Any], float]:
            started = time.perf_counter()
            result = unisign.request({"cmd": "pose", "video": str(video), "key": key}, timeout=self.timeout_seconds)
            return result, (time.perf_counter() - started) * 1000

        # DGS (MediaPipe Holistic) and RTMPose read the same video independently, so they
        # can run at the same time. Translation needs both.
        if not self.parallel_pose:
            segmentation, segment_wall_ms = run_segmenter()
            _pose_summary, pose_wall_ms = run_pose()
        else:
            with ThreadPoolExecutor(max_workers=2) as pool:
                segment_future = pool.submit(run_segmenter)
                pose_future = pool.submit(run_pose)
                try:
                    segmentation, segment_wall_ms = segment_future.result()
                except BaseException:
                    try:
                        pose_future.result()
                        unisign.request({"cmd": "discard", "key": key}, timeout=60)
                    except Exception:  # noqa: BLE001 - the segmenter error is the one to report
                        pass
                    raise
                _pose_summary, pose_wall_ms = pose_future.result()
        pose_stage_wall_ms = (time.perf_counter() - overall_started) * 1000

        translation_started = time.perf_counter()
        translation = unisign.request(
            {"cmd": "translate", "key": key, "video": str(video), "segments": segmentation},
            timeout=self.timeout_seconds,
        )
        translation_wall_ms = (time.perf_counter() - translation_started) * 1000
        self._warm_state = "ready"
        total_ms = (time.perf_counter() - overall_started) * 1000
        return self._build_result(
            segmentation,
            translation,
            total_ms,
            {
                "dgs_media_pipe_and_segmentation": round(segment_wall_ms, 3),
                "unisign_rtmpose": round(pose_wall_ms, 3),
                ("parallel_pose_stage" if self.parallel_pose else "sequential_pose_stage"): round(pose_stage_wall_ms, 3),
                "unisign_translation": round(translation_wall_ms, 3),
            },
        )

    def _predict_per_request(self, video: Path) -> ContinuousAslResult:
        overall_started = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix="fsboard-continuous-asl-") as work_dir:
            work = Path(work_dir)
            segments_path = work / "segments.json"
            translation_path = work / "translation.json"
            base_env = os.environ.copy()
            base_env["PYTHONIOENCODING"] = "utf-8"

            segment_started = time.perf_counter()
            self._run_worker(
                [
                    str(self.dgs_runtime_python), str(self.segmenter_worker),
                    "--video", str(video),
                    "--checkpoint", str(self.dgs_checkpoint),
                    "--config", str(self.config_path),
                    "--output", str(segments_path),
                    "--max-duration-seconds", str(self.max_duration_seconds),
                    "--max-pixels", str(self.max_pixels),
                ],
                env=base_env,
                stage="DGS sentence segmentation",
            )
            segment_wall_ms = (time.perf_counter() - segment_started) * 1000
            segmentation = json.loads(segments_path.read_text(encoding="utf-8"))

            translation_started = time.perf_counter()
            self._run_worker(
                [
                    str(self.unisign_runtime_python), str(self.translator_worker),
                    "--video", str(video),
                    "--segments", str(segments_path),
                    "--unisign-root", str(self.unisign_root),
                    "--checkpoint", str(self.unisign_checkpoint),
                    "--output", str(translation_path),
                    "--pose-device", self.pose_device,
                ],
                env=base_env,
                stage="Uni-Sign sentence translation",
            )
            translation_wall_ms = (time.perf_counter() - translation_started) * 1000
            translation = json.loads(translation_path.read_text(encoding="utf-8"))

        total_ms = (time.perf_counter() - overall_started) * 1000
        return self._build_result(
            segmentation,
            translation,
            total_ms,
            {
                "dgs_media_pipe_and_segmentation": round(segment_wall_ms, 3),
                "unisign_rtmpose_and_translation": round(translation_wall_ms, 3),
            },
        )

    def _build_result(
        self,
        segmentation: dict[str, Any],
        translation: dict[str, Any],
        total_ms: float,
        stage_timings: dict[str, float],
    ) -> ContinuousAslResult:
        if not translation.get("strict_load"):
            raise ContinuousAslPipelineError("Uni-Sign checkpoint chưa được strict-load.")
        duration = float(segmentation["duration_seconds"])
        fps = float(segmentation["fps"])
        width = int(segmentation["width"])
        height = int(segmentation["height"])
        frame_count = int(segmentation["frame_count"])
        segments = translation.get("segments") or []
        if int(translation.get("frame_count", -1)) != frame_count:
            raise ContinuousAslPipelineError("Pose Uni-Sign và segmenter không khớp số frame video.")
        if len(segments) != int(segmentation["predicted_sentence_count"]):
            raise ContinuousAslPipelineError("Số đoạn dịch không khớp số đoạn segmenter dự đoán.")
        prediction = str(translation.get("prediction", ""))
        return ContinuousAslResult(
            status="success",
            prediction=prediction,
            raw_prediction=prediction,
            model_version="dgs_how2sign_run_011_countprior+unisign_how2sign_pose_only",
            device=f"DGS:{segmentation.get('device', 'unknown')} · Uni-Sign:{translation.get('device', 'unknown')} · RTMPose:{translation.get('pose_device', 'unknown')}",
            input_duration_seconds=duration,
            input_fps=fps,
            input_width=width,
            input_height=height,
            input_frames=frame_count,
            segment_count=len(segments),
            segments=segments,
            processing_time_ms=round(total_ms, 3),
            latency_ms=round(total_ms, 3),
            stage_timings_ms={**stage_timings, "backend_processing_total": round(total_ms, 3)},
            note=(
                "Experimental full-video ASL translation: run11 predicts sentence count/boundaries, "
                "then Uni-Sign translates each segment. Edit and review the draft. Segment boundaries "
                "are not ASL ground truth; this full-clip method is not the live webcam mode."
            ),
        )
