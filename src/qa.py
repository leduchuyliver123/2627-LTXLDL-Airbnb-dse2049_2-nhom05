"""
QA = kiểm tra chất lượng + sửa lỗi cơ bản của dữ liệu đã lọc.

Với mỗi (snapshot, bảng) hàm run_qa làm 4 việc:
    1. Đọc  data/raw/<snapshot>/<bảng>_filtered.csv.gz
    2. SỬA lỗi cơ bản: xuống dòng/tab trong ô, ký tự điều khiển, thẻ HTML, &amp;..., khoảng trắng thừa, trùng khóa
    3. Thêm các cột True/False:
         qa_...   True = dòng VI PHẠM quy tắc (có vấn đề, cần cân nhắc khi phân tích)
         fix_...  True = dòng này đã được tự sửa (chỉ để thông tin, không tính là lỗi)
         qa_any_issue = dòng có ít nhất 1 cột qa_ là True
    4. Lưu data/processed/<snapshot>/<bảng>_qa.csv.gz và bảng tổng hợp reports/qa_report.csv
       (mỗi quy tắc 1 dòng: snapshot này có bao nhiêu dòng True)

Ngưỡng/quy tắc lấy từ phần `qa:` trong configs/toronto.yaml.
"""
import html
from pathlib import Path

import pandas as pd

# Giá trị mặc định (dùng khi toronto.yaml thiếu mục nào đó)
DEFAULTS = {
    "price_min": 10,
    "price_max_clip": 5000,
    "outlier_action": "flag",            # flag | clip | null
    "minimum_nights_flag_value": 365,
    "min_nights_cap": 365,
    "duplicate_action": "drop",          # drop | flag
    "dedupe_keys": {
        "listings": ["snapshot_date", "id"],
        "calendar": ["snapshot_date", "listing_id", "date"],
        "reviews": ["snapshot_date", "id"],
    },
    "required_columns": {
        "listings": ["id", "price", "neighbourhood_cleansed", "analysis_area", "latitude", "longitude"],
        "calendar": ["listing_id", "date", "available"],
        "reviews": ["id", "listing_id", "date", "comments"],
    },
    "numeric_ranges": {},
    "check_area_box": True,
    "calendar_expected_days": 365,
    "review_min_date": "2008-01-01",
    "min_comment_chars": 5,
    "price_only_price_snapshot": True,   # đề: chỉ dùng giá ở mốc cuối (kpi.price_snapshot)
    "expected": {},                      # số liệu tự kiểm tra theo đề (xem toronto.yaml)
    "auto_comment_patterns": [
        "host canceled this reservation", "host cancelled this reservation",
        "reservation was canceled", "automated posting",
    ],
}

# Ký tự điều khiển + ký tự vô hình (zero-width, BOM). KHÔNG gồm \n \r \t vì xử lý riêng.
CONTROL_CHARS = r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200d\u2060\ufeff]"


# ------------------------------------------------------------------
# Hàm phụ
# ------------------------------------------------------------------
def to_number(series):
    """'$1,234.00' -> 1234.0. Ô rỗng hoặc sai -> NaN. Luôn trả float64."""
    digits = series.str.replace(r"[^0-9.\-]", "", regex=True)
    return pd.to_numeric(digits, errors="coerce").astype("float64")


def to_date(series):
    """Chuỗi 'YYYY-MM-DD' -> ngày. Sai định dạng -> NaT."""
    return pd.to_datetime(series, format="%Y-%m-%d", errors="coerce")


