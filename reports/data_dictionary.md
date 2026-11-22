# TỪ ĐIỂN DỮ LIỆU

## 1. Phạm vi và quy ước

Dự án sử dụng dữ liệu Inside Airbnb của Toronto tại nhiều thời điểm
(snapshot). Dữ liệu được làm sạch, kiểm tra chất lượng, tính KPI và
phân tích nội dung review bằng LLM.

Tài liệu này mô tả các trường chính được sử dụng trong quá trình xử lý
và phân tích của dự án. Các file dữ liệu sau QA vẫn giữ thêm nhiều cột
gốc từ Inside Airbnb; số lượng và tên một số cột gốc có thể khác nhau
giữa các snapshot.

### 1.1. Quy ước chung

| Ký hiệu / giá trị | Ý nghĩa |
|---|---|
| `snapshot_date` | Ngày thu thập dữ liệu, định dạng `YYYY-MM-DD`. |
| `listing` | Một căn hộ hoặc chỗ ở được đăng trên Airbnb. |
| `review` | Một đánh giá của khách dành cho listing. |
| `neighbourhood_cleansed` | Tên khu vực theo phân chia neighbourhood của dữ liệu nguồn. |
| `analysis_area` | Vùng phân tích do nhóm phân công, có mã từ `A01` đến `A08`. |
| `True` / `False` | Giá trị Boolean, thường dùng trong các cột cờ QA. |
| Giá trị rỗng / `NaN` | Không có dữ liệu hoặc không tính được chỉ số; không mặc định là `0`. |
| `n` | Số lượng bản ghi hoặc số quan sát được sử dụng. |
| `%` | Tỷ lệ phần trăm trên thang từ `0` đến `100`, trừ khi có ghi chú khác. |

**Lưu ý về mã định danh:** `review_id` và `listing_id` nên được đọc
dưới dạng chuỗi, đặc biệt khi mở bằng Excel, để tránh mất độ chính xác
với các mã số dài.

### 1.2. Các loại file chính

| Nhóm | Vị trí | Nội dung |
|---|---|---|
| Dữ liệu sau QA | `data/processed/<snapshot>/` | Dữ liệu listings, calendar và reviews sau xử lý và gắn cờ QA. |
| KPI | `data/processed/` | Các chỉ số tổng hợp theo neighbourhood hoặc analysis area. |
| Kết quả LLM và baseline | `data/processed/` | Kết quả phân tích sentiment, aspect và ngôn ngữ. |
| Nhãn tay | `data/samples/manual_labels.csv` | Tập review dùng để đánh giá LLM và baseline. |
| Báo cáo kiểm tra và đánh giá | `reports/` | Báo cáo QA, đánh giá mô hình và ước tính chi phí. |

---

## 2. Dữ liệu listings sau QA

**File:** `data/processed/<snapshot>/listings_qa.csv.gz`

**Mỗi dòng:** Một listing tại một snapshot.

**Khóa nhận diện:** `snapshot_date` kết hợp với `id`.

### 2.1. Các cột dữ liệu chính

| Cột | Ý nghĩa | Đơn vị / giá trị |
|---|---|---|
| `id` | Mã định danh listing. | Chuỗi hoặc số nguyên dạng chuỗi. |
| `snapshot_date` | Ngày snapshot chứa listing. | `YYYY-MM-DD`. |
| `name` | Tên listing. | Văn bản. |
| `host_id` | Mã định danh chủ nhà. | Chuỗi hoặc số nguyên dạng chuỗi. |
| `neighbourhood_cleansed` | Tên neighbourhood của listing theo dữ liệu nguồn. | Văn bản. |
| `analysis_area` | Mã vùng phân tích do nhóm phân công. | `A01`–`A08`. |
| `latitude` | Vĩ độ của listing. | Độ thập phân. |
| `longitude` | Kinh độ của listing. | Độ thập phân. |
| `property_type` | Loại bất động sản. | Văn bản. |
| `room_type` | Loại hình cho thuê, ví dụ cả căn hoặc phòng riêng. | Văn bản. |
| `accommodates` | Số khách tối đa listing có thể tiếp nhận. | Người. |
| `bedrooms` | Số phòng ngủ. | Phòng. |
| `beds` | Số giường. | Giường. |
| `price` | Giá niêm yết trong dữ liệu nguồn. | Có thể ở dạng chuỗi. |
| `price_num` | Giá sau khi chuyển từ dữ liệu nguồn sang dạng số. | CAD/đêm. |
| `price_clean` | Giá sau xử lý và kiểm tra hợp lệ để phục vụ phân tích. | CAD/đêm. |
| `minimum_nights` | Số đêm thuê tối thiểu theo dữ liệu nguồn. | Đêm. |
| `minimum_nights_clean` | Số đêm tối thiểu sau khi chuyển đổi và kiểm tra hợp lệ. | Đêm. |
| `number_of_reviews` | Tổng số review của listing theo dữ liệu nguồn. | Review. |
| `number_of_reviews_l30d` | Số review của listing trong 30 ngày gần nhất. | Review/listing/30 ngày. |
| `review_scores_rating` | Điểm đánh giá tổng thể của listing theo dữ liệu nguồn. | Điểm trên thang 5. |
| `license` | Thông tin giấy phép được ghi trong dữ liệu nguồn. | Văn bản hoặc rỗng. |

**Lưu ý về giá:**

- Theo cấu hình hiện tại, các cột xử lý giá như `price_num` và
  `price_clean` được tạo tại snapshot dùng để tính KPI giá.
- Giá thiếu, không chuyển được sang số hoặc không dương được xem là
  không hợp lệ.
- Các giá trị quá thấp hoặc quá cao được gắn cờ theo ngưỡng cấu hình.
  Với `outlier_action: flag`, các giá trị này vẫn được giữ lại để tính
  KPI nếu không vi phạm điều kiện giá hợp lệ khác.
- `review_scores_rating_clean` là biến được tạo trong quá trình tính KPI,
  không phải cột mặc định của file listings sau QA.

