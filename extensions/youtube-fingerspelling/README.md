# Phụ đề thử nghiệm cho ASL Fingerspelling trên YouTube

Chrome extension Manifest V3 này mở một side panel cạnh video YouTube. Sau khi người dùng
bấm **Bắt đầu**, extension tự capture các cửa sổ video chồng lấp, gửi tới FastAPI local,
chờ output ổn định rồi nối gợi ý vào câu có thể chỉnh sửa.

Đây là công cụ thử nghiệm cho fingerspelling, không dịch câu ASL tự nhiên và không phát
prediction theo từng ký tự trong lúc cử chỉ đang diễn ra. Mỗi cửa sổ vẫn chờ endpoint
clip-level `/predict` hoàn tất. Output của model là từ gợi ý và có thể sai.

## Yêu cầu

- Chrome desktop 116 trở lên.
- Backend local tại `http://127.0.0.1:8000` và tối thiểu một model khả dụng.
- Video YouTube có nội dung fingerspelling. Extension không tải toàn bộ video hoặc dataset.

Khởi động API từ thư mục gốc repository trong PowerShell:

```powershell
$env:FSBOARD_CHECKPOINT = "checkpoints/bigru_ctc_motion_best.pt"
$env:FSBOARD_HAND_MODEL = "models/hand_landmarker.task"
uvicorn --app-dir . backend.app.main:app --host 127.0.0.1 --port 8000
```

Mở `http://127.0.0.1:8000/health` để xem trạng thái và danh sách `available_models`.
Extension chỉ hiện các model mà endpoint trả về; MiCT-RANet hiện chưa nằm trong API này.

Để bật bước gợi ý sửa từ, điền `OPENROUTER_API_KEY` vào file `.env` ở thư mục gốc dự án
rồi khởi động lại backend. Model mặc định là `openai/gpt-oss-20b`; có thể đổi bằng
`OPENROUTER_MODEL`. Backend chỉ gửi prediction dạng văn bản lên OpenRouter, không gửi video.
Nếu chưa có key hoặc OpenRouter gặp lỗi, extension tự dùng prediction nguyên bản.

## Cài extension unpacked

1. Mở `chrome://extensions` và bật **Developer mode**.
2. Chọn **Load unpacked**.
3. Chọn đúng thư mục `extensions/youtube-fingerspelling/`.
4. Mở trang video YouTube dạng `/watch` hoặc `/shorts/`, rồi bấm biểu tượng extension trên thanh công cụ để mở side panel từ chính tab đó. Thao tác này cho phép `tabCapture` được khởi tạo trên tab hiện tại.
5. Nếu Edge/Chrome hỏi quyền truy cập YouTube, chấp thuận quyền cho các trang YouTube để extension đọc URL tab; sau đó chọn model và bấm **Bắt đầu**. Quyền này được xin theo yêu cầu khi bạn bấm **Cấp quyền YouTube & làm mới** trong panel.

## Dùng thử

1. Phát video rồi bấm **Bắt đầu**. Extension tự tạo cửa sổ dài 6 giây mỗi 4 giây, chồng lấp
   2 giây để giảm khả năng cắt ngang một cử chỉ. Không cần bấm dừng từng đoạn.
2. Kết quả giống nhau ở hai cửa sổ liền nhau mới được xem là ổn định. Khi ổn định, chỉ phần
   văn bản được gửi tới `/correct-text` để OpenRouter gợi ý sửa; video không được gửi ra ngoài.
   Sau đó gợi ý tự nối vào **Câu đã ghép**. Có thể sửa câu nếu model đoán sai.
3. Dùng **Dùng gợi ý này** để ghép một output chỉ xuất hiện một lần; **Bỏ gợi ý** loại bỏ bản
   nháp đang xem. Dùng **Hoàn tác** để bỏ lần tự nối gần nhất, hoặc **Xóa** để làm sạch câu.
4. Bấm **Dừng** để kết thúc capture và bỏ các cửa sổ chưa xử lý. Gợi ý tạm thời mới nhất sẽ
   được ghép khi dừng. Giữ side panel mở trong lúc thử để
   theo dõi các kết quả và đoạn đang chờ.

## Dữ liệu và quyền

- Extension chỉ capture hình từ tab sau khi người dùng bấm **Bắt đầu**; không capture audio.
- Chỉ gửi clip tới backend loopback trên cùng máy. Backend hiện lưu file upload tạm trong
  lúc inference và xóa thư mục tạm khi request kết thúc.
- Draft, lịch sử và câu đã ghép chỉ giữ trong bộ nhớ panel hiện tại; đóng/reload panel sẽ xóa
  phần văn bản chưa sao chép. Extension không tải dataset, checkpoint hay MediaPipe model.
- Rời tab, đóng tab, hoặc điều hướng sang trang khác sẽ kết thúc capture và bỏ đoạn chưa gửi.

## Giới hạn cần biết

- Đây là live theo cửa sổ clip, chưa phải streaming từng frame/token. Mỗi output cần chờ model
  xử lý trọn cửa sổ; tốc độ có thể chậm hơn video và cửa sổ đang chờ có thể bị bỏ để giới hạn
  độ trễ.
- Tính ổn định hiện chỉ dựa trên hai output liên tiếp giống nhau; extension chưa phát hiện
  ranh giới từ/câu bằng mô hình ngôn ngữ ký hiệu.
- OpenRouter chỉ nhận văn bản sau bước ổn định và chỉ đưa ra gợi ý. Kết quả vẫn chưa được
  kiểm chứng transcript; hãy sửa câu đã ghép hoặc dùng **Hoàn tác** nếu gợi ý sai.
- Model trả ra text không chứng minh transcript chính xác. Hãy đối chiếu với nhãn chuẩn.
- Hiệu năng và chất lượng phụ thuộc model, preprocessing và nội dung video đầu vào.
- Nếu backend không sẵn sàng, kiểm tra `/health`, checkpoint, MediaPipe model và dependencies.
