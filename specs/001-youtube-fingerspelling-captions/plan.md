# Implementation Plan: YouTube Fingerspelling Captions

**Branch**: `ui/capture-review-flow` | **Date**: 2026-11-03 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-youtube-fingerspelling-captions/spec.md`

## Summary

Build a desktop Chrome extension side panel that captures a YouTube tab only after the
viewer starts it, lets the viewer mark variable-length fingerspelling segments, and sends
each completed segment to the existing local recognition API. The panel shows the real
model draft, supports correction and confirmation, and assembles confirmed words. It is a
segment-at-a-time fingerspelling aid, not a streaming ASL translator.

## Technical Context

**Language/Version**: Browser extension JavaScript (ES modules, Manifest V3); Python 3.10+ existing API

**Primary Dependencies**: Chrome `sidePanel`, `tabCapture`, and `offscreen` APIs; existing FastAPI `/health` and `/predict`

**Storage**: Capture and segment buffers in memory only; existing API removes temporary uploads after inference

**Testing**: Manual quickstart scenarios; automated tests were not requested

**Target Platform**: Desktop Chrome 116+ with Manifest V3 and a locally running recognition API

**Project Type**: Browser extension alongside existing React and FastAPI applications

**Performance Goals**: Show capture state immediately and show a segment result as soon as the local API returns; record actual API latency, without claiming real-time character latency

**Constraints**: Local processing only; no audio capture or persistent video; manual variable-length segment boundaries; API currently recognizes complete clips and does not stream partial hypotheses; retain human review

**Scale/Scope**: One viewer, one active YouTube tab, and one segment request at a time in the initial prototype

## Constitution Check

| Constitution principle | Gate | Status |
| --- | --- | --- |
| I. State the Recognition Scope Honestly | Keep the extension explicitly limited to fingerspelling and label output as a draft. | PASS |
| II. Preserve Model and Preprocessing Contracts | Reuse the existing API contract; do not alter model preprocessing or claim unverified compatibility. | PASS |
| III. Keep Video Local and Ephemeral | Capture video only, call loopback API, and clear media after processing or discard. | PASS |
| IV. Keep Human Review in the Loop | Keep raw model output separate from edited text and require confirmation. | PASS |
| V. Make Bounded, Compatible Changes | Add an isolated extension package; preserve existing clip UI and API. | PASS |

No constitution violations are introduced by the proposed design.

## Project Structure

### Documentation (this feature)

```text
specs/001-youtube-fingerspelling-captions/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
```

### Source Code (repository root)

```text
extensions/youtube-fingerspelling/
├── manifest.json
├── service-worker.js
├── offscreen.html
├── offscreen.js
├── sidepanel.html
├── sidepanel.js
├── sidepanel.css
└── README.md

backend/app/main.py                 # Existing /health and /predict contract
frontend/src/                       # Existing React clip workflow remains intact
```

**Structure Decision**: Keep the extension as a plain JavaScript Manifest V3 package in
`extensions/youtube-fingerspelling/`. A side panel avoids injecting caption UI into the
captured YouTube pixels. The extension service worker owns tab permissions and offscreen
lifecycle; the offscreen page owns the media stream, `MediaRecorder`, and local API
requests. The existing backend remains the inference boundary and existing React app is
not modified for this first slice.

## Complexity Tracking

No constitution exceptions required.