### 2.2. Một số cờ QA của listings

| Cột / nhóm cột | Ý nghĩa khi bằng `True` |
|---|---|
| `qa_key_missing` | Thiếu một thành phần của khóa nhận diện. |
| `qa_duplicate_key` | Khóa nhận diện bị trùng; các dòng thuộc nhóm trùng đều được đánh dấu. |
| `qa_snapshot_mismatch` | Ngày snapshot trong dữ liệu không khớp với snapshot đang xử lý. |
| `qa_empty_<tên_cột>` | Cột tương ứng bị thiếu hoặc rỗng. |
| `qa_min_nights_missing` | Thiếu số đêm thuê tối thiểu. |
| `qa_min_nights_parse_error` | Không chuyển được số đêm tối thiểu sang số. |
| `qa_min_nights_bad_domain` | Số đêm tối thiểu không thuộc miền giá trị hợp lệ. |
| `qa_min_nights_invalid` | Số đêm tối thiểu không hợp lệ theo các kiểm tra QA. |
| `qa_min_nights_too_high` | Số đêm tối thiểu vượt ngưỡng cảnh báo. |
| `qa_price_missing` | Thiếu dữ liệu giá. |
| `qa_price_parse_error` | Không chuyển được giá sang số. |
| `qa_price_non_positive` | Giá không dương. |
| `qa_price_too_low` / `qa_price_too_high` | Giá thấp hơn hoặc cao hơn ngưỡng cảnh báo. |
| `qa_price_invalid` | Giá không hợp lệ do thiếu, lỗi chuyển đổi hoặc không dương. |
| `qa_bad_latitude` / `qa_bad_longitude` | Tọa độ không hợp lệ. |
| `qa_area_unknown` | Không xác định được vùng phân tích hợp lệ. |
| `qa_outside_area` | Tọa độ nằm ngoài vùng phân tích tương ứng. |
| `qa_range_<tên_cột>` | Giá trị số của cột nằm ngoài miền cho phép hoặc không hợp lệ theo kiểm tra tương ứng. |
| `qa_any_issue` | Có ít nhất một cờ QA của dòng bằng `True`. |

Một dòng có cờ QA không đồng nghĩa với việc dòng đó bị xóa. Việc dòng
có được sử dụng hay không còn phụ thuộc vào bộ điều kiện lọc của từng
bước phân tích.

---

## 3. Dữ liệu calendar sau QA

**File:** `data/processed/<snapshot>/calendar_qa.csv.gz`

**Mỗi dòng:** Trạng thái lịch của một listing trong một ngày tại một
snapshot.

**Khóa nhận diện:** `snapshot_date`, `listing_id` và `date`.

| Cột | Ý nghĩa | Đơn vị / giá trị |
|---|---|---|
| `listing_id` | Mã listing tương ứng. | Chuỗi hoặc số nguyên dạng chuỗi. |
| `date` | Ngày được ghi trong lịch. | `YYYY-MM-DD`. |
| `snapshot_date` | Ngày snapshot chứa dữ liệu lịch. | `YYYY-MM-DD`. |
| `analysis_area` | Vùng phân tích của listing. | `A01`–`A08`. |
| `available` | Trạng thái ngày có thể đặt. | `t`: còn khả dụng; `f`: không khả dụng. |
| `minimum_nights` | Số đêm tối thiểu theo dữ liệu nguồn cho ngày tương ứng. | Đêm. |
| `maximum_nights` | Số đêm tối đa theo dữ liệu nguồn cho ngày tương ứng. | Đêm. |
| `minimum_nights_num` | Số đêm tối thiểu sau khi chuyển sang dạng số. | Đêm. |
| `maximum_nights_num` | Số đêm tối đa sau khi chuyển sang dạng số. | Đêm. |
| `qa_bad_date` | Ngày lịch không hợp lệ. | Boolean. |
| `qa_date_out_of_window` | Ngày lịch nằm ngoài cửa sổ thời gian được kiểm tra. | Boolean. |
| `qa_bad_available` | Giá trị trạng thái lịch không hợp lệ. | Boolean. |
| `qa_listing_days_odd` | Listing có số ngày lịch phân biệt khác số ngày kỳ vọng. | Boolean. |
| `qa_calendar_min_gt_max` | Số đêm tối thiểu lớn hơn số đêm tối đa. | Boolean. |
| `qa_listing_not_in_snapshot` | Không tìm thấy listing tương ứng trong snapshot listings. | Boolean. |
| `qa_any_issue` | Có ít nhất một cờ QA của dòng bằng `True`. | Boolean. |

Các cột `qa_calendar_min_*` và `qa_calendar_max_*` bổ sung thông tin
về tình trạng thiếu dữ liệu, lỗi chuyển đổi hoặc giá trị không hợp lệ
của số đêm tối thiểu và tối đa.

**Lưu ý:**

- `available = f` chỉ cho biết ngày đó **không khả dụng**. Nguyên nhân
  có thể là đã được đặt hoặc chủ nhà chủ động đóng lịch; dữ liệu này
  không đủ để khẳng định tất cả các ngày đó đều đã có khách đặt.
- `qa_listing_days_odd` được đánh dấu trên các dòng lịch thuộc listing
  có số ngày khác kỳ vọng. Vì vậy, số dòng bị gắn cờ không phải là số
  listing bị ảnh hưởng.
- Một số cột nguồn có thể xuất hiện ở snapshot này nhưng không xuất hiện
  ở snapshot khác.

---

## 4. Dữ liệu reviews sau QA

**File:** `data/processed/<snapshot>/reviews_qa.csv.gz`

**Mỗi dòng:** Một review tại một snapshot.

**Khóa nhận diện:** `snapshot_date` kết hợp với `id`.