def clean_text(series):
    """Sửa lỗi văn bản: ký tự lạ, thẻ HTML, &amp;, xuống dòng, khoảng trắng thừa."""
    s = series.str.replace(CONTROL_CHARS, "", regex=True)
    s = s.str.replace(r"<\s*br\s*/?\s*>", " ", regex=True, case=False)     # <br/> -> cách
    s = s.str.replace(r"</?[a-zA-Z][^>]*>", " ", regex=True)                # bỏ thẻ HTML còn lại
    has_entity = s.str.contains(r"&(?:#\d+|#x[0-9a-fA-F]+|[a-zA-Z]+);", regex=True)
    if has_entity.any():                                                    # &amp; -> &, &#39; -> '
        s = s.copy()
        s.loc[has_entity] = s.loc[has_entity].map(html.unescape)
    s = s.str.replace(r"[\r\n\t\u00a0\u2028\u2029]+", " ", regex=True)      # xuống dòng/tab -> cách
    s = s.str.replace(r"\s{2,}", " ", regex=True).str.strip()               # gộp khoảng trắng
    return s


def price_snapshot(config):
    """Mốc duy nhất được dùng giá (đề: giá ở các mốc trước không đồng đều giữa các thành phố)."""
    return str(config.get("kpi", {}).get("price_snapshot") or max(config["snapshots"]))


def use_price(qa, snapshot, config):
    return (not qa["price_only_price_snapshot"]) or snapshot == price_snapshot(config)


def flag_empty(df, columns):
    """qa_empty_<cột> = True nếu ô rỗng (hoặc thiếu hẳn cột đó)."""
    for col in columns:
        df[f"qa_empty_{col}"] = (df[col] == "") if col in df.columns else True


def flag_ranges(df, ranges):
    """qa_range_<cột> = True nếu có giá trị nhưng ngoài khoảng [min, max] trong config."""
    for col, (low, high) in ranges.items():
        if col not in df.columns:
            continue
        value = to_number(df[col])
        has_value = df[col] != ""
        df[f"qa_range_{col}"] = has_value & (value.isna() | (value < low) | (value > high))


def load_areas(config):
    """Đọc 8 vùng chữ nhật (analysis_areas.csv) để kiểm tra listing có nằm đúng vùng không."""
    path = config.get("inputs", {}).get("analysis_areas")
    if not path or not Path(path).is_file():
        print("  (Không thấy analysis_areas.csv -> bỏ qua kiểm tra vùng)", flush=True)
        return None
    areas = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    areas["analysis_area"] = areas["analysis_area"].str.strip().str.upper()
    for col in ("lon_min", "lat_min", "lon_max", "lat_max"):
        areas[col] = pd.to_numeric(areas[col], errors="coerce")
    return areas.set_index("analysis_area")


