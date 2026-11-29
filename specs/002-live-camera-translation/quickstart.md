# Quickstart: Automatic Live Fingerspelling Mode

## Prerequisites

- Start the local FastAPI service using the prepared `.venv-p4` environment and the required checkpoint/MediaPipe model.
- Open the React application at `http://127.0.0.1:5173/` in a browser with webcam and MediaRecorder support.
- Use a short fingerspelling sample with known reference text for comparison.

## Try Live mode

1. Check that the service indicator says **Online** and that a recognition model is available.
2. Open the **Live** tab. It detects activity automatically; there is no recurring five-second window setting.
3. Choose **Start live** and grant camera permission. The app does not request microphone audio.
4. Fingerspell toward the camera. Recording begins after sustained visible movement. When the image has no detected movement for about two seconds, that segment is sent to the local recognizer. A later movement starts another segment.
5. Watch the ordered segment timeline. If the model is still busy, excess segments are marked as skipped rather than silently queued without limit.
6. Choose **Stop live**. Wait for accepted requests to finish, review/edit the assembled draft, then confirm it into Final text if you want to keep it.
7. Compare each per-segment result with the known transcript. A prediction appearing in the UI is not proof of recognition accuracy.

## Expected behavior and limitations

- Live mode uses complete variable-length video requests to the existing local API; it does not stream partial characters.
- Boundaries use frame-to-frame pixel changes, not ASL meaning. A held pose may be treated as a pause after about two seconds; background movement or lighting changes may delay a boundary.
- Continuous activity is split at a separate technical maximum duration below the API limit.
- Results may arrive later than the signing. The bounded queue may skip segments and reports each skip.
- Concatenated text may contain repeated, missing, or incorrect characters. The live draft is editable and unconfirmed.
- The existing Clip tab remains available and continues to process a complete uploaded or recorded clip.
- Camera capture is user-initiated, video-only, and limited to the local API. Backend temporary uploads are deleted after processing.