| Cột | Ý nghĩa | Đơn vị / giá trị |
|---|---|---|
| `id` | Mã định danh review trong dữ liệu reviews. | Chuỗi hoặc số nguyên dạng chuỗi. |
| `listing_id` | Mã listing được review. | Chuỗi hoặc số nguyên dạng chuỗi. |
| `date` | Ngày review được đăng. | `YYYY-MM-DD`. |
| `reviewer_id` | Mã định danh người viết review. | Chuỗi hoặc số nguyên dạng chuỗi. |
| `reviewer_name` | Tên người viết review theo dữ liệu nguồn. | Văn bản. |
| `comments` | Nội dung review gốc. | Văn bản. |
| `comments_clean` | Nội dung review sau bước làm sạch văn bản. | Văn bản. |
| `comment_chars` | Độ dài nội dung review theo số ký tự. | Ký tự. |
| `snapshot_date` | Ngày snapshot chứa review. | `YYYY-MM-DD`. |
| `analysis_area` | Vùng phân tích của listing tương ứng. | `A01`–`A08`. |
| `llm_sample` | Đánh dấu review thuộc mẫu phân tích LLM. | `x` hoặc rỗng. |
| `manual_sample` | Đánh dấu review thuộc mẫu gán nhãn tay. | `x` hoặc rỗng. |
| `qa_bad_date` | Ngày review không hợp lệ. | Boolean. |
| `qa_review_after_snapshot` | Ngày review sau ngày snapshot. | Boolean. |
| `qa_review_too_old` | Ngày review quá cũ theo điều kiện kiểm tra. | Boolean. |
| `qa_comment_empty` | Nội dung review rỗng. | Boolean. |
| `qa_comment_short` | Nội dung review ngắn theo ngưỡng kiểm tra. | Boolean. |
| `qa_comment_no_letters` | Nội dung review không có chữ cái theo kiểm tra. | Boolean. |
| `qa_comment_automated` | Nội dung có dấu hiệu là thông báo tự động. | Boolean. |
| `qa_listing_not_in_snapshot` | Listing của review không có trong snapshot listings. | Boolean. |
| `qa_review_not_assigned` | Review không thuộc danh sách được phân công. | Boolean. |
| `qa_review_listing_mismatch` | Mối liên kết review và listing không khớp dữ liệu phân công. | Boolean. |
| `qa_llm_sample_invalid` / `qa_manual_sample_invalid` | Dấu đánh dấu mẫu không hợp lệ. | Boolean. |
| `qa_llm_sample_mismatch` / `qa_manual_sample_mismatch` | Dấu đánh dấu mẫu không khớp với dữ liệu phân công. | Boolean. |
| `fix_comment_newline` | Nội dung gốc có dấu hiệu xuống dòng được xử lý trong bước làm sạch. | Boolean. |
| `fix_comment_html` | Nội dung gốc có dấu hiệu HTML được xử lý trong bước làm sạch. | Boolean. |
| `qa_any_issue` | Có ít nhất một cờ QA của dòng bằng `True`. | Boolean. |

Các cột `fix_*` mô tả dấu hiệu liên quan đến bước xử lý văn bản, không
phải cờ lỗi QA và không được gộp vào `qa_any_issue`.

---

## 5. Các bảng KPI

Các bảng KPI được tổng hợp theo một trong hai cấp:

- **Neighbourhood:** sử dụng cột `neighbourhood_cleansed`.
- **Vùng phân tích:** sử dụng cột `analysis_area`.

Hai cấp này có cách chia khu vực khác nhau và không được xem là cùng
một hệ phân vùng.

### 5.1. KPI listings và calendar

**Files:**

- `data/processed/kpi_listings_calendar.csv`
- `data/processed/kpi_listings_calendar_by_analysis_area.csv`

**Mỗi dòng:** Một khu vực tại một snapshot.

| Cột | Ý nghĩa | Đơn vị / cách tính |
|---|---|---|
| `snapshot_date` | Snapshot được tổng hợp. | `YYYY-MM-DD`. |
| `neighbourhood_cleansed` | Tên neighbourhood, trong bảng theo neighbourhood. | Văn bản. |
| `analysis_area` | Mã vùng, trong bảng theo analysis area. | `A01`–`A08`. |
| `n_listings` | Số listing hợp lệ theo điều kiện lọc listing của bước KPI. | Listing. |
| `avg_reviews_30d` | Trung bình số review trong 30 ngày gần nhất của các listing có dữ liệu hợp lệ. | Review/listing/30 ngày. |
| `pct_available_30d` | Tỷ lệ ngày lịch còn khả dụng trong cửa sổ 30 ngày được chọn. | `%` số dòng lịch hợp lệ có `available = t`. |
| `pct_min_nights_28plus` | Tỷ lệ listing có số đêm tối thiểu từ 28 đêm trở lên. | `%` trên số listing có `minimum_nights_clean` hợp lệ. |
| `pct_min_nights_under_28` | Tỷ lệ listing có số đêm tối thiểu dưới 28 đêm. | `%` trên cùng mẫu số với `pct_min_nights_28plus`. |
| `median_minimum_nights` | Trung vị số đêm tối thiểu hợp lệ. | Đêm. |
| `avg_review_score` | Trung bình điểm đánh giá hợp lệ của các listing trong khu vực. | Điểm/5. |


#### Các cột về mẫu KPI thời gian và độ phủ lịch

Trước khi tính KPI review và calendar theo thời gian, code xác định
listing nghi vấn không hoạt động: `availability_365 = 0` đồng thời
`number_of_reviews_ltm = 0`. Listing này được loại khỏi mẫu KPI thời
gian, nhưng không tự động bị loại khỏi mọi KPI khác.

