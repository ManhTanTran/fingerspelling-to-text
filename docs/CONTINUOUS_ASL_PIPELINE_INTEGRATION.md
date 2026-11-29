# Tích hợp pipeline ASL liên tục: DGS + Uni-Sign

Ngày cập nhật: 2026-11-29
Trạng thái hiện tại (2026-11-29): luồng API và React E2E đã chạy thành công trên video thật sau khi khởi động lại backend. Runtime chỉ được đánh giá PARTIAL vì đã có lỗi worker/CUDA ở các lần đầu; độ chính xác thấp và `FEATURE_PARITY_NOT_VERIFIED`.

## Phạm vi

Pipeline thử nghiệm nhận một video MP4/WebM hoàn chỉnh, dùng checkpoint DGS How2Sign run11 để dự đoán số đoạn và ranh giới, sau đó dùng Uni-Sign How2Sign pose-only để dịch từng đoạn sang tiếng Anh. Giao diện cho phép sửa bản nháp và xác nhận như luồng upload hiện có.

Pipeline này chưa được nối vào tab webcam Live. Bộ đếm câu hiện dùng thời lượng toàn clip cùng một count prior fit trên train; khi video còn tiếp diễn thì chưa có tổng thời lượng. Không dùng kết quả này để tuyên bố đã có live sentence boundary detection.

## Luồng dữ liệu

1. React gửi MP4/WebM đến `POST /continuous-translate`.
2. FastAPI lưu upload tạm thời và gọi worker DGS trong runtime riêng.
3. Worker DGS trích Holistic pose, kiểm tra SHA-256 checkpoint, dự đoán các điểm BIO `B`, rồi ước lượng số câu bằng count prior run11. Các điểm cắt lấy từ điểm BIO cao nhất, cách nhau tối thiểu 2 giây.
4. Worker Uni-Sign trích RTMPose toàn thân từ video gốc, cắt pose theo các frame boundary, giới hạn tối đa 256 frame cho mỗi đoạn và strict-load checkpoint How2Sign.
5. API trả bản dịch tổng hợp, từng câu, mốc thời gian, số frame và thời gian từng stage. React hiển thị các câu để xem/sửa/xác nhận.
6. Video tạm được xóa khi request kết thúc.

## Worker nạp sẵn (warm mode)

Mặc định backend giữ hai worker chạy lâu dài: DGS (runtime DGS) và Uni-Sign (runtime Uni-Sign). Model được nạp một lần khi backend khởi động (chạy nền, khoảng 30 giây); `/health` báo `continuous_asl.loaded` và `warm_state`. Mỗi request gửi lệnh JSON qua stdin của worker (`scripts/_worker_protocol.py`):

1. Song song: DGS trích Holistic + tách đoạn; Uni-Sign trích RTMPose và giữ pose trong bộ nhớ.
2. Uni-Sign dịch các đoạn từ pose đã có.

Không thay đổi model, preprocessing hay tham số giải mã. Worker chết hoặc quá thời gian chờ sẽ được khởi động lại ở request kế tiếp. Tắt bằng `FSBOARD_CONTINUOUS_WARM=0` để quay về cách chạy mỗi request một process. Hai script worker vẫn chạy được dạng CLI một lần như trước.

Đo ngày 2026-11-27 trên clip smoke 30 giây (RTX 5060, i7-12700F, máy đang có tải nền nên Holistic dao động 31–83 giây). Chạy xen kẽ hai backend trong cùng điều kiện:

| Lượt | Cách cũ (mỗi request) | Warm + song song | Output so với baseline |
|---|---:|---:|---|
| 1 | 159,2 s | 79,8 s | giống hệt 6/6 đoạn |
| 2 | 126,2 s | 41,2 s | giống hệt 6/6 đoạn |

Phần tiết kiệm cố định là khởi động process và nạp model (~38 giây khi máy rảnh). Phần còn lại bị giới hạn bởi MediaPipe Holistic trên CPU; chưa đạt thời gian thực. Worker giữ bộ nhớ GPU suốt thời gian backend chạy.

## Model và môi trường mặc định

- Segmenter: `finetune_how2sign_dgs_100/checkpoints/dgs_asl_1100_warmstart_run_011`.
- Segmenter runtime: `D:\how2sign_dgs_finetune_100_runtime\venv\Scripts\python.exe`.
- Translator: `test_assets/model_tests/unisign/weights/how2sign_pose_only_slt.pth`.
- Uni-Sign runtime: `test_assets/model_tests/unisign/.venv/Scripts/python.exe`.
- RTMPose: ONNX Runtime GPU trong `test_assets/model_tests/unisign/ort-gpu`, thiết bị mặc định `cuda`.
- Hash segmenter được ghim trong `configs/continuous_asl.json`; worker từ chối checkpoint khác hash.

Có thể override đường dẫn bằng các biến trong `.env.example`: `FSBOARD_DGS_SEGMENTER_CHECKPOINT`, `FSBOARD_DGS_RUNTIME_PYTHON`, `FSBOARD_UNISIGN_ROOT`, `FSBOARD_UNISIGN_RUNTIME_PYTHON`, `FSBOARD_UNISIGN_CHECKPOINT`, `FSBOARD_UNISIGN_POSE_DEVICE`.

