# Kế hoạch hệ thống dịch ASL từ video

Cập nhật định hướng: 2026-11-29 · Nhánh làm việc: `ui/capture-review-flow`

## Mục tiêu hiện tại

Xây dựng bản thử nghiệm dịch ASL sang tiếng Anh từ video đã ghi. Có hai quy mô đầu vào: clip ngắn chứa một câu và video dài chứa nhiều câu. Với video dài, hệ thống đề xuất ranh giới bằng DGS, dịch từng đoạn bằng Uni-Sign rồi ghép thành transcript có mốc thời gian. Người dùng xem, sửa, xác nhận và có thể trình bày văn bản đã xác nhận cho người đối diện. Webcam live và dịch trực tiếp video YouTube không thuộc phạm vi hiện tại.

Phạm vi ban đầu là ASL, không phải mọi ngôn ngữ ký hiệu. Dịch câu ASL liên tục khác với nhận dạng fingerspelling. Uni-Sign là baseline ứng viên cho ASL liên tục và xử lý đặc trưng pose của cả tay trái, tay phải, mặt và cơ thể; đây không phải bằng chứng model đã dịch tốt mọi nội dung hoặc chuyên biệt cho người chỉ ký bằng một tay. Nhóm người ký một tay sẽ được đánh giá riêng như một cohort về khả năng tiếp cận; không giả lập cohort này bằng cách xóa tay khỏi video hai tay. OpenFS chỉ là ứng viên phụ cho đoạn fingerspelling khi đã xác định đúng đoạn.

## Phạm vi và nguyên tắc

- Ưu tiên video liên tục có một người ký rõ trong khung hình và bản dịch tham khảo đã được kiểm chứng. Tập chính phản ánh ASL liên tục nói chung; nếu có đủ mẫu và người tham gia, đánh giá riêng nhóm người ký thích ứng bằng một tay, đồng thời ghi rõ đây không đại diện cho toàn bộ người dùng ASL.

- Hai kiểu video upload/quay: clip một câu và video dài nhiều câu. Luồng video dài hiện xử lý offline trên file hoàn chỉnh; giới hạn API đang là 100 MB và 120 giây. Video vượt giới hạn cần được chia lô có giữ mốc thời gian trước khi tuyên bố hỗ trợ.
- Không phát triển webcam streaming hoặc extension dịch YouTube trong phạm vi hiện tại. Các prototype cũ được giữ làm tư liệu, không phải chức năng sản phẩm đang triển khai.
- Ngôn ngữ đầu vào ASL; đầu ra model dự kiến tiếng Anh. Dịch sang tiếng Việt và đọc tiếng Việt là bước riêng cần đánh giá; hiển thị nguyên văn tiếng Anh để đối chiếu.
- Giữ output gốc. LLM chỉ đưa gợi ý có thể xem và xác nhận, không tự biến văn bản không chắc thành yêu cầu có vẻ hợp lý. Không tự phát âm nội dung chưa được người dùng xác nhận.
- Tôn trọng khác biệt cách ký, tay thuận, biểu cảm và tư thế; thiết kế và đánh giá cùng người biết ASL, có tham vấn người dùng mục tiêu. Không coi người khuyết tật vận động và người Điếc/khiếm thính là cùng một nhóm mặc định.
- Không kết luận nhận diện chính xác chỉ vì API trả text; không khẳng định hỗ trợ an toàn cho các tình huống khẩn cấp khi chưa được kiểm chứng. Không tải toàn bộ dataset, không train model mới mặc định, không commit/push khi chưa được yêu cầu.

## Bằng chứng khởi đầu

- Pilot Uni-Sign trên clip How2Sign và các pilot tiếp theo còn cho thấy lỗi nội dung; đây là kết quả thăm dò nhỏ, không đủ kết luận model phù hợp cho hội thoại thực tế hay cho người ký một tay. Xem `docs/UNISIGN_HOW2SIGN_PILOT.md` cùng các báo cáo Phase 2.
- Pilot kết hợp Uni-Sign + OpenFS trên ba video ASL STEM Wiki: OpenFS đúng 1/7 span đã cắt theo nhãn; ghép thử chưa cải thiện ba câu. Đây là pilot nhỏ, không phải benchmark chính thức hoặc live. Xem `docs/UNISIGN_OPENFS_FUSION_PILOT.md`.
- OpenFS và các prototype live/upload đã được thử trong các công việc trước; chưa xác minh Uni-Sign đã tích hợp live vào backend/UI. Không coi trạng thái prototype là hoàn thành end-to-end cho mục tiêu mới.
- `FEATURE_PARITY_NOT_VERIFIED` tiếp tục áp dụng cho preprocessing/checkpoint liên quan khi chưa có dữ liệu đối chiếu tương ứng. Không dùng dữ liệu, đầu ra hay điểm benchmark cũ làm bằng chứng một tay.

## Tiến độ các phase

| Phase | Mục tiêu | Trạng thái | Tiêu chí hoàn thành |
|---|---|---|---|
| 0 | Chốt mục tiêu, kịch bản và tiêu chí HCI | ĐANG LÀM | Cập nhật thiết kế từ phạm vi ASL một tay sang ASL liên tục nói chung; xác minh cùng người dùng ASL ở phase 1 và 6 |
| 1 | Chuẩn bị tập đánh giá ASL liên tục và cohort một tay | ĐANG LÀM | Có manifest, tham chiếu được xác minh và tập đánh giá tách người ký; cohort một tay được báo cáo riêng nếu thu thập được |
| 2 | Đánh giá model trên clip | ĐANG LÀM | Đã chạy 3 model/checkpoint trên cùng 4 clip GloSL-How2Sign: Uni-Sign How2Sign 55,6%, Uni-Sign OpenASL 82,2%, Qwen3-VL Sign-Language-Bridge 85,6% WER thăm dò. WER và exact-match chỉ là số đo phụ; tiêu chí chính là giữ đúng ý định, chủ đề và thông tin thiết yếu, cho phép diễn đạt lại. Kết quả không phải benchmark chính thức; Qwen chỉ lấy mẫu 2 FPS và dùng landmark RTMPose thay MediaPipe. Còn xác minh transcript/ranh giới với người biết ASL, split held-out và ground-truth pose |
| 3 | Dịch clip một câu và video dài | ĐANG LÀM — CHỜ KHẮC PHỤC RUNTIME | Đã thử clip thật 9,77 giây ba lần qua API; cả ba trả 503 (hai lần worker Uni-Sign thoát với `0xC0000005`; lần RTMPose CPU dừng sớm ở DGS với CUDA unknown error). Chưa có prediction, chưa thử clip dài hoặc upload từ React. |
| 4 | Dịch live webcam/YouTube | NGOÀI PHẠM VI HIỆN TẠI | Không triển khai trong kế hoạch này; chỉ xem xét lại nếu mục tiêu sản phẩm thay đổi |
| 5 | Hoàn thiện tương tác quanh transcript | CHƯA BẮT ĐẦU | Sửa/xác nhận văn bản, trình bày cho người đối diện; phản hồi hai chiều là phần mở rộng sau khi luồng video ổn định |
| 6 | Đánh giá HCI, báo cáo và demo | CHƯA BẮT ĐẦU | Báo cáo chất lượng, độ trễ, khả năng hoàn thành nhiệm vụ và giới hạn theo người dùng |

## Chi tiết và tiêu chí nghiệm thu

### Phase 0 — Kịch bản và tiêu chí

- [x] Chọn dự kiến 16 tình huống đại diện cho giao tiếp; đây là bộ kiểm thử ban đầu, không phải giới hạn chức năng.
- [x] Mô tả tình huống giao tiếp hai chiều, người dùng, ngôn ngữ đầu ra và giới hạn demo; lập câu hỏi để xác minh nhu cầu, cách ký và nhãn với người biết ASL ở phase 1 và 6.
- [x] Quy định cách đo trước khi thử: độ đúng nội dung thiết yếu, tỷ lệ hoàn thành nhiệm vụ, số lượt sửa/xác nhận, thời gian và khả năng khôi phục khi model sai. Chưa ấn định ngưỡng chấp nhận khi chưa khảo sát người dùng.
- [ ] Cập nhật tài liệu thiết kế Phase 0 theo phạm vi ASL liên tục nói chung; giữ yêu cầu người ký một tay thành nhánh đánh giá riêng, không phải điều kiện duy nhất của sản phẩm.

### Phase 1 — Dữ liệu và nhãn

- [ ] Kiểm kê các video/annotation đang có; xác định nguồn, quyền sử dụng, ngôn ngữ, người ký, khung hình và trạng thái xác minh từng clip. Video có một tay xuất hiện không tự chứng minh người ký chỉ dùng một tay.
- [ ] Tạo tập ASL liên tục đa dạng có tham chiếu được người biết ASL xác minh, nhiều người ký/chủ đề nếu có thể; tách cohort người ký bằng một tay để đo riêng và ghi rõ nếu chưa tuyển được người ký mục tiêu.
- [ ] Lưu manifest gồm nguồn, người ký ẩn danh, thời gian, nhãn, điều kiện quay, mức xác minh; tách dữ liệu phát triển và đánh giá theo người ký, tránh trùng clip và biến thể. Không lấy tập test để chọn ngưỡng.
- [ ] Cố định quy tắc chấm trước khi đo; giữ bản dịch gốc, cho phép nhiều cách diễn đạt đúng và kiểm tra các ý quan trọng nhờ người biết ASL.

### Phase 2 — So sánh model

- Điều tra sâu clip hai tay: `docs/PHASE_2_TWO_HAND_ERROR_INVESTIGATION.md`. Thay mẫu frame làm output thay đổi; zero pose vẫn sinh câu; crop giữa chưa sửa tên. Chưa định lượng nguyên nhân và cần nhãn căn chỉnh.

- Pilot đối chứng ASL hai tay, một người: `docs/PHASE_2_TWO_HAND_INTRO_PILOT.md`. Đã chạy 1 đoạn giới thiệu tự nhiên và 3 clip bài học; output còn sai/lặp, nhãn chưa đủ chấm benchmark, phase vẫn đang làm.

- Pilot ba đoạn một người, 7 giây: `docs/PHASE_2_SINGLE_SIGNER_PILOT.md`; có đoạn không lặp nhưng output chưa khớp phụ đề quan sát, chưa có nhãn để chấm chính thức.
- Đã tính WER tham khảo từ phụ đề xuất hiện: M01 94,44%, M02 157,14%; nhãn chưa căn chỉnh/kiểm chứng, E01 chưa có transcript nên không tính.

- Kết quả thử bước đầu ngày 2026-11-09: `docs/PHASE_2_ONE_HAND_SMOKE_REPORT.md`; 5 nguồn đã chạy Uni-Sign, đầu ra lặp và chưa đủ nhãn để chấm WER. Hai đoạn nhiều người chưa xác minh đúng người được chọn. Chưa hoàn thành phase.
- Điều tra lặp: `docs/PHASE_2_UNISIGN_REPETITION_INVESTIGATION.md`. Landmark M03 đã quan sát thấy nhầm người; crop và chặn lặp riêng lẻ chưa sửa được nghĩa. Cần đối chiếu nhãn, pose và giải mã trước khi chọn cấu hình.

