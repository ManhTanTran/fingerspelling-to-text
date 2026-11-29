# Data Model: Automatic Live Fingerspelling Mode

## LiveSession

- `runId`: in-memory identifier used to reject stale responses after Clear or a new session.
- `state`: idle, starting, capturing, stopping, or error.
- `motionState`: waiting for movement, signing, or waiting for a pause.
- `lastMotionAt`: most recent preview-frame motion used to detect a pause.
- `idleThresholdMs`: pause duration before a segment is submitted (about 2,000 ms).
- `maximumSegmentMs`: technical safety cap below the local API's duration limit.
- `model`: an available local model selected before capture.
- `startedAt`: local session start time for elapsed-time display.

## LiveSegment

- `sequence`: monotonically increasing order within the session.
- `runId`: owning session identifier.
- `state`: queued, processing, complete, error, or skipped.
- `prediction`: raw model text when available.
- `latencyMs`: measured elapsed time of the local API request.
- `durationSeconds`: actual variable segment duration.
- `message`: visible reason for an error or skipped segment.

## LiveDraft

- `rawText`: ordered model predictions joined into an editable draft.
- `confirmedText`: existing app text kept by the viewer.
- Live media and segment blobs are transient and are released after the request or discard.
- Boundaries are based on pixel motion only; this state does not contain sign, word, or sentence labels.
