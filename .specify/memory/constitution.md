<!--
Sync Impact Report
Version: 1.0.0 → 2.0.0
Modified principles: III (explicit opt-in third-party video review); product scope (recorded continuous-ASL uploads are now included)
Retired scope: webcam streaming and live YouTube translation are not active product surfaces
Follow-up TODOs: none
-->

# Fingerspelling-to-Text Project Constitution

## Core Principles

### I. State the Recognition Scope Honestly
The product MUST distinguish ASL fingerspelling recognition from full ASL understanding or
translation. User-facing labels and reports MUST describe the supported input and known
limitations accurately. A prediction is a draft until the user confirms it.

### II. Preserve Model and Preprocessing Contracts
Changes to a recognizer MUST preserve its checkpoint, input shape, normalization, temporal
sampling, and decoding assumptions unless the feature explicitly changes that contract.
Compatibility claims MUST be backed by matching input data or a documented evaluation;
successful inference alone is not evidence of recognition quality.

### III. Keep Video Local by Default
Captured or uploaded video MUST be processed locally by default and MUST NOT be retained after
the session. A third-party video review MUST require an explicit opt-in, remain disabled by
default, and send only the selected resized segment and the minimum text context needed for
that review. The provider and transfer MUST be disclosed before enabling the feature. Dataset
archives, NPZ files, checkpoints, and MediaPipe models MUST remain outside Git.

### IV. Keep Human Review in the Loop
Model output MUST remain visibly provisional until the user confirms it. Users MUST be able to
edit or discard drafts. Word boundaries and language-model corrections MUST not silently
overwrite raw recognizer output.

### V. Make Bounded, Compatible Changes
New work MUST fit the existing React and FastAPI project boundaries where practical, preserve
the current recorded-video workflow, and avoid broad refactors or model training unless
explicitly requested. New features MUST fail with an actionable status when their local
runtime or model artifact is unavailable.

## Product and Data Constraints

The current target is recorded ASL video: short clips and longer continuous-ASL uploads. The
continuous DGS → Uni-Sign pipeline is experimental; its predicted boundaries are estimates,
and short one-sentence clips may be over-segmented. Webcam streaming and live YouTube
translation are outside active scope; the browser extension is a retained experiment, not an
active product surface. Any video sent to a third-party reviewer requires an explicit action
and clear disclosure. Fixed-duration chunks MUST NOT be treated as word boundaries. The full
FSBoard dataset MUST NOT be added to this repository.

## Development Workflow

Each feature MUST have a bounded specification and an implementation plan that identifies
compatibility risks and measurable acceptance criteria. Keep generated artifacts reviewable.
Do not commit or push unless the user requests it. Report unverified behavior and distinguish
model paper results from measurements made in this repository.

## Governance

This constitution governs project work. Amendments MUST update the version and amendment date
and explain any change to a principle. Review each feature against these principles before
implementation and before reporting completion. Versioning follows semantic versioning: MAJOR
for incompatible principle changes, MINOR for new principles or materially expanded rules,
and PATCH for clarifications that do not change policy.

## Amendment — 2026-11-29

Subsequent project decisions expanded the scope to recorded continuous-ASL uploads and the
experimental DGS → Uni-Sign pipeline, while retiring webcam Live and YouTube translation from
the active UI. The user also requested evaluation of video-conditioned LLM review; third-party
video transfer is therefore permitted only through explicit opt-in paths and is not enabled by
default. This changes Principle III and product constraints, so the constitution version is
2.0.0.

**Version**: 2.0.0 | **Ratified**: 2026-11-03 | **Last Amended**: 2026-11-29
