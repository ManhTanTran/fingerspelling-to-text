# So sánh video OpenFS và Live Lab

Ngày 2026-11-07. Đây là thí nghiệm một clip, không phải benchmark. Nguồn là clip FSBoard `08db_766_20220929_223057_409733_414889.mp4`, nhãn `jose mullen`. Không dùng LLM. OpenFS FSBoard 42D, GPU NVIDIA GeForce RTX 5060; MediaPipe Holistic chạy CPU. Không thay checkpoint hoặc preprocessing của model. Kết quả gốc của backend lưu local tại `test_assets/live_demo_tools/resolution_results.json`, clip và script trong cùng thư mục; các file video không được Git theo dõi.

| Đầu vào | Khung hình, FPS | Output | Tổng backend |
| --- | --- | --- | --- |
| MP4 gốc, metadata xoay 270° | 211, 29,86 | `jose l mullen` | 48,12 s |
| MP4 đã xoay, cạnh dài 720 | 211, 29,83 | `jose l mullen` | 17,54 s |
| MP4 đã xoay, cạnh dài 1080 | 211, 29,83 | `jose l mullen` | 20,75 s |
| WebM hoàn chỉnh, đã xoay, cạnh dài 720 | 211, 29,83 | `jose mullen` | 18,87 s |
| Live Lab, WebM MediaRecorder, canvas 720, snapshot 0–7,1 s | 106 features 42D, phát hiện tay 50% | `jose lulen` | 18,06 s thời gian trình duyệt |

Lần replay Live Lab 0–2 s trả `j`, 13×42, 22% frame có tay, 5,27 s. Không có nhãn riêng cho snapshot. Vì kết quả chưa ổn định, phần cuối không được tự chốt. Snapshot được ghi lại từ phát lại trình duyệt theo thời gian thực, có thể có số frame hoặc nhịp lấy mẫu khác MP4 gốc; không coi đó là phép so sánh cùng frame tuyệt đối.

Với hai file đã chuyển đổi 720 cùng 211 frame, Holistic tìm thấy tay phải trên 169 frame MP4, 177 frame WebM; 169 frame trùng. Khoảng cách trung bình giữa các điểm XY tương ứng là 3,68 pixel (trung vị 1,87 pixel) trên khung 406×720. Không tìm thấy tay trái. Đây là chênh lệch tọa độ thô, không chứng minh feature parity với dữ liệu huấn luyện. File tính toán local: `test_assets/live_demo_tools/landmark_compare.json`.

## Metadata và hướng hình

Snapshot MediaRecorder ban đầu được OpenCV đọc metadata là 1 frame, 1000 FPS, nhưng thực tế giải mã được 57 frame và timestamp cuối khoảng 1884 ms. Backend OpenFS giờ đếm frame WebM và suy ra FPS/thời lượng từ timestamp frame, từ chối timestamp không hợp lệ hoặc video vượt giới hạn. MP4 giữ cách đọc metadata hiện hành.

Frame từ MP4 gốc và WebM `captureStream()` đều có ảnh nằm ngang trong kiểm tra OpenCV; MP4 gốc có metadata xoay để preprocessing OpenFS sửa lại, snapshot WebM mất metadata này. Live Lab giờ vẽ frame qua canvas trước khi ghi: xác nhận trực quan snapshot mặc định thẳng đứng, kích thước 406×720. Người dùng có thể chọn xoay thủ công và giới hạn cạnh dài 720, 1080 hoặc giữ gốc. Kết quả trên không khẳng định thiết lập này phù hợp mọi video hay mọi trình duyệt.

## Giới hạn và kiểm thử

- Giảm kích thước tăng tốc trên clip này, nhưng 17–19 s cho khoảng 7 s video vẫn chậm hơn thời gian thực. Thời gian đo có thể thay đổi theo tải máy.
- `FEATURE_PARITY_NOT_VERIFIED` vẫn giữ nguyên. Accuracy, ranh giới và lựa chọn độ phân giải cần đánh giá thêm trên clip có nhãn từ nhiều người ký.
- 61 Python tests passed; frontend 6 tests passed; frontend build thành công. Replay OpenFS trong Edge headless đã gọi API thật. Chưa kiểm chứng webcam hay extension YouTube với pipeline canvas mới.
- Backend demo dùng môi trường `test_assets/model_tests/openfs/.venv`, `PYTHONPATH=D:\Work\fsboard-p4\src` và port 8017; UI ở port 5187. Script local `test_assets/live_demo_tools/compare.py` tạo các phiên bản MP4/WebM và gọi `/predict`; `compare_landmarks.py` so sánh landmarks thô, `smoke.cjs` chạy giao diện. Các script/data trong `test_assets` là bằng chứng local, không phải dữ liệu huấn luyện.