# ------------------------------------------------------------------
# QA từng bảng
# ------------------------------------------------------------------
def qa_listings(df, qa, snapshot, config, areas):
    # --- Sửa văn bản ở MỌI cột (name, description... hay có xuống dòng và <br/>) ---
    had_newline = pd.Series(False, index=df.index)
    had_html = pd.Series(False, index=df.index)
    for col in df.columns:
        had_newline |= df[col].str.contains(r"[\r\n]", regex=True)
        had_html |= df[col].str.contains(r"</?[a-zA-Z][^>]*>", regex=True)
        df[col] = clean_text(df[col])
    df["fix_newline_in_text"] = had_newline
    df["fix_html_in_text"] = had_html

    # Giá chỉ kiểm tra ở mốc cuối; các mốc trước giá thiếu là bình thường nên không tính là lỗi
    with_price = use_price(qa, snapshot, config)
    required = [c for c in qa["required_columns"]["listings"] if with_price or c != "price"]
    flag_empty(df, required)

    # --- Giá ---
    if with_price:
        price = to_number(df["price"]) if "price" in df.columns else pd.Series(float("nan"), index=df.index)
        df["price_num"] = price                                      # giá dạng số (gốc)
        df["qa_price_invalid"] = price.isna() | (price <= 0)         # rỗng / <= 0
        df["qa_price_too_low"] = (price > 0) & (price < qa["price_min"])
        df["qa_price_too_high"] = price > qa["price_max_clip"]

        clean = price.mask(df["qa_price_invalid"])                   # giá <= 0 coi như không có giá
        if qa["outlier_action"] == "clip":
            clean = clean.clip(lower=qa["price_min"], upper=qa["price_max_clip"])
        elif qa["outlier_action"] == "null":
            clean = clean.mask(df["qa_price_too_low"] | df["qa_price_too_high"])
        df["price_clean"] = clean        # dùng cột này để phân tích giá ("flag": giữ nguyên ngoại lai)

    # --- Số đêm tối thiểu ---
    nights = pd.to_numeric(df["minimum_nights"], errors="coerce").astype("float64") \
        if "minimum_nights" in df.columns else pd.Series(float("nan"), index=df.index)
    df["qa_min_nights_invalid"] = nights.isna() | (nights < 1)
    df["qa_min_nights_too_high"] = nights > qa["minimum_nights_flag_value"]
    df["minimum_nights_clean"] = nights.mask(df["qa_min_nights_invalid"])
    if qa["min_nights_cap"] is not None:
        df["minimum_nights_clean"] = df["minimum_nights_clean"].clip(upper=qa["min_nights_cap"])

    # --- Tọa độ + nằm đúng vùng phân tích ---
    lat = pd.to_numeric(df["latitude"], errors="coerce").astype("float64")
    lon = pd.to_numeric(df["longitude"], errors="coerce").astype("float64")
    df["qa_bad_latitude"] = lat.isna() | (lat.abs() > 90)
    df["qa_bad_longitude"] = lon.isna() | (lon.abs() > 180)
    if qa["check_area_box"] and areas is not None:
        box = df["analysis_area"].str.upper()
        inside = ((lon >= box.map(areas["lon_min"])) & (lon <= box.map(areas["lon_max"])) &
                  (lat >= box.map(areas["lat_min"])) & (lat <= box.map(areas["lat_max"])))
        df["qa_outside_area"] = ~inside                          # NaN (thiếu tọa độ/vùng) cũng là True

    flag_ranges(df, qa["numeric_ranges"])
    return df


def qa_calendar(df, qa, snapshot, config, areas):
    flag_empty(df, qa["required_columns"]["calendar"])

    date = to_date(df["date"])
    df["qa_bad_date"] = date.isna()

    # Lịch phải bắt đầu từ ngày snapshot và kéo dài ~365 ngày
    start = pd.Timestamp(snapshot) - pd.Timedelta(days=1)
    end = pd.Timestamp(snapshot) + pd.Timedelta(days=qa["calendar_expected_days"] + 1)
    df["qa_date_out_of_window"] = date.notna() & ((date < start) | (date > end))

    df["qa_bad_available"] = ~df["available"].str.lower().isin(["t", "f"])

    # Mỗi listing phải có đủ số ngày (365) -> listing thiếu/thừa ngày: mọi dòng của nó = True
    days = df.groupby("listing_id")["date"].transform("nunique")
    expected = qa["calendar_expected_days"] or days.mode().iloc[0]
    df["qa_listing_days_odd"] = days != expected

    for col in ("price", "adjusted_price"):          # chỉ mốc dùng giá, và snapshot nào còn cột giá
        if col in df.columns and use_price(qa, snapshot, config):
            value = to_number(df[col])
            df[f"{col}_num"] = value
            df[f"qa_{col}_out_of_range"] = df[col].ne("") & ((value <= 0) | (value > qa["price_max_clip"]))
    return df


