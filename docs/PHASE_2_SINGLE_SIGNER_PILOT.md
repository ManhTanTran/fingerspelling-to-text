# Phase 2 — ưu tiên clip chỉ có một người trong khung hình

Ngày 2026-11-09. Theo định hướng của người dùng, ưu tiên clip chỉ có một người ký trong khung hình, chủ yếu sử dụng một tay, thay vì thử nguyên video chia ô nhiều người. Người ký có thể vẫn có tay hoặc cánh tay còn lại trong ảnh; điều đó không tự chứng minh họ ký bằng hai tay hay chỉ có khả năng dùng một tay. Mỗi đoạn được kiểm tra bằng bốn frame mẫu, chưa xác nhận mọi frame và chưa được chuyên gia ASL gắn nhãn.

## Thử nghiệm trên video thật

Ba đoạn 7 giây cắt ở giây 5–12 của các clip 20 giây/39,5 giây đã lưu trong `test_assets/p7/one_hand_smoke/`. Các khung hình mẫu đều chỉ thấy một người. M01 và M02 là cùng một người ký; E01 là người ký khác. Cả ba đều dưới giới hạn 256 frame, nên không bị lấy mẫu bỏ frame theo quy tắc max_length của script. Đây là thử nghiệm trên đoạn con, không đại diện toàn bộ video. Các thời điểm gốc gần đúng:

- [M01](https://www.youtube.com/watch?v=xrST44KgAzs&t=459s): khoảng 07:39–07:46. Phụ đề hiện trên vài frame nói về sinh sớm và thăm khám. Phụ đề chưa được xác minh, không nhất thiết khớp chính xác ranh giới đoạn.
- [M02](https://www.youtube.com/watch?v=RsYBxwVbZXk&t=1008s): khoảng 16:48–16:55. Phụ đề hiện trên vài frame nhắc tới thuyết trình và bố mẹ. Chưa có transcript đoạn được xác nhận.
- [E01](https://www.youtube.com/watch?v=qvBSr--hcmc&t=5s): khoảng 00:05–00:12. Một người ký, chưa có transcript cho đoạn hoặc toàn video.

| Đoạn | Số frame | Output Uni-Sign nguyên văn | Pose / sinh chữ (giây) |
|---|---:|---|---:|
| M01 | 210 | `I'm going to show you a little bit of how to do a radio.` | 6.97 / 1.54 |
| M02 | 210 | `She's going to throw her hair out, and then she's going to throw her tail, and then she's going to throw her tail, and then she's going to throw her tail.` | 6.84 / 1.93 |
| E01 | 168 | `Bring the hearing aid back to their hearing aid, which is about two hundred and sixty eighths.` | 5.67 / 1.70 |

Pose gồm khởi tạo pose backend trong mỗi process; sinh chữ không gồm nạp model và pose. Mỗi mẫu chạy một lần trên GPU; không phải đo độ trễ live. Checkpoint `how2sign_pose_only_slt.pth` strict-load; RTM Wholebody CUDA và BF16 như pilot trước, không thay model, không dùng mock/LLM.

## Nhận xét và giới hạn

- M01 không còn lặp rõ, nhưng câu về radio không khớp chủ đề phụ đề nhìn thấy ở các frame mẫu. M02 vẫn lặp, output về tóc/đuôi không khớp chủ đề phụ đề được thấy. Cắt giữa câu và phụ đề chưa xác minh có thể gây sai lệch; đối chiếu chỉ định tính, không tính WER hoặc tỷ lệ đúng.
- E01 không có nhãn nên không thể xác định độ đúng của output. Mô tả video về biểu đạt 258 không phải nhãn câu ở đoạn 7 giây.
- Detector có một pose mỗi frame nhưng điều này không chứng minh mọi keypoint tay đúng. Cần vẽ landmarks, theo dõi chất lượng, và kiểm tra nhãn với người biết ASL.
- Mẫu nhỏ chỉ từ hai người ký; chưa cho phép suy ra hiệu năng tổng quát, hay kết luận lỗi do đặc điểm một tay. Các mốc 7 giây cắt theo thời gian kỹ thuật, không đảm bảo là một câu hoàn chỉnh.
- Không coi M03/M04 nguyên khung chia ô là đánh giá chính cho mục tiêu một người. Giữ kết quả cũ làm đối chứng; crop hoặc track người ký chỉ là phương án phụ và cần đánh giá riêng.

## Lựa chọn tiếp theo

Tìm thêm người ký độc lập có một người xuất hiện xuyên suốt hoặc có các lượt cận cảnh; ưu tiên phụ đề/video tham chiếu đáng tin và kiểm tra quyền sử dụng. Chọn đoạn kết thúc trọn ý, xác minh bản dịch tương ứng; so sánh Uni-Sign và model khác trên cùng dữ liệu. Chia theo người ký nếu thiết lập tập phát triển/tập đánh giá. Không chấm chất lượng khi chưa có nhãn phù hợp.

## WER tham khảo từ phụ đề xuất hiện trong đoạn

Sau pilot, đã đọc phụ đề burn-in theo frame mẫu mỗi 0,5 giây trên M01 và M02. Hai dòng phụ đề có thể kéo qua đầu hoặc cuối clip; chưa được người biết ASL kiểm chứng và không bảo đảm ranh giới trùng từng cử chỉ. Do đó các con số này **chỉ là ước lượng khám phá**, không phải benchmark chính thức, độ chính xác hay kết quả xác minh ngôn ngữ.

| Đoạn 7 giây | Reference tạm từ các dòng phụ đề hiện diện | S | D | I | N | WER |
|---|---|---:|---:|---:|---:|---:|
| M01 | So, when I was born early, the doctor looked at me, found out that I have Cerebral Palsy. | 14 | 3 | 0 | 18 | 94,44% |
| M02 | But when I left home I showed my parents my presentation and my parents were angry and explained what paralegal meant. | 19 | 0 | 14 | 21 | 157,14% |
| E01 | Chưa có transcript/nhãn đúng đoạn | — | — | — | — | Không tính |

WER=(S+D+I)/N. Chuẩn hóa chữ thường, đổi dấu nháy cong, mở rộng `I'm` thành `i am`, `she's` thành `she is`, xóa dấu câu và tách theo khoảng trắng. Mỗi dòng phụ đề được tính một lần, không lặp lại theo số frame xuất hiện. Tối ưu khoảng cách Levenshtein theo từ; khi nhiều alignment có cùng chi phí, chọn theo thứ tự thay thế, xóa, chèn. WER có thể trên 100% khi có nhiều từ chèn thêm, không tương đương tỷ lệ phần trăm câu sai. Output và reference chuẩn hóa, S/D/I cùng giá trị số được lưu `test_assets/p7/one_hand_smoke/single_signer_wer_provisional.json`. Các clip 20 giây trước đó và video M03/M04 chưa có nhãn khớp đoạn/đúng người, chưa tính WER.

Muốn có WER đáng tin hơn, cần cắt đoạn trọn ý, căn chỉnh cả hai đầu video với bản dịch đã xác minh, kiểm tra nhiều người ký và công bố phương pháp chuẩn hóa. Khi so sánh model cần dùng chính xác cùng reference, cách tiền xử lý chữ và clip.
