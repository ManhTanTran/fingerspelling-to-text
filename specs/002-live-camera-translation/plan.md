# Implementation Plan: Automatic Live Fingerspelling Mode

**Branch**: `ui/capture-review-flow` | **Date**: 2026-11-03 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/002-live-camera-translation/spec.md`

## Summary

Add a separate Live tab to the existing React application. It captures webcam video only,
uses a lightweight preview-frame motion detector to start variable-length MediaRecorder
segments and closes a segment after about two seconds without detected motion. Each segment
is submitted to the local recognizer. Responses are shown in order as an editable live draft.
The current clip upload/record workflow and backend API stay intact. Live mode is explicitly
activity-based and does not claim semantic word segmentation or streaming recognition.

## Technical Context

**Language/Version**: TypeScript with React, existing Vite app
**Primary Dependencies**: Browser MediaDevices and MediaRecorder; existing `recognizeVideo` API client
**Storage**: In-memory live segment queue, prediction timeline, and draft only
**Testing**: Manual scenarios documented in `quickstart.md`; no automated tests requested
**Target Platform**: Current desktop browsers with webcam and MediaRecorder support
**Project Type**: Existing React frontend; no backend change
**Performance Goals**: Start capture on user action, show request status promptly, keep at most two windows in flight or queued
**Constraints**: API accepts complete clips only; no microphone audio; no model or preprocessing changes; no unbounded segment queue; no semantic-boundary claims

## Constitution Check

| Principle | Gate | Status |
| --- | --- | --- |
| State recognition scope honestly | Live output stays labeled as an unverified fingerspelling draft. | PASS |
| Preserve model and preprocessing contracts | Reuse the existing local API and its model selection. | PASS |
| Keep video local and ephemeral | Webcam video goes only to the loopback API; transient blobs are released. | PASS |
| Keep human review in the loop | Viewer edits and confirms the assembled live draft. | PASS |
| Make bounded, compatible changes | Add a frontend mode without changing the upload workflow or API. | PASS |

## Project Structure

```text
frontend/src/App.tsx       # Mode tabs, motion detector, webcam segments, queue, timeline, draft
frontend/src/styles.css    # Tab and live-session presentation
specs/002-live-camera-translation/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── tasks.md
└── quickstart.md
```

## Implementation Decisions

- Sample a small downscaled preview frame about five times per second and compare pixel changes.
- Start a MediaRecorder segment after consecutive motion samples; stop after about two seconds without detected motion.
- Apply a technical maximum segment duration below the API limit; it is a safety cap, not a recurring cadence.
- Rotate MediaRecorder at each detected boundary so each upload is a complete standalone clip.
- Keep inference sequential. Permit at most one active request and one queued window; mark additional windows skipped with a visible reason.
- On Stop, submit a non-empty active segment; do not start a new one.
- Associate each request with a session run ID. Clear invalidates the ID so a late response cannot repopulate the draft.
- Append raw outputs in order and retain a small visible per-segment timeline with state, model, and latency.

## Risks

The motion heuristic can end a segment during a held pose or delay it during background motion.
It cannot identify word boundaries, and clip-level inference may be slower than capture. These
limits are surfaced in the UI; no deduplication heuristic will silently rewrite model text.
