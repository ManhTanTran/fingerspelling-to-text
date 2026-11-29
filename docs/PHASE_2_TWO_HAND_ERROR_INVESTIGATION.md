# Phase 2 — điều tra sâu Uni-Sign sai trên video ASL hai tay

Ngày 2026-11-10. Mục tiêu: xác định yếu tố có bằng chứng thực nghiệm, phân biệt giả thuyết và giới hạn. Không train, không sửa checkpoint, không áp dụng cấu hình vào ứng dụng. Kết quả trên hai clip, không phải benchmark.

## Dữ liệu và kiểm tra runtime

- [Greer Davidson](https://www.youtube.com/watch?v=KUbfp_9NHIg), 00:00–00:12, 360 frame, 30 fps; nguồn có [transcript toàn video](https://greerdavidson.com/files/introduction-transcription.pdf) nhưng không có căn chỉnh thời gian cho từng câu. Một người xuất hiện trong 8 frame được vẽ pose. Tác giả transcript nêu tên Greer Davidson.
- [My name is](https://www.youtube.com/watch?v=dIEa3yRg_oA), 00:00–00:04,7, 113 frame; mô tả cụm từ tại [CSDHH](https://www.csdhh.org/asl-phrases), chưa kiểm chứng chính xác ranh giới bằng chuyên gia ASL.
- `how2sign_pose_only_slt.pth`: nạp strict; SHA-256 local `1bfd5f3312f04e4736f0a52f4ef9535916e6de9676a2a0d00c708748683fb00d`, khớp `x-linked-etag` nguồn Hugging Face và kích thước 1.186.925.007 byte. RTM Wholebody CUDA, GPU RTX 5060, BF16. Điều này kiểm tra định dạng/tham số, không chứng minh feature parity hay chất lượng.
- [Demo upstream](https://github.com/ZechengLi19/Uni-Sign/blob/main/demo/online_inference.py) cũng dùng 4 beams và tối đa 100 token; code gốc cũng dùng 256 frame tối đa. Điều này không chứng minh toàn bộ môi trường hoặc xử lý pose tương đương dữ liệu train.

## 1. Điều gì xảy ra khi thay pose nhưng giữ nguyên model và decoder?

Dùng cùng pose trích xuất từ clip Greer, cố định beam 4 và max_new_tokens=100; chỉ biến đổi tensor sau xử lý. `random_256` là seed 42 của pilot. Với zero-all/zero-hands/reverse/static, đây là **đầu vào nhân tạo ngoài phân phối**, dùng kiểm tra hành vi, không đo chất lượng sử dụng bình thường.

| Đối chứng | Output |
|---|---|
| Pose thật, lấy mẫu seed 42 | `Hi everyone, my name is Jared Davidson and I'm a freelance writer.` |
| Pose thật, lấy đều 256 frame | `Hi, my name is Gibson, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer.` |
| Đặt cả hai nhóm tay thành 0 | `We're going to start with our bat and we're going to start with our bat.` |
| Đặt toàn bộ nhóm pose thành 0 | `This is going to give us a little bit of insight into how to prepare your fish.` |
| Đảo thứ tự thời gian | `I'm going to show you how to do a live stream.` |
| Lặp pose frame đầu | `I'm going to add a little bit more flavor to this mug, and I'm going to add a little bit more flavor to this mug.` |

Đầu ra thay đổi khi sửa pose: model có phản ứng với tín hiệu đầu vào trong thí nghiệm này. Nhưng kể cả khi toàn bộ pose bằng 0, nó vẫn sinh một câu tiếng Anh cụ thể về chủ đề khác. Vì vậy output trôi chảy tự nó không chứng minh được neo vào cử chỉ. Không thể chỉ từ test zero kết luận model không bao giờ dùng video hoặc đo tỷ lệ hallucination thực tế.

Ở clip `My name is`, pose thật cho câu lặp về muscles; xóa hai nhóm tay và xóa toàn bộ pose cùng sinh câu về xử lý cá. Hai đầu vào đều ngoài phân phối; sự trùng này không chứng minh bình thường model bỏ qua mặt/cơ thể. Trên clip thật vẫn cần nhãn và kiểm tra trực quan.

## 2. Đổi mẫu frame có làm output thay đổi?

Cùng video Greer, cùng pose đã trích xuất, cùng số 256 frame và thứ tự sau khi chọn, cùng model và beam. Thay seed của `random.sample` hoặc lấy đều:

| Quy tắc chọn | Output |
|---|---|
| Ngẫu nhiên seed 42 | `Hi everyone, my name is Jared Davidson and I'm a freelance writer.` |
| Ngẫu nhiên seed 1 | `Hi, my name is Gibson, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer.` |
| Ngẫu nhiên seed 7 | `Hi, my name is Jared Addison and I'm a freelance writer.` |
| Ngẫu nhiên seed 21 | `Hi, my name is Gibson, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer.` |
| Ngẫu nhiên seed 100 | `Hi, my name is Gibson, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer.` |
| Chọn đều | `Hi, my name is Gibson, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer.` |

Quan sát: tên thay đổi, một số lần lặp mạnh; chưa thấy lần nào cho tên Greer. Kết quả cho thấy **không ổn định với cách chọn 256/360 frame trên clip này**, không chứng minh lấy đều, seed nào hay giữ toàn bộ frame giúp dịch đúng. Clip bài học 113 frame đã dùng toàn bộ frame mà vẫn sai, nên lấy mẫu không giải thích được toàn bộ lỗi.

## 3. Kiểm tra pose và crop

- Greer nguyên ảnh: RTM trả một người ở mọi frame; score trung bình các khớp nhóm tay lần lượt 0,889 và 0,862 (nhãn left/right theo RTM); tất cả score các khớp tay trong lần trích đều >0,3. Đây là **score tự báo**, không phải độ chính xác hay nhãn tay chuẩn.
- Vẽ các điểm score >0,3 tại giây 1,2,3,4,5,7,9,11; vị trí người và các nhóm điểm nhìn được trong ảnh `test_assets/p7/two_hand_intro/greer_pose_overlay.jpg`. Ảnh không đủ để đánh giá từng đầu ngón hoặc sự ổn định trong cả video.
- Crop giữa 50% chiều rộng, giữ toàn chiều cao, cùng thời gian và seed 42: `Hi, my name is Jared Addison, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer, and I'm a freelance writer.`. Điểm tay trung bình 0,884/0,858; có thay đổi framing và hệ tọa độ cùng lúc, nên không phải kiểm định cô lập độ phân giải. Trong phép thử này crop không khôi phục tên; không suy ra mọi crop vô ích.
- Phiên bản hiện tại là pose-only: model dùng các điểm cơ thể, mặt và hai tay, không nhận ảnh RGB bàn tay như một nhánh đầu vào. Sai tư thế ngón hoặc che khuất có thể làm mất thông tin; chưa đo được lỗi landmark so với ground truth nên không xác nhận đó là nguyên nhân trực tiếp.

## 4. Bằng chứng từ paper và giả thuyết cần kiểm tra

- [Uni-Sign](https://arxiv.org/html/2501.15187) dùng các nhóm keypoint và bộ sinh văn bản mT5; paper có biến thể RGB-pose nhưng checkpoint hiện dùng là pose-only. Paper mô tả ASL pretraining trên YouTube-ASL và fine-tuning riêng từng dataset; không chứng minh các video thử của ta độc lập với tập train, hoặc là đại diện cho người dùng mục tiêu.
- Paper bảng 6 báo cáo How2Sign pose-only BLEU-4 14,5, RGB+pose 14,9; OpenASL pose-only 22,67, RGB+pose 23,14. Đây là metric ở các tập và thiết lập tương ứng, **không phải phần trăm chính xác**, không phải kết quả của clip này hay bảo đảm checkpoint RGB tốt hơn cho dữ liệu của ta.
- [How2Sign](https://openaccess.thecvf.com/content/CVPR2021/html/Duarte_How2Sign_A_Large-Scale_Multimodal_Dataset_for_Continuous_American_Sign_Language_CVPR_2021_paper.html) có nội dung video hướng dẫn. Đầu ra liên quan nấu ăn, hướng dẫn hoặc nghề nghiệp trên mẫu thử gợi ý cần kiểm tra tác động miền và language prior; không đủ để quy nguyên nhân trực tiếp cho dữ liệu train.
- Nghiên cứu [Grounding or Guessing?](https://arxiv.org/abs/2510.18439) khảo sát câu dịch không được hỗ trợ bởi tín hiệu thị giác trong SLT. Nó cho bối cảnh chung, không xác nhận chính xác nguyên nhân của checkpoint này.
- Khác biệt câu hướng dẫn ngắn vs ASL tự nhiên, cách ký cá nhân, khoảng cách camera, ngữ cảnh cắt chưa trọn câu, tốc độ/tần số frame, và pose parity đều là yếu tố có thể ảnh hưởng nhưng chưa được tách riêng. Không kết luận một hay hai tay là nguyên nhân.

## Kết luận và kế hoạch kiểm chứng

Đã chứng minh đầu ra có thể thay đổi mạnh theo cách lấy frame và vẫn được sinh khi pose bị xóa trong thí nghiệm nhân tạo. Clip Greer crop hoặc lấy đều chưa sửa tên; mẫu ngắn 113 frame vẫn sai. Chưa định lượng riêng phần lỗi do landmark, lấy frame, domain hay model, và chưa có WER đáng tin cho đoạn Greer.

1. Chuẩn bị tối thiểu một nhóm đoạn trọn câu, nguồn và transcript căn thời gian, được người biết ASL xác nhận; ưu tiên nhiều người ký và cả hai tay. Không dùng nhãn video cả đoạn dài làm nhãn cho clip con.
2. Trích pose cho cùng đoạn rồi đo so với pose tham chiếu và vẽ overlay đầy đủ, kiểm tra khớp tay và thứ tự thời gian, không dùng confidence như độ chính xác.
3. So sánh một biến tại một thời điểm: 256 ngẫu nhiên nhiều seed, 256 đều, cửa sổ trọn câu và có thể ranh giới có chồng lấn; giữ cùng checkpoint/đầu vào và ghi output thô. Thử decoder/penalty riêng, đánh giá cả nội dung chứ không chỉ số lần lặp.
4. Nếu tài nguyên cho phép, thử checkpoint OpenASL pose-only chính chủ trên cùng clip đã gắn nhãn; đây là checkpoint khác, không bảo đảm tốt hơn. Không tải toàn bộ dataset. So sánh định tính, WER/CER chỉ khi hợp lệ, và dùng đánh giá ý nghĩa với người biết ASL.
5. Chỉ cho LLM đề xuất sửa khi vẫn hiển thị bản gốc, không tự thêm thông tin hay tự phát âm nội dung chưa được xác nhận.

## Tái lập

`test_assets/p7/two_hand_intro/unisign_sampling_probe.py` và `unisign_ablation_probe.py` là bản thử nghiệm tách biệt từ script pilot. JSON `greer_seeds_ablation.json`, `greer_ablation_ablation.json`, `greer_crop_ablation_ablation.json`, `name_ablation_ablation.json` lưu kết quả. Các biến thể dùng model, encoder/decoder thật; phép đặt zero và static cố ý là dữ liệu nhân tạo để kiểm tra độ nhạy, không xem là test video thực tế.

```powershell
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONPATH='D:\Work\fsboard-p4\test_assets\model_tests\unisign\ort-gpu'
test_assets/model_tests/unisign/.venv/Scripts/python.exe test_assets/p7/two_hand_intro/unisign_sampling_probe.py test_assets/p7/two_hand_intro/greer_intro_0_12.mp4 --pose-device cuda --output test_assets/p7/two_hand_intro/greer_seeds.json
```
