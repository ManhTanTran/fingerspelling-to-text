# Thử câu ASL giới thiệu bản thân

Ngày 2026-11-07. Mẫu `G3HKHxevpFI_0`, split test của [GloSL How2Sign](https://huggingface.co/datasets/pedroodb/glosl-how2sign), nguồn [How2Sign](https://how2sign.github.io/), giấy phép CC BY-NC 4.0. File đã tải riêng, không tải toàn dataset: `test_assets/p6/self_intro/how2sign_karen.mp4`. Annotation tiếng Anh của mẫu: “Hi, my name is Karen Lange, and I'm a licensed aestheticism and today we're going to be talking about the benefits of a facial scrub.” Giữ nguyên cách viết annotation, không coi là phiên âm chính xác từng dấu hay nhãn đoạn fingerspelling.

Thử prototype MediaPipe Hands toàn khung, chọn tay có bbox lớn nhất, `model_complexity=1`, `static_image_mode=True`, sau đó OpenFS FSBoard 42D; không tách trước vùng fingerspelling. GPU RTX 5060 cho model; detection CPU. Kết quả file thực: 293 frame, OpenCV báo 30 FPS (~9,77s); dòng annotation GloSL của đúng ID này cũng ghi 30 FPS và 293 frame. **Đính chính:** lần báo cáo trước ghi annotation 23,976 FPS là đọc nhầm, không có bằng chứng lệch FPS ở mẫu này. FPS khớp không xác minh bản dịch tiếng Anh căn chỉnh chính xác với từng động tác. Model phát hiện landmarks 284/293 frame (96,9%, không xác minh đúng tay), feature `(284,21,2)`. Số frame nhận nhãn phải/trái lần lượt 141/143 do detector gán, không chứng minh tay nào đang đánh vần. Tổng xử lý offline 27,69s, gồm trích landmarks 23,97s, chuẩn bị/model 2,67s; có cold start và chưa tính capture/queue.

| Bước | Output | Trạng thái |
| --- | --- | --- |
| Hands + OpenFS | `/karenlangeco/laraphaticalbog` | Có chuỗi gần `karenlange`, nhưng không đủ bằng chứng kết luận toàn câu hay nhãn fingerspelling đúng. |
| OpenRouter `openai/gpt-oss-20b`, postprocessor hiện tại | `/karenlangeco/laraphaticalbog` | `unavailable`, giữ raw; 3,06s, không xác định nguyên nhân từ status. |
| LLM prompt thử nghiệm 1024 token | `/karen lang e co / lar a phatical bog` | `stop`, 1,91s; tách chữ nhưng không khôi phục được bản dịch câu. Lượt gọi độc lập, không tích hợp vào UI. |

LLM chỉ nhận chuỗi OpenFS, không nhận video hoặc annotation. **Không tính CER/WER** giữa output fingerspelling và bản dịch tiếng Anh nguyên câu: đây là hai task khác nhau. Model OpenFS không được kiểm chứng dịch ASL tự nhiên; câu tham chiếu không chứng minh toàn bộ câu được đánh vần bằng một tay. Hands full chỉ là prototype, chưa phải luồng extension/stateful live. `FEATURE_PARITY_NOT_VERIFIED`.

Artifact local: `test_assets/p6/self_intro/karen_hands_result.json`; video và JSON không commit. Chạy Hands bằng `scripts/benchmark_openfs_hand_roi.py --modes hands_full` với `test_assets/p6/self_intro/how2sign_karen.mp4`; script này tính CER cho nhãn fingerspelling, vì vậy **không dùng CER đó cho video này**. Lưu lại kết quả đã loại trường `cer` trong artifact này.

## Thử lại với video phát chậm

Hai bản 0,5× và 0,25× được tạo bằng `setpts` rồi mã hóa lại H.264, giữ nguyên 293 frame, không tạo thêm hình trung gian. Chạy ba file tuần tự bằng cùng Hands full-frame + OpenFS FSBoard 42D; LLM chỉ nhận từng output của recognizer. Thời gian là xử lý offline sau khi có file, không gồm thời gian quay hoặc phát hết video. Không chấm điểm vì annotation là bản dịch câu ASL, không phải nhãn fingerspelling.

| Video | Thời lượng / FPS đọc từ file | Frame có landmarks | Output OpenFS | Postprocessor hiện tại | Prompt LLM thử nghiệm 1024 token | Model + trích tay / LLM hiện tại |
| --- | --- | ---: | --- | --- | --- | --- |
| 1× | 9,77 s / 30 | 284/293 | `/karenlangeco/laraphaticalbog` | Giữ raw, `unavailable` | `/karen langeco laraphatical bog` | 12,51 s / 3,30 s |
| 0,5× | 19,50 s / 15,03 | 280/293 | `/karenlangeco/laraticatblag` | Giữ raw, `unavailable` | `karen lang e co lar a tic at blag` | 11,51 s / 2,99 s |
| 0,25× | 38,97 s / 7,52 | 280/293 | `/karenlangeco/larathicatbog` | Giữ raw, `unchanged` | `/karen lang e co lar a th i cat bog` | 11,48 s / 3,60 s |

`unavailable` không xác định riêng nguyên nhân. Thời gian prompt LLM thử nghiệm lần lượt 0,89 / 1,44 / 0,82 s. Ba đầu ra có chuỗi gần tên nhưng không khôi phục câu giới thiệu. Phát chậm không cung cấp thêm hình tay; pipeline thử nghiệm dùng danh sách landmark và chỉ số frame, không sử dụng FPS nguồn để tái dựng thông tin mới. Các thay đổi output có thể liên quan đến mã hóa lại và detector; chưa đo để quy kết nguyên nhân. Kết quả một clip không loại trừ tác dụng của tốc độ khác trong một hệ thống live thực sự. Artifact local đã loại bỏ trường CER không hợp lệ: `test_assets/p6/self_intro/karen_speed_raw.json`.

## Ba video giới thiệu khác

Tải ba video riêng từ cùng nguồn test, không tải toàn dataset. Metadata file và dòng annotation trùng số frame/FPS ở cả ba trường hợp. Text tiếng Anh là annotation của nguồn, chưa xác minh từng động tác hoặc nhãn fingerspelling; không chấm CER/WER.

| Clip / annotation tham khảo | Frame / FPS / thời lượng | Output OpenFS | LLM hiện tại | Xử lý model / LLM |
| --- | --- | --- | --- | --- |
| `g0iNy-yPisM_0`: giới thiệu Eric White | 132 / 24 / 5,50 s | `truoc 611` | `truoc 611`, unchanged | 13,64 s / 1,91 s |
| `g2nvBjp0loQ_0`: giới thiệu Michael Quebec | 141 / 24 / 5,88 s | `8274 chess` | `8274 chess`, unchanged | 13,06 s / 1,19 s |
| `g3V0BsmDUgY_0`: giới thiệu Sylvia Russell | 135 / 24 / 5,63 s | `bboh ylvul 51` | `bboh ylvul 51`, unchanged | 11,42 s / 2,59 s |

Prompt thử nghiệm 1024 token cũng giữ nguyên cả ba output trong lượt này. Trích landmarks lần lượt 129/132, 137/141 và 120/135 frame; tỷ lệ chỉ cho thấy có landmarks, không xác minh đúng tay hay đúng nội dung. Ở từng frame prototype chỉ chọn tay có bbox lớn nhất và có thể đổi tay. Cả ba output không thể hiện câu tiếng Anh tham khảo; thử nghiệm không chứng minh annotation sai và không thể định lượng lỗi fingerspelling khi thiếu nhãn riêng.

Artifact local: `test_assets/p6/self_intro/samples_metadata.json` (URL nguồn và SHA-256 từng clip), `three_intro_results.json`; script tái lập `scripts/benchmark_asl_introductions.py`. Tất cả gửi LLM chỉ output model, không gửi video/annotation. OpenFS `FEATURE_PARITY_NOT_VERIFIED`; chưa kiểm thử extension/live thật.
