"""FastAPI wrapper around the shared local video-to-text service."""

from __future__ import annotations

import importlib.util
import logging
import os
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Callable, Sequence

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from starlette.middleware.cors import CORSMiddleware

from fingerspelling.inference import Predictor, VideoInferenceService
from fingerspelling.inference.continuous_asl_service import (
    ContinuousAslPipelineError,
    ContinuousAslService,
)
from fingerspelling.inference.openrouter_corrector import (
    OpenRouterCorrector,
    load_environment_file,
)
from fingerspelling.inference.openrouter_video_reviewer import OpenRouterVideoReviewer
from fingerspelling.inference.settings import load_inference_settings
from fingerspelling.video import video_to_features


LOGGER = logging.getLogger(__name__)


class PredictResponse(BaseModel):
    prediction: str
    raw_prediction: str | None = None
    correction_applied: bool = False
    correction_status: str = "disabled"
    correction_model: str | None = None
    status: str
    needs_review: bool | None = None
    processing_time_ms: float
    latency_ms: float
    model_version: str
    device: str
    input_duration_seconds: float
    input_fps: float
    input_width: int
    input_height: int
    input_frames: int
    landmark_frames: int
    hand_detection_rate: float
    selected_hand: str
    feature_dim: int
    feature_shape: list[int]
    preprocessing_pipeline: str
    coordinate_adapter: str
    coordinate_compatibility_verified: bool
    stage_timings_ms: dict[str, float]
    upload_size_bytes: int
    note: str


class ContinuousSegmentResponse(BaseModel):
    index: int
    start_frame: int
    end_frame_exclusive: int
    start_seconds: float
    end_seconds: float
    frame_count: int
    sampled_frame_count: int
    translation: str
    boundary_score: float | None = None
    raw_translation: str | None = None
    video_review_decision: str | None = None
    video_review_status: str | None = None
    video_review_suggestion: str | None = None
    video_review_reason: str | None = None
    video_review_latency_ms: float | None = None


class ContinuousTranslationResponse(BaseModel):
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
    segments: list[ContinuousSegmentResponse]
    video_review_enabled: bool = False
    video_review_status: str = "not_requested"
    video_review_model: str | None = None
    video_review_suggestion_count: int = 0
    video_review_completed_count: int = 0
    video_review_error_count: int = 0
    video_review_cost_usd: float | None = None
    video_review_processing_time_ms: float | None = None
    processing_time_ms: float
    latency_ms: float
    stage_timings_ms: dict[str, float]
    note: str


class APIError(BaseModel):
    status: str = "error"
    message: str
    details: Any | None = None


class CorrectTextRequest(BaseModel):
    text: str


