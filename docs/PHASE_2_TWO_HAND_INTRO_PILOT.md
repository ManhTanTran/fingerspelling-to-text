# Phase 2 — pilot video ASL hai tay: giới thiệu bản thân

Ngày 2026-11-10. Mục đích là thử Uni-Sign trên một người trong khung hình, ký ASL bằng hai tay, làm đối chứng ngoài phạm vi một tay. Đây là pilot nhỏ, không phải benchmark chính thức, không chứng minh hoạt động live. Video được tải từng clip/đoạn ngắn, không tải dataset.

## Nguồn và nhãn

1. [Greer Davidson — video giới thiệu](https://www.youtube.com/watch?v=KUbfp_9NHIg), [trang tác giả và mô tả video](https://greerdavidson.com/), [transcript của tác giả](https://greerdavidson.com/files/introduction-transcription.pdf). Video dài khoảng 2 phút 30 giây; chỉ tải và thử 00:00–00:12. Các frame mẫu cho thấy một người ký; ở một số frame cả hai tay hiện trong vùng ký. Transcript toàn video bắt đầu bằng lời chào và tên Greer Davidson. Chưa có ranh giới thời gian chính thức cho từng câu và chưa nhờ người biết ASL kiểm chứng các cử chỉ trong đúng đoạn 12 giây.
2. Ba video bài học ngắn do [CSDHH giới thiệu theo từng cụm từ](https://www.csdhh.org/asl-phrases). Video quay một người; có hai tay trong vùng ký trên các frame mẫu. Bài học ký lại ở các góc/phần khác nhau; ta chỉ thử lượt đầu, không phải một cuộc hội thoại tự nhiên:
   - [My name is](https://www.youtube.com/watch?v=dIEa3yRg_oA): 00:00–00:04,7; nhãn trang nguồn: `my name is`.
   - [I'm learning ASL](https://www.youtube.com/watch?v=whXQuZHvQPE): 00:00–00:05,5; nhãn trang nguồn: `i am learning asl`.
   - [I live in Greensboro](https://www.youtube.com/watch?v=lbmegpXB_P8): 00:00–00:05,3; nhãn trang nguồn: `i live in greensboro`.

Từng nhãn CSDHH là mô tả của nguồn cho video nguyên gốc, không phải nhãn theo thời gian được căn chỉnh độc lập với đoạn cắt. Các đoạn đã kiểm tra mẫu nhưng chưa được người biết ASL xác minh đầy đủ. Một người trong khung hình không tự chứng minh mọi frame hoặc hoạt động hai tay trong toàn clip.

## Kết quả thực tế

Checkpoint `how2sign_pose_only_slt.pth` nạp strict trên GPU RTX 5060, BF16; RTM Wholebody ONNX CUDA, Uni-Sign mặc định beam 4 và tối đa 100 token. Không dùng mock hay LLM. Chỉ một lần chạy mỗi clip; thời gian pose gồm khởi tạo backend, thời gian sinh chữ tách riêng nạp model.

| Đoạn | Frame / input | Pose / sinh chữ (s) | Output gốc |
|---|---|---:|---|
| Greer 00:00–00:12 | 360 / 256 lấy mẫu ngẫu nhiên có thứ tự, seed 42 | 17,25 / 1,84 | `Hi everyone, my name is Jared Davidson and I'm a freelance writer.` |
| My name is | 113 / 113 | 9,01 / 3,24 | `The muscles are going to become muscles, the muscles are going to become muscles, and the muscles are going to become muscles.` |
| I'm learning ASL | 132 / 132 | 9,39 / 2,83 | `I'm going to take my mascara brush and I'm going to take my mascara brush.` |
| I live in Greensboro | 128 / 128 | 10,83 / 2,62 | `So, I'm going to have a dog that is very, very, very aggressive.` |

Cả bốn lượt detector trả ít nhất một pose cho mọi frame, không có frame báo nhiều pose; điều đó không kiểm chứng độ chính xác landmark. Ở Greer, model sinh câu có dạng giới thiệu và giữ họ Davidson, nhưng tên theo transcript là Greer chứ không phải Jared; nghề freelance writer không nằm trong câu mở đầu transcript, và chưa thể khẳng định chính xác phần nội dung 12 giây bằng transcript không dấu thời gian. Không khẳng định model đúng toàn bộ ý. Trên ba bài học, model sinh ra nội dung khác nhãn và hai output lặp mạnh.

### WER tham khảo — thận trọng

So sánh output ba clip bài học với nhãn tên video cho WER lần lượt 733,33% (22 lỗi / 3 từ), 375% (15 / 4) và 325% (13 / 4). Quy tắc: chữ thường, mở rộng `I'm` thành `i am`, bỏ dấu câu, tách khoảng trắng, khoảng cách Levenshtein theo từ. WER có thể vượt 100% vì nhiều từ chèn. **Đây chỉ là số minh họa**, do nhãn rất ngắn, chưa xác nhận đầy đủ ranh giới đoạn và ASL có thể có nhiều cách diễn đạt tiếng Anh hợp lệ. Không lấy những điểm này làm điểm benchmark hay so sánh trực tiếp với WER một tay trước đó.

Không tính WER cho Greer: transcript là toàn video, chưa xác nhận phần câu tương ứng đầy đủ đúng 00:00–00:12 và 360 frame được lấy mẫu còn 256. Để chấm cần một đoạn kết thúc trọn câu, nhãn tiếng Anh căn chỉnh và được xác nhận. Không suy ra hai tay tốt hơn hay tệ hơn một tay từ các video khác người và điều kiện quay.

## Tái lập

Video và JSON ở `test_assets/p7/two_hand_intro/` (local, video chỉ dùng thử nghiệm; cần kiểm tra quyền nếu tái phân phối). Chạy từ thư mục repo:

```powershell
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONPATH='D:\Work\fsboard-p4\test_assets\model_tests\unisign\ort-gpu'
test_assets/model_tests/unisign/.venv/Scripts/python.exe scripts/try_unisign.py test_assets/p7/two_hand_intro/greer_intro_0_12.mp4 --pose-device cuda --output test_assets/p7/two_hand_intro/greer_intro_0_12_result.json
```

## Bước tiếp

Tìm/căn chỉnh thêm 5–10 đoạn câu ngắn thực tế, nhiều người ký, nhãn được xác nhận; đo landmark, chia theo người ký và so sánh model với cùng clip. Thử decode khác và ranh giới câu như một thí nghiệm, không coi việc bỏ lặp hay dùng LLM là bằng chứng dịch đúng. Phase 2 vẫn đang làm.
