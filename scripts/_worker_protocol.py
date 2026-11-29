"""Line-delimited JSON protocol for long-lived continuous-ASL workers.

The backend starts a worker with ``--serve``. The worker loads its model once, writes a
``{"event": "ready"}`` line and then answers one JSON request per line on stdin with one
JSON response per line. Only protocol messages use the real stdout: everything else that
libraries print (Python or native code) is redirected to stderr so it cannot corrupt the
stream.
"""
from __future__ import annotations

import json
import os
import sys
import traceback
from typing import Any, Callable, TextIO


def claim_stdout() -> TextIO:
    """Return a private handle to the original stdout and send fd 1 to stderr."""
    sys.stdout.flush()
    protocol_fd = os.dup(1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    return os.fdopen(protocol_fd, "w", encoding="utf-8", buffering=1)


def write_message(stream: TextIO, message: dict[str, Any]) -> None:
    stream.write(json.dumps(message, ensure_ascii=False) + "\n")
    stream.flush()


def serve(handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]], stream: TextIO, ready_info: dict[str, Any]) -> None:
    """Answer requests until stdin closes or a ``shutdown`` command arrives."""
    write_message(stream, {"event": "ready", **ready_info})
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            request = json.loads(raw)
        except json.JSONDecodeError as exc:
            write_message(stream, {"id": None, "ok": False, "input_error": False, "error": f"bad request: {exc}"})
            continue
        request_id = request.get("id")
        try:
            command = request.get("cmd")
            if command == "shutdown":
                write_message(stream, {"id": request_id, "ok": True, "result": {}})
                return
            handler = handlers.get(command)
            if handler is None:
                raise RuntimeError(f"unknown command: {command!r}")
            result = handler(request)
            write_message(stream, {"id": request_id, "ok": True, "result": result})
        except ValueError as exc:
            # Same contract as the one-shot CLI: ValueError means the input video is unusable.
            write_message(stream, {"id": request_id, "ok": False, "input_error": True, "error": str(exc)})
        except Exception as exc:  # noqa: BLE001 - report and keep serving
            traceback.print_exc(file=sys.stderr)
            write_message(stream, {"id": request_id, "ok": False, "input_error": False, "error": f"{type(exc).__name__}: {exc}"})
