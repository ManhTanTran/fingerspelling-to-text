# Feature Specification: YouTube Fingerspelling Captions

**Feature Branch**: `001-youtube-fingerspelling-captions`

**Created**: 2026-11-03

**Status**: Superseded — archived

> **Superseded on 2026-11-29:** YouTube caption extension work is outside the active product scope. See `PRODUCT.md` for the current upload/record-and-review workflow. Keep this specification as historical context; do not treat its acceptance criteria as current release requirements.

**Input**: User wants to try an extension that shows text for ASL fingerspelling in YouTube videos, either while watching or one word segment at a time in a short clip, then assembles the recognized words into a sentence.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Recognize a YouTube fingerspelling segment (Priority: P1)

As a viewer who does not know ASL, I want to start captions for a YouTube video and submit a visible fingerspelling segment so I can read the model's draft without first knowing the signed word.

**Why this priority**: This is the core demonstration of the extension and turns a video segment into reviewable text.

**Independent Test**: On a YouTube video with a labeled ASL fingerspelling sample, start the extension, mark one segment of any duration, and see the actual local recognizer result appear in the side panel.

**Acceptance Scenarios**:

1. **Given** a supported YouTube watch page and a ready local recognition service, **When** the viewer explicitly starts capture, **Then** the side panel shows that capture is active.
2. **Given** capture is active, **When** the viewer marks the end of a fingerspelling segment, **Then** the extension submits that segment and shows the recognizer's returned draft and model name.
3. **Given** the viewer is watching a 40-second video, **When** they mark several word segments, **Then** each segment is processed independently and no fixed five-second boundary is imposed.
4. **Given** capture is active, **When** the segment is submitted, **Then** YouTube audio remains audible and is not included in the recognition upload.

---

### User Story 2 - Review and assemble a sentence (Priority: P2)

As a viewer, I want to correct each draft and confirm it into a running sentence so I can keep the final text that makes sense to me.

**Why this priority**: Model output can be wrong, and the viewer may not know ASL well enough to trust an unreviewed prediction.

**Independent Test**: Submit two labeled fingerspelling segments, edit one result, confirm both, then undo and clear the accumulated text.

**Acceptance Scenarios**:

1. **Given** a segment draft is displayed, **When** the viewer edits and confirms it, **Then** the edited text is appended to the sentence.
2. **Given** confirmed words exist, **When** the viewer chooses Undo, **Then** the most recent confirmation is removed and earlier text remains.
3. **Given** a draft or sentence exists, **When** the viewer chooses Clear, **Then** the draft and confirmed text are cleared.
4. **Given** the viewer edits a recognizer result, **When** they confirm it, **Then** the raw recognizer result remains identifiable and the sentence contains the viewer-edited text with a word separator.

---

### User Story 3 - Understand capture scope and status (Priority: P3)

As a viewer, I want clear permission, processing, and limitation messages so I know what is being captured and what the result can mean.

**Why this priority**: Tab capture and experimental recognition need visible user control and honest limits.

**Independent Test**: Open the extension on a non-YouTube page, with the local service stopped, and during capture; each state must show a clear action or error.

**Acceptance Scenarios**:

1. **Given** the current page is not a supported YouTube watch page, **When** the viewer opens the extension, **Then** capture cannot start and the reason is shown.
2. **Given** the recognition service is unavailable, **When** the viewer checks readiness or submits a segment, **Then** an actionable connection error is shown and confirmed text is preserved.
3. **Given** capture is active, **When** the viewer stops it or leaves the supported page, **Then** media capture ends and the panel reports that it has stopped.
4. **Given** the viewer stops capture with an unsubmitted segment, **When** the session ends, **Then** its media is discarded and no media remains in persistent storage.
5. **Given** a video contains ordinary ASL signs, **When** the viewer opens the extension, **Then** the panel identifies its fingerspelling-only scope and does not label output as a full ASL translation.

### Edge Cases

- The selected segment contains no visible signing hand, is empty, or is too short for the recognizer.
- The tab is paused, navigated away from YouTube, closed, or switched during capture.
- A model is listed by the service but fails to load for a segment.
- Recognition is still processing when the viewer tries to submit another segment.
- The video contains ordinary ASL signs rather than fingerspelling; the extension must not present a fingerspelling model result as a full-language translation.
- A result is empty or contains characters the viewer does not want to keep.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The extension MUST be available only for supported YouTube video pages and MUST explain why capture is unavailable elsewhere.
- **FR-002**: The extension MUST begin tab capture only after an explicit viewer action and MUST display an active-capture indicator.
- **FR-003**: The extension MUST capture video without recording tab audio and MUST keep YouTube audio playback available.
- **FR-004**: The viewer MUST be able to mark the end of each fingerspelling segment; segment duration MUST be variable and MUST NOT be split at a fixed five-second interval.
- **FR-005**: Each submitted segment MUST be sent to a real model exposed by the local recognition service; mock predictions MUST NOT be shown as model results.
- **FR-006**: The side panel MUST show processing state, raw model output, model identity, and actionable errors.
- **FR-007**: The viewer MUST be able to edit a segment draft and confirm it into a running sentence.
- **FR-008**: Confirmed segment text MUST be separated into words, while raw model output remains distinguishable from viewer-edited text.
- **FR-009**: The viewer MUST be able to undo the latest confirmation and clear the current draft and sentence.
- **FR-010**: The extension MUST identify the feature as experimental ASL fingerspelling recognition and MUST NOT claim to translate general ASL sentences.
- **FR-011**: Captured media MUST stay on the local machine, MUST NOT be retained after its segment is processed or discarded, and MUST NOT be sent to third-party services.
- **FR-012**: Stopping capture MUST stop the media tracks and discard any unsubmitted segment.

### Key Entities *(include if data involved)*

- **Capture Session**: A viewer-authorized period of YouTube video capture with an active/inactive state and an unsubmitted segment buffer.
- **Segment Draft**: The raw recognizer output for one viewer-marked time range, with editable text and pending/confirmed/discarded state.
- **Confirmed Sentence**: The ordered text assembled from segment drafts that the viewer has confirmed, with undo history for the latest change.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a supported YouTube video with a ready local service, a viewer can start and stop capture and see the correct status in the side panel.
- **SC-002**: On a labeled 40-second fingerspelling clip divided by the viewer into at least six segments, each submitted segment produces a result from the selected local model and the results can be assembled into one sentence.
- **SC-003**: The viewer can edit a draft, confirm at least three segments, undo the latest confirmation, and clear the sentence without losing earlier confirmed text before Undo is used.
- **SC-004**: When the service is unavailable or capture is unsupported, the extension displays an actionable message and preserves already confirmed text.
- **SC-005**: After a session stops, no captured video remains in persistent storage.

## Assumptions

- The first version targets desktop Chrome 116 or newer with support for a persistent side panel and tab capture.
- The viewer starts a local recognition service that exposes at least one recognizer for video segments.
- The first version recognizes ASL fingerspelling clips only; it does not translate ordinary continuous ASL signs or spoken language.
- Viewers mark word or phrase boundaries themselves. Automatic pause-based segmentation can be evaluated later; fixed-duration chunking is not used as a proxy for word boundaries.
- The first version uses a local recognizer that is already available in the project. A candidate model must not be presented as active until it is connected and measured.
- Evaluation uses clips with known reference text. YouTube speech captions are not treated as ground truth for ASL interpretation.
