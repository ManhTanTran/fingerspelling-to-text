# Pilot LLM sửa chọn lọc transcript ASL

Ngày: 2026-11-26

Model: OpenRouter `openai/gpt-oss-20b`

Pipeline nguồn: DGS How2Sign run_011 + count prior → Uni-Sign How2Sign pose-only.

## Thiết lập

- Validation chọn quy tắc: 5 video, 5 video nguồn, 77 đoạn DGS. Đây cũng là 5 video đã dùng chọn checkpoint DGS trước đó. Chúng được dùng để chọn chính sách LLM, không phải tập test LLM.
- Held-out LLM: 5 video nguồn khác, lấy từ split validation chính thức How2Sign, 58 đoạn DGS, 1.069 từ tham chiếu. Không thuộc 297 stream test từng phân tích LLM. Đây là pilot nhỏ, không phải test split chính thức How2Sign. Chưa xác minh độc lập người ký giữa hai nhóm.
- Năm video held-out được chọn bằng seed 20261127 từ nhóm có ít nhất 8 câu annotation, một bản ghi cho mỗi VIDEO_ID. Nhãn How2Sign căn chỉnh theo tiếng Anh nên chỉ xấp xỉ mốc ASL. Khoảng từ mốc đầu tới cuối trải gần hết video nhưng vẫn có thể có khoảng thiếu annotation.
- Validation và held-out xử lý video gốc bằng DGS, rồi Uni-Sign dịch từng đoạn. LLM nhận một đoạn đích và một đoạn dự đoán liền trước/sau; không nhận video hoặc reference. GPT-OSS-20B trả JSON action, original, proposed và danh sách edit. Một lượt judge GPT-OSS-20B riêng chọn KEEP/EDIT và báo điểm chưa hiệu chuẩn.
- Bộ lọc kiểm tra nội dung JSON, chỉ sửa span có trong bản gốc và tái dựng đúng bản đề xuất, giữ số, bảo vệ các cụm tên viết hoa phát hiện bằng quy tắc, loại phần lặp 4-gram liên tiếp tăng thêm. Kiểm tra độ dài sau/before theo số token trong khoảng 0,7–1,3. Đây là bộ lọc heuristic, không bảo đảm giữ đúng mọi tên, số viết bằng chữ hay ý nghĩa.
- Các mức độ thay đổi 10%, 20%, 30% theo khoảng cách token SequenceMatcher được chọn bằng micro-WER validation, so sánh rules và rules + judge. Khi bằng nhau chọn mức 10% theo thứ tự đã định. Nếu không tốt hơn raw thì chọn KEEP toàn bộ. Prompt, model và chính sách chính khóa trước khi tải/chạy 5 video held-out. Judge ở 10% là đối chứng thứ cấp được chọn trên validation trước khi chấm held-out.
- Reference sử dụng tất cả các câu theo timestamp từng video. WER lower-case theo bộ chuẩn hóa trong `benchmark_continuous_asl_pipeline.py`. BLEU-1/4 và chrF sử dụng SacreBLEU 2.5.1 lowercase, tokenizer 13a, smoothing exp. ROUGE-L micro F1 dùng normalized token LCS.

## Validation

| Cách chọn | Số đoạn áp dụng | WER ↓ | BLEU-1 ↑ | BLEU-4 ↑ |
|---|---:|---:|---:|---:|
| Raw | 0 | 83,25% | 55,10 | 15,16 |
| Rules, tối đa 10% | 17 | **82,80%** | 55,37 | 15,23 |
| Rules + judge, tối đa 10% | 13 | 82,93% | 55,33 | 15,21 |

Đã chọn rules, tối đa 10% thay đổi token theo WER validation. Đây là chọn lựa thăm dò trên 5 video, không thể xem là ngưỡng phổ quát.

## Kết quả held-out

| Chỉ số | Raw | Rules đã khóa | Rules + judge, đối chứng |
|---|---:|---:|---:|
| WER ↓ | 86,34% | **85,59%** | 85,69% |
| BLEU-1 ↑ | 50,50 | **51,01** | 50,84 |
| BLEU-4 ↑ | 12,23 | **12,55** | 12,40 |
| chrF ↑ | **42,02** | 41,95 | 41,93 |
| ROUGE-L micro F1 ↑ | 33,83% | **34,05%** | 33,94% |
| Số lỗi S / D / I | 601 / 151 / 171 | 599 / 152 / 164 | 601 / 151 / 164 |
| Đoạn sửa được áp dụng | 0 | 12 / 58 | 9 / 58 |

