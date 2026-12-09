# DocShift — Website Chuyển đổi PDF ↔ Word

Ứng dụng web hiện đại chạy cục bộ giúp chuyển đổi nhanh chóng giữa **PDF sang Word (.docx)** và **Word (.docx / .doc) sang PDF** bằng **Python + FastAPI**.

## Tính năng chính

- **PDF → Word (`.docx`)**: Sử dụng `pdf2docx`, giữ nguyên đoạn văn, bố cục, bảng biểu và hình ảnh.
- **Word (`.docx`, `.doc`) → PDF**: Tự động chọn công cụ tốt nhất có sẵn trên máy:
  1. **Microsoft Word** (`docx2pdf`) — chất lượng chuẩn xác nhất nếu máy có cài Microsoft Office.
  2. **LibreOffice** (`soffice --headless`) — chất lượng cao, đa nền tảng.
  3. **ReportLab** — fallback thuần Python (tự động nạp font Unicode tiếng Việt) để luôn hoạt động ngay cả khi chưa cài Office/LibreOffice.
- **Chuyển đổi hàng loạt**: Kéo thả nhiều tệp cùng lúc (tối đa 20 tệp / lượt, 50 MB / tệp); nhiều tệp sẽ tự động nén thành tệp `.zip`.
- **Bảo mật cục bộ**: Xử lý trực tiếp trên máy của bạn và tự động xóa tệp tạm sau khi tải xuống.
- **Giao diện hiện đại**: Hỗ trợ tiếng Việt, chế độ Sáng / Tối, thanh tiến trình và lịch sử chuyển đổi trong phiên.

## Cách chạy nhanh (Windows)

### Cách 1: Nhấn đúp `start.bat` (Khuyên dùng)
Chỉ cần mở thư mục dự án và nhấn đúp vào tệp **`start.bat`**. Script sẽ tự động:
1. Tạo môi trường ảo `.venv`
2. Cài đặt các thư viện cần thiết từ `requirements.txt`
3. Khởi động máy chủ và mở trình duyệt tại `http://127.0.0.1:8000`

### Cách 2: Chạy thủ công qua Terminal / PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app:app --host 127.0.0.1 --port 8000
```

Sau đó mở trình duyệt và truy cập: **http://127.0.0.1:8000**

## Cấu trúc dự án

```text
word_pdf/
├── app.py              # Máy chủ FastAPI & API chuyển đổi (/api/convert, /api/health)
├── converter.py        # Logic chuyển đổi PDF <-> Word với cơ chế fallback tự động
├── requirements.txt    # Danh sách thư viện Python
├── start.bat           # Script khởi chạy nhanh 1-click trên Windows
├── README.md           # Hướng dẫn sử dụng
└── static/
    ├── index.html      # Giao diện người dùng
    ├── style.css       # Giao diện hiện đại (Light/Dark mode, responsive)
    └── app.js          # Xử lý kéo thả, tải lên, tiến trình và lịch sử
```

## Mẹo để đạt chất lượng Word → PDF tốt nhất

- Nếu máy Windows đã cài **Microsoft Word**, hệ thống sẽ tự động dùng Microsoft Word để xuất PDF chuẩn 100% định dạng.
- Nếu không cài Microsoft Word, bạn có thể cài miễn phí **LibreOffice** để giữ nguyên bố cục phức tạp tốt hơn chế độ fallback mặc định.
