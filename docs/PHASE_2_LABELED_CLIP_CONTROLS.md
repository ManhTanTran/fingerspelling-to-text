# Phase 2 — đối chứng clip có transcript, pose và checkpoint OpenASL

Cập nhật 2026-11-12 · Nhánh `ui/capture-review-flow` · Không train và không sửa pipeline production.

## Mục tiêu

Thực hiện theo thứ tự đã đề xuất: kiểm tra clip cùng transcript cấp câu; kiểm tra pose và framing; đối chứng sampling, cửa sổ và decoder trên cùng clip; cuối cùng nạp checkpoint OpenASL chính chủ trên cùng pose cache. Mục đích là phân biệt lỗi video/pose với giới hạn checkpoint, không tuyên bố benchmark chính thức.

## Dữ liệu và giới hạn nhãn

Chạy bốn clip từ GloSL-How2Sign `videos/0003/`, metadata và video có cùng số frame/FPS:

| Clip | Frame | FPS | Thời lượng | Transcript tham khảo |
|---|---:|---:|---:|---|
| `g0iNy-yPisM_0` | 132 | 24 | 5,50 s | Eric White; sửa chữ trên MySpace |
| `g2nvBjp0loQ_0` | 141 | 24 | 5,88 s | Michael Quebec; giãn cơ trước khi chạy việt dã |
| `g3V0BsmDUgY_0` | 135 | 24 | 5,63 s | Sylvia Russell; chọn kiểu tóc |
| `G3HKHxevpFI_0` | 293 | 30 | 9,77 s | Karen Lange; facial scrub |

Quan sát giữa clip cho thấy mỗi video có một người ký; ước lượng bằng mắt có ba người khác nhau trong bốn clip (người ở clip 2 và 3 trông giống nhau). Đây là người ký có thể sử dụng cả hai tay, không phải mẫu người chỉ có một tay hoặc ký thích ứng vì khuyết tật. Một vài frame chỉ có một tay đang hoạt động nhưng không đủ để phân loại thành one-hand signer.

Text là bản dịch/caption cấp clip trong metadata GloSL, chưa được chuyên gia ASL độc lập xác nhận từng câu hoặc căn chỉnh dấu theo thời gian. Chưa xác minh split train/validation/test mà checkpoint từng thấy. Vì vậy các WER dưới đây chỉ là chẩn đoán trên bốn mẫu; paraphrase, annotation mismatch và data leakage chưa loại trừ.

## Phương pháp

- Trích RTM Wholebody lightweight một lần cho toàn bộ frame; cùng pose cache được dùng cho hai checkpoint. Model pose-only nhận 133 keypoints cho thân, mặt và hai tay; video nguồn 1280×720.
- RTX 5060, CUDA, BF16. Cả hai checkpoint nạp `strict=True`. OpenASL dùng cấu hình `--dataset OpenASL`, không bỏ hoặc ép key.
- How2Sign `how2sign_pose_only_slt.pth`: 1.186.925.007 byte, SHA-256 `1bfd5f3312f04e4736f0a52f4ef9535916e6de9676a2a0d00c708748683fb00d`.
- OpenASL `openasl_pose_only_slt.pth`: 1.186.924.838 byte, SHA-256 `f836ea66bc837bbe6ed717a4b9bece87875f03ef96d4bf1092ca3dd767982798`, khớp `X-Linked-ETag` Hugging Face; revision `eab251b7fe7e8521afc0e67be98add670ea40a0d`. Chỉ tải trọng số, không tải dataset.
- Cấu hình nhận dạng: beam 4, tối đa 100 token, lấy mẫu ngẫu nhiên seed 42, tối đa 256 frame. Ba clip đầu ngắn hơn 256 nên giữ toàn bộ; Karen 293 frame nên baseline chọn 256.
- WER: giải mã HTML entity, hạ chữ thường, bỏ punctuation, giữ contraction như `I'm` thành một token; `(S + D + I) / số từ reference`.

## Video và pose

- Tổng 701 frame; RTM phát hiện một người ở cả 701 frame, không mất người và không có nhiều người theo detector.
- Cả 21 khớp mỗi bàn tay có score ≥0,3 ở toàn bộ frame trong cả bốn clip. Xem overlay: [pose_overlay_sheet.jpg](../test_assets/p7/how2sign_control/pose_overlay_sheet.jpg); ảnh nguồn: [video_contact_sheet.jpg](../test_assets/p7/how2sign_control/video_contact_sheet.jpg).
- Score detector không phải ground truth. Không có PCK hoặc đánh giá từng khớp so với pose tham chiếu; kết quả này chỉ cho thấy detector phát keypoints liên tục, không chứng minh tọa độ chính xác.
- Thống kê: [pose_extraction.json](../test_assets/p7/how2sign_control/pose_extraction.json).

## Kết quả hai checkpoint trên cùng bốn video

| Clip | Uni-Sign How2Sign: output rút gọn | WER | Uni-Sign OpenASL: output rút gọn | WER |
|---|---|---:|---|---:|
| Eric, 132 frame | “Eric Wayne … translate your words in a biography” | 56,5% | “Rochester Institute of Technology … terms in a book” | 87,0% |
| Michael, 141 frame | “Michelle Russell … how to stretch” | 44,4% | “Melissa … NAD Youth Ambassador” | 94,4% |
| Sylvia, 135 frame | “Sylvia Russell … kick a soccer ball” | 41,7% | “Aylin Uriel … how it works” | 70,8% |
| Karen, 293 frame | “Lars Lanie … photographer …” | 76,0% | “Karen Aranda … Deputy Officer …” | 80,0% |
| **Micro WER (90 từ reference)** | **50 lỗi từ** | **55,6%** | **74 lỗi từ** | **82,2%** |

