# Contract: Local Recognition API

The extension reuses the existing FastAPI contract; this feature does not add a new backend
route or change model preprocessing.

## Readiness

`GET http://127.0.0.1:8000/health`

The extension reads `status`, `video_inference_ready`, `available_models`, and `blockers`.
The model picker includes only values in `available_models`. If readiness is false, capture
may still be started for preview, but submission is disabled with the listed blockers.

## Segment prediction

`POST http://127.0.0.1:8000/predict` as `multipart/form-data`:

| Field | Required | Value |
| --- | --- | --- |
| `file` | Yes | Complete segment recorded as `.webm` |
| `model` | Yes | One of the models returned by `/health` |
| `hand` | No | `left`, `right`, or omitted |

Success returns `status: "success"`, `prediction`, `model_version`, `device`,
`processing_time_ms`, segment frame metadata, and stage timings. Preserve `prediction` as
`rawText`; initialize the editable draft from it. Do not treat response success as proof that
the prediction is correct.

Errors follow the existing API error shape with a human-readable `message` and HTTP status.
The extension must keep earlier confirmed text when a segment request fails.

## Limits and lifecycle

The existing service bounds uploads to 100 MB and video duration to 120 seconds by default.
Each viewer-marked segment is sent as a complete file. The backend places it in a temporary
directory and removes it after inference. The extension clears the in-memory segment Blob
after the request settles.

## Extension message contract

| Sender → receiver | Message | Required data |
| --- | --- | --- |
| Side panel → service worker | `START_CAPTURE` | `tabId`, `streamId`, `model` |
| Side panel → service worker | `SUBMIT_SEGMENT` | `tabId`, `model` |
| Side panel → service worker | `STOP_CAPTURE` | `tabId` |
| Service worker → offscreen page | `CAPTURE_START` | `streamId`, `tabId`, `model` |
| Service worker → offscreen page | `CAPTURE_SEGMENT` | `model` |
| Service worker → offscreen page | `CAPTURE_STOP` | `discardPending: true` |
| Offscreen page → extension runtime | `CAPTURE_STATE` | `state`, optional `message` |
| Offscreen page → extension runtime | `SEGMENT_RESULT` | `sequence`, API success payload |
| Offscreen page → extension runtime | `SEGMENT_ERROR` | `sequence`, `message` |

Segment results are emitted in submission order. The side panel owns sentence edit history;
no video bytes are placed in extension messages or storage.
