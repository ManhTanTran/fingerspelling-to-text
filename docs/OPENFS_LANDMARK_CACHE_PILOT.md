# Pilot cache landmarks cho OpenFS

Ngày 2026-11-07. Thử nghiệm local trên một clip FSBoard có nhãn `jose mullen`, file `test_assets/live_demo_tools/jose_720.webm` (406×720, 211 frame, 29,83 FPS). OpenFS FSBoard 42D chạy CUDA trên RTX 5060; MediaPipe Holistic xử lý CPU. Chưa bật LLM. Video đã được xoay đúng hướng từ trước.

Script [`benchmark_openfs_cached_landmarks.py`](../scripts/benchmark_openfs_cached_landmarks.py) chạy hai lượt tuần tự trên cùng video và checkpoint:

- **Cache:** giữ một instance Holistic và landmarks của frame đã xử lý; ở các mốc 60, 119, 179, 211 frame, chuẩn hóa lại toàn bộ landmark hiện có bằng `MediaPipeDataset` chính thức và chạy model.
- **Xử lý lại:** tại mỗi mốc tạo lại Holistic, đọc từ frame đầu, trích landmark lại cho toàn bộ prefix rồi chạy cùng model và preprocessing.

| Mốc frame | Cache | Xử lý lại | Prediction |
| --- | ---: | ---: | --- |
| 60 | 8,30 s | 6,17 s | `cll j` |
| 119 | 14,03 s | 17,41 s | `lijose ll` |
| 179 | 19,85 s | 34,10 s | `jose l mullen` |
| 211 | 23,06 s | 53,84 s | `jose mullen` |

Thời gian trong bảng là thời gian cộng dồn từ đầu từng lượt, không phải độ trễ của một request hay tốc độ phát video. Lượt cache bao gồm khoảng 2,23 s cho lần giải mã đầu tiên, còn lượt xử lý lại chạy sau khi model/GPU đã được khởi động; thứ tự chạy và tải máy ảnh hưởng đến phép đo.

Cache xử lý **211 lượt frame**, so với **569 lượt** khi xử lý lại; tổng thời gian đo lần lượt **23,14 s và 53,87 s**, giảm khoảng **57%** trên lượt thử này. Cả bốn prediction và số landmarks ở từng mốc trùng nhau. Kết quả cuối cũng trùng với lần `/predict` trên cùng file WebM. Các prefix đầu vẫn sai và thay đổi; output cuối khớp nhãn cho một clip không chứng minh độ chính xác chung.

Prototype chạy nhanh hơn khi phải dự đoán nhiều lần, nhưng 23,14 s xử lý video 7,07 s vẫn **chưa theo kịp live**. Đây là replay offline đọc file nhanh nhất có thể, chưa gồm capture, truyền frame, hàng đợi, mạng hoặc LLM. Chưa triển khai cache vào backend/UI hay extension và chưa kiểm thử người dùng thật. `FEATURE_PARITY_NOT_VERIFIED` vẫn giữ nguyên.

Chạy lại từ thư mục repo trên máy này:

```powershell
$env:PYTHONIOENCODING='utf-8'
test_assets/model_tests/openfs/.venv/Scripts/python.exe scripts/benchmark_openfs_cached_landmarks.py test_assets/live_demo_tools/jose_720.webm --output test_assets/live_demo_tools/cache_benchmark.json
```

JSON local có thời gian, số frame, số landmarks và output từng mốc; video và checkpoint không được commit. Cần thử thêm nhiều clip có nhãn, đo backpressure và bộ nhớ với stream thật, so sánh hạ FPS/detector nhẹ hơn cùng CER/WER, trước khi tích hợp vào live.
