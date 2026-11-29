# Báo cáo: Kết hợp fingerspelling với dịch ASL liên tục bằng Uni-Sign

**Ngày:** 18-11-2026
**Trạng thái:** Đề xuất kiến trúc và tổng hợp bằng chứng; chưa tích hợp Uni-Sign vào API/UI và chưa xác nhận cải thiện end-to-end.

## Tóm tắt

Hướng phù hợp là để **Uni-Sign dịch toàn bộ chuỗi ASL**, còn một nhánh fingerspelling riêng phát hiện đoạn đánh vần, nhận dạng từ/cụm chữ và giữ mốc thời gian. Hai kết quả chỉ nên hợp nhất sau khi có căn chỉnh theo thời gian và quy tắc bảo toàn câu. Không nên ghép đầu ra OpenFS vào câu Uni-Sign bằng thay từ theo độ giống ký tự: hai model có biểu diễn đầu vào, preprocessing và mục tiêu khác nhau; output của Uni-Sign cũng chưa có căn chỉnh từ–thời gian để biết candidate thuộc vị trí nào.

Pilot hiện có chưa chứng minh cách kết hợp làm kết quả tốt hơn: OpenFS đọc đúng 1/7 span fingerspelling; hai cách ghép thử nghiệm không đổi câu Uni-Sign ở cả ba video. Vì vậy, kiến trúc dưới đây là hướng nghiên cứu cần kiểm chứng, chưa phải tính năng đã hoạt động hay một kết quả benchmark.

## Số liệu Uni-Sign trên benchmark How2Sign

Đã có lượt chạy **Uni-Sign pose-only trên toàn bộ test split How2Sign**, không phải chỉ 3–4 clip pilot. Checkpoint strict-load thành công; chạy trên 2.328 pose RTMPose đã trích xuất sẵn, sinh đủ 2.328 bản dịch. Đây là benchmark in-domain theo cách đánh giá của Uni-Sign, không phải benchmark fingerspelling hay đánh giá riêng cho người ký một tay.

| Cách giải mã | BLEU-1 | BLEU-4 | ROUGE-L | Micro-WER thăm dò |
| --- | ---: | ---: | ---: | ---: |
| Uni-Sign nguyên bản, pose-only | 39,44 | 14,41 | 34,61 | 0,82351 |
| Thêm `no_repeat_ngram_size=3` | 39,94 | 14,33 | 34,61 | 0,79056 |
| `no_repeat=3` + hậu xử lý LLM | 39,84 | 14,31 | 34,57 | 0,78928 |

Paper Uni-Sign báo cáo trên How2Sign test cho checkpoint pose-only: BLEU-1 40,4, BLEU-4 14,5, ROUGE-L 34,3. Lượt chạy tại repo lệch lần lượt **−0,96**, **−0,09** và **+0,31** điểm; BLEU-4 và ROUGE-L gần kết quả paper. Điểm BLEU/ROUGE được tính bằng metric upstream của Uni-Sign. Micro-WER là phép đo phụ dùng chuẩn hóa từ ở cấp câu, không nên so trực tiếp với BLEU-4 hoặc dùng một mình để kết luận độ đúng ngữ nghĩa. Bản giải mã nguyên bản có 37/2.328 câu trùng tham chiếu hoàn toàn sau chuẩn hóa.

Benchmark chạy bằng CUDA trên RTX 5060, batch 16, beam 4, tối đa 100 token, tối đa 256 frame/mẫu và random sampling seed 42. Có 470/2.328 clip bị lấy mẫu xuống 256 frame; vòng inference mất 590,69 giây (552,85 giây GPU cộng theo batch, trung bình 0,2375 giây/clip), peak VRAM 3,10 GiB. Thử nghiệm decoder cho thấy WER giảm nhẹ nhưng BLEU-4 giảm; vì vậy giữ giải mã nguyên bản làm baseline.

