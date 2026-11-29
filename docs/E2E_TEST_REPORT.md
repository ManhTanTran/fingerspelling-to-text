# Current Continuous-ASL Verification — 2026-11-29

This update checks the current recorded-video DGS → Uni-Sign path. It is separate from the historical fingerspelling results below.

| Gate | Current status | Evidence |
|---|---|---|
| **1 — Runtime Ready** | **PARTIAL** | `/health` and `/model-info` returned HTTP 200. Three initial requests exposed worker/CUDA failures; after a fresh restart, two real-video API requests and browser retries succeeded. Two successful API samples do not establish stability across restarts or sustained use. |
| **2 — Functional End-to-End** | **PASS — FUNCTIONAL FLOW** | Two distinct real clips completed through the API; the Karen clip also completed from React through upload, draft rendering, edit/confirm, Retry, Undo, Copy, Clear, and audience display. This is functional evidence, not translation-quality evidence. |
| **3 — Feature Compatibility** | **FEATURE_PARITY_NOT_VERIFIED** | No matched feature extraction comparison was performed. An HTTP response or a successful model load alone would not establish translation accuracy. |

Recognition quality in the small pilot remains poor: the 9.77-second one-sentence clip was split into four segments; exploratory WER was 0.84 with DGS and 0.72 without DGS. The longer clip also had substantial insertions and repetitions. These are small-sample diagnostic scores, not official benchmark results. Inference took about 3–5× clip duration in the two API requests, and roughly 5–8× in browser runs. See the real-video retry, UI E2E, and ablation sections below.

## Initial failed runtime attempt (historical; superseded by the retry and browser E2E below)

- Frontend: `http://127.0.0.1:5174/`; the page showed the local API as Online and the Upload workflow ready.
- Backend: `http://127.0.0.1:8018`; `/health` and `/model-info` each returned HTTP 200. The 126D BiGRU reports CPU; continuous ASL is configured for DGS → Uni-Sign, per-request worker mode, with `warm=disabled`.
- Input: `test_assets/p6/self_intro/how2sign_karen.mp4` (1,499,599 bytes; about 9.77 s; one-sentence How2Sign sample).
- Result: three HTTP 503 responses after 54.588 s, 58.756 s and 38.515 s. The first two reached the Uni-Sign translation stage after DGS; the second worker exited with code `3221225477` (`0xC0000005`) and no stderr. The third attempt used CPU for RTMPose but failed earlier in the DGS stage with `torch.AcceleratorError: CUDA error: unknown error`. There is no prediction, segment transcript, or successful latency breakdown to report.
- GPU observation immediately after the first failure: RTX 5060 reported 6,503 MiB used of 8,151 MiB, with 1,393 MiB free. WDDM listed several graphics processes without per-process memory attribution. Resource pressure is plausible but is **not confirmed as the worker-exit cause**.
- Crash log check: no matching Python/torch/ONNX Application Error or Windows Error Reporting event was found in the last ten minutes, so the faulting native module is unknown.
- Browser: the app was visible and correctly showed the Upload state, but the local file chooser did not open through the available browser control. Therefore the React-to-API upload and edit/confirm flow remain unverified for continuous ASL.
- Longer-video run: not started because the short real-video request failed at Uni-Sign/DGS.
- Automated checks after the diagnostic and dependency updates: Python **68 passed**; frontend **9 passed**; TypeScript and production build **passed**. The frontend test now checks the configured API base URL instead of assuming port 8000.
- Frontend direct dependencies are pinned to exact versions in `frontend/package.json` and `frontend/package-lock.json`; no direct dependency remains on `latest`.

These initial attempts produced no usable prediction. Their failures remain useful diagnostic history; the later retry and browser E2E sections record the current functional status.

# Historical P4 End-to-End Verification Report

The gates and passes below record the older 126D fingerspelling workflow. They are historical and do not override the current continuous-ASL statuses above.

Date: 2026-10-25

Repository: `D:\Work\Tương tác người máy\fingerspelling-to-text`

Branch / base commit: `ui/capture-review-flow` / `26ef4e652c5146a9e562866f017aa674167fd27d`

## Historical P4 acceptance gates

| Gate | Status | Evidence |
|---|---|---|
| **1 — Runtime Ready** | **PASS** | The 126D checkpoint strict-loads, MediaPipe initializes, and FastAPI `/health` and `/model-info` return 200. Earlier automated checks: Python 59 passed, frontend 2 passed, TypeScript and production build passed. |
| **2A — Real Video Pipeline Smoke Test** | **PASS** | The reconstructed 34-frame MP4 ran through the real CLI and FastAPI pipeline. MediaPipe detected a hand in all frames, real 126D features were finite, the checkpoint ran and CTC decoded `jasl`; CLI and API results match. |
| **2B — Browser E2E** | **PASS** | React uploaded the same MP4 to local FastAPI and displayed `jasl`. Retry, edit, Confirm, Copy, Undo and Clear were exercised in the browser. |
| **3 — Feature Compatibility / Recognition Accuracy** | **FEATURE_PARITY_NOT_VERIFIED** | No matched FSboard training/inference sample or ground-truth transcript is available. This smoke-test output is not an accuracy result. |

## P4.2 — ben_jarashow_1759 Real-Frame Smoke Test

This is an engineering smoke test. The 34 images are consecutive frames, but the source FPS and transcript are unknown, and the clip has not been confirmed as continuous ASL fingerspelling. No CER/WER or recognition-quality claim is made.

### Results

