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
from src.download import load_assignment
import pandas as pd
from src.kpi import LISTING_BAD, _bad

# Giá trị mặc định (dùng khi toronto.yaml thiếu mục nào đó)
DEFAULTS = {
    "price_min": 10,
    "price_max_clip": 5000,
    "outlier_action": "flag",            # flag | clip | null
    "minimum_nights_flag_value": 365,
    "min_nights_cap": None,
    "duplicate_action": "flag",          # drop | flag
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
    """Chuyển cột số thông thường; giá trị sai hoặc vô cực thành NaN."""
    text = series.astype("string").str.strip()
    values = pd.to_numeric( text, errors="coerce",).astype("float64")
    return values.replace([float("inf"), -float("inf")], float("nan"))


def to_price(series):
    """
    Chuyển giá dạng '$1,234.00' hoặc '1234.00' thành số.

    Giá không đúng định dạng cho phép sẽ trở thành NaN.
    """
    text = series.astype("string").str.strip()
    valid = text.str.fullmatch(r"\$?[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", na=False, )
    cleaned = (text.where(valid).str.replace("$", "", regex=False).str.replace(",", "", regex=False))
    return to_number(cleaned)

def to_date(series):
    """Chuỗi 'YYYY-MM-DD' -> ngày. Sai định dạng -> NaT."""
    text = series.astype("string").str.strip()
    return pd.to_datetime( text, format="%Y-%m-%d", errors="coerce",)

def check_calendar_nights(df):
    """Kiểm tra số đêm tối thiểu, tối đa và quan hệ giữa hai cột."""
    for col in ("minimum_nights", "maximum_nights"):
        if col not in df.columns:
            raise ValueError(f"Calendar thiếu cột {col}.")
        text = (df[col].astype("string").fillna("").str.strip())
        number = to_number(text)
        label = "min" if col == "minimum_nights" else "max"

        missing = text.eq("")
        parse_error = text.ne("") & number.isna()

        # Số đêm cần là số nguyên dương.
        invalid = (number.notna() & ((number < 1) | (number % 1 != 0)))

        df[f"{col}_num"] = number
        df[f"qa_calendar_{label}_missing"] = missing
        df[f"qa_calendar_{label}_parse_error"] = parse_error
        df[f"qa_calendar_{label}_invalid"] = invalid

    min_ok = ~( df["qa_calendar_min_missing"]| df["qa_calendar_min_parse_error"]| df["qa_calendar_min_invalid"] )
    max_ok = ~(df["qa_calendar_max_missing"]| df["qa_calendar_max_parse_error"] | df["qa_calendar_max_invalid"])
    df["qa_calendar_min_gt_max"] = ( min_ok & max_ok & ( df["minimum_nights_num"]> df["maximum_nights_num"]))
    return df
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
    """Gắn cờ ô thiếu, rỗng hoặc chỉ gồm khoảng trắng."""
    for col in columns:
        if col not in df.columns:
            df[f"qa_empty_{col}"] = True
        else:
            text = ( df[col].astype("string").fillna("").str.strip())
            df[f"qa_empty_{col}"] = text.eq("")


def flag_ranges(df, ranges):
    """qa_range_<cột> = True nếu có giá trị nhưng ngoài khoảng [min, max] trong config."""
    for col, (low, high) in ranges.items():
        if col not in df.columns:
            continue
        value = to_number(df[col])
        has_value = (df[col].astype("string").fillna("").str.strip().ne(""))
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

    # QA giá theo cấu hình:
    # - false: kiểm tra giá ở tất cả các snapshot để mô tả dữ liệu nguồn.
    # - true: chỉ kiểm tra giá ở snapshot được chọn cho KPI giá.
    # KPI giá của nhóm chỉ dùng snapshot cuối theo hướng dẫn phân công.
    with_price = use_price(qa, snapshot, config)
    required = [c for c in qa["required_columns"]["listings"] if with_price or c != "price"]
    flag_empty(df, required)
    # --- Kiểm tra số review trong 30 ngày gần nhất ---
    if "number_of_reviews_l30d" not in df.columns:
        raise ValueError( f"{snapshot}: listings thiếu cột number_of_reviews_l30d.")

    text = df["number_of_reviews_l30d"].astype("string").fillna("").str.strip()
    reviews_30d = to_number(text)

    # Thiếu giá trị.
    df["qa_reviews_l30d_missing"] = text.eq("")

    # Có dữ liệu nhưng không chuyển được sang số.
    df["qa_reviews_l30d_parse_error"] = text.ne("") & reviews_30d.isna()

    # Số review phải là số nguyên không âm.
    df["qa_reviews_l30d_bad_domain"] = ( reviews_30d.notna() & ((reviews_30d < 0) | (reviews_30d % 1 != 0)))

    # Cờ tổng hợp: thiếu, sai kiểu hoặc sai miền giá trị.
    df["qa_reviews_l30d_invalid"] = (
        df["qa_reviews_l30d_missing"]
        | df["qa_reviews_l30d_parse_error"]
        | df["qa_reviews_l30d_bad_domain"])

    # Giữ cột gốc; giá trị không hợp lệ trong cột sạch sẽ là NaN.
    df["number_of_reviews_l30d_clean"] = reviews_30d.mask(df["qa_reviews_l30d_invalid"])


    # --- Giá ---
    if with_price:
        if "price" not in df.columns:
            raise ValueError(f"{snapshot}: listings thiếu cột price.")

        price_text = ( df["price"].astype("string") .fillna("") .str.strip())

        price = to_price(price_text)
        # Giữ nguyên price, tạo thêm cột số.
        df["price_num"] = price
        # Tách rõ từng trường hợp.
        df["qa_price_missing"] = price_text.eq("")
        df["qa_price_parse_error"] = ( price_text.ne("")  & price.isna())

        df["qa_price_non_positive"] = ( price.notna() & price.le(0) )

        df["qa_price_too_low"] = ( price.notna() & price.gt(0) & price.lt(qa["price_min"]))

        df["qa_price_too_high"] = (price.notna() & price.gt(qa["price_max_clip"]) )

        # Giữ cờ tổng này để tương thích với code/báo cáo cũ.
        df["qa_price_invalid"] = ( df["qa_price_missing"] | df["qa_price_parse_error"] | df["qa_price_non_positive"])

        clean = price.mask(df["qa_price_non_positive"])
        action = qa["outlier_action"]

        if action == "clip":
            clean = clean.clip(lower=qa["price_min"], upper=qa["price_max_clip"],)

        elif action is None or action == "null":
            clean = clean.mask(df["qa_price_too_low"]| df["qa_price_too_high"] )

        elif action != "flag":
            raise ValueError(f"outlier_action không hợp lệ: {action}")

        df["price_clean"] = clean

    # --- Số đêm tối thiểu ---
    if "minimum_nights" not in df.columns:
        raise ValueError("Listings thiếu cột minimum_nights.")

    text = df["minimum_nights"].astype("string").fillna("").str.strip()
    nights = to_number(text)

    df["qa_min_nights_missing"] = text.eq("")
    df["qa_min_nights_parse_error"] = text.ne("") & nights.isna()
    df["qa_min_nights_bad_domain"] = nights.notna() & ((nights < 1) | (nights % 1 != 0))

    df["qa_min_nights_invalid"] = df["qa_min_nights_missing"] | df["qa_min_nights_parse_error"] | df["qa_min_nights_bad_domain"]
    df["qa_min_nights_too_high"] = nights.notna() & ~df["qa_min_nights_invalid"] & nights.gt(qa["minimum_nights_flag_value"])

    df["minimum_nights_clean"] = nights.mask(df["qa_min_nights_invalid"])

    if qa["min_nights_cap"] is not None:
        df["minimum_nights_clean"] = df["minimum_nights_clean"].clip(upper=qa["min_nights_cap"])

    # --- Tọa độ + nằm đúng vùng phân tích ---
    lat = pd.to_numeric(df["latitude"], errors="coerce").astype("float64")
    lon = pd.to_numeric(df["longitude"], errors="coerce").astype("float64")
    df["qa_bad_latitude"] = lat.isna() | (lat.abs() > 90)
    df["qa_bad_longitude"] = lon.isna() | (lon.abs() > 180)
    if qa["check_area_box"] and areas is not None:
        box = (df["analysis_area"] .astype("string").fillna("").str.strip().str.upper())

        lon_min = box.map(areas["lon_min"])
        lon_max = box.map(areas["lon_max"])
        lat_min = box.map(areas["lat_min"])
        lat_max = box.map(areas["lat_max"])

        df["qa_area_unknown"] = ( box.ne("") & ~box.isin(areas.index))

        enough_data = (
            lat.notna()
            & lon.notna()
            & lat.between(-90, 90)
            & lon.between(-180, 180)
            & lon_min.notna()
            & lon_max.notna()
            & lat_min.notna()
            & lat_max.notna())

        inside = (lon.ge(lon_min) & lon.le(lon_max)  & lat.ge(lat_min) & lat.le(lat_max))

        df["qa_area_check_unavailable"] = ~enough_data
        df["qa_outside_area"] = (enough_data & ~inside.fillna(False))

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

    available = ( df["available"].astype("string").fillna("").str.strip().str.lower())

    df["qa_bad_available"] = ~available.isin(["t", "f"])
    # Mỗi listing phải có đủ số ngày (365) -> listing thiếu/thừa ngày: mọi dòng của nó = True
    days = date.groupby(df["listing_id"]).transform("nunique")
    expected = qa["calendar_expected_days"] or days.mode().iloc[0]
    df["qa_listing_days_odd"] = days != expected

    for col in ("price", "adjusted_price"):
        if col in df.columns and use_price(qa, snapshot, config):
            text = (df[col].astype("string").fillna("").str.strip())
            value = to_price(text)

            df[f"{col}_num"] = value
            df[f"qa_{col}_missing"] = text.eq("")
            df[f"qa_{col}_parse_error"] = (text.ne("")& value.isna())

            df[f"qa_{col}_out_of_range"] = (value.notna()& (value.le(0) | value.gt(qa["price_max_clip"])))
    df = check_calendar_nights(df)
    return df


def qa_reviews(df, qa, snapshot, config, areas):
    """Kiểm tra reviews, giữ comments gốc và tạo comments_clean."""
    original = df["comments"].astype("string").fillna("")

    # Đánh dấu đặc điểm của comment gốc trước khi làm sạch.
    df["fix_comment_newline"] = original.str.contains( r"[\r\n]", regex=True,na=False,)

    df["fix_comment_html"] = original.str.contains(r"</?[a-zA-Z][^>]*>|&(?:#\d+|[a-zA-Z]+);", regex=True, na=False,)

    # Giữ comments; tạo cột mới cho LLM/baseline sử dụng.
    df["comments_clean"] = clean_text(original)
    comment = df["comments_clean"]
    length = comment.str.len().astype("float64")

    df["comment_chars"] = length
    flag_empty(df, qa["required_columns"]["reviews"])

    date = to_date(df["date"])

    df["qa_bad_date"] = date.isna()
    df["qa_review_after_snapshot"] = date > pd.Timestamp(snapshot)
    df["qa_review_too_old"] = date < pd.Timestamp(qa["review_min_date"])

    df["qa_comment_empty"] = comment.eq("")
    df["qa_comment_short"] = ( length.gt(0) & length.lt(qa["min_comment_chars"]))
    df["qa_comment_no_letters"] = ( comment.ne("") & ~comment.str.contains(r"[^\W\d_]", regex=True,na=False,))

    automated = pd.Series(False, index=df.index)

    for pattern in qa["auto_comment_patterns"]:
        automated |= comment.str.contains(pattern, regex=False,case=False, na=False,)
    df["qa_comment_automated"] = automated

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
            check(f"room_type = {room}", n, int((df["room_type"].astype("string").str.strip() == room).sum()))
        zero = exp.get("zero_review_listings", {})
        if snapshot in zero and "number_of_reviews" in df.columns:
            reviews = pd.to_numeric(df["number_of_reviews"], errors="coerce")
            check("số listing có number_of_reviews = 0", zero[snapshot], int((reviews == 0).sum()))
        if "missing_price_at_price_snapshot" in exp and snapshot == price_snapshot(config):
            check("số listing thiếu price (mốc dùng giá)", exp["missing_price_at_price_snapshot"],
                int(df["price"].astype("string").fillna("").str.strip().eq("").sum()) if "price" in df.columns else -1)
        if "listings_per_area" in exp:
            low, high = exp["listings_per_area"]
            expected_areas = {str(area).strip().upper() for area in config["assignment"]["area_ids"]}
            area = (df["analysis_area"].astype("string").fillna("").str.strip().str.upper())
            observed_areas = set(area) - {""}
            missing_areas = expected_areas - observed_areas
            unexpected_areas = observed_areas - expected_areas
            per_area = area.value_counts().reindex(sorted(expected_areas), fill_value=0,)

            bad_counts = per_area[ (per_area < low) | (per_area > high)]
            check("số mã vùng bị thiếu", 0, len(missing_areas))
            check("số mã vùng không được phân công", 0, len(unexpected_areas))
            check("số vùng có số listing ngoài khoảng", 0, len(bad_counts))
    return rows
def check_links(df, table, listing_ids, assigned):
    """Gắn cờ listing không khớp và review sai phân công."""
    listing_id = df["listing_id"].astype("string").fillna("").str.strip()
    df["qa_listing_not_in_snapshot"] = listing_id.ne("") & ~listing_id.isin(listing_ids)

    if table == "reviews":
        required = {"id", "llm_sample", "manual_sample"}

        if not required <= set(df.columns):
            raise ValueError(f"Reviews thiếu cột: {sorted(required - set(df.columns))}")

        review_id = df["id"].astype("string").fillna("").str.strip()
        review_map = assigned["review_assignment"].set_index("review_id")["listing_id"]
        expected_listing = review_id.map(review_map)

        df["qa_review_not_assigned"] = review_id.ne("") & ~review_id.isin(assigned["review_ids"])
        df["qa_review_listing_mismatch"] = expected_listing.notna() & listing_id.ne(expected_listing)

        for column, key in (("llm_sample", "llm_ids"), ("manual_sample", "manual_ids")):
            marker = df[column].astype("string").fillna("").str.strip().str.lower()

            df[f"qa_{column}_invalid"] = ~marker.isin(["", "x"])
            df[f"qa_{column}_mismatch"] = review_id.ne("") & marker.isin(["", "x"]) & marker.eq("x").ne(review_id.isin(assigned[key]))

    return df


def sample_checks(df, snapshot, assigned):
    """Đối chiếu cả ID vắng mặt và ID được đánh dấu sai."""
    rows = []
    ids = df["id"].astype("string").fillna("").str.strip()
    present_ids = set(ids) - {""}

    for column, key in (("llm_sample", "llm_ids"), ("manual_sample", "manual_ids")):
        marker = df[column].astype("string").fillna("").str.strip().str.lower()
        marked_ids = set(ids[marker.eq("x")]) - {""}
        expected_ids = assigned[key]

        missing = len(expected_ids - present_ids)
        mismatch = len(expected_ids ^ marked_ids)

        for name, count in (("missing_ids", missing), ("marker_mismatch_ids", mismatch)):
            rows.append({"snapshot": snapshot, "table": "reviews", "check": f"{column}_{name}", "expected": "0", "actual": str(count), "passed": count == 0})

    return rows
def bao_cao_tac_dong_kpi(df, snapshot, config):
    """
    Tính tác động trước/sau QA cho KPI theo neighbourhood.

    - avg_review_score: tính ở các snapshot.
    - median_price: chỉ tính ở snapshot giá.
    - Trước: dùng giá trị gốc đã chuyển sang số, chưa áp dụng cờ QA.
    - Sau: dùng bộ lọc và cột hợp lệ theo KPI hiện tại.

    df là bảng listings đã được gắn cờ QA nhưng vẫn giữ các cột gốc.
    """
    area_col = config.get("kpi", {}).get("area_col", "neighbourhood_cleansed")

    required = {
        area_col,
        "review_scores_rating",
        "qa_range_review_scores_rating",
    }

    if snapshot == price_snapshot(config):
        required.update({"price_num", "price_clean", "qa_price_invalid"})

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"{snapshot}: không thể tính tác động KPI vì thiếu cột {sorted(missing)}"
        )

    # Dùng cùng bộ lọc listing với src/kpi.py.
    listing_hop_le = ~_bad(df, LISTING_BAD)

    # Không tính nhóm không có tên khu vực.
    area = df[area_col].astype("string").str.strip().replace("", pd.NA)

    rows = []

    def them_kpi(metric, before, after, phep_tinh, unit):
        """Tổng hợp một KPI trước/sau theo từng khu vực."""
        bang = pd.DataFrame({
            "area": area,
            "before": before,
            "after": after,
        })

        ket_qua = bang.groupby("area").agg(
            before_n=("before", "count"),
            after_n=("after", "count"),
            before_value=("before", phep_tinh),
            after_value=("after", phep_tinh),
        )

        for khu, dong in ket_qua.iterrows():
            before_value = dong["before_value"]
            after_value = dong["after_value"]

            delta = None

            if pd.notna(before_value) and pd.notna(after_value):
                delta = after_value - before_value

            rows.append({
                "snapshot": snapshot,
                "table": "listings",
                "record_type": "kpi_impact",
                "rule": "tac_dong_qa",
                "metric": metric,
                "area": khu,
                "unit": unit,
                "before_n": int(dong["before_n"]),
                "after_n": int(dong["after_n"]),
                "before_value": before_value,
                "after_value": after_value,
                "delta": delta,
            })

    # 1. Điểm đánh giá trung bình theo khu vực.
    diem_truoc = pd.to_numeric(df["review_scores_rating"], errors="coerce")
    diem_truoc = diem_truoc.replace([float("inf"), -float("inf")], float("nan"))

    diem_hop_le = listing_hop_le & ~df["qa_range_review_scores_rating"]
    diem_sau = diem_truoc.where(diem_hop_le)

    them_kpi(
        "avg_review_score",
        diem_truoc,
        diem_sau,
        "mean",
        "điểm",
    )

    # 2. Giá trung vị chỉ tính tại snapshot giá.
    if snapshot == price_snapshot(config):
        gia_truoc = pd.to_numeric(df["price_num"], errors="coerce")
        gia_sach = pd.to_numeric(df["price_clean"], errors="coerce")

        gia_hop_le = listing_hop_le & ~df["qa_price_invalid"]
        gia_sau = gia_sach.where(gia_hop_le)

        them_kpi(
            "median_price",
            gia_truoc,
            gia_sau,
            "median",
            f'{config["currency"]}/đêm',
        )

    return rows
