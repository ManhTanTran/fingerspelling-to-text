# Tasks: YouTube Fingerspelling Captions

**Input**: Design documents from `/specs/001-youtube-fingerspelling-captions/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`,
`contracts/local-recognition-api.md`

**Tests**: Automated tests were not requested; tasks focus on the feature and the manual
validation guide.

**Organization**: Tasks are grouped by user story so each slice can be reviewed independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Parallelizable task touching separate files with no incomplete dependency.
- **[Story]**: User story phase label (`US1`, `US2`, `US3`).
- Every task includes the file paths it changes.

## Phase 1: Setup

**Purpose**: Add an isolated extension package without changing the existing React or API flow.

- [x] T001 Create the unpacked extension folder and Vietnamese setup/limitations guide in `extensions/youtube-fingerspelling/README.md`.
- [x] T002 Add the Manifest V3 configuration, YouTube scope, side panel, and minimum required permissions in `extensions/youtube-fingerspelling/manifest.json`.

## Phase 2: Foundational

**Purpose**: Implement safe tab-capture lifecycle and the existing local API boundary.

- [x] T003 Implement active-YouTube-tab validation, side-panel routing, offscreen document lifecycle, and capture messages in `extensions/youtube-fingerspelling/service-worker.js`.
- [x] T004 Implement video-only stream setup, WebM segment recording, boundary rotation, ordered inference queue, and media cleanup in `extensions/youtube-fingerspelling/offscreen.js` and `extensions/youtube-fingerspelling/offscreen.html`.
- [x] T005 Implement bounded local `/health` and `/predict` requests, model availability parsing, and actionable API errors in `extensions/youtube-fingerspelling/api.js`.

**Checkpoint**: Capture and inference transport are ready for the independently reviewable user stories.

## Phase 3: User Story 1 - Recognize a YouTube fingerspelling segment (Priority: P1) 🎯 MVP

**Goal**: Start capture on a YouTube video, mark a variable-length segment, and see the real local model result.

**Independent Test**: With the API ready and a labeled YouTube fingerspelling clip open, start capture, mark one segment, and see the returned model prediction and model name in the side panel.

### Implementation for User Story 1

- [x] T006 [US1] Build the Vietnamese side-panel structure and capture/model status regions in `extensions/youtube-fingerspelling/sidepanel.html` and `extensions/youtube-fingerspelling/sidepanel.css`.
- [x] T007 [US1] Implement readiness lookup, available-model selection, explicit Start/Stop, active-tab validation, and state messages in `extensions/youtube-fingerspelling/sidepanel.js`.
- [x] T008 [US1] Implement the “Nhận dạng đoạn này” control, per-segment processing state, raw prediction/model/latency display, and local-service errors in `extensions/youtube-fingerspelling/sidepanel.js` and `extensions/youtube-fingerspelling/sidepanel.css`.

**Checkpoint**: One real marked segment can produce one real API draft without fixed five-second chunking.

## Phase 4: User Story 2 - Review and assemble a sentence (Priority: P2)

**Goal**: Edit each draft, confirm words into a sentence, undo the latest change, and clear the session text.

**Independent Test**: Submit two segments, edit and confirm both, then use Undo and Clear from the side panel.

### Implementation for User Story 2

- [x] T009 [US2] Add separate raw and editable draft fields, edit/confirm behavior, and ordered word assembly in `extensions/youtube-fingerspelling/sidepanel.html` and `extensions/youtube-fingerspelling/sidepanel.js`.
- [x] T010 [US2] Add confirmation history, Undo, and Clear behavior for the current session in `extensions/youtube-fingerspelling/sidepanel.js` and `extensions/youtube-fingerspelling/sidepanel.css`.

**Checkpoint**: Confirmed segment text remains editable as a sentence and model output is not silently rewritten.

## Phase 5: User Story 3 - Understand capture scope and status (Priority: P3)

**Goal**: Explain unsupported pages, permissions, local processing, errors, and the fingerspelling-only limit.

**Independent Test**: Open the panel on an unsupported page and with the local API stopped; verify clear messages and preserved confirmed text.

### Implementation for User Story 3

- [x] T011 [US3] Add unsupported-page guidance, capture/privacy indicators, local-service troubleshooting, and the fingerspelling-only disclaimer in `extensions/youtube-fingerspelling/sidepanel.html`, `extensions/youtube-fingerspelling/sidepanel.js`, and `extensions/youtube-fingerspelling/sidepanel.css`.
- [x] T012 [US3] Ensure navigation, tab close, Stop, and failed capture terminate tracks and discard any unsubmitted segment in `extensions/youtube-fingerspelling/service-worker.js` and `extensions/youtube-fingerspelling/offscreen.js`.
- [x] T013 [US3] Document load-unpacked installation, local API startup, segment review, scope, and cleanup steps in `extensions/youtube-fingerspelling/README.md` and `specs/001-youtube-fingerspelling-captions/quickstart.md`.

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies.
- **Foundational (Phase 2)**: Depends on Setup and blocks user stories.
- **US1 (Phase 3)**: Depends on capture lifecycle and local API transport.
- **US2 (Phase 4)**: Depends on US1 drafts.
- **US3 (Phase 5)**: Depends on capture and side-panel flows.

### User Story Dependencies

- **US1 (P1)**: First usable slice; can be demonstrated with one labeled fingerspelling segment.
- **US2 (P2)**: Depends on US1 draft results; adds the reviewed sentence workflow.
- **US3 (P3)**: Uses the same panel and capture lifecycle to make permission and limitation states clear.

### Parallel Opportunities

- T001 and T002 can be prepared independently.
- T006 layout and T005 API adapter use separate files and can be implemented independently after the foundation is defined.
- US2 and US3 are separate concerns but should follow US1 because both rely on its panel state model.

## Implementation Strategy

### MVP First

1. Complete Setup and Foundational tasks.
2. Complete US1 and manually load the extension with one labeled fingerspelling clip.
3. Add US2 review and sentence assembly.
4. Add US3 permission, privacy, and error messaging.

## Notes

- Task wording follows the checklist format and includes exact file paths.
- No automated test tasks are included because they were not requested.
- The current API's clip-level latency is measured and shown; the extension must not claim character-level live translation.
