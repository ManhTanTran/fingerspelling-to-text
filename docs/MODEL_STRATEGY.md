# Model strategy: continuous ASL and fingerspelling

## Current project direction — 2026-11-13

The active product task is continuous ASL-to-English communication for ASL users and hearing conversation partners. Uni-Sign is the provisional continuous-sign-language translation baseline to evaluate. The released project includes downstream pose-only checkpoints for How2Sign and OpenASL. Its pose representation has left-hand, right-hand, face, and body groups. This makes Uni-Sign a reasonable candidate for continuous ASL clips where one or both hands are visible; it does not establish that predictions are accurate for every signing style or equally accurate for one- and two-handed signing.

No dedicated evaluation has been established for signers adapting ASL to use one hand. Keep this as a separately reported accessibility cohort when suitable, verified samples are available. Do not describe Uni-Sign as a one-hand-specialized model or claim support for one-hand-adapted ASL from its general benchmarks alone.

For the next evaluation, use Uni-Sign How2Sign as the first checkpoint to reproduce and Uni-Sign OpenASL as a comparison. The existing small pilot did not preserve meaning reliably, so this is a baseline choice for continued testing, not a quality pass or production decision. Judge semantic intent, topic, and essential information first; use WER only as a supplemental metric when references are verified.

References: [Uni-Sign paper](https://arxiv.org/abs/2501.15187), [official Uni-Sign repository and checkpoints](https://github.com/Qiming-Huang/Uni-Sign_), [How2Sign dataset](https://how2sign.github.io/).

## Archived decision: OpenFS for fingerspelling

The following sections document the earlier fingerspelling prototype. They remain useful only for that auxiliary task and do not define the current continuous-ASL baseline.

## Decision

OpenFS is the project's primary recognizer family to integrate and evaluate for uploaded and live ASL fingerspelling video. The first product scope is fingerspelling; natural ASL sentence translation is outside this model decision.

The initial comparison has two dataset domains:

| OpenFS checkpoint | Training data in the released source | Intended evaluation domain |
|---|---|---|
| `recognizer_fsboard` | `data/fingerspelling_fsboard/fsboard_train.npz`, with the FSBoard validation set | Phone/selfie clips that resemble FSBoard capture and annotation |
| `recognizer` | ChicagoFSWild training data from the default OpenFS recognizer configuration | In-the-wild signing videos resembling ChicagoFSWild |

Both recognizers use the OpenFS 42D representation and their own released preprocessing/configuration. A video must go through the selected checkpoint's compatible feature pipeline; the project's BiGRU 126D features are not interchangeable with OpenFS input.

## Live hand detection decision

For the next live prototype, the user selected **MediaPipe Hands on the full frame** as the preferred hand detector, followed by the OpenFS FSBoard recognizer. The chosen pilot configuration is Hands `model_complexity=1`, `static_image_mode=True`; it detects on each full frame and is not yet the tracking-mode implementation. Landmarks must be mapped to the original frame coordinates and passed through the OpenFS 42D preprocessing. Keep the existing Holistic path available as the comparison baseline.

This is a development choice based on four FSBoard clips, not a verified production default. Hands detected only 76 of 151 frames on one clip where Holistic detected 108; handedness, missed hands, different signers and out-of-domain video need evaluation. An output that matches a label does not establish feature compatibility. Keep `FEATURE_PARITY_NOT_VERIFIED` until corresponding training features are compared. The API and Live Lab still use their existing inference pipeline until the Hands path is integrated and tested; see [ROI pilot](OPENFS_HAND_ROI_PILOT.md).

## Additional released checkpoint

OpenFS also provides `recognizer_plus`. Its training script uses the Chicago-based recognizer training configuration and adds generated sequences from `words_alpha_train_filtered_gen.npz`. Treat it as a third checkpoint candidate in the Chicago domain, not as a separate FSBoard/Chicago dataset domain. Evaluate it after the two domain-specific checkpoints have a reproducible comparison.

## Routing policy

- Keep the FSBoard-trained and ChicagoFSWild-trained checkpoints identifiable as separate model choices during evaluation.
- Do not automatically route a clip based only on visual heuristics until labeled, held-out video results show that routing improves recognition over selecting one checkpoint.
- Record checkpoint name, preprocessing pipeline, detected signing-hand coverage, transcript reference, CER/WER, exact-match rate, and latency for each evaluated clip.
- Treat each non-empty recognizer output as a word suggestion and append it automatically to the editable assembled text. Keep Undo and Clear available; an empty result or API error must not change the text.
- An optional OpenRouter postprocessor can propose a conservative spelling correction from the raw recognizer text. It defaults to `openai/gpt-oss-20b`, preserves the raw output in the API response, and falls back to that raw output if the key is missing or the request fails. It receives text only; the video remains local. This is not a calibrated confidence score or transcript verification.

## Evidence and limits

The existing ChicagoFSWild pilot contains only eight labeled clips. On that pilot, the OpenFS FSBoard checkpoint scored CER 111.1%, WER 212.5%, and 0/8 exact matches; the BiGRU baseline scored CER 40%, WER 87.5%, and 1/8 exact matches after the hand-selection retry. This is a small cross-domain pilot, not a fair benchmark of the Chicago-trained OpenFS checkpoint and not evidence that either model is universally best. See [P6 video/model diagnosis](P6_CHAN_DOAN_VIDEO_VS_MODEL.md).

The OpenFS Chicago-trained checkpoint has not yet been evaluated on the project's labeled Chicago clips in a matched run. The current project API config points its optional OpenFS adapter to `recognizer_fsboard`; it does not yet expose both dataset-specific OpenFS checkpoints as independent choices. At the last runtime check, `/health` exposed only `bigru`, so OpenFS was not loaded in the running backend. Treat OpenFS as the chosen model family and integration target, not as currently available in the live UI until `/health` lists it.

The OpenFS repository states that its source and released weights are licensed for non-commercial research and education. The licenses and terms for FSBoard, ChicagoFSWild, and any derived datasets must also be followed independently. See the [official OpenFS source](https://github.com/JunukCha/OpenFS) and [CVPR 2026 paper](https://openaccess.thecvf.com/content/CVPR2026/papers/Cha_OpenFS_Multi-Hand-Capable_Fingerspelling_Recognition_with_Implicit_Signing-Hand_Detection_and_Frame-Wise_CVPR_2026_paper.pdf).