| Item | Result |
|---|---|
| Input ZIP | `D:\Downloads\ben_jarashow_1759-20261024T181819Z-1-001.zip`; SHA-256 `CD08740CBB9D694AC68E5348D242000FC1AF891DF135271D2FD2545AC218566A` |
| Extracted frames | 34 readable JPGs, `0001.jpg` through `0034.jpg`, 1280 × 720, 3 channels |
| Reconstructed video | `test_assets/ben_jarashow_1759/ben_jarashow_1759_smoke.mp4`; H.264 stream, OpenCV reports I420 (`yuv420p`) |
| Assumed FPS | 15 FPS for reconstruction only; original FPS is unknown |
| Decoded frame count | 34 frames; OpenCV reports 1280 × 720 at 15 FPS |
| Assumed duration | 2.267 s (= 34 / 15); this is not the original clip duration |
| Hand-detected frames | 34 / 34; selected hand: right; frames discarded: 0 |
| Hand detection coverage | 100% |
| Landmark tensor | `(34, 21, 3)` |
| Valid feature timesteps | 34 |
| Feature shape | `(34, 126)`, `float32`; all finite, 0 NaN and 0 Inf |
| Feature statistics | min `-1.8212`, max `1.8480`, mean `-0.0352`, std `0.4063` |
| CLI prediction | `jasl` |
| API prediction | `jasl` (HTTP 200) |
| CLI/API consistent? | Yes, exact string match |
| Model output | `(34, 1, 60)`; blank argmax on 26/34 steps (76.47%); greedy CTC result `jasl` |
| Model inference latency | CLI 30.573 ms; API 6.527 ms in the saved API run |
| Backend total latency | CLI 2061.140 ms; API 1913.826 ms; browser run 1015 ms backend / 1046 ms round trip |
| Frontend upload tested? | Yes; the real MP4 was uploaded through React and POSTed to the local FastAPI service, HTTP 200 |
| Edit/Confirm tested? | Yes; the displayed draft was edited for the UI flow check to `JASL (manual review demo)` and Confirm updated Final Text |
| Retry tested? | Yes; a second real request returned `jasl` again |
| Undo / Clear / Copy | Yes; Undo reset the confirmed text, Clear removed the clip and reset text, Copy showed `Copied` |
| API validation check | Unsupported `.jpg` upload returned HTTP 415 with `video format must be MP4 or WebM` |
| Temporary upload cleanup | No `fsboard-inference-*` temporary directories remained after requests |
| Gate 2A status | **PASS — real video pipeline smoke test** |
| Gate 2B status | **PASS — browser E2E** |
| Gate 3 status | **FEATURE_PARITY_NOT_VERIFIED** |

### Runtime and model evidence

The selected checkpoint is `checkpoints/bigru_ctc_motion_best.pt`, SHA-256 `25C000B5E460444EAC6A09FBC545267D395DC7CE83EA25E87DE0A72E56FAF3FD`. Strict loading reports input dimension 126, hidden size 128, two bidirectional GRU layers, 60 classes, blank index 0, epoch 3, and CPU execution.

The MediaPipe asset is `models/hand_landmarker.task`, SHA-256 `FBC2A30080C3C557093B5DDFC334698132EB341044CCEE322CCF8BCF3607CDE1`. Both artifacts were loaded locally. Inference used the configured `pixel_xy_preserve_z` adapter and existing normalization, motion features, checkpoint and greedy CTC decoder; none were changed for this test.

The API returned `/health` 200 with `model_loaded=true`, `video_inference_ready=true`, adapter `pixel_xy_preserve_z`, and no blockers. `/model-info` returned 200 with `bigru_ctc_126d`, input dimension 126, 60 classes, blank 0 and CPU. The real multipart request decoded all frames, detected the hand, produced 126D features and executed the loaded checkpoint. An unsupported `.jpg` request returned the expected 415.

MediaPipe logged its non-fatal feedback-manager and `NORM_RECT` image-dimensions warnings. It still detected the hand in all 34 frames. The browser console had no errors or warnings during the exercised flow.

### Local evidence and data handling

The extracted frames, reconstructed MP4, JSON evidence, API log and helper scripts are in `test_assets/ben_jarashow_1759/` (with helper scripts directly in `test_assets/`). The folder is excluded from Git using this checkout's `.git/info/exclude`; no binary test data was added to the repository. The API response and CLI/API comparison are in `api-result-and-comparison.json`; tensor/model details are in `pipeline-diagnostics.json`; browser observations are in `browser-e2e-summary.json`; server output is in `api-server.log`.

The dataset was not downloaded. Only the user-provided ZIP was read and its 34 frames were extracted locally.

## Gate 1 — Runtime Ready

### Previously recorded automated checks

| Command | Result | Scope |
|---|---|---|
| `.venv-p4\Scripts\python.exe -m pytest -q` | **59 passed, 0 skipped** | Python suite; prior API parity test used synthetic feature rows and was not considered real-video E2E |
| `npm test -- --reporter=dot` | **2 passed** | Frontend component tests with mocked HTTP responses |
| `npx tsc --noEmit` | **passed** | Type checking |
| `npm run build` | **passed** | Production frontend build |

These checks were recorded during the earlier P4 work. The P4.2 results above are separate direct CLI, HTTP and browser runs with the actual reconstructed video.

### Existing preprocessing compatibility limit

Training preprocessing records 21-landmark poses with pixel-scale X/Y and small Z values, wrist-relative normalization by wrist-to-landmark-9 distance (minimum 1), clipping to `[-5,5]`, landmark-major XYZ flattening, and 63D pose plus clipped adjacent-row motion for 126D input. Inference uses MediaPipe image coordinates, the candidate `pixel_xy_preserve_z` adapter, and those same normalization and motion functions.

There is still no matched FSboard pose/RGB sample to verify landmark order, coordinate and Z conventions, handedness, orientation, missing-frame handling, temporal cadence or numeric feature parity. A valid model execution and returned text do not establish recognition correctness.

## Status and repository changes

The P4.2 change to tracked files is this report. The pre-existing P4 implementation changes remain in the working tree. No checkpoint, preprocessing or architecture was changed, and no commit or push was made.

## Local How2Sign I3D Benchmark — 2026-11-16

This benchmark is separate from the FSBoard 126D video pipeline above. It runs the public How2Sign I3D test features through the public Fairseq `sign2text_transformer` checkpoint. It does **not** process raw video, verify video-to-I3D preprocessing, or validate ASL meaning with a signer/interpreter. It does not change the earlier P4 acceptance gates.

### Phase results

