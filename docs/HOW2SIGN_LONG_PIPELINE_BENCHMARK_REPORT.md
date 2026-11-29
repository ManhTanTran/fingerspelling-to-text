# How2Sign-Long: đối chiếu pipeline local với paper ReSCUE

**Nguồn các số liệu paper:** Ren et al., *ReSCUE: Re-translation with Sentence Commitment for Unsegmented Long-Form Simultaneous Sign Language Translation*, arXiv v1, 2026. Các con số trong phần Table 15 là kết quả paper; kết quả local được trình bày riêng bên dưới.

**Cập nhật local:** 2026-11-26 · Pipeline: DGS How2Sign run_011 → Uni-Sign How2Sign pose-only · RTX 5060 CUDA.

## Cách paper tạo How2Sign-Long

Paper xây dựng tập test long-form bằng cách ghép lại các sentence segment liền kề, có annotation đầy đủ, từ video How2Sign gốc; tác giả nêu một số đoạn ký hiệu trong video gốc không có text annotation nên không thể đánh giá trực tiếp toàn bộ video. Phân tích raw footage cho inter-sentence gap trung bình 0,86 giây (độ lệch chuẩn 3,22 giây). Sau kiểm tra thủ công, các câu kế tiếp nhau trong ngưỡng 2 giây được ghép thành một stream; gap dài hơn thì tách. Tập test thu được có **297 stream**, dài trung bình **53,69 giây**. Paper cũng nêu 55,9% cặp câu kề nhau có gap ranh giới dưới 10 frame. [ReSCUE, mục 4 và Appendix E.1.3](https://arxiv.org/html/2610.03022v1)

## Table 15 — kết quả How2Sign-Long

Paper báo cáo các model dịch trên cùng benchmark long-form như sau. AL/LAAL tính bằng ms; BLEU và ROUGE càng cao càng tốt, còn latency và NE càng thấp càng tốt.

| Model | AL (ms) ↓ | LAAL (ms) ↓ | BLEU-1 ↑ | BLEU-2 ↑ | BLEU-3 ↑ | BLEU-4 ↑ | ROUGE-L ↑ | NE ↓ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Uni-Sign trực tiếp | 53 687 | 53 687 | 1,93 | 1,24 | 0,84 | 0,59 | 26,32 | 0,00 |
| Uni-Sign — Oracle Reference | 53 687 | 53 687 | 40,97 | 27,85 | 20,49 | 15,59 | 39,61 | 0,00 |
| ReSCUE (β=0,2; k=1) | 1.580 | 3.405 | 49,11 | 31,12 | 20,97 | 14,71 | 38,42 | 0,87 |

Đây là các hàng How2Sign-Long trong **Table 15** của paper. Uni-Sign trực tiếp được đưa vào video long-form không phân đoạn; kết quả BLEU thấp rõ rệt. ReSCUE đạt BLEU-1/2/3 cao hơn Oracle Reference, nhưng BLEU-4 và ROUGE thấp hơn Oracle một chút; vì vậy nên diễn đạt là kết quả cạnh tranh/gần Oracle theo một số metric, không phải vượt Oracle trên mọi metric. Latency AL của ReSCUE là 1,58 giây so với 53,687 giây ở hai hàng Uni-Sign. [ReSCUE, Table 15](https://arxiv.org/html/2610.03022v1)

Paper báo cáo BLEU bằng SacreBLEU và đánh giá ROUGE-L. Với các hệ thống offline, phần thiết lập paper quy đổi AL theo thời lượng mẫu video trung bình; do đó AL/LAAL của hai hàng Uni-Sign **không phải latency đo được của lượt inference local**. [ReSCUE, mục 5.1 và Table 15](https://arxiv.org/html/2610.03022v1)

### Oracle Reference có nghĩa gì?

Đây **không phải** một model có thể tự tìm ranh giới khi chạy thật. Paper cấp ranh giới câu ground-truth cho Uni-Sign, dịch từng sentence clip riêng, rồi nối các bản dịch theo thứ tự để tạo output long-form. Oracle giúp ước lượng chất lượng dịch khi Uni-Sign nhận được các đoạn câu đúng; nó bỏ qua lỗi tách câu nên là mốc tham chiếu lý tưởng, không phải kết quả triển khai. [ReSCUE, mục 5.3](https://arxiv.org/html/2610.03022v1)

## Đối chiếu với pipeline local

Pipeline local DGS → Uni-Sign chạy offline và các stream được tái dựng tại local. Hiện **chưa xác minh** các stream local có trùng chính xác danh sách 297 stream của paper, cùng thành phần câu, thứ tự ghép, khoảng im lặng và reference hay không. Vì vậy, số paper ở trên là **mốc tham khảo**, chưa phải đối chứng trực tiếp với local. Khác biệt score có thể đến từ dữ liệu stream/references hoặc cách đánh giá, không chỉ từ model.

Muốn so sánh trực tiếp, cần xác minh cùng 297 mẫu và cùng quy tắc ghép sau kiểm tra thủ công; dùng cùng transcript reference và chuẩn hóa/metric; sau đó mới đối chiếu Uni-Sign trực tiếp với hàng Uni-Sign của paper. Hàng Oracle chỉ so sánh được nếu pipeline local dùng chính ground-truth boundaries tương ứng. Không gọi output local là “Oracle” nếu boundaries được sinh tự động.

## Kết quả pipeline local

### Phạm vi và protocol

- Manifest local tái dựng **297 stream** từ annotation realigned của 184 video test How2Sign, trung bình **53,83 giây/stream**, tổng 4,44 giờ; 2.288 câu tham chiếu trong manifest. Các nhóm được tạo bằng cách ghép câu liền kề có gap không quá 2 giây và chỉ giữ nhóm có ít nhất hai câu. Có 179 video nguồn xuất hiện trong các nhóm này.
- Đây là **tái dựng tự động**, không phải danh sách 297 stream mà tác giả đã xác minh thủ công. Số lượng và thời lượng trung bình gần paper, nhưng chưa chứng minh trùng danh sách, nội dung, thứ tự hoặc khoảng nghỉ trong từng stream.
- Mỗi crop dùng timestamp annotation làm **mốc ngoài clip**. DGS vẫn phải dự đoán ranh giới câu bên trong. Vì vậy đây không phải bài test tự phát hiện điểm bắt đầu/kết thúc trên một stream nguyên bản chưa phân đoạn.
- Mỗi crop được ghi tạm thành MP4 `mp4v`; pipeline chạy offline DGS run_011 → Uni-Sign pose-only, với DGS, Uni-Sign và RTMPose đều báo CUDA.
- Đã chạy thành công đủ **297/297 stream**. Với 296 stream, giữ cấu hình spacing mặc định 2,0 giây. Stream `g0UUmEkoT1w-8-rgb_front__long_222` thất bại ở cấu hình đó nên được chạy lại riêng với spacing 1,5 giây; metric tổng hợp 297 stream bên dưới bao gồm lượt fallback này.

### Kết quả chính

| Chỉ số | Local, đủ 297 stream* |
|---|---:|
| Stream chạy thành công | **297 / 297** |
| Stream dùng cấu hình fallback | 1 (spacing 1,5 giây) |
| Câu tham chiếu trong 297 stream | 2.288 |
| Đoạn DGS dự đoán | 2.486 |
| Boundary precision / recall / F1 @tIoU 0,3 | 63,76% / 69,27% / **66,40%** |
| WER toàn transcript | **87,58%** |
| WER trên các đoạn ghép được @tIoU 0,3 | 99,41% |
| BLEU-1 / BLEU-2 / BLEU-3 / BLEU-4 | 48,06 / 29,49 / 19,37 / 13,34 |
| chrF | 41,68 |
| ROUGE-L micro F1 | 32,29% |
| Tỷ lệ xử lý | 2,23 giây xử lý / 1 giây video |
| AL / LAAL theo quy ước offline của paper | **53 834 / 53 834 ms**† |
| AL / LAAL streaming theo token stabilization | Chưa đo được; pipeline không phát hypothesis theo thời gian |
| Thời gian service inference trung bình (mean / median / P90) | 119,52 / 102,03 / 225,26 giây |
| Thời gian crop + inference trung bình (mean / median / P90) | 126,53 / 108,45 / 238,60 giây |
| NE | Chưa đo; không lưu các hypothesis trung gian |

† ReSCUE gán AL bằng độ dài trung bình của mẫu đầy đủ cho hệ thống offline; ở đây áp dụng cùng quy ước cho cả AL và LAAL, nên **53 834 ms (53,83 giây) là full-input proxy**, không phải số đo phát token live. Paper mô tả AL đồng thời dựa trên thời điểm token ổn định; muốn đo đúng streaming AL/LAAL cần ghi thời điểm các hypothesis/token được tạo và ổn định. Pipeline local chỉ trả transcript cuối sau khi xử lý xong clip nên không có dữ liệu đó. [ReSCUE, §5.1, Table 15](https://arxiv.org/html/2610.03022v1)

* Metric 297-stream bao gồm một stream dùng spacing fallback 1,5 giây; đây là kết quả đủ độ phủ, nhưng không phải một lượt chạy đồng nhất hoàn toàn với cấu hình spacing 2,0 giây. BLEU-1–4 và chrF được tính bằng SacreBLEU 2.5.1 trên transcript nối theo từng stream; BLEU-2/3 được chấm riêng với max n-gram order tương ứng, cùng tokenizer 13a, lowercase và smoothing `exp`.

Thời gian service inference tính từ lúc gọi pipeline tới khi có transcript; mean/median/P90 lần lượt là 119,52/102,03/225,26 giây trên 297 stream. Thời gian crop + inference tính thêm bước cắt MP4 của runner, lần lượt 126,53/108,45/238,60 giây; không gồm thời gian upload hay thời gian người ký trước khi clip sẵn sàng.

WER toàn transcript tính trên 40.485 từ tham chiếu: 23.801 substitution, 5.287 deletion, 6.370 insertion, tổng 35.458 edit. WER 87,58% không có nghĩa là “12,42% ý nghĩa đúng”; đây là tỷ lệ chỉnh sửa từ vựng trên reference. WER trên các đoạn ghép được cao vì đoạn dự đoán và câu tham chiếu có thể chỉ khớp một phần theo thời gian.

Boundary F1 là 70,72% @0,1; 66,40% @0,3; 45,08% @0,5. Chất lượng matching giảm rõ khi yêu cầu ranh giới chặt hơn.

### Đối chiếu số liệu

| Phương pháp | BLEU-1 | BLEU-2 | BLEU-3 | BLEU-4 | ROUGE-L | AL / LAAL |
|---|---:|---:|---:|---:|---:|---:|
| **DGS → Uni-Sign, local 297/297†** | **48,06** | **29,49** | **19,37** | **13,34** | **32,29*** | **53 834 / 53 834 ms‡** |
| Uni-Sign trực tiếp, paper Table 15 | 1,93 | 1,24 | 0,84 | 0,59 | 26,32 | 53 687 / 53 687 ms† |
| Uni-Sign Oracle Reference, paper Table 15 | 40,97 | 27,85 | 20,49 | 15,59 | 39,61 | 53 687 / 53 687 ms† |
| ReSCUE, paper Table 15 | 49,11 | 31,12 | 20,97 | 14,71 | 38,42 | 1 580 / 3 405 ms |

* Local ROUGE-L là micro LCS F1 trên token chuẩn hóa; paper báo ROUGE-L nhưng cách triển khai có thể khác. † Đủ 297 stream nhưng stream cuối dùng spacing 1,5 giây, các stream còn lại spacing 2,0 giây. ‡ Local AL/LAAL áp dụng quy ước offline của paper: thời lượng trung bình mẫu đầy đủ. Thời gian crop + inference local trung bình thực đo là 126,53 giây/stream; không đồng nhất với AL/LAAL và không phải streaming latency.

Numerically, local thấp hơn ReSCUE 1,05 BLEU-1 và 1,37 BLEU-4; ROUGE-L micro thấp hơn 6,13 điểm. Không được kết luận local kém hơn ReSCUE đúng các mức đó: manifest local được dựng tự động, crop theo outer timestamps tham chiếu, có một stream dùng spacing fallback, còn paper dùng 297 stream đã kiểm tra thủ công và ReSCUE là hệ thống streaming thật. Cấu hình BLEU local dùng SacreBLEU 2.5.1, lowercase, tokenizer 13a, smoothing `exp`; paper cũng dùng SacreBLEU nhưng chưa xác minh toàn bộ cấu hình nội bộ có trùng.

### Stream ngoại lệ và lượt chạy cuối

Với cấu hình mặc định, stream `g0UUmEkoT1w-8-rgb_front__long_222` (7,03 giây, hai câu tham chiếu) không tìm đủ điểm cắt cách nhau tối thiểu 2 giây. Đã chạy lại bằng cùng DGS checkpoint, Uni-Sign checkpoint và preprocessing, chỉ đổi spacing xuống 1,5 giây. Inference thật hoàn tất trên CUDA trong 74,29 giây xử lý (75,24 giây thực tế), tạo bốn đoạn cho hai câu. Prediction: “When a person has a birthday party, you should be happy and welcome to the birthday party. It's a very high sugar. And they're probably over two hundred. You may feel thirsty.” WER riêng của stream là 71,88%. Lượt chạy này được tính vào metric tổng hợp 297 stream; ngoại lệ tham số được giữ rõ trong `evaluation_report.json` và `predictions.jsonl`.

### Diễn giải

1. Pipeline đã chạy được toàn bộ 297 stream, nhưng WER 87,58% và matched-segment WER 99,41% cho thấy chất lượng dịch chưa đáng tin cậy.
2. Local BLEU-1 gần ReSCUE, BLEU-4 thấp hơn, nhưng protocol không tương đương. Đây chưa phải reproduction benchmark của paper và cũng chưa phải bằng chứng rằng pipeline đạt chất lượng ReSCUE.
3. Thí nghiệm này không đánh giá latency streaming, độ ổn định output (NE), hay khả năng tự tìm điểm mở/đóng stream. Tỷ lệ 2,23 giây xử lý/giây video là throughput offline, không so trực tiếp với AL/LAAL.
4. Một mẫu ngắn lộ ra điểm yếu của count prior/peak selection dưới giới hạn spacing; chỉ nới 1,5 giây cho mẫu đó không phải phương án xác nhận được cho toàn test set.

## Kết luận và bước tiếp theo

Có thể dùng kết quả này làm **báo cáo đánh giá thăm dò** cho pipeline offline DGS → Uni-Sign. Không nên gọi đây là benchmark paper tái lập, kết quả live, hay bản dịch đủ tin cậy cho người dùng cuối.

Để so sánh công bằng hơn, bước tiếp theo là chạy trên cùng 297 stream ba đối chứng local: (1) Uni-Sign trên toàn crop không có DGS; (2) Uni-Sign với ground-truth sentence boundaries; (3) DGS → Uni-Sign. Giữ cùng video crop, references và metric settings, đồng thời ghi rõ stream cuối dùng spacing fallback 1,5 giây. Như vậy mới tách được lỗi của DGS khỏi lỗi dịch của Uni-Sign. Không dùng nhãn test để chỉnh count prior hoặc boundary spacing.

## Artefacts

- Báo cáo máy sinh: [`evaluation_report.json`](../test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/evaluation_report.json)
- Dự đoán từng stream: [`predictions.jsonl`](../test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test/predictions.jsonl)
- Danh sách stream: [`rescue_how2sign_long_297_manifest.csv`](../test_assets/continuous_how2sign/continuous_how2sign_long/rescue_how2sign_long_297_manifest.csv)
- Runner: [`benchmark_rescue_297_streams.py`](../scripts/benchmark_rescue_297_streams.py)
