# Thử nghiệm batch giải mã Uni-Sign

Ngày: 2026-11-28
Trạng thái: **có tăng tốc ở bước sinh bản dịch; chưa bật làm mặc định vì văn bản thay đổi và chưa đo được độ chính xác trên tập phù hợp.**

## Mục tiêu

So sánh Uni-Sign giải mã lần lượt từng đoạn với cách gom nhiều đoạn vào một lần `generate`. Giữ nguyên video, ranh giới DGS, pose RTMPose, checkpoint, cách lấy mẫu tối đa 256 frame, `num_beams=4` và `max_new_tokens=100`. Chỉ đổi kích thước batch.

## Dữ liệu và môi trường

- Video How2Sign `G0Q6AlvH96I-2-rgb_front`, bản cắt 30 giây đã dùng trong smoke trước đó: 900 frame, 1280×720, 30 FPS.
- DGS tạo 6 đoạn lần lượt dài 263, 150, 126, 155, 186 và 20 frame.
- Uni-Sign chạy trên CUDA với `torch.bfloat16`; RTMPose dùng ONNX Runtime với `CUDAExecutionProvider` và CPU dự phòng.
- Mỗi kích thước batch có một lượt làm nóng và hai lượt đo. Pose được trích một lần mỗi tiến trình và dùng lại trong mọi phép đo.
- Đây là đo riêng bước chuẩn bị input + Uni-Sign `generate`; không bao gồm DGS, trích RTMPose, upload hay tải model.

## Tốc độ

| Số đoạn mỗi batch | Lượt đo 1 | Lượt đo 2 | Tăng tốc so với tuần tự | Bộ nhớ GPU đỉnh |
|---:|---:|---:|---:|---:|
| 1 (tuần tự) | 4,25 giây | 8,84 giây | 1,00× | 1,24 GiB |
| 2 | 2,88 giây | 6,01 giây | 1,47× | 1,34 GiB |
| 4 | 2,09 giây | 4,35 giây | 2,03× | 1,53 GiB |
| 6 | 1,27 giây | 2,36 giây | 3,35–3,75× | 1,74 GiB |

> Thời gian tuyệt đối thay đổi đáng kể giữa hai tiến trình do tải hệ thống/GPU nền; tỷ lệ tăng tốc gần như giữ nguyên. Đây chưa phải phép đo end-to-end.

## Đầu ra và độ chính xác

- Batch 1 lặp lại cho cùng đầu ra ở cả hai lượt.
- Batch 2, 4 và 6 cũng ổn định giữa hai lượt, nhưng **không khớp nguyên văn** với batch 1 ở đoạn 2 và đoạn 5. Các cỡ batch 2/4/6 cho cùng đầu ra ở hai đoạn này trong thử nghiệm.
- Khác biệt đầu ra chứng tỏ batch có thể làm đổi dự đoán của mô hình dù checkpoint và frame không đổi. Chưa thể kết luận thay đổi đó tốt hơn hay kém hơn: clip bị cắt giữa một câu và ranh giới DGS không căn chỉnh hoàn toàn với annotation, nên WER/BLEU trên clip này sẽ không phải phép so sánh hợp lệ.
- Thời gian tiết kiệm chỉ nằm ở bước Uni-Sign giải mã. Hai bước trích pose vẫn tốn phần lớn thời gian pipeline; mức tăng end-to-end sẽ thấp hơn các tỷ lệ trong bảng.

## Quyết định

- Giữ batch 1 làm mặc định của hệ thống; không đổi beam search, số frame hay preprocessing.
- Giữ tham số batch để chạy thử lại; chỉ cân nhắc bật batch sau khi so WER/BLEU trên video đầy đủ có annotation phù hợp và kiểm tra chất lượng trên tập giữ riêng.
- Không coi tăng tốc của bước `generate` là bằng chứng bản dịch tốt hơn.

## Tái lập

Đoạn thử và lệnh chạy nằm trong [benchmark_unisign_batching.py](../scripts/benchmark_unisign_batching.py). Kết quả chi tiết của hai lượt local nằm trong `%TEMP%\fsboard-unisign-batch-benchmark.json` và `%TEMP%\fsboard-unisign-batch-benchmark-repeatcheck.json`; đây là file tạm, không được đưa vào repo.
