# FSboard design direction

## Product surface

The main web app is an ASL video-to-text workbench. The signer uploads or records either a short sentence clip or a longer video; they review the model draft or timestamped transcript, confirm the text, and can show approved text to the conversation partner. Webcam streaming and YouTube live translation are outside the current product scope.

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

- Use one video workflow with clear guidance for a sentence clip or a complete longer video.
- Use a two-column desktop workbench: capture and settings on the left, editable draft/transcript and confirmed text on the right. Stack these areas on narrow screens.
- Keep the draft visually distinct from confirmed text. Show model output, timing, model limitations, segment history, and errors where they are actionable.
- Reserve cobalt for selection and primary action. Use state text and symbols in addition to color.
- Use one short surface transition when changing modes; honor reduced-motion preferences.
- Keep controls keyboard operable, clearly focused, and at least 40px high.

## References and evidence

- The visual references were selected for product interface craft, not as proof of recognition quality.
- Existing implementation and behavior remain the source of truth: `frontend/src/App.tsx`, `frontend/src/api.ts`, and `frontend/src/App.test.tsx`.
- Model output remains experimental and requires human review. Do not add accuracy claims or speak unconfirmed text.
