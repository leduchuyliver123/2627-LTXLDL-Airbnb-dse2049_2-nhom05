# Khai báo sử dụng AI — Nhóm 5

## 1. Công cụ AI đã sử dụng

### 1.1. Gemini Pro, 4 Hydrogen

Nhóm sử dụng Gemini Pro 3.1, Gemini 4 Hydrogen trong quá trình trao đổi hướng phát triển dự án và hỗ trợ phần code

Các công việc có sử dụng AI gồm:
- Giải thích cơ chế thu thập dữ liệu của AirBnB để từ đó tạo bộ QA hợp lí và tính toán KPI phù hợp với bài toán nhóm chọn.
- Đề xuất hoặc viết các đoạn mã Python theo yêu cầu của nhóm.
- Hỗ trợ triển khai code phần QA, KPI và trực quan hóa.
- Hỗ trợ triển khai code baseline, evaluate, cache LLM và thống kê token.


Nhóm lựa chọn bộ quy tắc QA, các ngưỡng và số liệu đối chiếu QA,
các KPI và hướng trực quan hóa. Trong quá trình trao đổi, AI cũng đưa
ra một số phương án triển khai và nhận xét để nhóm xem xét.

Nhóm đọc lại, lựa chọn, chỉnh sửa và áp dụng các đoạn mã được AI đề
xuất vào dự án; nhóm chịu trách nhiệm về mã nguồn, dữ liệu, kết quả và
các kết luận đã nộp.

### 1.2. Claude Sonnet 

Trong quá trình làm dự án , nhóm cũng sử dụng thêm model Claude Sonnet để hỗ trợ phần xử lí dữ liệu và visualization cho các KPI

Các công việc có sử dụng AI gồm:
- Đề xuất hoặc viết các đoạn mã Python theo yêu cầu của nhóm.
- Kiểm thử , phân tích công thức và tính hợp lí của các ý tưởng KPI của nhóm.
- Hỗ trợ tạo bản nháp báo cáo bằng LaTeX.

### 1.3. Gemini API trong pipeline

Dự án sử dụng Gemini API với model `gemini-3.5-flash-lite` như một
thành phần của bài toán phân tích review.

Model được dùng để trích xuất:

- Sentiment tổng thể.
- Các aspect được khen và bị chê.
- Ngôn ngữ của review.

Đầu ra được lưu trong cache và so sánh với baseline, bộ nhãn tham chiếu
của nhóm.



## 2. Các prompt then chốt

Các prompt dưới đây được diễn đạt lại ngắn gọn từ quá trình trao đổi
với AI, nhằm mô tả yêu cầu và phần công việc liên quan.

| STT | Nội dung yêu cầu | File hoặc công việc liên quan |
|---|---|---|
| 1 | Gợi ý mình cách viết để pipeline nhận thêm các tham số flag khi chạy | `run_pipeline.py` |
| 2 | Dựa trên bộ QA trong file word và ngưỡng QA đã được chọn trong file config, triển khai hàm xử lý QA theo đúng bộ quy tắc cho từng mốc | `src/qa.py`, `configs/toronto.yaml` |
| 3 | Bổ sung hàm xuất bảng thống kê số dòng trước–sau và tác động của QA flag lên các KPI. | `src/qa.py`, `reports/qa_report.csv` |
| 4 | Hỗ trợ xuất file thống kê các dòng có sự bất đồng giữa đánh giá LLM và baseline trên cùng tập nhãn tay data/samples/manual_labels.csv,  tính accuracy, F1  | `src/evaluate.py`, `reports/evaluation_*.csv` |
| 5 | Tối ưu hàm gọi API LLM để ghi bổ sung thông tin token usage vào file cache hiện có. | `src/llm.py`, `data/processed/llm_cache.jsonl` |
| 6 | Dựa trên các KPI được liệt kê dưới đây và công thức tính, hãy viết các hàm nhỏ tính KPI  | `src/kpi.py`, `data/processed/kpi_*.csv` |
| 7 | Dựa theo hướng visualization vừa liệt kê, hãy tạo các hàm nhỏ minh họa theo 5 hướng này | `src/viz.py`, `figures/` |
| 8 | Hỗ trợ thống kê token và ước tính chi phí xử lý review toàn thành phố theo model, đơn giá được khai báo trong file config. | `src/llm.py`, `reports/llm_cost.csv` |
| 9 | Tạo khung cấu trúc (template) báo cáo LaTeX với font chữ TeX Gyre Termes theo bố cục Bối cảnh -> Data -> QA -> KPI -> VIZ -> LLM cho mình.| Khung báo cáo LaTeX; nhóm tự hoàn thiện nội dung và rà soát trước khi nộp. |



