# Uni-Sign How2Sign: thử inference ba clip

Ngày 2026-11-07. Mục tiêu: thử checkpoint ASL video-to-English, chưa tích hợp sản phẩm. Nguồn [Uni-Sign chính chủ](https://github.com/ZechengLi19/Uni-Sign), commit `eed438bcb49e30405cd6ccdfcccca330c134e830`, checkpoint [how2sign_pose_only_slt.pth](https://huggingface.co/ZechengLi19/Uni-Sign/blob/main/how2sign_pose_only_slt.pth), 1.186.925.007 byte; SHA-256 `1bfd5f3312f04e4736f0a52f4ef9535916e6de9676a2a0d00c708748683fb00d`, khớp nguồn. Model card nêu CC BY-NC 4.0; How2Sign cần tuân theo điều kiện dữ liệu riêng. Không tải dataset đầy đủ.

## Môi trường và cách chạy

- GPU NVIDIA GeForce RTX 5060, 8 GB VRAM; PyTorch 2.14.1+cu130, BF16. Model nạp `strict=True`, không thiếu hoặc thừa key.
- Thư mục `test_assets/model_tests/unisign/.venv` chứa phụ thuộc inference riêng; một `.pth` tham chiếu site-packages của môi trường OpenFS có sẵn để dùng lại PyTorch/CUDA và một số thư viện. Do đó đây là môi trường dùng chung phụ thuộc **đọc**, không hoàn toàn độc lập; không thay môi trường OpenFS. ONNX Runtime GPU riêng ở `test_assets/model_tests/unisign/ort-gpu`.
- Repo gốc import DeepSpeed ngay cả khi inference. Script [try_unisign.py](../scripts/try_unisign.py) cung cấp bridge chỉ để import, không gọi DeepSpeed huấn luyện; đổi cách đọc từng frame sang tuần tự. Khởi tạo mT5 từ config và tokenizer `google/mt5-base`, rồi nạp **toàn bộ** state dict Uni-Sign strict thay vì tải thêm bộ trọng số mT5 gốc. Không fine-tune hoặc chỉnh checkpoint.
- Pose `rtmlib` Wholebody lightweight theo demo, 133 keypoints, gồm cả hai tay và mặt; ONNX Runtime báo `CUDAExecutionProvider` và `CPUExecutionProvider` là provider dự phòng. Người mất hoàn toàn ở frame được ghi điểm tin cậy 0 (không tạo landmark); không xảy ra trong ba clip. Nếu nhiều người xuất hiện, prototype chọn người có score trung bình cao nhất; cũng không xảy ra trong ba clip, chưa được kiểm chứng.
- Kết quả dùng clip test GloSL How2Sign đã có trong `test_assets/p6/self_intro`, file/annotation cùng FPS và số frame. Annotation tiếng Anh mô tả cả câu, chưa xác minh từng dấu; so sánh dưới đây chỉ mang tính định tính. Đây không phải tập ASL một tay hay đánh giá chất lượng trên dữ liệu ngoài How2Sign. Không gửi video hoặc text tới LLM bên ngoài.

## Kết quả thực

| Clip / annotation tham khảo | Output Uni-Sign | Pose GPU | Model sinh chữ | Nạp model |
| --- | --- | ---: | ---: | ---: |
| Eric White: chỉnh sửa text trên trang MySpace; 5,50 s | `Hi, I'm Eric Wayne, today we're going to talk about how to translate your words in a biography.` | 11,91 s | 4,96 s | 12,73 s |
| Michael Quebec: giãn cơ cho chạy việt dã; 5,88 s | `My name is Michelle Russell and today's topic is how to stretch.` | 10,91 s | 2,08 s | 11,62 s |
| Sylvia Russell: chọn kiểu tóc theo khuôn mặt; 5,63 s | `Hi, my name is Sylvia Russell, and today I'm going to show you how to kick a soccer ball.` | 11,01 s | 2,90 s | 11,41 s |

Thời gian pose tính cả khởi tạo RTM/ONNX; model load gồm khởi tạo + strict-load + chuyển GPU; mỗi clip là một process mới. Model-inference tính `forward` và beam search, có đồng bộ GPU; không tính thời gian capture hay truyền video. Một lượt/clip, không phải latency ấm hay p50/p95. CPU pose cho clip Eric ở lần đầu mất 266,05 s và gồm tải model RTM; không so con số này như benchmark công bằng với GPU đã có cache. Cả ba mẫu tìm được ít nhất một người trong mọi frame, không chứng minh pose/nhãn tay chính xác.

Nhận xét: model sinh câu có liên quan tới dạng giới thiệu bản thân; clip Sylvia có tên khớp annotation, clip Michael có cụm `how to stretch`. Tuy nhiên tên Eric/Michael bị đổi và chủ đề Eric/Sylvia khác annotation. Bản tiếng Anh nguồn chưa xác minh alignment từng động tác; không thể kết luận video thực sự nói câu nào chỉ từ annotation/model. Không dùng kết quả này cho dịch đáng tin hoặc chứng minh ASL một tay. Không suy ra metric chính thức từ ba clip.

## Tái lập trên máy này

Đã tải checkpoint, config/tokenizer mT5 và hai model ONNX RTM vào `test_assets/model_tests/unisign/` (được ignore; không tải pose dataset). Từ repo root:

```powershell
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONPATH='D:\Work\fsboard-p4\test_assets\model_tests\unisign\ort-gpu'
test_assets/model_tests/unisign/.venv/Scripts/python.exe scripts/try_unisign.py test_assets/p6/self_intro/g0iNy-yPisM_0.mp4 --pose-device cuda --output test_assets/model_tests/unisign/eric_gpu_result.json
```

Các JSON tương ứng `eric_gpu_result.json`, `michael_gpu_result.json`, `sylvia_gpu_result.json` ở thư mục local nói trên; `eric_result.json` là lượt CPU đầu. Script này là pilot, chưa thêm endpoint FastAPI, UI, hay streaming session. Thử nghiệm tiếp theo cần nhãn đáng tin theo thời gian, video người ký khác/ngoài How2Sign, đo nhận dạng tên riêng và nội dung với người có chuyên môn ASL; rồi mới xem cách bổ sung OpenFS theo đoạn fingerspelling, không ghép hai output tùy ý.
