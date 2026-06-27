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

### API nhật ký
- `GET /api/state?user_key=` — trạng thái hành trình + tóm tắt 30 ngày
- `POST /api/checkin` — multipart `user_key` + `image`, ghi nhật ký hôm nay
- `POST /api/survey` — JSON `user_key` + 20 câu trả lời, mở sau 30 ngày
- `GET /api/result?user_key=` — kết quả tổng hợp cuối cùng

### Kiến trúc
- `emotion.py` / `stress.py` / `rules.py` — mô hình + luật (tách từ `app.py`)
- `db.py` / `diary_repository.py` — lưu trữ (SQLAlchemy, SQLite cho test)
- `diary_logic.py` — chấm điểm cảm xúc + máy trạng thái 30 ngày (thuần, dễ test)
- `diary_service.py` / `diary_routes.py` — điều phối + API blueprint
- `templates/diary.html` + `static/diary.js` — giao diện tối giản (Chart.js)

### Chạy test
```bash
pip install -r requirements.txt
pytest          # cần torch + h5py cho tests/test_domain.py
```

## Lưu ý
- Nếu label mô hình thật khác thứ tự hiện tại, sửa trong:
  - `stress.py` → `STRESS_LABELS`
  - `emotion.py` → `EMOTION_LABELS`
- Render free có thể mất vài phút lần đầu vì cài `torch` và `torchvision`.
