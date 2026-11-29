# P6 — Chẩn đoán pipeline video và model

Ngày chạy: 2026-10-27
Branch: `ui/capture-review-flow`
Commit nền: `f1c8a842a009f5e4b209978966f776cf46160fe1`

## Mục tiêu và giới hạn

Báo cáo gồm hai phần: chẩn đoán chọn tay/coordinate adapter trên một clip chưa có nhãn, và pilot có nhãn trên 8 sequence từ test split ChicagoFSWild. ChicagoFSWild là ASL fingerspelling in-the-wild, khác miền video selfie FSBoard; điểm ở đây không được xem là accuracy trên FSBoard.

Không tải dataset, không sửa checkpoint và không thay đổi preprocessing/model code. Kết quả máy đọc được lưu tại `test_assets/p6/pipeline_model_diagnostic.json` (tệp này nằm trong vùng test bị loại khỏi Git).

## Clip và môi trường

| Trường | Giá trị |
|---|---|
| Clip | `test_assets/model_tests/openfs/openfs_smoke_short.mp4` |
| Khung hình | 119, 960×540, khoảng 29.97 FPS, 3.97 giây |
| Transcript chuẩn | Không có |
| Checkpoint | `checkpoints/bigru_ctc_motion_best.pt`, SHA-256 `25c000b5e460444eac6a09fbc545267d395dc7ce83ea25e87de0a72e56faf3fd` |
| MediaPipe model | `models/hand_landmarker.task`, SHA-256 `fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1` |
| Python / PyTorch | 3.11.9 / 2.14.1+cpu |
| Thiết bị model | CPU; bản PyTorch trong `.venv-p4` không có CUDA |

## Kết quả chạy thực

| Chọn tay | Coordinate adapter | Prediction thô | Landmark / tổng frame | Độ phủ | Shape đặc trưng | Backend | Model |
|---|---|---|---:|---:|---:|---:|---:|
| Tự động | `pixel_xy_preserve_z` | rỗng | 59 / 119 | 49.58% | `(59,126)` | 5,253 ms | 65.89 ms |
| Trái | `pixel_xy_preserve_z` | rỗng | 59 / 119 | 49.58% | `(59,126)` | 2,593 ms | 7.18 ms |
| Phải | `pixel_xy_preserve_z` | `hasl3` | 106 / 119 | 89.08% | `(106,126)` | 2,604 ms | 13.44 ms |
| Phải | `normalized_xyz` | rỗng | 106 / 119 | 89.08% | `(106,126)` | 2,585 ms | 12.29 ms |

## Diễn giải

- **Có bằng chứng pipeline tác động mạnh trên clip này.** Tự động chọn tay trái, chỉ giữ 59 frame và cho prediction rỗng; ép tay phải giữ 106 frame và đổi prediction thành `hasl3`.
- **Coordinate adapter cũng làm thay đổi kết quả.** Với cùng tay phải và cùng 106 frame, `pixel_xy_preserve_z` cho `hasl3`, còn `normalized_xyz` cho prediction rỗng. Chưa có cặp landmark FSBoard cùng video để xác định adapter nào tương thích đúng.
- Hai prediction còn lại đều chưa được chấm với transcript chuẩn. Vì vậy chưa thể kết luận `hasl3` tốt hơn, cũng chưa thể quy lỗi tổng thể cho model hoặc preprocessing.
- Các latency ở bảng là của môi trường CPU. Chúng không phản ánh tốc độ khi model chạy trên GPU và không phải thước đo accuracy.

## Pilot có nhãn từ ChicagoFSWild