- Pilot ba model ngày 2026-11-12: cùng bốn clip GloSL-How2Sign, Uni-Sign How2Sign 50/90 lỗi từ (WER 55,56%), Uni-Sign OpenASL 74/90 (82,22%), Qwen3-VL-2B + adapter Sign-Language-Bridge 77/90 (85,56%). Các điểm WER được giữ để tham khảo, không dùng exact-match làm tiêu chí đạt. Đọc nhanh theo ý nghĩa: Uni-Sign How2Sign giữ được chủ đề duỗi cơ ở clip Michael nhưng sai tên và thiếu ngữ cảnh; các clip còn lại đổi hoặc bỏ chủ đề. OpenASL chỉ gợi lại lờ mờ ngữ cảnh chữ/văn bản ở clip Eric, chưa giữ đúng việc chỉnh trang MySpace; các clip khác không giữ được nội dung chính. Sign-Bridge không giữ được ý chính của clip nào và lặp “Hi, my name is Tim.” trên ba clip. Prediction và điểm: test_assets/p8_model_benchmark/wer_results.json, openasl_control_results_wer_results.json, signbridge_results_wer_results.json. Đây mới là nhận xét thăm dò trên bốn clip; transcript tiếng Anh chưa được chuyên gia ASL xác nhận/căn chỉnh. Riêng Qwen dùng 2 FPS, crop/CLAHE và RTMPose overlay xấp xỉ preprocessing MediaPipe nên phép so sánh còn hạn chế. Không dùng kết quả này để kết luận khả năng ASL một tay.
- Đã tạo `notebooks/asl_continuous_model_benchmark_kaggle.ipynb`: nhận video/manifest từ Kaggle Input, lưu output vào Kaggle Working, mang theo 12 dòng pilot, hỗ trợ suy luận tùy chọn với hai checkpoint Uni-Sign pose-only, xuất WER thăm dò và biểu mẫu chấm ngữ nghĩa/HCI. Chưa chạy inference trên Kaggle; không tải dataset/checkpoint trong lượt này. Gate 1/2 chưa được xác minh bằng notebook; `FEATURE_PARITY_NOT_VERIFIED` được giữ nguyên.
- 2026-11-14: mở rộng notebook để tự dò ba thư mục How2Sign I3D/MediaPipe/TSV, kiểm tra schema và feature `(T,1024)`, tạo TSV adapter chỉ trong Kaggle Working, và thêm nhánh suy luận baseline upstream I3D một luồng. Bootstrap dùng micromamba với môi trường Python 3.8/Fairseq của repo; có thể tải riêng checkpoint 127 MB và tokenizer từ Dataverse, không tải dataset. Đây không phải SignFormer-GCN hai luồng: chưa xác minh checkpoint 2025 khớp code hai luồng. JSON/Python syntax đã kiểm tra tĩnh; chưa chạy trên Kaggle, chưa load checkpoint, chưa cập nhật điểm benchmark. Gate 2 vẫn chưa chạy và `FEATURE_PARITY_NOT_VERIFIED` giữ nguyên.
- [ ] Kiểm tra môi trường, checkpoint, giấy phép, thiết bị, preprocessing và hash của Uni-Sign; xác nhận nguồn/domain của từng checkpoint. Chạy trên tập ASL liên tục chung trước, rồi báo riêng cohort một tay khi có nhãn hợp lệ.
- [ ] Khảo sát SHuBERT: encoder, decoder dịch, trọng số downstream và tài nguyên; chỉ báo model chạy được khi có pipeline thật. ASL Citizen là baseline ký hiệu riêng nếu phạm vi nhu cầu giới hạn phù hợp.
- [ ] Đánh giá theo cùng clip: bản gốc, nội dung tham chiếu, lỗi ý định/chi tiết quan trọng, WER hoặc CER chỉ khi nhãn và protocol phù hợp, thời gian tiền xử lý và inference. Phân biệt lỗi model với lỗi nhãn và ranh giới.
- [ ] Chấm nội dung theo ý định, chủ đề và thông tin thiết yếu; cho phép diễn đạt lại, đồng thời ghi riêng bỏ sót và nội dung bịa/thêm. Kiểm tra câu sai/rỗng và tay rời khung; không tuyên bố model hỗ trợ tốt ASL liên tục hoặc ASL thích ứng một tay nếu chưa có dữ liệu tương ứng.

### Phase 3 — Clip một câu và video dài

- [ ] Xác định và hoàn thiện đường dịch clip một câu; clip How2Sign câu ngắn đã được gửi thật 3 lần nhưng chưa có output do runtime worker dừng lỗi.
- [ ] Hoàn thiện video dài: DGS đề xuất ranh giới → Uni-Sign dịch từng đoạn → ghép transcript có mốc thời gian; giữ output gốc và cho phép sửa/xác nhận. Chưa chạy clip dài vì clip ngắn chưa qua model.
- [ ] Xác nhận E2E bằng video thật qua React → API → model → transcript. Chưa hoàn tất: UI báo API Online nhưng không mở được file chooser qua browser control, chưa xác nhận UI nhận response.
- [ ] Đánh giá riêng chất lượng và thời gian cho clip một câu và video nhiều câu. Giới hạn hiện tại là 100 MB/120 giây; thiết kế chunking nếu cần nhận video dài hơn.

### Phase 4 — Live (ngoài phạm vi hiện tại)

Không triển khai capture webcam liên tục hoặc dịch transcript trực tiếp trên YouTube trong các phase hiện tại. Mã extension và prototype live cũ vẫn được giữ để tham khảo, nhưng không được tính là chức năng đã hoàn thành hoặc yêu cầu nghiệm thu.

### Phase 5 — Giao tiếp hai chiều

- [ ] Cho phép sửa, xác nhận và phát âm nội dung đã xác nhận; hỗ trợ làm lại, xóa và xem lại output gốc.
- [ ] Thiết kế phản hồi của người đối diện bằng nhập chữ hoặc giọng nói, tùy khả năng runtime; thử cả hai hướng và thể hiện rõ ngôn ngữ.
- [ ] Nếu dùng OpenFS hoặc LLM, đánh giá độc lập và so với baseline trên dữ liệu giữ lại; chỉ đề xuất khi có bằng chứng, giữ raw, không coi LLM là xác minh hình ảnh.

### Phase 6 — Nghiệm thu HCI

- [ ] Lập báo cáo chất lượng trên người ký và câu chưa dùng để chọn model: lỗi nội dung, lỗi nhận dạng, tỷ lệ hoàn thành ý định, thời gian, số lượt sửa và phản hồi người dùng; mô tả cỡ mẫu và hạn chế.
- [ ] Chạy thử upload end-to-end cho clip một câu và video dài với model thật, môi trường, checkpoint/hash và video xác định; không trình bày smoke test hay benchmark paper như chất lượng đã đạt của dự án.
- [ ] Cập nhật `docs/E2E_TEST_REPORT.md`, tài liệu chạy và kế hoạch này; nêu rõ phần đã hoàn thành, giới hạn và việc còn lại.

## Quy tắc cập nhật

Sau mỗi phase hoặc pilot, ghi ngày, thay đổi, bằng chứng/đường dẫn, điều kiện chưa đạt và bước tiếp theo. Chỉ đánh dấu `HOÀN THÀNH` khi đủ tiêu chí nghiệm thu; điều kiện bên ngoài ghi `CHỜ ĐIỀU KIỆN`. Không lưu API key hay nội dung `.env` trong báo cáo.

| Ngày | Công việc | Bằng chứng / kết quả | Tiếp theo |
|---|---|---|---|
| 2026-11-29 | Phase 3 — xác minh runtime và E2E | `docs/E2E_TEST_REPORT.md`, `docs/CONTINUOUS_ASL_PIPELINE_INTEGRATION.md`: `/health` và `/model-info` HTTP 200; clip How2Sign 9,77 giây trả 503 trong 3 lần thử. Hai lần Uni-Sign thoát `0xC0000005`; lần thứ ba (RTMPose CPU) dừng ở DGS với CUDA unknown. React upload và clip dài chưa chạy. Python 68 passed, frontend 9 passed, build passed; dependency frontend đã ghim exact. | Khôi phục GPU/runtime ổn định, lấy thêm chẩn đoán module native; chạy lại clip ngắn, rồi mới clip dài và browser E2E. Không claim độ đúng từ lần chạy lỗi. |
| 2026-11-09 | Chốt hướng ASL liên tục một tay và lập phase | Tổng hợp yêu cầu, đối chiếu hai báo cáo pilot Uni-Sign hiện có; chưa có benchmark cho người ký một tay. | Phase 0: xác định kịch bản; Phase 1: kiểm kê và tìm mẫu có nhãn. |
| 2026-11-09 | Kiểm kê dữ liệu ban đầu | Có `test_assets/p6/how2sign_annotations.csv`, video How2Sign và manifest `test_assets/video_style_benchmark/manifest.csv`; mẫu FSBoard hiện có thuộc fingerspelling. Chưa xác minh clip nào thể hiện ASL liên tục do người chỉ sử dụng một tay, chưa xem lại quyền hoặc nhãn từng clip. | Rà từng nguồn và tìm mẫu phù hợp; không dùng các clip hiện có làm test một tay khi chưa xác minh. |
| 2026-11-09 | Mở rộng phạm vi giao tiếp | Người dùng xác định mục tiêu là giao tiếp hai chiều trên nhiều chủ đề giữa người ký ASL một tay và người không biết ASL; nhu cầu sinh hoạt là một nhóm kịch bản. | Lập bộ tình huống đa dạng để đánh giá; không giới hạn hệ thống vào danh sách câu mẫu. |
| 2026-11-09 | Phase 0 — hoàn thành thiết kế ban đầu | `docs/PHASE_0_ASL_ONE_HAND_HCI.md`: 16 tình huống, luồng hai chiều, quy tắc chấm và câu hỏi tham vấn. Chưa có đánh giá người dùng hay nhãn ASL được xác minh; các câu là ý tham khảo. | Phase 1: kiểm kê nguồn, tìm mẫu ASL một tay có nhãn và xác minh cùng người biết ASL. |
| 2026-11-09 | Phase 1 — đang làm | `docs/PHASE_1_ONE_HAND_DATA_REPORT.md` và `docs/phase1_candidate_manifest.csv`: 7 clip local đối chứng, 1 playlist ứng viên; kiểm tra 7 đường dẫn tồn tại. Không có clip ASL liên tục một tay được xác minh hoặc tập held-out; không tải video hay chạy model. | Xem và kiểm chứng các đoạn ứng viên, quyền sử dụng, nhãn với người biết ASL; tách theo người ký trước khi đánh giá. |
| 2026-11-09 | Phase 1 — kiểm tra trực tiếp playlist | Quan sát video Melmira `hq54I4C4KaM`: tại 19:58 và 20:00 có một người cử động một bàn tay; cánh tay còn lại vẫn hiện diện. Video có phụ đề tiếng Anh và đổi người; ảnh tại 07:59 và 11:59 có hai tay. Đã ghi ứng viên cụ thể vào manifest và báo cáo; chưa xác minh transcript, nhãn hay quyền dùng làm benchmark. | Xem liên tục đoạn ứng viên và kiểm chứng nội dung cùng người biết ASL; xác minh quyền sử dụng và thu thập đủ người ký để tách tập. |
| 2026-11-09 | Phase 1 — đối chiếu 6 clip pilot | `docs/PHASE_1_REVIEW_ONE_HAND_VIDEOS.md`: 8 frame mỗi clip; 5 clip có hai tay cùng trong vùng ký ở một số frame, một clip tên riêng chỉ thấy một tay trong frame mẫu. Video Melmira là ứng viên ASL một tay; transcript mở được, chưa được đối chiếu câu/nhãn. Chưa tìm được bộ test ASL một tay có nhãn và quyền rõ cho nhiều người ký. | Giữ mục tiêu nghiên cứu, đánh giá model ASL trên dữ liệu có nhãn và tách riêng nhánh một tay; nếu không có dữ liệu phù hợp trước hạn, cân nhắc phương án dự phòng được ghi trong báo cáo. |
| 2026-11-09 | Phase 1 — tìm thêm video và nhãn toàn video | `docs/PHASE_1_ONE_HAND_VIDEO_SOURCES.md`: 4 tập Melmira có cùng khách mời ứng viên và phụ đề, 1 video 258 của người ký khác chưa có transcript đầy đủ. Mỗi tập có nhiều người; 4 tập không phải 4 người ký độc lập. Quan sát theo mốc, chưa chứng minh toàn bộ clip một tay; chưa đạt mục tiêu 10 video có nhãn phù hợp. | Tiếp tục tìm nguồn độc lập, đối chiếu transcript với người ký và quyền dùng; thử model từng lượt khi nguồn và nội dung phù hợp. |
| 2026-11-13 | Mở rộng phạm vi sang giao tiếp ASL liên tục nói chung | Người dùng chốt mục tiêu hỗ trợ giao tiếp giữa người sử dụng ASL và người không biết ASL. Uni-Sign được giữ là baseline ứng viên đa dụng cho ASL liên tục; người ký bằng một tay là cohort đánh giá riêng. Pose có đặc trưng hai tay, mặt và cơ thể nhưng chưa có bằng chứng cho thấy model chuyên biệt hoặc đã đạt chất lượng với ASL thích ứng một tay. | Cập nhật thiết kế Phase 0; xác minh nhãn và đánh giá semantic trên tập tách signer; hoàn thiện luồng clip trước rồi mới xác minh live. |

---

# Kế hoạch live fingerspelling trước đây — lưu để tham khảo

Phần dưới ghi lại kế hoạch cũ và kết quả thực nghiệm theo fingerspelling. Định hướng video-only ngày 2026-11-28 ở đầu file thay thế phần này làm kế hoạch hiện tại; không xem trạng thái cũ là kết quả nghiệm thu mục tiêu mới.

Cập nhật: 2026-11-07 · Nhánh làm việc: `ui/capture-review-flow`

## Hướng triển khai đã chọn

Xây dựng live fingerspelling ASL: người dùng bấm Bắt đầu một lần, hệ thống nhận video liên tục, hiển thị bản nháp đang thay đổi và tự thêm phần đã ổn định vào văn bản. Người dùng có thể sửa, Undo, Clear và Dừng bất kỳ lúc nào. Không cần bấm dừng từng từ hoặc từng khoảng 5 giây.

