# Pilot đánh giá DGS segmenter trên How2Sign liên tục

**Ngày chạy:** 2026-11-18
**Trạng thái:** Hoàn tất pilot 5 video; chưa phải điểm benchmark toàn bộ test split.

## Kết quả chính

Checkpoint Moryossef DGS đã nạp strict và chạy trên video ASL liên tục sau khi tạo đúng đầu vào MediaPipe Holistic 3D. Schema đặc trưng khớp model (`(T,50,3)` sau preprocessing, thêm vận tốc thành `(T,50,6)`). Tuy nhiên, chất lượng ranh giới câu trên pilot thấp: DGS dự đoán 92 đoạn so với 160 câu tham chiếu; segment F1 micro ở IoU 0,3 là **0,159**. Frame F1 micro của DGS là **0,910**, frame F1 macro **0,914**; baseline đánh dấu toàn bộ video là đang ký đạt frame F1 macro **0,945**. Baseline đơn giản còn cao hơn nên frame-level score không cho thấy DGS phân biệt ranh giới câu tốt.

Kết quả này **không ủng hộ dùng checkpoint DGS làm bộ tự động cắt câu ASL ở trạng thái hiện tại**. Nó chỉ đo phân đoạn; chưa chạy Uni-Sign và chưa đo chất lượng dịch sau khi cắt.

## Dataset và phạm vi tải

