# Phân tích dữ liệu Inside Airbnb — Toronto

Bài tập lớn môn Lập trình xử lý dữ liệu.

Nhóm phân tích dữ liệu Inside Airbnb của Toronto theo bốn snapshot, thực hiện
kiểm tra chất lượng dữ liệu, phân tích review bằng LLM, so sánh với baseline,
tính KPI và trực quan hóa kết quả.

## 1. Dữ liệu và phạm vi

- **Thành phố:** Toronto, Canada.
- **Đơn vị tiền tệ:** CAD.
- **Nguồn dữ liệu:** [Inside Airbnb](https://insideairbnb.com/get-the-data/).
- **Giấy phép dữ liệu:** CC BY 4.0.
- **Mã dữ liệu của nhóm:** `DSE2049-C02-G05-toronto`.

Bốn snapshot được phân công:

| STT | Snapshot |
|---:|---|
| 1 | 2025-09-11 |
| 2 | 2025-12-12 |
| 3 | 2026-03-19 |
| 4 | 2026-06-15 |

Theo sheet phân công, nhóm sử dụng cùng 1.000 listing và 5.000 review
được giao ở mỗi snapshot. Mẫu phân tích LLM gồm 1.000 review, trong đó
100 review được đánh dấu để gán nhãn tay.

Các kết quả phân tích phản ánh **mẫu dữ liệu được phân công cho nhóm**,
không mặc nhiên đại diện cho toàn bộ listing và review của Toronto.

Theo hướng dẫn phân công, các KPI sử dụng giá chỉ dùng snapshot
**2026-06-15**. Các KPI khác được tính theo những snapshot được cấu hình.

## 2. Đầu vào cần chuẩn bị

Trước khi chạy pipeline, cần có:

- `phan_cong.xlsx` tại thư mục gốc repo: chứa thông tin phân công listing,
  review và vùng phân tích.
- `configs/toronto.yaml`: chứa thành phố, snapshot, đường dẫn và tham số
  cho QA, LLM, KPI và trực quan hóa.
- `data/samples/manual_labels.csv`: chứa nhãn tay để đánh giá LLM và baseline.
- API key Gemini trong biến môi trường hoặc file `.env` nếu cần gọi API.

Pipeline đọc file phân công và tự tạo:

```text
listing_ids.csv
review_ids.csv
analysis_areas.csv
```

## 3. Môi trường và cài đặt

Phiên bản Python đã sử dụng: **3.13.5**, được ghi trong `.python-version`.

Các thư viện cần thiết được ghi và ghim phiên bản trong `requirements.txt`.

### Windows PowerShell

Tạo và kích hoạt môi trường ảo:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Cài đặt thư viện:

```powershell
python -m pip install -r requirements.txt
```

Kiểm tra phiên bản Python:

```powershell
python --version
```

## 4. Cấu hình Gemini API

Đặt `GEMINI_API_KEY` trong file tự tạo `.env` theo hướng dẫn tại
`.env.example`.

## 5. Chạy pipeline

```powershell
# Chạy toàn bộ pipeline
python run_pipeline.py --config configs/toronto.yaml

# Chỉ dùng kết quả LLM đã có trong cache
python run_pipeline.py --config configs/toronto.yaml --skip-llm

# Bỏ qua cache cũ và gọi lại LLM
python run_pipeline.py --config configs/toronto.yaml --refresh-llm

# Chỉ tạo các CSV từ file phân công
python run_pipeline.py --config configs/toronto.yaml --assignment-only

# Chạy QA từ các file filtered đã có
python run_pipeline.py --config configs/toronto.yaml --qa-only

# Tính lại KPI từ dữ liệu đã xử lý
python run_pipeline.py --config configs/toronto.yaml --kpi-only

# Vẽ lại hình từ KPI và dữ liệu đã có
python run_pipeline.py --config configs/toronto.yaml --viz-only

# Tải lại dữ liệu và chạy pipeline
python run_pipeline.py --config configs/toronto.yaml --force-download

# Chạy pipeline và tạo thêm bộ sample
python run_pipeline.py --config configs/toronto.yaml --prepare-samples
```

`--skip-llm` cần cache có đủ kết quả cho các bước sau.

`--refresh-llm` gọi lại API và có thể tốn hạn mức hoặc chi phí.

## 6. Luồng xử lý

```text
Đọc file phân công
        ↓
Tải dữ liệu và lọc theo ID của nhóm
        ↓
Kiểm tra và làm sạch dữ liệu — QA
        ↓
Trích xuất review bằng LLM và ước tính chi phí
        ↓
Dự đoán bằng baseline không dùng LLM
        ↓
Đánh giá LLM và baseline bằng nhãn tay
        ↓
Tính KPI
        ↓
Tạo biểu đồ
```

Các tham số về thành phố, snapshot, QA, LLM, KPI và trực quan hóa được đọc
từ file YAML.

## 7. Kiểm tra và làm sạch dữ liệu — QA

Với mỗi snapshot, dữ liệu `listings`, `calendar` và `reviews` được kiểm tra
về khóa, giá trị thiếu, kiểu dữ liệu, phạm vi giá trị và tính nhất quán.

Kết quả kiểm tra được lưu bằng các cột `qa_*`; các cột `fix_*` ghi nhận
đặc điểm của văn bản được làm sạch. Với cấu hình hiện tại, dữ liệu sau QA
vẫn giữ các dòng ban đầu. Khi tính KPI, pipeline lọc dữ liệu theo những cờ
liên quan đến từng chỉ số.

| Nhóm | Quy tắc / điều kiện | Lý do | Cách xử lý |
|---|---|---|---|
| Khóa dữ liệu | `qa_key_missing`: thiếu thành phần của khóa | Không thể định danh bản ghi đầy đủ | Gắn cờ; dòng liên quan bị loại khi tính KPI theo bộ lọc tương ứng |
| Khóa dữ liệu | `qa_duplicate_key`: khóa bị trùng trong cùng snapshot | Tránh tính lặp bản ghi | Gắn cờ tất cả dòng thuộc khóa trùng; giữ lại trong file QA |
| Snapshot | `qa_snapshot_mismatch`: `snapshot_date` khác snapshot đang xử lý | Kiểm tra dữ liệu thuộc đúng mốc | Gắn cờ; loại khỏi KPI theo bộ lọc tương ứng |
| Listings | `qa_outside_area`: tọa độ nằm ngoài hình chữ nhật của `analysis_area` được gán | Kiểm tra tính nhất quán về vị trí | Gắn cờ; loại listing khỏi dữ liệu đầu vào KPI theo bộ lọc hiện tại |
| Listings | `qa_price_missing`, `qa_price_parse_error`, `qa_price_non_positive` | Phát hiện giá thiếu, sai định dạng hoặc không lớn hơn 0 | Gắn cờ; không dùng giá không hợp lệ để tính KPI giá |
| Listings | `qa_price_too_low`, `qa_price_too_high`: giá dưới 30 hoặc trên 1.560 CAD theo cấu hình hiện tại | Nhận diện giá cần xem xét | Gắn cờ; giá vẫn được dùng trong KPI giá nếu hợp lệ theo quy tắc hiện tại |
| Listings | `qa_range_review_scores_rating`: điểm ngoài phạm vi cấu hình hoặc không chuyển được sang số | Tránh tính điểm đánh giá không hợp lệ | Không dùng giá trị điểm bị cờ cho KPI điểm; không nhất thiết loại listing khỏi KPI khác |
| Calendar | `qa_bad_date`, `qa_bad_available` | Kiểm tra ngày và trạng thái `available` | Gắn cờ; loại dòng khỏi KPI lịch khi cờ liên quan xuất hiện |
| Calendar | `qa_calendar_min_gt_max`: số đêm tối thiểu lớn hơn số đêm tối đa | Phát hiện điều kiện đặt phòng mâu thuẫn | Gắn cờ; không tự loại dòng khỏi KPI tính theo `available` |
| Reviews | `fix_comment_newline`, `fix_comment_html` | Theo dõi đặc điểm văn bản trước khi làm sạch | Giữ `comments` gốc và tạo `comments_clean` |
| Reviews | `qa_comment_empty`, `qa_comment_short`, `qa_comment_no_letters`, `qa_comment_automated` | Nhận diện review rỗng, ngắn, không có chữ hoặc có mẫu thông báo tự động | Gắn cờ; việc sử dụng tiếp phụ thuộc bước xử lý sau |
| Liên kết | `qa_listing_not_in_snapshot` | Kiểm tra `listing_id` có xuất hiện trong listings cùng snapshot | Gắn cờ; với KPI lịch, dòng có cờ này bị loại |

Một số lưu ý:

- Với `price_only_price_snapshot: true`, quy tắc QA giá được áp dụng ở
  snapshot giá được cấu hình; các trường hợp bỏ qua ghi trong
  `reports/qa_skipped.csv`.
- Một `review_id` xuất hiện ở nhiều snapshot không tự động là trùng khóa
  trong cùng snapshot. Tập ID giữa các mốc được đối chiếu riêng.
- Một dòng có thể mang nhiều cờ QA. Không cộng số dòng của từng cờ để tính
  tổng số dòng có vấn đề; dùng `qa_any_issue` để đếm các dòng có ít nhất
  một cờ.
- Các cột `fix_*` không được tính là lỗi trong `qa_any_issue`.

### Báo cáo QA

- `reports/qa_report.csv`: tổng hợp cờ QA, số dòng và tác động trước/sau QA
  đối với một số KPI.
- `reports/qa_checks.csv`: các kiểm tra số lượng và tính nhất quán.
- `reports/qa_skipped.csv`: các quy tắc không được áp dụng, kèm lý do.

Phần tác động KPI trước/sau QA hiện được tính cho `avg_review_score` ở các
snapshot và `median_price` ở snapshot giá.

## 8. Phân tích LLM và baseline

### LLM

LLM sử dụng cột `comments_clean` sau QA và trích xuất:

- `sentiment`: `positive`, `mixed` hoặc `negative`.
- `aspects_positive`: danh sách khía cạnh được khen.
- `aspects_negative`: danh sách khía cạnh bị chê.
- `language`: mã ngôn ngữ.

Danh sách khía cạnh được cấu hình trong `configs/toronto.yaml`.

Kết quả được lưu tại:

```text
data/processed/llm_results.csv
data/processed/llm_cache.jsonl
```

Cache giúp sử dụng lại kết quả hợp lệ khi model, prompt và schema tương ứng.
Các review lặp giữa các snapshot vẫn có thể xuất hiện thành nhiều dòng trong
`llm_results.csv`, mỗi dòng gắn với snapshot của nó.

### Baseline và đánh giá

Baseline không dùng LLM: sử dụng từ khóa và quy tắc để dự đoán cảm xúc,
khía cạnh; ngôn ngữ được xác định bằng công cụ nhận diện ngôn ngữ.

Kết quả baseline được lưu tại:

```text
data/processed/baseline_results.csv
```

LLM và baseline được so sánh trên cùng bộ nhãn tay. Kết quả đánh giá gồm:

```text
reports/evaluation_summary.csv
reports/evaluation_details.csv
reports/evaluation_errors.csv
```

Ước tính chi phí xử lý review bằng LLM được ghi tại:

```text
reports/llm_cost.csv
```

Đơn giá dùng cho ước tính được cấu hình trong YAML. Ước tính không phải là
hóa đơn thực tế; cần đối chiếu model, mức giá, thời điểm và số token sử dụng.

## 9. KPI và trực quan hóa

Các bảng KPI được tạo trong `data/processed/`, gồm KPI theo:

- `neighbourhood_cleansed`: khu vực trong dữ liệu Inside Airbnb.
- `analysis_area`: tám vùng phân tích A01–A08 được phân công.

Một số chỉ số được tính trong các bảng hiện tại:

- Số review trung bình 30 ngày trên mỗi listing.
- Tỷ lệ ngày có thể đặt trong cửa sổ calendar được cấu hình.
- Tỷ lệ listing yêu cầu số đêm tối thiểu từ ngưỡng cấu hình.
- Trung vị số đêm tối thiểu và điểm đánh giá trung bình.
- Giá niêm yết trung vị ở snapshot giá.
- Tỷ lệ review tiêu cực và các tỷ lệ liên quan đến khía cạnh bị chê từ LLM.

Các bảng KPI có tên bắt đầu bằng:

```text
data/processed/kpi_*.csv
```

Hình được sinh tự động vào:

```text
figures/
```

Các góc nhìn gồm không gian, thời gian, kết quả LLM và so sánh kết quả đánh
giá. Các vùng A01–A08 là vùng phân tích được phân công, không phải ranh giới
hành chính.

Ngày calendar không sẵn có không nhất thiết là ngày đã có khách đặt; chủ nhà
cũng có thể khóa lịch. Kết quả LLM là dự đoán và cần được diễn giải cùng kết
quả đánh giá bằng nhãn tay.

## 10. Các tệp đầu ra chính

| Đường dẫn | Nội dung |
|---|---|
| `data/processed/<snapshot>/*_qa.csv.gz` | Dữ liệu sau QA theo từng snapshot |
| `data/processed/llm_results.csv` | Kết quả trích xuất LLM |
| `data/processed/baseline_results.csv` | Kết quả baseline |
| `data/processed/kpi_*.csv` | Các bảng KPI |
| `reports/qa_report.csv` | Tổng hợp QA và tác động KPI trước/sau |
| `reports/qa_checks.csv` | Kiểm tra số lượng và tính nhất quán |
| `reports/qa_skipped.csv` | Quy tắc QA được bỏ qua và lý do |
| `reports/evaluation_summary.csv` | Chỉ số đánh giá LLM và baseline |
| `reports/evaluation_details.csv` | Chi tiết kết quả đánh giá |
| `reports/evaluation_errors.csv` | Các trường hợp phục vụ phân tích lỗi |
| `reports/llm_cost.csv` | Ước tính chi phí LLM |
| `figures/` | Biểu đồ sinh tự động |

## 11. Khai báo sử dụng AI

Tệp `AI_USAGE.md` tại thư mục gốc repo ghi nhận việc sử dụng AI, gồm công cụ,
mục đích, các prompt chính, lỗi được phát hiện và cách nhóm kiểm chứng.