| Cột | Ý nghĩa |
|---|---|
| `n_ghost_excluded` | Số listing nghi vấn không hoạt động được loại khỏi mẫu KPI thời gian. |
| `n_ghost_unknown` | Số listing thiếu hoặc có dữ liệu không hợp lệ để xác định trạng thái nghi vấn; các listing này vẫn được giữ trong mẫu KPI thời gian. |
| `n_temporal_listings` | Số listing còn lại trong mẫu dùng cho KPI review và calendar theo thời gian. |
| `n_reviews_30d_valid` | Số listing trong mẫu thời gian có giá trị review 30 ngày hợp lệ; là mẫu số của `avg_reviews_30d`. |
| `n_min_nights_unknown` | Số listing trong mẫu thời gian thiếu `minimum_nights_clean`; không được xếp vào hai nhóm số đêm. |
| `n_calendar_days_valid` | Số dòng listing-ngày calendar hợp lệ trong cửa sổ thời gian. |
| `n_calendar_days_expected` | Số dòng listing-ngày kỳ vọng: `n_temporal_listings × 30` với cấu hình hiện tại. |
| `pct_calendar_coverage_30d` | Độ phủ calendar: `100 × n_calendar_days_valid / n_calendar_days_expected`. |
| `calendar_window_start` | Ngày bắt đầu cửa sổ calendar, hiện là snapshot + 1 ngày. |
| `calendar_window_end` | Ngày kết thúc cửa sổ calendar, hiện là snapshot + 30 ngày. |

`n_listings`, tỷ lệ số đêm tối thiểu và điểm đánh giá dùng tập listing
sau lọc QA ban đầu. Trong khi đó, KPI review và calendar theo thời gian
dùng `n_temporal_listings` sau khi loại listing nghi vấn không hoạt động.
Vì vậy, các chỉ số trong cùng bảng có thể sử dụng mẫu số khác nhau.

#### Các cột theo nhóm số đêm tối thiểu

KPI review và calendar được tính thêm cho hai nhóm trong mẫu thời gian:

- `under_28`: listing có `minimum_nights_clean < 28`.
- `28plus`: listing có `minimum_nights_clean >= 28`.

Các tên cột dưới đây có hậu tố `<nhóm>` là `under_28` hoặc `28plus`.

| Cột / nhóm cột | Ý nghĩa |
|---|---|
| `n_listings_<nhóm>` | Số listing thuộc nhóm trong mẫu KPI thời gian. |
| `sum_reviews_30d_<nhóm>` | Tổng số review 30 ngày hợp lệ của nhóm. |
| `n_reviews_30d_<nhóm>` | Số listing trong nhóm có giá trị review 30 ngày hợp lệ. |
| `avg_reviews_30d_<nhóm>` | Review 30 ngày trung bình của nhóm: tổng review chia cho số listing có giá trị hợp lệ. |
| `n_calendar_available_<nhóm>` | Số dòng listing-ngày hợp lệ có `available = t` trong nhóm. |
| `n_calendar_valid_<nhóm>` | Tổng số dòng listing-ngày calendar hợp lệ của nhóm. |
| `pct_available_30d_<nhóm>` | Tỷ lệ ngày khả dụng: `100 × n_calendar_available_<nhóm> / n_calendar_valid_<nhóm>`. |
| `pct_calendar_coverage_<nhóm>` | Độ phủ lịch của nhóm: số dòng calendar hợp lệ chia cho `n_listings_<nhóm> × 30`, rồi nhân 100. |

Ví dụ: `n_listings_under_28` là số listing có số đêm tối thiểu dưới 28
trong mẫu KPI thời gian. Listing thiếu số đêm tối thiểu hợp lệ không
thuộc hai nhóm, nhưng vẫn có thể được tính trong KPI thời gian chung.

Nếu mẫu số bằng 0, chỉ số tỷ lệ hoặc trung bình tương ứng có thể để
trống; không mặc định hiểu giá trị trống là 0.
**Lưu ý:**

- `avg_reviews_30d` là số review trung bình, chỉ dùng để tham khảo nhịp
  xuất hiện review; đây không phải số lượt đặt phòng thực tế.
- `pct_available_30d` được tính trên các dòng listing-ngày đủ điều kiện
  trong cửa sổ lịch, không mặc định lấy `n_listings × 30` làm mẫu số.
- Cửa sổ lịch hiện tại bắt đầu từ ngày snapshot + 1 ngày đến snapshot + 30 ngày
- Nếu không có số đêm tối thiểu hợp lệ, các tỷ lệ liên quan có thể rỗng.
  Khi có dữ liệu hợp lệ, hai tỷ lệ dưới 28 đêm và từ 28 đêm trở lên bổ
  sung cho nhau, tổng xấp xỉ `100%` sau làm tròn.

### 5.2. KPI giá

**Files:**

- `data/processed/kpi_price.csv`
- `data/processed/kpi_price_by_analysis_area.csv`

**Mỗi dòng:** Một khu vực tại snapshot được chọn để tính giá.

| Cột | Ý nghĩa | Đơn vị / cách tính |
|---|---|---|
| `snapshot_date` | Snapshot được sử dụng để tính giá. | `YYYY-MM-DD`. |
| `neighbourhood_cleansed` | Tên neighbourhood, trong bảng theo neighbourhood. | Văn bản. |
| `analysis_area` | Mã vùng, trong bảng theo analysis area. | `A01`–`A08`. |
| `n_listings` | Tổng số listing vượt qua điều kiện lọc listing. | Listing. |
| `n_price_valid` | Số listing có giá hợp lệ được dùng để tính chỉ số giá. | Listing. |
| `median_price` | Trung vị giá của các listing có giá hợp lệ. | CAD/đêm. |
| `iqr_price` | Khoảng tứ phân vị giá: `Q75 - Q25`. | CAD/đêm. |
| `currency` | Đơn vị tiền tệ. | `CAD`. |

`n_price_valid` có thể nhỏ hơn `n_listings` vì một số listing thiếu giá
hoặc có giá không hợp lệ. Nếu khu vực không có giá hợp lệ, trung vị và
IQR có thể rỗng.

### 5.3. KPI từ kết quả LLM

**Files:**

- `data/processed/kpi_llm.csv`
- `data/processed/kpi_llm_by_analysis_area.csv`

**Mỗi dòng:** Một khu vực tại snapshot được chọn để tính KPI LLM.