**Giới hạn:** đầu vào là pose trích xuất sẵn, không phải MP4 qua preprocessing của ứng dụng; chưa chạy trong API/UI. Còn 0 video gốc khớp với 2.328 ID test ở local, nên `FEATURE_PARITY_NOT_VERIFIED` vẫn giữ nguyên. Kết quả How2Sign không chứng minh hiệu năng trên FSBoard, ChicagoFSWild, fingerspelling, hay ASL thích nghi một tay. Chi tiết và artifacts: [báo cáo E2E, Phase L8–L12](E2E_TEST_REPORT.md#phase-l8--uni-sign-pose-only-tren-full-how2sign-test--2026-11-17) và thư mục `test_assets/p8_model_benchmark/`.

## Mục tiêu và vai trò hai model

Mục tiêu sản phẩm là nhận video ASL liên tục của người ký và tạo bản tiếng Anh để người nghe hiểu. Fingerspelling thường mang thông tin từ vựng quan trọng như tên riêng, địa danh hoặc thuật ngữ; nó bổ sung cho dịch ASL chứ không thay thế việc hiểu toàn câu.

| Thành phần | Nhiệm vụ | Đầu ra cần giữ |
| --- | --- | --- |
| **Uni-Sign** | Dịch ngữ cảnh của toàn đoạn ASL liên tục sang tiếng Anh | Câu thô, model/checkpoint, thời gian inference; nếu có thì giữ token/đoạn và mốc thời gian |
| **Bộ phát hiện đoạn fingerspelling** | Tìm thời điểm người ký bắt đầu/kết thúc đánh vần và xác định tay/ROI liên quan | Các span `[start, end]`, tay/track, độ tin cậy đã hiệu chuẩn |
| **OpenFS hoặc recognizer tương thích** | Nhận dạng crop/span fingerspelling | Từ/candidate thô, các candidate thay thế, điểm tin cậy, checkpoint và preprocessing |
| **Fusion** | Dùng candidate fingerspelling để sửa đúng phần từ vựng mà không phá nghĩa câu | Câu đề xuất, các chỉnh sửa có nguồn gốc và lý do; luôn giữ câu Uni-Sign thô |
| **Review UI** | Cho người dùng xem câu và candidate không chắc chắn, sửa/xác nhận | Bản dịch cuối cùng người dùng duyệt |

Uni-Sign How2Sign là baseline dịch câu, không phải recognizer chuyên fingerspelling. Paper Uni-Sign mô tả pose/RGB và fine-tune trên các benchmark SLU; nó không chứng minh độ chính xác cho ASL đã thích nghi chỉ dùng một tay. [Paper Uni-Sign](https://arxiv.org/abs/2501.15187) · [Repository và checkpoint](https://github.com/Qiming-Huang/Uni-Sign_).

## Kiến trúc đề xuất

```mermaid
flowchart LR
    V[Video ASL] --> T[Giải mã frame và giữ timestamp]
    T --> U[Nhánh toàn câu: Uni-Sign]
    T --> D[Phát hiện span fingerspelling]
    D --> C[Crop/chuẩn hóa theo preprocessing của recognizer]
    C --> O[OpenFS hoặc recognizer fingerspelling]
    U --> F[Fusion có ràng buộc và lưu vết]
    O --> F
    D --> F
    F --> R[Review: câu + candidate + mức chắc chắn]
    R --> X[Người dùng xác nhận/chỉnh sửa]
```

### Luồng xử lý

1. Giải mã video một lần và giữ quan hệ frame–timestamp để các nhánh dùng cùng timeline.
2. Nhánh Uni-Sign nhận chuỗi đầy đủ theo đúng preprocessing của checkpoint, tạo bản dịch ngữ cảnh.
3. Nhánh phát hiện fingerspelling tạo các span có thời gian bắt đầu/kết thúc. Đây là một thành phần riêng; recognizer trên clip đã cắt không tự giải quyết bài toán phát hiện ranh giới trong video dài.
4. Với mỗi span, crop tay theo cách tương thích với recognizer đã chọn; không đưa trực tiếp feature 42D/126D của pipeline fingerspelling vào Uni-Sign. Hai feature schema không thể xem là thay thế nhau nếu chưa có adapter/train và kiểm định tương ứng.
5. Ghép candidate với câu Uni-Sign bằng span, loại từ (tên riêng/thuật ngữ), ngữ cảnh và độ tin cậy. Nếu đầu ra Uni-Sign không có word timestamps, fusion không được giả vờ biết chính xác vị trí từ; trong bản đầu, hiển thị candidate cạnh câu để người dùng duyệt.
6. Trả cả câu thô, candidate thô và câu đã đề xuất. Không ghi đè mất output gốc; mọi chỉnh sửa phải truy được về model/span.

### Chính sách fusion nên triển khai theo từng mức

- **Mức 0 — đối chứng:** chỉ hiển thị Uni-Sign. Ghi lại tỷ lệ lỗi tên riêng/thuật ngữ.
- **Mức 1 — gợi ý có nguồn:** hiển thị candidate OpenFS kèm timestamp cạnh câu, không tự thay câu. Đây là mức an toàn để kiểm tra dữ liệu và HCI.
- **Mức 2 — sửa có ràng buộc:** chỉ đề xuất thay một từ/cụm từ khi candidate khớp span, có bằng chứng đủ mạnh và ngữ cảnh không mâu thuẫn. Câu gốc vẫn được giữ để Undo.
- **Mức 3 — giải mã/fine-tune chung:** bổ sung biểu diễn fingerspelling hoặc lexical constraints vào encoder/decoder của SLT. Đây là hướng có tiềm năng tích hợp ngôn ngữ tốt hơn nhưng cần dữ liệu căn chỉnh, huấn luyện và đánh giá mới.

LLM chỉ nên là bước sửa văn bản có giới hạn, không phải thị giác recognizer. Nó chỉ nhận câu và candidate có nguồn; không gửi video. Pilot đã thử LLM ghép đầu ra, nhưng ba câu không thay đổi, nên chưa có bằng chứng rằng LLM tự nó khắc phục được lỗi nhận dạng hoặc căn chỉnh.

## Bằng chứng hiện có trong repository

Pilot [Uni-Sign + OpenFS trên ASL STEM Wiki](UNISIGN_OPENFS_FUSION_PILOT.md) sử dụng ba video và bảy span fingerspelling đã có ranh giới oracle. Đây là mẫu nhỏ, chọn có chủ đích, không phải tập test độc lập hoặc protocol benchmark chính thức.

| Kiểm tra | Kết quả pilot | Diễn giải |
| --- | --- | --- |
| OpenFS trên 7 span oracle | 1/7 exact; CER 40/52 = 76,92% | Ngay cả khi biết sẵn ranh giới span, recognition còn yếu trên mẫu này. Chưa đo được detector tự động. |
| Uni-Sign trên 3 video | Các output khác đáng kể với câu tham khảo | Không thể quy mọi lỗi cho fingerspelling; nhánh dịch toàn câu cũng chưa cho kết quả đáng tin trên mẫu này. Annotation tiếng Anh chưa được xác minh tương ứng từng dấu. |
| Thay từ theo heuristic | Không đổi câu nào trong 3 câu | Candidate sai hoặc không có căn chỉnh/vị trí phù hợp. |
| LLM fusion | Không đổi câu nào trong 3 câu | Không có bằng chứng cải thiện từ cách gọi LLM hiện tại. |
| WER pilot | 316,13% gộp ba câu | Chỉ là số khám phá trên annotation chưa xác minh; không phải điểm benchmark hay thước đo đủ về đúng nghĩa. |

**Kết luận từ pilot:** chưa tích hợp fusion tự động vào UI/extension. Kết quả không chứng minh hướng kết hợp là bất khả thi; nó chỉ cho thấy recognizer, ranh giới, dịch câu và căn chỉnh đều cần được kiểm định riêng trước khi tự động sửa transcript.

## Tình trạng triển khai hiện tại

- Backend hiện có nhánh `bigru` và adapter `openfs`; `/predict` là luồng xử lý clip fingerspelling. Trong code hiện tại, Uni-Sign chưa được nạp như model lựa chọn API.
- Uni-Sign được chạy trong script/pilot riêng; chưa có contract chung với API hoặc UI cho kết quả câu, span, timestamp và candidate.
- Checkpoint OpenFS hiện được cấu hình độc lập; việc nhận dạng span đã cắt không đồng nghĩa đã có detector fingerspelling trong video liên tục.
- Tính tương thích giữa feature/preprocessing của fingerspelling và các modality của Uni-Sign chưa được chứng minh. Giữ trạng thái `FEATURE_PARITY_NOT_VERIFIED` cho tới khi có so sánh đặc trưng cùng nguồn video và quy trình tham chiếu.
- Đánh giá trên How2Sign hoặc OpenASL không tự động đại diện cho người ký thích nghi ASL bằng một tay. Cần cohort và nhãn phù hợp với nhóm người dùng này.

## Kế hoạch kiểm chứng

### Phase 0 — Khóa baseline và phạm vi

- Cố định phiên bản Uni-Sign, checkpoint, preprocessing, tokenizer, metric và split.
- Chạy baseline Uni-Sign trên cùng clip dùng cho fusion; lưu output thô, thời gian từng giai đoạn và lỗi.
- Chọn rõ mục tiêu người dùng: ASL tự nhiên một/hai tay hay ASL đã thích nghi để dùng một tay. Không gộp hai nhóm trong kết luận.

### Phase 1 — Tạo tập video có căn chỉnh

- Lập manifest video với transcript đã được người hiểu ASL xác nhận, người ký, kiểu ký, nguồn, license và có/không fingerspelling.
- Gắn mốc đầu/cuối span fingerspelling và nhãn từ được đánh vần. Có ít nhất một tập signer-disjoint để kiểm tra khái quát hóa.
- Tách nhãn tham chiếu khỏi inference để không vô tình dùng thông tin chuẩn khi dự đoán.

### Phase 2 — Đánh giá detector span

- Đo precision/recall/F1 phát hiện fingerspelling và temporal IoU/timing error.
- Báo cáo riêng kết quả trên span oracle và span detector tự tìm để biết lỗi đến từ cắt video hay recognizer.
- Kiểm tra miss/false positive theo tốc độ ký, vị trí tay, che khuất, nền và người ký.

### Phase 3 — Đánh giá recognizer

- Chạy OpenFS trên crop oracle trước, sau đó trên crop detector.
- So checkpoint FSBoard và ChicagoFSWild bằng preprocessing riêng của mỗi checkpoint; không trộn dữ liệu hoặc feature schema.
- Báo cáo word exact match, CER, WER, top-k/uncertainty nếu recognizer cung cấp; hiệu chỉnh confidence trên validation set.

### Phase 4 — Thử fusion đối chứng

So sánh trên cùng video và transcript tham chiếu:

1. Uni-Sign đơn lẻ.
2. Uni-Sign + candidate fingerspelling chỉ hiển thị cho người dùng.
3. Fusion bằng rule có timestamp và ngưỡng đã hiệu chỉnh.
4. LLM chỉ sửa phần từ vựng được chỉ rõ, giữ nguyên câu nếu không chắc.
5. Nếu có đủ dữ liệu, fusion trong decoder hoặc fine-tune chung.

Đo semantic adequacy/content preservation bằng người đánh giá biết ASL, tỷ lệ giữ đúng tên riêng/thuật ngữ, false correction rate, BLEU-1/BLEU-4 hoặc BLEURT như chỉ số phụ, và latency end-to-end. BLEU/WER chỉ phản ánh một phần so khớp bề mặt, không thay thế đánh giá nghĩa.

### Phase 5 — Tích hợp UI/live sau khi có bằng chứng

- API trả `continuous_translation`, danh sách `fingerspelling_segments` có timestamps/candidates/confidence, `fusion_suggestion`, và raw outputs riêng.
- UI phân biệt rõ bản dịch model với candidate đánh vần; cho sửa, xác nhận và Undo.
- Trong live, chỉ phát hành câu khi cửa sổ/đoạn đủ ổn định; đo latency từ lúc ký tới lúc transcript cập nhật. Đây là dịch nối tiếp có độ trễ, không phải simultaneous ASL interpretation.
- Chỉ bật tự ghép khi ablation cho thấy giảm lỗi nội dung mà không tăng sửa sai. Nếu không đạt, giữ gợi ý có xác nhận của người dùng.

## Tiêu chí ra quyết định

Chỉ chuyển từ gợi ý sang tự động sửa khi đồng thời đạt các điều kiện sau:

1. Detector tìm được span với chất lượng lặp lại được trên signer chưa thấy.
2. OpenFS tăng độ chính xác của tên/thuật ngữ so với Uni-Sign đơn lẻ trên cùng tập held-out.
3. Fusion giữ nguyên phần còn lại của câu và không làm giảm đánh giá đúng nghĩa.
4. Confidence đã được hiệu chỉnh; candidate không chắc được đánh dấu, không tự chèn.
5. Kết quả đã thử riêng trên nhóm người dùng một tay nếu đó vẫn là đối tượng ưu tiên.

Không đặt ngưỡng số tùy ý trước khi có validation set. Định nghĩa ngưỡng dựa trên chi phí bỏ sót so với sửa sai và thử với người dùng dự kiến.

## Khuyến nghị

Tiếp tục dùng **Uni-Sign làm baseline dịch toàn câu**, phát triển **fingerspelling detector + recognizer như nhánh từ vựng riêng**, rồi thử fusion ở chế độ gợi ý trước. Không thay thế token hoặc tự ghép vào câu chỉ vì OpenFS trả ra chuỗi chữ. Pilot hiện tại chưa có kết quả chất lượng đủ để tích hợp tự động; bước tiếp theo có giá trị nhất là xây dựng tập video có transcript và span được xác minh, rồi tách lỗi detector, recognizer, Uni-Sign và fusion.

## Tài liệu tham khảo

- Li et al., [Uni-Sign: Toward Unified Sign Language Understanding at Scale](https://arxiv.org/abs/2501.15187), ICLR 2025.
- Cha et al., [OpenFS: Multi-Hand-Capable Fingerspelling Recognition](https://openaccess.thecvf.com/content/CVPR2026/papers/Cha_OpenFS_Multi-Hand-Capable_Fingerspelling_Recognition_with_Implicit_Signing-Hand_Detection_and_Frame-Wise_CVPR_2026_paper.pdf), CVPR 2026; [mã nguồn](https://github.com/JunukCha/OpenFS).
- Bragg et al., [ASL STEM Wiki: Dataset and Benchmark for Interpreting STEM Articles](https://aclanthology.org/2024.emnlp-main.801/), EMNLP 2024.
- Duarte et al., [How2Sign](https://how2sign.github.io/), dataset ASL liên tục có bản dịch tiếng Anh.
- Báo cáo pilot trong repository: [Uni-Sign + OpenFS fusion pilot](UNISIGN_OPENFS_FUSION_PILOT.md), [Uni-Sign How2Sign pilot](UNISIGN_HOW2SIGN_PILOT.md), [chiến lược model hiện tại](MODEL_STRATEGY.md).
