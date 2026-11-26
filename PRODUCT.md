# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

People who use ASL and people who do not know ASL, communicating through a shared text draft.

## Product Purpose

FSboard is an experimental sign-to-text workspace. It lets a signer submit a clip or use a webcam, review the recognizer's draft, edit it, and confirm the text to keep. Success means the two people can inspect and correct the text together instead of treating a model prediction as authoritative.

## Operating Context

- Clip workflow: upload an MP4/WebM clip or record with the webcam, choose the recognition task and available model, run recognition, review/edit the draft, and confirm it into final text.
- Live workflow: start webcam capture once; pixel-motion pauses create segments for recognition. Review the assembled editable draft, confirm it, then copy or edit the final text.
- The main web app is in scope for this UI work. The YouTube browser extension is a separate surface.

## Capabilities and Constraints

- The clip workflow includes upload, camera recording, preview, retry, task/model/hand selection, editable raw output, processing details, confirmation, copy, undo, clear, and confirmed phrase removal.
- The live workflow includes camera preview, automatic movement-based segmentation, model/hand selection, segment status and timing, editable draft, confirmation, copy, undo, clear, and confirmed phrase removal.
- The continuous ASL route is experimental and may depend on local model configuration. Live boundaries are based on visible pixel movement rather than sign semantics.
- Recognition output is a draft that requires human review. The UI must not present text as verified or automatically speak unconfirmed text.
- Feature compatibility with training data is not verified unless the current API explicitly reports otherwise.

## Evidence on Hand

- Existing React implementation: `frontend/src/App.tsx` and `frontend/src/api.ts`.
- Existing frontend interaction tests: `frontend/src/App.test.tsx` and `frontend/src/liveTranscript.test.ts`.
- Existing runtime reports and model limitations are documented under `docs/`.
- No user research, accessibility study, or claim of ASL translation accuracy is available in this checkout.

## Product Principles

- Keep machine output editable and distinct from confirmed text.
- Make capture, processing, review, and confirmation states easy to distinguish.
- Explain experimental behavior and limitations next to the relevant action.
- Keep clip and live workflows easy to switch between without hiding their current state.
- Preserve keyboard access, semantic labels, and responsive use.

## Accessibility & Inclusion

Keep controls keyboard-operable, retain visible focus indicators and accessible names, and do not rely on color alone for state. The interface supports communication between signers and non-signers; it does not claim to replace a qualified interpreter.