| Phase | Result | Evidence |
|---|---|---|
| **L0 — Artifacts** | **PASS WITH TSV CHECKSUM CAVEAT** | After the user's approval of the CC BY-NC-ND 4.0 terms, only the How2Sign test split was obtained: 2,328 feature arrays, checkpoint `checkpoint.best_reduced_sacrebleu_2.7801.pt`, tokenizer/dictionary, TSV, blacklist and public `.out`. Archive CRC passed; feature IDs map exactly to all 2,328 TSV IDs. Dataverse's TSV endpoint repeatedly returned 577,586 bytes / MD5 `DF4DDBA138C5D6B9D7C71291DE611640`, while API metadata states 577,471 / `18a84b0ab5df1e71418ecb491fa10edf`; its checksum is therefore not claimed verified. |
| **L1 — Runtime** | **CPU READY; GPU NOT SUPPORTED BY THIS ENVIRONMENT** | Python 3.8.18, PyTorch 1.11.0, Fairseq 0.12.2. Checkpoint strict-loaded as `sign2text_transformer`, task feature type `i3d`. RTX 5060 is visible to the host but this Torch build supports only through sm_86; inference was run on CPU. A temporary upstream clone was used with CUDA discovery disabled and DataLoader `pin_memory=False` to avoid a pin-memory hang. No application source or preprocessing was changed. |
| **L2 — Smoke** | **PASS AS A RUNTIME CHECK; PARITY FAIL** | 8/8 samples produced output without runtime errors; T- matched TSV 8/8, but 0/8 hypotheses matched the public `.out`. Cold run about 5.17 s; Fairseq generation about 0.7 s. |
| **L3 — Full test** | **INFERENCE COMPLETED; PUBLIC OUTPUT NOT REPRODUCED** | Batch 32 produced 2,325/2,328 hypotheses. The three omitted entries (indices 813, 814 and 1001) exceed 1,024 source positions. Configuration followed upstream: max source/target 1,024, max tokens 16,000, beam 5, SentencePiece BPE, SacreBLEU scoring/tokenizer 13a, seed 48151623. Fairseq generation took 105.4 s; total process time was 116.94 s. |
| **L4 — Report/decision** | **REPORTED; DO NOT INTEGRATE THIS CHECKPOINT YET** | The result is recorded here and in `plan.md`. Investigate parity before using the checkpoint in the app or presenting it as a reproduced How2Sign result. |

### Local metrics and parity

Metrics below are exploratory and computed on the 2,325 samples with local output. They are not semantic judgments, and should not be treated as a model-quality acceptance result.

| Metric | Local checkpoint output | Public `.out`, recomputed with the same evaluation script |
|---|---:|---:|
| BLEU | 2.0055 | 8.0542 |
| Reduced BLEU / rBLEU | 0.0771 | 2.4034 |
| chrF | 16.9283 | 26.5119 |
| Micro-WER (lowercase, ASCII punctuation removed) | 0.9850 | 0.9359 |
| Local hypothesis exactly matching public `.out` | 46 / 2,325 | — |
| Local decoded target matching TSV, case-insensitive | 2,314 / 2,325 | — |

The local batch-2 and batch-32 runs produced identical decoded text for all 2,325 common samples. Their floating-point hypothesis scores differ slightly, but decoded text does not; batch size therefore does not explain the mismatch against the public `.out`. The exact cause remains unresolved. The TSV's `signs_length` differs from the actual `.npy` time dimension for 1,144/2,328 features (mostly by one frame, with a few larger differences). This is a lead for investigation, not a confirmed cause.

### Runtime limits and next step

This run confirms that the public checkpoint and test features can execute locally on CPU. The available PyTorch 1.11 environment cannot use the RTX 5060, so these timings are CPU timings and no GPU comparison was made. Because checkpoint output parity is poor, do not integrate this checkpoint into the product or claim the published benchmark was reproduced. Next, compare the exact upstream generation options, checkpoint/config and feature-length handling against the public `.out`; then rerun the comparison if a specific discrepancy is found. Keep **`FEATURE_PARITY_NOT_VERIFIED`** because raw-video preprocessing was not evaluated.

### Local artifacts

Artifacts are under `test_assets/how2sign_i3d_local/outputs/`: `phase_l2_smoke_8.log`, `phase_l2_manifest_8.tsv`, `phase_l3_generate_batch32.log`, `phase_l3_batch32_wall_seconds.txt`, `phase_l3_metrics.json`, and `phase_l3_predictions.csv`. The raw test archive is in `test_assets/how2sign_i3d_local/test.zip`; it contains the test split only. The upstream Fairseq clone and extracted working data are outside the repository under WSL `/home/tan/`.

## Phase L5 — Public-output parity audit — 2026-11-17

The audit followed the four priority checks in order. It narrowed down several possibilities, but it did not identify a confirmed root cause; public output parity remains **NOT REPRODUCED**.

### 1. Checkpoint and generation provenance

- Dataverse API metadata for file ID `51914` labels `checkpoint.best_reduced_sacrebleu_2.7801.pt` as “the same as checkpoint_best.pt.” File ID `51915` (`checkpoint_best.pt`) and `51914` both have 126,824,967 bytes and MD5 `170282598901610b40b29a606352976e`. The local checkpoint SHA-256 is `33e18f3a0b9c934b3b4b134dad84897c7885f79e99d43c75f0606fcdacba91dd`. This rules out selecting a differently named checkpoint alias as the explanation.
- The public output is file ID `51917`, stored under `final_models/baseline_6_3_dp03_wd_2/generates/cvpr23.fairseq.i3d.test.how2sign`, with MD5 `e52cc6f810cdbc67ed4657c96339db14`. Upstream README's analyzer expects `checkpoint_best.out`; the Taskfile would create `checkpoint.best_reduced_sacrebleu_2.7801.out` for the named checkpoint. The published name ends in `_4.out`, and neither its Dataverse metadata nor README explains that suffix or records the generation command. The output footer confirms beam 5 and reports BLEU 8.48.
- The upstream `Taskfile.yml` generation settings match the local run: seed 48151623, batch size 32, max source/target positions 1024, max tokens 16000, beam 5, SentencePiece BPE, SacreBLEU scoring and tokenizer 13a. The checkpoint config names `sign2text_transformer` and I3D. Upstream `environment.yml` pins Python 3.8, PyTorch 1.11.0 and CUDA toolkit 11.5. The local run used Python 3.8.18/PyTorch 1.11.0 but CPU because that build cannot execute on RTX 5060 sm_120.

### 2. Sample-by-sample comparison

- Local and public `.out` contain the same 2,325 sample indices and omit the same three over-length examples. Local and public T-lines match exactly for 2,314/2,325; the remaining 11 are reference serialization differences involving escaped quotes and `<unk>` markup.
- Comparing H/D text while ignoring the numeric score, 46/2,325 hypotheses match exactly. The Fairseq footer reports local BLEU 2.12 versus public BLEU 8.48. Recomputed metrics are listed above.
- Despite the text differences, the per-sample H score deltas are tiny: median `3.58e-7`, 95th percentile `1.01e-6`, maximum `5.39e-6`. The local batch-2 and batch-32 runs have identical decoded text for all 2,325 examples. This is consistent with close decoding alternatives or a runtime/output-run difference, but does not prove either cause.
- These I3D `.out` files contain T/H/D/P records but no S source-feature records, so they cannot independently confirm the feature tensor used by the public run. The local input came from the checksum-verified public `test.zip`; all 2,328 TSV IDs map to the archive's feature files.

### 3. Feature-length and slicing behavior

