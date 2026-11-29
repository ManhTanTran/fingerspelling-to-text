# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

People who use ASL and people who do not know ASL, communicating through a shared text draft.

## Product Purpose

FSboard is an experimental ASL video-to-text workspace. A signer can submit a short clip containing one sentence or a longer recorded video. The system creates an editable English draft or timestamped transcript for review and confirmation, with a large audience-facing display for the text they approve.

## Operating Context

- Video workflow: upload or record a short one-sentence clip or a complete longer video, run recognition, review/edit the draft or transcript, then confirm the text to keep.
- For longer videos, DGS proposes sentence boundaries and Uni-Sign translates each segment; the result includes a segment timeline and assembled transcript.
- The current API accepts up to 100 MB and 120 seconds. Longer videos require a separately validated chunking path.
- Webcam streaming and live YouTube translation are outside the current product scope. The YouTube extension is a retained experiment, not an active product surface.

## Capabilities and Constraints

- The video workflow includes upload, optional short camera recording, preview, retry, model/task selection where available, editable raw output, processing details, segment timestamps, confirmation, copy, undo, clear, and confirmed phrase removal.
- Continuous ASL translation is experimental and depends on local model configuration. DGS boundaries are estimates; they are not verified sentence annotations.
- The current DGS segmenter can split a short one-sentence clip into several segments; short-clip routing has not been validated and transcript quality remains poor in the small real-video pilot.
- OpenRouter video review is an API/research experiment, not a default UI feature. It is disabled unless explicitly requested; enabling it sends resized silent segments and draft text to the provider.
- Recognition output is a draft that requires human review. The UI must not present text as verified or automatically speak unconfirmed text.
- Feature compatibility with training data is not verified unless the current API explicitly reports otherwise.

## Evidence on Hand

- Existing React implementation: `frontend/src/App.tsx` and `frontend/src/api.ts`.
- Existing frontend interaction tests: `frontend/src/App.test.tsx`. The earlier live transcript test file was removed with the retired Live workflow.
- Existing runtime reports and model limitations are documented under `docs/`.
- No user research, accessibility study, or claim of ASL translation accuracy is available in this checkout.

## Product Principles

- Keep machine output editable and distinct from confirmed text.
- Make capture, processing, review, and confirmation states easy to distinguish.
- Explain experimental behavior and limitations next to the relevant action.
- Keep one-sentence clips and longer-video transcript processing clear as two input scales in the same upload/review workflow.
- Preserve keyboard access, semantic labels, and responsive use.

## Accessibility & Inclusion

Keep controls keyboard-operable, retain visible focus indicators and accessible names, and do not rely on color alone for state. The interface supports communication between signers and non-signers; it does not claim to replace a qualified interpreter.
