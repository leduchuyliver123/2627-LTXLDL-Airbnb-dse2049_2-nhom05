
# BÁO CÁO KIỂM TRA DỮ LIỆU BÀI TẬP LỚN INSIDE AIRBNB

**Môn học:** Lập trình xử lý dữ liệu (UET.DSE2049) — Học kỳ 1, Năm học 2026–2027  
**Lớp học phần:** DSE2049_2  
**Nhóm:** Nhóm 05 
**Thành phố được phân công:** Toronto
**Mã dữ liệu:** `DSE2049-C02-G05-toronto`  
**Bốn mốc snapshot:** `2025-09-11`, `2025-12-12`, `2026-03-19`, `2026-06-15`  

---

### Thành viên nhóm

| STT | Họ và tên | Mã sinh viên | GitHub Username | Vai trò |
|:---:|---|:---:|---|---|
| 1 | Lê Đức Huy | 25022869 | `leduchuyliver123` | Trưởng nhóm |
| 2 | Nguyễn Hải Lâm | 25022909 | `BenAnhBen` | Thành viên |
| 3 | Trần Huy Hòa | 25022859| `HoaLangThang` | Thành viên |


## 1. Tệp không tải hoặc không đọc được

Không ghi nhận lỗi tải hoặc đọc ở cả bốn mốc.

## 2. Mẫu LLM và mẫu nhãn tay tìm được

- 2025-09-11: LLM 1000/1000; nhãn tay 100/100.
- 2025-12-12: LLM 1000/1000; nhãn tay 100/100.
- 2026-03-19: LLM 1000/1000; nhãn tay 100/100.
- 2026-06-15: LLM 1000/1000; nhãn tay 100/100.

## 3. Cột listings có tỷ lệ NaN từ 90%

- 2025-09-11: `neighbourhood_group_cleansed`, `calendar_updated`
- 2025-12-12: `neighborhood_overview`, `neighbourhood`, `neighbourhood_group_cleansed`, `price`, `calendar_updated`, `estimated_revenue_l365d`
- 2026-03-19: `neighborhood_overview`, `host_since`, `host_response_time`, `host_response_rate`, `host_acceptance_rate`, `host_thumbnail_url`, `host_neighbourhood`, `host_total_listings_count`, `host_verifications`, `neighbourhood`, `neighbourhood_group_cleansed`, `calendar_updated`, `instant_bookable`
- 2026-06-15: `neighborhood_overview`, `host_since`, `host_response_time`, `host_response_rate`, `host_acceptance_rate`, `host_thumbnail_url`, `host_neighbourhood`, `host_total_listings_count`, `host_verifications`, `neighbourhood`, `neighbourhood_group_cleansed`, `calendar_updated`, `instant_bookable`

## 4. Cột dự kiến dùng cho phân tích bị thiếu

Danh sách cột dưới đây lấy từ analysis_columns trong cấu hình. Nhóm cần xác nhận danh sách này theo KPI dự kiến.

- 2025-09-11: Không có ô thiếu trong các cột dự kiến.
- 2025-12-12: Không có ô thiếu trong các cột dự kiến.
- 2026-03-19: Không có ô thiếu trong các cột dự kiến.
- 2026-06-15: `price`: 20

Các số trên là số ô thiếu; 'không có cột' nghĩa là tệp nguồn không chứa trường đó. Price chỉ được đánh giá cho phân tích tại mốc cuối.

Hướng xử lý đề xuất: giữ nguyên dữ liệu nguồn và gắn cờ thiếu. Khi tính KPI giá, chỉ dùng giá hợp lệ ở mốc cuối và công bố số quan sát được dùng. Với cột thiếu khác, nhóm chọn loại khỏi từng phép tính hoặc điều chỉnh KPI; không tự điền giá trị khi chưa có căn cứ.

## 5. Kết luận

Dữ liệu đạt các kiểm tra số lượng và ID được giao, có thể tiếp tục bước QA và phân tích. Nhóm cần áp dụng phương án xử lý thiếu đã nêu ở câu 4.
