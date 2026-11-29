# Phase 1: Kiểm tra tay trong video đã thử

Ngày: 2026-11-09. Mục đích: kiểm tra các clip được nêu trong hai pilot Uni-Sign trước đó, tìm nguồn gần với ASL một tay và quyết định phạm vi dự án. Đây là quan sát hình ảnh, không phải xác nhận ngôn ngữ học hay chẩn đoán tình trạng người ký.

## Phương pháp và giới hạn

Lấy 8 frame rải đều theo thời gian từ mỗi clip gốc, hiển thị thành bảng ảnh với timestamp; quan sát người ký và số tay xuất hiện trong vùng ký. Mẫu thưa có thể bỏ sót cử động; nhìn thấy hai tay không tự chứng minh cả hai đều mang nghĩa ở mọi thời điểm, còn chỉ thấy một tay không chứng minh cả clip chỉ dùng một tay. Không sửa video hay chạy lại model. Những nhận xét dưới đây không mở rộng sang toàn bộ dataset.

## Ba clip How2Sign đã chạy Uni-Sign

| Clip | Thời lượng | Quan sát từ 8 frame | Kết luận |
|---|---:|---|---|
| `test_assets/p6/self_intro/g0iNy-yPisM_0.mp4` — annotation Eric | 5,50 s | Ở khoảng 2,4–4,4 s hai tay cùng xuất hiện trong vùng ký, có lúc tiếp xúc. | Không phải ví dụ thuần một tay trên toàn clip. |
| `test_assets/p6/self_intro/g2nvBjp0loQ_0.mp4` — annotation Michael | 5,88 s | Đầu clip chủ yếu một tay; khoảng 4,0–5,5 s hai tay cùng trong vùng ký. | Không phải ví dụ thuần một tay trên toàn clip. |
| `test_assets/p6/self_intro/g3V0BsmDUgY_0.mp4` — annotation Sylvia | 5,62 s | Hai tay cùng hiện trong vùng ký tại một số frame khoảng 1,7 và 5,2 s. | Không phải ví dụ thuần một tay trên toàn clip. |

Tên Eric/Michael/Sylvia ở đây là nội dung annotation tiếng Anh, không phải danh tính người ký. Kết quả model và hạn chế căn chỉnh nhãn xem `docs/UNISIGN_HOW2SIGN_PILOT.md`.

## Ba clip ASL STEM Wiki đã thử fusion

| Clip | Thời lượng | Quan sát từ 8 frame | Kết luận |
|---|---:|---|---|
| `test_assets/p6/asl_stem_wiki/videos/042652690244531-14194_17_0.mp4` — Padua and Bologna | 5,50 s | Chỉ thấy một bàn tay trong các frame đã lấy; các frame cuối không thấy tay trong vùng ký. | Ứng viên một tay cần xem toàn bộ video; nội dung là tên được đánh vần, chưa đại diện hội thoại ASL liên tục một tay. |
| `test_assets/p6/asl_stem_wiki/videos/822746339184516-689_9_17.mp4` — forest | 14,13 s | Hai tay cùng trong vùng ký tại khoảng 0,9 s, 9,7 s và 11,4 s. | Không phải ví dụ thuần một tay trên toàn clip. |
| `test_assets/p6/asl_stem_wiki/videos/9015595343713942-4183_10_24.mp4` — banana | 11,66 s | Hai tay cùng trong vùng ký, có tiếp xúc, tại khoảng 2,2–5,1 s. | Không phải ví dụ thuần một tay trên toàn clip. |

Đây là 6 clip thuộc hai pilot chính, không phải kiểm kê hình ảnh toàn bộ các video đã từng chạy trong dự án. Frame rate lấy từ OpenCV có thể khác rất nhỏ do metadata. Annotation STEM là câu tham khảo, chưa được người biết ASL xác minh tương ứng từng động tác; xem `docs/UNISIGN_OPENFS_FUSION_PILOT.md`.

## Nguồn hội thoại ứng viên

[Melmira: Growing up with cerebral palsy, khoảng 19:50](https://www.youtube.com/watch?v=hq54I4C4KaM&t=1190s) là video phỏng vấn có nhiều người, chuyển giữa khung đơn và khung nhóm. Quan sát trực tiếp các thời điểm khoảng 19:50, 19:59, 20:00 và 20:08 cho thấy cùng một khách mời sử dụng một bàn tay trong vùng ký, trong khi cánh tay còn lại vẫn hiện diện và có thay đổi vị trí. Mẫu này phù hợp để tiếp tục khảo sát giao tiếp thích ứng một tay; không khẳng định toàn bộ đoạn hay video tuyệt đối chỉ dùng một tay, cũng không suy luận tình trạng cá nhân từ hình ảnh. Phụ đề tiếng Anh xuất hiện trên hình và mô tả dẫn tới [transcript](https://docs.google.com/document/d/1uFEQVGn989nnipb_372RBW7oGtxp0mc6dG-nr7U3PYg/edit?usp=sharing). Transcript mở được trong trình duyệt; tiêu đề thể hiện bản sẵn sàng để rà soát, không chứng minh độ chính xác hay căn chỉnh. Một nguồn giáo dục mô tả Melmira là chương trình hội thoại ASL có bản quyền: https://asccc-oeri.org/open-educational-resources-by-c-id/ .

Chưa xem liên tục toàn bộ lượt ký, chưa xác minh nhãn theo thời gian bởi người biết ASL, chưa có quyền nghiên cứu/tái sử dụng được xác nhận và chưa tách clip. Không tính đây là bộ benchmark sẵn dùng hoặc bằng chứng model chạy tốt.

## Quyết định

Không kết luận video ASL một tay không tồn tại: có ít nhất nguồn hội thoại công khai đáng khảo sát. Đồng thời chưa tìm được bộ ASL liên tục một tay công khai, có nhãn đáng tin và điều kiện sử dụng rõ, đủ nhiều người ký để đánh giá độc lập. Không thay đổi mục tiêu của người dùng chỉ dựa trên việc chưa tìm thấy bộ đó.

Giữ mục tiêu giao tiếp hai chiều có hỗ trợ ASL một tay ở dạng nghiên cứu; demo đánh giá Uni-Sign trên ASL liên tục có nhãn riêng và ghi rõ chưa chứng minh hiệu năng một tay. Tập kiểm thử một tay cần tuyển/thu video hợp lệ với người biết ASL, người ký phù hợp và người xác nhận nhãn, tách người ký trước khi đo. Nếu không tiếp cận được dữ liệu phù hợp trong thời hạn dự án, phương án dự phòng là đổi phạm vi thành **giao tiếp ASL liên tục đa dạng cách ký, thử nghiệm một tay như nhánh khám phá**, hoặc **nhận diện fingerspelling một tay** nếu người dùng đồng ý mục tiêu đó; không giới thiệu cả hai như dịch ASL một tay đã hoàn thành.
