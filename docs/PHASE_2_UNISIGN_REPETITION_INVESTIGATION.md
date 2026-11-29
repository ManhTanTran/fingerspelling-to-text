# Phase 2 — điều tra Uni-Sign sinh câu lặp

Ngày: 2026-11-09. Kết luận hiện tại: có ít nhất một lỗi pose đầu vào đã quan sát trên video chia ô, và phương pháp giải mã có thể thay đổi mức lặp; chưa đủ bằng chứng định lượng để quy toàn bộ lỗi cho preprocessing hay checkpoint. Không thay đổi checkpoint hay cấu hình sản phẩm, không train và không dùng LLM.

## So sánh cùng một pose: bước sinh chữ

Thử trên 5 giây đầu M01 (150 frame, dưới giới hạn 256). Mọi biến thể dùng cùng tensor pose và encoder embedding; chỉ đổi tham số `mt5_model.generate`. Nạp checkpoint strict, RTM CUDA, Uni-Sign BF16. Kết quả:

| Cách sinh | Output | Token đầu ra / EOS |
|---|---|---|
| Beam 4, tối đa 100 token (cấu hình gốc) | She's going to drop her elbow down, and she's going to drop her elbow down. | 27 / có |
| Greedy, tối đa 100 | And then she's going to pull her back and pull her back. | 18 / có |
| Beam 4, cấm lặp chuỗi 3 token | She's going to drop her elbow down and reach back. | 18 / có |
| Beam 4, repetition penalty 1.2 | She's going to drop her elbow down, and then she's going to drop her elbow down. | 28 / có |

Mẫu phụ đề quan sát được nói về người kể từng rất nhỏ khi còn là em bé; các output trên không phản ánh ý đó. Đây là đối chiếu định tính với phụ đề một phần, không phải nhãn được chuyên gia xác minh hay WER. Cấm lặp ba token làm mất cụm lặp trên mẫu này nhưng không sửa nghĩa; penalty 1.2 vẫn lặp; greedy cũng lặp một phần. Với baseline, EOS xuất hiện trước 100 token nên riêng mẫu này không lặp do chạm trần token. Cấm n-gram cũng có thể loại bỏ nội dung lặp hợp lệ, chưa dùng mặc định.

Đối chứng 132 frame/5,5 giây How2Sign có sẵn: beam 4 và no-repeat-3 cùng sinh `Hi, I'm Eric Wayne, today we're going to talk about how to translate your words in a biography.`; greedy đổi tên thành Rachel Gibson. Theo báo cáo pilot, nội dung này đã sai so với annotation. Hai mẫu không đủ kết luận phương pháp decode tốt hơn chung; output có thể trôi tên và ý.