Phạm vi là đọc chuỗi chữ đánh vần bằng ngón tay. Chưa cam kết dịch câu ASL tự nhiên. Một video có cả ký hiệu từ vựng ASL và fingerspelling cần bước phát hiện vùng fingerspelling; không đưa toàn bộ ký hiệu từ vựng vào model đọc chữ rồi coi đó là bản dịch.

- OpenFS vẫn là họ model chính theo `docs/MODEL_STRATEGY.md`. Đánh giá riêng checkpoint FSBoard và ChicagoFSWild theo đúng preprocessing của mỗi model.
- Với prototype live tiếp theo, chốt **MediaPipe Hands toàn khung hình → OpenFS FSBoard 42D**; giữ Holistic làm đối chứng. Cấu hình đã thử là Hands complexity 1, static-image cho từng frame; tracking mode cần được đánh giá riêng. Đây là lựa chọn phát triển, chưa tích hợp vào API/UI và chưa chứng minh feature parity.
- BiGRU-CTC 126D giữ vai trò baseline so sánh. Kiến trúc hai chiều hiện tại cần ngữ cảnh tương lai trong buffer; không coi việc chia clip thành cửa sổ là đã có model causal streaming.
- MiCT-RANet là ứng viên thử nghiệm cho live vì có app webcam, checkpoint công khai và pipeline nhận chữ theo chuyển động. Chỉ đổi model mặc định sau khi có kết quả so sánh cùng dữ liệu.
- LLM sửa chính tả có giới hạn sau khi nhận dạng ổn định. Luôn giữ output gốc và phần sửa; không dùng LLM làm bằng chứng model nhìn đúng cử chỉ.
- Luồng upload/quay clip là task riêng, tiếp tục xử lý video hoàn chỉnh và dùng làm đối chứng với live.

## Luồng đích

`YouTube extension / webcam → buffer video theo thời gian → preprocessing đúng model → giả thuyết có mốc thời gian → bản nháp có thể sửa → xác định phần ổn định / ranh giới → LLM tùy chọn → tự ghép vào câu → người dùng sửa hoặc Undo`

Buffer có giới hạn, giữ phần ngữ cảnh chồng lấn cần thiết. Cửa sổ kỹ thuật phục vụ tính toán; không mặc định coi mép cửa sổ là ranh giới từ. Hệ thống tự vận hành, nhưng kết quả vẫn được ghi rõ là bản nháp chưa xác minh.

## Cách cập nhật tiến độ

File này là nơi theo dõi tổng thể cho hướng live. Các spec cũ trong `specs/001-youtube-fingerspelling-captions/` và `specs/002-live-camera-translation/` mô tả các prototype trước; phải cập nhật chúng khi triển khai thay đổi liên quan.

Trạng thái hợp lệ: `CHƯA BẮT ĐẦU`, `ĐANG LÀM`, `CHỜ ĐIỀU KIỆN`, `HOÀN THÀNH`.

Sau mỗi phase:

1. Đối chiếu toàn bộ tiêu chí nghiệm thu; chỉ đánh dấu hoàn thành khi có bằng chứng thực tế.
2. Cập nhật bảng tiến độ, ngày, kết quả, các hạn chế và phase tiếp theo ngay trong file này.
3. Ghi lệnh chạy, cấu hình, checkpoint/hash, tập clip và báo cáo kiểm thử có thể chạy lại. Không lưu API key hoặc nội dung `.env`.
4. Thêm một dòng vào nhật ký ở cuối file. Nếu phase chỉ xong một phần, giữ trạng thái đang làm và liệt kê phần thiếu.
5. Nếu thay đổi lựa chọn model hoặc hành vi tự ghép câu, cập nhật `docs/MODEL_STRATEGY.md` và spec tương ứng trong cùng đợt triển khai.

## Trạng thái ban đầu

| Phase | Nội dung | Trạng thái | Điều kiện còn thiếu |
|---|---|---|---|
| 0 | Khóa baseline và dữ liệu đánh giá | CHƯA BẮT ĐẦU | Manifest video có nhãn và kết quả chạy lại |
| 1 | Runtime và phiên capture ổn định | ĐANG LÀM | Kiểm chứng capture → API trực tiếp trong trình duyệt |
| 2 | So sánh recognizer cho live | CHƯA BẮT ĐẦU | Benchmark OpenFS, BiGRU và MiCT trên cùng video |
| 3 | Giải mã liên tục và tự chốt phần ổn định | CHƯA BẮT ĐẦU | Căn chỉnh thời gian, chống lặp và xử lý ranh giới |
| 4 | LLM và quyền sửa của người dùng | ĐANG LÀM | Dịch vụ đã có; cần xác minh chính sách sửa và thứ tự ghép |
| 5 | Hoàn thiện extension và tab Live | ĐANG LÀM | Prototype đã có; cần tích hợp pipeline mới và kiểm thử thật |
| 6 | Nghiệm thu E2E và quyết định model mặc định | CHƯA BẮT ĐẦU | Bộ kết quả chất lượng, độ trễ và kiểm thử phiên dài |

Bằng chứng đã ghi nhận trong phiên trước, chưa chạy lại ở lần lập kế hoạch này: Python 59 passed, frontend 2 passed, build thành công; API đã xử lý video thật. Thử bốn cửa sổ trên clip alphabet trả `hal31`, `a`, `3iga21`, `21 abcx`, khoảng 3,2–3,7 giây xử lý/cửa sổ. Đây là smoke test, không có nhãn từng cửa sổ để chấm CER/WER. Chưa xác minh E2E capture extension trong trình duyệt. Không đánh dấu toàn hệ thống hoàn thành từ các kết quả này.

## Phase 0 — Baseline và bộ đánh giá

- [ ] Lập manifest cho các clip có nhãn được phép sử dụng: nguồn, người ký, FPS, thời lượng, đoạn bắt đầu/kết thúc và transcript nguyên bản.
- [ ] Chia nhóm: một tay gần camera giống FSBoard; fingerspelling tự nhiên giống ChicagoFSWild; tutorial có giữ chữ lâu; video có nền chuyển động hoặc tay thứ hai; video trộn ASL tự nhiên và fingerspelling.
- [ ] Tách tập dùng chỉnh thuật toán và tập đánh giá giữ lại theo người ký/nguồn. Không dùng tập đánh giá giữ lại để chọn ngưỡng từng lần chạy.
- [ ] Mục tiêu pilot tối thiểu 20 đoạn fingerspelling có nhãn từ ít nhất 5 người ký; ghi rõ nếu chưa đủ, không coi pilot là benchmark chuẩn.
- [ ] Chạy toàn clip và cửa sổ hiện tại với cùng model; ghi CER, WER, exact match, raw output và latency. Quy định normalization trước khi chấm, lưu cả nhãn gốc.
- [ ] Khóa cấu hình, phiên bản preprocessing và hash checkpoint. Giữ `FEATURE_PARITY_NOT_VERIFIED` khi chưa có dữ liệu đối chiếu tương ứng.

Nghiệm thu: có manifest và lệnh chạy lại được, bảng baseline theo nhóm video, phân biệt lỗi ranh giới/cửa sổ với lỗi nhận dạng trên cả clip. Chỉ tải một tập mẫu nhỏ có mục đích, không tải toàn dataset.

## Phase 1 — Runtime và capture

- [ ] Xác minh `/health`, `/model-info`, checkpoint và các model thực sự khả dụng. Model không load được phải hiển thị lý do và không được chọn như đang sẵn sàng.
- [ ] Chạy backend bằng `.venv-p4` từ đường dẫn ASCII đã dùng ổn định (`D:\Work\fsboard-p4`) nếu MediaPipe còn lỗi đường dẫn Unicode.
- [ ] Xác minh quyền tab, Bắt đầu, Dừng, đóng panel, đổi video và mất kết nối trên trình duyệt đích; ghi phiên bản Chrome/Edge đã thử.
- [ ] Giữ timestamp nguồn, session ID và sequence ID xuyên suốt capture → request → response. Xử lý seek, pause và chuyển video bằng cách vô hiệu hóa ngữ cảnh không còn phù hợp.
- [ ] Giới hạn bộ nhớ, request và hàng đợi. Khi quá tải, báo phần bị bỏ qua; không âm thầm ghép các đoạn không liên tục.
- [ ] Dừng/Clear hủy công việc cũ phù hợp; response đến trễ không được làm sống lại nội dung đã xóa hoặc phiên cũ.

Nghiệm thu: một phiên capture thật liên tục ít nhất 5 phút, không HTTP 500, không rò phiên, không tăng hàng đợi vô hạn; có log và cách tái hiện lỗi nếu gặp.

## Phase 2 — Chọn recognizer live bằng bằng chứng

- [ ] Khôi phục runtime OpenFS, đánh giá riêng FSBoard và ChicagoFSWild; xác minh representation 42D đúng release, không đưa features BiGRU 126D vào OpenFS.
- [ ] Chạy BiGRU làm đối chứng, giữ nguyên preprocessing/checkpoint đã khóa ở Phase 0.
- [ ] Chuẩn bị MiCT-RANet theo app webcam/config được repo khuyến nghị. Dùng RGB/optical flow của chính repo; xác minh giấy phép và checkpoint trước khi tích hợp.
- [ ] Đo cùng bộ video và cùng điều kiện: CER/WER, thời gian preprocessing, inference, tổng thời gian và lỗi theo nhóm. Ghi thiết bị CPU/GPU thực tế.
- [ ] Đánh giá khả năng xử lý buffer từng model: logits/alignment/timestamp có lấy được không, phụ thuộc ngữ cảnh tương lai ra sao, tốc độ xử lý có theo kịp stream không.
- [ ] Ghi quyết định model live, domain hỗ trợ và lý do. Không tự router theo số tay xuất hiện khi chưa có bằng chứng held-out tốt hơn model cố định.

Nghiệm thu: có bảng so sánh tái lập được và một model/cấu hình được chọn cho Phase 3. Nếu chưa model nào đáp ứng chất lượng, ghi hạn chế và chọn cấu hình tốt nhất làm thử nghiệm; chưa bật tự chốt rộng rãi. Chỉ lập kế hoạch fine-tune khi có bằng chứng lỗi theo domain; không train mới trong phase này.

## Phase 3 — Giải mã liên tục và ranh giới tự động

- [ ] Thay điều kiện hai chuỗi toàn cửa sổ giống hệt nhau bằng căn chỉnh trên cùng dòng thời gian. Ưu tiên logits/alignment nếu model cung cấp; nếu chỉ có text, đánh giá phép ghép giả thuyết riêng trước khi dùng tự động.
- [ ] Duy trì hai phần: nội dung đã chốt và bản nháp còn sửa. Tính lại buffer đang hoạt động khi nhận thêm ngữ cảnh, chỉ chốt phần thực sự đủ ổn định.
- [ ] Căn chỉnh vùng chồng lấn để tránh phát lại chữ; bảo toàn chữ lặp hợp lệ như `ll`, `oo`. Không xóa mọi ký tự/từ giống nhau chỉ vì trùng với kết quả trước.
- [ ] Kết hợp tín hiệu chuyển động tay, blank/độ ổn định output nếu có và khoảng không ký để đề xuất endpoint. Khoảng dừng hoặc ít chuyển động không mặc định là hết từ: người ký có thể đang giữ một chữ.
- [ ] Có ngưỡng thời gian tối đa để giới hạn buffer; chạm giới hạn phải giữ ngữ cảnh chồng lấn, không coi đó là dấu chấm hay hết từ.
- [ ] Xử lý chữ cuối khi Dừng bằng flush buffer; output rỗng, lỗi request hoặc vùng không fingerspelling không tạo chữ mới.
- [ ] Với BiGRU hai chiều, ghi rõ đây là tái giải mã buffer có lookahead. Nếu muốn causal streaming, cần một thay đổi model/huấn luyện riêng sau benchmark.

Nghiệm thu: replay video có nhãn theo đúng tốc độ nguồn; kiểm thử từ băng qua mép cửa sổ, chữ lặp, giữ chữ lâu, khoảng nghỉ giữa chữ, tay rời khung, seek/pause. Báo CER/WER so với baseline, số lần ghép thừa/thiếu, số lần sửa bản nháp và độ trễ chốt. Chỉ bật tự chốt khi kết quả held-out chứng minh cải thiện phù hợp với phạm vi đã công bố.

## Phase 4 — LLM sửa có giới hạn và tự ghép câu

