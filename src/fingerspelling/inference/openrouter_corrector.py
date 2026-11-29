"""Hậu xử lý bảo thủ cho output nhận dạng fingerspelling qua OpenRouter."""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


LOGGER = logging.getLogger(__name__)
OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_OPENROUTER_MODEL = "openai/gpt-oss-20b"


def load_environment_file(path: str | Path) -> None:
    """Load simple KEY=VALUE settings without overriding existing environment values."""
    env_path = Path(path)
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        value = value.strip()
        if not name or os.environ.get(name):
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        os.environ[name] = value


@dataclass(frozen=True)
class CorrectionResult:
    text: str
    status: str
    model: str | None

    @property
    def applied(self) -> bool:
        return self.status == "corrected"


class OpenRouterCorrector:
    """Chỉ gửi văn bản nhận dạng tới OpenRouter; video luôn ở backend local."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = DEFAULT_OPENROUTER_MODEL,
        timeout_seconds: float = 12.0,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.model = model.strip() or DEFAULT_OPENROUTER_MODEL
        self.timeout_seconds = max(1.0, timeout_seconds)

    @classmethod
    def from_environment(cls) -> "OpenRouterCorrector":
        try:
            timeout = float(os.environ.get("OPENROUTER_TIMEOUT_SECONDS", "12"))
        except ValueError:
            timeout = 12.0
        return cls(
            api_key=os.environ.get("OPENROUTER_API_KEY"),
            model=os.environ.get("OPENROUTER_MODEL", DEFAULT_OPENROUTER_MODEL),
            timeout_seconds=timeout,
        )

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def health_info(self) -> dict[str, str | bool | None]:
        return {
            "enabled": self.enabled,
            "model": self.model if self.enabled else None,
            "status": "ready" if self.enabled else "not_configured",
        }

    def correct(self, raw_text: str) -> CorrectionResult:
        raw = raw_text.strip()
        if not self.enabled:
            return CorrectionResult(raw, "disabled", None)
        if not raw:
            return CorrectionResult(raw, "unchanged", self.model)

        payload = {
            "model": self.model,
            "temperature": 0,
            # gpt-oss dùng token ngân sách cho reasoning; 80 có thể hết trước
            # khi nội dung cuối cùng xuất hiện. Mức reasoning thấp phù hợp tác vụ sửa một từ.
            "reasoning_effort": "low",
            "max_tokens": 256,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a conservative spelling postprocessor for ASL fingerspelling. "
                        "Input is the raw text decoded by a visual recognizer, usually one "
                        "fingerspelled word. Correct only an obvious recognition spelling "
                        "error. Do not translate, explain, add a sentence, or invent context. "
                        "Preserve names, acronyms, numbers, and unusual strings when uncertain. "
                        "If there is no clearly better correction, return the input unchanged. "
                        "Return only the final text, with no quotes or commentary."
                    ),
                },
                {"role": "user", "content": raw},
            ],
        }
        request = Request(
            OPENROUTER_CHAT_URL,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "http://127.0.0.1:8000",
                "X-Title": "FSboard Fingerspelling",
            },
            method="POST",
        )

        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            LOGGER.warning("OpenRouter text correction returned HTTP %s", exc.code)
            return CorrectionResult(raw, "unavailable", self.model)
        except Exception as exc:
            LOGGER.warning("OpenRouter text correction unavailable: %s", type(exc).__name__)
            return CorrectionResult(raw, "unavailable", self.model)

        try:
            content = result["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            LOGGER.warning(
                "OpenRouter returned no message content (finish_reason=%s)",
                (result.get("choices") or [{}])[0].get("finish_reason"),
            )
            return CorrectionResult(raw, "unavailable", self.model)
        if not isinstance(content, str):
            return CorrectionResult(raw, "unavailable", self.model)

        candidate = content.strip().splitlines()[0].strip() if content.strip() else ""
        candidate = re.sub(r"^[`\"']+|[`\"']+$", "", candidate).strip()
        if not candidate or len(candidate) > 200:
            return CorrectionResult(raw, "unavailable", self.model)

        # Một từ đầu vào phải tiếp tục là một từ; tránh cho LLM tự viết thêm câu.
        if len(raw.split()) == 1 and len(candidate.split()) != 1:
            return CorrectionResult(raw, "unavailable", self.model)
        if candidate == raw:
            return CorrectionResult(raw, "unchanged", self.model)
        return CorrectionResult(candidate, "corrected", self.model)