def qa_reviews(df, qa, snapshot, config, areas):
    # --- Sửa comment: ghi lại lỗi gốc rồi làm sạch NGAY TRONG cột comments ---
    df["fix_comment_newline"] = df["comments"].str.contains(r"[\r\n]", regex=True)
    df["fix_comment_html"] = df["comments"].str.contains(r"</?[a-zA-Z][^>]*>|&(?:#\d+|[a-zA-Z]+);", regex=True)
    df["comments"] = clean_text(df["comments"])
    length = df["comments"].str.len().astype("float64")
    df["comment_chars"] = length

    flag_empty(df, qa["required_columns"]["reviews"])

    date = to_date(df["date"])
    df["qa_bad_date"] = date.isna()
    df["qa_review_after_snapshot"] = date > pd.Timestamp(snapshot)               # review "từ tương lai"
    df["qa_review_too_old"] = date < pd.Timestamp(qa["review_min_date"])

    comment = df["comments"]
    df["qa_comment_empty"] = comment == ""
    df["qa_comment_short"] = (length > 0) & (length < qa["min_comment_chars"])
    df["qa_comment_no_letters"] = (comment != "") & ~comment.str.contains(r"[^\W\d_]", regex=True)
    pattern = "|".join(qa["auto_comment_patterns"])                               # review tự động của Airbnb
    df["qa_comment_automated"] = comment.str.contains(pattern, regex=True, case=False) if pattern else False
    return df


# ------------------------------------------------------------------
# Tự kiểm tra theo đề (mức snapshot, không phải từng dòng) -> reports/qa_checks.csv
# ------------------------------------------------------------------
def snapshot_checks(df, table, snapshot, qa, config):
    exp = qa["expected"]
    rows = []

    def check(name, expected, actual, passed=None):
        rows.append({"snapshot": snapshot, "table": table, "check": name, "expected": str(expected),
                     "actual": str(actual), "passed": bool(expected == actual if passed is None else passed)})

    key = {"listings": "listings_per_snapshot", "reviews": "reviews_per_snapshot",
           "calendar": "calendar_rows_per_snapshot"}[table]
    if key in exp:
        check(f"số dòng ({key})", exp[key], len(df))

    if table == "listings":
        for room, n in (exp.get("room_type_counts", {}).items() if "room_type" in df.columns else []):
            check(f"room_type = {room}", n, int((df["room_type"] == room).sum()))
        zero = exp.get("zero_review_listings", {})
        if snapshot in zero and "number_of_reviews" in df.columns:
            reviews = pd.to_numeric(df["number_of_reviews"], errors="coerce")
            check("số listing có number_of_reviews = 0", zero[snapshot], int((reviews == 0).sum()))
        if "missing_price_at_price_snapshot" in exp and snapshot == price_snapshot(config):
            check("số listing thiếu price (mốc dùng giá)", exp["missing_price_at_price_snapshot"],
                  int((df["price"] == "").sum()) if "price" in df.columns else -1)
        if "listings_per_area" in exp:
            low, high = exp["listings_per_area"]
            per_area = df["analysis_area"].value_counts()
            bad = per_area[(per_area < low) | (per_area > high)]
            check(f"mỗi vùng có {low}-{high} listing (số vùng sai: {len(bad)}, tổng vùng: {len(per_area)})",
                  0, len(bad))
    return rows


QA_FUNCS = {"listings": qa_listings, "calendar": qa_calendar, "reviews": qa_reviews}

