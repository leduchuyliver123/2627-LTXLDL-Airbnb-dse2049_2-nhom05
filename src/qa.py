#   làm sạch + bộ quy tắc QA, xuất qa_report.csv
"""

"""
# access các tham số cần thiết trong config file yaml cho qa bằng dict = config["qa"], tự định nghĩa thêm biến cần dùng trong file yaml
# Review trước các số ở các cột cần dùng 
#  filtered trả về 
"""filtered = [
    {
        # Tệp đang xử lý
        "snapshot": "2025-09-11",
        "table": "listings",
        "source_path": "<raw>/2025-09-11/listings.csv.gz",
        "url": "<URL nguồn>",

        # Kết quả xử lý
        "status": "filtered",
        "error": None,

        # Số lượng cột và dòng
        "source_columns": 79,
        "output_columns": 81,
        "source_rows": 21356,
        "kept_rows": 1000,

        # Kiểm tra ID và khóa
        "unique_ids": 1000,
        "unique_keys": 1000,
        "duplicate_keys": 0,
        "missing_ids_count": 0,
        "missing_ids": [],

        # Chỉ có số đếm khi xử lý bảng reviews
        "llm_ids_found": None,
        "manual_ids_found": None,

        # Tệp sau khi lọc
        "output_path": "<raw>/2025-09-11/listings_filtered.csv.gz", -> Đoạn cần dùng để QA
        "output_bytes": 632883,
    },

    # Các phần tử calendar, reviews và snapshot tiếp theo...
]"""
# config là các số liệu trong file yaml , tự define biến để dùng 
def run_qa(config, filtered):
    ...