| Cột | Ý nghĩa | Đơn vị / cách tính |
|---|---|---|
| `snapshot_date` | Snapshot được sử dụng. | `YYYY-MM-DD`. |
| `neighbourhood_cleansed` | Tên neighbourhood, trong bảng theo neighbourhood. | Văn bản. |
| `analysis_area` | Mã vùng, trong bảng theo analysis area. | `A01`–`A08`. |
| `n_llm_sample` | Số review mẫu LLM nối được với listing hợp lệ trong khu vực. | Review; gồm cả review không có kết quả hợp lệ. |
| `n_llm_success` | Số review có kết quả LLM thành công và không có cờ chất lượng LLM. | Review; là mẫu số của các tỷ lệ bên dưới. |
| `n_negative` | Số review có sentiment `negative`. | Review. |
| `pct_negative` | Tỷ lệ review có sentiment `negative`. | `100 × n_negative / n_llm_success`. |
| `n_any_complaint` | Số review có ít nhất một aspect trong `aspects_negative`. | Review. |
| `pct_any_complaint` | Tỷ lệ review có ít nhất một aspect bị chê. | `100 × n_any_complaint / n_llm_success`. |
| `n_negative_cleanliness` | Số review có aspect vệ sinh bị chê. | Review. |
| `pct_negative_cleanliness` | Tỷ lệ review có aspect vệ sinh bị chê. | `%` trên `n_llm_success`. |
| `n_negative_amenities` | Số review có aspect tiện nghi bị chê. | Review. |
| `pct_negative_amenities` | Tỷ lệ review có aspect tiện nghi bị chê. | `%` trên `n_llm_success`. |
| `n_negative_noise` | Số review có aspect tiếng ồn bị chê. | Review. |
| `pct_negative_noise` | Tỷ lệ review có aspect tiếng ồn bị chê. | `%` trên `n_llm_success`. |

Một review có thể vừa có sentiment `positive` hoặc `mixed`, vừa có một
aspect bị chê. Một review cũng có thể chê nhiều aspect, nên các tỷ lệ
theo aspect có thể chồng lấn và không cần cộng lại bằng `100%`.

Nếu `n_llm_success = 0`, các tỷ lệ tương ứng không tính được và có thể
được để rỗng.

---

## 6. Tập nhãn tay

**File:** `data/samples/manual_labels.csv`

**Mỗi dòng:** Một review trong tập dùng để so sánh với kết quả dự đoán.

| Cột | Ý nghĩa | Giá trị |
|---|---|---|
| `review_id` | Mã review được gán nhãn; tương ứng với cột `id` trong reviews. | Chuỗi. |
| `listing_id` | Mã listing được review. | Chuỗi. |
| `review_date` | Ngày đăng review. | `YYYY-MM-DD`. |
| `review_text` | Nội dung review để người gán nhãn đọc và đối chiếu. | Văn bản. |
| `sentiment` | Nhãn cảm xúc tổng thể do người gán nhãn. | `positive`, `mixed`, `negative`. |
| `aspects_positive` | Danh sách aspect được khen. | Mảng JSON. |
| `aspects_negative` | Danh sách aspect bị chê. | Mảng JSON. |
| `language` | Ngôn ngữ của review theo nhãn tay. | Mã hai chữ cái, ví dụ `en`, `es`; hoặc `und` nếu không xác định. |

Các aspect được sử dụng:

| Aspect | Ý nghĩa |
|---|---|
| `location` | Vị trí và khả năng di chuyển. |
| `cleanliness` | Vệ sinh và độ sạch sẽ. |
| `host` | Chủ nhà, giao tiếp và hỗ trợ khách. |
| `value` | Giá trị nhận được so với chi phí. |
| `amenities` | Tiện nghi, thiết bị và trang bị trong chỗ ở. |
| `noise` | Tiếng ồn hoặc mức độ yên tĩnh. |
| `safety` | An toàn và an ninh. |

Ví dụ một giá trị aspect trước khi lưu theo quy tắc CSV:

```json
["location", "host"]
```

Nếu không có aspect phù hợp, sử dụng:

```json
[]
```

Khi mảng JSON được lưu bên trong CSV, dấu ngoặc kép bên trong trường
được nhân đôi theo quy tắc lưu CSV. Ví dụ:

```csv
review_id,sentiment,aspects_positive,aspects_negative,language
123456,positive,"[""location"",""host""]",[],en
```

Chương trình đánh giá yêu cầu `review_id` và bốn cột nhãn:
`sentiment`, `aspects_positive`, `aspects_negative`, `language`.
Các cột nội dung và thông tin bổ sung giúp người gán nhãn đối chiếu.

---

## 7. Kết quả LLM

**File:** `data/processed/llm_results.csv`

**Mỗi dòng:** Kết quả gắn với một review tại một snapshot.

Cùng một review có thể xuất hiện ở nhiều snapshot. Điều này không đồng
nghĩa với việc API được gọi lại cho mỗi dòng.

### 7.1. Nội dung phân tích

| Cột | Ý nghĩa |
|---|---|
| `snapshot_date` | Snapshot chứa review. |
| `review_id` | Mã review. |
| `listing_id` | Mã listing được review. |
| `review_date` | Ngày đăng review. |
| `llm_sample` | Dấu đánh dấu review thuộc mẫu LLM. |
| `manual_sample` | Dấu đánh dấu review thuộc mẫu nhãn tay. |
| `sentiment` | Cảm xúc tổng thể do LLM dự đoán: `positive`, `mixed` hoặc `negative`. |
| `aspects_positive` | Danh sách aspect được khen do LLM dự đoán. |
| `aspects_negative` | Danh sách aspect bị chê do LLM dự đoán. |
| `language` | Mã ngôn ngữ do LLM dự đoán; thường là mã hai chữ cái hoặc `und`. |
| `llm_status` | Trạng thái xử lý review. |
| `llm_source` | Nguồn lấy kết quả: `api`, `cache` hoặc `current_run`. |
| `cache_key` | Khóa băm dùng để lưu và tra cứu kết quả cache. |