# ------------------------------------------------------------------
# Hàm chính: pipeline gọi hàm này
# ------------------------------------------------------------------
def run_qa(config, filtered):
    qa = {**DEFAULTS, **config.get("qa", {})}
    areas = load_areas(config) if qa["check_area_box"] else None

    summary = []       # bảng tổng hợp -> reports/qa_report.csv
    checks = []        # tự kiểm tra theo đề -> reports/qa_checks.csv
    id_sets = {}       # {bảng: {snapshot: tập ID}} để so ID giữa các mốc
    qa_paths = {}      # {snapshot: {bảng: đường dẫn file đã QA}} -> trả cho các bước sau

    def add_summary(snapshot, table, rule, n_true, total):
        summary.append({
            "snapshot": snapshot, "table": table, "rule": rule,
            "true_rows": int(n_true), "total_rows": int(total),
            "percent": round(100 * n_true / total, 2) if total else 0,
            "has_issue": bool(n_true > 0),
        })

    for item in filtered:
        snapshot, table = item["snapshot"], item["table"]
        print(f"QA {snapshot} {table}...", flush=True)

        # 1. Đọc file đã lọc (đường dẫn dựng từ config nên chạy được trên mọi máy)
        path = Path(config["paths"]["raw"]) / snapshot / f"{table}_filtered.csv.gz"
        if not path.is_file():
            raise FileNotFoundError(f"Không thấy file đã lọc: {path}")
        df = pd.read_csv(path, dtype="string", keep_default_na=False, encoding="utf-8-sig", compression="gzip")
        df = df.apply(lambda col: col.str.strip())
        total_in = len(df)

        # 2. Trùng khóa
        keys = [k for k in qa["dedupe_keys"][table] if k in df.columns]
        duplicated = df.duplicated(subset=keys, keep="first")      # dòng lặp lại (dòng đầu không bị tính)
        if qa["duplicate_action"] == "drop":
            add_summary(snapshot, table, "duplicate_key_dropped", duplicated.sum(), total_in)
            df = df[~duplicated].copy()
        else:
            df["qa_duplicate_key"] = duplicated

        # 3. Sửa lỗi + thêm cột qa_/fix_ riêng của từng bảng
        df = QA_FUNCS[table](df, qa, snapshot, config, areas)

        # 4. Ép các cột cờ về True/False thật, rồi tính cột tổng
        qa_cols = [c for c in df.columns if c.startswith("qa_")]
        fix_cols = [c for c in df.columns if c.startswith("fix_")]
        df[qa_cols + fix_cols] = df[qa_cols + fix_cols].fillna(False).astype(bool)
        df["qa_any_issue"] = df[qa_cols].any(axis=1)

        # 5. Tổng hợp: mỗi cột cờ -> bao nhiêu dòng True
        for col in qa_cols + fix_cols + ["qa_any_issue"]:
            add_summary(snapshot, table, col, df[col].sum(), len(df))

        # 5b. Tự kiểm tra theo đề (số dòng, room_type, số listing 0 review...)
        checks += snapshot_checks(df, table, snapshot, qa, config)
        if table in ("listings", "reviews"):
            id_sets.setdefault(table, {})[snapshot] = set(df["id"])

        # 6. Lưu dữ liệu (không còn xuống dòng trong ô nên mở bằng Excel không bị vỡ dòng)
        out = Path(config["paths"]["processed"]) / snapshot / f"{table}_qa.csv.gz"
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out, index=False, encoding="utf-8-sig", compression="gzip", lineterminator="\n")
        qa_paths.setdefault(snapshot, {})[table] = out.resolve()

    # Cùng một tập ID ở mọi mốc (đề: cùng 1.000 listing và 5.000 review ở cả bốn mốc)
    for table, by_snapshot in id_sets.items():
        if len(by_snapshot) > 1:
            first = next(iter(by_snapshot.values()))
            same = all(ids == first for ids in by_snapshot.values())
            checks.append({"snapshot": "tất cả", "table": table, "check": "cùng tập ID ở mọi mốc",
                           "expected": "True", "actual": str(same), "passed": same})

    report_dir = Path(config["paths"]["reports"])
    report_dir.mkdir(parents=True, exist_ok=True)
    if checks:
        pd.DataFrame(checks).to_csv(report_dir / "qa_checks.csv", index=False, encoding="utf-8-sig")
        failed = [c for c in checks if not c["passed"]]
        print(f"Tự kiểm tra theo đề: {len(checks) - len(failed)}/{len(checks)} đạt "
              f"(chi tiết: {report_dir / 'qa_checks.csv'})", flush=True)
        for c in failed:
            print(f"  KHÔNG ĐẠT [{c['snapshot']} {c['table']}] {c['check']}: cần {c['expected']}, thực tế {c['actual']}", flush=True)

    report_path = Path(config["paths"]["reports"]) / "qa_report.csv"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(summary).to_csv(report_path, index=False, encoding="utf-8-sig")
    print(f"Đã ghi báo cáo: {report_path}", flush=True)
    return qa_paths