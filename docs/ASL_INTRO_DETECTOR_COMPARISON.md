# So sánh detector trên ba video ASL giới thiệu

Ngày 2026-11-07. Ba clip [GloSL How2Sign](https://huggingface.co/datasets/pedroodb/glosl-how2sign), split test, license CC BY-NC 4.0: `g0iNy-yPisM_0` (Eric, 132 frame/24 FPS), `g2nvBjp0loQ_0` (Michael, 141/24 FPS), `g3V0BsmDUgY_0` (Sylvia, 135/24 FPS). Text tiếng Anh từ annotation gợi ý nội dung giới thiệu; chưa xác minh căn chỉnh từng dấu. Không tính CER/WER do bản dịch cả câu không phải nhãn fingerspelling. Clip không được chứng minh chỉ có một tay hoạt động.

Cả bốn phương án dùng checkpoint OpenFS FSBoard 42D, RTX 5060; detector CPU, inference offline từng video đầy đủ. Holistic dùng hai luồng tay khi phát hiện được; Hands toàn ảnh và ROI dùng MediaPipe Hands static-image complexity 1 và chọn bbox lớn nhất mỗi frame, có thể đổi tay giữa frame. ROI 1,5×/2,5× dùng bbox frame trước, nếu mất tay/đụng mép tìm lại toàn ảnh. Đưa landmarks về tọa độ gốc rồi qua `MediaPipeDataset`. Không áp dụng LLM vào bảng raw.

| Clip | Hands toàn ảnh | Holistic toàn ảnh | ROI 1,5× | ROI 2,5× |
| --- | --- | --- | --- | --- |
| Eric | `truoc 611` | `eric allent with as like my head` | `truoc ruoy dloh gnitsum rew` | `rac wen ruo ees dna emoc` |
| Michael | `8274 chess` | `my fingers are very coldrawl` | `18 shill quares` | `811 quarters court` |
| Sylvia | `bboh ylvul 51` | `bahsilavarsellyp` | `bmal elttil a dah yram` | `buckle up for safety` |

| Clip | Hands toàn ảnh | Holistic toàn ảnh | ROI 1,5× | ROI 2,5× |
| --- | ---: | ---: | ---: | ---: |
| Eric · 5,50 s | 13,64 s | 27,79 s | 13,58 s | 11,98 s |
| Michael · 5,88 s | 13,06 s | 27,55 s | 12,61 s | 11,59 s |
| Sylvia · 5,63 s | 11,42 s | 26,14 s | 11,07 s | 9,99 s |

Thời gian gồm khởi tạo detector, xử lý video và giải mã, không gồm LLM/capture, đo một lần, Hands được chạy ở lượt trước nên tải máy/cold-start có thể khác; không phải p95 hay FPS live. `hands_full` kết quả từ `three_intro_results.json`; các phương án còn lại được chạy ở lượt này trong `method_comparison.json`. Cùng model và clip nhưng thời điểm chạy khác, do đó so sánh tốc độ có giới hạn. Detection rate cao không xác minh tay đúng hoặc nội dung đúng.

LLM hiện tại `openai/gpt-oss-20b`, chỉ nhận raw model, không nhận video hay annotation. Tất cả kết quả được giữ nguyên trừ ROI 1,5× trên Michael: `18 shill quares` → `18 shill quarts` (`corrected`). Các trường hợp `unavailable` cũng giữ raw, không được coi là LLM sửa thành công. `unavailable`: Eric với Holistic và cả hai ROI; Michael với Holistic; Sylvia với ROI 1,5×. Những trường hợp còn lại `unchanged`. LLM không khôi phục câu tiếng Anh tham khảo trong các lượt này.

Holistic trên clip Eric trả chuỗi mở đầu `eric` giống tên trong annotation, nhưng không có nhãn fingerspelling theo thời gian để kết luận đó là ký tự được đánh vần hay một nhận dạng đúng. Những chuỗi có vẻ giống câu tiếng Anh vẫn không chứng minh đã dịch đúng video. Sự khác nhau giữa bốn output cho thấy cần kiểm tra lựa chọn tay và preprocessing; không thể xác định detector nào chính xác nhất hoặc thay đổi kết luận model từ ba clip không có nhãn fingerspelling.

`FEATURE_PARITY_NOT_VERIFIED`; phương pháp Hands toàn ảnh vẫn là lựa chọn phát triển cho live, chưa được tích hợp trong backend/extension. Mẫu How2Sign là video ASL tự nhiên, không phải bộ đánh giá đánh vần một tay; không đại diện cho use case FSBoard.

Tái lập (video đã tải vào `test_assets/p6/self_intro`, `.env` cần cấu hình OpenRouter; chỉ gửi raw text):

```powershell
$env:PYTHONIOENCODING='utf-8'
test_assets/model_tests/openfs/.venv/Scripts/python.exe scripts/compare_asl_intro_methods.py --output test_assets/p6/self_intro/method_comparison.json
```

JSON local lưu raw output, trạng thái LLM và thời gian. Script tính toán theo từng clip; file video và JSON không commit. So sánh Hands full gốc ở `scripts/benchmark_asl_introductions.py`.