Một số trạng thái `llm_status`:

| Giá trị | Ý nghĩa |
|---|---|
| `success` | Có kết quả xử lý thành công. |
| `empty_comment` | Không xử lý do nội dung rỗng. |
| `automated_comment` | Không xử lý do nội dung được nhận diện là thông báo tự động. |
| `not_cached` | Không tìm thấy kết quả trong cache khi cần sử dụng cache. |
| `not_processed` | Review chưa được xử lý. |
| `call_limit_reached` | Đã đạt giới hạn số lần gọi API theo cấu hình. |
| `api_or_validation_error` | Lỗi khi gọi API hoặc kiểm tra kết quả trả về. |

Ý nghĩa `llm_source`:

- `api`: kết quả được lấy từ lần gọi API trong lượt chạy hiện tại.
- `cache`: kết quả được đọc từ cache đã lưu.
- `current_run`: kết quả được tái sử dụng từ nội dung đã xử lý trong
  cùng lượt chạy.

### 7.2. Cờ chất lượng kết quả LLM

| Cột | Ý nghĩa khi bằng `True` |
|---|---|
| `llm_flag_duplicate_aspect` | Có aspect bị lặp trong cùng danh sách kết quả. |
| `llm_flag_short_many_aspects` | Review rất ngắn nhưng kết quả có từ hai aspect khác nhau trở lên. |
| `llm_flag_bad_language` | Mã ngôn ngữ không đúng định dạng được kiểm tra. |

KPI LLM hiện sử dụng các review có `llm_status = success` và không có
các cờ chất lượng trên. Bước evaluate hiện lọc kết quả LLM thành công
nhưng không loại thêm ba cờ này, vì vậy tập dùng trong KPI và tập dùng
để đánh giá có thể khác nhau.

### 7.3. Token

| Cột | Ý nghĩa |
|---|---|
| `input_tokens` | Số input token của lần gọi API tạo ra kết quả được lưu. |
| `output_tokens` | Số output token của lần gọi API tạo ra kết quả được lưu. |
| `thought_tokens` | Số thought token được ghi nhận, nếu nhà cung cấp trả về. |
| `run_input_tokens` | Số input token ghi nhận cho dòng gọi API trong lượt chạy hiện tại. |
| `run_output_tokens` | Số output token ghi nhận cho dòng gọi API trong lượt chạy hiện tại. |
| `run_thought_tokens` | Số thought token ghi nhận cho dòng gọi API trong lượt chạy hiện tại. |

Các cột token gốc được giữ khi sử dụng lại cache, nên có thể lặp qua
nhiều dòng hoặc snapshot. Khi tổng hợp usage của các kết quả đã lưu,
cần xử lý trùng `cache_key`; không cộng trực tiếp toàn bộ các dòng
trong `llm_results.csv`.

Các cột `run_*_tokens` phản ánh usage ghi nhận cho lượt chạy hiện tại.
Khi dùng cache hoặc tái sử dụng kết quả trong cùng lượt chạy, các cột
này bằng `0`. Một số trường hợp lỗi hoặc thiếu usage có thể không ghi
nhận đủ token thực tế.

---

## 8. Cache LLM

**File:** `data/processed/llm_cache.jsonl`

File có định dạng JSON Lines: mỗi dòng là một đối tượng JSON.

| Trường | Ý nghĩa |
|---|---|
| `key` | Khóa cache được tạo bằng SHA-256 từ model, prompt và schema kết quả. |
| `result` | Kết quả phân tích review đã được lưu. |
| `usage` | Thông tin token của lần gọi tạo ra kết quả, nếu có. |

Prompt dùng để tạo khóa có chứa nội dung review và các aspect được yêu
cầu. Khóa không trực tiếp chứa `review_id` hoặc `snapshot_date`.

Do khóa phụ thuộc vào model, prompt và schema, việc thay đổi các thành
phần này có thể tạo khóa mới và không khớp với cache cũ.

---

## 9. Kết quả baseline

**File:** `data/processed/baseline_results.csv`

**Mỗi dòng:** Kết quả phân tích bằng phương pháp từ khóa cho một review
tại snapshot được chọn.

| Cột / nhóm cột | Ý nghĩa |
|---|---|
| `snapshot_date`, `review_id`, `listing_id`, `review_date` | Thông tin nhận diện review và snapshot. |
| `llm_sample`, `manual_sample` | Dấu đánh dấu mẫu LLM và mẫu nhãn tay. |
| `sentiment` | Cảm xúc do baseline dự đoán: `positive`, `mixed`, `negative` hoặc `unknown`. |
| `aspects_positive` | Danh sách aspect được khen theo baseline. |
| `aspects_negative` | Danh sách aspect bị chê theo baseline. |
| `language` | Mã ngôn ngữ do baseline dự đoán hoặc `und`. |
| `baseline_status` | Trạng thái xử lý: `success`, `empty_comment` hoặc `automated_comment`. |

`unknown` cho biết baseline không xác định được sentiment theo quy tắc
đang sử dụng; không nên tự động xem giá trị này là `positive`, `mixed`
hoặc `negative`.

---

## 10. Báo cáo đánh giá LLM và baseline

Các bảng đánh giá sử dụng tập nhãn tay để so sánh với kết quả của LLM
và baseline trên các review đủ điều kiện ghép dữ liệu.

### 10.1. Tổng hợp chỉ số đánh giá

**File:** `reports/evaluation_summary.csv`

| Cột | Ý nghĩa |
|---|---|
| `method` | Phương pháp được đánh giá: `llm` hoặc `baseline`. |
| `task` | Tác vụ: `sentiment`, `language`, `aspects_positive` hoặc `aspects_negative`. |
| `metric` | Chỉ số được tính cho tác vụ. |
| `value` | Giá trị chỉ số trên thang từ `0` đến `1`. |
| `n_reviews` | Số review trong tập được sử dụng để tính chỉ số. |
| `n_labels_used` | Số lớp có nhãn thật được dùng để tính `macro_f1_supported`; để trống với các dòng chỉ số khác. |