## Tích hợp ứng dụng

- API: `POST /continuous-translate`; `/health` và `/model-info` công bố trạng thái cấu hình `continuous_asl`.
- UI: tab upload có lựa chọn `Continuous ASL → English`; từng đoạn dịch có thể mở xem theo timestamp.
- Endpoint `/predict` và cách nhận diện fingerspelling hiện tại được giữ nguyên.
- Kết quả Continuous ASL được ghi rõ là thử nghiệm và yêu cầu người dùng xem lại.

## Kiểm tra runtime mới nhất — 2026-11-29

- `/health` và `/model-info` trên cổng 8018 đều trả HTTP 200; API báo continuous-ASL đã cấu hình, nhưng worker chưa được nạp sẵn (`per_request`, `warm=disabled`).
- Clip thật `test_assets/p6/self_intro/how2sign_karen.mp4` (~9,77 giây) được gửi multipart tới `/continuous-translate` ba lần. Hai request đầu trả HTTP 503 sau 54,588 và 58,756 giây ở bước `Uni-Sign sentence translation`; lần thứ hai có worker exit code `3221225477` (`0xC0000005`) và không có stderr. Lần thứ ba thử RTMPose CPU nhưng DGS dừng trước đó với `torch.AcceleratorError: CUDA error: unknown error`. Cả ba đều không trả output dịch.
- GPU RTX 5060 lúc kiểm tra còn khoảng 1,393 MiB trống. Đây là dấu hiệu có thể có áp lực tài nguyên, nhưng chưa xác minh được quan hệ nhân quả; Windows không ghi được sự kiện crash phù hợp và chưa biết module native gây lỗi. Chuyển RTMPose sang CPU không khắc phục được lần thử vì DGS vẫn gặp CUDA error.
- Frontend cổng 5174 hiện báo API Online. Thao tác chọn file qua UI chưa hoàn tất vì file chooser không mở; do đó chưa xác nhận request từ React, hiển thị bản dịch, hay các hành động sửa/xác nhận trên kết quả continuous-ASL.
- Chưa chạy clip dài sau khi clip ngắn thất bại. Không thêm WER/BLEU hay nhận định chất lượng từ lần chạy lỗi này.

Thứ tự tiếp tục: (1) ổn định GPU/runtime và xác định module native gây crash; (2) chạy lại clip câu ngắn; (3) chạy clip dài; (4) thực hiện Upload → Translate → Edit/Confirm trực tiếp trong browser. Chỉ đánh dấu các bước sau PASS khi có response và giao diện thực tế.

## Giới hạn đã biết

- DGS được fine-tune trên How2Sign, nhưng ranh giới do annotation alignment không nhất thiết là ranh giới ngôn ngữ học ASL. Đây là chuyển miền và kết quả run11 trên held-out chỉ là pilot.
- Count prior có độ phù hợp hạn chế (train MAE 4,833 câu; R² 0,284). Ranh giới được chọn từ peak BIO sau khi đã ước lượng số câu, nên có thể ghép hoặc cắt câu sai.
- Uni-Sign xử lý từng đoạn độc lập và giới hạn đầu vào 256 frame/đoạn. Đoạn dài vẫn có thể bị lấy mẫu frame.
- Checkpoint Uni-Sign được chọn theo How2Sign; output tiếng Anh không phải bằng chứng dịch đúng ngữ nghĩa.
- Input pose của hai model khác với preprocessing MediaPipe 126D của FSBoard fingerspelling; không được dùng làm bằng chứng `FEATURE_PARITY_VERIFIED`.
- React upload/review E2E đã được xác nhận trong phần theo dõi bên dưới. Ổn định worker qua nhiều lần khởi động và `FEATURE_PARITY_NOT_VERIFIED` vẫn còn.

## Kết quả smoke trên video thật

- Nguồn: How2Sign `G0Q6AlvH96I-2-rgb_front.mp4`; tạo bản cắt đầu video 30 giây để nằm dưới giới hạn upload 100 MB. File thử tạm: `C:\Users\ADMIN\AppData\Local\Temp\fsboard-continuous-asl-smoke-30s.mp4` (900 frame, 1280×720, 30 FPS, 9,4 MiB).
- Gửi file qua FastAPI `POST /continuous-translate`; API thành công, checkpoint Uni-Sign strict-load; DGS, Uni-Sign và RTMPose đều chạy CUDA.
- Pipeline trả 6 đoạn với boundary (giây): 8,77; 13,77; 17,97; 23,13; 29,33.
- Thời gian: DGS pose + segmentation 45,45 giây; RTMPose + Uni-Sign 56,12 giây; tổng 101,59 giây cho video 30 giây.
- So với annotation realigned trong 0–30 giây, điểm 17,97 giây chia đôi reference span 13,83–22,57 giây; đoạn cuối cũng bị ảnh hưởng vì clip smoke bị cắt giữa video gốc. Bản dịch có ý gần ở một số cụm nhưng nhiều từ sai/lược; không tính WER/BLEU từ clip bị cắt này.
- `/health` liệt kê `continuous_asl` và không báo blocker. Frontend đang chạy cổng 5174 trỏ tới backend cổng 8018. Chưa tự động upload từ trình duyệt để xác nhận React nhận và render response.

