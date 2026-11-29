# Feature Specification: Automatic Live Fingerspelling Mode

**Feature Branch**: `002-live-camera-translation`

**Created**: 2026-11-03

**Status**: Superseded — archived

> **Superseded on 2026-11-29:** Webcam/live translation is outside the active product scope. The current workflow processes an uploaded or recorded clip, then reviews and confirms the transcript. See `PRODUCT.md`; keep this specification as historical context.

**Input**: User wants a second application tab for automatic live translation alongside the existing upload-and-process workflow, with segment boundaries detected from movement and pauses rather than a repeating timer.

## User Scenarios & Testing

### User Story 1 - Start automatic live recognition (Priority: P1)

As a viewer, I want to start my webcam once and receive draft recognition when I sign and pause, so I can follow the output without recording and submitting one complete video or waiting for fixed five-second windows.

**Why this priority**: This is the requested second workflow and the core distinction from the existing upload flow.

**Independent Test**: With the local recognition service ready, start live mode, make a short signing movement, pause, and see a real model response for a captured segment.

**Acceptance Scenarios**:

1. **Given** live mode is idle, **When** the viewer chooses Start live, **Then** the browser asks for camera access if needed and the interface shows that video-only capture is active.
2. **Given** live capture is active, **When** the viewer signs and then keeps the camera image still for about two seconds, **Then** the application submits that variable-length segment to the selected available model and waits for new movement before beginning the next segment.
3. **Given** a model request is still running when later segments finish, **When** the bounded processing capacity is full, **Then** the application skips the excess segment and visibly records that it was skipped instead of growing an unbounded queue.

---

### User Story 2 - Review the live draft and keep final text (Priority: P2)

As a viewer, I want outputs from completed segments to appear in an editable live draft that I can review and confirm when I stop.

**Why this priority**: Automatic output is useful only if the viewer can identify model errors and decide what text to keep.

**Independent Test**: Receive at least two segment predictions, stop capture, edit the assembled draft, confirm it, then undo or clear the final text.

**Acceptance Scenarios**:

1. **Given** a segment prediction succeeds, **When** the API returns, **Then** the result, model, segment order, and latency appear in the live panel and the raw output is added to the editable draft.
2. **Given** live capture is active, **When** the viewer stops, **Then** capture ends, a usable current segment is submitted, and already queued requests are allowed to finish.
3. **Given** the viewer edits the assembled draft, **When** they confirm it, **Then** the edited text is added to the existing final-text workflow and can be undone or cleared.

---

### User Story 3 - Switch between clip and live workflows safely (Priority: P3)

As a viewer, I want separate Clip and Live tabs so I can choose the workflow that matches how I am signing.

**Why this priority**: The existing upload workflow must remain available while the new camera workflow is introduced.

**Independent Test**: Switch between Clip and Live while idle and verify that the existing clip upload, prediction review, and confirmed text still work.

**Acceptance Scenarios**:

1. **Given** the application is idle, **When** the viewer selects either tab, **Then** only that workflow's controls are shown and its purpose is clear.
2. **Given** live capture is active, **When** the viewer tries to switch workflow, **Then** switching is unavailable until capture is stopped.
3. **Given** the local service is unavailable, **When** the viewer opens Live, **Then** the UI explains that local recognition must be started and does not fabricate results.

## Edge Cases

- Camera permission is denied, the camera has no video track, or the track ends during capture.
- Motion never crosses the detector threshold, the recorded segment is empty or too short, or the browser does not support MediaRecorder.
- A static hand pose may be treated as a pause; unrelated movement or lighting changes may delay segment boundaries.
- A continuous segment reaches the technical maximum duration and must be safely split.
- Inference takes longer than the rate of completed segments and the bounded queue becomes full.
- The local service rejects a segment or returns an empty prediction.
- Stop is pressed while a request is running; that request may finish, but no new segments are captured.
- Clear is pressed while requests are in flight; stale results from the cleared session must not reappear in the draft.
- A movement-based segment can still cut across a word or combine multiple signs; it must not be labeled as a word.

## Requirements

### Functional Requirements

- **FR-001**: The application MUST provide separate Clip and Live tabs and preserve the existing clip workflow.
- **FR-002**: Live capture MUST start only after an explicit user action and MUST request camera video without requesting audio.
- **FR-003**: Live mode MUST start recording after detecting sustained image movement and MUST end a segment after approximately two seconds without detected movement; segment duration MUST NOT be divided by a repeating five-second timer.
- **FR-004**: Each completed segment MUST be sent to a model listed as available by the existing local recognition service; no mock output may be shown as inference.
- **FR-005**: The live panel MUST show capture state, segment sequence, queue or skipped state, model result, and processing latency.
- **FR-006**: Predictions MUST be shown as an editable, unconfirmed draft. The viewer MUST be able to confirm it into the existing final-text workflow.
- **FR-007**: Stop MUST end capture, submit a usable current segment, and allow accepted requests to finish. Clear MUST prevent stale responses from being appended afterward.
- **FR-008**: Pending media and request work MUST be bounded; when capacity is full, a segment MUST be skipped visibly rather than accumulating without limit.
- **FR-009**: The UI MUST disclose that pixel-motion boundaries are only a heuristic, do not detect semantic word boundaries, and can be affected by still poses or background motion.
- **FR-010**: Live video MUST be sent only to the configured local API, must not include microphone audio, and must not be retained by the frontend after inference completes or work is discarded.
- **FR-011**: Live mode MUST remain labeled as experimental fingerspelling recognition and MUST NOT claim general ASL translation or character-level streaming.

### Key Entities

- **Live Session**: A user-started camera session with active, stopped, or error state and a selected recognition model.
- **Live Segment**: A variable-length video part bounded by detected movement and a pause, with order, processing state, optional prediction, and latency.
- **Live Draft**: The editable, unconfirmed text assembled from returned segment predictions.

## Success Criteria

### Measurable Outcomes

- **SC-001**: A viewer can switch between Clip and Live modes without losing the existing clip workflow.
- **SC-002**: With a ready local service, Live mode automatically submits a segment after movement pauses, without requiring a repeating timer or manual clip submission.
- **SC-003**: At most two live segments are processing or waiting at once; any additional segment is visibly marked as skipped.
- **SC-004**: A viewer can stop a session, edit its accumulated draft, confirm it, and use Undo or Clear on the final text.
- **SC-005**: The interface never describes a motion boundary as a word or describes model output as verified ASL translation.

## Assumptions

- Live mode in this feature means continuous webcam capture in the existing React application. YouTube tab capture remains a separate extension workflow.
- The current recognizer processes complete video segments and does not provide in-progress partial output. Live mode reuses the existing local API and does not add a streaming recognizer.
- A lightweight frame-difference heuristic starts and ends segments from visible pixel motion. It does not know when a sign, word, or sentence begins or ends.
- The segmenter ends after about two seconds without detected movement and imposes a separate technical maximum duration below the API limit.
- The recognizer may be slower than the rate of completed segments. The UI prioritizes bounded memory and honest skipped-segment reporting over implying zero-latency output.
- Predictions are provisional. Human review remains necessary, and feature compatibility is still unverified.
