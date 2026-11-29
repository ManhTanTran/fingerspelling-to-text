"""Đề xuất hiệu chỉnh bản dịch ASL dựa trên clip video và draft Uni-Sign."""

from __future__ import annotations

import base64
import json
import logging
import os
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import cv2

LOGGER = logging.getLogger(__name__)
OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_VIDEO_MODEL = "qwen/qwen3.8-omni-flash"
SYSTEM_PROMPT = (
    "You are a cautious ASL-to-English transcript reviewer. You receive a silent video of one "
    "predicted ASL segment and a Uni-Sign draft. Judge only whether visible signing supports "
    "the draft. Do not infer from audio, titles, or outside knowledge. Previous and next drafts "
    "are weak context only. If the signs are unclear, preserve the exact draft and choose "
    "UNCERTAIN or KEEP. Only choose REVISE when the video gives clear visual evidence for a "
    "better English rendering. Do not add facts, names, numbers, or words based only on grammar. "
    "Return one JSON object with keys decision (KEEP, REVISE, UNCERTAIN), text (the full "
    "transcript for this segment), and reason (brief). For KEEP/UNCERTAIN, text must exactly "
    "equal the supplied draft."
)


def _parse_message_content(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return "\n".join(
            str(item.get("text", "")) for item in value if isinstance(item, dict)
        ).strip()
    return ""


def _parse_json_object(value: str) -> dict[str, Any]:
    text = value.strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```JSON").removeprefix("```")
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
        text = text.strip()
    try:
        result = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end < start:
            raise
        result = json.loads(text[start : end + 1])
    if not isinstance(result, dict):
        raise ValueError("Phản hồi Qwen không phải JSON object.")
    return result


class OpenRouterVideoReviewer:
    """Gửi từng crop video ASL và draft đi kèm tới OpenRouter khi người dùng chọn."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = DEFAULT_VIDEO_MODEL,
        timeout_seconds: float = 60.0,
        max_workers: int = 4,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.model = model.strip() or DEFAULT_VIDEO_MODEL
        self.timeout_seconds = max(5.0, timeout_seconds)
        self.max_workers = max(1, min(8, max_workers))

    @classmethod
    def from_environment(cls) -> "OpenRouterVideoReviewer":
        try:
            timeout = float(os.environ.get("OPENROUTER_VIDEO_TIMEOUT_SECONDS", "60"))
        except ValueError:
            timeout = 60.0
        try:
            workers = int(os.environ.get("OPENROUTER_VIDEO_MAX_WORKERS", "4"))
        except ValueError:
            workers = 4
        return cls(
            api_key=os.environ.get("OPENROUTER_API_KEY"),
            model=os.environ.get("OPENROUTER_VIDEO_MODEL", DEFAULT_VIDEO_MODEL),
            timeout_seconds=timeout,
            max_workers=workers,
        )

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def health_info(self) -> dict[str, str | bool | None]:
        return {
            "enabled": self.enabled,
            "model": self.model if self.enabled else None,
            "status": "ready" if self.enabled else "not_configured",
            "note": "Mặc định không gửi video; request phải bật video_review để gửi các đoạn đã thu nhỏ tới OpenRouter.",
        }

    @staticmethod
    def _make_silent_clip(video_path: Path, segment: dict[str, Any]) -> tuple[bytes, int, int]:
        capture = cv2.VideoCapture(str(video_path))
        if not capture.isOpened():
            raise RuntimeError("Không mở được video để tạo đoạn gửi review.")

        actual_fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if actual_fps <= 0 or total_frames <= 0:
            capture.release()
            raise RuntimeError("Video không có metadata FPS/frame hợp lệ.")

        start_frame = max(0, int(segment["start_frame"]))
        end_frame = min(total_frames, int(segment["end_frame_exclusive"]))
        if end_frame <= start_frame:
            capture.release()
            raise RuntimeError("Ranh giới đoạn video không hợp lệ.")

        source_width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        source_height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if source_width <= 0 or source_height <= 0:
            capture.release()
            raise RuntimeError("Không đọc được kích thước khung hình.")
        output_width = min(640, source_width)
        output_height = max(
            2,
            int(round(source_height * output_width / source_width / 2) * 2),
        )
        sample_step = max(1, round(actual_fps / 10.0))
        output_fps = actual_fps / sample_step

        with tempfile.NamedTemporaryFile(prefix="fsboard-video-review-", suffix=".mp4", delete=False) as handle:
            temporary_path = Path(handle.name)
        writer = cv2.VideoWriter(
            str(temporary_path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            output_fps,
            (output_width, output_height),
        )
        if not writer.isOpened():
            capture.release()
            temporary_path.unlink(missing_ok=True)
            raise RuntimeError("Không tạo được clip MP4 để gửi review.")

        written = 0
        last_frame = None
        capture.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
        try:
            for local_index in range(end_frame - start_frame):
                ok, frame = capture.read()
                if not ok:
                    raise RuntimeError("Video dừng trước khi đọc hết đoạn cần review.")
                if local_index % sample_step == 0 or local_index == end_frame - start_frame - 1:
                    resized = cv2.resize(
                        frame,
                        (output_width, output_height),
                        interpolation=cv2.INTER_AREA,
                    )
                    writer.write(resized)
                    last_frame = resized
                    written += 1

            # Provider yêu cầu clip video dài tối thiểu khoảng một giây.
            minimum_frames = max(1, int(round(output_fps * 1.2)))
            while written < minimum_frames and last_frame is not None:
                writer.write(last_frame)
                written += 1
        finally:
            capture.release()
            writer.release()

        try:
            content = temporary_path.read_bytes()
        finally:
            temporary_path.unlink(missing_ok=True)
        if not content:
            raise RuntimeError("Clip MP4 tạm không có dữ liệu.")
        return content, written, len(content)

    def _review_one(
        self,
        video_path: Path,
        segment: dict[str, Any],
        previous: str,
        following: str,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        original = str(segment.get("translation", "")).strip()
        frame_count = 0
        clip_size = 0
        try:
            clip_bytes, frame_count, clip_size = self._make_silent_clip(video_path, segment)
            data_url = "data:video/mp4;base64," + base64.b64encode(clip_bytes).decode("ascii")
            text_prompt = (
                "Review this one silent video segment against the ASL-to-English draft.\n"
                f"Previous segment draft (context only): {previous or '[none]'}\n"
                f"Current Uni-Sign draft: {original}\n"
                f"Next segment draft (context only): {following or '[none]'}\n"
                "Return JSON only: {\"decision\":\"KEEP|REVISE|UNCERTAIN\","
                "\"text\":\"complete English transcript for this segment\","
                "\"reason\":\"brief\"}."
            )
            body = {
                "model": self.model,
                "temperature": 0,
                "max_tokens": 512,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": text_prompt},
                            {"type": "video_url", "video_url": {"url": data_url}},
                        ],
                    },
                ],
            }
            request = Request(
                OPENROUTER_CHAT_URL,
                data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "http://127.0.0.1:8000",
                    "X-Title": "FSboard ASL video review",
                },
                method="POST",
            )
            with urlopen(request, timeout=self.timeout_seconds) as response:
                result = json.loads(response.read().decode("utf-8"))
            choice = (result.get("choices") or [{}])[0]
            message = choice.get("message") or {}
            raw = _parse_message_content(message.get("content"))
            if choice.get("finish_reason") == "length":
                raise ValueError("Qwen response hit the output token limit.")
            parsed = _parse_json_object(raw)
            decision = str(parsed.get("decision", "")).strip().upper()
            candidate = parsed.get("text")
            if decision not in {"KEEP", "REVISE", "UNCERTAIN"} or not isinstance(candidate, str):
                raise ValueError("Qwen response is missing a valid decision or text.")
            candidate = candidate.strip()
            if decision == "REVISE" and (not candidate or len(candidate) > 2000):
                raise ValueError("Qwen suggestion is empty or too long.")
            suggestion = candidate if decision == "REVISE" and candidate != original else None
            translation = suggestion if suggestion is not None else original
            usage = result.get("usage") or {}
            return {
                **segment,
                "raw_translation": original,
                "translation": translation,
                "video_review_decision": decision,
                "video_review_status": "reviewed",
                "video_review_suggestion": suggestion,
                "video_review_reason": str(parsed.get("reason", ""))[:600],
                "video_review_latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "video_review_model": result.get("model", self.model),
                "video_review_provider": result.get("provider"),
                "video_review_cost_usd": float(usage.get("cost", 0) or 0),
                "video_review_frame_count": frame_count,
                "video_review_clip_bytes": clip_size,
            }
        except HTTPError as exc:
            detail = f"OpenRouter trả HTTP {exc.code}."
        except (URLError, TimeoutError, OSError) as exc:
            detail = f"Không kết nối được OpenRouter ({type(exc).__name__})."
        except Exception as exc:  # một đoạn lỗi không làm hỏng toàn bộ draft
            detail = f"Không review được đoạn này ({type(exc).__name__})."
        LOGGER.warning("Video review failed for segment %s: %s", segment.get("index"), detail)
        return {
            **segment,
            "raw_translation": original,
            "translation": original,
            "video_review_decision": "UNCERTAIN",
            "video_review_status": "unavailable",
            "video_review_suggestion": None,
            "video_review_reason": detail,
            "video_review_latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "video_review_model": self.model,
            "video_review_provider": None,
            "video_review_cost_usd": 0.0,
            "video_review_frame_count": frame_count,
            "video_review_clip_bytes": clip_size,
        }

    def review_video(
        self,
        video_path: str | Path,
        segments: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if not self.enabled:
            raise RuntimeError("OPENROUTER_API_KEY chưa được cấu hình cho video review.")
        if not segments:
            return {
                "video_review_enabled": True,
                "video_review_status": "complete",
                "video_review_model": self.model,
                "video_review_suggestion_count": 0,
                "video_review_completed_count": 0,
                "video_review_error_count": 0,
                "video_review_cost_usd": 0.0,
                "segments": [],
                "prediction": "",
            }

        path = Path(video_path)
        drafts = [str(segment.get("translation", "")).strip() for segment in segments]
        results: list[dict[str, Any] | None] = [None] * len(segments)
        started = time.perf_counter()
        with ThreadPoolExecutor(max_workers=min(self.max_workers, len(segments))) as pool:
            futures = {
                pool.submit(
                    self._review_one,
                    path,
                    segment,
                    drafts[index - 1] if index else "",
                    drafts[index + 1] if index + 1 < len(drafts) else "",
                ): index
                for index, segment in enumerate(segments)
            }
            for future in as_completed(futures):
                index = futures[future]
                try:
                    results[index] = future.result()
                except Exception as exc:  # bảo toàn draft nếu worker có lỗi ngoài dự kiến
                    LOGGER.exception("Unexpected video-review worker failure")
                    segment = segments[index]
                    original = drafts[index]
                    results[index] = {
                        **segment,
                        "raw_translation": original,
                        "translation": original,
                        "video_review_decision": "UNCERTAIN",
                        "video_review_status": "unavailable",
                        "video_review_suggestion": None,
                        "video_review_reason": f"Không review được đoạn này ({type(exc).__name__}).",
                        "video_review_latency_ms": 0.0,
                        "video_review_model": self.model,
                        "video_review_provider": None,
                        "video_review_cost_usd": 0.0,
                    }

        final_segments = [item for item in results if item is not None]
        suggestion_count = sum(bool(item.get("video_review_suggestion")) for item in final_segments)
        error_count = sum(item.get("video_review_status") != "reviewed" for item in final_segments)
        total_cost = sum(float(item.get("video_review_cost_usd", 0) or 0) for item in final_segments)
        return {
            "video_review_enabled": True,
            "video_review_status": "partial" if error_count else "complete",
            "video_review_model": self.model,
            "video_review_suggestion_count": suggestion_count,
            "video_review_completed_count": len(final_segments) - error_count,
            "video_review_error_count": error_count,
            "video_review_cost_usd": round(total_cost, 8),
            "video_review_processing_time_ms": round((time.perf_counter() - started) * 1000, 3),
            "segments": final_segments,
            "prediction": " ".join(
                str(segment.get("translation", "")).strip()
                for segment in final_segments
                if str(segment.get("translation", "")).strip()
            ),
        }