How2Sign là bộ video ASL liên tục có phụ đề tiếng Anh, gồm hơn 80 giờ trên toàn bộ dataset. Trang chính thức có video-level test frontal archive 23 GB và CSV English translation đã căn chỉnh thủ công; trang cũng cảnh báo biên dịch tiếng Anh không luôn khớp hoàn hảo với cấu trúc ASL. [Trang How2Sign](https://how2sign.github.io/), [bản ghi How2Sign trên Dataverse](https://dataverse.csuc.cat/dataset.xhtml?persistentId=doi%3A10.34810%2Fdata33).

Đã tải:

- Toàn bộ `how2sign_realigned_test.csv`: 423.682 byte, 2.357 hàng, 184 video name.
- Năm video frontal **liên tục** thuộc split test, chọn xác định theo số annotation câu cao nhất mỗi video: tổng 160 câu, 1.203.595.486 byte. Đây là pilot tập trung vào stream nhiều câu, không phải mẫu ngẫu nhiên đại diện.
- Không tải toàn bộ archive test 23,2 GB, train split hoặc side-camera.

`START_REALIGNED`/`END_REALIGNED` là mốc câu tiếng Anh căn với video, không phải nhãn ngôn ngữ học hoàn hảo cho ranh giới ASL. Vì vậy metric cần được hiểu là phép thử thời gian cắt theo annotation How2Sign.

## Model và đầu vào

- Model: Moryossef 2026 sign/phrase segmenter; checkpoint huấn luyện trên DGS Corpus 3.0.0. Bản phát hành báo Phrase IoU 0,925 trên test DGS, đây là kết quả khác ngôn ngữ và khác protocol nên **không so trực tiếp** với số dưới đây. [Release chính thức](https://github.com/sign-language-processing/segmentation/releases).
- Checkpoint: `checkpoints/moryossef_dgs/model.safetensors`
- SHA-256: `80EAAB460F8704036C67044B4304821E3BDC3D4D6C516AD09BFE481FAA7A0074`
- Config: `pose_dims=[50,6]`, hidden 384, 4 tầng encoder, 4 lớp BIO, chunk 1.024 frame.
- Runtime: MediaPipe 0.10.21, PyTorch 2.14.1+cpu, CUDA không khả dụng trong `.venv-p4`.
- Trích toàn bộ frame video ở FPS gốc (24 hoặc 30). MediaPipe Holistic lấy pose xyz và hai tay; preprocessing đi kèm checkpoint đổi về `(T,50,3)`, sau đó inference thêm vận tốc fps-normalized thành `(T,50,6)`.
- Có ít nhất một tay được MediaPipe phát hiện trong 96,7–99,7% frame tùy video. Đây là **tỷ lệ frame có phát hiện**, không phải độ chính xác landmark.

Đầu vào đã khớp kiểu đặc trưng yêu cầu của model; **parity phân phối dữ liệu chưa xác minh** vì checkpoint học DGS còn test là ASL.

## Metric

- Frame metric: gộp mọi câu tham chiếu thành mask đang ký, so với mask đoạn dự đoán.
- Baseline frame: dự đoán toàn bộ video đều đang ký.
- Segment metric: ghép tham lam một-một giữa đoạn dự đoán và câu tham chiếu theo temporal IoU; báo F1 ở các ngưỡng 0,1 / 0,3 / 0,5. Ngưỡng lọc cố định `min_frames=3`, `merge_gap=0`; không chỉnh theo test.
- Đây là phép đo pilot được định nghĩa ở đây, không phải số Phrase IoU trên DGS mà paper/release công bố.

## Tổng hợp

| Chỉ số | Kết quả |
|---|---:|
| Video liên tục | 5 |
| Câu tham chiếu | 160 |
| Đoạn DGS dự đoán | 92 |
| Frame F1 micro / IoU | 0,910 / 0,834 |
| Frame F1 macro | 0,914 |
| Baseline toàn video, frame F1 macro | 0,945 |
| Segment F1 micro @ IoU 0,1 / 0,3 / 0,5 | 0,254 / 0,159 / 0,048 |
| Segment F1 macro @ IoU 0,1 / 0,3 / 0,5 | 0,249 / 0,157 / 0,047 |
| MediaPipe trích pose | 1.820,9 giây cho 963,1 giây video |
| DGS inference | 23,0 giây tổng trên CPU |

| Video test | GT | Dự đoán | Frame F1 | Baseline F1 | Segment F1 @ 0,3 | Frame có phát hiện tay |
|---|---:|---:|---:|---:|---:|---:|
| `G3g0-BeFN3c-5-rgb_front` | 34 | 14 | 0,942 | 0,944 | 0,125 | 0,969 |
| `fzOH00UZg84-5-rgb_front` | 32 | 22 | 0,897 | 0,929 | 0,370 | 0,996 |
| `fzOH00UZg84-8-rgb_front` | 32 | 18 | 0,873 | 0,943 | 0,240 | 0,997 |
| `G0Q6AlvH96I-2-rgb_front` | 31 | 11 | 0,937 | 0,952 | 0,048 | 0,967 |
| `g2NA_eBUcH8-3-rgb_front` | 31 | 27 | 0,922 | 0,958 | 0,000 | 0,987 |

Frame score cao chủ yếu vì video có tỷ lệ frame được gán vào câu cao; baseline đánh dấu nguyên video còn đạt tốt hơn. Segment F1 thấp và số đoạn thường ít hơn số câu cho thấy checkpoint thường bỏ/gộp ranh giới khi chuyển DGS sang ASL. Clip cuối dù số đoạn gần bằng số câu vẫn không khớp thời gian theo IoU 0,3.

## Giới hạn và quyết định

1. Đây là 5 video được chọn theo số câu, không phải mẫu ngẫu nhiên hay toàn bộ 184 stream của test.
2. DGS và ASL là hai ngôn ngữ ký hiệu khác nhau. Chỉ khớp feature schema không khẳng định checkpoint chuyển ngôn ngữ tốt.
3. Timestamp câu tham chiếu là mốc dịch tiếng Anh; chúng có thể không phản ánh chính xác cấu trúc/ngắt câu ASL.
4. Đây chỉ là DGS sentence segmentation. Chưa chạy Uni-Sign trên các đoạn dự đoán, chưa so với oracle boundaries và chưa đánh giá độ đúng nội dung.
5. MediaPipe trên CPU xử lý khoảng 13 FPS, chậm hơn FPS nguồn 24–30; đây không phải benchmark realtime.

**Quyết định:** chưa tích hợp DGS làm bộ tự động cắt câu ASL mặc định. Bước có ích tiếp theo là chạy Uni-Sign với ba điều kiện trên cùng 5 video: toàn video, mốc câu tham chiếu (oracle), và mốc DGS. Điều này tách lỗi dịch của Uni-Sign khỏi lỗi cắt của DGS. Nếu DGS không cải thiện so với oracle hoặc toàn video, cần đánh giá segmenter ASL-specific/huấn luyện adaptation trên validation; không chỉnh ngưỡng trên 5 video test.

## Artefact local

Trong `test_assets/continuous_how2sign/`:

- `raw/videos/`: năm video đã tải.
- `annotations/how2sign_realigned_test.csv`: TSV test đầy đủ.
- `selected_sentence_annotations.csv`: 160 hàng nhãn cho subset.
- `dgs_continuous_metrics.json`: metric và chi tiết per-video.
- `dgs_continuous_predictions.csv`: các khoảng thời gian DGS dự đoán.
- `pose_cache/`: pose MediaPipe cache, dùng để chạy lại inference không cần trích lại video.
- `download_selected_videos.py`, `evaluate_dgs_continuous.py`: script tải chọn lọc và đánh giá.
- `README.md`: phạm vi, nguồn, giấy phép, hướng dẫn chạy.

Điều khoản tuỳ chỉnh trên Dataverse ghi giấy phép CC BY-NC 4.0; trang chính thức nêu dataset dành cho nghiên cứu. Chỉ dùng phi thương mại và ghi nguồn/citation theo trang dữ liệu. Không đưa video/checkpoint vào Git.
