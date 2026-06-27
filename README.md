# MAXA Render Minimal

## Deploy lên Render

### Cách 1: Deploy từ GitHub
1. Giải nén project này.
2. Đẩy toàn bộ file lên GitHub.
3. Vào Render -> New + -> Web Service.
4. Chọn repo GitHub.
5. Render sẽ tự đọc `render.yaml`.
6. Nhấn Deploy.

### Cách 2: Tạo Web Service thủ công
- Build Command: `pip install -r requirements.txt`
- Start Command: `gunicorn app:app`

## Chạy local
- on Mac:
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python app.py
```
- on Window:
```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
## API
- `GET /health`
- `POST /predict_stress`
- `POST /predict_emotion`
- `POST /predict_combined`

## Nhật ký cảm xúc 30 ngày (Emotion Diary)

Trang chính (`/`) là nhật ký cảm xúc: mỗi ngày người dùng nhập tên/mã và tải một
ảnh khuôn mặt; hệ thống suy luận cảm xúc (Happy/Neutral/Sad), **không lưu ảnh**,
chỉ lưu kết quả. Sau 30 ngày (tính từ lần ghi đầu tiên) khảo sát stress mở khóa và
sinh kết quả tổng hợp 4 mức (dùng lại luật `combine_rule`).

### Biến môi trường bắt buộc
- `DATABASE_URL` — chuỗi kết nối Postgres của Supabase (hỗ trợ cả `postgres://`,
  được tự chuẩn hóa sang `postgresql://`). Khi chạy thử cục bộ có thể dùng
  `sqlite:///diary_dev.db`.
- `SECRET_KEY` — chuỗi ngẫu nhiên dài để ký session cookie đăng nhập. **Bắt buộc**;
  app sẽ không khởi động nếu thiếu.
- `COOKIE_SECURE` — đặt `1` ở môi trường production (HTTPS) để cookie chỉ gửi qua
  HTTPS. Để trống khi test cục bộ qua http.

### Đăng nhập (Auth)
Đăng nhập bằng tài khoản là **bắt buộc**; mỗi tài khoản sở hữu đúng một nhật ký
(username chính là `user_key`). Tự đăng ký mở (username + mật khẩu ≥ 8 ký tự).
Danh tính lấy từ session cookie — các endpoint nhật ký bỏ qua `user_key` do client
gửi.
- `POST /api/register` — `{username, password}`, tự đăng nhập sau khi tạo
- `POST /api/login` — `{username, password}`
- `POST /api/logout`
- `GET /api/me` — `{username}` nếu đã đăng nhập, ngược lại 401

### API nhật ký (yêu cầu đăng nhập)
- `GET /api/state` — trạng thái hành trình + tóm tắt 30 ngày
- `POST /api/checkin` — multipart `image`, ghi nhật ký hôm nay
- `POST /api/survey` — JSON 20 câu trả lời, mở sau 30 ngày
- `GET /api/result` — kết quả tổng hợp cuối cùng

### Kiến trúc
- `emotion.py` / `stress.py` / `rules.py` — mô hình + luật (tách từ `app.py`)
- `db.py` / `diary_repository.py` — lưu trữ (SQLAlchemy, SQLite cho test)
- `diary_logic.py` — chấm điểm cảm xúc + máy trạng thái 30 ngày (thuần, dễ test)
- `diary_service.py` / `diary_routes.py` — điều phối + API blueprint
- `templates/diary.html` + `static/diary.js` — giao diện tối giản (Chart.js)

### Mô hình ảnh (ONNX, nhẹ)
Mô hình cảm xúc EfficientNet-B0 chạy qua **onnxruntime** (`model_weights.onnx`),
không cần torch lúc chạy — đủ nhẹ cho gói free 512MB. File `.onnx` được tạo một
lần từ `model_weights.pth` bằng `tools/convert_to_onnx.py` (cần cài torch cục bộ
để chuyển đổi; torch KHÔNG có trong `requirements.txt`).

### Chạy test
```bash
pip install -r requirements.txt
pytest          # cần onnxruntime + h5py cho tests/test_domain.py
```

## Lưu ý
- Nếu label mô hình thật khác thứ tự hiện tại, sửa trong:
  - `stress.py` → `STRESS_LABELS`
  - `emotion.py` → `EMOTION_LABELS`
- Lần build đầu trên Render nhẹ và nhanh hơn nhiều (onnxruntime thay cho torch).
