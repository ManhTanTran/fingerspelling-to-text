# Quickstart: YouTube Fingerspelling Captions

This is a manual local validation guide for the extension prototype. Use a YouTube video
with a known fingerspelling transcript. Do not use this as evidence of full ASL translation
quality.

## Prerequisites

- Desktop Chrome 116 or newer.
- The repository's FastAPI service running at `http://127.0.0.1:8000` with at least one
  model in `/health.available_models`.
- A short ASL fingerspelling clip with reference text. The full FSBoard dataset is not
  needed.

Start the API from the repository root in its prepared Python environment:

```powershell
$env:FSBOARD_CHECKPOINT = "checkpoints/bigru_ctc_motion_best.pt"
$env:FSBOARD_HAND_MODEL = "models/hand_landmarker.task"
.\.venv-p4\Scripts\python.exe -m uvicorn --app-dir . backend.app.main:app --host 127.0.0.1 --port 8000
```

Check readiness and the available model list:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

## Load the unpacked extension

1. Open `chrome://extensions`.
2. Enable Developer mode and choose **Load unpacked**.
3. Select `extensions/youtube-fingerspelling/`.
4. Open a YouTube watch page containing a labeled fingerspelling clip.
5. Click the extension action to open its side panel. Select an available model and choose
   **Bắt đầu**. Allow the browser's capture or local-network prompt if it appears.

## Segment and review

1. Play the video and choose **Nhận dạng đoạn này** at the end of a word or phrase. Do not
   rely on fixed five-second boundaries.
2. Wait for the local model to return the draft. The panel shows the raw model text, model
   name, measured latency, frame count, and hand detection rate.
3. Edit the draft if needed and choose **Thêm vào câu** to append it to the sentence.
4. Mark more segments and confirm them. Check Undo, Clear, and Stop.
5. Confirm that YouTube audio remains audible and that no tab audio is submitted.

## Expected result

- The extension shows real results from the selected local model, not synthetic output.
- Each recognized segment appears only after the API finishes its clip-level request. The
  initial version does not emit character-level streaming hypotheses.
- Confirmed words appear in order in the editable sentence. Undo removes the latest change;
  Clear empties the current session text.
- Stop ends tab capture and discards an unsubmitted segment. The server's normal temporary
  upload cleanup remains in effect.
- If `/health` is unavailable, the extension shows a local service error and preserves
  confirmed text.

## Scope reminder

This prototype recognizes fingerspelling only. It does not translate natural ASL sentences.
The current `.venv-p4` uses CPU-only PyTorch, so expect clip inference to be slower than the
GPU timings previously shown in the web UI. MiCT-RANet is not part of this local API yet.