How2Sign giữ được cấu trúc tự giới thiệu và một phần cụm “how to stretch”, nhưng đổi tên hoặc chủ đề đáng kể: MySpace thành biography, kiểu tóc thành bóng đá, facial scrub thành nhiếp ảnh/tripod. OpenASL cũng sinh tên, tổ chức, chức danh không có trong câu tham chiếu. Output trôi chảy không chứng minh nội dung bám đúng cử chỉ.

## Sampling, cửa sổ và decoder trên Karen

Giữ nguyên video, pose, checkpoint và reference. Các biến thể toàn clip được chấm với reference nguyên câu; hai cửa sổ bị cắt nên chỉ xem output, không chấm WER như thể có nhãn cho đoạn con.

| Biến thể | Frame vào model | WER | Kết quả |
|---|---:|---:|---|
| Random 256, seed 42 | 256/293 | 76% | Sai tên; lặp vai trò photographer |
| Toàn bộ frame | 293/293 | 68% | Đổi tên thành Dan Larew; thêm photographer/tripod |
| Uniform 256 | 256/293 | 68% | Sai tên và chức danh |
| Random 256, seed 1 | 256/293 | 68% | Tên lại thay đổi |
| Uniform 64 | 64/293 | 80% | Output ngắn, bỏ nhiều nội dung |
| Random 64 | 64/293 | 76% | Output ngắn, sai chủ đề |
| Beam 1, toàn clip | 293/293 | 76% | Ngắn hơn, vẫn sai |
| Beam 4, no-repeat n-gram 3 | 293/293 | 84% | WER xấu hơn |
| Beam 4, repetition penalty 1,15 | 293/293 | 68% | WER bằng biến thể tốt nhất, nội dung vẫn sai |

Sampling và decoder làm output biến đổi nhưng không khôi phục câu đúng. Các cửa sổ đầu/cuối cũng sinh nội dung không tương ứng; không dùng reference toàn câu để chấm window.

## Chẩn đoán

1. **Không thấy bằng chứng thô về lỗi decode video hoặc mất hẳn người/tay trong các clip này.** Mọi frame đều được đọc và có người; overlay thấy hai tay. Ba clip ngắn dưới giới hạn 256 frame vẫn sai dù giữ toàn bộ frame, nên giới hạn 256 không giải thích được lỗi của chúng.
2. **Sampling có ảnh hưởng nhưng không phải cách sửa đủ.** Trên Karen, WER đổi khoảng 68–76%; 64 frame kém hơn. Kết quả tốt nhất vẫn sai tên và chủ đề.
3. **Bằng chứng hiện nghiêng về giới hạn dịch của checkpoint/biểu diễn pose hoặc đối sánh dữ liệu hơn lỗi video thô.** Trong mẫu này, checkpoint How2Sign cho micro WER thấp hơn OpenASL; không suy ra OpenASL kém trên benchmark gốc của nó.
4. **Chưa thể quy lỗi duy nhất cho model.** Không có ground-truth pose, chuyên gia xác nhận ASL, tập held-out đã biết split, hay đủ người ký. Annotation cũng chưa được thẩm định độc lập. WER trừng phạt paraphrase; tuy vậy các ví dụ đổi hẳn chủ đề vẫn là sai so với annotation.

## Kết luận và bước tiếp theo

Trên mẫu hiện có, đổi sampling/decoder không giải quyết lỗi; chưa thấy dấu hiệu thô về cắt video hoặc detector bỏ mất người. Nguyên nhân được hỗ trợ nhất là giới hạn dịch câu của checkpoint trên dữ liệu/ký hiệu này, kèm độ nhạy sampling. Chưa đủ bằng chứng để tách riêng lỗi model khỏi lỗi pose tinh vi hoặc annotation.

Trước khi chốt baseline: (1) nhờ người biết ASL xác nhận transcript và ranh giới; (2) tạo held-out set nhiều người ký, đánh dấu split và nhóm một tay/hai tay; (3) audit keypoint theo người kiểm tra hoặc pose ground truth; (4) so model trên cùng các câu đã xác nhận. Không fine-tune từ bốn ví dụ và không ghép output OpenFS vào SLT tùy ý.

## Tái lập

Script thử nghiệm: [unisign_control.py](../test_assets/p7/how2sign_control/unisign_control.py). Script chấm: [score_unisign_results.py](../test_assets/p7/how2sign_control/score_unisign_results.py). Kết quả đầy đủ: `how2sign_control_results.json`, `openasl_control_results.json`, `wer_results.json`, `openasl_control_results_wer_results.json`, `pose_cache.json.gz` trong `test_assets/p7/how2sign_control/`.

```powershell
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONPATH='D:\Work\fsboard-p4\test_assets\model_tests\unisign\ort-gpu'
& 'test_assets\model_tests\unisign\.venv\Scripts\python.exe' 'test_assets\p7\how2sign_control\unisign_control.py' --output-dir 'test_assets\p7\how2sign_control'
& 'test_assets\model_tests\unisign\.venv\Scripts\python.exe' 'test_assets\p7\how2sign_control\unisign_control.py' --dataset OpenASL --tag openasl --checkpoint 'test_assets\model_tests\unisign\weights\openasl_pose_only_slt.pth' --pose-cache 'test_assets\p7\how2sign_control\pose_cache.json.gz' --output-dir 'test_assets\p7\how2sign_control'
```
