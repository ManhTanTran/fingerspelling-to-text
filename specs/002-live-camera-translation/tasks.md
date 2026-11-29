# Tasks: Automatic Live Fingerspelling Mode

**Input**: Design documents from `/specs/002-live-camera-translation/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`

**Tests**: Automated tests were not requested; no test tasks are included.

## Phase 1: Live mode controls

**Purpose**: Expose two distinct, accessible workflows while preserving Clip mode.

- [x] T001 Add Clip and Live mode tabs and mode-specific workflow status in `frontend/src/App.tsx`.
- [x] T002 Add responsive tab styling and active/disabled states in `frontend/src/styles.css`.

## Phase 2: User Story 1 - Automatic live recognition (Priority: P1)

**Goal**: Start webcam capture and automatically send motion-bounded segments to the real local model.

**Independent Test**: With `/health` ready, start live mode, sign, pause for about two seconds, and see an actual prediction or an explicit error/skip result.

- [x] T003 [US1] Implement video-only webcam start, motion-triggered variable-length recording, pause-based segment boundaries, and final active-segment handling in `frontend/src/App.tsx`.
- [x] T004 [US1] Add a sequential two-segment backpressure limit, visible skipped/error timeline entries, and local inference latency display in `frontend/src/App.tsx`.
- [x] T005 [US1] Add live preview, automatic-segmentation status, capture controls, and truthful motion-heuristic guidance in `frontend/src/App.tsx` and `frontend/src/styles.css`.

## Phase 3: User Story 2 - Review live text (Priority: P2)

**Goal**: Accumulate raw outputs into an editable draft and let the viewer keep reviewed text.

**Independent Test**: Receive two segment predictions, stop, edit the assembled text, confirm it, and use Undo/Clear.

- [x] T006 [US2] Implement ordered raw-output accumulation and editable live draft in `frontend/src/App.tsx`.
- [x] T007 [US2] Connect live draft confirmation, Undo, and Clear to the existing final-text workflow in `frontend/src/App.tsx`.
- [x] T008 [US2] Invalidate in-flight results on Clear and clean up animation-frame detection, recorder, and camera tracks on stop/unmount in `frontend/src/App.tsx`.

## Phase 4: User Story 3 - Safe workflow switching and guidance (Priority: P3)

**Goal**: Keep Clip and Live independent and explain service, camera, and recognition limits.

**Independent Test**: Switch modes while idle, deny camera permission, stop the API, and verify clear state messages without changing the existing clip workflow.

- [x] T009 [US3] Preserve existing clip behavior and prevent mode changes while either workflow is recording or processing in `frontend/src/App.tsx`.
- [x] T010 [US3] Document live mode setup, expected latency, motion-boundary limits, and manual review in `specs/002-live-camera-translation/quickstart.md`.

## Dependencies

- Setup tasks T001-T002 precede live UI tasks.
- US1 capture and bounded queue (T003-T005) precede US2 draft assembly (T006-T008).
- US3 workflow switching and guidance (T009-T010) depend on the live capture state.
- No automated test tasks are included because testing was not requested.