Rules giảm 8 lỗi trên 1.069 từ tham chiếu, tương ứng 0,75 điểm phần trăm WER. 4 video giảm số lỗi, 1 video giữ nguyên, 0 video tăng lỗi; không có video tăng từ 10 lỗi trở lên. Trong 40 cặp đoạn dự đoán / tham chiếu ghép bằng temporal IoU ≥ 0,3, 1 cặp giảm lỗi, 0 cặp tăng, 39 cặp bằng nhau; 18 đoạn dự đoán không được tính trong thống kê cặp này. Không có cặp ghép nào tăng từ 5 lỗi trở lên. Cặp khớp theo IoU chỉ là phép đối chiếu xấp xỉ, không đồng nghĩa cùng ranh giới hay nội dung đầy đủ.

Tình trạng editor trên 58 đoạn: 26 KEEP, 15 candidate qua bộ lọc cấu trúc, 12 edit mismatch, 2 edit mơ hồ, 2 edit không hợp lệ, 1 phản hồi lỗi/rỗng sau các lượt thử. Đoạn lỗi quay về bản gốc. Một phần candidate không được áp dụng do giới hạn mức sửa hoặc độ dài.

## Giới hạn và diễn giải

- Lượt 297 stream trước dùng prompt sửa toàn transcript và không có các bộ lọc này. Held-out này là nhóm 5 video độc lập; không so điểm trực tiếp giữa hai tập để kết luận mức đóng góp của từng thành phần.
- Mức cải thiện WER/BLEU nhỏ trên 5 video và chrF giảm nhẹ. Tập này đã được chấm một lần sau khi khóa, không sử dụng kết quả để điều chỉnh chính sách rồi báo lại trên cùng tập.
- Editor/judge chỉ đọc dự đoán tiếng Anh. Điểm LLM không chứng minh nội dung đúng với video, và guard tên/số chỉ là heuristic. Cần đánh giá nội dung với người biết ASL và mở rộng video/người ký trước khi tự động đưa bản sửa vào sản phẩm.
- Lượt test thăm dò ban đầu gồm 5 video ngoài manifest 297 có annotation quá thưa: chỉ 163 từ tham chiếu cho toàn bộ video. `test_report.json` của lượt đó không được dùng làm kết quả đánh giá toàn video; held-out hiện tại được tải mới sau khi khóa validation.

## Tệp và tái lập

- [Cấu hình đã khóa](../test_assets/continuous_how2sign/llm_selective_experiment/locked_policy.json)
- [Báo cáo validation](../test_assets/continuous_how2sign/llm_selective_experiment/validation_report.json)
- [Báo cáo held-out và transcript từng video](../test_assets/continuous_how2sign/llm_selective_experiment/heldout_report.json)
- [Đầu ra LLM từng đoạn](../test_assets/continuous_how2sign/llm_selective_experiment/heldout_segments.jsonl)
- [Danh sách video held-out](../test_assets/continuous_how2sign/llm_selective_experiment/heldout_manifest.json)
- [Mã chạy và chấm](../scripts/selective_llm_experiment.py)

## Chạy thăm dò trên 297 stream

Sau pilot, chính sách đã khóa `rules, tối đa 10% thay đổi token` được áp dụng nguyên trạng lên 297 stream đã dùng ở các benchmark trước. Mỗi stream gồm nhiều đoạn DGS: tổng cộng 2.486 đoạn. Mỗi đoạn có một lượt gọi editor GPT-OSS-20B, kèm một đoạn ngữ cảnh trước/sau; không chạy LLM judge. Đầu ra chỉ được áp dụng khi qua guard và ngưỡng validation. Vì bộ 297 này đã được xem trong các thử nghiệm trước, kết quả dưới đây là thăm dò hồi cứu, không phải test độc lập.

| Cách xử lý | WER ↓ | BLEU-1 ↑ | BLEU-4 ↑ | chrF ↑ | ROUGE-L micro F1 ↑ |
|---|---:|---:|---:|---:|---:|
| Uni-Sign raw | 87,5831% | 48,0647 | **13,3363** | **41,6794** | **32,2913%** |
| LLM sửa toàn transcript trước đây | 91,4487% | 47,0541 | 12,9528 | 40,7947 | 31,5193% |
| LLM sửa từng đoạn + guard 10% | **87,3904%** | **48,1886** | 13,2865 | 41,6111 | 32,2496% |