## 4. Ví dụ AI đề xuất chưa phù hợp và cách xử lý

### 4.1. Xác định cửa sổ 30 ngày của calendar khi tính KPI.

Trong một phương án tính KPI, AI đề xuất lấy 30 ngày kể từ ngày nhỏ nhất xuất hiện trong dữ liệu calendar. Tuy nhiên, ngày đầu tiên trong file không nhất thiết thống nhất giữa các snapshot (Trong dữ liệu hiện tại có 1 snapshot bị lệch một ngày), nên cách này có thể khiến cửa sổ phân tích giữa các mốc bị lệch nhau.

Sau khi đối chiếu với cách nhóm xác định khoảng thời gian phân tích, nhóm điều chỉnh src/kpi.py  để lấy 30 ngày từ ngày sau snapshot đến ngày thứ 30 sau snapshot. Ngày bắt đầu và kết thúc cũng được ghi trong bảng KPI để dễ kiểm tra.

### 4.2. Giữ lại nội dung review gốc

Trong một phương án làm sạch review, AI đề xuất thay thế trực tiếp nội dung trong cột comments bằng văn bản sau xử lý. Cách này làm mất bản gốc trong bảng sau QA, gây khó khăn khi cần đối chiếu kết quả làm sạch.

Nhóm điều chỉnh src/qa.py để giữ nguyên comments, đồng thời tạo cột mới comments_clean cho các bước xử lý tiếp theo. Các cờ fix_* ghi nhận đặc điểm liên quan đến việc làm sạch, giúp nhóm kiểm tra lại khi cần.

### 4.3. Giữ lại các dòng trùng khóa để kiểm tra
Trong một phương án xử lý dữ liệu, AI đề xuất loại bỏ các dòng trùng khóa ngay trong bước QA. Cách này làm thay đổi số dòng của dữ liệu đầu vào và khiến nhóm khó xem lại đầy đủ các bản ghi liên quan đến khóa bị trùng.

Sau khi xem xét mục tiêu của bước QA, nhóm điều chỉnh src/qa.py để giữ lại các dòng trong file QA và gắn cờ qa_duplicate_key cho tất cả dòng thuộc khóa trùng. Các bước tính KPI sau đó sử dụng cờ phù hợp để lọc dữ liệu.

## 5. Cách kiểm chứng kết quả

Nhóm đã sử dụng các cách kiểm tra sau trong phạm vi công việc đã thực
hiện:

- Dữ liệu sau lọc: Đối chiếu số dòng listings, calendar và reviews với số lượng được phân công; kiểm tra loại phòng, số listing không có review và số listing theo vùng.
- QA: Xem reports/qa_checks.csv, reports/qa_report.csv và reports/qa_skipped.csv để đối chiếu số liệu thực tế, các dòng được gắn cờ và các quy tắc được bỏ qua. Tại thời điểm kiểm tra, 55/55 phép kiểm tra trong qa_checks.csv đạt điều kiện đã cấu hình.
- KPI: Kiểm tra các bảng theo neighbourhood_cleansed và analysis_area, chú ý số dòng, cỡ mẫu, đơn vị và mốc thời gian. Với KPI calendar, đối chiếu ngày bắt đầu và kết thúc của cửa sổ 30 ngày; với KPI giá, kiểm tra mốc dữ liệu được sử dụng.
- LLM và baseline: Kiểm tra trạng thái xử lý, cache và thông tin token; đối chiếu các chỉ số và trường hợp bất đồng với nhãn tham chiếu trong evaluation_summary.csv, evaluation_details.csv và evaluation_errors.csv.
- Visualization: Đối chiếu tiêu đề, chú giải, thang đo, số mẫu và số liệu trên hình với bảng KPI hoặc báo cáo đánh giá tương ứng.
- Diễn giải: Phân biệt số review với số booking; không xem trực tiếp ngày không khả dụng trên calendar là ngày đã được đặt phòng. Kết quả đánh giá LLM được xem xét cùng phân bố nhãn và các trường hợp dự đoán sai.



## 6. Giới hạn của kết quả

Bộ đánh giá hiện có 100 review, trong đó 95 review có sentiment
`positive`, 5 review `mixed`, không có sentiment tổng thể `negative`
và toàn bộ là tiếng Anh.

Vì vậy, kết quả đánh giá chưa đủ để kết luận về khả năng xử lý lớp
sentiment `negative` hoặc các ngôn ngữ khác. Một review vẫn có thể
chứa aspect tiêu cực dù sentiment tổng thể không phải `negative`.

Các kết quả KPI, trực quan hóa và phân tích LLM chủ yếu mô tả mẫu
được phân công; không tự đại diện cho toàn bộ thị trường Toronto.