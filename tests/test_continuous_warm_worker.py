import os
import sys
from pathlib import Path

import pytest

from fingerspelling.inference.continuous_asl_service import ContinuousAslPipelineError, _WarmWorker

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"

FAKE_WORKER = """
import os, sys
sys.path.insert(0, {scripts!r})
from _worker_protocol import claim_stdout, serve

stream = claim_stdout()
print("library noise on stdout must not break the protocol")

def echo(request):
    print("more noise during a request")
    return {{"value": request["value"], "pid": os.getpid()}}

def bad_input(request):
    raise ValueError("video is too long")

def crash(request):
    os._exit(3)

serve({{"echo": echo, "bad_input": bad_input, "crash": crash}}, stream, {{"worker": "fake"}})
"""


@pytest.fixture()
def worker(tmp_path):
    script = tmp_path / "fake_worker.py"
    script.write_text(FAKE_WORKER.format(scripts=str(SCRIPTS)), encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    instance = _WarmWorker("fake", [sys.executable, str(script)], env=env, start_timeout=60)
    yield instance
    instance.close()


def test_warm_worker_reuses_one_process_and_ignores_stdout_noise(worker):
    first = worker.request({"cmd": "echo", "value": 1}, timeout=30)
    second = worker.request({"cmd": "echo", "value": "Tương tác"}, timeout=30)
    assert first["value"] == 1
    assert second["value"] == "Tương tác"
    assert first["pid"] == second["pid"]
    assert worker.ready_info == {"worker": "fake"}


def test_warm_worker_maps_input_errors_to_value_error(worker):
    with pytest.raises(ValueError, match="too long"):
        worker.request({"cmd": "bad_input"}, timeout=30)
    assert worker.request({"cmd": "echo", "value": 2}, timeout=30)["value"] == 2


def test_warm_worker_restarts_after_a_crash(worker):
    before = worker.request({"cmd": "echo", "value": 1}, timeout=30)["pid"]
    with pytest.raises(ContinuousAslPipelineError, match="stopped unexpectedly"):
        worker.request({"cmd": "crash"}, timeout=30)
    after = worker.request({"cmd": "echo", "value": 1}, timeout=30)["pid"]
    assert after != before


def test_warm_worker_reports_unknown_commands(worker):
    with pytest.raises(ContinuousAslPipelineError, match="unknown command"):
        worker.request({"cmd": "nope"}, timeout=30)