Sửa theo đoạn giảm WER **0,1927 điểm phần trăm** so với raw (78 phép sửa/xóa/chèn ít hơn trên 40.485 từ tham chiếu), BLEU-1 tăng 0,1239 điểm; BLEU-4 giảm 0,0499 điểm và chrF giảm 0,0683 điểm. Theo từng stream, 66 tốt hơn, 34 xấu hơn, 197 không đổi. Trong 2.486 đoạn, LLM đề xuất 638 candidate; guard/threshold chấp nhận 375 đoạn. Có 3 lượt gọi lỗi và các đoạn đó giữ nguyên.

Thời gian của 2.486 lượt gọi LLM: tổng latency cộng dồn **2.434,3 giây** (40 phút 34 giây); chạy song song 4 worker mất khoảng **608,9 giây** (10 phút 9 giây). Latency trung bình 979 ms, median 861 ms, p90 1.359 ms (1,36 giây). Tổng token usage trả về là 1.149.555; chi phí trong usage payload của OpenRouter xấp xỉ **0,1205 USD**.

Kết quả cho thấy guard chọn lọc tránh được mức suy giảm của cách sửa toàn transcript, nhưng mức cải thiện WER nhỏ và metric BLEU-4/chrF không tăng. Không xem đây là bằng chứng LLM hiểu đúng ASL; cần một test set mới chưa dùng để điều chỉnh/chọn pipeline và người biết ASL đánh giá chất lượng ngữ nghĩa.

- [Báo cáo JSON 297 stream](../test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/llm_selective_policy_v1/report.json)
- [Dự đoán raw và sau sửa theo từng stream](../test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/llm_selective_policy_v1/predictions.csv)
- [Cache từng đoạn và phản hồi có cấu trúc](../test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/llm_selective_policy_v1/segment_edits.jsonl)
- [Script chạy lại có resume/cache](../scripts/run_selective_llm_297.py)

## Đối chứng Qwen3-32B

Kiểm tra OpenRouter ngày 2026-11-27 thấy ba provider chuẩn cho `qwen/qwen3-32b`: DeepInfra ($0,08/M input, $0,28/M output), SiliconFlow ($0,14/M input, $0,57/M output) và Tenstorrent ($0,14/M input, $0,40/M output). Giá và trạng thái endpoint có thể đổi. Lượt thử được ghim DeepInfra, tắt fallback provider; OpenRouter xác nhận DeepInfra cho 2.483/2.486 request, còn 3 request lỗi. Cấu hình Qwen non-thinking dùng temperature 0,7, top-p 0,8 và top-k 20 theo khuyến nghị model card của Qwen.

Ngưỡng được chọn riêng trên 5 clip validation: raw WER 83,2481%; ngưỡng 10% là 83,3760%, 20% và 30% là 83,5038%. Vì mọi ngưỡng đều kém raw, policy khóa cho Qwen là **KEEP**. Theo policy khóa, điểm 297 stream giữ nguyên bằng Uni-Sign raw.

Để quan sát candidate trên đủ 297 stream, báo cáo cũng lưu độ nhạy theo các ngưỡng cố định 10/20/30%. Đây là phân tích hậu nghiệm trên tập đã được xem trước, **không dùng để chọn policy cuối**:

| Qwen3-32B trên 297 stream | WER ↓ | BLEU-1 ↑ | BLEU-4 ↑ | chrF ↑ | ROUGE-L F1 ↑ | Đoạn được áp dụng |
|---|---:|---:|---:|---:|---:|---:|
| Policy validation khóa: KEEP | 87,5831% | 48,0647 | 13,3363 | 41,6794 | 32,2913% | 0 |
| Ngưỡng thăm dò 10% | 87,2694% | 48,2811 | 13,4082 | 41,5906 | 32,2653% | 577 |
| Ngưỡng thăm dò 20% | 86,9359% | 48,5606 | 13,4961 | 41,5419 | 32,3152% | 712 |
| Ngưỡng thăm dò 30% | 86,9384% | 48,5691 | 13,4959 | 41,5349 | 32,3085% | 722 |

Ở ngưỡng thăm dò 10%, 92 stream giảm lỗi, 46 tăng lỗi, 159 không đổi. So với GPT-OSS-20B dùng policy 10% trên cùng tập, Qwen có WER thấp hơn (87,2694% so với 87,3904%), nhưng chrF thấp hơn. Vì validation Qwen chọn KEEP và tập 297 đã được dùng trước, các ngưỡng 10–30% chỉ gợi ý để thiết kế validation/test mới; không đủ cơ sở để bật sửa tự động.

