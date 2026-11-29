# Research: Automatic Live Fingerspelling Mode

## Existing project behavior

- The React application already requests webcam access after an explicit button press and can record a complete clip for review.
- The local API exposes model readiness through `/health` and accepts a complete video through `recognizeVideo` / `/predict`.
- A prediction response includes the raw string, selected model, device, processing latency, frame counts, and hand-detection rate.
- There is no streaming endpoint or partial-hypothesis contract in the current API.

## Decisions

1. Keep the new experience inside the React app as a second tab; leave the separate YouTube extension workflow alone.
2. Reuse the existing local inference function. Detect visible motion from a downsampled camera preview and start a MediaRecorder segment after sustained motion.
3. End a segment after about two seconds without detected movement. Apply a separate maximum segment duration below the API's limit as a safety cap; do not rotate segments at a recurring five-second cadence.
4. Submit segments serially and cap total in-flight plus queued work at two. If the model falls behind, visibly skip excess segments rather than retaining an unbounded amount of media.
5. Keep each returned result in an ordered live timeline and append raw predictions to an editable, unconfirmed draft. Do not attempt language-aware deduplication or label segments as words.
6. On Stop, finalize a usable active segment and let accepted requests finish. Clearing the live draft invalidates outstanding responses from that session.
7. Continue to use user-controlled browser camera permission, video-only capture, and the existing final-text Undo/Clear workflow.

## Risks and limits

- Frame-difference motion is a heuristic: a held pose can be mistaken for a pause, while body/background movement or lighting changes can postpone a boundary.
- The detector does not identify signs, words, or sentences and can split or combine linguistic units.
- Clip-level inference latency may exceed the duration between pauses; skipped segments and delayed output remain possible.
- Concatenated predictions can repeat or omit letters at segment boundaries. UI copy must call the text a draft and preserve per-segment output for review.
- Feature parity with the training coordinates remains unverified; no preprocessing or model changes are included.
