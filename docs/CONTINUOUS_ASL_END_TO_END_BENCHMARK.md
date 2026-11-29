# Benchmark pipeline DGS → Uni-Sign trên How2Sign

Cập nhật: 2026-11-24
Trạng thái: chạy xong pilot end-to-end trên video thật; chưa phải benchmark đầy đủ của How2Sign.

## Tóm tắt

Trên toàn bộ 5 video How2Sign đã tải local (963,1 giây, 160 câu), pipeline DGS run11 → Uni-Sign đạt WER **78,32%**. Baseline Uni-Sign xử lý nguyên từng video một lần đạt WER **97,24%**. Tích hợp giảm WER **18,92 điểm phần trăm** (432 edit từ ít hơn; giảm tương đối 19,46%) và cải thiện WER trên cả 5 clip. Dù vậy, WER 78,32% vẫn còn cao và không có nghĩa là “21,68% ý nghĩa đúng”.

Ở boundary IoU 0,3, pipeline tích hợp có precision **75,2%**, recall **49,4%**, F1 **59,6%**. Bộ này chỉ gồm năm video test được chọn theo mật độ annotation cao, không đại diện toàn How2Sign.

## Thiết lập

- Dataset: 5 video How2Sign frontal test đã có sẵn, được chọn trước theo số câu tham chiếu cao; 160 hàng annotation realigned. Tập này nhỏ và thiên về video có mật độ câu cao.
- Input: video liên tục nguyên bản; DGS run11 dự đoán số đoạn/ranh giới, Uni-Sign How2Sign pose-only dịch từng đoạn.
- Runtime: DGS, Uni-Sign, RTMPose đều chạy CUDA. Checkpoint DGS SHA-256 được khóa trong `configs/continuous_asl.json`; Uni-Sign strict-load thành công.
- Giới hạn: các video gốc lớn hơn 100 MB và dài hơn 120 giây nên được chấm bằng cùng `ContinuousAslService` trực tiếp từ đường dẫn file, đặt giới hạn benchmark 360 giây. Lượt này không đi qua giới hạn upload HTTP hoặc thao tác React UI.
- Tham chiếu tiếng Anh/timestamp là căn chỉnh câu; chúng có thể không phải ranh giới ngôn ngữ học ASL chính xác. How2Sign cũng cảnh báo clip dựa trên timestamp tiếng Anh có thể lệch với diễn đạt ASL. [Trang How2Sign](https://how2sign.github.io/)

## Kết quả phân đoạn

Ghép tham lam một-một giữa đoạn dự đoán và mốc tham chiếu theo temporal IoU.

| Temporal IoU | Khớp | Precision | Recall | F1 |
|---:|---:|---:|---:|---:|
| 0,1 | 92 / 105 | 87,6% | 57,5% | 69,4% |
| 0,3 | 79 / 105 | 75,2% | 49,4% | 59,6% |
| 0,5 | 53 / 105 | 50,5% | 33,1% | 40,0% |

Ở IoU 0,3, có **81/160** mốc tham chiếu không ghép được và **26/105** đoạn dự đoán không ghép được. Số đoạn dự đoán thấp hơn số nhãn (105 so với 160), cho thấy thiếu/gộp đoạn là vấn đề đáng ưu tiên trên cohort này. Một số mốc không ghép được cũng có thể do sai lệch timestamp, không nhất thiết chỉ do model gộp câu.

## Kết quả dịch

| Phạm vi chấm | Từ tham chiếu | S | D | I | Tổng edit | WER |
|---|---:|---:|---:|---:|---:|---:|
| Transcript ghép toàn video | 2.283 | 1.168 | 398 | 222 | 1.788 | **78,3%** |
| 79 cặp đoạn ghép ở IoU ≥ 0,3 | 1.475 | 780 | 293 | 481 | 1.554 | **105,4%** |

S/D/I lần lượt là thay từ, thiếu từ và chèn từ. Trong WER toàn transcript, substitution chiếm 65,3% số edit, deletion 22,3%, insertion 12,4%. WER trên các cặp đoạn đã ghép có thể vượt 100% và chịu ảnh hưởng của đoạn cắt chưa khớp hoàn toàn; không diễn giải con số đó thành phần trăm câu sai.

## So sánh với baseline Uni-Sign không phân đoạn

Baseline được chạy lại trên đúng 5 MP4, cùng checkpoint Uni-Sign How2Sign pose-only, RTMPose, beam size 4, giới hạn 256 frame và bộ chuẩn hóa WER. Baseline đưa toàn video vào một lần, không dùng DGS; pipeline tích hợp dùng DGS dự đoán các đoạn rồi dịch từng đoạn bằng cùng Uni-Sign.

| Hệ thống | S | D | I | Edit từ | WER | Output từ |
|---|---:|---:|---:|---:|---:|---:|
| Uni-Sign nguyên video, một lần/video | 61 | 2.159 | 0 | 2.220 | **97,24%** | 124 |
| DGS cắt đoạn → Uni-Sign | 1.168 | 398 | 222 | 1.788 | **78,32%** | 2.107 |

Pipeline tích hợp có **432 edit ít hơn**. Lợi ích chủ yếu là giảm thiếu nội dung: baseline chỉ sinh 124 từ cho 2.283 từ tham chiếu, còn pipeline tích hợp sinh khoảng 2.107 từ. Đây là cải thiện về độ bao phủ transcript; nó chưa chứng minh nội dung ASL đúng về nghĩa. Pipeline tích hợp vẫn có 1.168 từ thay sai và 398 từ bị thiếu.

| Video | WER Uni-Sign nguyên video | WER DGS → Uni-Sign | Chênh lệch WER |
|---|---:|---:|---:|
| `G3g0-BeFN3c-5` | 98,1% | 68,7% | −29,5 điểm |
| `fzOH00UZg84-5` | 98,2% | 67,3% | −30,9 điểm |
| `fzOH00UZg84-8` | 97,7% | 80,5% | −17,1 điểm |
| `G0Q6AlvH96I-2` | 96,7% | 93,1% | −3,6 điểm |
| `g2NA_eBUcH8-3` | 95,7% | 81,8% | −13,8 điểm |

**Cách hiểu:** đây là phép ablation “có cắt câu so với không cắt câu”, không phải so với kết quả benchmark chính thức của Uni-Sign. Uni-Sign được huấn luyện/đánh giá trên clip câu; đưa video dài vào một mẫu khác với cách dùng chuẩn của model và mỗi lần chỉ lấy tối đa 256 frame. Vì vậy baseline nguyên video là đối chứng cho pipeline không có segmenter, không dùng để kết luận model Uni-Sign yếu hơn trên benchmark chuẩn.

Đo thời gian baseline 649,2 giây cho 963,1 giây video (0,67×). Kết quả tích hợp trước đó mất 1.736,7 giây (1,80×); nó chạy nhiều lượt dịch hơn do có 105 đoạn. Hai thời gian này là throughput của hai cách chạy, không phải so sánh độ trễ cho cùng một số lần inference.

## BLEU và các metric văn bản khác

Các metric được tính trên cùng 5 transcript video: annotation câu ghép theo timestamp thành một reference cho mỗi video, dự đoán ghép theo thứ tự thời gian. BLEU/chrF dùng SacreBLEU 2.5.1, lowercase, BLEU tokenizer 13a; ROUGE-L là micro F1 trên token chữ/số chuẩn hóa. Đây là đánh giá transcript ở cấp video, không phải phép chấm BLEU chuẩn của toàn bộ test split How2Sign.

| Metric | Uni-Sign nguyên video | DGS → Uni-Sign | Tốt hơn |
|---|---:|---:|---|
| BLEU-1 | 0,0000019 | **55,513** | DGS → Uni-Sign |
| BLEU-4 | 0,00000017 | **16,065** | DGS → Uni-Sign |
| chrF | 3,652 | **48,046** | DGS → Uni-Sign |
| ROUGE-L micro F1 | 5,23% | **36,86%** | DGS → Uni-Sign |
| WER | 97,24% | **78,32%** | DGS → Uni-Sign |

BLEU/chrF/ROUGE-L càng cao càng tốt; WER càng thấp càng tốt. BLEU-1 đo độ trùng unigram có phạt output quá ngắn; BLEU-4 đòi hỏi khớp các chuỗi từ dài hơn. chrF đo trùng khớp n-gram ký tự; ROUGE-L F1 đo subsequence từ giữ đúng thứ tự. BLEU gần 0 của baseline chủ yếu do output rất ngắn: SacreBLEU thấy 138 token dự đoán so với 2.535 token reference và brevity penalty chỉ **2,86×10⁻⁸**. Không nên đọc con số đó thành “không có từ nào đúng”.

Các metric đều cho cùng xu hướng: DGS giúp pipeline bao phủ nội dung transcript tốt hơn baseline không cắt. Nhưng BLEU-4 16,07, ROUGE-L 36,86% và WER 78,32% vẫn cho thấy phần lớn transcript chưa khớp; các điểm này cũng không xác nhận tương đương ngữ nghĩa ASL.

## Theo video

| Video | Thời lượng | Nhãn câu | Đoạn dự đoán | Khớp @0,3 | WER transcript |
|---|---:|---:|---:|---:|---:|
| `G3g0-BeFN3c-5` | 115,5 s | 34 | 14 | 11 | 68,7% |
| `fzOH00UZg84-5` | 300,1 s | 32 | 31 | 23 | 67,3% |
| `fzOH00UZg84-8` | 232,3 s | 32 | 24 | 18 | 80,5% |
| `G0Q6AlvH96I-2` | 166,9 s | 31 | 19 | 13 | 93,1% |
| `g2NA_eBUcH8-3` | 148,3 s | 31 | 17 | 14 | 81,8% |

Tổng thời gian inference ghi nhận khoảng **1.736,7 giây** cho 963,1 giây video (trung bình **1,80 giây xử lý / 1 giây video**). DGS/MediaPipe Holistic và RTMPose đều trích pose trên toàn bộ frame.

## Diễn giải và lỗi cần cải thiện

1. **Pipeline tích hợp tốt hơn baseline không phân đoạn nhưng chưa đủ tốt:** WER giảm 18,92 điểm trên cohort; còn 78,32% WER, với 1.168 substitutions và 398 deletions. Chưa thể coi đây là bản dịch tin cậy.
2. **Bỏ sót/gộp câu:** cohort này có 55 đoạn dự đoán ít hơn số nhãn. Run11 dùng count prior dựa trên độ dài video; sai số fit trên train là MAE 4,83 câu, R² 0,284. Nên đánh giá lại selector/count prior trên validation, đặc biệt theo mật độ câu, rồi khóa cách chọn trước khi chấm test mới.
3. **Chưa tách được lỗi cắt và lỗi dịch:** WER trên 79 cặp đoạn ghép IoU≥0,3 vẫn 105,4%; cần chạy oracle-boundary ablation để xem Uni-Sign dịch ra sao khi được cấp timestamp tham chiếu.
4. **Ranh giới chưa chính xác:** F1 giảm từ 69,4% ở IoU 0,1 xuống 40,0% ở IoU 0,5; ranh giới gần đúng chưa ổn định.
5. **Đánh giá ý nghĩa:** WER không đo việc giữ đúng ý định ASL. Cần người biết ASL chấm nội dung thiết yếu/diễn đạt tương đương trên một mẫu, vì transcript How2Sign là tiếng Anh căn chỉnh và không phải chú giải ngữ nghĩa hoàn hảo.
6. **Phạm vi mẫu:** năm video đã được chọn theo số câu tham chiếu cao; không dùng pilot này để khẳng định tỷ lệ cho toàn bộ How2Sign. Run11 có kết quả boundary riêng trên 184 video/2.357 span: P 57,6%, R 60,3%, F1 58,9% tại IoU 0,3; đó là đánh giá phân đoạn, không có Uni-Sign translation end-to-end.

## Bước tiếp theo theo thứ tự

1. Chạy **oracle-boundary ablation**: dùng timestamp realigned làm segment cho chính Uni-Sign trên cùng 5 video, cùng RTMPose/preprocessing; so WER với DGS-predicted boundaries để cô lập lỗi segmenter.
2. Chỉ điều chỉnh count prior/peak selection trên validation; đánh giá lại sau khi đóng băng cấu hình. Không tune ngưỡng trên 5 video test này.
3. Sau khi biết mức trần của Uni-Sign với oracle boundaries, quyết định có cần adaptation/checkpoint khác hay chỉ sửa segmenter.
4. Sau benchmark, kiểm chứng React upload riêng. Các clip full vượt giới hạn API hiện tại 100 MB/120 giây, nên lượt benchmark này đi thẳng qua service core.

## Artifact

- Runner: `scripts/benchmark_continuous_asl_pipeline.py`
- Baseline comparison runner: `scripts/benchmark_continuous_asl_baseline.py`
- Metric scorer: `scripts/score_continuous_asl_metrics.py` (SacreBLEU 2.5.1)
- Tổng hợp: `test_assets/continuous_how2sign/continuous_pipeline_benchmark/evaluation_report.json`
- Cặp đoạn ghép: `test_assets/continuous_how2sign/continuous_pipeline_benchmark/matched_segments_iou_03.csv`
- Prediction JSON theo từng video nằm trong cùng thư mục benchmark.
- So sánh baseline: `test_assets/continuous_how2sign/continuous_baseline_benchmark/comparison_report.json`, `comparison_per_video.csv`, `baseline_transcripts.csv` và prediction JSON từng video.
