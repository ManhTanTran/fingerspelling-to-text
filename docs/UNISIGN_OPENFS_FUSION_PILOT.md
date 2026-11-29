# Pilot Uni-Sign + OpenFS trên ASL STEM Wiki

Ngày 2026-11-07. **Quyết định: chưa tích hợp vào UI/extension.** Chỉ 1/7 đoạn fingerspelling được OpenFS đọc đúng, Uni-Sign có output lệch xa các câu tham khảo và hai cách kết hợp không thay đổi câu nào. Đây là pilot nhỏ để loại các giả định sai, không phải kết quả benchmark chính thức hoặc thử nghiệm live.

## Dữ liệu và benchmark

[ASL STEM Wiki](https://www.microsoft.com/en-us/research/project/asl-stem-wiki/) là corpus ASL liên tục với văn bản STEM tiếng Anh và annotation fingerspelling; nguồn [paper EMNLP 2024](https://aclanthology.org/2024.emnlp-main.801/). Dataset có benchmark detection/identification, nhưng thí nghiệm này **không thực hiện đầy đủ protocol chính thức**. Ba video, bảy span trong số mẫu test đã tải từ trước; được chọn có chủ đích, rất nhỏ và các clip đã dùng trong pilot trước, không phải đánh giá độc lập mù. Không tải dataset đầy đủ. Chỉ phục vụ nghiên cứu theo giấy phép dataset.

Ranh giới bắt đầu/kết thúc span sử dụng annotation **oracle**. File crop đã tạo sẵn từ đúng khoảng frame; không đo được phát hiện fingerspelling, ranh giới, live, router hoặc E2E trên stream. Uni-Sign xử lý video đầy đủ; OpenFS nhận từng crop oracle. Text tiếng Anh gốc là câu được diễn giải bằng ASL, chưa xác minh đối chiếu từng dấu; WER câu bên dưới là proxy khám phá, không phải điểm chuẩn thức hoặc đánh giá chính xác bản dịch. Tham chiếu và các từ chuẩn được sử dụng **chỉ để tính điểm sau inference**; không đưa vào model, luật ghép hay LLM.

## Pipeline

- Uni-Sign `how2sign_pose_only_slt.pth`, strict-load, RTX 5060; RTM whole-body lightweight, ONNX CUDA provider (CPU fallback có thể được dùng theo op). Script `try_unisign.py`: giới hạn 256 pose frame; clip 348 và 425 frame được lấy mẫu ngẫu nhiên có sắp xếp, seed 42, theo demo; `max_new_tokens=100`, beam 4. Pose trích từ clip đầy đủ. Các output có thể dừng vì giới hạn token.
- OpenFS `recognizer_fsboard` 42D + MediaPipe Hands full frame static, complexity 1, chọn bbox tay lớn nhất từng frame; checkpoint và preprocessing như các pilot trước. Frame có tay không bảo đảm chọn đúng tay. `FEATURE_PARITY_NOT_VERIFIED`.
- Ghép bảo thủ thử nghiệm: chỉ thay từ có độ giống ký tự ≥0,8 và đích duy nhất (cách ứng viên thứ hai ≥0,1); chỉ xét candidate chữ dài ≥4; không tạo thêm từ mới. Không có xác suất được hiệu chuẩn hay căn chỉnh output Uni-Sign theo thời gian. Có thể thay sai dù qua ngưỡng; không dùng làm chính sách tự động trong sản phẩm.
- Ghép LLM thử nghiệm `openai/gpt-oss-20b` qua OpenRouter: chỉ gửi JSON gồm câu Uni-Sign và candidate OpenFS, không gửi video, nhãn đúng, hay câu tham khảo. Yêu cầu giữ nguyên khi không chắc. 1024 token, temperature 0. Output là gợi ý chưa xác minh, không có bộ guard đảm bảo LLM tuân thủ; không áp dụng vào sản phẩm. `suggestion` chỉ có nghĩa nhận được text hợp lệ, không chứng minh đã thay đổi hoặc đúng.

## Kết quả từng span

| Video / câu tham khảo | Span chuẩn | OpenFS Hands | Frame có tay / tổng |
| --- | --- | --- | ---: |
| Padua and Bologna | `padua` | `padua` | 35/35 |
| Padua and Bologna | `bologna` | `oloh na` | 42/44 |
| Tropical rainforests … | `coniferous` | `erroce` | 28/28 |
| Tropical rainforests … | `deciduous` | `ur.15` | 39/39 |
| The commercial banana … | `sterile` | `ileet` | 43/43 |
| The commercial banana … | `triploid` | `ploid hayc` | 43/43 |
| The commercial banana … | `hybrid` | `111` | 7/27 |

Trên 7 span oracle: exact match 1/7, corpus CER **40/52 = 76,92%**, Levenshtein ký tự lower-case, giữ dấu cách và dấu câu. Đây không phải phát hiện tự động, không phải kết quả chính thức ASL STEM Wiki, và không đủ thống kê; các crop và video đã được dùng trong nghiên cứu trước. LLM không được dùng để chấm hay sửa các span riêng trong pilot này.

## Kết quả câu và ghép

| Video / câu tham khảo rút gọn | Uni-Sign raw | Ghép bảo thủ | LLM ghép |
| --- | --- | --- | --- |
| `Padua and Bologna` | `Part of the fun is going to be dancing with your partner.` | Giữ nguyên, không thay từ | Giữ nguyên |
| Rừng mưa, `coniferous` và `deciduous` | `When the rain rains, and the rain is coming out of the bottom of the area, most of the southern Caucasian communities and the surrounding areas, the caves are burning very close to the bottom of the` | Giữ nguyên | Giữ nguyên |
| Chuối, `sterile`, `triploid`, `hybrid` | `Okay, so these are a few clips that I'm going to be showing you for instance is a Tri-O, Tri-O, a Tri-O, a Tri-O, a Tri-O, a Tri-O, a Tri-O, a Tri-O, a Tri-O, a Tri-O, a Tri-O, a Tri-O, a` | Giữ nguyên | Giữ nguyên |

Candidate `padua` là đúng theo annotation span nhưng không có một từ gần tương ứng trong câu Uni-Sign; phương án bảo thủ không tự chèn từ vì không biết nơi chèn theo ngữ cảnh. Các candidate còn lại sai. LLM trả nguyên câu ở cả ba lượt, nên không cải thiện. Điều này không chứng minh mọi chiến lược ghép đều thất bại, nhưng không có cơ sở cho tự tích hợp ở đây.

WER khám phá lower-case, bỏ dấu câu, khoảng trắng chuẩn hóa: 12/3 = 400%, 34/16 = 212,5%, 52/12 = 433,33%; tổng 98/31 = **316,13%** ở cả ba cấu hình. WER >100% có thể do thêm nhiều từ. Chỉ dùng để mô tả ba câu này và lỗi dài/lặp; annotation tiếng Anh không phải một đáp án duy nhất hay đảm bảo căn chỉnh đầy đủ, nên không so sánh với kết quả BLEU/WER của paper. Một số câu Uni-Sign có dấu hiệu bị giới hạn 100 token; cần ghi lại và phân tích riêng, chưa quy toàn bộ lỗi cho giới hạn này.

Thời gian inference Uni-Sign: video 1 pose 8,83 s + model 2,37 s; video 2 19,69 + 3,77 s; video 3 16,73 + 5,41 s. OpenFS từng span mất khoảng 0,87–3,60 s; LLM ghép khoảng 1,06–2,15 s. Model load 12–22 s/process và khởi tạo RTM được tính riêng hoặc trong pose; mỗi thành phần chạy offline tuần tự và có overhead, không phải latency live hay p95. Pipeline còn cần detector ranh giới tự động, cache pose và kiểm tra ASL một tay trước khi có thể kết luận về khả năng live.

## Tái lập và bước tiếp

Kết quả Uni-Sign JSON trong `test_assets/model_tests/unisign/<video_id>.json`; kết quả fusion `test_assets/p6/asl_stem_wiki/unisign_openfs_fusion_pilot.json` là artifact local bị ignore. Video, crops, checkpoint và API key không commit. Các clip ASL STEM Wiki cần đã có sẵn, không tải dataset.

```powershell
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONPATH='D:\Work\fsboard-p4\test_assets\model_tests\unisign\ort-gpu'
test_assets/model_tests/unisign/.venv/Scripts/python.exe scripts/try_unisign.py test_assets/p6/asl_stem_wiki/videos/042652690244531-14194_17_0.mp4 --pose-device cuda --output test_assets/model_tests/unisign/042652690244531-14194_17_0.json
# Lặp với hai video còn lại được liệt kê trong script fusion.
test_assets/model_tests/openfs/.venv/Scripts/python.exe scripts/benchmark_unisign_openfs_fusion.py --output test_assets/p6/asl_stem_wiki/unisign_openfs_fusion_pilot.json
```

Thử một benchmark có nhiều clip và nhãn cắt theo thời gian, độc lập với chọn model; benchmark detector với F1/IoU rồi recognition có CER/WER; so Uni-Sign và các model ASL khác trên How2Sign, FLEURS-ASL hoặc ASL STEM với protocol đúng và đánh giá bởi người biết ASL. Riêng mô hình một tay phải kiểm thử trên dữ liệu phù hợp, không suy ra từ corpus ký hiệu tự nhiên. Chỉ thử tích hợp khi chất lượng được đo, ranh giới tự động khả thi và người dùng có thể kiểm tra/chỉnh kết quả.