The checked upstream `fairseq/data/sign_language/sign_features_dataset.py` loads the full `.npy` array for I3D and does not slice it using `signs_offset` or `signs_length`. Those fields are loaded into the dataset, and `signs_length` is used for length filtering; the I3D branch passes the complete array to postprocessing. Of 2,328 rows, 1,144 have a `.npy` time dimension different from TSV `signs_length` (distribution: -8..-1 frames for 591 samples, +1 for 553, equal for 1,184). Both TSV length and actual array shape classify the same three samples above 1,024, with no threshold-crossing cases. This mismatch therefore does not explain why local decoded hypotheses differ from the public `.out`.

### 4. Audit conclusion

Checkpoint alias, listed generation flags, sample ordering, nearly all reference lines, and the over-length filtering behavior have been checked. The discrepancy remains unexplained. CPU-versus-GPU numerical behavior and the unrecorded provenance of `_4.out` are possible leads only; no GPU comparison was possible in the upstream PyTorch 1.11 environment. Do not integrate this checkpoint or describe the local run as reproducing the published output. Keep **`FEATURE_PARITY_NOT_VERIFIED`**.

If continuing, the next bounded experiment is an isolated RTX 5060-compatible runtime: first run the same 8-sample smoke with the exact checkpoint and decoder, then compare hypotheses and scores. Run the full split only if that resolves or materially narrows the mismatch. If it still differs, request the upstream generation log/config before treating the public `.out` as a reproducibility target.

## Phase L6 — PyTorch RTX 5060 runtime and GPU smoke — 2026-11-17

This phase upgrades and verifies isolated benchmark environments. The application environment was not changed: repo .venv-p4 remains PyTorch 2.14.1+cpu.

### Runtime results

- Standalone CUDA validation environment: Python 3.11.18, PyTorch 2.15.0+cu132, CUDA runtime 13.2. torch.cuda.is_available() is true; device is NVIDIA GeForce RTX 5060; the build reports sm_120 and a CUDA tensor operation succeeds.
- Fairseq-compatible inference environment: /home/tan/envs/slt-how2sign-py310-torch271-cu128, Python 3.10.22, PyTorch 2.7.1+cu128, CUDA runtime 12.8, Fairseq 0.12.2. CUDA reports RTX 5060 and supports sm_120; Fairseq task and Cython extensions import successfully.
- Fairseq 0.12.2 with the older How2Sign upstream dependencies did not import under Python 3.11 because of legacy dataclass/Hydra incompatibilities. The benchmark therefore uses the separate Python 3.10 environment. The Python 3.11 / PyTorch 2.15 environment is retained for standalone CUDA validation.
- PyTorch 2.7+ changes torch.load to default to weights_only=True; the smoke command used TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1 only for this process to load the checksum-verified, trusted benchmark checkpoint.

### 8-sample GPU smoke

- Ran the How2Sign I3D checkpoint 2.7801 on the same 8-sample manifest, batch size 2, seed 48151623, beam 5, and SentencePiece tokenizer used by the earlier CPU smoke.
- Result: 8/8 hypotheses generated; Fairseq reports 2.0 s generation time and the complete cold command took 9.31 s.
- Decoded text matches the PyTorch 1.11 CPU smoke 8/8 (ignoring tiny floating-point score differences). Direct comparison with the public .out still matches 0/8. Therefore changing the device/runtime did not explain or fix the public-output discrepancy on this sample.
- These short smoke timings do not establish that GPU is slower for a full split; process startup and CUDA initialization dominate a small batch. No full GPU benchmark was run.

### Decision and artifacts

The RTX 5060-compatible runtime is ready for Fairseq inference. Do not integrate this checkpoint or claim the public benchmark was reproduced: parity remains unresolved. Keep FEATURE_PARITY_NOT_VERIFIED, since this phase uses precomputed I3D features and does not validate raw-video preprocessing.

Logs and output are in test_assets/how2sign_i3d_local/outputs/: phase_l2_gpu_torch271_smoke_8.log, phase_l2_gpu_torch271_smoke_8.out, and phase_l2_gpu_torch271_wall_seconds.txt. The standalone validation environment is /home/tan/envs/slt-how2sign-py311-torch215-cu132. No product source, preprocessing, or checkpoint was changed; no commit or push was made.

