# Phase 0: Kịch bản và đánh giá giao tiếp ASL một tay

Ngày: 2026-11-09 · Trạng thái: thiết kế ban đầu hoàn thành; chưa kiểm chứng với người dùng.

## Mục tiêu và người tham gia

Hỗ trợ giao tiếp hai chiều giữa người dùng ASL có cách ký thích ứng khi chỉ có thể sử dụng một tay và người đối thoại không biết ASL. Nhu cầu, khả năng vận động, ngôn ngữ và cách ký khác nhau giữa các cá nhân. Tài liệu này không giả định mọi người khuyết tật vận động đều sử dụng ASL hoặc đều có cùng cách ký.

Trường hợp chính: hai người cùng hiện diện, một người ký trước camera; ứng dụng hiển thị bản dịch tiếng Anh có thể sửa và xác nhận, rồi phát âm. Người đối thoại trả lời bằng lời nói hoặc chữ, ứng dụng hiển thị văn bản. Upload clip là luồng bổ sung; xem phụ đề YouTube là tình huống khác, không thay thế thử nghiệm giao tiếp trực tiếp.

Đầu vào là ASL; đầu ra baseline là tiếng Anh. Dịch Anh–Việt và giọng đọc tiếng Việt là tính năng riêng để đánh giá sau. Người ký được quyền sửa hoặc từ chối kết quả trước khi phát âm; luôn có cách tiếp tục bằng văn bản khi nhận diện không phù hợp.

## Bộ 16 tình huống dự kiến

Các câu sau là **ý định tham khảo bằng tiếng Việt**, không phải phiên âm, gloss, bản dịch ASL hay nhãn chuẩn. Người ký có thể chọn cách diễn đạt tự nhiên; người biết ASL cần xác nhận nội dung của từng video trước khi chấm. Danh sách phục vụ đánh giá, không phải danh sách đóng giới hạn cuộc hội thoại.

| Mã | Nhóm | Ý cần truyền đạt | Thông tin cần giữ khi đánh giá |
|---|---|---|---|
| T01 | Giới thiệu | Xin chào | Lời chào |
| T02 | Giới thiệu | Tôi tên là Anna | Tên Anna; tên được thay theo người tham gia |
| T03 | Giới thiệu | Rất vui được gặp bạn | Thái độ vui khi gặp đối phương |
| T04 | Hỏi đáp | Bạn tên là gì? | Đang hỏi tên đối phương |
| T05 | Hỏi đáp | Bạn có thể nhắc lại không? | Đề nghị nhắc lại |
| T06 | Hỏi đáp | Cuộc họp bắt đầu lúc mấy giờ? | Hỏi giờ bắt đầu cuộc họp |
| T07 | Thông tin | Tôi sống ở Hà Nội | Chủ thể và địa điểm |
| T08 | Thông tin | Tôi đến đây để gặp bạn | Mục đích gặp đối phương |
| T09 | Thông tin | Hôm nay tôi đi làm muộn | Ngày hôm nay và việc đi làm muộn |
| T10 | Ý kiến | Tôi đồng ý với bạn | Sự đồng ý |
| T11 | Ý kiến | Tôi không đồng ý | Sự phủ định và không đồng ý |
| T12 | Ý kiến | Tôi thích cách này hơn | Sở thích đối với phương án này |
| T13 | Nhu cầu | Làm ơn lấy giúp tôi cốc nước | Nhờ lấy nước, đối tượng cốc nước |
| T14 | Nhu cầu | Tôi muốn nghỉ một chút | Mong muốn nghỉ |
| T15 | Điều phối | Chờ tôi một chút | Yêu cầu đối phương chờ |
| T16 | Điều phối | Tôi không hiểu; hãy nói chậm hơn | Phủ định hiểu và yêu cầu nói chậm |

Tên và địa điểm trong ví dụ có thể thay đổi theo người dùng. Câu hỏi, phủ định, tên riêng và đối tượng cần được kiểm tra rõ vì một từ sai có thể đổi ý định. Các nội dung này không thay thế tư vấn từ người sử dụng ASL về cách ký thực tế.

## Kịch bản tương tác

