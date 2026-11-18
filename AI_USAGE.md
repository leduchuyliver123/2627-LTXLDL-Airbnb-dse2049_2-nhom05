# Khai báo sử dụng AI — Nhóm 5

## 1. Công cụ AI đã sử dụng

### 1.1. Codex của OpenAI

Nhóm sử dụng Codex như một trợ lý lập trình và trao đổi kỹ thuật trong
quá trình thực hiện bài tập lớn.

Các công việc có sử dụng AI gồm:

- Giải thích cấu trúc và luồng xử lý dữ liệu của dự án.
- Đề xuất hoặc viết các đoạn mã Python theo yêu cầu của nhóm.
- Hỗ trợ triển khai và giải thích phần QA, KPI và trực quan hóa.
- Hỗ trợ triển khai baseline, evaluate, cache LLM và thống kê token.
- Gợi ý cách kiểm tra kết quả và phân tích các trường hợp bất đồng
  giữa LLM, baseline và nhãn tham chiếu.
- Hỗ trợ tạo bản nháp báo cáo bằng LaTeX.

Nhóm lựa chọn bộ quy tắc QA, các ngưỡng và số liệu đối chiếu QA,
các KPI và hướng trực quan hóa. Trong quá trình trao đổi, AI cũng đưa
ra một số phương án triển khai và nhận xét để nhóm xem xét.

Nhóm đọc lại, lựa chọn, chỉnh sửa và áp dụng các đoạn mã được AI đề
xuất vào dự án; nhóm chịu trách nhiệm về mã nguồn, dữ liệu, kết quả và
các kết luận đã nộp.

### 1.2. Gemini API trong pipeline

Dự án sử dụng Gemini API với model `gemini-3.5-flash-lite` như một
thành phần của bài toán phân tích review.

Model được dùng để trích xuất:

- Sentiment tổng thể.
- Các aspect được khen và bị chê.
- Ngôn ngữ của review.

Đầu ra được lưu trong cache và so sánh với baseline, bộ nhãn tham chiếu
của nhóm.

### 1.3. Công cụ khác

[Mô tả các công cụ AI khác mà thành viên trong nhóm thực sự đã dùng,
tên công cụ, mục đích và file hoặc phần công việc liên quan. Nếu không
có, ghi rõ không sử dụng thêm công cụ AI khác.]

## 2. Các prompt then chốt

Các prompt dưới đây được diễn đạt lại ngắn gọn từ quá trình trao đổi
với AI, nhằm mô tả yêu cầu và phần công việc liên quan.

| STT | Nội dung yêu cầu | File hoặc công việc liên quan |
|---|---|---|
| 1 | Hướng dẫn mình cách viết để pipeline nhận thêm các flag  | `pipeline.py` |
| 2 | Dựa trên bộ QA trong file word và ngưỡng QA đã được chọn trong file config, Viết các hàm xử lí QA theo đúng bộ quy tắc cho từng mốc | `src/qa.py`, `configs/toronto.yaml` |
| 3 | Hỗ trợ mình phần viết số dòng trước–sau và tác động của QA lên một số KPI. | `src/qa.py`, `reports/qa_report.csv` |
| 4 | Hỗ trợ viết phần đánh giá LLM và baseline trên cùng tập nhãn tay manual_label.csv ,  tính accuracy, F1 và xuất các trường hợp bị lệch | `src/evaluate.py`, `reports/evaluation_*.csv` |
| 5 | Hỗ trợ để mỗi lần gọi api llm có thể lưu thêm token usage vào file cache . | `src/llm.py`, `data/processed/llm_cache.jsonl` |
| 6 | Dựa trên các KPI được liệt kê dưới đây và công thức tính, hỗ trợ viết hàm nhỏ tính KPI  | `src/kpi.py`, `data/processed/kpi_*.csv` |
| 7 | Dựa theo hướng visualization vừa liệt kê, hãy tạo các hàm nhỏ minh họa theo 5 hướng này | `src/viz.py`, `figures/` |
| 8 | Hỗ trợ thống kê token và ước tính chi phí xử lý review toàn thành phố theo model, đơn giá và các giả định được khai báo. | `src/llm.py`, `reports/llm_cost.csv` |
| 9 | Hãy  hỗ trợ tạo bản nháp báo cáo LaTeX theo từng mục Bối cảnh nhóm chọn -> Data -> QA -> KPI -> VIZ -> LLM , theo font chữ TeX Gyre Termes  | Bản nháp báo cáo LaTeX; nhóm rà soát nội dung trước khi nộp. |