References: [PyTorch release compatibility matrix](https://github.com/pytorch/pytorch/blob/main/RELEASE.md) · [PyTorch serialization notes](https://docs.pytorch.org/docs/stable/notes/serialization).
## Phase L7 — Full How2Sign benchmark on RTX 5060 — 2026-11-17

### Model and benchmark provenance

The evaluated checkpoint is the Fairseq Transformer baseline from the CVPR WiCV 2023 project Sign Language Translation from Instructional Videos. The authors state that it is an ASL-to-English system trained on How2Sign using I3D video features; the upstream repository names baseline_6_3_dp03_wd_2 as the final experiment and provides How2Sign train, validation, and test partitions. This is continuous, sentence-level ASL translation for instructional videos, not a fingerspelling recognizer and not a live unsegmented stream.

The appropriate in-domain benchmark is therefore the upstream How2Sign I3D test split. The already-downloaded test-only features were used; no train/validation data or additional dataset files were downloaded.

### Full test-split result

| Item | RTX 5060 result |
|---|---:|
| Test feature rows | 2,328 |
| Generated hypotheses | 2,325 |
| Skipped for source length > 1,024 | 3 |
| Fairseq generation time | 33.1 s |
| Full command wall time | 46.85 s |
| BLEU | 2.0055 |
| Reduced BLEU / rBLEU | 0.0771 |
| chrF | 16.9283 |
| Exploratory micro-WER | 0.9850 |
| Exact decoded-text match to prior CPU run | 2,325 / 2,325 |
| Exact decoded-text match to public .out | 46 / 2,325 |

The metrics match the previous CPU full-split run because every decoded GPU hypothesis is text-identical to its CPU counterpart. Thus the measured CUDA runtime changes throughput, not the output quality, for this checkpoint/configuration. Compared with the prior CPU run, Fairseq generation took 33.1 s versus 105.4 s; full command wall time was 46.85 s versus 116.94 s.

The paper reports BLEU 8.03 on How2Sign. Re-evaluating the downloaded public .out with the same local script gives BLEU 8.0542, while the local generated output scores 2.0055. A public GitHub issue also records that the released checkpoints did not reproduce the published .out/metric when another user tried the available checkpoint files. Therefore this local result is a poor outcome for the exact downloaded weights, but the known checkpoint/output provenance discrepancy means it is not a clean measurement of the model family’s reported result. Do not conclude that preprocessing or CUDA caused the mismatch: GPU and CPU decoded text are identical across all 2,325 examples.

### Interpretation and next decision

This in-domain result is sufficient to say that the downloaded checkpoint performed poorly against the local How2Sign test references in this run. It is not enough to decide that all How2Sign models are weak, nor to compare it fairly with OpenFS or Uni-Sign: they solve different input/label tasks and require their own compatible benchmark/checkpoint pairs. The paper itself cautions that sign-language translation remains unsolved and that fluent-looking sentences may be unrelated to the video.

For the project report, describe this as: “How2Sign I3D baseline, downloaded checkpoint, test split: local exploratory BLEU 2.01 / rBLEU 0.077 / chrF 16.93 / micro-WER 98.50%; public-output parity unresolved.” Do not present this as the paper’s official score or as evidence about one-handed signing.

Artifacts: GPU Fairseq output/log/time are test_assets/how2sign_i3d_local/outputs/phase_l3_gpu_torch271_generate_batch32.out, phase_l3_gpu_torch271_generate_batch32.log, and phase_l3_gpu_torch271_wall_seconds.txt. The metrics JSON and prediction CSV remain phase_l3_metrics.json and phase_l3_predictions.csv; full GPU decoded text was verified identical to the CPU run for every generated sample.

Sources: [CVPR WiCV 2023 paper](https://openaccess.thecvf.com/content/CVPR2023W/WiCV/papers/Tarres_Sign_Language_Translation_from_Instructional_Videos_CVPRW_2023_paper.pdf) · [upstream model repository](https://github.com/imatge-upc/slt_how2sign_wicv2023) · [upstream checkpoint/output reproducibility issue](https://github.com/imatge-upc/slt_how2sign_wicv2023/issues/12).
## Phase L8 — Uni-Sign pose-only trên full How2Sign test — 2026-11-17

### Dữ liệu và cấu hình

- Dùng checkpoint có sẵn `test_assets/model_tests/unisign/weights/how2sign_pose_only_slt.pth`; `load_state_dict(strict=True)` thành công, không thiếu hoặc thừa khóa.
- Lấy đúng 2.328 pose `.pkl` có ID khớp TSV test. Pose là RTMPose tiền trích xuất chính thức của Uni-Sign; lấy riêng vùng ZIP thuộc test (khoảng 565,46 MiB), không tải train/validation hoặc video gốc. CRC của cả 2.328 file đều hợp lệ; manifest nằm trong thư mục kết quả.
- Chạy trên NVIDIA RTX 5060 bằng CUDA, bfloat16, batch 16, beam 4, tối đa 100 token sinh; giới hạn 256 frame/mẫu, random sampling với seed 42 được đặt lại cho từng mẫu. 470/2.328 clip dài hơn giới hạn và được lấy mẫu xuống 256 frame.
- Sinh đủ 2.328/2.328 output. Thời gian vòng suy luận 590,69 giây; thời gian model tính trên GPU cộng theo batch 552,85 giây, trung bình 0,2375 giây/clip; peak CUDA memory 3,10 GiB.

### Kết quả định lượng

| Phạm vi | Mẫu | Từ tham chiếu | Lỗi từ | Micro-WER |
|---|---:|---:|---:|---:|
| Uni-Sign, toàn bộ How2Sign test | 2.328 | 41.163 | 33.898 | 0,8235 |
| Uni-Sign, giao với output I3D | 2.325 | 40.950 | 33.712 | 0,8232 |
| I3D cục bộ, cùng 2.325 ID | 2.325 | 40.950 | 40.293 | 0,9840 |

WER dùng cùng cách tách token và chuẩn hóa cho cả hai pipeline. Trên 2.325 ID chung, Uni-Sign thấp hơn I3D khoảng 16,1 điểm phần trăm WER. Chỉ 37/2.328 câu khớp hoàn toàn sau chuẩn hóa. Đây là cải thiện rõ trên phép đo này, nhưng WER 82,35% vẫn cao.

### Diễn giải và giới hạn

- Đây là đánh giá in-domain trên test split How2Sign, phù hợp hơn các clip YouTube tùy ý để đo checkpoint How2Sign. Tham chiếu là bản dịch tiếng Anh cấp clip, không phải phán xét ngữ nghĩa ASL bởi người thông thạo; WER không chứng minh câu dự đoán giữ đúng ý.
- Đối chiếu với I3D là so sánh hai pipeline/checkpoint đã phát hành trên cùng ID, không phải thí nghiệm cô lập kiến trúc: Uni-Sign nhận RTMPose pose với giới hạn/lấy mẫu 256 frame, I3D nhận feature I3D với cấu hình khác. Kết quả I3D cục bộ còn có sai khác với `.out` công khai như Phase L5/L7 đã ghi.
- Dùng pose có sẵn, không chạy video thô qua frontend/API hay preprocessing của ứng dụng. Vì vậy đây không phải kiểm thử tích hợp sản phẩm; giữ `FEATURE_PARITY_NOT_VERIFIED` và chưa kết luận khả năng dịch live.
- Chưa tính BLEU/chrF trong lượt này; không đối chiếu trực tiếp WER với BLEU-4 trong paper Uni-Sign. Chưa tích hợp checkpoint vào ứng dụng.

### Tệp kết quả

- `test_assets/p8_model_benchmark/unisign_how2sign_full_test_predictions.csv` — prediction và tham chiếu từng mẫu.
- `test_assets/p8_model_benchmark/unisign_vs_i3d_shared_test.csv` — đối chiếu trên các ID chung.
- `test_assets/p8_model_benchmark/unisign_how2sign_full_test_metrics.json` — metric, runtime và cấu hình.
- `test_assets/p8_model_benchmark/unisign_how2sign_test_pose/manifest.json` — danh sách test pose đã xác minh CRC.

Nguồn dữ liệu/code: [Uni-Sign paper](https://arxiv.org/abs/2501.15187) · [Uni-Sign official repository](https://github.com/ZechengLi19/Uni-Sign) · [hướng dẫn dữ liệu và RTMPose](https://github.com/ZechengLi19/Uni-Sign/blob/main/docs/DATASET.md) · [pose archive/checkpoint](https://huggingface.co/ZechengLi19/Uni-Sign/tree/main).
## Phase L9 — Phân rã lỗi Uni-Sign How2Sign — 2026-11-17

Phân tích 2.328 prediction của Phase L8 bằng cùng chuẩn hóa token. Edit alignment cho tổng 33.898 lỗi trên 41.163 từ tham chiếu:

| Loại lỗi | Số lượng | Tỷ lệ trong các edit |
|---|---:|---:|
| Thay từ (substitution) | 18.756 | 55,33% |
| Bỏ sót từ (deletion) | 9.013 | 26,59% |
| Chèn từ (insertion) | 6.129 | 18,08% |

### Lặp và độ dài clip

- Tổng số token prediction bằng 92,99% số token tham chiếu; deletion nhiều hơn insertion. Do đó lặp không phải nguyên nhân chính của toàn bộ WER, dù một số clip có vòng lặp rất rõ.
- Heuristic đếm 8-gram dư (cụm 8 token xuất hiện trong prediction nhiều hơn tham chiếu) đánh dấu 1.807/2.328 output. Đây là tín hiệu lặp cụm, **không phải** phép phân loại chính xác số insertion do lặp vì các n-gram chồng lấn.
- Ví dụ: tham chiếu “By using Destiny Hero Diamond Dude, you may flip over Dark Core.”, prediction bắt đầu “I'm going to use a D, D, D, D…”; một số clip khác lặp cụm “rinse and rinse…” hoặc “I'm going to go down here…”.
- WER theo số frame pose: ≤64 frame: 0,8886 (514 clip); 65–128: 0,8402 (618); 129–256: 0,8328 (726); >256: 0,7945 (470). 470 clip cuối bị lấy mẫu xuống 256 frame nhưng có WER thấp hơn các nhóm ngắn. Điều này không ủng hộ giả thuyết rằng giới hạn 256 frame là nguyên nhân chính, nhưng không phải thí nghiệm nhân quả.

### Kết luận

Lỗi chủ yếu là **thay bằng từ/câu không đúng**, kế đến là bỏ sót nội dung. Lặp decoder là lỗi phụ nhưng nghiêm trọng ở một số clip; có các output sinh nội dung chung chung hoặc khác chủ đề so với tham chiếu. Cấu hình chạy là beam 4 / tối đa 100 token như demo online upstream; không bật `no_repeat_ngram_size`, cũng không áp dụng hậu xử lý lặp. Mã demo upstream dùng cùng các tham số cơ bản này ([Uni-Sign online inference](https://github.com/ZechengLi19/Uni-Sign/blob/main/source/demo/online_inference.py)).

Chưa xác định được các substitution là do chất lượng pose, checkpoint, căn thời gian/nhãn, hay giới hạn biểu diễn của model. Để tách riêng lỗi giải mã, bước tiếp theo nên chạy đối chứng có `no_repeat_ngram_size=3` trên chính 2.328 pose với mọi tham số khác giữ nguyên, rồi so WER/S-D-I và mức lặp; chưa có cơ sở bật ràng buộc đó trong ứng dụng.

Kết quả chi tiết: `test_assets/p8_model_benchmark/unisign_how2sign_error_analysis.json`. Không sửa preprocessing hay code sản phẩm; giữ `FEATURE_PARITY_NOT_VERIFIED`.
## Phase L10 — Đối chứng giải mã `no_repeat_ngram_size=3` — 2026-11-17

Chạy lại cùng 2.328 sample ID với cùng checkpoint, pose, frame sampling/seed 42, batch 16, beam 4, tối đa 100 token; chỉ đổi `no_repeat_ngram_size` từ 0 sang 3. Danh sách input, tham chiếu và số frame khớp giữa hai lượt.

| Cấu hình | WER | Substitution | Deletion | Insertion | Câu khớp hoàn toàn |
|---|---:|---:|---:|---:|---:|
| Không chặn lặp | 0,8235 | 18.756 | 9.013 | 6.129 | 37/2.328 |
| no_repeat_ngram_size=3 | 0,7906 | 18.194 | 9.601 | 4.747 | 36/2.328 |

WER giảm 0,03294, tương đương 3,29 điểm phần trăm; tổng edit giảm 1.356. Insertion giảm 1.382 và substitution giảm 562, nhưng deletion tăng 588. Trong từng clip, WER cải thiện ở 436 clip, xấu đi ở 257 và bằng nhau ở 1.635; 863 prediction thay đổi. Đây là cải thiện nhỏ nhưng có thật theo WER, không phải model đã dịch tốt: WER vẫn 0,7906 và số câu khớp nguyên vẹn giảm từ 37 xuống 36.

Heuristic excess 8-gram giảm từ 22.789 xuống 20.867 lượt (giảm khoảng 8,4%); số clip có ít nhất một excess 8-gram chỉ giảm nhẹ từ 1.807 xuống 1.790. Vì vậy giới hạn n-gram cắt bớt một phần lặp nhưng chưa giải quyết được hiện tượng này. Heuristic có n-gram chồng lấn, nên không diễn giải thành số từ lặp chính xác. Một ví dụ: câu “Ok, mix it up.” trước đó khiến model lặp một cụm dài ba lần; cấu hình mới rút thành câu ngắn hơn, nhưng vẫn sai tham chiếu.

Thời gian vòng suy luận là 560,73 giây so với 590,69 giây ở cấu hình gốc; khác biệt này không đủ để kết luận tùy chọn làm model nhanh hơn. Kết quả cho thấy ràng buộc lặp đáng giữ làm một biến thể benchmark, nhưng không nên xem là bản sửa chất lượng hoặc bật vào ứng dụng mà chưa đánh giá video thật và ngữ nghĩa. Lỗi từ/câu sai vẫn chiếm chính.

Tệp kết quả: `test_assets/p8_model_benchmark/unisign_how2sign_full_test_norepeat3_predictions.csv`, `unisign_how2sign_full_test_norepeat3_metrics.json`, `unisign_decode_no_repeat3_ablation.csv`, `unisign_how2sign_decode_ablation.json`. Không sửa code sản phẩm, checkpoint hay preprocessing; giữ `FEATURE_PARITY_NOT_VERIFIED`.
## Phase L11 — OpenRouter LLM post-edit cho Uni-Sign — 2026-11-17

### Thiết lập

- Đầu vào là 2.328 câu từ Uni-Sign với `no_repeat_ngram_size=3`; mỗi câu được hậu xử lý độc lập. Prompt yêu cầu giữ từ/ngữ nghĩa và thứ tự tối đa, chỉ bỏ lặp rõ ràng hoặc sửa lỗi ngữ pháp hiển nhiên; không được tự thêm nội dung.
- Không gửi bản dịch tham chiếu How2Sign cho LLM. Reference chỉ được dùng cục bộ sau đó để tính WER.
- `.env` cấu hình `openai/gpt-oss-20b`; đây là model thực tế được gọi qua OpenRouter, không phải model 28B. OpenRouter hiện liệt kê ID `openai/gpt-oss-20b` trên [trang model](https://openrouter.ai/openai/gpt-oss-20b).
- Gửi 291 request theo batch 8, temperature 0, reasoning thấp; 6 phản hồi JSON đầu tiên không khớp schema đã được gửi lại riêng và thành công. Cuối cùng đủ output cho 2.328/2.328 mẫu. API usage ghi nhận tổng chi phí **$0,01768**; vòng chạy chính mất 1.053 giây.

### So sánh WER và edit

| Cấu hình | WER | Substitution | Deletion | Insertion | Edit tổng | Câu khớp hoàn toàn |
|---|---:|---:|---:|---:|---:|---:|
| Uni-Sign + no-repeat 3 | 0,79056 | 18.194 | 9.601 | 4.747 | 32.542 | 36/2.328 |
| + hậu xử lý LLM | **0,78928** | 18.137 | 9.686 | 4.666 | 32.489 | 36/2.328 |

WER giảm **0,13 điểm phần trăm**, tương đương 53 edit ít hơn trên 41.163 từ tham chiếu. LLM sửa 256/2.328 prediction; WER theo clip giảm ở 69, tăng ở 32 và bằng ở 2.227 clip. Substitution giảm 57 và insertion giảm 81, nhưng deletion tăng 85. Số câu khớp nguyên văn sau chuẩn hóa không tăng.

Heuristic excess 8-gram giảm từ 20.867 xuống 20.703 lượt (khoảng 0,8%); số clip có excess giảm 1.790 xuống 1.787. Vì vậy LLM hầu như không khắc phục lặp. WER toàn bộ vẫn **0,78928**, còn quá cao để xem là dịch tốt. Trong mẫu kiểm tra, LLM chủ yếu làm sạch dấu câu/diễn đạt; nó không có video/pose để khôi phục dấu hiệu model đã nhận sai hoặc bỏ sót.

### Kết luận và tệp

Thử nghiệm text-only này không cho thấy cải thiện WER đáng kể. Không nên tích hợp LLM như một cách sửa chất lượng nhận dạng; có thể đánh giá riêng như tiện ích làm câu dễ đọc hơn, vẫn cần người dùng duyệt. Kết quả cũng chỉ áp dụng cho model `gpt-oss-20b` đang cấu hình và prompt bảo thủ này.

- `test_assets/p8_model_benchmark/unisign_how2sign_full_test_norepeat3_llm_predictions.csv` — output sau LLM và trạng thái.
- `test_assets/p8_model_benchmark/unisign_llm_ablation_comparison.csv` — so sánh từng ID, WER và S/D/I.
- `test_assets/p8_model_benchmark/unisign_how2sign_full_test_norepeat3_llm_metrics.json` — metric, token usage, cost và runtime.

Không sửa app, model hay preprocessing; không commit/push. `FEATURE_PARITY_NOT_VERIFIED` vẫn giữ nguyên.

## Phase L12 — Official Uni-Sign metrics and pose-confidence audit — 2026-11-18

### Evaluation method

- Reused the existing 2,328-row How2Sign test predictions for the original pose-only decode, `no_repeat_ngram_size=3`, and `no_repeat=3 + OpenRouter LLM`.
- Verified that all three CSVs have identical sample IDs in the same order and identical references.
- Scored with Uni-Sign's own `SLRT_metrics.translation_performance`: SacreBLEU tokenizer 13a plus the upstream ROUGE-L implementation. The application virtual environment and source code were not changed. BLEURT was not run in this phase.

### Results

| Decode | BLEU-1 | BLEU-4 | ROUGE-L | Exploratory micro-WER |
|---|---:|---:|---:|---:|
| Official pose-only decode | 39.44 | **14.41** | **34.61** | 0.82351 |
| `no_repeat_ngram_size=3` | **39.94** | 14.33 | 34.61 | 0.79056 |
| `no_repeat=3 + LLM` | 39.84 | 14.31 | 34.57 | **0.78928** |

The Uni-Sign paper reports How2Sign test pose-only BLEU-1 40.4, BLEU-4 14.5 and ROUGE-L 34.3. Our original decode is close on the paper's reported metrics (BLEU-4 difference -0.09; ROUGE-L +0.31). Therefore the prior WER 0.8235 alone overstated how poorly this checkpoint reproduces the benchmark under the paper's evaluation protocol. It still does not prove that each translation is semantically correct.

The decoder experiments do not improve the official SLT metrics: no-repeat 3 lowers BLEU-4 by 0.08 and leaves ROUGE-L effectively unchanged; adding the LLM lowers BLEU-4 by 0.10 and ROUGE-L by 0.04 relative to the original decode. The WER reductions therefore depend on the chosen metric and are not a robust reason to ship either post-processing option as a recognition-quality fix. Keep the official decoder as the current benchmark reference.

### Pose-confidence audit and parity status

- Loaded all 2,328 matching RTMPose test pose files and applied the same seed-42, maximum-256-frame selection used by the benchmark.
- At the upstream 0.3 confidence threshold, at least one hand had 16 or more of 21 landmarks valid in every sampled frame; mean best-hand valid-landmark coverage was 100% (minimum per-clip mean 99.95%). WER had effectively no linear correlation with that saturated coverage measure (Pearson r = -0.0015).
- This rules out *missing hand-confidence detections in these pre-extracted pose files* as a likely explanation for the benchmark errors. It does not test whether keypoint locations are anatomically correct; confidence can remain high for a misplaced landmark.
- There are 0 raw video files matching the 2,328 How2Sign test IDs in the local workspace. The available pose files are pre-extracted, so raw-video-to-RTMPose parity is still unverified. The product's MediaPipe 126D/BiGRU preprocessing is a different input contract from Uni-Sign's RTMPose whole-body pose format.

### Decision and next step

Do not integrate no-repeat 3 or the text-only LLM as an accuracy improvement. Keep the official Uni-Sign pose-only checkpoint and decoder as the benchmark baseline. Preserve `FEATURE_PARITY_NOT_VERIFIED`. Next, obtain a small, licensed set of raw How2Sign test videos whose IDs match the existing pose files, then compare official RTMPose output and current application preprocessing on those same frames. Do not tune further on the public test split; the current workspace has no matching raw validation videos/features.

## Retry runtime and real-video E2E — 2026-11-29

### Runtime outcome

- Restarted FastAPI at `http://127.0.0.1:8018`; `/health` and `/model-info` returned HTTP 200. The continuous pipeline is configured as `How2Sign DGS segmenter → Uni-Sign How2Sign pose-only`, with `per_request` workers and warm loading disabled.
- Restarted the React/Vite app at `http://127.0.0.1:5174`; the page returns HTTP 200 and the UI reports the recognition service online. Port 5173 belongs to another service and was left untouched.
- GPU had about 5.899 GiB free before this retry. This differs from the earlier failed session (~1.393 MiB free), but does not prove that GPU pressure caused those earlier worker crashes.

### Real video API requests

| Clip | Input | API | Model stages | Result / latency |
|---|---|---|---|---|
| `test_assets/p6/self_intro/how2sign_karen.mp4` | 9.77 s, 293 frames | HTTP 200 | DGS, Uni-Sign, RTMPose on CUDA | 4 segments; ~70.2 s end-to-end |
| `test_assets/demo_continuous_asl/01_airplane_controls.mp4` | 25.28 s, 632 frames | HTTP 200 | DGS, Uni-Sign, RTMPose on CUDA | 6 segments; ~80.9 s end-to-end |

Both requests completed through `POST /continuous-translate`. No 503 or worker crash occurred in these two retries. The longer clip took about 3.2× its duration, so this is offline processing rather than real-time translation. Two successful requests in one session do not establish stability across repeated runs or machines.

### Exploratory transcript comparison

Using the locally stored reference annotations and a simple lowercase word-token WER calculation (not the official benchmark evaluator):

| Clip | Reference words | S / D / I | Exploratory WER | Segments: prediction / reference |
|---|---:|---|---:|---|
| Short self-introduction | 27 | 22 / 0 / 2 | 0.889 | 4 / 1 |
| Longer clip | 45 | 31 / 2 / 51 | 1.867 | 6 / 3 |
| Combined micro | 72 | 53 / 2 / 53 | 1.500 | — |

The short clip reference begins “Hi, my name is Karen Lange…” while the pipeline produced unrelated phrases including “Hi, I'm Dan Larew…”. The long clip also contains substantial insertions and repetitions. These two clips are a smoke sample, not a representative benchmark; WER above 1 is possible because insertions exceed the reference length. The successful HTTP responses therefore demonstrate execution, not accurate ASL translation.

### What remains unverified

- **At this point in the original retry log, browser upload was NOT VERIFIED.** The follow-up below supersedes that status and records the successful browser-driven flow.
- **Runtime stability: PARTIAL.** The two real-video API calls succeeded after earlier worker exits, but there has not been a repeated stress/restart test to identify the cause or prove the crash is fixed.
- **Recognition quality: POOR in this small smoke sample.** Both videos are heavily mismatched and over-segmented. Do not use this as a quality claim.
- **Feature parity: `FEATURE_PARITY_NOT_VERIFIED`.** No changes were made to preprocessing or checkpoints, and these results do not validate MediaPipe 126D/BiGRU feature compatibility.

No model, checkpoint, preprocessing, or application source changes were made for this retry. No commit or push.

## Browser-driven functional E2E — 2026-11-29 (follow-up)

This follow-up supersedes the earlier browser-upload status above: using the supported browser file-chooser flow, the actual React UI successfully uploaded `test_assets/p6/self_intro/how2sign_karen.mp4` to the local app and rendered the backend response.

- Three UI-originated recognition requests completed successfully: initial Translate (~75.2 s), a second Translate (~49.8 s), and Retry recognition (~49.0 s). Each returned the same four-segment draft; no HTTP error or visible UI error occurred. `/health`, `/model-info`, and the page at ports 8018/5174 returned HTTP 200 after the run.
- Tested editing the draft and Confirm; the final-text area showed the confirmed phrase. Undo removed the confirmed phrase and restored an empty final text.
- Tested Copy text and read the browser clipboard; it exactly matched the text shown in the final-text field.
- Tested Clear; it emptied the final text and reset the selected clip/draft back to “Ready for a clip”. If Clear is intended to clear only the transcript, this broader reset should be reviewed.
- Tested Show to audience; the confirmation dialog displayed the text at 48 px, Increase changed it to 56 px, Decrease restored 48 px, and Close display returned to the editor.

**Functional UI E2E: PASS** for upload → API → rendered draft → edit/confirm → final text, plus Retry, Undo, Copy, Clear, and audience display. This does not indicate translation quality: the draft remained highly inaccurate (4 segments versus 1 reference sentence) and total inference took roughly 5–8 times the clip duration in these UI runs. `FEATURE_PARITY_NOT_VERIFIED` remains unchanged. Runtime stability across restarts/longer sustained use remains only partially verified.

## Karen clip ablation: DGS on vs off — 2026-11-29

This section uses the same reference transcript and the repository benchmark's `aggregate_edits` tokenizer so the two conditions are directly comparable. It supersedes the earlier ad-hoc exploratory WER for this Karen clip; WER is still a word-overlap metric, not a semantic-accuracy score.

- Reference: “Hi, my name is Karen Lange, and I'm a licensed aestheticism and today we're going to be talking about the benefits of a facial scrub.” (25 normalized word tokens).
- **DGS → Uni-Sign:** DGS produced 4 segments for this one-sentence reference. Prediction: “Hi! Hi, I'm Dan Larew and I'm a photographer. It's not a harsh tactic, it's not a harsh tactic. He's talking about the wicked.” Result: S=20, D=1, I=0; 21 edits; WER **0.84**.
- **Uni-Sign whole clip, no DGS:** RTMPose processed the 293-frame video; Uni-Sign used 256 sampled frames and translated it as one segment. Prediction: “Hi, I'm Dean Lanie and I'm a licensed AA sync expert, and I'm going to talk to you about some of the benefits of renting a camera.” Result: S=8, D=4, I=6; 18 edits; WER **0.72**. Strict checkpoint load succeeded, pose and translation ran on CUDA; wall clock was about 35.1 s.

**On this Karen clip, removing DGS reduced WER by 12 percentage points (3 fewer edits).** The likely failure is DGS over-segmenting a short, single-sentence clip and removing context from each Uni-Sign inference. Both translations remain substantially wrong: the no-DGS output misidentifies the name and topic, while the DGS output contains unrelated segments.

This single-clip result differs from the separate five-video long-clip cohort, where DGS reduced aggregate WER from 97.24% to 78.32%, mainly by preventing Uni-Sign from collapsing an entire long video into a very short transcript. Do not remove DGS globally based on Karen alone; short clips and long continuous videos behave differently. Any adaptive routing needs to be chosen on validation data.

Artifacts: `test_assets/p6_model_comparison/karen_unisign_no_dgs.json` and `test_assets/p6_model_comparison/karen_dgs_ablation.json`.