Trang chính thức mô tả ChicagoFSWild là tập ASL fingerspelling tự nhiên trong video online; CSV có partition và `label_proc` để dùng trong training/testing. Tập gốc có 7.304 sequence. [Nguồn dataset và mô tả CSV](https://home.ttic.edu/~klivescu/ChicagoFSWild.htm).

Mình chỉ đọc **1 MiB đầu** của archive 14.270.632.063 byte bằng HTTP Range để lấy `ChicagoFSWild.csv` (904.482 byte); không tải archive frames hay toàn dataset. Tải ba video nguồn cần cho các sequence đã chọn và cắt thành 8 clip. Các clip chiếm khoảng 1,82 MB trong `test_assets/p6/chicago_test_clips/`; các video nguồn đã tải nằm trong thư mục test bị loại khỏi Git và chiếm khoảng 72,6 MB. Mẫu người dùng gửi khớp sequence `aslized/ben_jarashow_1759`, có reference `jasll` và 34 frame.

| Clip | Reference | Prediction auto | Landmark / frame | CER |
|---|---|---|---:|---:|
| `cfw_test_01` | `jasll` | `jasl` | 34 / 34 | 20% |
| `cfw_test_02` | `issue` | `ysu` | 26 / 26 | 60% |
| `cfw_test_03` | `taboo` | rỗng | 21 / 21 | 100% |
| `cfw_test_04` | `asl` | rỗng | 22 / 22 | 100% |
| `cfw_test_05` | `mythbusters` | rỗng | 3 / 75 | 100% |
| `cfw_test_06` | `myth` | `mith` | 26 / 26 | 25% |
| `cfw_test_07` | `boston` | `bonen` | 29 / 29 | 50% |
| `cfw_test_08` | `runner` | `runner` | 46 / 46 | 0% |

Trên 8 mẫu, auto + `pixel_xy_preserve_z` đạt **CER 60%**, **WER 87,5%**, **exact match 1/8 (12,5%)**. Đây là pilot nhỏ ngoài miền FSBoard, không đủ để kết luận accuracy tổng quát hoặc so trực tiếp với điểm test lịch sử của FSBoard.

Manifest và prediction chi tiết: `test_assets/p6/chicago_test_manifest.csv` và `test_assets/p6/chicago_labeled_pilot_auto.json`. Kết quả ablation nằm trong `test_assets/p6/chicago_side_adapter_ablation.json` và `test_assets/p6/chicago_forced_side_comparison.json`.

### Ablation chọn tay và adapter

| Clip | Chế độ | Độ phủ | Prediction | CER |
|---|---|---:|---|---:|
| `cfw_test_05` — `mythbusters` | Auto (chọn phải) | 3/75 (4%) | rỗng | 100% |
| `cfw_test_05` — `mythbusters` | Ép trái | 75/75 (100%) | `mythbstars` | 18,2% |
| `cfw_test_03` — `taboo` | Auto (chọn phải) | 21/21 (100%) | rỗng | 100% |
| `cfw_test_03` — `taboo` | Ép trái | 21/21 (100%) | `taro` | 40% |
| `cfw_test_02` — `issue` | Auto trái, adapter pixel | 26/26 (100%) | `ysu` | 60% |
| `cfw_test_02` — `issue` | Auto trái, adapter normalized | 26/26 (100%) | rỗng | 100% |

Kết quả `mythbusters` chứng minh chọn tay gây mất phần lớn dữ liệu của riêng clip này; ép trái tăng độ phủ từ 4% lên 100%. Kết quả `taboo` cho thấy đủ landmark vẫn chưa bảo đảm chọn đúng tay ký. Adapter cũng đổi prediction của `issue`. Đây là bằng chứng pipeline ảnh hưởng mạnh, còn độ đúng của adapter nào vẫn chưa được xác nhận bằng landmark chuẩn cùng nguồn.

So sánh ép một bên cố định trên cả 8 clip cho CER 51,1% bên trái và 77,8% bên phải; không bên nào là chính sách tốt cho toàn bộ tập. “Oracle” chọn bên có CER thấp hơn sau khi biết transcript đạt CER 28,9%, nhưng đây chỉ là phân tích hậu nghiệm, không phải kết quả vận hành.

### Chạy OpenFS trên cùng 8 clip

Đã strict-load checkpoint public `recognizer_fsboard` (SHA-256 `0E66C64BAA9C4BB1E1299AEAC2A4C4668204674677931398640CAA4BAAFFD5D1`) bằng preprocessing Holistic và `MediaPipeDataset` trong source OpenFS, trên RTX 5060 (`cuda:0`). OpenFS nhận đầu vào 42D; các chuỗi đặc trưng dưới đây có thể dài hơn số frame vì pipeline ghép chuỗi tay phải/trái. MediaPipe extraction vẫn chạy CPU. Kết quả máy đọc được lưu ở `test_assets/p6/openfs_labeled_pilot.json` (vùng test bị loại khỏi Git).

| Clip | Reference | OpenFS | CER OpenFS | BiGRU hiện có | CER BiGRU | OpenFS landmark |
|---|---|---|---:|---|---:|---:|
| `cfw_test_01` | `jasll` | `jas` | 40% | `jasl` | 20% | 34/34 |
| `cfw_test_02` | `issue` | `5 isum` | 80% | `ysu` | 60% | 26/26 |
| `cfw_test_03` | `taboo` | `get aboard` | 120% | rỗng | 100% | 21/21 |
| `cfw_test_04` | `asl` | `a good joke deserves a good laug` | 966,7% | rỗng | 100% | 22/22 |
| `cfw_test_05` | `mythbusters` | `myth bauters` | 27,3% | rỗng | 100% | 74/75 |
| `cfw_test_06` | `myth` | `mitth` | 50% | `mith` | 25% | 26/26 |
| `cfw_test_07` | `boston` | `bobsen` | 50% | `bonen` | 50% | 29/29 |
| `cfw_test_08` | `runner` | rỗng | 100% | `runner` | 0% | 0/46; Holistic không tìm thấy tay |

Trên cùng 8 reference, OpenFS đạt **CER 122,2%**, **WER 212,5%**, exact match **0/8**; BiGRU đạt **CER 60%**, **WER 87,5%**, exact match **1/8**. CER/WER OpenFS vượt 100% vì một số output là nhiều từ/câu trong khi reference của các clip này là một từ; đây là sai khớp đầu ra rõ ràng trong pilot, nhưng bộ mẫu nhỏ và khác miền nên không đại diện điểm benchmark FSBoard. Kết quả này cũng không cô lập kiến trúc: OpenFS và BiGRU có preprocessing/feature pipeline khác nhau (42D so với 126D).

Thời gian OpenFS trung bình khoảng **3,65 giây/clip** end-to-end. Trên 7 clip có landmark, model inference trung bình khoảng **217 ms** trên GPU; lượt warm-up đầu mất 1,14 giây, các lượt còn lại khoảng 31–136 ms. Phần lớn thời gian là trích landmark CPU. Có một clip thất bại trước inference vì Holistic không tìm thấy tay; trường hợp này được tính prediction rỗng trong metrics end-to-end. Dù model chạy trên GPU, pipeline hiện tại vẫn không đạt thời gian thực cho các clip ngắn này.

Lệnh tái hiện tại alias ASCII `D:\Work\fsboard-p4`:

```powershell
& test_assets\model_tests\openfs\.venv\Scripts\python.exe -X utf8 test_assets\p6\run_openfs_labeled_pilot.py
```

Phép đo chỉ là pilot trên 8 clip ChicagoFSWild; không thay thế test set FSBoard, không xác minh feature parity và không chứng minh chất lượng tổng quát của checkpoint.

### Chạy lại sau khi bổ sung metadata preprocessing

Đã chạy lại cùng 8 clip qua cả hai service. Checkpoint SHA-256 của mỗi model không đổi; **8/8 prediction của từng model khớp chính xác với lượt trước**. Metrics cũng giữ nguyên:

| Model | CER | WER | Exact match | So với lượt trước |
|---|---:|---:|---:|---|
| BiGRU 126D | 60% | 87,5% | 1/8 | Không đổi |
| OpenFS 42D | 122,2% | 212,5% | 0/8 | Không đổi |

Lượt cập nhật vừa rồi bổ sung metadata shape/pipeline và cách UI hiển thị; không đổi checkpoint hoặc phép biến đổi đầu vào, nên không có cải thiện accuracy. Kết quả BiGRU mới ở `test_assets/p6/chicago_labeled_pilot_auto_rerun.json`; OpenFS ở `test_assets/p6/openfs_labeled_pilot_rerun.json`.

### BiGRU: retry tay đối diện khi độ phủ thấp

Đã bổ sung vào `VideoInferenceService` một retry chỉ cho chế độ chọn tay tự động: nếu tay được khóa đầu tiên có landmark ở dưới 50% số frame, chạy lại tracker với tay còn lại; chỉ dùng chuỗi thứ hai khi nó có độ phủ cao hơn. Chọn tay thủ công không bị retry. Pipeline OpenFS vẫn dùng preprocessing Holistic chính thức của checkpoint.

Trên cùng 8 clip, BiGRU CER giảm từ **60% xuống 40%** (27 xuống 18 lỗi ký tự); WER vẫn **87,5%**, exact match vẫn **1/8**. Thay đổi đến từ `mythbusters`: độ phủ tăng **3/75 (4%) → 75/75 (100%)**, prediction đổi từ rỗng thành `mythbstars` (CER clip 18,2%). Bảy prediction còn lại không đổi. OpenFS không thay đổi; nó giữ CER 122,2% trên pilot này.

Retry tốn thêm khoảng **3,0 giây** trên clip `mythbusters` (backend tổng khoảng 6,0 giây). Đây là heuristic về độ phủ, không đảm bảo prediction đúng; cần kiểm tra trên video thuộc miền FSBoard trước khi xem là cải thiện benchmark.

### OpenFS: MediaPipe Hands fallback nếu Holistic không thấy tay

OpenFS giữ nguyên Holistic chính thức khi detector này tìm được tay. Nếu cả chuỗi tay trái và phải đều rỗng, service chạy thêm MediaPipe Hands, quy đổi landmarks về pixel x/y theo kích thước frame, rồi vẫn dùng `MediaPipeDataset` chính thức để chuẩn hóa và tạo tensor 42D. Fallback được ghi riêng là `openfs_hands_fallback_normalized_xy_42d`; tính tương thích landmark với dữ liệu huấn luyện chưa được xác minh.

Trên clip `runner`, Holistic phát hiện **0/46** frame; fallback tìm được tay ở **46/46** frame, tạo input `(92,42)` và prediction đổi từ rỗng thành `runer` (CER clip **16,7%**). Toàn bộ 8 clip đạt CER **111,1%** (50/45 lỗi ký tự), giảm từ 122,2%; WER vẫn **212,5%** và exact match vẫn **0/8**. Bảy prediction khác không đổi. Checkpoint OpenFS giữ nguyên. Fallback mất khoảng **1,8 giây** trên clip này và làm tổng backend khoảng 8,6 giây; đây là cải thiện độ phủ cho một clip, chưa khắc phục việc model sinh output dài/sai ở các clip còn lại.

## Dữ liệu còn thiếu để kết luận cho FSBoard

Repo và các tệp người dùng cung cấp hiện không có FSBoard test NPZ nhỏ cùng label. `TASK3.zip` có checkpoint cùng artifacts metrics/prediction lịch sử, nhưng không có NPZ hoặc video. `single_clip_for_inference.npz` của OpenFS có `words` rỗng. Không lấy các prediction CSV lịch sử làm kết quả inference mới.

Để chấm model **trên cùng miền với training FSBoard** và xác minh feature parity, cần một trong hai đầu vào:

1. Tập **16–32 mẫu test NPZ đã xử lý**, có label và mapping nguồn đáng tin cậy; hoặc
2. **5–10 video ngắn** theo đúng kiểu fingerspelling liên tục của FSBoard, kèm transcript chính xác cho từng clip.

Khi có NPZ nhỏ, chạy `scripts/evaluate_checkpoint.py` để đo CER/WER/exact match trên đặc trưng đã xử lý; phép này đánh giá model trên dữ liệu FSBoard nhưng không xác minh RGB→landmark. Khi có video có nhãn, so sánh auto/left/right trên cùng clip để đo tác động chọn tay, rồi kiểm tra adapter trên development set. Không dùng held-out set để chọn adapter.

## Lệnh tái hiện

Trong môi trường Windows này, chạy từ alias ASCII `D:\Work\fsboard-p4`; MediaPipe native dừng khi khởi chạy từ đường dẫn workspace có dấu tiếng Việt.

```powershell
Set-Location D:\Work\fsboard-p4

\.venv-p4\Scripts\python.exe scripts\predict_video.py `
  --video test_assets\model_tests\openfs\openfs_smoke_short.mp4 `
  --checkpoint checkpoints\bigru_ctc_motion_best.pt `
  --hand-model models\hand_landmarker.task `
  --hand right `
  --coordinate-adapter pixel_xy_preserve_z

\.venv-p4\Scripts\python.exe scripts\predict_video.py `
  --video test_assets\model_tests\openfs\openfs_smoke_short.mp4 `
  --checkpoint checkpoints\bigru_ctc_motion_best.pt `
  --hand-model models\hand_landmarker.task `
  --hand right `
  --coordinate-adapter normalized_xyz
```

Đổi `--hand right` thành `--hand left` hoặc bỏ `--hand` để chạy policy tự động. Không dùng output trên clip không nhãn để báo cáo accuracy.
