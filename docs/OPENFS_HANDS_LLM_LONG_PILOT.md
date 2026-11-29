# Pilot Hands → OpenFS → LLM trên chuỗi dài

Ngày 2026-11-07. Năm clip FSBoard `daun_v3-test`, 5 người ký, là các cụm tên/địa chỉ, không phải năm câu tự nhiên. Video được xoay theo metadata và đổi cạnh dài thành 720 px; MediaPipe Hands toàn ảnh `model_complexity=1`, `static_image_mode=True`, chọn tay có bbox lớn nhất; OpenFS FSBoard 42D, RTX 5060. Xem [pilot detector](OPENFS_HAND_ROI_PILOT.md). Không dùng mock. Nguồn nhãn: `test_assets/model_tests/openfs/fsboard_video_pilot/video_manifest.json` (dataset CC BY 4.0). Các clip thuộc miền FSBoard dùng để phát triển và đã được xem xét trước đó; đây không phải tập held-out độc lập. `FEATURE_PARITY_NOT_VERIFIED` giữ nguyên.

LLM `openai/gpt-oss-20b` qua OpenRouter nhận **chỉ output recognizer**, không nhận nhãn hay video. Có thể tốn chi phí API; các văn bản là nhãn mẫu công khai được chọn trong pilot. CER và WER dùng Levenshtein, lower-case, giữ dấu cách và dấu câu; kết quả nhận dạng chữ hoa/thường được coi như nhau.

## Năm clip riêng, chạy với postprocessor hiện tại

| Nhãn | Thời lượng | Hands + OpenFS | LLM thực tế / trạng thái | Xử lý video | LLM |
| --- | ---: | --- | --- | ---: | ---: |
| `jose mullen` | 7,07 s | `jose mullen` | `Jose Mullen` / corrected | 7,37 s | 1,72 s |
| `6558 tates creek centre` | 6,05 s | `6558 tates creek centre` | giữ nguyên / unchanged | 5,76 s | 1,02 s |
| `modesto ca` | 5,06 s | `modestoca` | `modestoca` / unavailable | 4,08 s | 0,87 s |
| `seattle washington` | 5,03 s | `seattle washington` | `Seattle Washington` / corrected | 4,15 s | 0,76 s |
| `charles mora` | 5,03 s | `charles mora` | giữ nguyên / unchanged | 4,45 s | 0,80 s |

Output chữ thường đúng hoàn toàn 4/5 clip trước LLM và vẫn 4/5 sau LLM. Hai sửa đổi duy nhất được áp dụng là viết hoa; không được tính là sửa lỗi nhận dạng. Với `modestoca`, phép gọi chẩn đoán sau đó cho candidate `Modesto CA`, nhưng chính sách hiện tại từ chối candidate có nhiều từ khi input chỉ có một từ; lần gọi pilot ban đầu chỉ lưu `unavailable`, không lưu candidate nên không thể khẳng định candidate ban đầu giống lần chẩn đoán. `unavailable` cũng có thể là lỗi/kết quả không hợp lệ, không đồng nghĩa chắc chắn mất mạng.

## Chuỗi dài từ các clip độc lập

Ghép output của 5 clip (ranh giới và nhãn được biết trước; 5 người ký):

- Nhãn: `jose mullen 6558 tates creek centre modesto ca seattle washington charles mora`
- OpenFS: `jose mullen 6558 tates creek centre modestoca seattle washington charles mora`
- Postprocessor hiện tại: giữ nguyên, `unavailable`, 2,10 s; gọi chẩn đoán lại trả `finish_reason=length`, content null với `max_tokens=256`.
- Prompt thử nghiệm cho phép thêm dấu cách, `max_tokens=1024`: `jose mullen 6558 tates creek centre modesto ca seattle washington charles mora` (0,85 s trong lượt này). CER 1,28% → 0%, WER 16,67% → 0% trên đúng chuỗi này. Đây là chạy trực tiếp API để nghiên cứu, **chưa thay postprocessor ứng dụng**; LLM không nhận nhãn. Thời gian và output LLM có thể thay đổi giữa các lượt.

Ví dụ này là **ghép text sau khi nhận dạng từng clip**, không có bước tự tìm ranh giới từ, và không phải một người đánh vần liên tục một câu. Không dùng nó để khẳng định live chạy tốt.

## Một video ghép dài chạy nguyên đoạn

Ghép nối ba clip `jose mullen` + `6558 tates creek centre` + `modesto ca` (ba người ký và chuyển cảnh nhân tạo), tạo video 18,23 giây / 543 frame; ngữ cảnh giả lập chứ không phải một câu tự nhiên. Tham chiếu nối là `jose mullen 6558 tates creek centre modesto ca` (46 ký tự). Hands + OpenFS nguyên đoạn trả `jose mullen at turtleneckes to c` (32 ký tự), 17,05 giây offline, 463/543 frame có landmarks, CER 50%. Model được gọi với `max_len=32` và output chạm 32 ký tự; giới hạn này **có thể** đã cắt phần sau, nhưng không giải thích toàn bộ lỗi vì nội dung đã sai trước đó.

Postprocessor hiện tại trả `jose mullen at turtlenecks to c` (1,43 s), CER 52,17%. Prompt thử nghiệm 1024 token trả `Jose Mullen at turtlenecks to C` (2,16 s), CER 52,17%. Hai phép đo là lượt gọi độc lập; LLM có xu hướng sửa từ dựa trên output sai, không thể khôi phục địa chỉ bị mất nếu thiếu thông tin hình ảnh.

## Giới hạn và chạy lại

- Không có video một người đánh vần một câu dài có nhãn chuẩn trong bộ mẫu được dùng. Cần thu/tìm mẫu đó trước khi đánh giá câu dài thực hoặc live; không so output fingerspelling với bản dịch tiếng Anh của video ASL tự nhiên.
- Hands ở pilot này chưa tích hợp vào API live; không báo kết quả này là E2E extension. Postprocessor hiện tại không phân biệt đầy đủ lý do `unavailable`. Thay chính sách tách từ và tăng ngân sách token cần test riêng, gồm rủi ro LLM sửa sai số/tên, chi phí và độ trễ, trước khi tự áp dụng.
- Kết quả thô local: `test_assets/live_demo_tools/hands_llm_long_pilot.json`, `long_concat_summary.json`, `hands_llm_experimental_prompt.json`; video ghép `assembled_three_signers.mp4`. Các file dữ liệu nằm local, không commit.
- Script: [benchmark_openfs_hands_llm.py](../scripts/benchmark_openfs_hands_llm.py), [probe_openrouter_long_text.py](../scripts/probe_openrouter_long_text.py). Yêu cầu `.env` đã cấu hình và môi trường OpenFS; không in key.

```powershell
$env:PYTHONIOENCODING='utf-8'
test_assets/model_tests/openfs/.venv/Scripts/python.exe scripts/benchmark_openfs_hands_llm.py --output test_assets/live_demo_tools/hands_llm_long_pilot.json
test_assets/model_tests/openfs/.venv/Scripts/python.exe scripts/probe_openrouter_long_text.py --sample-results test_assets/live_demo_tools/hands_llm_long_pilot.json --concatenated-result test_assets/live_demo_tools/long_concat_summary.json --output test_assets/live_demo_tools/hands_llm_experimental_replay.json
```
