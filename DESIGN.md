# FSboard design direction

## Product surface

The main web app is a sign-to-text workbench with two modes: a clip workflow and continuous webcam workflow. It is used while a signer and a non-signer review a shared text draft. The primary task is operating the capture, recognition, review, and confirmation controls.

## Direction

Use a calm, light work surface for ordinary laptop and mobile use. Borrow the warm cream and cobalt product palette and interactive block clarity seen in [Illoca on Awwwards](https://www.awwwards.com/sites/illoca), plus the concise conversational state copy seen in [L.I.S.A. on Awwwards](https://www.awwwards.com/sites/l-i-s-a). Adapt those ideas to an accessible utility; do not reproduce the sites' architecture, imagery, 3D scenes, or marketing layouts.

## Tokens

- Ground: warm cream `#F7F3E9`, with near-white work surfaces `#FFFEFA`.
- Text: deep blue-charcoal `#202B38`; secondary text `#536170`.
- Action: cobalt `#3156C7`; hover/pressed `#2446AD`; pale blue selection `#EDF1FF`.
- Warning: dark ochre `#765010` on pale cream `#FFF8E8`.
- Error: dark red `#983633` on pale rose `#FFF3F2`.
- Rules: cool neutral `#DCE1E6`; corner radius 8–14px for controls and work areas.
- Typography: platform UI sans-serif stack; bold, short page title; compact labels and readable body text.

## Composition and behavior

- Keep clip and live modes visible as peer tabs; retain the workflow steps beneath them.
- Use a two-column desktop workbench: capture and settings on the left, editable draft and confirmed text on the right. Stack these areas on narrow screens.
- Keep the draft visually distinct from confirmed text. Show model output, timing, model limitations, segment history, and errors where they are actionable.
- Reserve cobalt for selection and primary action. Use state text and symbols in addition to color.
- Use one short surface transition when changing modes; honor reduced-motion preferences.
- Keep controls keyboard operable, clearly focused, and at least 40px high.

## References and evidence

- The visual references were selected for product interface craft, not as proof of recognition quality.
- Existing implementation and behavior remain the source of truth: `frontend/src/App.tsx`, `frontend/src/api.ts`, and `frontend/src/App.test.tsx`.
- Model output remains experimental and requires human review. Do not add accuracy claims or speak unconfirmed text.
