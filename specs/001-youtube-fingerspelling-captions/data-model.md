# Data Model: YouTube Fingerspelling Captions

All feature state is scoped to the active extension session. Video bytes are transient and
are never part of persistent entities.

## Capture Session

Represents one viewer-authorized capture period for a single YouTube tab.

| Field | Type | Rules |
| --- | --- | --- |
| `tabId` | integer | Required while capturing; one active tab per session |
| `state` | enum | `idle`, `capturing`, `processing`, `error`, or `stopped` |
| `model` | string | Must be present in the local service's `available_models` list |
| `startedAt` | timestamp | Set when capture starts |
| `pendingCount` | integer | Non-negative count of queued segment requests |
| `lastError` | string or null | Clear on successful start or request |

Transitions: `idle → capturing → processing → capturing`; `capturing → stopped`; any
service/capture failure may enter `error`; Stop always ends in `stopped` and clears pending
media buffers.

## Segment Draft

Represents one viewer-marked capture interval and its recognizer result.

| Field | Type | Rules |
| --- | --- | --- |
| `id` | string | Unique within the current session |
| `sequence` | integer | Starts at 1 and increases in submission order |
| `state` | enum | `recording`, `queued`, `processing`, `ready`, `confirmed`, or `discarded` |
| `rawText` | string | Exact `prediction` returned by the local API; read-only |
| `editedText` | string | Viewer-editable; initialized from `rawText` |
| `modelVersion` | string | Exact `model_version` returned by the API |
| `latencyMs` | number | API `processing_time_ms` for this segment |
| `error` | string or null | Actionable request failure, if any |

Transitions: `recording → queued → processing → ready → confirmed`; an empty/failed segment
can be discarded and does not append to the confirmed sentence.

## Confirmed Sentence

An ordered sequence of confirmed segment entries.

| Field | Type | Rules |
| --- | --- | --- |
| `entries` | Segment Draft reference list | Keep confirmation order |
| `text` | string | Join non-empty `editedText` values with one space |
| `undoStack` | snapshot list | Each Confirm and Clear operation can be undone once |

Undo removes the most recent confirmation or restores the prior sentence after Clear. Clear
removes current draft and sentence content for the active session.
