## Cài đặt

### Windows PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```
### Tái tạo dữ liệu sau khi clone

Sau khi clone repo và cài môi trường theo hướng dẫn trên, chạy:

```powershell
python run_pipeline.py --config configs/toronto.yaml --prepare-samples
```

Lệnh này đọc `phan_cong.xlsx`, tạo CSV phân công, tải hoặc kiểm tra dữ liệu
nguồn của bốn snapshot, lọc đúng ID được giao, rồi tạo bộ mẫu phát triển.
Lần đầu cần Internet và tải các tệp nguồn đầy đủ trước khi chọn mẫu nhỏ.
Các tệp nguồn hợp lệ đã có sẽ được dùng lại ở lần chạy tiếp theo.

`data/raw/` và `data/samples/` không được đưa lên GitHub. Pipeline tự tạo lại
thư mục và các tệp sau trong `data/samples/`:

- `listings_sample.csv`
- `calendar_sample.csv`
- `reviews_sample.csv`
- `sample_manifest.json`

Tham số chọn mẫu nằm trong `prepare` và `seed` của cấu hình YAML. Dùng cùng
đầu vào, cấu hình và môi trường để tái tạo bộ mẫu nhất quán.

Nếu chỉ cần tải và lọc dữ liệu, chạy không có cờ tạo mẫu:

```powershell
python run_pipeline.py --config configs/toronto.yaml
```

Bộ mẫu phát triển được sinh tự động khác với nhãn tay do nhóm gán. Nhãn tay
cần được bàn giao riêng; có thể lưu ở `annotations/` để không bị quy tắc bỏ
qua `data/samples/` che mất. Cache LLM cũng cần được cung cấp nếu muốn chạy
phân tích bằng kết quả đã lưu.

### Các chế độ LLM dự kiến

`--skip-llm` và `--refresh-llm` là các chế độ dự kiến khi tích hợp module LLM;
parser hiện tại chưa hỗ trợ hai cờ này.



