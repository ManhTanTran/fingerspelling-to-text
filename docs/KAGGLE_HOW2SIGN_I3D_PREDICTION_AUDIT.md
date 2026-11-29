# Kaggle How2Sign I3D — audit prediction

Ngày nhận artifacts: 2026-11-16. Các file được người dùng gửi từ `D:\Downloads`: `evaluation_report.json`, `predictions_all.csv`, `metrics (1).json`, `predictions.csv`.

## Kết quả kiểm tra

- `predictions_all.csv`: 2.331 dòng gồm 2.319 I3D + 12 pilot (4 Uni-Sign How2Sign, 4 Uni-Sign OpenASL, 4 Qwen Sign-Language-Bridge).
- `predictions.csv`: 2.319 dòng I3D. Từng cặp reference/prediction trùng thứ tự với 2.319 dòng I3D trong `predictions_all.csv`.
- `row_index` duy nhất từ 0 đến 2.321; các index bị thiếu là 812, 813, 999, khớp với ba mẫu Fairseq báo bỏ do kích thước không hợp lệ. Không có prediction/reference rỗng.
- `predictions_all.csv` ghi `split=official_test`, `feature_type=precomputed_i3d`, một checkpoint SHA-256 `605b05b31c67e6ab2d9fbbe086622dd2845845cfb540a35503fc36673b9f9ad2`; transcript lấy từ How2Sign translation TSV và chưa được chuyên gia xác minh độc lập.
- WER tính độc lập trên I3D: chuẩn hóa lowercase, giải mã HTML, bỏ/chuẩn hóa dấu câu thành khoảng trắng, rồi tách token; 39.529 lỗi từ trên 40.918 token tham chiếu = **0,9661**. Cách token hóa giữ dấu câu nhưng lowercase cho **0,9767**. Kết quả khớp với WER thăm dò khoảng 0,965 đã báo; không có exact match trong 2.319 dòng.
- `metrics (1).json`: BLEU 2,0254; reduced BLEU 0,0386; chrF 16,5139; 2.319/2.322 output; thời gian sinh 166,36 giây.
- Các pilot 4 clip tính lại theo cùng cách chuẩn hóa: Uni-Sign How2Sign 0,5556; Uni-Sign OpenASL 0,8222; Qwen Sign-Language-Bridge 0,8556. Đây là tập clip khác, không so sánh trực tiếp với test split I3D.

## Quan sát lỗi

Một số đầu ra I3D sai nghĩa rõ rệt và có cụm từ méo/lặp. Ví dụ reference `Hi!` → `Try last`; reference về aileron/điều khiển cánh → một câu dài không liên quan với chuỗi như `We'Re/`. Có các dự đoán lặp `write` nhiều lần. Điều này cho thấy lỗi không chỉ do punctuation hoặc vài mẫu rỗng.

## Gate và giới hạn

`evaluation_report.json` báo Gate 1 `READY`, Gate 2 functional E2E `NOT_RUN`, raw video count 0, feature inference count 2.319, Gate 3 `FEATURE_PARITY_NOT_VERIFIED`. Do đó đã xác nhận inference trên feature I3D công bố, chưa xác nhận pipeline MP4→feature→model của dự án hoặc tính đúng nghĩa với người ký.

## Đối chiếu raw Fairseq `.out`

File `.out` có 9.286 dòng, kích thước khoảng 1,25 MB; có 2.319 dòng mỗi loại `H-`, `T-`, `D-`, `P-` và cùng ba index thiếu 812, 813, 999.

- `T-` sau chuẩn hóa khớp reference trong `predictions.csv` ở cả 2.319/2.319 mẫu. Điều này xác nhận nhãn/reference được ghép đúng theo sample ID trong file sinh.
- `D-` là hypothesis Fairseq sau BPE decode. WER chuẩn hóa của `D-` là 39.531/40.918 = 0,96610; WER từ cột `prediction` là 39.528/40.918 = 0,96603. Chỉ 2/2.319 chuỗi khác nhau sau chuẩn hóa; chênh lệch chỉ 3 phép sửa từ. Vì vậy SentencePiece/Moses/truecase không giải thích được WER cao.
- `H-` và `D-` đã chứa output sai/lặp. Ví dụ `Hi!` → `try last`; câu về aileron bị sinh thành chuỗi rời rạc; một số câu lặp cụm nhiều lần. Lỗi đã có trước hậu xử lý cuối.
- Header `.out` in `model._name=wav2vec2`, nhưng Fairseq ghi config lệnh trước khi nạp checkpoint; sau đó nó lấy model config từ checkpoint. Vì vậy dòng này chưa chứng minh đang dùng sai kiến trúc.

## Xác nhận checkpoint và TSV → I3D feature