Kết luận smoke: luồng API video thật đã chạy xuyên qua cả hai model, nhưng smoke này chưa xác nhận chất lượng dịch và cho thấy ranh giới cần được cải thiện. Không coi đây là kết quả benchmark mới.

Benchmark service trên toàn bộ 5 video local (160 câu tham chiếu) cho boundary F1 59,6% @ IoU 0,3 và WER transcript ghép 78,3%. Cohort đã chọn theo mật độ câu cao, nên đây là pilot có thiên lệch mẫu. Chi tiết, S/D/I và lỗi theo clip tại `docs/CONTINUOUS_ASL_END_TO_END_BENCHMARK.md`.

## Kết luận hiện tại

Luồng chức năng đã được xác nhận bằng API trên hai video thật và bằng React E2E trên clip Karen: upload → nhận draft → sửa/xác nhận → final text, Retry, Undo, Copy, Clear và hiển thị cho người đối diện đều chạy. Chất lượng nhận diện vẫn kém; DGS chia clip một câu thành bốn đoạn, và thử nghiệm 5 video dài cho thấy kết quả phụ thuộc loại clip. Latency cao hơn thời lượng clip; hệ thống hiện phù hợp làm prototype có người xem lại, chưa phải bản dịch ASL đáng tin cậy. Giữ nguyên `FEATURE_PARITY_NOT_VERIFIED`. Nếu tiếp tục nghiên cứu, ưu tiên kiểm tra định tuyến clip ngắn/dài trên validation riêng và theo dõi độ ổn định worker; không chọn ngưỡng dựa trên test set.

## Retry on real videos — 2026-11-29

The previous three failing requests are retained above as history. On a fresh backend run, `/health` and `/model-info` returned HTTP 200, and both local real-video requests below completed with HTTP 200 through `POST /continuous-translate`:

- `test_assets/p6/self_intro/how2sign_karen.mp4`: 9.77 s / 293 frames; 4 predicted segments; about 70.2 s total latency. The reference has one sentence.
- `test_assets/demo_continuous_asl/01_airplane_controls.mp4`: 25.28 s / 632 frames; 6 predicted segments; about 80.9 s total latency. The reference has three sentences.

DGS, Uni-Sign, and RTMPose ran on CUDA in both requests. No worker exit or HTTP 503 recurred in this retry, though two requests in one session are not enough to establish stability. The transcript outputs were poor: exploratory WER was 0.889 and 1.867 per clip (1.500 combined micro-WER over 72 reference words; simple word normalization, not official benchmark scoring). The output includes unrelated substitutions, insertions, and over-segmentation. API execution is therefore working for these samples; translation quality is not.

At this point in the retry log, browser upload was **NOT VERIFIED** because the file chooser did not open under that automation attempt. The later Browser E2E follow-up below supersedes this historical status. `FEATURE_PARITY_NOT_VERIFIED` remains unchanged.

## Browser E2E follow-up — 2026-11-29

The file chooser is functional through the browser's supported file-chooser flow. The React UI uploaded the local 9.77-second How2Sign clip, sent it to the API, and rendered the returned draft. Initial Translate, a second Translate, and Retry recognition all completed (about 75.2 s, 49.8 s, and 49.0 s); all yielded the same four-segment draft. The API and app remained HTTP 200.

Edit draft → Confirm → Final text, Undo, clipboard Copy, Clear, and Show to audience were exercised. Audience display showed 48 px; Increase/Decrease changed 48→56→48 px. Clear also removed the selected clip and draft and returned the UI to “Ready for a clip”. The UI flow passes, while recognition remains poor and slow. This browser test does not verify feature parity or resolve the cause of earlier worker crashes.

## Karen clip DGS ablation — 2026-11-29

On the exact 9.77-second Karen clip used in the UI test, a controlled no-DGS run passed the whole video to one Uni-Sign segment (RTMPose + Uni-Sign checkpoint unchanged; 256/293 frames sampled). The same reference and repository word scorer gave:

| Mode | Segments | S / D / I | Edits | WER |
|---|---:|---:|---:|---:|
| DGS → Uni-Sign | 4 | 20 / 1 / 0 | 21 | 0.84 |
| Whole clip → Uni-Sign, no DGS | 1 | 8 / 4 / 6 | 18 | **0.72** |

No-DGS was better by 3 edits on this clip, though both outputs were poor. DGS over-segmented its single reference sentence. The five-video long-clip benchmark has the opposite aggregate result (WER 97.24% no DGS vs 78.32% with DGS), so this does not justify removing DGS across the product. See the ablation JSON in `test_assets/p6_model_comparison/` and the E2E report for predictions and caveats.