## 3. Sử dụng AI liên quan đến nhãn tham chiếu

Trong giai đoạn chạy thử evaluate, nhóm có yêu cầu AI gợi ý 10 nhãn
để thử định dạng và luồng xử lý.

Các `review_id` trong ví dụ thử xuất hiện trong tập 100 review hiện tại.
Điều này không tự xác định được nhãn cuối cùng của các review đó do ai
gán hoặc đã được chỉnh sửa như thế nào.

[Mô tả đúng thực tế: các thành viên nào đã đọc review, cách kiểm tra
hoặc gán lại 10 nhãn thử, cách gán các nhãn còn lại và cách nhóm chốt
nhãn cuối. Nếu có dùng gợi ý của AI, mô tả rõ mức độ sử dụng.]

Khi trình bày kết quả đánh giá, nhóm phân biệt nhãn do LLM dự đoán với
nhãn tham chiếu dùng để đánh giá; không xem kết quả AI là nhãn tay độc
lập nếu chưa được con người kiểm tra và chốt theo quy trình đã khai báo.

## 4. Ví dụ AI đề xuất chưa phù hợp và cách xử lý

### 4.1. Phân biệt cờ lỗi và cờ đã làm sạch trong báo cáo QA

Trong một phiên bản gợi ý tổng hợp QA, điều kiện
`has_issue = bool(n_true > 0)` được áp dụng cho cả cờ `qa_*` và
`fix_*`.

Điều này có thể khiến số dòng được làm sạch văn bản bị hiểu thành số
dòng có lỗi, trong khi `fix_*` được dùng để ghi nhận thao tác hoặc đặc
điểm liên quan đến làm sạch.

Sau khi đối chiếu lại ý nghĩa các cờ, nhóm điều chỉnh logic trong
`src/qa.py`: dòng `fix_*` để `has_issue` trống; các dòng cờ QA vẫn
được đánh giá theo số lượng vi phạm.

### 4.2. [Bổ sung ví dụ AI sai khác nếu nhóm có]

[Mô tả ví dụ thực tế: AI đề xuất gì, sai ở đâu, nhóm phát hiện bằng
cách nào, file nào bị ảnh hưởng và cuối cùng đã sửa ra sao.]

## 5. Cách kiểm chứng kết quả

Nhóm đã sử dụng các cách kiểm tra sau trong phạm vi công việc đã thực
hiện:

- Đọc lại các đoạn mã được đề xuất và đối chiếu với quy tắc QA, KPI,
  cấu hình và mục tiêu phân tích của nhóm.
- Chạy lại các bước của pipeline và kiểm tra các file kết quả được sinh.
- Đối chiếu `reports/qa_checks.csv`, `reports/qa_report.csv` và
  `reports/qa_skipped.csv` với dữ liệu và các ngưỡng QA.
- Kiểm tra các bảng KPI theo `neighbourhood_cleansed` và
  `analysis_area`, bao gồm số dòng, cỡ mẫu và đơn vị.
- Kiểm tra cache LLM, trạng thái xử lý và thông tin token được lưu.
- Đối chiếu kết quả LLM và baseline với bộ nhãn tham chiếu thông qua
  `evaluation_summary.csv`, `evaluation_details.csv` và
  `evaluation_errors.csv`.
- Kiểm tra các hình được sinh, tiêu đề, chú giải, thang đo, số mẫu và
  các số liệu hiển thị so với file KPI hoặc báo cáo đánh giá.
- Khi diễn giải, phân biệt số review với số booking; phân biệt ngày
  còn trống hoặc không khả dụng trên calendar với tình trạng đã đặt
  phòng thực tế.

[Mô tả thêm các phép kiểm tra thực tế khác mà nhóm đã làm. Chỉ ghi đã
kiểm thử trên máy sạch hoặc đã đối chiếu thủ công toàn bộ nhãn nếu nhóm
thực sự thực hiện.]

## 6. Giới hạn của kết quả

Bộ đánh giá hiện có 100 review, trong đó 95 review có sentiment
`positive`, 5 review `mixed`, không có sentiment tổng thể `negative`
và toàn bộ là tiếng Anh.

Vì vậy, kết quả đánh giá chưa đủ để kết luận về khả năng xử lý lớp
sentiment `negative` hoặc các ngôn ngữ khác. Một review vẫn có thể
chứa aspect tiêu cực dù sentiment tổng thể không phải `negative`.

Các kết quả KPI, trực quan hóa và phân tích LLM chủ yếu mô tả mẫu
được phân công; không tự đại diện cho toàn bộ thị trường Toronto.