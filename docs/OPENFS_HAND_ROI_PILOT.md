# Pilot cắt vùng tay cho OpenFS

Ngày 2026-11-07. Mục tiêu: đo riêng tác dụng của cắt ảnh so với đổi detector. Bốn clip FSBoard có nhãn từ bốn người ký, chuyển đúng hướng về cạnh dài 720 px; OpenFS FSBoard checkpoint 42D, CUDA RTX 5060; MediaPipe chạy CPU. Không dùng LLM. Các file này là pilot, không phải tập held-out đủ lớn và không đại diện tất cả video YouTube hoặc người ký.

## Phương pháp

Mỗi video được giải mã, trích landmarks từng frame một lần, sau đó dùng `MediaPipeDataset` và checkpoint OpenFS như nhau. Bốn cấu hình:

- **Holistic:** preprocessing toàn ảnh hiện tại, model complexity 2, nhận tối đa hai tay.
- **Hands toàn ảnh:** MediaPipe Hands complexity 1, static-image detection từng frame; nếu có nhiều tay, chọn tay có bbox lớn nhất.
- **ROI 1,5× / 2,5×:** cùng MediaPipe Hands ở chế độ static-image cho từng frame, nhưng lấy bbox của frame trước, mở rộng cạnh vuông theo hệ số tương ứng. Khi mất tay hoặc có landmark sát mép ROI, chạy thêm lần tìm lại trên toàn khung. Khi mất dấu, frame sau tìm toàn khung. Đây là **theo dõi bbox đơn giản**, không phải MediaPipe tracking mode hay GPU video streaming.

Hands giả định ảnh gương, thử đảo nhãn trái/phải cho ảnh nguồn. Tọa độ XY từ ROI được ánh xạ về khung gốc trước `MediaPipeDataset`. Cách chọn tay lớn nhất và nhãn trái/phải có thể sai, nhất là khi hai tay xuất hiện; chưa áp dụng cho production. Hands và Holistic là hai bộ trích xuất khác nhau, vì vậy phép so sánh Holistic với ROI bao gồm cả thay detector; Hands toàn ảnh cho phép xem riêng ảnh hưởng của ROI. `FEATURE_PARITY_NOT_VERIFIED` vẫn giữ nguyên.

Thời gian bên dưới là thời gian xử lý file offline từ lúc tạo detector đến sau model, gồm đọc video, detection lại và decode; không gồm capture, encode, mạng, xử lý hàng đợi hoặc LLM. Các cấu hình chạy tuần tự, mỗi cấu hình một lượt; Holistic đầu tiên của mỗi tiến trình còn gồm khởi động GPU khoảng 1,2–1,8 giây. Không phải phép đo p95 hay kiểm thử theo thời gian thực.

## Kết quả

| Nhãn (thời lượng) | Holistic toàn ảnh | Hands toàn ảnh | ROI 1,5× | ROI 2,5× |
| --- | --- | --- | --- | --- |
| `jose mullen` (7,07 s) | `jose mullen` · 22,01 s · 177/211 frame | `jose mullen` · 7,31 s · 179/211 | `jose mullen` · 10,37 s · 179/211 | `jose mullen` · 10,46 s · 179/211 |
| `modesto ca` (5,06 s) | `modestoca` · 14,73 s · 111/151 | `modestoca` · 4,00 s · 103/151 | `modestoca` · 4,66 s · 105/151 | `modestoca` · 4,18 s · 107/151 |
| `724-911-0724` (5,05 s) | `724-911-0724` · 15,77 s · 108/151 | `724-911-0724` · 3,81 s · 76/151 | `724-911-0724` · 5,09 s · 76/151 | `724-913-0724` · 5,09 s · 77/151 |
| `6558 tates creek centre` (6,05 s) | `6558 tates creek centre` · 17,71 s · 181/181 | `6558 tates creek centre` · 5,50 s · 181/181 | `6558 tates creek centre` · 6,17 s · 181/181 | `6558 tates creek centre` · 5,72 s · 181/181 |

