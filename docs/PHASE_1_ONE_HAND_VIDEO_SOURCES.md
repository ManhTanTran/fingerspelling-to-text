# Nguồn video ASL một tay để chuẩn bị thử model

Ngày 2026-11-09. Mục tiêu: tìm video hội thoại ASL gần với cách ký một tay và có nội dung tham khảo cho cả video. Kết quả hiện là 5 video ứng viên, chưa đủ 10 video phù hợp có nhãn toàn video đã kiểm chứng.

## Video và tình trạng nguồn

| ID | Video | Độ dài | Quan sát | Nội dung tham khảo / giới hạn |
|---|---|---:|---|---|
| M01 | [Cerebral Palsy Awareness](https://www.youtube.com/watch?v=xrST44KgAzs&t=464s) | 25:42 | Khoảng 07:44 có khách mời ký bằng một bàn tay; tay/cánh tay còn lại vẫn hiện diện. Có nhiều người trong video. | Phụ đề hiện trên video; mô tả dẫn tới [transcript](https://docs.google.com/document/d/1nza3J2LgQCxMVuJ5dYJB2C1bvCDj2b-fHx5PIevlOrw/edit?usp=sharing), chưa đối chiếu đầy đủ. |
| M02 | [Misconceptions of Having Cerebral Palsy](https://www.youtube.com/watch?v=RsYBxwVbZXk&t=1013s) | 33:43 | Khoảng 16:53 có cùng khách mời ký bằng một bàn tay; có nhiều người và cách ký khác nhau. | Có phụ đề tiếng Anh hiện trên video; chưa tìm được transcript đầy đủ từ mô tả đã mở. |
| M03 | [Growing Up with Cerebral Palsy](https://www.youtube.com/watch?v=hq54I4C4KaM&t=1190s) | 39:57 | Khoảng 19:50–20:08 có khách mời ký bằng một bàn tay; video có nhiều người và chuyển khung. | Có phụ đề trên video; [transcript](https://docs.google.com/document/d/1uFEQVGn989nnipb_372RBW7oGtxp0mc6dG-nr7U3PYg/edit?usp=sharing) mở được, tiêu đề cho thấy đang chờ rà soát. |
| M04 | [DeafDisabled Representation](https://www.youtube.com/watch?v=HO0gli87YnM&t=1642s) | 39:05 | Khoảng 27:22 có cùng khách mời ký bằng một bàn tay; video có nhiều người. | Có phụ đề trên video; mô tả dẫn tới [transcript](https://docs.google.com/document/d/1uVVE2UWK119_Hf_pQrWHoEOEL3KFP8A4WRoglDcVt1Q/edit?usp=sharing), chưa kiểm tra nội dung đầy đủ. |
| E01 | [Deaf play on signs – 258](https://www.youtube.com/watch?v=qvBSr--hcmc) | 00:39 | Ở khoảng 00:03 và 00:22 thấy một bàn tay ký trong khung hình; [nguồn cộng đồng](https://www.reddit.com/r/asl/comments/dmqo0p/are_there_any_slang_terms_or_idioms_that_only/) mô tả người ký giữ điện thoại bằng tay còn lại. | Mô tả video tóm tắt ý chính; trình phát báo không có phụ đề, chưa có transcript toàn video. Ánh sáng và khung hình hạn chế. |

M01–M04 là bốn tập cùng một chuỗi phỏng vấn, không phải bốn người ký độc lập. Mô tả chính thức của M01 và M04 xác nhận có Julia, Neil, Meredith và người dẫn; chưa gán nhãn danh tính từ hình ảnh trong manifest. Người khác cũng ký và một số dùng hai tay. Không nên ghép toàn bộ transcript video với riêng người ký một tay hay đánh giá toàn video như một người.

Các mốc trên là một số thời điểm đã quan sát, không khẳng định toàn bộ video hay mọi câu ký bằng một tay. Tiêu chí người dùng: transcript toàn video là đủ để tham khảo; các transcript ở trên vẫn là lời của nhiều người, không mặc nhiên là nhãn cho riêng người ký mục tiêu. Cần chọn lượt người ký tương ứng, nếu đánh giá riêng một tay. Nội dung đầy đủ cần được kiểm tra quyền sử dụng và xác minh bản dịch trước khi coi là ground truth; bản mô tả/phụ đề không tự chứng minh độ đúng.

## Bước tiếp theo

1. Tìm thêm video từ người ký khác có transcript/phụ đề toàn video; không tính nhiều đoạn của cùng video thành nhiều nguồn độc lập.
2. Mở và đối chiếu transcript của từng nguồn; ghi rõ nhãn là người dịch, phụ đề tự động hay mô tả. Đánh giá full-video chỉ có ý nghĩa khi đầu ra model, người ký và transcript tương ứng.
3. Kiểm tra điều kiện sử dụng và thu thập; nếu dùng để nghiên cứu cần xem giấy phép/cho phép phù hợp. Chưa tải video hoặc dùng chúng để huấn luyện.
4. Không phân bổ các video có cùng người ký vào các tập dev và test khác nhau nếu dùng phép đánh giá tách người ký. Có thể thử smoke test trên một người, nhưng không kết luận tổng quát.

Các nguồn trên dùng cho bước chuẩn bị Phase 2; chưa có chạy model hay xác nhận độ chính xác mới.
