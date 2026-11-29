# Phase 1: Kiểm kê dữ liệu ASL một tay

Ngày: 2026-11-09. Trạng thái: **ĐANG LÀM**. Đã kiểm kê một phần dữ liệu và lập manifest ứng viên; chưa đủ điều kiện hoàn thành bộ đánh giá ASL liên tục một tay.

## Những gì đã có

- [Manifest ứng viên](phase1_candidate_manifest.csv) liệt kê ba clip How2Sign, hai clip ASL STEM Wiki đã dùng trong pilot, một clip FSBoard, một clip ChicagoFSWild và một playlist ứng viên. Đường dẫn local trong manifest tính từ thư mục gốc repo.
- Manifest `test_assets/video_style_benchmark/manifest.csv` có 26 mục theo nhóm: 12 FSBoard, 8 ChicagoFSWild, 5 clip câu ASL trộn ký hiệu, 1 clip hướng dẫn bảng chữ. Đây là phân nhóm theo manifest cũ; không phải 26 clip ASL một tay được xác minh.
- Có 15 MP4 câu ASL STEM Wiki trong `test_assets/p6/asl_stem_wiki/videos`, cùng `fs_test.csv` chứa câu tiếng Anh và span đánh vần. Có 6 MP4 trong `test_assets/p6/self_intro`, gồm 3 clip thử Uni-Sign và các phiên bản clip Karen. Các clip được dùng trước không phải tập test độc lập mới.
- Metadata How2Sign cho ba clip pilot có bản tiếng Anh, FPS và số frame, nhưng trường signer để trống. Bản tiếng Anh là tham khảo; dự án How2Sign lưu ý ranh giới clip và bản dịch có thể không căn chỉnh hoàn hảo. [Nguồn How2Sign](https://how2sign.github.io/).
- FSBoard và ChicagoFSWild trong manifest cũ thuộc bài toán **fingerspelling**. Có thể giữ để đối chứng OpenFS, không dùng làm nhãn cho ASL liên tục một tay.

## Nguồn ứng viên cần xác minh

[Playlist phỏng vấn Melmira](https://youtube.com/playlist?list=PLYPtQ8w08FgvDCKfcbhcfGj1a9ggLuAcm) được [một thành viên cộng đồng giới thiệu](https://www.reddit.com/r/deaf/comments/s7fny4/accessibility_of_american_sign_language_for_one/) là có người thường ký một tay do hạn chế vận động tay còn lại. Thông tin đó là mô tả của cộng đồng; phần kiểm tra trực tiếp và những điều chưa xác minh được ghi bên dưới.

### Kiểm tra trực tiếp ngày 2026-11-09

- Playlist trên YouTube hiển thị ba video của Melissa Elmira Yingst, độ dài lần lượt khoảng 40, 33 và 25 phút. [Nguồn giáo dục ASL](https://asccc-oeri.org/open-educational-resources-by-c-id/) mô tả Melmira là chương trình hội thoại ASL và có bản quyền.
- Đã mở video đầu [Growing up with cerebral palsy](https://www.youtube.com/watch?v=hq54I4C4KaM&t=1198s). Tại khoảng **19:58 và 20:00**, hai ảnh quan sát cho thấy một khách mời đang cử động một bàn tay để ký; cánh tay còn lại hiện diện và thay đổi vị trí. Đây chỉ là quan sát hai thời điểm, chưa xác định toàn bộ lượt nói hay toàn video là một tay; không suy ra tình trạng vận động của người trong ảnh.
- Phụ đề tiếng Anh hiển thị trực tiếp trên video; mô tả video có [liên kết transcript](https://docs.google.com/document/d/1uFEQVGn989nnipb_372RBW7oGtxp0mc6dG-nr7U3PYg/edit?usp=sharing). Lượt đầu công cụ web không mở được, lượt sau trình duyệt mở được tài liệu; tiêu đề cho thấy đây là bản chờ rà soát. Chưa có nhãn đã đối chiếu từng câu hoặc timestamp căn chỉnh; chưa xác nhận phụ đề là ground truth.
- Khoảng **07:59 và 11:59** xuất hiện một khách mời khác với cả hai bàn tay trong khung, nên không gán nhãn toàn video là một tay. Video có nhiều người và chuyển khung; muốn đánh giá phải xác định người và khoảng thời gian cụ thể.
- Mô tả video nêu tên ba khách mời nhưng chưa xác minh danh tính từng người trên hình. Giữ ứng viên ẩn danh; quyền dùng video để nghiên cứu/tải lại chưa được xác nhận. Không tải video và không chạy model.

Do đó `melmira_hq54_1958` trong manifest là **ứng viên quan sát**, chưa phải một đoạn benchmark đủ nhãn, chưa có phân tập và không thể dùng để tính độ chính xác.

Lượt kiểm tra tiếp theo đã xem 8 frame rải đều cho mỗi clip trong hai pilot Uni-Sign: 5/6 clip có hai tay cùng trong vùng ký tại ít nhất một frame được lấy mẫu; clip còn lại chỉ thấy một tay ở các frame mẫu nhưng chủ yếu đánh vần tên. Không suy luận cho toàn dataset hoặc mọi thời điểm trong video. Xem chi tiết và timestamp tại `docs/PHASE_1_REVIEW_ONE_HAND_VIDEOS.md`.

[Isharah-Selfie](https://arxiv.org/abs/2610.33200) là nguồn tham khảo kỹ thuật về câu ký liên tục khi quay selfie một tay, nhưng dùng ngôn ngữ ký hiệu Saudi/Arabic, không phải ASL; không đưa vào benchmark ASL.

## Điều kiện còn thiếu

1. Xem từng ứng viên, xác định đoạn liên tục, số tay thực sự tham gia, thông tin người ký khi được cung cấp và ngôn ngữ; không suy đoán tình trạng khuyết tật từ hình ảnh.
2. Xác minh transcript phù hợp với từng đoạn cùng người biết ASL, ghi các cách dịch hợp lệ và ý nghĩa thiết yếu. Cần xác định điều kiện sử dụng hoặc sự đồng ý phù hợp trước khi thu thập và sử dụng.
3. Có nhiều người ký và clip phù hợp, sau đó tách dev/test theo người ký; hiện `phan_chia=chua_phan`, không có tập test ASL một tay đã xác minh. Các clip pilot đã xem kết quả chỉ dùng phát triển/đối chứng, không dùng làm held-out độc lập.
4. Chạy Uni-Sign trên test chỉ sau khi cố định nhãn và phân chia; ghi lỗi nội dung thiết yếu, thời gian và output gốc. Các câu ở Phase 0 là ý định tham khảo, không phải nhãn cho bất kỳ clip nào.

Không có dữ liệu mới được tải, không chạy model hay đo chất lượng mới trong phase này. Để hoàn thành phase cần nguồn video và nhãn được xác minh; kiểm kê này không chứng minh model hiểu ASL một tay.