Demo chính chủ dùng max_new_tokens=100, num_beams=4 như script nội bộ ([mã demo](https://github.com/ZechengLi19/Uni-Sign/blob/main/demo/online_inference.py)); không tìm thấy sai khác ở hai tham số đó. Vòng lặp khi giải mã là hiện tượng được nghiên cứu trong sinh văn bản ([NeurIPS 2022](https://proceedings.neurips.cc/paper_files/paper/2022/hash/148c0aeea1c5da82f4fa86a09d4190da-Abstract-Conference.html)), nhưng điều này không chứng minh beam search là nguyên nhân duy nhất của trường hợp này.

## Kiểm tra pose ở M03: vấn đề đã thấy trên hình

M03 gốc là bố cục 2×2, người ký mục tiêu ở ô dưới bên phải. Vẽ các landmark có score > 0,3 trên 7 frame tại giây 1, 4, 7, 10, 13, 16, 19 của đoạn 20 giây, dùng RTM CUDA như inference. Ở 6/7 frame, điểm mặt dày đặc tập trung vào người ô trên bên trái; frame tại giây 16 tập trung vào người mục tiêu. Một số điểm còn trải sang người ở ô khác. Đây là kiểm tra 7 frame, không phải nhãn theo dõi đầy đủ, nhưng xác nhận đầu vào có thể chứa sai người và pose ghép nhầm. Ảnh: `test_assets/p7/one_hand_smoke/M03_pose_overlay.jpg`.

Đo thêm heuristic: trung bình tọa độ 17 keypoint đầu nằm trong nửa phải và nửa dưới ở 52/600 frame (8,67%). Đây không phải phép phân loại danh tính chính xác vì có điểm tin cậy thấp và pose có thể dàn qua nhiều ô. Việc báo `multiple_person_frames=0` chỉ có nghĩa detector trả về một đối tượng, không chứng minh ảnh chỉ có một người hay đối tượng đó đúng.

Thử cố định crop ô dưới bên phải, giữ checkpoint, seed và thời gian 20 giây:

- Nguyên khung: `So we're going to go ahead and get the ball going, we're going to go ahead and get the ball going.`; confidence trung bình hai nhóm tay 0,384 / 0,340.
- Crop: `She's going to drop her elbow down, and then she's going to drop her elbow down, and then she's going to drop her elbow down, and she's going to drop her elbow`; confidence trung bình hai nhóm tay 0,746 / 0,580.

Đây là score do bộ ước lượng pose tự báo, không phải độ chính xác; chưa đối chiếu tay với landmark chuẩn. Crop làm thay đổi kích thước, framing và pose cùng lúc, không chứng minh riêng yếu tố nào cải thiện; output vẫn lặp. Video 20 giây vẫn chỉ dùng 256/600 frame, chưa có nhãn khớp ranh giới được chuyên gia xác nhận. Vì vậy crop chưa chứng minh dịch tốt hơn.

M01 cận cảnh 5 giây có score trung bình nhóm tay 0,851 / 0,711, mọi frame phát hiện người; vẫn lặp. Điểm tin cậy cao không đảm bảo điểm tay đúng hoặc model hiểu đúng.

## Các giả thuyết cần kiểm tra

1. **Độ khớp miền và ngữ cảnh:** checkpoint là bản How2Sign pose-only; How2Sign là bản dịch từ video hướng dẫn, còn mẫu phỏng vấn có bố cục, người ký và cách diễn đạt khác ([paper dataset](https://openaccess.thecvf.com/content/CVPR2021/papers/Duarte_How2Sign_A_Large-Scale_Multimodal_Dataset_for_Continuous_American_Sign_Language_CVPR_2021_paper.pdf)). Output lặp chủ đề động tác có thể phản ánh thiên lệch miền, nhưng chưa có thử nghiệm tách nguyên nhân. Không thể khẳng định do một tay hay do checkpoint yếu dựa trên một vài clip.
2. **Pose và che khuất:** cần kiểm tra trực quan tay, khuôn mặt, chất lượng bounding box và thay đổi danh tính; score cao không đủ. Cần so sánh dữ liệu pose của pipeline với pose chuẩn tham chiếu khi có để kiểm tra tính tương thích.
3. **Cắt đoạn/lấy frame:** 20 giây chỉ lấy 256/600 frame ngẫu nhiên; có thể mất diễn biến, nhưng mẫu 5 giây đủ frame vẫn lặp nên đây không phải lời giải duy nhất. Ranh giới câu chưa căn chỉnh có thể thiếu ngữ cảnh. Cần đo với nhãn khớp đoạn.
4. **Decoder:** so sánh beam, greedy và chặn lặp trên nhiều clip có nhãn; đo độ lặp cùng độ đúng nội dung, tránh chọn cấu hình chỉ vì câu trông mượt. Không mặc định dùng LLM để che lỗi.

## Tái lập và trạng thái

Các script nghiên cứu và JSON nằm trong `test_assets/p7/one_hand_smoke/` (dữ liệu local). Probe giải mã được tạo từ `scripts/try_unisign.py`, tính pose/encoder một lần, gọi trực tiếp `model.mt5_model.generate`; `M01_decoding_probe_variants.json` và `how2sign_decoding_probe_variants.json` ghi output, số token và EOS. Probe pose ghi `*_pose_stats.json`. Hai script là bản thử nghiệm, không thay hành vi hệ thống.

```powershell
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONPATH='D:\Work\fsboard-p4\test_assets\model_tests\unisign\ort-gpu'
test_assets/model_tests/unisign/.venv/Scripts/python.exe test_assets/p7/one_hand_smoke/unisign_repetition_probe.py test_assets/p7/one_hand_smoke/M01_first5s.mp4 --pose-device cuda --output test_assets/p7/one_hand_smoke/M01_decoding_probe.json
```

Phase 2 vẫn đang làm. Tiếp theo: lấy một số đoạn cận cảnh có nhãn tương ứng đã xác minh; kiểm tra overlay và identity xuyên frame; thử cửa sổ ngắn theo câu, đối chiếu model/decoder trên cùng clip, ghi cả lỗi nghĩa và mức lặp. Không tự động phát ra hoặc xem output chưa xác minh là bản dịch chính xác.