QA_FUNCS = {"listings": qa_listings, "calendar": qa_calendar, "reviews": qa_reviews}

# ------------------------------------------------------------------
# Hàm chính: pipeline gọi hàm này
# ------------------------------------------------------------------
def run_qa(config, filtered):
    qa = {**DEFAULTS, **config.get("qa", {})}
    assigned = load_assignment(config)
    areas = load_areas(config) if qa["check_area_box"] else None

    if qa["check_area_box"] and areas is None:
        raise FileNotFoundError("Đã bật kiểm tra vùng nhưng không đọc được analysis_areas.csv.")

    if areas is not None:
        if not areas.index.is_unique:
            raise ValueError("analysis_areas.csv có mã vùng bị trùng.")

        bounds = ["lon_min", "lon_max", "lat_min", "lat_max"]

        if areas[bounds].isna().any().any():
            raise ValueError("analysis_areas.csv có tọa độ vùng không hợp lệ.")

        if ( areas["lon_min"].ge(areas["lon_max"]) | areas["lat_min"].ge(areas["lat_max"])).any():
            raise ValueError("Giới hạn tối thiểu của vùng phải nhỏ hơn tối đa.")

        valid_lon = ( areas["lon_min"].between(-180, 180)& areas["lon_max"].between(-180, 180))

        valid_lat = ( areas["lat_min"].between(-90, 90) & areas["lat_max"].between(-90, 90))

        if not (valid_lon & valid_lat).all():
            raise ValueError("Tọa độ giới hạn vùng nằm ngoài miền hợp lệ.")

    summary = []       # bảng tổng hợp -> reports/qa_report.csv
    checks = []        # tự kiểm tra theo đề -> reports/qa_checks.csv
    skipped = []
    id_sets = {}       # {bảng: {snapshot: tập ID}} để so ID giữa các mốc
    qa_paths = {}      # {snapshot: {bảng: đường dẫn file đã QA}} -> trả cho các bước sau

    def add_summary(snapshot, table, rule, n_true, total):
        summary.append({
            "snapshot": snapshot,
            "table": table,
            "record_type": "fix" if rule.startswith("fix_") else "flag",
            "rule": rule,
            "true_rows": int(n_true),
            "total_rows": int(total),
            "percent": round(100 * n_true / total, 2) if total else 0,
            "has_issue": None if rule.startswith("fix_") else bool(n_true > 0)})

    if not isinstance(filtered, dict) or not filtered:
        raise ValueError("filtered phải là dict đường dẫn theo snapshot.")

    records = []
    required_tables = {"listings", "calendar", "reviews"}

    for snapshot, tables in filtered.items():
        if not isinstance(tables, dict):
            raise ValueError(f"{snapshot}: danh sách bảng phải là dict.")

        missing_tables = required_tables - set(tables)
        extra_tables = set(tables) - required_tables

        if missing_tables or extra_tables:
            raise ValueError(
                f"{snapshot}: thiếu bảng {sorted(missing_tables)}, "
                f"bảng không hợp lệ {sorted(extra_tables)}")

        for table in ("listings", "calendar", "reviews"):
            path = Path(tables[table])

            if not path.is_file():
                raise FileNotFoundError(f"Không thấy file đã lọc: {path}")

            records.append((str(snapshot), table, path))

    for snapshot, table, path in records:
        print(f"QA {snapshot} {table}...", flush=True)
        if not path.is_file():
            raise FileNotFoundError(f"Không thấy file đã lọc: {path}")
        df = pd.read_csv(path, dtype="string", keep_default_na=False, encoding="utf-8-sig", compression="gzip")
        total_in = len(df)

        # 2. Kiểm tra cột khóa
        keys = qa["dedupe_keys"][table]

        missing_columns = set(keys) - set(df.columns)

        if missing_columns:
            raise ValueError(f"{snapshot} {table}: thiếu cột khóa "
                f"{sorted(missing_columns)}")

        if qa["duplicate_action"] != "flag":
            raise ValueError("Phiên bản này chỉ hỗ trợ duplicate_action: flag.")

        for key in keys:
            df[key] = df[key].str.strip()

        df["qa_key_missing"] = ( df[keys].isna().any(axis=1)| df[keys].eq("").any(axis=1))

        df["qa_duplicate_key"] = False

        valid_keys = ~df["qa_key_missing"]

        df.loc[valid_keys, "qa_duplicate_key"] = ( df.loc[valid_keys].duplicated(subset=keys, keep=False))

        df["qa_snapshot_mismatch"] = ( df["snapshot_date"].ne(snapshot) )

        # 3. Sửa lỗi + thêm cột qa_/fix_ riêng của từng bảng
        df = QA_FUNCS[table](df, qa, snapshot, config, areas)

        if table in ("calendar", "reviews"):
            df = check_links(df, table, id_sets["listings"][snapshot], assigned)

            if table == "reviews":
                checks.extend(sample_checks(df, snapshot, assigned))

        if table == "listings":
            if not use_price(qa, snapshot, config):
                skipped.append({"snapshot": snapshot, "table": table, "rule": "price", "reason": "không phải snapshot giá"})

            for col in qa["numeric_ranges"]:
                if col not in df.columns:
                    skipped.append({"snapshot": snapshot, "table": table, "rule": f"qa_range_{col}", "reason": "thiếu cột"})
        if table == "calendar":
            for col in ("price", "adjusted_price"):
                if not use_price(qa, snapshot, config):
                    skipped.append({
                        "snapshot": snapshot,
                        "table": table,
                        "rule": f"qa_{col}",
                        "reason": "không phải snapshot giá"})

                elif col not in df.columns:
                    skipped.append({
                        "snapshot": snapshot,
                        "table": table,
                        "rule": f"qa_{col}",
                        "reason": "thiếu cột trong dữ liệu nguồn"})

        # 4. Ép các cột cờ về True/False thật, rồi tính cột tổng
        qa_cols = [c for c in df.columns if c.startswith("qa_")]
        fix_cols = [c for c in df.columns if c.startswith("fix_")]
        df[qa_cols + fix_cols] = df[qa_cols + fix_cols].fillna(False).astype(bool)
        df["qa_any_issue"] = df[qa_cols].any(axis=1)

        # 5. Tổng hợp: mỗi cột cờ -> bao nhiêu dòng True
        for col in qa_cols + fix_cols + ["qa_any_issue"]:
            add_summary(snapshot, table, col, df[col].sum(), len(df))
        summary.append({
            "snapshot": snapshot,
            "table": table,
            "record_type": "row_count",
            "rule": "so_dong_qua_qa",
            "metric": "so_dong",
            "unit": "dòng",
            "before_value": total_in,
            "after_value": len(df),
            "delta": len(df) - total_in})

        # Với listings, tính thêm tác động lên KPI theo khu vực.
        if table == "listings":
            summary.extend(bao_cao_tac_dong_kpi(df, snapshot, config))
        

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
    pd.DataFrame(skipped, columns=["snapshot", "table", "rule", "reason"]).to_csv(report_dir / "qa_skipped.csv", index=False, encoding="utf-8-sig")
    return qa_paths