def _configured_origins(origins: Sequence[str] | None = None) -> list[str]:
    if origins is not None:
        return [origin.strip() for origin in origins if origin.strip()]
    raw = os.environ.get(
        "FSBOARD_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def create_app(
    *,
    checkpoint_path: str | Path | None = None,
    hand_model_path: str | Path | None = None,
    device: str | None = None,
    max_duration_seconds: float | None = None,
    max_upload_bytes: int | None = None,
    max_pixels: int | None = None,
    predictor: Any | None = None,
    video_processor: Callable[..., Any] = video_to_features,
    coordinate_adapter: str | None = None,
    cors_origins: Sequence[str] | None = None,
    openfs_source_path: str | Path | None = None,
    openfs_checkpoint_path: str | Path | None = None,
) -> FastAPI:
    settings = load_inference_settings(
        overrides={
            "checkpoint": checkpoint_path,
            "hand_model": hand_model_path,
            "device": device,
            "max_duration_seconds": max_duration_seconds,
            "max_upload_bytes": max_upload_bytes,
            "max_pixels": max_pixels,
            "coordinate_adapter": coordinate_adapter,
        }
    )
    resolved_checkpoint = settings.checkpoint
    resolved_hand_model = settings.hand_model
    resolved_adapter = settings.coordinate_adapter
    project_root = Path.cwd()
    load_environment_file(project_root / ".env")
    resolved_openfs_source = Path(
        openfs_source_path
        or os.environ.get(
            "FSBOARD_OPENFS_SOURCE",
            project_root / "test_assets" / "model_tests" / "openfs" / "source",
        )
    )
    resolved_openfs_checkpoint = Path(
        openfs_checkpoint_path
        or os.environ.get(
            "FSBOARD_OPENFS_CHECKPOINT",
            project_root
            / "test_assets"
            / "model_tests"
            / "openfs"
            / "weights"
            / "recognizer_fsboard"
            / "best_model.pth",
        )
    )
    openfs_enabled = os.environ.get("FSBOARD_OPENFS_ENABLED", "1").strip().lower() not in {
        "0",
        "false",
        "no",
    }
    text_corrector = OpenRouterCorrector.from_environment()
    video_reviewer = OpenRouterVideoReviewer.from_environment()
    if predictor is not None:
        initial_service = VideoInferenceService(
            predictor,
            resolved_hand_model,
            coordinate_adapter=resolved_adapter,
            max_duration_seconds=settings.max_duration_seconds,
            max_upload_bytes=settings.max_upload_bytes,
            max_pixels=settings.max_pixels,
            video_processor=video_processor,
        )
    else:
        initial_service = None
    continuous_asl_service = ContinuousAslService(
        project_root=project_root,
        max_duration_seconds=settings.max_duration_seconds,
        max_pixels=settings.max_pixels,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if app.state.service is None:
            loaded = Predictor.from_checkpoint(resolved_checkpoint, device=settings.device)
            app.state.service = VideoInferenceService(
                loaded,
                resolved_hand_model,
                coordinate_adapter=resolved_adapter,
                max_duration_seconds=settings.max_duration_seconds,
                max_upload_bytes=settings.max_upload_bytes,
                max_pixels=settings.max_pixels,
                video_processor=video_processor,
            )
        if not openfs_enabled:
            app.state.openfs_blocker = "disabled by FSBOARD_OPENFS_ENABLED"
        elif not resolved_openfs_source.is_dir():
            app.state.openfs_blocker = "OpenFS source folder is missing"
        elif not resolved_openfs_checkpoint.is_file():
            app.state.openfs_blocker = "OpenFS checkpoint is missing"
        else:
            try:
                from fingerspelling.inference.openfs_service import OpenFSInferenceService

                app.state.openfs_service = OpenFSInferenceService(
                    resolved_openfs_source,
                    resolved_openfs_checkpoint,
                    max_duration_seconds=settings.max_duration_seconds,
                    max_upload_bytes=settings.max_upload_bytes,
                    max_pixels=settings.max_pixels,
                )
            except Exception as exc:
                LOGGER.exception("OpenFS is unavailable; keeping the BiGRU baseline online")
                app.state.openfs_blocker = (
                    f"OpenFS failed to initialize ({type(exc).__name__}); see the backend log"
                )
        warm_on_start = os.environ.get("FSBOARD_CONTINUOUS_WARM_ON_START", "1").strip().lower() not in {
            "0",
            "false",
            "no",
        }
        if warm_on_start:
            # Load DGS and Uni-Sign in the background so the API is available immediately.
            app.state.continuous_asl_service.start_warm_up_in_background()
        try:
            yield
        finally:
            app.state.continuous_asl_service.close()

    app = FastAPI(
        title="FSboard Fingerspelling Inference",
        version="0.2.0",
        lifespan=lifespan,
        responses={
            400: {"model": APIError},
            413: {"model": APIError},
            415: {"model": APIError},
            422: {"model": APIError},
            503: {"model": APIError},
        },
    )
    app.state.service = initial_service
    app.state.openfs_service = None
    app.state.openfs_blocker = None
    app.state.continuous_asl_service = continuous_asl_service
    app.state.text_corrector = text_corrector
    app.state.video_reviewer = video_reviewer
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_configured_origins(cors_origins),
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
        allow_credentials=False,
    )

    @app.exception_handler(HTTPException)
    async def handle_http_error(_request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(APIError(message=str(exc.detail))),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=jsonable_encoder(
                APIError(message="Request validation failed.", details=exc.errors())
            ),
        )

    @app.middleware("http")
    async def enforce_content_length(request: Request, call_next):
        if request.url.path in {"/predict", "/continuous-translate"}:
            content_length = request.headers.get("content-length")
            if content_length is not None:
                try:
                    declared = int(content_length)
                except ValueError:
                    return _json_error(400, "invalid Content-Length header")
                # Permit multipart headers around the bounded video payload.
                if declared > settings.max_upload_bytes + 1_048_576:
                    return _json_error(413, "request exceeds the configured upload limit")
        return await call_next(request)

    @app.get("/health")
    async def health() -> dict[str, Any]:
        service = app.state.service
        blockers = []
        if service is None:
            blockers.append("checkpoint is not loaded")
        else:
            if not service.hand_model_path.is_file():
                blockers.append(f"HandLandmarker model missing: {service.hand_model_path}")
            for module_name, package_name in (
                ("cv2", "opencv-python"),
                ("mediapipe", "mediapipe"),
            ):
                if importlib.util.find_spec(module_name) is None:
                    blockers.append(f"install optional dependency {package_name}")
        ready = service is not None and not blockers
        return {
            "status": "ok" if ready else "not_ready",
            "model_loaded": service is not None,
            "video_inference_ready": ready,
            "available_models": [
                *(["bigru"] if service is not None else []),
                *(["openfs"] if app.state.openfs_service is not None else []),
                *(["continuous_asl"] if app.state.continuous_asl_service.health_info()["configured"] else []),
            ],
            "continuous_asl": app.state.continuous_asl_service.health_info(),
            "openfs": {
                "loaded": app.state.openfs_service is not None,
                "blocker": None if app.state.openfs_service is not None else app.state.openfs_blocker,
            },
            "coordinate_compatibility_verified": False,
            "coordinate_adapter": resolved_adapter,
            "blockers": blockers,
            "text_correction": app.state.text_corrector.health_info(),
            "video_review": app.state.video_reviewer.health_info(),
        }

    @app.get("/model-info")
    async def model_info() -> dict[str, Any]:
        service = app.state.service
        if service is None:
            raise HTTPException(status_code=503, detail="model is not loaded")
        checkpoint = service.predictor.checkpoint
        return {
            "model_version": f"bigru_ctc_{checkpoint.input_dim}d",
            "input_dim": checkpoint.input_dim,
            "hidden_size": checkpoint.hidden_size,
            "num_layers": checkpoint.num_layers,
            "num_classes": checkpoint.num_classes,
            "blank_index": service.predictor.vocabulary.blank_index,
            "epoch": checkpoint.epoch,
            "device": str(service.predictor.device),
            "coordinate_adapter": resolved_adapter,
            "coordinate_compatibility_verified": False,
            "available_models": [
                *(["bigru"] if service is not None else []),
                *(["openfs"] if app.state.openfs_service is not None else []),
                *(["continuous_asl"] if app.state.continuous_asl_service.health_info()["configured"] else []),
            ],
            "continuous_asl": app.state.continuous_asl_service.health_info(),
            "openfs_model_version": (
                app.state.openfs_service.model_version
                if app.state.openfs_service is not None
                else None
            ),
            "text_correction": app.state.text_corrector.health_info(),
            "video_review": app.state.video_reviewer.health_info(),
        }

    @app.post("/predict", response_model=PredictResponse)
    async def predict(
        file: UploadFile = File(...),
        hand: str | None = Form(default=None),
        model: str = Form(default="bigru"),
        llm_correct: bool = Form(default=True),
    ) -> PredictResponse:
        if model not in ("bigru", "openfs"):
            raise HTTPException(status_code=422, detail="model must be 'bigru' or 'openfs'")
        service = app.state.openfs_service if model == "openfs" else app.state.service
        if service is None:
            raise HTTPException(status_code=503, detail=f"{model} model is not loaded")
        if model == "bigru" and not service.hand_model_path.is_file():
            raise HTTPException(
                status_code=503,
                detail=f"HandLandmarker model missing: {service.hand_model_path}",
            )
        if hand not in (None, "", "left", "right"):
            raise HTTPException(status_code=422, detail="hand must be 'left', 'right', or omitted")
        original_name = file.filename or ""
        suffix = Path(original_name).suffix.lower()
        if suffix not in {".mp4", ".webm"}:
            await file.close()
            raise HTTPException(status_code=415, detail="video format must be MP4 or WebM")

        total_bytes = 0
        try:
            with tempfile.TemporaryDirectory(prefix="fsboard-inference-") as temp_dir:
                temp_path = Path(temp_dir) / f"upload{suffix}"
                with temp_path.open("wb") as target:
                    while True:
                        chunk = await file.read(1024 * 1024)
                        if not chunk:
                            break
                        total_bytes += len(chunk)
                        if total_bytes > settings.max_upload_bytes:
                            raise HTTPException(
                                status_code=413,
                                detail="video exceeds the configured upload limit",
                            )
                        target.write(chunk)
                if total_bytes == 0:
                    raise HTTPException(status_code=400, detail="uploaded video is empty")
                try:
                    result = await run_in_threadpool(
                        service.predict_path,
                        temp_path,
                        forced_side=hand or None,
                    )
                except (ValueError, FileNotFoundError) as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
                except RuntimeError as exc:
                    raise HTTPException(status_code=503, detail=str(exc)) from exc
                except Exception as exc:
                    LOGGER.exception("Unexpected error during video inference")
                    raise HTTPException(
                        status_code=500,
                        detail="Video processing failed unexpectedly. Check the server log for details.",
                    ) from exc
                payload = result.to_dict() if hasattr(result, "to_dict") else dict(result)
                payload["upload_size_bytes"] = total_bytes
                raw_prediction = str(payload.get("prediction", ""))
                payload["raw_prediction"] = raw_prediction
                payload["correction_applied"] = False
                payload["correction_status"] = "disabled"
                payload["correction_model"] = None
                if llm_correct and app.state.text_corrector.enabled and raw_prediction.strip():
                    correction_started = time.perf_counter()
                    correction = await run_in_threadpool(
                        app.state.text_corrector.correct,
                        raw_prediction,
                    )
                    correction_ms = (time.perf_counter() - correction_started) * 1000
                    payload["prediction"] = correction.text
                    payload["correction_applied"] = correction.applied
                    payload["correction_status"] = correction.status
                    payload["correction_model"] = correction.model
                    payload["stage_timings_ms"] = dict(payload.get("stage_timings_ms", {}))
                    payload["stage_timings_ms"]["openrouter_text_correction"] = round(correction_ms, 3)
                    payload["processing_time_ms"] = round(
                        float(payload.get("processing_time_ms", 0.0)) + correction_ms, 3
                    )
                    payload["latency_ms"] = round(
                        float(payload.get("latency_ms", 0.0)) + correction_ms, 3
                    )
                return PredictResponse(**payload)
        finally:
            await file.close()

    @app.post("/continuous-translate", response_model=ContinuousTranslationResponse)
    async def translate_continuous_video(
        file: UploadFile = File(...),
        video_review: bool = Form(
            default=False,
            description=(
                "Explicit opt-in: sends resized silent video segments and draft text to "
                "OpenRouter for review. Disabled by default."
            ),
        ),
    ) -> ContinuousTranslationResponse:
        service = app.state.continuous_asl_service
        health_info = service.health_info()
        if not health_info["configured"]:
            raise HTTPException(
                status_code=503,
                detail="Continuous ASL pipeline is not configured. Check /health for missing runtimes or checkpoints.",
            )
        if video_review and not app.state.video_reviewer.enabled:
            raise HTTPException(
                status_code=503,
                detail="Video review chưa sẵn sàng. Cấu hình OPENROUTER_API_KEY rồi khởi động lại backend.",
            )
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in {".mp4", ".webm"}:
            await file.close()
            raise HTTPException(status_code=415, detail="video format must be MP4 or WebM")

        total_bytes = 0
        try:
            with tempfile.TemporaryDirectory(prefix="fsboard-continuous-") as temp_dir:
                temp_path = Path(temp_dir) / f"upload{suffix}"
                with temp_path.open("wb") as target:
                    while True:
                        chunk = await file.read(1024 * 1024)
                        if not chunk:
                            break
                        total_bytes += len(chunk)
                        if total_bytes > settings.max_upload_bytes:
                            raise HTTPException(
                                status_code=413,
                                detail="video exceeds the configured upload limit",
                            )
                        target.write(chunk)
                if total_bytes == 0:
                    raise HTTPException(status_code=400, detail="video upload is empty")
                try:
                    result = await run_in_threadpool(service.predict_path, temp_path)
                except (ValueError, FileNotFoundError) as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
                except ContinuousAslPipelineError as exc:
                    raise HTTPException(status_code=503, detail=str(exc)) from exc
                except Exception as exc:
                    LOGGER.exception("Unexpected error during continuous ASL translation")
                    raise HTTPException(
                        status_code=500,
                        detail="Continuous ASL processing failed. Check the backend log for details.",
                    ) from exc
                payload = result.to_dict()
                payload["video_review_enabled"] = False
                payload["video_review_status"] = "not_requested"
                if video_review:
                    review_started = time.perf_counter()
                    review_result = await run_in_threadpool(
                        app.state.video_reviewer.review_video,
                        temp_path,
                        payload.get("segments", []),
                    )
                    review_ms = (time.perf_counter() - review_started) * 1000
                    payload["raw_prediction"] = str(payload.get("prediction", ""))
                    payload.update(review_result)
                    payload["video_review_processing_time_ms"] = round(review_ms, 3)
                    timings = dict(payload.get("stage_timings_ms", {}))
                    timings["openrouter_video_review"] = round(review_ms, 3)
                    payload["stage_timings_ms"] = timings
                    payload["processing_time_ms"] = round(
                        float(payload.get("processing_time_ms", 0.0)) + review_ms, 3
                    )
                    payload["latency_ms"] = round(
                        float(payload.get("latency_ms", 0.0)) + review_ms, 3
                    )
                return ContinuousTranslationResponse(**payload)
        finally:
            await file.close()

    @app.post("/correct-text")
    async def correct_text(payload: CorrectTextRequest) -> dict[str, Any]:
        raw_text = payload.text.strip()
        if len(raw_text) > 200:
            raise HTTPException(status_code=422, detail="text must be 200 characters or fewer")
        correction = await run_in_threadpool(app.state.text_corrector.correct, raw_text)
        return {
            "text": correction.text,
            "correction_applied": correction.applied,
            "correction_status": correction.status,
            "correction_model": correction.model,
        }

    return app


def _json_error(status_code: int, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=jsonable_encoder(APIError(message=detail)),
    )


app = create_app()
