# Phân tích dữ liệu Inside Airbnb — Toronto

Bài tập lớn môn Lập trình xử lý dữ liệu.

Nhóm đóng vai quỹ đầu tư và vận hành căn hộ lưu trú, phân tích dữ liệu Inside
Airbnb của Toronto theo bốn snapshot. Pipeline kiểm tra chất lượng dữ liệu,
phân tích review bằng LLM, so sánh với baseline, tính KPI và tạo biểu đồ.

## Phân công thành viên

| Thành viên | Phần phụ trách |
|---|---|
| Lê Đức Huy | Xây dựng và tích hợp pipeline; trực quan hóa dữ liệu và kết quả. |
| Nguyễn Hải Lâm | Kiểm tra, làm sạch dữ liệu (QA); xây dựng và tính các KPI. |
| Trần Huy Hòa | Phân tích review bằng LLM; xây dựng baseline; gán nhãn tay review. |

## 1. Dữ liệu và phạm vi

- **Thành phố:** Toronto, Canada.
- **Đơn vị tiền tệ:** CAD.
- **Nguồn dữ liệu:** [Inside Airbnb](https://insideairbnb.com/get-the-data/).
- **Giấy phép dữ liệu:** CC BY 4.0.
- **Mã dữ liệu của nhóm:** `DSE2049-C02-G05-toronto`.

Bốn snapshot đang sử dụng trong `configs/toronto.yaml`:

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
**2026-06-15**. KPI listings/calendar được tính theo bốn snapshot cấu hình;
KPI LLM được tính tại `llm_snapshot`, hiện là **2026-06-15**.

## 2. Đầu vào cần chuẩn bị

Trước khi chạy pipeline, cần có:

- `phan_cong.xlsx` tại thư mục gốc repo: chứa thông tin phân công listing,
  review và vùng phân tích.
- `configs/toronto.yaml`: chứa thành phố, snapshot, đường dẫn và tham số
  cho QA, LLM, KPI và trực quan hóa.
- `data/samples/manual_labels.csv`: chứa nhãn tay để đánh giá LLM và baseline.
- `data/processed/llm_cache.jsonl`: cache kết quả LLM. Cần có cache
  phù hợp nếu muốn chạy lại mà không gọi API.
- API key Gemini trong biến môi trường hoặc file `.env`: cần khi
  pipeline phải gọi API để xử lý review chưa có kết quả phù hợp trong cache.

Pipeline đọc file phân công và tự tạo:

```text
listing_ids.csv
review_ids.csv
analysis_areas.csv
```

Ba CSV phân công được tạo lại từ Excel và không cần commit. Dữ liệu gốc được
tải vào `data/raw/`, thư mục này đã nằm trong `.gitignore`.

## 3. Môi trường và cài đặt

Phiên bản Python đã sử dụng: **3.13.5**, được ghi trong `.python-version`.

Các thư viện cần thiết được ghi và ghim phiên bản trong `requirements.txt`.

### Windows PowerShell

Tạo và kích hoạt môi trường ảo:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1

# Dùng UTF-8 cho Python trong phiên PowerShell hiện tại.
$env:PYTHONUTF8 = "1"
```

Khi mở phiên PowerShell mới, kích hoạt lại `.venv` và đặt lại `PYTHONUTF8`.
Thiết lập này giúp tránh lỗi mã hóa khi Python in tiếng Việt trên một số
môi trường Windows.

Cài đặt thư viện:

```powershell
python -m pip install -r requirements.txt
```

Kiểm tra phiên bản Python:

```powershell
python --version
```

## 4. Cấu hình Gemini API

Không cần API key nếu cache đã có đầy đủ kết quả khớp với cấu hình và code
hiện tại. Khi cần gọi lại Gemini, đặt `GEMINI_API_KEY` qua biến môi trường
hoặc tạo file `.env` theo `.env.example`; không commit key thật. Giá trị trong
biến môi trường được ưu tiên nếu đồng thời có trong `.env`.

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

Lệnh mặc định ưu tiên kết quả trong cache; nếu thiếu cache, nó tìm API key để
gọi Gemini. `--skip-llm` chỉ đọc cache và không gọi API, nhưng cache thiếu hoặc
không khớp có thể khiến kết quả không đầy đủ và các bước sau không hoàn tất.
`--refresh-llm` bỏ qua cache cũ để gọi lại API, cần key và có thể tốn hạn mức
hoặc chi phí. Không dùng `--refresh-llm` để kiểm thử không có API key.

Các chế độ chạy riêng có đầu vào cần chuẩn bị:

- `--qa-only`: cần các file `*_filtered.csv.gz` và ba CSV phân công đã được tạo.
- `--kpi-only`: cần dữ liệu QA và `data/processed/llm_results.csv` phù hợp.
- `--viz-only`: cần các bảng KPI theo neighbourhood,
  `data/processed/llm_results.csv`, `reports/evaluation_summary.csv`
  và dữ liệu listings sau QA ở các snapshot liên quan.
- Nếu `viz.draw_map: true`, cần thêm `analysis_areas.csv` và hai bảng
  `data/processed/kpi_price_by_analysis_area.csv`,
  `data/processed/kpi_listings_calendar_by_analysis_area.csv`.
  Nếu GeoJSON của snapshot bản đồ chưa có trong `data/raw/`, bước vẽ
  bản đồ sẽ tải file này và cần kết nối mạng.
- `--prepare-samples`: chạy sau pipeline đầy đủ, không phải chế độ chỉ tạo mẫu.

Để kiểm tra khả năng chạy lại, clone repo vào thư mục mới, cài môi trường theo
README và chạy lệnh mặc định. Khi kiểm thử không có key, bảo đảm môi trường
không có `GEMINI_API_KEY` và bản clone không có `.env` chứa key. Lần chạy đầu
cần mạng để tải dữ liệu nguồn và có thể cần tải GeoJSON.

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
| Listings | `qa_reviews_l30d_missing`, `qa_reviews_l30d_parse_error`, `qa_reviews_l30d_bad_domain` | Kiểm tra số review 30 ngày thiếu, sai kiểu, âm hoặc không nguyên | Gắn cờ; tạo `number_of_reviews_l30d_clean`, chỉ loại giá trị không hợp lệ khỏi trung bình review |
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

Với bộ dữ liệu phân công hiện tại, 1.000 review mẫu LLM có cùng nội dung
và kết quả tại cả bốn snapshot. Vì vậy, 4.000 dòng không phải 4.000
review độc lập và không được dùng để suy ra xu hướng sentiment theo
snapshot. KPI LLM dùng mốc 2026-06-15 để ghép thông tin listing và
khu vực tại mốc đó.

Khóa cache được tạo từ model, prompt và schema; prompt chứa nội dung review và
danh sách aspect. Vì vậy, thay đổi một trong các thành phần này có thể làm
cache không còn khớp. `input_tokens`, `output_tokens` và `thought_tokens` ghi
usage của kết quả được lưu; các cột `run_*_tokens` ghi usage cho lượt chạy hiện
tại. Không cộng trực tiếp token gốc của các dòng lặp qua snapshot.

### Baseline và đánh giá

Baseline không dùng LLM: sử dụng từ khóa và quy tắc để dự đoán cảm xúc,
khía cạnh; ngôn ngữ được xác định bằng công cụ nhận diện ngôn ngữ.

Kết quả baseline được lưu tại:

```text
data/processed/baseline_results.csv
```

LLM và baseline được so sánh trên cùng bộ nhãn tay. Kết quả đánh giá gồm:

```text
reports/evaluation_coverage.csv
reports/evaluation_summary.csv
reports/evaluation_by_label.csv
reports/evaluation_details.csv
reports/evaluation_errors.csv
```
`evaluation_coverage.csv` ghi lại các review trong file nhãn tay và điều kiện
sử dụng chúng để đánh giá LLM và baseline tại snapshot được chọn.

| Cột | Ý nghĩa |
|---|---|
| `missing_review` | Không tìm thấy review trong dữ liệu QA của snapshot. |
| `missing_llm` | Không tìm thấy dự đoán LLM. |
| `missing_baseline` | Không tìm thấy dự đoán baseline. |
| `llm_not_success` | Có kết quả LLM nhưng trạng thái khác `success`. |
| `baseline_not_success` | Có kết quả baseline nhưng trạng thái khác `success`. |
| `manual_marker_invalid` | Review không được đánh dấu thuộc mẫu nhãn tay trong kết quả baseline. |
| `text_unchecked` | Không có nội dung tham chiếu trong nhãn tay để đối chiếu với dữ liệu QA. |
| `text_changed` | Nội dung trong nhãn tay khác nội dung review sau QA. |
| `eligible` | Review đủ điều kiện để tính điểm cho cả hai phương pháp. |
| `reasons` | Các lý do khiến review không đủ điều kiện. |

Một review có thể có nhiều lý do bị loại. Chỉ những review có `eligible = True`
được dùng để tính chỉ số; LLM và baseline được đánh giá trên cùng tập review này.

Nếu không còn review đủ điều kiện, bước đánh giá trả trạng thái `skipped` và
không tạo kết quả đánh giá mới. Báo cáo cũ có thể vẫn còn trên ổ đĩa, nên cần
đối chiếu với thông báo của lần chạy hiện tại.
`evaluation_summary.csv` chứa accuracy và F1 tùy theo tác vụ; các giá trị này
được lưu trên thang 0–1. `evaluation_errors.csv` chứa review có ít nhất một
bất đồng với nhãn tay ở LLM **hoặc** baseline, không mặc định mọi dòng đều là
lỗi LLM. Tập nhãn hiện tại mất cân bằng theo sentiment và chỉ có nhãn ngôn ngữ
tiếng Anh, vì vậy cần xem phân bố nhãn và các trường hợp sai khi diễn giải.

`evaluation_summary.csv` có hai cách tính macro F1:

- `macro_f1`: dùng tập lớp theo quy ước hiện tại. Với sentiment, code
  tính ba lớp `positive`, `mixed`, `negative` và quy ước F1 bằng 0 khi
  TP, FP và FN đều bằng 0.
- `macro_f1_supported`: chỉ lấy trung bình trên các lớp có ít nhất một
  nhãn thật. `n_labels_used` cho biết số lớp được sử dụng.

`macro_f1_supported` cần được đọc cùng kết quả theo lớp: một lớp không
có nhãn thật vẫn có thể bị dự đoán thừa, nhưng lớp đó không trực tiếp
được đưa vào trung bình theo support.

`evaluation_by_label.csv` ghi `support`, `predicted_count`, TP, FP, FN,
precision, recall và F1 cho từng lớp sentiment, ngôn ngữ và aspect.
Ô chỉ số để trống có nghĩa là chỉ số không xác định theo mẫu số tương ứng.

Baseline có thể trả `unknown` khi không có tín hiệu sentiment. Các dự
đoán này được ghi riêng trong báo cáo theo lớp và được tính là dự đoán
sai khi đối chiếu với nhãn tay.

Ước tính chi phí xử lý review bằng LLM được ghi tại:

```text
reports/llm_cost.csv
```

Ước tính mở rộng usage trung bình của mẫu review thành công sang số review ID
duy nhất trong dữ liệu nguồn của toàn thành phố tại snapshot LLM. Đơn giá được
cấu hình trong YAML. Kết quả không phải hóa đơn thực tế; cần đối chiếu model,
mức giá, thời điểm và số token sử dụng.

## 9. KPI và trực quan hóa

Pipeline xuất ba cặp bảng KPI theo hai cấp khu vực: `neighbourhood_cleansed`
của Inside Airbnb và `analysis_area` A01–A08 theo phân công. Bảng có hậu tố
`_by_analysis_area` sử dụng cấp thứ hai.

| Nhóm KPI | Tệp theo neighbourhood | Tệp theo analysis area |
|---|---|---|
| Listings và calendar | `kpi_listings_calendar.csv` | `kpi_listings_calendar_by_analysis_area.csv` |
| Giá | `kpi_price.csv` | `kpi_price_by_analysis_area.csv` |
| LLM | `kpi_llm.csv` | `kpi_llm_by_analysis_area.csv` |

Các tệp được lưu trong `data/processed/`. Listings/calendar được tính theo
các snapshot cấu hình; giá và LLM chỉ tính tại `price_snapshot` và
`llm_snapshot` tương ứng, hiện cùng là `2026-06-15`.

### Định nghĩa KPI

| Chỉ số | Cách tính và đơn vị |
|---|---|
| `n_listings` | Số listing hợp lệ theo bộ lọc listings của KPI; đơn vị: listing. |
| `median_price`, `iqr_price` | Trung vị giá niêm yết và khoảng tứ phân vị Q75 − Q25 trên giá hợp lệ; CAD/đêm. `n_price_valid` là số giá hợp lệ dùng để tính. |
| `pct_min_nights_28plus`, `median_minimum_nights` | Tỷ lệ listing có số đêm tối thiểu từ 28 trở lên và trung vị số đêm tối thiểu; mẫu số tỷ lệ là listing có số đêm tối thiểu hợp lệ. `pct_min_nights_under_28` là tỷ lệ bổ sung trên cùng mẫu số. |
| `avg_reviews_30d` | Trung bình `number_of_reviews_l30d_clean` hợp lệ; đơn vị: review/listing/30 ngày trước snapshot. Không phải số lượt đặt phòng. |
| `pct_available_30d` | 100 × số dòng listing–ngày hợp lệ có `available = t` / tổng số dòng listing–ngày hợp lệ trong cửa sổ 30 ngày sau snapshot. |
| `avg_review_score` | Trung bình điểm `review_scores_rating` hợp lệ; điểm/5. |
| `pct_negative`, `pct_any_complaint` | Tỷ lệ review có sentiment tiêu cực và tỷ lệ review có ít nhất một aspect bị chê; mẫu số là `n_llm_success`. |
| `pct_negative_cleanliness`, `pct_negative_amenities`, `pct_negative_noise` | Tỷ lệ review chê từng aspect vệ sinh, tiện nghi và tiếng ồn; mẫu số là `n_llm_success`. Một review có thể thuộc nhiều aspect. |

Các KPI review và calendar còn được chia theo `minimum_nights_clean`: nhóm
`under_28` (`< 28` đêm) và nhóm `28plus` (`≥ 28` đêm). Các cột
`avg_reviews_30d_*`, `pct_available_30d_*` cùng số listing, tổng review, số
review hợp lệ và số dòng calendar của từng nhóm được lưu trong hai bảng
listings/calendar. Listing thiếu số đêm tối thiểu hợp lệ không thuộc hai nhóm;
nhóm được xác định lại tại mỗi snapshot.

### Mẫu tính KPI thời gian

Trước khi tính `avg_reviews_30d` và `pct_available_30d`, pipeline tạm loại
listing thỏa **đồng thời** `availability_365 = 0` và
`number_of_reviews_ltm = 0`. Đây chỉ là quy tắc nhận diện listing *nghi vấn*
không hoạt động, không chứng minh listing thực sự bị bỏ hoặc đóng. Thiếu hoặc
sai dữ liệu để xác định quy tắc này được giữ lại và ghi vào `n_ghost_unknown`;
`n_ghost_excluded` là số listing bị loại, còn `n_temporal_listings` là số
listing còn lại cho KPI thời gian. Các KPI nguồn cung, số đêm tối thiểu, điểm,
giá và LLM vẫn dùng bộ lọc QA tương ứng, không tự áp dụng quy tắc nghi vấn.

Calendar sử dụng cửa sổ **`snapshot + 1` đến `snapshot + 30`**, tính cả hai
đầu. Code hiện yêu cầu `window_days: 30` và `long_stay_nights: 28` để tên cột
khớp ý nghĩa. Review đo 30 ngày *trước* snapshot; calendar đo 30 ngày *sau*,
không phải hai phép đo cùng kỳ. Tỷ lệ calendar tính trên các dòng hợp lệ thực
tế; dòng thiếu không được tự coi là ngày khả dụng hay không khả dụng. Số dòng
listing–ngày hợp lệ và độ phủ lịch được lưu cùng KPI.

`available = f` có thể là ngày đã đặt hoặc chủ nhà đóng lịch; dữ liệu không
phân biệt được hai trường hợp này. Do đó, chỉ số calendar là **tỷ lệ ngày còn
khả dụng**, không phải tỷ lệ lấp đầy thực tế. `minimum_nights` là mức tối thiểu
niêm yết, không phải độ dài lưu trú thực tế.

### Các hình tự động

| Tệp trong `figures/` | Nội dung |
|---|---|
| `price_by_neighbourhood.png` | Giá trung vị theo neighbourhood và phân phối giá theo hai nhóm số đêm tối thiểu. |
| `listings_by_analysis_area.png` | Vị trí listing và vùng A01–A08, kèm giá và tỷ lệ số đêm tối thiểu theo vùng. Được vẽ khi `viz.draw_map: true`. |
| `reviews_30d_over_time.png` | Review trung bình của hai nhóm số đêm tối thiểu qua các snapshot. |
| `availability_over_time.png` | Tỷ lệ ngày khả dụng của hai nhóm qua các snapshot; nhãn hình kèm cỡ mẫu và độ phủ. |
| `llm_by_neighbourhood.png` | Aspect được khen/chê trên mẫu LLM và tỷ lệ phàn nàn theo khu vực. |
| `llm_evaluation_comparison.png` | So sánh các chỉ số đánh giá LLM và baseline trên nhãn tay. |

Hai hình thời gian cộng tử số và mẫu số của các khu trước khi tính toàn mẫu,
không lấy trung bình trực tiếp các tỷ lệ đã làm tròn. Bản đồ sử dụng đường
biên neighbourhood từ `neighbourhoods.geojson`; các hình chữ nhật A01–A08 là
vùng phân tích được giao, không phải ranh giới hành chính. GeoJSON được lưu ở
`data/raw/<map_snapshot>/` sau khi tải; `--force-download` không ép tải lại
GeoJSON đã có vì bước này được xử lý riêng khi vẽ bản đồ.

Kết quả LLM là dự đoán và cần được diễn giải cùng đánh giá trên nhãn tay.
KPI LLM loại kết quả có các cờ chất lượng LLM, trong khi evaluate dùng kết quả
có trạng thái thành công mà không loại thêm các cờ này; mẫu số có thể khác nhau.

## 10. Các tệp đầu ra chính

| Đường dẫn | Nội dung |
|---|---|
| `data/processed/<snapshot>/*_qa.csv.gz` | Dữ liệu sau QA theo từng snapshot |
| `data/processed/llm_results.csv` | Kết quả trích xuất LLM |
| `data/processed/llm_cache.jsonl` | Cache kết quả LLM và usage token, dùng để chạy lại không cần API key khi khóa cache khớp |
| `data/processed/baseline_results.csv` | Kết quả baseline |
| `data/processed/kpi_*.csv` | Các bảng KPI |
| `reports/qa_report.csv` | Tổng hợp QA và tác động KPI trước/sau |
| `reports/qa_checks.csv` | Kiểm tra số lượng và tính nhất quán |
| `reports/qa_skipped.csv` | Quy tắc QA được bỏ qua và lý do |
| `reports/evaluation_coverage.csv` | Kiểm tra review nhãn tay đủ điều kiện đánh giá và ghi lý do loại |
| `reports/evaluation_summary.csv` | Chỉ số đánh giá LLM và baseline |
| `reports/evaluation_details.csv` | Chi tiết kết quả đánh giá |
| `reports/evaluation_errors.csv` | Các trường hợp phục vụ phân tích lỗi |
| `reports/llm_cost.csv` | Ước tính chi phí LLM |
| `reports/evaluation_by_label.csv` | Support, dự đoán, TP, FP, FN và chỉ số theo từng lớp/aspect |
| `reports/data_dictionary.md` | Từ điển dữ liệu  |
| `figures/` | Sáu hình sinh tự động với cấu hình hiện tại |

## 11. Khai báo sử dụng AI

Tệp `AI_USAGE.md` tại thư mục gốc repo ghi nhận việc sử dụng AI, gồm công cụ,
mục đích, các prompt chính, lỗi được phát hiện và cách nhóm kiểm chứng.