1. **Bắt đầu:** người ký và người đối thoại chọn camera, kiểm tra khung hình, ngôn ngữ; người ký cho phép bắt đầu phiên.
2. **Người dùng ASL truyền đạt:** ký tự nhiên; hệ thống tự xử lý video theo thời gian, phân biệt đang ghi, đang xử lý và bản nháp có thể thay đổi. Cho phép dừng bất kỳ lúc nào.
3. **Kiểm tra:** người dùng xem output gốc và bản dịch hiển thị, sửa hoặc nhập lại khi sai. Nếu có gợi ý LLM, hiển thị riêng và không áp dụng âm thầm.
4. **Truyền đạt:** chỉ phát âm câu đã được người dùng xác nhận; người đối thoại có thể đọc trên màn hình.
5. **Phản hồi:** người đối thoại nhập chữ hoặc nói; ứng dụng hiển thị nội dung nhận được, cho phép sửa nếu nhận dạng giọng nói sai.
6. **Khôi phục:** nếu không có kết quả, tay ra ngoài khung, API lỗi hoặc nội dung sai, hiển thị trạng thái và cho người dùng thử lại hoặc nhập chữ; không phát nội dung tự suy đoán.

Không đặt ngưỡng thời gian chấp nhận tùy ý trước khi hỏi người dùng. Bước xác nhận là một lựa chọn thiết kế hiện tại; khảo sát mức độ thuận tiện và quyền tự chủ trong nghiên cứu người dùng.

## Giao thức đo dự kiến

- Lập manifest video, người ký ẩn danh, nguồn, tay và điều kiện quay; ghi rõ cách xác nhận nhãn và quyền sử dụng. Chia tập phát triển và đánh giá theo người ký trước khi chọn ngưỡng; báo số lượng thực tế và không tuyên bố tổng quát từ mẫu nhỏ.
- Trên từng lượt ghi output model nguyên bản, bản sửa, nội dung được xác nhận, nhãn do người biết ASL xác minh, lỗi/không có kết quả, thời gian bắt đầu và kết thúc, thời gian tới draft và tới câu xác nhận, số lần sửa/thử lại. Không lưu video ngoài phạm vi được phép.
- **Độ đúng nội dung:** người biết ASL đánh giá từng ý thiết yếu là đúng, thiếu, sai hoặc không xác định; ghi riêng phủ định, câu hỏi, tên, số và đối tượng. Câu được tính bảo toàn ý khi mọi ý thiết yếu được đánh giá đúng. Với nội dung chưa xác minh, báo không xác định và loại khỏi mẫu số này.
- **Tỷ lệ hoàn thành:** số lượt người đối thoại thực hiện hoặc hiểu đúng mục tiêu sau khi người dùng xác nhận chia số lượt có mục tiêu và nhãn được xác minh; công bố cả số tử và mẫu số. Ghi riêng tác động của việc người dùng sửa.
- **Thời gian:** báo phân phối và trung vị từ kết thúc ký đến draft đầu, từ kết thúc ký đến câu xác nhận, và thời gian trọn lượt. Phân biệt thời gian chờ ngữ cảnh, xử lý model, LLM và thời gian người dùng sửa. Với mẫu ít, báo từng lượt thay vì coi p95 là ổn định.
- **Chi phí sửa và phục hồi:** tỷ lệ lượt cần sửa, số thao tác/lượt, tỷ lệ dùng nhập chữ hoặc thử lại, số lỗi không khôi phục; ghi riêng thiếu kết quả và nội dung bị thêm sai.
- **Trải nghiệm HCI:** quan sát và hỏi mức dễ hiểu, kiểm soát được bản dịch, thoải mái với nhịp live và chất lượng phản hồi. Nêu phương pháp thu thập và tránh suy diễn cho toàn bộ cộng đồng từ số ít người tham gia.
- Có thể báo WER để tham khảo khi có transcript tiếng Anh phù hợp, nhưng cho phép nhiều bản dịch hợp lệ; WER không thay thế đánh giá ý nghĩa của người biết ASL.

## Những điều cần người dùng ASL kiểm chứng

- Các tình huống có thực sự hữu ích, tự nhiên và đủ đa dạng không; có tình huống nào nên bỏ hoặc bổ sung?
- Cách ký một tay, biểu cảm, góc camera và tốc độ có phù hợp với người tham gia không?
- Bản dịch tham chiếu và các ý thiết yếu có đúng nội dung của từng video không?
- Việc phải xác nhận trước khi phát âm có thuận tiện và đem lại mức kiểm soát mong muốn không?
- Người đối thoại có hiểu được thông điệp và biết cách phản hồi không?

Chưa có người tham gia, video ASL một tay được xác minh hay kết quả đo mới trong phase này. Pilot cũ của Uni-Sign trên ba clip How2Sign được ghi trong `docs/UNISIGN_HOW2SIGN_PILOT.md` không chứng minh độ chính xác cho người ký một tay.
