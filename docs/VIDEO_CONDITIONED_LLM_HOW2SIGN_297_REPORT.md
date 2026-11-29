# Thử nghiệm LLM đa phương thức trên 297 stream How2Sign

## Tóm tắt

Đã chạy Qwen3.8 Omni Flash trên các clip video tương ứng với **2.486 đoạn DGS** của bộ **297 stream How2Sign**. Mỗi request nhận clip video im lặng, bản nháp Uni-Sign của đoạn hiện tại và bản nháp liền trước/sau làm ngữ cảnh. Không gửi bản dịch tham chiếu cho model.

Đây là thử nghiệm hậu xử lý offline trên bộ dữ liệu đã được xem trong các lần thử trước; kết quả chỉ có tính thăm dò, không phải đánh giá độc lập.

## Dữ liệu và cách chạy

- Model: `qwen/qwen3.8-omni-flash` qua OpenRouter.
- Tập: 297 stream, 2.486 đoạn DGS, 179 video nguồn; 40.485 từ tham chiếu.
- Video được cắt theo frame boundary của pipeline hiện tại, bỏ âm thanh, giữ toàn khung hình, thu nhỏ chiều rộng tối đa 640 px và lấy mẫu khoảng 10 fps.
- Provider từ chối clip ngắn hơn khoảng 1 giây. Khi retry, clip dưới 1,2 giây được đệm bằng cách giữ frame cuối. Giới hạn đầu ra được tăng từ 240 lên 512 token.
- Tổng cộng 2.635 request: 2.486 lượt đầu, 148 lượt retry và 1 lượt retry cuối. Có phản hồi cho 2.485/2.486 đoạn; một đoạn bị provider chặn bởi bộ lọc nội dung và giữ nguyên draft.
- Thời gian theo đồng hồ cộng cả ba lượt: khoảng **31 phút 53 giây** (lượt đầu 29:47, retry 1:54, retry cuối 0:11).
- OpenRouter usage đã lưu: **$0.88736**. Đây là tổng usage của các phản hồi được lưu, không đảm bảo là toàn bộ tiền bị trừ: usage của 67 phản hồi bị cắt ở lượt đầu và một phản hồi JSON lỗi ở lượt retry trung gian không được script cũ lưu. Các request HTTP 400 cũng không có usage trong cache. Đối chiếu Activity/Billing của OpenRouter để biết số tiền chính xác.

## Kết quả toàn tập

WER càng thấp càng tốt; BLEU, chrF và ROUGE-L càng cao càng tốt. Các metric được tính trên cùng 297 stream.

| Cấu hình | WER ↓ | BLEU-1 ↑ | BLEU-4 ↑ | chrF ↑ | ROUGE-L F1 ↑ |
|---|---:|---:|---:|---:|---:|
| Uni-Sign baseline | 87,5831% | 48,0647 | 13,3363 | 41,6794 | 32,2913 |
| Qwen video, mọi đề xuất khác draft | **86,4542%** | **48,8279** | **13,5341** | 41,6203 | **32,4459** |
| Qwen video, guard 10% | 87,5682% | 48,0741 | 13,3494 | 41,6769 | 32,2916 |

So với baseline, áp dụng mọi đề xuất giảm WER **1,1288 điểm phần trăm**, tăng BLEU-1 **0,7632** và BLEU-4 **0,1977**, tăng ROUGE-L **0,1545**, nhưng chrF giảm **0,0591**. Đây là cải thiện nhỏ và không đồng nhất giữa metric.

Với guard heuristic 10%, WER chỉ giảm **0,0148 điểm phần trăm**; các metric còn lại gần như không đổi. Theo edit distance từng stream, cấu hình guard tốt hơn ở 4 stream, xấu hơn ở 0 và giữ nguyên ở 293.

## Hành vi model và lỗi

- Quyết định: KEEP 679, REVISE 107, UNCERTAIN 1.700 (bao gồm đoạn cuối bị provider chặn).
- 102 đề xuất khác draft được đưa vào nhánh chưa guard; 16 qua guard 10%.
- Guard loại 55 đề xuất vì đổi hơn 10% token, 31 vì độ dài ngoài khoảng cho phép; một đề xuất REVISE rỗng không được áp dụng.
- 1/2.486 đoạn cuối cùng không nhận được phản hồi do provider trả `data_inspection_failed`; draft Uni-Sign được giữ nguyên.
- Guard chỉ là heuristic kế thừa, chưa được hiệu chuẩn trên validation cho VLM. Việc guard loại hầu hết thay đổi cũng có thể loại nhầm sửa đúng.
- BLEU/WER đo mức khớp câu tham chiếu, không chứng minh mọi sửa đổi đúng nghĩa. VLM có thể suy đoán từ ngữ cảnh hoặc hallucinate.

## Kết luận tích hợp

Thử nghiệm cho thấy đầu vào video có thể giúp Qwen sửa một số bản nháp Uni-Sign, nhưng mức tăng toàn tập còn khiêm tốn và guard hiện tại gần như xóa hết mức tăng. Chưa nên tự động ghi đè bản dịch trong ứng dụng. Hướng an toàn hơn là hiển thị đề xuất video-conditioned để người dùng duyệt; cần chọn guard trên validation riêng trước khi bật tự động.

Đây là **benchmark offline**; chưa nối Qwen video vào UI/API sản phẩm và không thay đổi trọng số Uni-Sign.

## Artifact

- Kết quả máy đọc: `test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/video_llm_qwen3_8_omni/report.json`
- Kết quả từng đoạn: `test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/video_llm_qwen3_8_omni/segment_results.csv`
- Cache đầu vào/đầu ra model: `test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/video_llm_qwen3_8_omni/segment_reviews.jsonl`
- Script chạy: `scripts/run_video_conditioned_llm_297.py`
