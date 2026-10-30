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

"""
QA: mỗi quy tắc kiểm tra = 1 cột True/False gắn vào từng dòng dữ liệu.

    qa_xxx = True   -> dòng này VI PHẠM quy tắc xxx (có vấn đề)
    qa_xxx = False  -> dòng này ổn

Kết quả trả về:
    1. File dữ liệu cho từng (snapshot, bảng): các dòng gốc + các cột qa_... (không xóa dòng nào)
       -> data/processed/<snapshot>/<bảng>_qa.csv.gz
    2. Bảng tổng hợp reports/qa_report.csv: với mỗi snapshot + bảng, quy tắc nào có bao nhiêu dòng True.
"""
from pathlib import Path

import pandas as pd


def to_number(series):
    """'$1,234.00' -> 1234.0. Rỗng hoặc sai -> NaN."""
    return pd.to_numeric(series.str.replace(r"[^0-9.\-]", "", regex=True), errors="coerce")


def flag_empty(df, columns):
    """Thêm cột qa_empty_<cột> = True nếu ô đó rỗng."""
    for col in columns:
        df[f"qa_empty_{col}"] = (df[col] == "") if col in df.columns else True  # thiếu cả cột -> True hết



# Quy tắc riêng từng bảng (chỉ việc thêm cột qa_...)

def qa_listings(df, qa):
    flag_empty(df, ["id", "price", "neighbourhood_cleansed", "analysis_area"])

    price = to_number(df["price"]) if "price" in df.columns else pd.Series(float("nan"), index=df.index)
    df["price_num"] = price                                              # giá dạng số để dùng sau
    df["qa_price_invalid"] = price.isna() | (price <= 0)                 # giá rỗng hoặc <= 0
    df["qa_price_outlier"] = price > qa["price_max_clip"]                # giá quá cao

    nights = pd.to_numeric(df["minimum_nights"], errors="coerce") if "minimum_nights" in df.columns \
        else pd.Series(float("nan"), index=df.index)
    df["qa_min_nights_flag"] = nights >= qa["minimum_nights_flag_value"]  # vd >= 999 đêm

    lat = pd.to_numeric(df["latitude"], errors="coerce")
    lon = pd.to_numeric(df["longitude"], errors="coerce")
    df["qa_bad_latitude"] = lat.isna() | (lat.abs() > 90)
    df["qa_bad_longitude"] = lon.isna() | (lon.abs() > 180)
    return df


def qa_calendar(df, qa):
    flag_empty(df, ["listing_id", "date", "available"])

    date = pd.to_datetime(df["date"], errors="coerce")
    df["qa_bad_date"] = date.isna()
    df["date"] = date.dt.strftime("%Y-%m-%d")

    df["qa_bad_available"] = ~df["available"].str.lower().isin(["t", "f"])   # chỉ được là t / f

    # Listing nào có số ngày khác số ngày phổ biến (thường 365) -> mọi dòng của listing đó = True
    days = df.groupby("listing_id")["date"].transform("nunique")
    df["qa_listing_days_odd"] = days != days.mode().iloc[0]

    for col in ("price", "adjusted_price"):          # chỉ snapshot nào có cột giá
        if col in df.columns:
            value = to_number(df[col])
            df[f"qa_{col}_out_of_range"] = (value <= 0) | (value > qa["price_max_clip"])
    return df


def qa_reviews(df, qa):
    flag_empty(df, ["id", "listing_id", "date", "comments"])

    date = pd.to_datetime(df["date"], errors="coerce")
    df["qa_bad_date"] = date.isna()
    df["date"] = date.dt.strftime("%Y-%m-%d")

    df["qa_comment_has_html"] = df["comments"].str.contains(r"<[^>]+>", regex=True)   # có <br/>...
    clean = df["comments"].str.replace(r"<[^>]+>", " ", regex=True)                  # bỏ thẻ HTML
    clean = clean.str.replace(r"\s+", " ", regex=True).str.strip()                   # gộp khoảng trắng
    df["comments_clean"] = clean                                                     # comment đã làm sạch

    df["qa_comment_empty"] = clean == ""
    df["qa_comment_short"] = clean.str.len().between(1, 4)                           # < 5 ký tự (tự chỉnh)
    return df


QA_FUNCS = {"listings": qa_listings, "calendar": qa_calendar, "reviews": qa_reviews}


# Hàm chính

def run_qa(config, filtered):
    qa = {"price_max_clip": 10000, "minimum_nights_flag_value": 999}
    qa.update(config.get("qa", {}))
    dedupe_keys = qa.get("dedupe_keys", {})

    summary = []       # bảng tổng hợp: mỗi quy tắc 1 dòng
    qa_paths = {}      # {snapshot: {bảng: đường dẫn file đã QA}}

    for item in filtered:
        snapshot, table = item["snapshot"], item["table"]
        print(f"QA {snapshot} {table}...", flush=True)

        # 1. Đọc file đã lọc
        path = Path(config["paths"]["raw"]) / snapshot / f"{table}_filtered.csv.gz"
        df = pd.read_csv(path, dtype="string", keep_default_na=False, encoding="utf-8-sig", compression="gzip")
        df = df.apply(lambda col: col.str.strip())

        # 2. Trùng khóa: đánh dấu các dòng lặp lại (dòng đầu tiên không bị đánh dấu), KHÔNG xóa
        keys = [k for k in dedupe_keys.get(table, ["snapshot_date", "id"]) if k in df.columns]
        df["qa_duplicate_key"] = df.duplicated(subset=keys, keep="first")

        # 3. Thêm các cột qa_ riêng của từng bảng
        df = QA_FUNCS[table](df, qa)

        # 4. Cột tổng: dòng có ít nhất 1 vấn đề
        qa_cols = [c for c in df.columns if c.startswith("qa_")]
        df[qa_cols] = df[qa_cols].fillna(False).astype(bool)   # ô so sánh với số trống -> False
        df["qa_any_issue"] = df[qa_cols].any(axis=1)

        # 5. Tổng hợp: mỗi cột qa_ -> bao nhiêu dòng True
        for col in qa_cols + ["qa_any_issue"]:
            n_true = int(df[col].sum())
            summary.append({
                "snapshot": snapshot, "table": table, "rule": col,
                "true_rows": n_true, "total_rows": len(df),
                "percent": round(100 * n_true / len(df), 2) if len(df) else 0,
                "has_issue": n_true > 0,      # True = quy tắc này có dòng vi phạm
            })

        # 6. Lưu dữ liệu + các cột qa_
        out = Path(config["paths"]["processed"]) / snapshot / f"{table}_qa.csv.gz"
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out, index=False, encoding="utf-8-sig", compression="gzip")
        qa_paths.setdefault(snapshot, {})[table] = out.resolve()

    report_path = Path(config["paths"]["reports"]) / "qa_report.csv"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(summary).to_csv(report_path, index=False, encoding="utf-8-sig")
    print(f"Đã ghi báo cáo: {report_path}", flush=True)
    return qa_paths