- [ ] Chỉ gửi văn bản sau khi phần nhận dạng tương ứng ổn định; video tiếp tục được xử lý local.
- [ ] Cho phép LLM giữ nguyên hoặc từ chối sửa; không ép biến mọi chuỗi vô nghĩa thành từ hợp lý. Có ngữ cảnh gần, giới hạn thay đổi và giữ nguyên tên/mã/số khi không đủ bằng chứng.
- [ ] Lưu liên kết raw text → đề xuất → text đã ghép, model LLM và thời gian xử lý. Không trình bày độ tự tin do LLM tự khai là confidence nhận dạng đã hiệu chuẩn.
- [ ] Request LLM lỗi/timeout phải có fallback được hiển thị; không ghép hai lần, đảo thứ tự hoặc ghi đè phần người dùng đã sửa. Đo cả tác hại khi tự ghép output raw sai.
- [ ] Undo hoàn tác một lần ghép hoàn chỉnh, gồm sửa LLM; Clear vô hiệu hóa cả inference và correction đang chờ.
- [ ] Đo CER/WER trước/sau LLM cùng tỷ lệ sửa đúng thành sai trên tập giữ lại.

Nghiệm thu: LLM không làm chất lượng held-out kém đi theo tiêu chí đã khóa, không tạo thêm câu ngoài bằng chứng nhận dạng; có thể tắt correction độc lập. Nếu chưa đạt, để gợi ý cho người dùng duyệt thay vì tự áp dụng.

## Phase 5 — Extension và tab Live

- [ ] Ưu tiên extension YouTube làm nguồn live kiểm chứng đầu tiên; sau đó dùng chung chính sách buffer/commit với webcam trong React.
- [ ] Bắt đầu một lần → tự nhận dạng → tự ghép phần đã ổn định; không bắt người dùng xác nhận từng cửa sổ.
- [ ] Hiển thị bản nháp hiện tại, lịch sử đã ghép, model đang dùng, tình trạng API và độ trễ. Phân biệt raw output với sửa LLM khi xem chi tiết.
- [ ] Cho phép Edit, Undo, Clear, Dừng và khởi động lại; ghi rõ khi đã bỏ qua đoạn video vì quá tải hoặc mất kết nối.
- [ ] Đồng bộ spec/quickstart và `docs/MODEL_STRATEGY.md`: bỏ quy tắc tự thêm mọi output không rỗng khi triển khai chính sách ổn định mới.

Nghiệm thu: đi hết luồng trên YouTube thật và webcam thật; kiểm chứng văn bản thật từ API, xử lý permission/API lỗi và các thao tác sửa. Không dùng mock để kết luận real E2E đạt.

## Phase 6 — Nghiệm thu và báo cáo

- [ ] Chạy tập giữ lại với full-clip, live raw và live + LLM, tách riêng từng checkpoint.
- [ ] Báo CER/WER, exact match, insertion/deletion, tỷ lệ không có output, số lần tự chốt sai và lỗi theo nhóm video.
- [ ] Đo thời gian từ cử chỉ đến bản nháp đầu tiên, từ kết thúc từ đến chốt, tổng latency p50/p95 và tỷ lệ xử lý so với thời lượng video. Phân biệt thời gian capture chờ đủ ngữ cảnh với thời gian backend.
- [ ] Mục tiêu kỹ thuật ban đầu: xử lý theo kịp tốc độ nguồn và p95 thời gian kết thúc từ → chốt ≤ 3 giây. Đây là mục tiêu cần đo, chưa phải khả năng đã đạt; thay đổi mục tiêu phải được ghi lý do trước lượt đánh giá tiếp theo.
- [ ] Chạy phiên liên tục ít nhất 10 phút, có pause/seek/reconnect và thử Undo/Clear khi đang có request.
- [ ] Chạy kiểm thử Python/frontend/build phù hợp với phần thay đổi; ghi rõ phần đã kiểm chứng tự động và phần kiểm chứng thủ công.
- [ ] Cập nhật `docs/E2E_TEST_REPORT.md`: Runtime Ready, Functional End-to-End, Feature Compatibility là ba gate độc lập. Pipeline chạy ra text không tự làm gate chất lượng hoặc feature compatibility đạt.

Nghiệm thu: có báo cáo, cấu hình chạy lại, danh sách lỗi còn tồn tại và hướng dẫn video phù hợp. Nếu chưa đạt mục tiêu chất lượng/latency, chỉ phát hành phạm vi thử nghiệm đã chứng minh; không gắn nhãn live translator hoàn chỉnh.

## Nguồn kỹ thuật