Phân số frame là số frame có ít nhất một bộ landmarks, không phải số frame được gán đúng tay hoặc đúng vị trí. CER tính theo ký tự, chữ thường, giữ dấu cách và dấu câu: cả bốn cấu hình cùng sai một dấu cách ở `modesto ca` (10% trên clip); ROI 2,5× còn thay một chữ số trên clip số điện thoại (8,33% trên clip). Do chỉ bốn clip, không suy ra WER/CER chung cho thực tế.

Ở `jose mullen`, ROI 1,5× / 2,5× đều gọi detector toàn ảnh **186 lần**, một phần vì landmark chạm mép ROI; vì vậy phải chạy thêm lượt ROI ở nhiều frame. `modesto ca` có 6 frame Hands ROI 1,5× bị gán tay trái trong khi Holistic gán các frame được phát hiện vào tay phải. Trên clip số điện thoại, ROI chỉ tìm được 76–77/151 frame so với Holistic 108/151; điều đó không chứng minh chính frame bị thiếu gây ra chữ số sai.

Với frame tay phải cùng được phát hiện ở cả Holistic và ROI, khoảng cách trung bình giữa landmarks XY trên khung 720 là 5,69/5,36 px (`jose`, ROI 1,5×/2,5×), 3,77/3,07 px (`modesto`), 20,46/14,89 px (số điện thoại), và 2,69/2,25 px (địa chỉ). Không có nhãn vị trí chuẩn để kết luận detector nào chính xác hơn. File JSON local chứa frame và landmarks: `test_assets/live_demo_tools/roi_comparison.json`, `roi_comparison_more.json`, `hands_full_comparison.json`.

## Nhận định và bước tiếp theo

Trong thử nghiệm cụ thể này, **Hands toàn ảnh nhanh hơn cả hai ROI ở cả bốn clip**, dù ROI nhanh hơn Holistic. Việc resize ảnh đầu vào không chắc làm mạng detector nhanh hơn, trong khi dò lại có thể phải chạy hai lần ở cùng frame. Vì ROI 2,5× làm sai một chữ số và các cấu hình đều có lúc phát hiện/gán tay khác Holistic, chưa thay pipeline mặc định.

Sau pilot, người dùng chọn **Hands toàn ảnh** làm hướng ưu tiên cho prototype live. Đây là quyết định hướng phát triển; kết quả pilot chưa chứng minh chất lượng trên video khác và backend hiện vẫn chưa được chuyển sang detector này.

Cần đo lại với Hands tracking mode, bbox ổn định theo thời gian, phát hiện nhiều tay, video ký nhanh/ra mép và nhiều người ký; đánh giá CER/WER, frame có tay đúng, FPS/độ trễ p50/p95 và fallback, dùng cùng máy và warm-up. Chỉ cân nhắc tích hợp vào luồng live sau khi kiểm tra phân phối đầu vào model và chạy real E2E. Bản thử nghiệm không thay checkpoint, không thay frontend/backend inference mặc định.

## Chạy lại

Script [benchmark_openfs_hand_roi.py](../scripts/benchmark_openfs_hand_roi.py) dùng môi trường OpenFS đã có, video mẫu đã xoay và resize, checkpoint local. Ví dụ:

```powershell
$env:PYTHONIOENCODING='utf-8'
test_assets/model_tests/openfs/.venv/Scripts/python.exe scripts/benchmark_openfs_hand_roi.py --video test_assets/live_demo_tools/jose_720.webm 'jose mullen' --modes holistic hands_full roi_1_5 roi_2_5 --output test_assets/live_demo_tools/roi_replay.json
```

Input video, kết quả JSON và checkpoint được giữ local theo `.gitignore`. Script benchmark cache cũ cung cấp hàm chạy preprocessing và inference OpenFS; không tải dataset.