- Kaggle đã đọc cấu hình bên trong checkpoint: `cfg.model._name=sign2text_transformer`, `cfg.task.feats_type=i3d`. Kiến trúc và loại feature khớp với baseline I3D How2Sign 2023.
- Sáu dòng TSV được lấy mẫu trỏ đến file `.npy` cùng tên sample; tất cả có `signs_type=i3d`, dtype `float32`, kích thước chiều đặc trưng 1024. Đây là dạng đầu vào I3D mà notebook yêu cầu.
- Trong các mẫu đã kiểm tra, độ dài mảng khớp `signs_length` hoặc lệch đúng một bước. Upstream `SignFeatsDataset` đọc toàn bộ `.npy` cho I3D; `signs_offset` chỉ được dùng để cắt MediaPipe pose. README upstream mô tả các file I3D là feature theo từng câu. Vì vậy không nên áp dụng crop offset cho các file I3D này.
- Ba index bị thiếu trong output là các mẫu dài hơn giới hạn 1024: index 812 (1034 bước), 813 (1145 bước thực tế; TSV khai 1146), 999 (1045 bước). Checkpoint/config baseline đặt `max_source_positions=1024`; lệnh generate dùng cùng giới hạn và bỏ qua mẫu vượt giới hạn. Kết quả 0,9661 WER vì thế tính trên 2.319/2.322 mẫu, không bao gồm ba câu dài này.
- Các kiểm tra hiện tại không cho thấy lỗi rõ ràng ở kiến trúc, loại feature, đường dẫn file hoặc chiều đặc trưng. Chúng chưa chứng minh parity từ video thô sang I3D, và chưa xác nhận mọi dòng TSV/feature ngoài sáu mẫu được lấy mẫu.

Nguồn upstream: [README và cấu trúc dữ liệu How2Sign](https://github.com/imatge-upc/slt_how2sign_wicv2023#downloading-the-data), [SignFeatsDataset](https://github.com/imatge-upc/slt_how2sign_wicv2023/blob/wicv23/fairseq/data/sign_language/sign_features_dataset.py), [cấu hình baseline I3D](https://github.com/imatge-upc/slt_how2sign_wicv2023/blob/wicv23/examples/sign_language/config/wicv_cvpr23/i3d_best/baseline_6_3_dp03_wd_2.yaml).

Notebook hiện tự tính BLEU/rBLEU/chrF. Cần đối chiếu `.out` bằng [script phân tích upstream](https://github.com/imatge-upc/slt_how2sign_wicv2023/blob/wicv23/examples/sign_language/scripts/analyze_fairseq_generate.py): script upstream lấy reference qua task dataset, giải mã SentencePiece rồi truecase (lệnh Moses detokenize trong hàm decode đang được comment). Notebook hiện có thêm Moses detokenize trước truecase. Phần khác nhau này cần được loại trừ trước khi dùng metric để kết luận.

## Đối chiếu metric upstream và phiên bản checkpoint

- Kaggle chạy analyzer upstream trên file `.out`: BLEU 2,0081; BLEU-1/2/3/4 23,3145/9,1984/4,1516/2,0081; rBLEU 0,0393; chrF 16,5156; reduced chrF 8,1345. Khác biệt so với metric notebook rất nhỏ (BLEU 2,0254; rBLEU 0,03864; chrF 16,5139), nên hậu xử lý không giải thích được chất lượng đầu ra kém.
- Model hiện chạy là `checkpoint.best_reduced_sacrebleu_3.5401.pt`, thuộc thí nghiệm `baseline_6_3_dp03_wd`. Đây không phải checkpoint của biến thể paper dùng để báo cáo test. Bản dữ liệu công khai liệt kê cấu hình cuối `baseline_6_3_dp03_wd_2`, checkpoint `checkpoint.best_reduced_sacrebleu_2.7801.pt`, và output test tương ứng `checkpoint.best_reduced_sacrebleu_2.7801_4.out`.
- Paper báo cáo cho How2Sign test BLEU 8,03 và rBLEU 2,21. Vì vậy điểm của checkpoint hiện tại thấp hơn đáng kể; trước khi kết luận lỗi preprocessing hoặc chất lượng toàn bộ baseline, cần thử checkpoint đúng biến thể paper và đối chiếu với `.out` công khai. Paper cũng nêu I3D feature 1024D dùng trực tiếp, không cần chuẩn hóa thêm.
- Có GitHub issue upstream về việc checkpoint Dataverse khác không tái lập được output paper; issue vẫn mở và không có phản hồi tác giả. Đây là rủi ro tái lập, không phải bằng chứng rằng nguyên nhân chắc chắn nằm ở checkpoint.

Nguồn đối chiếu: [bảng metric test trong paper](https://openaccess.thecvf.com/content/CVPR2023W/WiCV/papers/Tarres_Sign_Language_Translation_from_Instructional_Videos_CVPRW_2023_paper.pdf), [cấu trúc artifact Dataverse](https://dataverse.csuc.cat/dataset.xhtml?persistentId=doi%3A10.34810%2Fdata693), [issue tái lập checkpoint](https://github.com/imatge-upc/slt_how2sign_wicv2023/issues/12).

## Bước tiếp theo

1. Thay checkpoint bằng `baseline_6_3_dp03_wd_2/ckpts/checkpoint.best_reduced_sacrebleu_2.7801.pt` (không cần tải lại dataset); giữ nguyên adapter, tokenizer và cấu hình 1024.
2. Chạy lại full test một lần, tính metric upstream, rồi so prediction theo ID với output test công khai `checkpoint.best_reduced_sacrebleu_2.7801_4.out`. Nếu output khớp gần, baseline được tái lập; nếu không, tiếp tục đối chiếu chính xác feature/checkpoint/config.
3. Gate 2 video thật vẫn `NOT_RUN`; Gate 3 vẫn `FEATURE_PARITY_NOT_VERIFIED`. Không tích hợp checkpoint làm baseline mặc định từ kết quả hiện tại.
