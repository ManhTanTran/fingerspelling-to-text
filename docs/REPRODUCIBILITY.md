# Clean checkout and reproducibility guide

This repository contains the application code, evaluation scripts, tests, and reports. Large
datasets, local videos, model weights, MediaPipe task files, and API keys are intentionally
excluded from Git. A clean clone can reproduce the source-level checks; reproducing model
inference additionally requires the matching local artifacts described below.

## Tested toolchain

- Python 3.11.9 on Windows
- Node.js 24.14.0 and npm 11.9.0
- Python runtime dependencies are declared in `pyproject.toml`; frontend versions are locked
  in `frontend/package-lock.json`.

The Python dependency declarations are version ranges rather than a platform-independent lock.
Native packages such as PyTorch, MediaPipe, and ONNX Runtime can differ by OS, Python version,
and CUDA runtime. Record `python --version`, `python -m pip freeze`, `node --version`, and
`npm --version` with any new benchmark report.

## Install source and development dependencies

Run from the repository root in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[api,video,dev]"
```

Install the frontend dependencies from the lock file:

```powershell
Set-Location frontend
npm ci
```

For this Windows checkout, if MediaPipe cannot open model paths containing Vietnamese
characters, follow the ASCII-junction instructions in `docs/E2E_INTEGRATION.md` and run the
backend through that junction.

## Prepare local-only artifacts

Keep the following files outside Git:

| Capability | Required local artifact |
|---|---|
| BiGRU fingerspelling | `checkpoints/bigru_ctc_motion_best.pt` |
| Hand landmark extraction | `models/hand_landmarker.task` |
| DGS sentence-boundary proposal | DGS checkpoint and its dedicated Python runtime, configured through `FSBOARD_DGS_SEGMENTER_CHECKPOINT` and `FSBOARD_DGS_RUNTIME_PYTHON` |
| Uni-Sign translation | Uni-Sign source/runtime, How2Sign pose-only checkpoint, and RTMPose/ONNX Runtime assets; paths are described in `docs/CONTINUOUS_ASL_PIPELINE_INTEGRATION.md` and can be overridden with the `FSBOARD_UNISIGN_*` variables |
| Optional text correction | `OPENROUTER_API_KEY` in the ignored root `.env` |

Copy `.env.example` to `.env` and set only the paths and services you intend to use. The API
processes uploaded video locally by default and removes its temporary copy after processing.
Text correction sends text only. The experimental video reviewer is disabled by default; an
explicit `video_review=true` request sends resized silent segments and draft text to OpenRouter.
Never commit `.env`, checkpoints, model files, or user recordings.

The project does not include the full FSBoard or How2Sign datasets. Do not download a complete
dataset just to reproduce the smoke results; use an authorized small sample and record its
source, IDs, annotation, and hashes in the report.

## Start the API and frontend

From the repository root, configure local checkpoint paths if needed, then start FastAPI:

```powershell
$env:FSBOARD_CHECKPOINT = "checkpoints/bigru_ctc_motion_best.pt"
$env:FSBOARD_HAND_MODEL = "models/hand_landmarker.task"
uvicorn --app-dir . backend.app.main:app --host 127.0.0.1 --port 8000
```

Check `http://127.0.0.1:8000/health` and `http://127.0.0.1:8000/model-info`. A configured
continuous-ASL pipeline also needs its separate DGS and Uni-Sign runtimes and checkpoints; a
healthy FastAPI process alone does not mean those models are ready.

In another terminal:

```powershell
Set-Location frontend
Copy-Item .env.example .env.local
npm run dev
```

Open the Vite URL, normally `http://127.0.0.1:5173/`.

## Reproduce source-level checks

From the repository root:

```powershell
python -m pytest
Set-Location frontend
npm test
npm run build
```

At project finalization on 2026-11-29, these completed with Python **68 passed**, frontend
**9 passed**, and TypeScript/production build passed. They cover code behavior and mocked or
synthetic fixtures; they do not establish ASL recognition quality or feature parity.

## Real-video evidence and limits

The real-video API and browser findings, sample identities, segment counts, latency, exploratory
WER, and failure history are recorded in `docs/E2E_TEST_REPORT.md` and
`docs/CONTINUOUS_ASL_PIPELINE_INTEGRATION.md`. The exact videos and model artifacts used there
are local-only and are not part of a clean clone. Recreate those runs only after acquiring the
same authorized sample videos and matching checkpoints/runtimes.

The current DGS → Uni-Sign upload flow is functionally demonstrated, but translation quality
is poor in the small pilot, short one-sentence clips can be over-segmented, worker stability is
only partially verified, and `FEATURE_PARITY_NOT_VERIFIED` remains the correct status.
