# Research: YouTube Fingerspelling Captions

## Decisions

### Use a Chrome side panel for controls and captions

- **Decision**: Use a persistent extension side panel beside the YouTube tab.
- **Rationale**: The side panel remains separate from the tab's video pixels, so captions and
  controls do not obscure or become part of the captured signing image. Chrome's Side Panel
  API is available in Chrome 114+ and supports extension pages with Chrome API access.
- **Alternatives considered**: Inject an overlay into the YouTube page. Rejected for the
  first version because an overlay may cover the signing hand or appear in captured frames.
- **Source**: [Chrome Side Panel API](https://developer.chrome.com/docs/extensions/reference/api/sidePanel/)

### Capture only after a viewer action

- **Decision**: Start `tabCapture` only from the side panel's explicit Start button. Bind the
  resulting stream to the active YouTube tab and stop it on Stop, tab navigation, or tab close.
- **Rationale**: Chrome requires a user action before `tabCapture` can access tab media.
  Limiting access to the active supported tab and using local backend host permissions keeps
  the extension's scope narrow.
- **Alternatives considered**: Capture automatically on every YouTube page. Rejected because
  it would remove user control and capture pages the viewer did not choose.
- **Sources**: [Chrome `tabCapture`](https://developer.chrome.com/docs/extensions/reference/api/tabCapture/),
  [Chrome permission declarations](https://developer.chrome.com/docs/extensions/develop/concepts/declare-permissions/)
- **Compatibility note**: Use Chrome 116+ so stream IDs can be consumed by the offscreen
  document under the current tab-capture restrictions.

### Use the existing clip API as the recognizer boundary

- **Decision**: Record one viewer-marked segment into a complete WebM clip and send it to the
  existing `POST /predict` endpoint. Use `GET /health` to populate available model choices.
- **Rationale**: The current FastAPI endpoint accepts a complete MP4/WebM upload and returns
  one complete prediction. It removes the temporary file after inference. Reusing it avoids
  changing model preprocessing or the React clip flow.
- **Alternatives considered**: Add an unverified streaming endpoint or pretend existing
  models return live partial text. Rejected because no model currently exposed by this API
  has a streaming contract.
- **Local evidence**: `backend/app/main.py` defines `/health`, `/model-info`, and
  `POST /predict`; `frontend/src/api.ts` posts `file`, optional `hand`, and `model`.

### Let the viewer mark variable-length segments

- **Decision**: The viewer clicks “Nhận dạng đoạn này” at the desired word or phrase boundary.
  Capture restarts immediately for the next segment; requests are processed in order and the
  panel displays pending status.
- **Rationale**: A fixed five-second split can cut through a signed word. The current API
  needs a complete clip; explicit boundaries are reviewable and do not claim automatic word
  segmentation.
- **Alternatives considered**: Split every five seconds. Rejected because signing speed and
  word duration vary. Automatic motion-pause segmentation is deferred until it can be measured
  against labeled samples.

### Keep captures local and transient

- **Decision**: Capture video only, do not capture audio, keep WebM blobs in extension memory,
  post only to the loopback API, and clear each blob after processing or discard.
- **Rationale**: The app already processes local uploads and uses a temporary file removed
  after inference. A loopback-only request avoids sending user media to third parties.
- **Risk to verify in Chrome**: Browser local-network permission behavior may vary by version.
  The extension must catch denied or blocked requests and explain how to allow its local
  recognition service.
- **Sources**: [Chrome extension network requests](https://developer.chrome.com/docs/extensions/develop/concepts/network-requests/),
  [Chrome Local Network Access guide](https://developer.chrome.com/docs/modern-web-guidance/guides/security/local-network-access)

### Keep the initial feature scoped to fingerspelling

- **Decision**: Label the extension “ASL fingerspelling” and show model predictions as drafts.
  Do not call it a general ASL translator.
- **Rationale**: FSBoard targets ASL fingerspelling as text entry; its paper describes this as
  a limited step toward broader sign-language translation. MiCT-RANet is not present in this
  checkout or exposed by the current API. The first extension version uses only models that
  `/health` reports as available.
- **Sources**: [FSBoard CVPR paper](https://openaccess.thecvf.com/content/CVPR2025/html/Georg_FSboard_Over_3_Million_Characters_of_ASL_Fingerspelling_Collected_via_Smartphones_CVPR_2025_paper.html),
  [MiCT-RANet repository](https://github.com/fmahoudeau/MiCT-RANet-ASL-FingerSpelling)

## Implementation Notes

- An extension service worker validates the active tab and coordinates capture lifecycle.
- An offscreen extension page consumes the stream ID, owns `MediaRecorder`, and performs
  requests to `http://127.0.0.1:8000` using declared host permissions.
- The side panel owns draft editing, confirmation, sentence assembly, Undo, and Clear.
- The local API remains the only recognition boundary in this feature. No model artifact,
  checkpoint, dataset, or third-party MiCT source is copied into the extension.
- The project's known 45-second model latencies make whole-clip processing unsuitable for a
  live claim. Segment mode exposes real latency and does not promise frame-by-frame captions.
