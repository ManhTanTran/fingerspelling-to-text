# Phase 2 — thử Uni-Sign trên nguồn video ASL một tay

Ngày chạy: 2026-11-09. Trạng thái: **ĐANG LÀM**, đây là smoke test, chưa phải đánh giá chất lượng có nhãn hoàn chỉnh. Mỗi video được xử lý bằng model thật; không dùng mock, LLM hoặc thay đổi checkpoint.

## Phạm vi và kết quả

Bốn nguồn M dài 25–40 phút: chỉ lấy một đoạn 20 giây quanh lượt ký mục tiêu; E01 được chạy toàn bộ. Việc chấp nhận transcript toàn video không làm transcript đó trở thành nhãn tương ứng cho một đoạn con. Chưa có nhãn đã kiểm chứng theo đúng các đoạn này để tính WER hay tỉ lệ đúng.

| Mẫu và nguồn | Đoạn đã chạy | Frames / đưa vào model | Pose (giây) | Sinh chữ (giây) |
|---|---|---:|---:|---:|
| [M01](https://www.youtube.com/watch?v=xrST44KgAzs) | 07:34–07:54 | 600 / tối đa 256 | 14.92 | 2.06 |
| [M02](https://www.youtube.com/watch?v=RsYBxwVbZXk) | 16:43–17:03 | 600 / tối đa 256 | 15.29 | 2.28 |
| [M03](https://www.youtube.com/watch?v=hq54I4C4KaM) | 19:45–20:05 | 600 / tối đa 256 | 15.08 | 1.63 |
| [M04](https://www.youtube.com/watch?v=HO0gli87YnM) | 27:12–27:32 | 600 / tối đa 256 | 14.58 | 2.16 |
| [E01](https://www.youtube.com/watch?v=qvBSr--hcmc) | toàn bộ 39,52 giây | 949 / tối đa 256 | 23.49 | 2.25 |

Các đoạn M là thời gian trích dự kiến; file xuất có 600 frame ở 29,97 fps. Pose là thời gian xử lý frame của script, gồm cả khởi tạo backend pose; sinh chữ đo forward và giải mã; thời gian nạp model riêng khoảng 6,7–13,1 giây mỗi process. Một lượt mỗi mẫu, không phải benchmark p50/p95 hay độ trễ live.

### Output thô

- **M01:** `You're going to have a loud speaker, you're going to have a loud speaker, you're going to have a loud speaker, you're going to have a loud`
- **M02:** `You're going to hear the sound, you're going to hear the sound, you're going to hear the sound, you're going to hear the sound, you're going to hear the sound, you'`
- **M03:** `So we're going to go ahead and get the ball going, we're going to go ahead and get the ball going.`
- **M04:** `She's going to come back and she's going to come back and she's going to come back and she's going to punch her hands in the chest and then she's going to punch her hands in the chest and then she's going to punch her`
- **E01:** `I'm going to tell you, if you're going to throw a twenty-eight hundred, eight hundred, eight hundred, eight hundred, one, two, three, four, one, two, three, one, two, three, one, two, three, four.`

### Kiểm tra thêm đoạn ngắn

Năm giây đầu M01: 150 frame, dưới giới hạn 256; pose 4.70 giây, sinh chữ 1.19 giây. Output: `She's going to drop her elbow down, and she's going to drop her elbow down.`. Trong các khung hình mẫu của đoạn này, phụ đề nguồn nói người kể từng rất nhỏ khi còn là em bé; output về cánh tay không thể hiện ý đó. Phụ đề quan sát một phần không phải nhãn đã được người biết ASL xác nhận. Kết quả cho thấy vấn đề vẫn xuất hiện khi không vượt 256 frame, nhưng không tách riêng được nguyên nhân preprocessing, domain hay model.

## Giới hạn quan trọng

- M01/M02: các khung hình kiểm tra lấy mẫu cho thấy một người ký cận cảnh chủ yếu dùng một tay; không xác minh mọi frame hay bản dịch đầy đủ. M03/M04: có bốn người trong cùng ảnh; bộ dò chỉ tìm được một người ở mỗi frame và script không lưu danh tính người được chọn. Vì vậy không biết pose có thuộc người ký mục tiêu hay không; không kết luận độ chính xác của họ từ hai kết quả này.
- E01: mẫu ảnh cho thấy một người dùng một tay. Mô tả nguồn nhắc biểu đạt 258, nhưng chưa có transcript đầy đủ; không dùng mô tả đó làm nhãn chuẩn hay suy ra WER.
- Cả 5 video đều vượt max_length=256: script lấy mẫu ngẫu nhiên theo thứ tự thời gian, seed 42, giữ tối đa 256 frame từ toàn bộ clip. Mất nhiều ngữ cảnh chuyển động và có thể ảnh hưởng kết quả. Kết quả không đại diện pipeline live hay đánh giá toàn bộ hội thoại.
- Phụ đề burn-in, chất lượng 360p, thời điểm cắt, chuyển cảnh và lệch miền dữ liệu đều có thể ảnh hưởng; chưa có thí nghiệm đối chứng để quy lỗi cho một yếu tố. Kiểm tra pose trên 100% frame không chứng minh từng keypoint hay bàn tay đúng.
- Bốn mẫu M cùng một người ký, không phải bốn người ký độc lập; tập này không đủ đại diện. Cần xác minh nhãn với người biết ASL, điều kiện sử dụng nguồn, phân chia theo người ký; không phát biểu chất lượng tổng quát.
- SHuBERT chưa chạy trong phase này; chưa có so sánh model và chưa thể chốt Uni-Sign làm model đạt yêu cầu.

## Cấu hình và cách chạy lại

Uni-Sign `how2sign_pose_only_slt.pth`, strict-load thành công; SHA-256 `1bfd5f3312f04e4736f0a52f4ef9535916e6de9676a2a0d00c708748683fb00d`. Pose RTM Wholebody lightweight 133 keypoints, ONNX CUDA; PyTorch CUDA BF16, NVIDIA GeForce RTX 5060. Chi tiết môi trường và giấy phép checkpoint: `docs/UNISIGN_HOW2SIGN_PILOT.md`. Không train hay tải toàn bộ dataset.

```powershell
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONPATH='D:\Work\fsboard-p4\test_assets\model_tests\unisign\ort-gpu'
test_assets/model_tests/unisign/.venv/Scripts/python.exe scripts/try_unisign.py test_assets/p7/one_hand_smoke/M01.mp4 --pose-device cuda --output test_assets/p7/one_hand_smoke/M01_result.json
```

Video trích và JSON kết quả được lưu local trong `test_assets/p7/one_hand_smoke/`. Xem file nguồn trên YouTube qua liên kết trong bảng. Không gửi video hay output cho LLM.

## Việc tiếp theo

1. Cắt và kiểm tra các lượt ký ngắn có ranh giới nội dung rõ, ưu tiên cận cảnh; đối chiếu phụ đề với đoạn đã cắt và nhờ người biết ASL xác nhận.
2. Đo có đối chứng: input nguyên khung và crop đúng người đối với M03/M04; so sánh cửa sổ ngắn giữ đủ frame với cách lấy 256 frame. Giữ nguyên checkpoint, ghi output và thời gian.
3. Khảo sát checkpoint/pipeline SHuBERT tương thích; chỉ so sánh khi chạy trên cùng tập được gắn nhãn. Bổ sung người ký, xác nhận quyền và phân chia test theo người trước khi tính metric.