- [OpenFS](https://github.com/JunukCha/OpenFS): họ recognizer chính và hợp đồng preprocessing.
- [MiCT-RANet](https://github.com/fmahoudeau/MiCT-RANet-ASL-FingerSpelling): ứng viên nhận dạng webcam, cấu hình frame buffer và chữ chuyển tiếp; số liệu README phải được kiểm tra lại trên dữ liệu dự án.
- [Towards Online CSLR — paper](https://arxiv.org/abs/2401.05336), [code](https://github.com/FangyunWei/SLRT/tree/main/Online): tham khảo xử lý online và loại kết quả nền/lặp; checkpoint gloss không thay trực tiếp model fingerspelling.
- [ReSCUE — paper](https://arxiv.org/abs/2610.03022), [code](https://github.com/Tabiiiqwq/ReSCUE): tham khảo tái giải mã bản nháp và chốt phần ổn định; không mặc định checkpoint dịch câu dùng được để đọc chữ ASL.

## Nhật ký hoàn thành phase

| Ngày | Phase / công việc | Kết quả và bằng chứng | Bước tiếp theo |
|---|---|---|---|
| 2026-11-07 | Lập kế hoạch | Đã đọc model strategy, hai spec hiện có và code cửa sổ/ổn định trong extension. Tạo kế hoạch; chưa có phase kỹ thuật nào được nghiệm thu ở lần này. | Phase 0: khóa manifest/baseline; Phase 1: kiểm chứng runtime/capture thật. |
| 2026-11-07 | Demo Phase 1, 3 và 5 — đang làm | Live Lab phát lại clip FSBoard `jose mullen` bằng Edge headless và API thật BiGRU CPU: snapshot 0–2,0s `lj` (26×126, 46% tay, 6695 ms); 0–7,1s `ljose lmulen` (164×126, 84%, 8880 ms). Output chưa ổn định nên không tự chốt đuôi. Build thành công; 6 frontend tests đạt. `/health` chỉ có BiGRU; OpenFS chưa nạp do MediaPipe thiếu `solutions`. Chưa kiểm chứng webcam, extension, CER/WER held-out hay LLM. | Khắc phục runtime OpenFS tương thích; benchmark và kiểm chứng capture extension thật. Chưa phase nào đủ tiêu chí hoàn thành. |
| 2026-11-07 | Nạp OpenFS FSBoard — đang làm | Dùng môi trường có sẵn `test_assets/model_tests/openfs/.venv` (MediaPipe 0.10.9), `PYTHONPATH=D:\Work\fsboard-p4\src`, backend port 8017; `/health` báo `bigru`, `openfs`. Clip MP4 có nhãn `jose mullen` trả `jose l mullen`, 151×42, 71,56% frame tay, 48,12s trên RTX 5060; trích landmarks 47,96s, model 126 ms. Clip WebM live có metadata frame không đáng tin: snapshot đầu báo tỷ lệ tay 2400%, UI giờ báo không hợp lệ. Build và 6 tests frontend đạt. | Sửa kiểm đếm frame/duration WebM trước khi dùng metric; tối ưu trích landmarks và benchmark held-out. Chưa xác minh extension/LLM; chưa hoàn thành phase. |
| 2026-11-07 | Phát lại OpenFS qua Live Lab — đang làm | Edge headless và API thật trả hai snapshot 0–2,0s `971-177-4857` (24×42, 30,6s) và 0–2,8s `7757 co road 3005` (40×42, 7,8s); hai output sai so với nhãn `jose mullen`. Metadata WebM cho tỷ lệ tay không hợp lệ; không chốt bản nháp. Video độ phân giải lớn làm replay headless tiến chậm và chưa có snapshot hoàn chỉnh trong lượt 80 giây. | Kiểm tra timestamp/frame WebM và replay ở tốc độ nguồn; tối ưu xử lý ảnh rồi thử lại cùng nhãn, trước khi đánh giá auto-commit. |
| 2026-11-07 | Metadata và kích thước video — đang làm | Đếm WebM theo frame và timestamp; canvas Live Lab xử lý hướng hình, mặc định cạnh dài 720. MP4 gốc `jose l mullen` 48,12 s; MP4 720/1080 cùng output 17,54/20,75 s; WebM 720 `jose mullen` 18,87 s. Replay canvas 720 `jose lulen` ~18,06 s. Landmarks 720 MP4/WebM: 169 frame tay phải chung, khoảng cách XY trung bình 3,68 px. Xem `docs/OPENFS_VIDEO_LIVE_COMPARISON.md`; 61 Python, 6 frontend tests và build đạt. | Đánh giá nhiều clip giữ lại; tối ưu thêm để theo kịp live. Chưa kiểm thử webcam/extension và chưa hoàn thành phase. |
| 2026-11-07 | Pilot cache landmarks — đang làm | Một lượt trích 211 frame so với 569 lượt khi tính lại bốn prefix; tổng 23,14 s so với 53,87 s, output trùng cả bốn mốc, output cuối `jose mullen`. Đây là replay offline một clip, chưa theo kịp video, chưa tích hợp API. Xem `docs/OPENFS_LANDMARK_CACHE_PILOT.md`. | Đánh giá thêm clip, FPS/detector và độ trễ; xây dựng luồng stateful thực và kiểm thử end-to-end trước khi nghiệm thu. |
| 2026-11-07 | Pilot vùng tay — đang làm | Bốn clip FSBoard: Hands toàn ảnh 3,81–7,31s, ROI 1,5× 4,66–10,37s, ROI 2,5× 4,18–10,46s; Holistic 14,73–22,01s. Hands toàn ảnh nhanh nhất cả bốn lượt; ROI 2,5× đổi sai một chữ số. Có khác biệt phát hiện/gán tay; chưa áp dụng mặc định. Xem `docs/OPENFS_HAND_ROI_PILOT.md`. | Thử Hands tracking mode, đo p50/p95, video ngoài phân phối và nhiều clip, đánh giá an toàn tái tìm tay cùng feature parity trước khi tích hợp. |
| 2026-11-07 | Quyết định hướng live | Người dùng chọn Hands toàn khung làm detector ưu tiên cho prototype OpenFS FSBoard. Kết quả pilot và hạn chế được giữ nguyên; chưa thay pipeline đang chạy. | Tích hợp theo cấu hình đã thử, giữ Holistic đối chứng; kiểm thử hand selection, mất tay, feature compatibility, tốc độ và video có nhãn trước khi xác nhận phase. |
| 2026-11-07 | Pilot text dài và LLM — đang làm | Năm clip FSBoard riêng: Hands + OpenFS đúng 4/5 sau chuẩn hóa thường, thiếu dấu cách ở `modestoca`; postprocessor hiện tại không sửa được trường hợp đó. Prompt thử nghiệm 1024 token sửa đúng dấu cách cho chuỗi ghép 5 clip (không phải câu tự nhiên). Video ghép 3 người 18,23s chạy một lượt: raw CER 50%, LLM CER 52,17%, output chạm giới hạn 32 ký tự. Xem `docs/OPENFS_HANDS_LLM_LONG_PILOT.md`. | Thu/tìm câu fingerspelling liên tục có nhãn thật; đo ranh giới tự động và các lỗi LLM. Chưa tích hợp Hands/LLM thử nghiệm vào live, chưa hoàn thành phase. |
| 2026-11-07 | Pilot ASL giới thiệu bản thân — đang làm | Một clip How2Sign test có annotation tiếng Anh giới thiệu Karen Lange. Hands toàn khung + OpenFS trả `/karenlangeco/laraphaticalbog` sau 27,69s; LLM hiện tại `unavailable`, prompt thử nghiệm tách chữ không khôi phục bản dịch. Không chấm CER/WER vì annotation là bản dịch ASL toàn câu, không phải nhãn fingerspelling. Xem `docs/SELF_INTRO_ASL_PILOT.md`. | Thu/tìm video một người đánh vần trọn câu có transcript để đo đúng task; ASL tự nhiên cần model/nhãn riêng và bước phát hiện fingerspelling. |
| 2026-11-07 | Thử tốc độ 0,5× và 0,25× — đang làm | Cùng video Karen, ba bản đều 293 frame; OpenFS trả `/karenlangeco/laraphaticalbog`, `/karenlangeco/laraticatblag`, `/karenlangeco/larathicatbog`. LLM hiện tại giữ raw; prompt thử nghiệm tách chữ nhưng không khôi phục câu. Phát chậm bằng timestamp không bổ sung frame; không chấm CER/WER với nhãn dịch ASL cả câu. Xem `docs/SELF_INTRO_ASL_PILOT.md`. | Đánh giá model ASL tự nhiên và nhận dạng fingerspelling theo đúng task, hoặc tìm câu fingerspelling có nhãn thực. |
| 2026-11-07 | Ba clip ASL tự giới thiệu — đang làm | How2Sign test: Eric White `truoc 611`, Michael Quebec `8274 chess`, Sylvia Russell `bboh ylvul 51`; LLM hiện tại giữ nguyên. Metadata file và annotation khớp 24 FPS. Kiểm tra lại clip Karen: annotation thực tế 30 FPS, khớp file 30 FPS; báo cáo trước nói 23,976 là nhầm. Annotation dịch câu chưa xác minh theo từng động tác; không chấm CER/WER. Xem `docs/SELF_INTRO_ASL_PILOT.md`. | Tách bài toán nhận dạng ASL tự nhiên khỏi đánh vần; thử model phù hợp và nguồn có nhãn fingerspelling theo thời gian. |
| 2026-11-07 | So sánh detector trên ba clip ASL — đang làm | Cùng checkpoint FSBoard, thử thêm Holistic, ROI 1,5× và 2,5×, so với Hands toàn ảnh lượt trước; output và thời gian ở `docs/ASL_INTRO_DETECTOR_COMPARISON.md`. Không phương án nào được xác minh dịch đúng câu; thiếu nhãn fingerspelling theo thời gian nên không chấm CER/WER. LLM đa số giữ raw, một trường hợp tự sửa chính tả. | Dùng mẫu đánh vần có nhãn để so sánh detector; nếu cần dịch ASL tự nhiên, nghiên cứu model task phù hợp. Chưa hoàn thành phase. |
| 2026-11-07 | Pilot Uni-Sign How2Sign — đang làm | Checkpoint pose-only strict-load trên RTX 5060; thử ba clip giới thiệu How2Sign: câu sinh có dạng tự giới thiệu nhưng tên hoặc chủ đề sai so với annotation ở cả ba clip. Pose GPU 10,91–11,91 s, model 2,08–4,96 s/clip; cần cộng thời gian nạp cold 11–13 s/process. Xem `docs/UNISIGN_HOW2SIGN_PILOT.md`. | Dùng clip/nhãn được xác minh, test ngoài How2Sign, đo kỹ tên riêng và nội dung; nghiên cứu kết hợp OpenFS. Chưa tích hợp live/UI, chưa hoàn thành phase. |
| 2026-11-07 | Pilot fusion Uni-Sign + OpenFS — chưa đạt | ASL STEM Wiki: 3 video đã xem trước, 7 span oracle; Hands + OpenFS FSBoard đúng 1/7, CER 40/52 = 76,92%; Uni-Sign lệch câu tham khảo. Ghép bảo thủ và LLM giữ nguyên cả 3 câu; WER khám phá 316,13% không phải điểm benchmark chính thức. Không chạy detection tự động/live. Xem `docs/UNISIGN_OPENFS_FUSION_PILOT.md`; 64 Python tests passed. | Chưa tích hợp. Cần model/đặc trưng tốt hơn trên dữ liệu ngoài miền, detector ranh giới và đánh giá trên nhiều video có nhãn trước khi thử live. |
| 2026-11-12 | Phase 2 — đối chứng transcript, pose và OpenASL | Bốn clip GloSL-How2Sign, 701 frame, RTM phát hiện người liên tục; overlay kiểm tra được. Cùng pose cache: How2Sign strict-load WER micro 55,6%; OpenASL strict-load 82,2%. Karen: full/uniform/seed/decoder đổi câu nhưng tốt nhất vẫn WER 68%; 64 frame kém hơn. Labels chưa chuyên gia xác nhận, split held-out chưa biết, không có GT pose. Xem `docs/PHASE_2_LABELED_CLIP_CONTROLS.md` và JSON trong `test_assets/p7/how2sign_control/`. | Giữ phase 2 đang làm. Xác nhận annotation và ranh giới với người biết ASL; chuẩn bị held-out nhiều người ký, tách người ký/split và audit pose trước khi chốt baseline. Không kết luận hỗ trợ one-hand từ bộ này. |

| 2026-11-14 | Phase 2 — mở rộng Kaggle notebook cho How2Sign I3D | `notebooks/asl_continuous_model_benchmark_kaggle.ipynb`: tự dò input, kiểm tra TSV/feature, adapter không sao chép dataset, và runner cho checkpoint upstream I3D 2023; không nhầm với SignFormer-GCN hai luồng. JSON và AST Python hợp lệ. Chưa chạy Kaggle hoặc inference. | Người dùng gắn How2Sign Input, bật Internet và các cờ; chạy smoke test rồi full test. Nếu muốn SignFormer-GCN 2025, cần checkpoint khớp implementation hai luồng; giữ Gate 2 chưa chạy và `FEATURE_PARITY_NOT_VERIFIED`. |
| 2026-11-14 | Sửa bootstrap Kaggle sau lỗi MediaPipe pin cũ | Kaggle không tìm thấy `mediapipe==0.8.10.1` trong upstream `environment.yml`. Notebook hiện tạo env YAML tạm, bỏ đúng pin này cho nhánh I3D đã trích sẵn, giữ các dependency còn lại và xóa env tạo dở trong `/kaggle/working` khi chạy lại. JSON/AST đã kiểm tra tĩnh; chưa chạy lại trên Kaggle nên chưa xác nhận bootstrap hay inference thành công. | Cập nhật/chạy lại notebook trong Kaggle với Internet bật, smoke test 8 mẫu trước; nếu phát sinh lỗi dependency tiếp theo thì ghi nhận nguyên log. Gate 2 chưa chạy; `FEATURE_PARITY_NOT_VERIFIED` giữ nguyên. |
| 2026-11-15 | Làm rõ thông báo manifest trong Kaggle | Notebook báo 0 video trong manifest vì chưa có MP4 cho nhánh Uni-Sign. Đã sửa thông báo để chỉ rõ nhánh I3D dùng TSV + feature `.npy` và không phụ thuộc manifest MP4. Chưa có log kết quả I3D sau khi bật công tắc; inference vẫn cần xác minh trên Kaggle. | Nếu mục tiêu là benchmark bộ feature đã gắn, bật ba cờ I3D/runtime/download và chạy 8 mẫu; nếu muốn Uni-Sign, gắn video MP4 cùng manifest riêng. Gate 2 chưa chạy; `FEATURE_PARITY_NOT_VERIFIED` giữ nguyên. |

| 2026-11-15 | Chẩn đoán lỗi Fairseq Cython/NumPy | Log inference cho thấy 2.322 mẫu được đọc; lỗi đầu là NumPy C-API chưa khởi tạo trong hai extension Cython upstream. Bản vá nguồn đã thêm `np.import_array()`. Lượt build lại bằng toàn bộ `setup.py` vướng CUDA toolkit 13.0/PyTorch 11.5 dù chỉ cần extension CPU. Notebook nay dùng helper riêng để biên dịch hai extension Cython, bỏ qua kiểm tra CUDA của PyTorch, rồi xác nhận import. Chưa chạy inference thành công trên Kaggle. | Cập nhật notebook và chạy I3D smoke test với `SLT_MAX_TEST_SAMPLES=8`, `SLT_BATCH_SIZE=2`. Xác nhận dòng kiểm tra NumPy/Fairseq extensions rồi kiểm tra prediction. Gate 2 chưa hoàn thành; `FEATURE_PARITY_NOT_VERIFIED` giữ nguyên. |
| 2026-11-16 | Audit raw output How2Sign I3D | `docs/KAGGLE_HOW2SIGN_I3D_PREDICTION_AUDIT.md`: `.out` có H/T/D/P đủ 2.319 mẫu, index thiếu 812/813/999. T- khớp CSV reference 2.319/2.319. D- WER 0,96610; CSV WER 0,96603; chỉ 2 hypothesis khác nhau sau chuẩn hóa, nên hậu xử lý không giải thích lỗi chính. H-/D- đã chứa câu sai/lặp. Header `model._name=wav2vec2` được log trước khi checkpoint nạp nên chưa chứng minh kiến trúc sai; config upstream kỳ vọng `sign2text_transformer`. | Đọc `cfg.model._name`/`cfg.task.feats_type` từ checkpoint và audit TSV↔feature path/offset cho vài sample. Gate 2 video E2E chưa chạy; Gate 3 `FEATURE_PARITY_NOT_VERIFIED`. |
| 2026-11-16 | Xác nhận checkpoint và TSV → I3D | Kaggle báo `sign2text_transformer` + `i3d`; 6 mẫu TSV trỏ đúng file I3D per-sentence, float32, chiều 1024; upstream I3D loader nạp toàn bộ `.npy`, không crop theo offset. Ba mẫu bị bỏ có 1034/1145/1045 bước, vượt giới hạn 1024 của config baseline; metric WER tính trên 2.319/2.322. Chi tiết và nguồn upstream tại `docs/KAGGLE_HOW2SIGN_I3D_PREDICTION_AUDIT.md`. | Không chạy lại inference. Đối chiếu decoder/metric notebook với script upstream trên `.out` hiện có; nếu metric khớp thì đánh giá chất lượng checkpoint, nếu không thì sửa decode/reference. Gate 2 video E2E chưa chạy; Gate 3 `FEATURE_PARITY_NOT_VERIFIED`. |
| 2026-11-16 | Đối chiếu analyzer upstream và checkpoint paper | Analyzer upstream cho BLEU 2,0081/rBLEU 0,0393/chrF 16,5156, gần metric notebook. Checkpoint đang chạy `3.5401` thuộc `baseline_6_3_dp03_wd`; paper dùng `baseline_6_3_dp03_wd_2`, checkpoint `2.7801`, test output `2.7801_4.out`. Paper test BLEU/rBLEU là 8,03/2,21. Issue #12 cũng ghi nhận khó tái lập output paper từ checkpoint công khai. | Thử đúng checkpoint `2.7801` trên cùng feature/test split, đối chiếu `.out` công khai; chỉ điều tra preprocessing tiếp nếu vẫn lệch. Gate 2 video E2E chưa chạy; Gate 3 `FEATURE_PARITY_NOT_VERIFIED`. |
| 2026-11-16 | Phase L0 — artifacts How2Sign I3D local | Đã tải checkpoint paper `2.7801` (126.824.967 B; MD5 khớp; SHA-256 `33e18f3a…`), `test.zip` (572.646.623 B; MD5 Dataverse khớp `ce7d…`; SHA-256 `60c595b7…`; CRC ZIP đạt, 2.328 `.npy`), TSV, tokenizer `.model`/dictionary `.txt`, blacklist và official `.out` vào `test_assets/how2sign_i3d_local/`. 2.328 ID trong TSV khớp chính xác 2.328 tên feature trong archive; official `.out` có 2.325 mẫu, thiếu đúng 3 clip dài hơn 1.024 frame. Dataverse API metadata của TSV ghi 577.471 B/MD5 `18a84…`, trong khi endpoint tải trả lặp lại 577.586 B/MD5 `df4d…`; ghi nhận sai khác nguồn này, nhưng mapping ID/file đầy đủ và 2.314/2.325 target khớp sau lowercase. Chỉ tải test split. | Phase L1: strict-load/checkpoint và đo inference một mẫu CPU; GPU RTX 5060 không dùng được với PyTorch 1.11 do sm_120 chưa được hỗ trợ. |

| 2026-11-16 | Phase L1 — WSL Fairseq local | Python 3.8.18/PyTorch 1.11.0/Fairseq 0.12.2. Checkpoint strict-load và CPU generate một mẫu thành công; `CUDA_VISIBLE_DEVICES=` cùng `pin_memory=False` trong clone upstream tạm tránh pin-memory thread bị treo do Torch thấy RTX 5060 sm_120. Cold start 5,15 s; thời gian generate nội bộ 0,1 s. Feature `(163,1024)` float32, metadata length 164. GPU không chạy được với build Torch này. Local H-0 khác official `.out` H-0 dù T-0 là `hi!`; chưa xác nhận output parity. Log ở `test_assets/how2sign_i3d_local/outputs/phase_l1_cpu_one_sample.log`. | Phase L2: kiểm tra 8 mẫu, ID/feature/length/official reference và so output; giữ `FEATURE_PARITY_NOT_VERIFIED`. |

| 2026-11-16 | Phase L2 — smoke 8 mẫu How2Sign I3D | 8/8 feature float32 `(T,1024)` và ID/reference được đọc; CPU inference tạo đủ 8 hypothesis, không lỗi runtime; T- khớp TSV 8/8 nhưng H- khớp official `.out` 0/8. Cold run khoảng 5,17 s; log inference khoảng 0,7 s. Đây là smoke test, không phải đánh giá chất lượng. Log/manifest: `test_assets/how2sign_i3d_local/outputs/phase_l2_smoke_8.log` và `phase_l2_manifest_8.tsv`. | Phase L3: chạy toàn bộ test bằng batch 32 theo Taskfile upstream, so theo sample ID và ghi riêng 3 mẫu quá giới hạn 1.024. |

| 2026-11-16 | Phase L3 — How2Sign I3D full test, CPU | Chạy cấu hình upstream batch 32 trên 2.328 feature; sinh 2.325/2.328 câu, bỏ đúng 3 mẫu dài hơn 1.024. Thời gian Fairseq 105,4 s; tổng 116,94 s. BLEU 2,0055; reduced BLEU 0,0771; chrF 16,9283; micro-WER thăm dò 0,9850. Chỉ 46/2.325 hypothesis khớp chính xác `.out` công khai; local T- khớp TSV 2.314/2.325. Chạy batch 2 và 32 cho cùng 2.325 câu decoded giống hệt nhau, vậy batch size không giải thích chênh lệch với `.out`. Official `.out` được chấm lại cùng script: BLEU 8,0542, rBLEU 2,4034, chrF 26,5119, WER 0,9359. Có 1.144/2.328 feature length khác TSV `signs_length`; cần điều tra thêm, chưa kết luận đây là nguyên nhân. Metric là phép đo thăm dò trên nhãn hiện có; không phải xác nhận ngữ nghĩa bởi người biết ASL. Chi tiết ở `docs/E2E_TEST_REPORT.md`; output/CSV/JSON/log trong `test_assets/how2sign_i3d_local/outputs/`. | Không tích hợp checkpoint vào app lúc này. Điều tra khả năng tái lập output công khai (nguồn TSV/reference, decoder/ensemble/checkpoint và feature length), sau đó mới cân nhắc so thêm Uni-Sign; giữ `FEATURE_PARITY_NOT_VERIFIED`. |

| 2026-11-17 | Phase L6 — PyTorch mới và Fairseq GPU smoke | PyTorch 2.15.0+cu132 standalone nhận RTX 5060/sm_120; runtime Fairseq tương thích dùng Python 3.10.22 + PyTorch 2.7.1+cu128 + Fairseq 0.12.2. GPU sinh 8/8 hypothesis, decoded text giống CPU 8/8; public .out vẫn khớp 0/8. App .venv-p4 giữ nguyên 2.14.1+cpu; chưa chạy full GPU split. Báo cáo/log tại docs/E2E_TEST_REPORT.md và test_assets/how2sign_i3d_local/outputs/phase_l2_gpu_torch271_smoke_8.*. | Không tích hợp checkpoint. Nếu tiếp tục, yêu cầu provenance/lệnh tạo public .out hoặc đối chiếu thêm cấu hình upstream; giữ FEATURE_PARITY_NOT_VERIFIED. |

| 2026-11-17 | Phase L7 — How2Sign I3D full test trên RTX 5060 | Checkpoint CVPR WiCV 2023, tập in-domain How2Sign test, 2.328 feature rows → 2.325 output (3 mẫu >1.024 bước bị bỏ). GPU 33,1 s generate / 46,85 s tổng; decoded text trùng CPU 2.325/2.325 và public .out 46/2.325. Metric giữ như CPU vì text giống hệt: BLEU 2,0055; rBLEU 0,0771; chrF 16,9283; micro-WER thăm dò 0,9850. Report docs/E2E_TEST_REPORT.md; log/output test_assets/how2sign_i3d_local/outputs/phase_l3_gpu_torch271_generate_batch32.*. Checkpoint/public output có vấn đề provenance đã được nêu trong upstream issue #12, nên không quy toàn bộ sai khác cho model. | Dùng kết quả như phép đo thăm dò cho đúng checkpoint; không tích hợp hay so ngang model khác nếu chưa có benchmark/checkpoint tương thích và parity được giải quyết. |

Mẫu dòng mới: `YYYY-MM-DD | Phase N | Kết quả, đường dẫn báo cáo, lệnh và cấu hình, giới hạn còn lại | Phase tiếp theo / điều kiện cần giải quyết`.

## Kế hoạch riêng — chạy benchmark How2Sign I3D trên máy local

**Mục tiêu:** tái chạy baseline dịch liên tục How2Sign I3D trong WSL2 bằng checkpoint cuối của paper, rồi so đầu ra với file `.out` công khai. Đây là benchmark trên feature I3D đã trích sẵn, không phải luồng MP4 → feature → model và không thay thế đánh giá bởi người biết ASL.

**Tình trạng ban đầu (2026-11-16):** WSL2 Ubuntu 24.04 nhận RTX 5060 8 GB; ổ D còn khoảng 352 GB. Python mặc định trong WSL là 3.12; cần môi trường Fairseq riêng tương thích với code upstream. Trong repo hiện chỉ có `checkpoints/bigru_ctc_motion_best.pt`; chưa có checkpoint How2Sign hoặc feature test. Lượt Kaggle trước dùng checkpoint `3.5401`; lượt local sẽ dùng checkpoint cuối `2.7801` thuộc `baseline_6_3_dp03_wd_2`.

### Phase L0 — Chuẩn bị artifact tối thiểu (hoàn tất, có ghi chú checksum TSV)

- [x] Tải checkpoint `final_models/baseline_6_3_dp03_wd_2/ckpts/checkpoint.best_reduced_sacrebleu_2.7801.pt` (~120,9 MB).
- [x] Tải riêng `data/how2sign/i3d_features/test.zip` (~546,1 MB), test TSV/tab, tokenizer `cvpr23.train.how2sign.unigram7000_lowercased.model`/dictionary `.txt` và blacklist từ repo upstream.
- [x] Tải thêm `checkpoint.best_reduced_sacrebleu_2.7801_4.out` (~1,2 MB) để so đầu ra chuẩn.
- [x] Lưu vào `test_assets/how2sign_i3d_local/`; không tải train/val hoặc toàn bộ dataset.
- [x] Kiểm tra kích thước, SHA-256 và cấu trúc file trước khi giải nén/chạy. `test.zip` MD5/CRC khớp; checkpoint/tokenizer/dictionary/official `.out` khớp MD5 API. **Ngoại lệ:** nội dung TSV tải từ endpoint không khớp size/MD5 metadata; giữ bản endpoint, vì 2.328 ID và tên feature khớp archive, official `.out` khớp 2.314/2.325 target sau lowercase. Không kết luận rằng checksum TSV đã được xác minh.

**Điều kiện qua phase:** đủ các file tối thiểu, checkpoint và archive đọc được, test TSV trỏ tới đúng feature. Trang Dataverse có thể yêu cầu hoàn tất kiểm tra bot trong trình duyệt; không tự động vượt CAPTCHA.

### Phase L1 — Dựng runtime và đối chiếu GPU/CPU (hoàn tất — CPU; GPU không tương thích)

- [x] Dùng WSL2 tạo môi trường riêng theo runtime Fairseq upstream; không cài đè `.venv-p4` hoặc môi trường OpenFS. Môi trường: Python 3.8.18, PyTorch 1.11.0, Fairseq 0.12.2.
- [x] Ghi lại phiên bản Python, PyTorch, Fairseq và trạng thái nhận GPU RTX 5060. GPU xuất hiện trong `nvidia-smi`, nhưng Torch 1.11 chỉ hỗ trợ tối đa sm_86; RTX 5060 sm_120 không chạy kernel CUDA.
- [x] Strict-load checkpoint bằng Fairseq và chạy một mẫu trên CPU. Tắt CUDA discovery (`CUDA_VISIBLE_DEVICES=`) và `pin_memory` trong clone upstream tạm để tránh DataLoader bị kẹt khi driver thấy GPU không tương thích. Cold start 5,15 giây; log Fairseq báo inference 0,1 giây cho 1 mẫu (163×1024 float32).
- [x] Không thể đối chiếu CPU/GPU vì GPU không chạy được. Ghi nhận local output H-0 khác official `.out` H-0; cần kiểm tra parity/config ở Phase L2.

**Kết quả:** checkpoint strict-load thành công với `model._name=sign2text_transformer`, `task.feats_type=i3d`; CPU được chọn cho Phase L2/L3. Đầu ra một mẫu là bản dò, chưa phải metric hay bằng chứng nhận dạng đúng. Không huấn luyện model.

### Phase L2 — Smoke inference

- [x] Chọn 8 mẫu test, xác minh feature float32 có chiều `(T, 1024)` và ID/reference khớp TSV.
- [x] Chạy inference bằng cấu hình upstream, batch nhỏ; lưu log và manifest cục bộ.
- [x] Kiểm tra không có lỗi dữ liệu/tokenizer và xác nhận prediction được ghi cho 8/8 mẫu; H- khớp official 0/8.

**Kết quả:** smoke test kỹ thuật hoàn tất; không đồng nghĩa parity hay nhận dạng đạt. Chi tiết trong nhật ký phase L2.

### Phase L3 — Chạy toàn bộ test split và đối chiếu

- [x] Chạy toàn bộ test split theo cấu hình upstream batch 32, giữ checkpoint/config/tokenizer; chạy thêm batch 2 để đối chiếu tính ổn định output.
- [x] Ghi số mẫu đầu vào/đầu ra, mẫu bị bỏ, thiết bị và thời gian: 2.328 → 2.325 trên CPU; bỏ 3 mẫu quá 1.024; 105,4 s Fairseq, 116,94 s tổng.
- [x] Tính BLEU, reduced BLEU/rBLEU, chrF và WER; lưu JSON/CSV.
- [x] So prediction theo sample ID với `.out` công khai. 46/2.325 hypothesis khớp; text batch 2/32 giống nhau 2.325/2.325. Chênh lệch với official vẫn chưa được giải thích.

**Kết quả:** inference và phép đối chiếu kỹ thuật đã chạy hết; tái lập output benchmark **chưa đạt**. Metric chỉ tính trên 2.325 mẫu có output, không gọi đây là kết quả trên đủ 2.328 mẫu.

### Phase L4 — Báo cáo và quyết định model tiếp theo

- [x] Ghi kết quả thực tế vào `docs/E2E_TEST_REPORT.md` và nhật ký `plan.md`.
- [x] Giữ `FEATURE_PARITY_NOT_VERIFIED`: lượt này dùng I3D feature công bố, chưa chạy video thô → I3D và output không tái lập `.out` công khai.
- [x] Quyết định chưa tích hợp checkpoint I3D vào app; ưu tiên điều tra parity trước. Sau đó có thể so Uni-Sign How2Sign riêng với checkpoint pose-only và dữ liệu tương thích; không dùng checkpoint I3D thay cho model pose.

### Phase L5 — Audit parity với output công khai (hoàn tất; nguyên nhân chưa xác định)

- [x] **Nguồn checkpoint/cấu hình:** Dataverse mô tả file checkpoint `2.7801.pt` là cùng file với `checkpoint_best.pt`; cả hai có cùng kích thước 126.824.967 B và MD5 `170282598901610b40b29a606352976e`. API đặt `.out` trong đúng thư mục experiment/test; hậu tố `_4` không được metadata giải thích. README/Taskfile upstream khớp beam 5, seed 48151623, batch 32, max source/target 1.024, max tokens 16.000, SentencePiece và SacreBLEU tokenizer 13a. Environment upstream pin Python 3.8, PyTorch 1.11, CUDA toolkit 11.5; lượt local dùng cùng Python/PyTorch nhưng CPU do RTX 5060 sm_120 không được hỗ trợ bởi Torch đó.
- [x] **Đối chiếu mẫu:** local và public `.out` có cùng 2.325 sample index, cùng thiếu ba mẫu quá giới hạn. T-line khớp chính xác 2.314/2.325; 11 dòng khác là cách mã hóa dấu ngoặc/`<unk>`. H/D hypothesis text chỉ khớp 46/2.325. Tuy vậy điểm H của từng mẫu chỉ khác trung vị `3,58e-7`, p95 `1,01e-6`, tối đa `5,39e-6`; local batch 2 và 32 cho decoded text giống 2.325/2.325. `.out` không có S-line nên không thể so trực tiếp tensor nguồn từ log đó.
- [x] **Độ dài/ranh giới feature:** mã `SignFeatsDataset.__getitem__` của upstream đọc nguyên `.npy` cho I3D và không áp dụng `signs_offset`/`signs_length` để cắt; `signs_length` dùng cho lọc theo giới hạn. Có 1.144/2.328 actual T khác TSV (chủ yếu ±1); nhưng cả TSV lẫn mảng đều đánh dấu đúng cùng ba mẫu vượt 1.024 và không có trường hợp qua/ngược ngưỡng. Do đó sai khác độ dài không giải thích chênh lệch hypothesis hiện thấy.
- [x] **Kết luận:** chưa tái lập public output. Fairseq footer: local BLEU 2,12, public BLEU 8,48; custom cùng-script metrics và hypothesis exact match cũng lệch rõ. Runtime/GPU hoặc nguồn tạo `_4.out` vẫn là giả thuyết chưa xác minh, không khẳng định nguyên nhân. Không tích hợp checkpoint; giữ `FEATURE_PARITY_NOT_VERIFIED`.

**Bước sau nếu tiếp tục:** tạo môi trường GPU cô lập tương thích RTX 5060, chạy trước 8 mẫu bằng đúng checkpoint/decoder và đối chiếu text cùng score; chỉ chạy full split nếu smoke cho thấy có thể tái lập. Nếu vẫn khác, giữ kết quả là “not reproduced” và yêu cầu log/cấu hình tạo `.out` từ upstream trước khi dùng nó làm chuẩn.

**Ranh giới công việc:** chỉ inference/đánh giá; không train, không thay preprocessing/model của sản phẩm, không tải train/val, không commit hoặc push.

**Nguồn:** [Dataverse How2Sign I3D và checkpoint](https://dataverse.csuc.cat/dataset.xhtml?persistentId=doi%3A10.34810%2Fdata693) · [Repo upstream và hướng dẫn chạy baseline cuối](https://github.com/imatge-upc/slt_how2sign_wicv2023) · [Uni-Sign chính chủ](https://github.com/ZechengLi19/Uni-Sign).

### Phase L6 — Nâng PyTorch cho RTX 5060 và chạy GPU smoke (hoàn tất)

- [x] Giữ .venv-p4 nguyên trạng (2.14.1+cpu); tạo môi trường benchmark riêng.
- [x] Xác nhận PyTorch 2.15.0+cu132 / CUDA 13.2 trong Python 3.11.18 nhận RTX 5060, liệt kê sm_120 và chạy phép toán CUDA.
- [x] Dựng runtime Fairseq 0.12.2 tương thích trong Python 3.10.22 + PyTorch 2.7.1+cu128 / CUDA 12.8; xác nhận Fairseq task/Cython extensions import và GPU nhận sm_120.
- [x] Chạy 8 mẫu How2Sign I3D bằng checkpoint 2.7801, batch 2, beam 5, seed 48151623. Tạo đủ 8/8 hypothesis; generation 2,0 giây, cold command 9,31 giây.
- [x] So sánh: GPU và CPU decoded text giống nhau 8/8 (điểm float có sai khác nhỏ); so với public .out vẫn 0/8. Chưa xác định nguyên nhân public parity; không chạy full split trên GPU vì smoke không cho thấy lợi ích cần thiết để trả chi phí benchmark.

Kết quả: runtime PyTorch/Fairseq đã sẵn sàng để chạy inference trên RTX 5060, nhưng bản cập nhật không khắc phục chênh lệch output công khai. Không sửa app, model hay preprocessing; giữ FEATURE_PARITY_NOT_VERIFIED; không commit/push. Chi tiết và file log trong docs/E2E_TEST_REPORT.md.

Bước tiếp theo: chỉ tiếp tục đối chiếu nếu có provenance/lệnh tạo file public .out hoặc cấu hình upstream bổ sung. Chưa có cơ sở để tích hợp checkpoint vào sản phẩm.
### Phase L7 — Chạy toàn bộ How2Sign I3D test trên RTX 5060 (hoàn tất)

- [x] Xác nhận từ paper/repo upstream rằng checkpoint thuộc baseline I3D cho ASL-to-English, huấn luyện trên How2Sign; benchmark in-domain là How2Sign test split.
- [x] Dùng test-only feature đã có; chạy 2.328 hàng bằng Python 3.10.22 + PyTorch 2.7.1+cu128 + Fairseq 0.12.2, batch 32, seed 48151623, beam 5.
- [x] Sinh 2.325 output; bỏ 3 mẫu vượt max source length 1.024. Fairseq 33,1 giây; lệnh tổng 46,85 giây.
- [x] GPU decoded text trùng CPU 2.325/2.325; chỉ 46/2.325 khớp output công bố. Vì text trùng CPU toàn bộ, metric giữ nguyên: BLEU 2,0055; rBLEU 0,0771; chrF 16,9283; micro-WER thăm dò 0,9850.
- [x] Ghi rõ paper công bố BLEU 8,03 và upstream issue #12 báo các checkpoint phát hành không tái tạo được public output/metric. Không dùng local score để kết luận model family yếu khi provenance của checkpoint/output còn lệch.

Kết quả: checkpoint tải về có kết quả thấp trên benchmark How2Sign test trong lần chạy local; chưa chứng minh được nguyên nhân là kiến trúc yếu. Đặc biệt, đây là ASL liên tục trong video hướng dẫn, không phải benchmark fingerspelling một tay hay live stream không phân đoạn. Chi tiết ở docs/E2E_TEST_REPORT.md.

Bước tiếp theo: đưa vào báo cáo dưới dạng kết quả thăm dò có ghi checkpoint, split, preprocessing đặc trưng và giới hạn parity. Chỉ so sánh với model khác trên benchmark/split phù hợp và công bố riêng từng task.
### Phase L8 — Uni-Sign pose-only trên full How2Sign test (hoàn tất)

- [x] Tải riêng và xác minh CRC 2.328 RTMPose pose file có ID trùng test TSV; không lấy train/validation/video.
- [x] Strict-load checkpoint `how2sign_pose_only_slt.pth` và chạy full test trên RTX 5060 CUDA/bfloat16, batch 16, beam 4, max 256 frame, seed 42.
- [x] Sinh 2.328/2.328 output; vòng suy luận 590,69 giây, GPU batch compute 552,85 giây, trung bình 0,2375 giây/clip; peak 3,10 GiB.
- [x] Tính cùng micro-WER trên ID chung: Uni-Sign 0,8232 và I3D 0,9840 trên 2.325 mẫu; Uni-Sign full split 0,8235. Chỉ 37/2.328 câu khớp hoàn toàn sau chuẩn hóa.
- [x] Lưu predictions, comparison, metrics và manifest trong `test_assets/p8_model_benchmark/`; cập nhật `docs/E2E_TEST_REPORT.md`.

Kết luận: Uni-Sign pose-only tốt hơn checkpoint I3D cục bộ theo WER trên test How2Sign chung, nhưng WER 82,35% vẫn cao; metric này không xác nhận đúng ngữ nghĩa. Đây là so sánh hai pipeline đầu vào khác nhau và dùng pose tiền trích xuất chính thức, chưa xác minh preprocessing video → pose trong app. Chưa tích hợp checkpoint; giữ `FEATURE_PARITY_NOT_VERIFIED`; không sửa code sản phẩm, không commit/push.

Bước kế tiếp nếu cần kết luận benchmark paper: tính BLEU-4 bằng đúng evaluator của Uni-Sign, rồi đánh giá chất lượng ngữ nghĩa trên một tập mẫu được người thông thạo ASL xem lại. Để kiểm chứng ứng dụng, cần chạy cùng video thô qua preprocessing hiện tại và đối chiếu pose với RTMPose của checkpoint.
### Phase L9 — Phân rã lỗi Uni-Sign (hoàn tất)

- [x] Căn chỉnh prediction/reference và tách edit thành substitutions, deletions, insertions trên đủ 2.328 clip.
- [x] Thống kê lặp cụm dư và WER theo số pose frame; lưu chi tiết ở `test_assets/p8_model_benchmark/unisign_how2sign_error_analysis.json`.

Kết quả: 18.756 substitution (55,33%), 9.013 deletion (26,59%), 6.129 insertion (18,08%). Từ/cụm sai là lỗi chính; model lặp nhiều ở một số clip, nhưng không chiếm phần lớn edit tổng thể. Nhóm >256 frame (được lấy mẫu xuống 256) có WER 0,7945, thấp hơn các nhóm clip ngắn hơn; chưa có bằng chứng giới hạn frame là nguồn lỗi chính. Đây là thống kê chẩn đoán, không xác định nguyên nhân gốc.

Bước tiếp theo nếu muốn kiểm tra lặp: chạy một đối chứng full test với `no_repeat_ngram_size=3`, giữ nguyên checkpoint/pose/seed/beam, rồi so tổng WER và S/D/I. Chưa thay đổi ứng dụng.
### Phase L10 — Đối chứng giải mã `no_repeat_ngram_size=3` (hoàn tất)

- [x] Chạy lại đủ 2.328 clip với cùng checkpoint, pose, seed/frame sampling, batch 16, beam 4 và max 100 token; chỉ bật no-repeat n-gram 3.
- [x] So cùng chuẩn hóa WER, S/D/I, exact sentence, dấu hiệu lặp và kết quả từng clip; lưu prediction, metrics, ablation CSV/JSON.

Kết quả: WER 0,8235 → 0,7906 (giảm 3,29 điểm phần trăm); insertion 6.129 → 4.747; substitution 18.756 → 18.194; deletion 9.013 → 9.601. 436 clip tốt hơn, 257 xấu hơn, 1.635 bằng. Heuristic excess 8-gram giảm khoảng 8,4%, nhưng còn rất phổ biến; số câu khớp nguyên vẹn giảm 37 → 36. Ràng buộc giảm lặp một phần, không giải quyết lỗi nhận dạng/diễn giải chính. WER vẫn cao; chưa tích hợp vào app.

Bước tiếp theo: nếu cần tối ưu decoder, đối chiếu một vài mức no-repeat/repetition penalty trên cùng benchmark; trước khi coi là cải tiến sản phẩm cần kiểm tra lại bằng video thô và đánh giá ngữ nghĩa.
### Phase L11 — OpenRouter LLM hậu xử lý Uni-Sign (hoàn tất)

- [x] Dùng cấu hình `.env` `openai/gpt-oss-20b` để hậu xử lý đủ 2.328 prediction từ cấu hình no-repeat 3; chỉ gửi draft text, không gửi reference.
- [x] So WER và S/D/I theo cùng tokenizer; lưu output/API usage/ablation. Sáu phản hồi sai schema được gửi lại riêng; hoàn tất 2.328/2.328 mẫu.

Kết quả: WER 0,79056 → 0,78928, giảm 0,13 điểm phần trăm / 53 edit trên 41.163 từ. LLM sửa 256 mẫu; theo WER 69 clip tốt hơn, 32 xấu hơn, 2.227 bằng. Insertion giảm 81 và substitution giảm 57, deletion tăng 85. Heuristic lặp 8-gram chỉ giảm khoảng 0,8%; số câu khớp nguyên văn không tăng. Chi phí API ghi nhận $0,01768. WER vẫn rất cao nên hậu xử lý text-only này chưa đáng tích hợp như biện pháp nâng chất lượng.

Tệp chi tiết: `test_assets/p8_model_benchmark/unisign_how2sign_full_test_norepeat3_llm_predictions.csv`, `unisign_llm_ablation_comparison.csv`, `unisign_how2sign_full_test_norepeat3_llm_metrics.json`. Không sửa code sản phẩm; giữ `FEATURE_PARITY_NOT_VERIFIED`.

### Phase L12 — Official Uni-Sign metrics and pose-confidence audit (complete)

- [x] Re-score all 2,328 existing predictions with Uni-Sign's own evaluator; assert IDs and references match across baseline, no-repeat 3 and LLM CSVs.
- [x] Checkpoint decode baseline: BLEU-1 39.44, BLEU-4 14.41, ROUGE-L 34.61, micro-WER 0.82351. Paper pose-only test result is BLEU-1 40.4, BLEU-4 14.5, ROUGE-L 34.3; local BLEU-4 differs by -0.09.
- [x] Compare decoding ablations under official metrics. no-repeat 3 and LLM reduce WER but both lower BLEU-4; keep the official decoder as benchmark reference and do not integrate either as an accuracy fix.
- [x] Audit the selected frames from all 2,328 pose files at confidence threshold 0.3. At least one hand has >=16/21 valid landmarks in every sampled frame; mean best-hand coverage is 100%, minimum per-clip mean 99.95%, WER correlation r=-0.0015. This suggests missing hand detections are not the dominant benchmark issue, but does not verify landmark localization.
- [x] Check raw video availability: zero local video files match the How2Sign test IDs. Keep FEATURE_PARITY_NOT_VERIFIED; Uni-Sign RTMPose input does not match the product's MediaPipe 126D/BiGRU input.

Results are recorded in docs/E2E_TEST_REPORT.md. No app/model/preprocessing changes, no dataset download, no commit or push.

Next: obtain a small licensed set of raw How2Sign test videos matching existing pose IDs and compare raw-video RTMPose to the official pose files. Tune only on a validation split, not on the test split.

### Phase L13 — DGS sentence segmentation trên video ASL liên tục (hoàn tất pilot)

- [x] Lấy đúng input cho DGS: trích MediaPipe Holistic 3D pose từ video liên tục, dùng preprocessing chính thức của checkpoint; strict-load checkpoint Moryossef DGS.
- [x] Dùng 5 video frontal thuộc How2Sign test, chọn theo số câu chú giải cao nhất; tải đủ video để test nhưng không tải archive 23,2 GB. Có 160 câu tham chiếu; annotation là English translation alignment nên không phải ranh giới ngôn ngữ học ASL tuyệt đối.
- [x] Chạy đủ 5/5 video trên CPU. Đặc trưng sau preprocessing `(T,50,3)`, đầu vào model sau khi thêm vận tốc `(T,50,6)`.
- [x] Đo segment F1 micro theo temporal IoU: 0,254 @0,1; 0,159 @0,3; 0,048 @0,5. DGS tìm được 92 đoạn so với 160 câu tham chiếu.
- [x] Đối chứng đánh dấu toàn bộ video là đang ký đạt frame F1 macro 0,945, cao hơn frame F1 macro DGS 0,914; vì vậy frame-level overlap không chứng minh được boundary quality.
- [x] Lưu metrics/predictions và báo cáo tại `test_assets/continuous_how2sign/` và `docs/DGS_HOW2SIGN_CONTINUOUS_EVALUATION.md`.

Kết luận: checkpoint có thể nạp và chạy với kiểu pose đầu vào phù hợp, nhưng đây là chuyển miền DGS→ASL và kết quả cắt câu trên pilot chưa tốt. Chưa tích hợp nó làm bộ cắt ASL mặc định. Tổng thời gian trích pose CPU khoảng 1.820,9 giây cho 963,1 giây video; DGS inference khoảng 23,0 giây. Kết quả này không phải benchmark toàn test set hay điểm DGS paper công bố.

Bước tiếp theo: chạy Uni-Sign trên cùng video theo ba điều kiện — video nguyên, câu cắt theo mốc How2Sign (oracle) và đoạn do DGS dự đoán — để tách lỗi dịch và lỗi segmentation. Không tinh chỉnh trên test subset; nếu cần adaptation, dành validation ASL riêng.

### Phase L14 — Chuẩn bị fine-tune DGS trên How2Sign ASL (notebook xong, train chờ dữ liệu)

- [x] Xác nhận local có RTX 5060 8 GB VRAM; `.venv-p4` là PyTorch 2.14.1+cpu, CUDA không khả dụng trong môi trường này. Ổ D còn khoảng 320 GB; có thể fine-tune local sau khi tạo môi trường CUDA riêng và dùng batch nhỏ.
- [x] Xác nhận local hiện chỉ có 5 video/pose cache thuộc How2Sign test; không dùng chúng làm train hoặc validation.
- [x] Tạo `notebooks/dgs_how2sign_asl_finetune_colab.ipynb`: cài DGS segmentation release, đọc subset video liên tục + mốc How2Sign train/validation, trích Holistic 3D, chuẩn hoá thành `(T,50,6)`, fine-tune sentence head/encoder và chọn checkpoint theo segment F1 validation @ IoU 0,3.
- [x] Notebook ghi model/config/history/manifest lên Drive; giữ test tách riêng và chỉ lưu model sau khi nạp lại strict thành công.
- [ ] Train chưa chạy: cần đưa CSV realigned train/validation và các video liên tục tương ứng vào Google Drive theo cấu trúc notebook. Khuyến nghị smoke tập 20 train / 5 validation trước; không tải toàn bộ archive How2Sign.

Kết luận: local có GPU đủ để thử với cấu hình batch 1, cửa sổ 1.024 frame, nhưng runtime hiện tại chưa sẵn CUDA và thiếu split train/validation. Colab GPU là đường chạy trước tiện hơn; chưa có checkpoint fine-tune hay kết quả cải thiện nào cho tới khi có dữ liệu và chạy notebook.

### Phase L15 — Nối DGS run11 với Uni-Sign vào luồng upload (đã triển khai, chờ E2E)

- [x] Thêm worker riêng cho segmenter DGS và translator Uni-Sign để giữ hai môi trường Python/preprocessing độc lập.
- [x] Nối service điều phối vào FastAPI qua `POST /continuous-translate`; giữ nguyên `/predict` cho fingerspelling.
- [x] Thêm lựa chọn `Continuous ASL → English` trong giao diện upload/quay clip, kèm bản dịch theo đoạn, timestamp và trạng thái experimental.
- [x] Ghim hash checkpoint run11; thêm kiểm tra số frame giữa hai worker và giới hạn thời lượng/độ phân giải upload.
- [x] Ghi tài liệu tích hợp và giới hạn trong `docs/CONTINUOUS_ASL_PIPELINE_INTEGRATION.md`.
- [x] Gửi clip How2Sign thật 30 giây qua `POST /continuous-translate`; Uni-Sign strict-load và DGS, Uni-Sign, RTMPose đều chạy CUDA. API trả 6 đoạn; tổng latency 101,59 giây (DGS 45,45 giây; RTMPose + Uni-Sign 56,12 giây).
- [ ] Chưa xác nhận upload và hiển thị response qua thao tác React UI; backend và frontend đang chạy riêng tại cổng 8018/5174 để xem thử.

Kết luận: đường API clip thật chạy xuyên qua cả hai model. Smoke cho thấy một reference span 13,83–22,57 giây bị chia tại 17,97 giây; bản dịch còn sai/lược nhiều, và clip smoke bị cắt ở 30 giây nên không chấm WER/BLEU. Chưa nối DGS vào tab webcam Live: bộ đếm câu hiện dùng thời lượng toàn clip nên cần thiết kế/đánh giá riêng cho luồng chưa biết điểm kết thúc. Đây là demo thử nghiệm, không phải xác nhận chất lượng dịch.

Bước tiếp theo sau Phase L15: benchmark end-to-end và đối chứng Uni-Sign nguyên video trên 5 clip đã hoàn tất; oracle-boundary ablation vẫn còn để cô lập lỗi dịch và lỗi cắt. Tiến độ/metric tại Phase L16 bên dưới.

### Phase L16 — Benchmark end-to-end DGS + Uni-Sign trên How2Sign (hoàn tất pilot và baseline)

- [x] Tạo runner tái lập, lưu prediction/metrics theo từng video và matched-segment CSV.
- [x] Chạy 5 video liên tục local, 963,1 giây video, 160 câu tham chiếu; DGS run11 → Uni-Sign strict-load, tất cả model/pose runtime chạy CUDA.
- [x] Boundary @IoU 0,3: P 75,2%, R 49,4%, F1 59,6% (79/160 span ghép); ở IoU 0,1/0,5 F1 lần lượt 69,4%/40,0%.
- [x] WER transcript ghép toàn video 78,3%: 1.168 S, 398 D, 222 I trên 2.283 từ tham chiếu. WER trên 79 cặp đoạn ghép IoU≥0,3 là 105,4%, không phải semantic accuracy.
- [x] Runtime 1.736,7 giây inference cho 963,1 giây video (1,80× thời lượng). Ghi nhận riêng 5 video trong `test_assets/continuous_how2sign/continuous_pipeline_benchmark/`.
- [x] Viết `docs/CONTINUOUS_ASL_END_TO_END_BENCHMARK.md`; giữ rõ cohort 5 video được chọn theo số câu cao, không đại diện toàn bộ test.
- [x] Chạy baseline Uni-Sign nguyên video trên cùng cả 5 clip, cùng checkpoint/RTMPose/chuẩn hóa WER: WER 97,24% (2.220 edit / 2.283 từ; S=61, D=2.159, I=0).
- [x] So với DGS → Uni-Sign: WER 78,32% (1.788 edit); giảm 18,92 điểm phần trăm, ít hơn 432 edit từ. Cả 5 clip đều giảm WER; baseline chỉ sinh 124 từ so với khoảng 2.107 từ của pipeline tích hợp.
- [x] Chấm thêm trên cùng transcript: SacreBLEU BLEU-1 0,0000019 → 55,513; BLEU-4 0,00000017 → 16,065; chrF 3,652 → 48,046; ROUGE-L F1 5,23% → 36,86%. Baseline BLEU gần 0 chủ yếu do brevity penalty cực thấp vì output rất ngắn; không diễn giải là không có từ nào đúng.
- [x] Ghi runner và artifacts tại `scripts/benchmark_continuous_asl_baseline.py` và `test_assets/continuous_how2sign/continuous_baseline_benchmark/`.
- [ ] Chưa chạy oracle-boundary ablation để cô lập chất lượng Uni-Sign; React upload toàn clip cũng chưa được xác minh do giới hạn 100 MB/120 giây.

Kết luận: DGS cắt đoạn giúp giảm WER rõ so với baseline không phân đoạn trên cohort nhỏ này, chủ yếu nhờ giảm thiếu nội dung. Uni-Sign nguyên video chỉ là đối chứng ablation; nó không theo cách clip câu mà model được huấn luyện. Pipeline tích hợp vẫn còn WER cao, nên chỉ dùng làm baseline demo nghiên cứu, chưa gọi đây là độ chính xác ngữ nghĩa.

Bước kế tiếp: chạy Uni-Sign trên cùng 5 video với timestamp tham chiếu làm ranh giới (oracle-boundary ablation), giữ nguyên RTMPose/preprocessing; so WER với DGS boundaries để cô lập lỗi dịch. Sau đó chỉ điều chỉnh count prior/peak selector trên validation, không tune trên các video test này.

### Quyết định phạm vi — 2026-11-28

- Dừng hướng webcam/YouTube live. Không xóa prototype/extension để giữ lại lịch sử thử nghiệm.
- Tập trung vào clip một câu và video dài đã upload/quay; video dài được xử lý offline rồi xuất transcript theo đoạn.
- Trạng thái hỗ trợ video trên 120 giây: chưa có; cần chunking có timestamp và đánh giá trước khi quảng bá hỗ trợ.

### Phase L17 — Runtime retry after worker failures (2026-11-29)

- [x] Restart backend and frontend; verify `/health`, `/model-info`, and UI page respond HTTP 200. Keep backend on 8018 and frontend on 5174.
- [x] Retry real short and longer clips through `POST /continuous-translate`; both returned HTTP 200 with DGS, RTMPose, and Uni-Sign on CUDA. No 503/worker crash recurred in these two requests.
- [x] Record latency and exploratory transcript comparison in `docs/E2E_TEST_REPORT.md`. Short: ~70.2 s, 4 predicted segments versus 1 reference; longer: ~80.9 s, 6 versus 3. Combined exploratory micro-WER 1.500 over 72 reference words.
- [ ] Repeat stability checks across multiple requests/restarts and investigate the earlier native worker exits; the retry does not prove the root cause is fixed.
- [x] Complete browser Upload → API request → rendered result → edit/confirm. The supported file-chooser flow worked; also checked Retry, Undo, Copy, Clear, and Show to audience. See the 2026-11-29 follow-up in `docs/E2E_TEST_REPORT.md`.
- [ ] Keep feature parity `FEATURE_PARITY_NOT_VERIFIED`; no checkpoint or preprocessing changes were made.

**Status:** API and browser UI smoke pass for real clips; translation quality is poor in this tiny sample. Stability across restarts remains unverified, and feature parity remains `FEATURE_PARITY_NOT_VERIFIED`. No commit or push.

### Phase L18 — Browser UI functional E2E (2026-11-29)

- [x] Upload local How2Sign clip in React UI and confirm backend draft renders.
- [x] Run Translate twice and Retry once from the UI; all three calls completed without visible error and produced the same four-segment output (~75.2 s, ~49.8 s, ~49.0 s).
- [x] Verify draft edit → Confirm → Final text; Undo removes the confirmed phrase.
- [x] Verify Copy against browser clipboard, Clear reset, and Show to audience text-size controls (48→56→48 px).
- [ ] Repeat stability testing across backend restarts and sustained requests; previous worker crashes remain unexplained.
- [ ] Improve/validate recognition quality on a larger held-out set; this single clip is not a benchmark and its output is poor.
- [ ] Keep `FEATURE_PARITY_NOT_VERIFIED` until matching raw-video/features parity is tested.

**Status:** Functional UI flow passes. Clear currently removes the uploaded clip as well as final text; confirm whether that reset behavior matches the intended UX. Translation quality and cross-session stability are not established.

### Phase L19 — Same-clip Karen ablation with/without DGS (2026-11-29)

- [x] Run the Karen clip through RTMPose + Uni-Sign as a single whole-video segment, with DGS disabled and the same checkpoint/runtime.
- [x] Score against the same 25-token reference using the repository benchmark's word edit scorer.
- [x] Compare with the DGS → Uni-Sign UI output: no DGS WER 0.72 (18 edits: S8/D4/I6); with DGS WER 0.84 (21 edits: S20/D1/I0). DGS predicted four segments for a one-sentence reference.
- [x] Save predictions and metrics under `test_assets/p6_model_comparison/` and summarize in `docs/E2E_TEST_REPORT.md`.

**Finding:** no DGS is slightly better on this short single-sentence clip; the five-video long-clip cohort favored DGS (97.24%→78.32% WER). Keep this scoped to the clip type and do not infer a universal model-routing rule from one example.