Các chỉ số:

| Chỉ số | Ý nghĩa |
|---|---|
| `accuracy` | Tỷ lệ dự đoán đúng nhãn. |
| `macro_f1` | Trung bình F1 của các lớp hoặc các aspect theo cách tính tương ứng. |
| `micro_f1` | F1 được tính sau khi gộp các trường hợp đúng, thừa và thiếu trên các aspect. |
| `exact_match_accuracy` | Tỷ lệ review có toàn bộ tập aspect dự đoán khớp chính xác với tập nhãn tay. |

Ví dụ: `value = 0.85` tương ứng với `85%`.

Với sentiment, `macro_f1` hiện tính trên ba lớp `positive`, `mixed` và
`negative`; nếu TP, FP và FN của một lớp đều bằng 0, F1 của lớp đó được
quy ước bằng 0.

`macro_f1_supported` chỉ tính các lớp có support lớn hơn 0. Chỉ số này
cần được đọc cùng số FP trong `evaluation_by_label.csv`, vì một lớp
không có nhãn thật vẫn có thể bị dự đoán thừa.

`value` có thể để trống nếu chỉ số không xác định hoặc không có lớp đủ
điều kiện để tính.

### 10.2. Chi tiết từng review

**File:** `reports/evaluation_details.csv`

**Mỗi dòng:** Một review được ghép với nhãn tay và kết quả dự đoán.

| Cột / nhóm cột | Ý nghĩa |
|---|---|
| `review_id` | Mã review. |
| `review_text` | Nội dung review, nếu có trong dữ liệu nhãn tay. |
| `manual_*` | Các nhãn tham chiếu do người gán nhãn. |
| `llm_*` | Kết quả hoặc trạng thái tương ứng của LLM. |
| `baseline_*` | Kết quả hoặc trạng thái tương ứng của baseline. |
| `<method>_sentiment_correct` | Dự đoán sentiment của phương pháp có khớp nhãn tay hay không. |
| `<method>_language_correct` | Dự đoán ngôn ngữ của phương pháp có khớp nhãn tay hay không. |
| `<method>_positive_aspects_correct` | Tập aspect được khen có khớp hoàn toàn với nhãn tay hay không. |
| `<method>_negative_aspects_correct` | Tập aspect bị chê có khớp hoàn toàn với nhãn tay hay không. |
| `<method>_positive_aspect_thua` | Các aspect khen được dự đoán nhưng không có trong nhãn tay. |
| `<method>_positive_aspect_thieu` | Các aspect khen có trong nhãn tay nhưng không được dự đoán. |
| `<method>_negative_aspect_thua` | Các aspect chê được dự đoán nhưng không có trong nhãn tay. |
| `<method>_negative_aspect_thieu` | Các aspect chê có trong nhãn tay nhưng không được dự đoán. |

`<method>` là `llm` hoặc `baseline`.

### 10.3. Các trường hợp cần phân tích lỗi

**File:** `reports/evaluation_errors.csv`

File có cấu trúc tương tự `evaluation_details.csv`, nhưng chỉ giữ các
review có ít nhất một điểm không khớp giữa nhãn tay và kết quả của
**LLM hoặc baseline**.

Do đó, một dòng xuất hiện trong file này chưa chắc là lỗi của LLM; cần
xem các cột của từng phương pháp trước khi kết luận.

---
### 10.4. Kết quả theo từng lớp và aspect

**File:** `reports/evaluation_by_label.csv`

**Mỗi dòng:** Kết quả của một phương pháp trên một lớp sentiment,
ngôn ngữ hoặc aspect tại snapshot được đánh giá.

| Cột | Ý nghĩa |
|---|---|
| `snapshot` | Snapshot được chọn để đánh giá. |
| `method` | Phương pháp: `llm` hoặc `baseline`. |
| `task` | Tác vụ: sentiment, ngôn ngữ, aspect tích cực hoặc aspect tiêu cực. |
| `label` | Tên lớp hoặc aspect đang được đánh giá. |
| `support` | Số review có lớp/aspect này trong nhãn tay. |
| `predicted_count` | Số review được phương pháp dự đoán có lớp/aspect này. |
| `tp` | Số dự đoán đúng lớp/aspect. |
| `fp` | Số dự đoán thừa lớp/aspect. |
| `fn` | Số trường hợp có lớp/aspect trong nhãn tay nhưng bị dự đoán thiếu. |
| `precision` | Tỷ lệ dự đoán lớp/aspect là đúng. |
| `recall` | Tỷ lệ nhãn thật của lớp/aspect được nhận diện đúng. |
| `f1` | F1 của lớp/aspect. |
| `n_reviews` | Tổng số review đủ điều kiện trong tập đánh giá. |

Các ô precision, recall hoặc F1 để trống khi chỉ số tương ứng không xác
định. Một aspect có `support = 0` vẫn có thể có `fp > 0`.

### 10.5. Độ phủ của tập đánh giá

**File:** `reports/evaluation_coverage.csv`

**Mỗi dòng:** Một review trong file nhãn tay và các điều kiện dùng để
quyết định review có được đưa vào đánh giá hay không.

| Cột / nhóm cột | Ý nghĩa |
|---|---|
| `review_id` | Mã review trong tập nhãn tay. |
| `missing_review` | Không tìm thấy review trong dữ liệu QA của snapshot. |
| `missing_llm`, `missing_baseline` | Không tìm thấy dự đoán tương ứng. |
| `llm_not_success`, `baseline_not_success` | Có dự đoán nhưng trạng thái xử lý khác `success`. |
| `manual_marker_invalid` | Review không được đánh dấu thuộc mẫu nhãn tay trong kết quả baseline. |
| `text_unchecked` | Không có nội dung nhãn tay để đối chiếu với review sau QA. |
| `text_changed` | Nội dung trong nhãn tay khác nội dung review sau QA. |
| `eligible` | Review đủ điều kiện dùng để tính điểm cho cả hai phương pháp. |
| `reasons` | Danh sách lý do khiến review không đủ điều kiện. |