Theo yêu cầu so sánh trực tiếp, đã xuất riêng biến thể **Qwen3-32B + cùng guard 10% của GPT-OSS-20B**: cùng kiểm tra JSON/edit span, tên/số/lặp, độ dài và giới hạn thay đổi token. Kết quả là 577 đoạn được áp dụng, WER 87,2694%. Đây là policy thăm dò trên 297 stream; policy chính được validation Qwen khóa vẫn là KEEP.

Trong 2.486 request cho 297 stream, thời gian cộng latency từng request là **8.050,6 giây** (2 giờ 14 phút 11 giây); batch chạy đồng thời mất khoảng **1.096,8 giây** (18 phút 17 giây, bao gồm lần dừng rồi tiếp tục từ cache). Latency trung bình 3,24 giây, median 2,97 giây, p90 5,26 giây. OpenRouter báo chi phí khoảng **0,1148 USD** cho benchmark 297; validation 77 lượt khoảng 0,0040 USD.

- [Báo cáo Qwen3-32B 297 stream](../test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/qwen3_32b_selective_policy/benchmark_297_report.json)
- [Dự đoán Qwen3-32B theo stream](../test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/qwen3_32b_selective_policy/benchmark_297_predictions.csv)
- [Dự đoán Qwen3-32B cùng guard 10% của GPT-OSS](../test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/qwen3_32b_selective_policy/benchmark_297_guarded_10pct_predictions.csv)
- [Kết quả validation và policy khóa](../test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/qwen3_32b_selective_policy/validation_report.json)
- [Cache JSON từng đoạn Qwen3-32B](../test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/qwen3_32b_selective_policy/benchmark_297/segments.jsonl)
- [Script chạy validation rồi benchmark](../scripts/run_qwen3_32b_selective.py)

Tham khảo endpoint/pricing và model card: [OpenRouter Qwen3-32B](https://openrouter.ai/qwen/qwen3-32b), [model card Qwen/Qwen3-32B](https://huggingface.co/Qwen/Qwen3-32B).

## Thời gian tăng thêm theo mỗi stream

Tính từ latency đã lưu cho từng lần gọi LLM, cộng các đoạn trong cùng stream. Mỗi stream có trung bình 8,37 đoạn DGS. Pipeline DGS + Uni-Sign hiện mất trung bình 126,53 giây/stream theo log benchmark.

| Model | Nếu gọi các đoạn tuần tự: trung bình / median / p90 | Nếu gửi mọi đoạn cùng lúc: trung bình / median / p90 của request chậm nhất | Tăng so với DGS + Uni-Sign nếu tuần tự |
|---|---:|---:|---:|
| GPT-OSS-20B | 8,20 / 7,07 / 13,96 giây | 1,68 / 1,36 / 2,83 giây | khoảng 6,5% |
| Qwen3-32B | 27,11 / 24,96 / 48,03 giây | 5,45 / 5,26 / 7,51 giây | khoảng 21,4% |

Con số tuần tự là tổng latency API của các đoạn trong stream và là ước lượng nếu pipeline chờ từng request lần lượt. Cột song song là thời gian của request chậm nhất nếu gửi toàn bộ đoạn cùng lúc; đây chưa phải phép đo end-to-end và có thể tăng do hàng đợi, giới hạn đồng thời, truyền dữ liệu hoặc overhead của dịch vụ. Với policy validation đã khóa, GPT dùng sửa chọn lọc 10%; Qwen chọn KEEP nên nếu tuân theo đúng policy validation hiện tại thì không gọi LLM, tức không thêm độ trễ nhưng cũng không sửa transcript. Thí nghiệm gọi Qwen trên toàn bộ 297 vẫn được chạy để lấy candidate và đo thời gian; các ngưỡng 10–30% của Qwen chỉ là so sánh hậu nghiệm.

- [Tóm tắt so sánh hai model và độ trễ](../test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/llm_two_model_comparison/summary.json)
- [Độ trễ, số lỗi và số đoạn sửa cho từng stream](../test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/llm_two_model_comparison/per_stream_latency_and_errors.csv)

Các tệp video, checkpoint và kết quả trong `test_assets` là dữ liệu local; không đưa key API vào báo cáo.