Một review có thể có nhiều lý do bị loại. Nếu không có review đủ điều
kiện, bước đánh giá trả trạng thái `skipped`.
## 11. Báo cáo QA

### 11.1. Tổng hợp QA

**File:** `reports/qa_report.csv`

Mỗi dòng mô tả một kết quả tổng hợp QA, số dòng trước/sau hoặc tác động
của QA tới một KPI.

| Cột | Ý nghĩa |
|---|---|
| `snapshot` | Snapshot đang được kiểm tra. |
| `table` | Bảng dữ liệu: `listings`, `calendar` hoặc `reviews`. |
| `record_type` | Loại dòng báo cáo: `flag`, `fix`, `row_count` hoặc `kpi_impact`. |
| `rule` | Tên quy tắc hoặc nội dung được báo cáo. |
| `true_rows` | Số dòng có cờ tương ứng bằng `True`, khi áp dụng. |
| `total_rows` | Tổng số dòng dùng làm mẫu số, khi áp dụng. |
| `percent` | Tỷ lệ phần trăm dòng có cờ tương ứng. |
| `has_issue` | Có phát hiện dòng bị gắn cờ hay không, khi áp dụng. |
| `metric` | Tên chỉ số hoặc số đo được báo cáo. |
| `unit` | Đơn vị của chỉ số. |
| `before_value` | Giá trị trước bước lọc QA tương ứng. |
| `after_value` | Giá trị sau bước lọc QA tương ứng. |
| `delta` | Chênh lệch `after_value - before_value`. |
| `area` | Khu vực được sử dụng khi tính tác động KPI. |
| `before_n` | Số giá trị hợp lệ dùng tính chỉ số trước lọc. |
| `after_n` | Số giá trị hợp lệ dùng tính chỉ số sau lọc. |

Ý nghĩa `record_type`:

| Giá trị | Ý nghĩa |
|---|---|
| `flag` | Thống kê số dòng thỏa một điều kiện QA. |
| `fix` | Thống kê dấu hiệu liên quan đến một bước xử lý hoặc làm sạch. |
| `row_count` | Thống kê số dòng trước và sau bước xử lý tương ứng. |
| `kpi_impact` | So sánh chỉ số trước và sau khi áp dụng điều kiện QA. |

File sử dụng chung một bộ cột cho nhiều loại dòng. Vì vậy, một số ô
rỗng là bình thường khi cột đó không áp dụng cho `record_type`
tương ứng.

### 11.2. Kết quả tự kiểm tra

**File:** `reports/qa_checks.csv`

| Cột | Ý nghĩa |
|---|---|
| `snapshot` | Snapshot được kiểm tra. |
| `table` | Bảng dữ liệu được kiểm tra. |
| `check` | Tên kiểm tra. |
| `expected` | Giá trị hoặc điều kiện kỳ vọng. |
| `actual` | Giá trị thực tế. |
| `passed` | Kiểm tra đạt hay không đạt. |

### 11.3. Các quy tắc không thực hiện

**File:** `reports/qa_skipped.csv`

| Cột | Ý nghĩa |
|---|---|
| `snapshot` | Snapshot liên quan. |
| `table` | Bảng dữ liệu liên quan. |
| `rule` | Quy tắc QA bị bỏ qua. |
| `reason` | Lý do bỏ qua, ví dụ cột cần kiểm tra không có trong dữ liệu. |

---

## 12. Báo cáo ước tính chi phí LLM

**File:** `reports/llm_cost.csv`

**Mỗi dòng:** Thông tin mẫu, đơn giá tham chiếu và ước tính chi phí
theo cấu hình.

| Cột / nhóm cột | Ý nghĩa |
|---|---|
| `city` | Thành phố được phân tích. |
| `snapshot` | Snapshot được sử dụng để ước tính. |
| `model` | Model được sử dụng cho mẫu. |
| `pricing_model` | Model dùng để tham chiếu đơn giá. |
| `pricing_tier` | Nhóm đơn giá theo cấu hình. |
| `pricing_date` | Ngày tham chiếu đơn giá. |
| `pricing_source` | Nguồn tham chiếu đơn giá. |
| `currency` | Đơn vị tiền tệ, hiện tại là `USD`. |
| `sample_reviews` | Số review mẫu thành công được sử dụng để ước tính. |
| `unique_cache_keys` | Số khóa cache khác nhau trong mẫu được thống kê. |
| `city_unique_reviews` | Số review duy nhất trong dữ liệu nguồn của toàn thành phố tại snapshot. |
| `avg_input_tokens_per_review` | Input token trung bình trên một review mẫu. |
| `avg_output_tokens_per_review` | Output token trung bình trên một review mẫu. |
| `avg_thought_tokens_per_review` | Thought token trung bình trên một review mẫu. |
| `estimated_input_tokens` | Input token ước tính khi mở rộng ra toàn bộ review của thành phố. |
| `estimated_output_tokens` | Output token ước tính khi mở rộng ra toàn bộ review của thành phố. |
| `estimated_thought_tokens` | Thought token ước tính khi mở rộng ra toàn bộ review của thành phố. |
| `input_usd_per_million` | Đơn giá input cho một triệu token theo cấu hình. |
| `output_usd_per_million` | Đơn giá output cho một triệu token theo cấu hình. |
| `estimated_input_cost_usd` | Chi phí input ước tính. |
| `estimated_output_cost_usd` | Chi phí output ước tính theo cách tính và đơn giá cấu hình. |
| `estimated_total_cost_usd` | Tổng chi phí ước tính. |

Đây là **ước tính theo usage của mẫu và đơn giá cấu hình**, không phải
hóa đơn thực tế. Chi phí thực tế có thể khác do thay đổi đơn giá, số
lần gọi lại, hạn mức hoặc cách nhà cung cấp tính phí.