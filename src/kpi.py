"""Tính KPI theo khu vực (neighbourhood_cleansed), ghi ra data/processed/kpi_*.csv
3 bảng: listings_calendar (4 mốc), price (mốc giá), llm (mốc mới nhất)"""
import json
from pathlib import Path

import pandas as pd


# listing dính mấy cờ này thì bỏ.
# không dùng qa_any_issue vì nó tính cả lỗi giá, mà KPI lịch/review không cần giá
LISTING_BAD = ["qa_key_missing", "qa_duplicate_key", "qa_snapshot_mismatch", "qa_empty_id",
               "qa_empty_neighbourhood_cleansed", "qa_empty_analysis_area", "qa_area_unknown",
               "qa_outside_area", "qa_bad_latitude", "qa_bad_longitude"]

# cờ loại dòng calendar. cố ý không đưa cờ giá, date_out_of_window,
# min_gt_max vào vì mấy cái đó không ảnh hưởng cột available
CALENDAR_BAD = ["qa_key_missing", "qa_duplicate_key", "qa_snapshot_mismatch", "qa_empty_listing_id",
                "qa_empty_date", "qa_empty_available", "qa_bad_date", "qa_bad_available",
                "qa_listing_not_in_snapshot"]


def _cfg(config):
    # đọc tham số trong yaml (mục kpi), thiếu thì lấy mặc định
    k = config.get("kpi", {})
    snaps = config["snapshots"]
    return {"area": k.get("area_col", "neighbourhood_cleansed"),
            "window": int(k.get("window_days", 30)),
            "long_stay": int(k.get("long_stay_nights", 28)),
            "price_snap": str(k.get("price_snapshot") or max(snaps)),
            "llm_snap": str(k.get("llm_snapshot") or max(snaps))}


def _bad(df, cols):
    # True nếu dòng dính ít nhất 1 cờ; cột nào không có thì bỏ qua
    cols = [c for c in cols if c in df.columns]
    return df[cols].any(axis=1) if cols else pd.Series(False, index=df.index)


def _valid_listings(path, AREA):
    """Đọc listings sau QA và loại các dòng không hợp lệ cho KPI."""

    df = pd.read_csv(path, low_memory=False)
    df = df[~_bad(df, LISTING_BAD)].copy()
    df[AREA] = df[AREA].astype("string").str.strip()
    if AREA == "analysis_area":
        df[AREA] = df[AREA].str.upper()

    return df


def _round(df, cols, digits=2):
    # làm tròn 2 số cho dễ nhìn
    df[cols] = df[cols].round(digits)
    return df


def kpi_listings_calendar(config, qa_paths):
    cf = _cfg(config)
    AREA, WINDOW_DAYS, LONG_STAY = cf["area"], cf["window"], cf["long_stay"]
    rows = []
    # lặp từng mốc, mỗi mốc ra 1 bảng theo khu rồi nối lại
    for snapshot in config["snapshots"]:
        paths = qa_paths.get(snapshot, {})
        if "listings" not in paths or "calendar" not in paths:
            continue

        lst = _valid_listings(paths["listings"], AREA)
        lst["id"] = lst["id"].astype("int64")

        # Chỉ loại điểm đánh giá không hợp lệ khỏi KPI điểm;
        # không loại cả listing khỏi các KPI khác.
        rating_flag = "qa_range_review_scores_rating"

        if rating_flag not in lst.columns:
            raise ValueError(f"Thiếu cờ QA bắt buộc: {rating_flag}")

        flag_text = lst[rating_flag].astype("string").str.strip().str.lower()

        if not flag_text.isin(["true", "false"]).all():
            raise ValueError(f"Cờ {rating_flag} phải có giá trị True hoặc False.")

        rating = pd.to_numeric(lst["review_scores_rating"], errors="coerce")
        lst["review_scores_rating_clean"] = rating.mask(flag_text.eq("true"))

        # calendar: chỉ lấy 30 ngày đầu (tính từ ngày nhỏ nhất trong file,
        # vì mốc cũ lịch bắt đầu đúng ngày chụp, mốc mới thì ngày sau)
        cal = pd.read_csv(paths["calendar"], usecols=lambda c: c in ["listing_id", "date", "available"] + CALENDAR_BAD)
        cal = cal[~_bad(cal, CALENDAR_BAD)]
        cal["date"] = pd.to_datetime(cal["date"], errors="coerce")
        start = cal["date"].min()
        cal = cal[cal["date"].between(start, start + pd.Timedelta(days=WINDOW_DAYS - 1))]
        cal = cal[cal["listing_id"].isin(lst["id"])]
        # available = "t" là còn trống
        cal["is_av"] = cal["available"].astype(str).str.lower().eq("t")
        cal = cal.merge(lst[["id", AREA]], left_on="listing_id", right_on="id")
        # % ngày còn trống = trung bình của cột True/False x 100
        pct_av = cal.groupby(AREA)["is_av"].mean().mul(100).rename("pct_available_30d")

        # các chỉ số còn lại tính từ listings
        g = lst.groupby(AREA)
        out = pd.DataFrame({
            "n_listings": g.size(),
            "avg_reviews_30d": g["number_of_reviews_l30d"].mean(),
            # tỉ lệ listing có min nights >= 28, bỏ ô NaN
            "pct_min_nights_28plus": g["minimum_nights_clean"].apply(
                lambda s: s.dropna().ge(LONG_STAY).mean() * 100 if s.notna().any() else float("nan")),
            "median_minimum_nights": g["minimum_nights_clean"].median(),
            "avg_review_score": g["review_scores_rating_clean"].mean(),
        }).join(pct_av)
        out.insert(0, "snapshot_date", snapshot)
        rows.append(out.reset_index())

    # nối 4 mốc, xếp cột đúng thứ tự trong file ý tưởng
    res = pd.concat(rows, ignore_index=True)

    res = res[["snapshot_date", AREA, "n_listings", "avg_reviews_30d",
        "pct_available_30d", "pct_min_nights_28plus",
        "median_minimum_nights", "avg_review_score"]]

    # Hai tỷ lệ cùng dùng mẫu số là listing có số đêm tối thiểu hợp lệ.
    res["pct_min_nights_under_28"] = 100 - res["pct_min_nights_28plus"]

    return _round(res, ["avg_reviews_30d", "pct_available_30d", "pct_min_nights_28plus",
                        "avg_review_score", "pct_min_nights_under_28"])


def kpi_price(config, qa_paths):
    """Tính giá trung vị và IQR theo khu vực ở snapshot giá."""

    cf = _cfg(config)
    AREA, snapshot = cf["area"], cf["price_snap"]

    lst = _valid_listings(qa_paths[snapshot]["listings"], AREA)

    # Giá ngoại lệ chỉ bị gắn cờ vẫn được tính theo cấu hình hiện tại.
    valid = lst["price_clean"].notna() & ~lst["qa_price_invalid"].astype(bool)

    g = lst.assign(_ok=valid,_p=lst["price_clean"].where(valid),).groupby(AREA)

    out = pd.DataFrame({
        "n_listings": g.size(),
        "n_price_valid": g["_ok"].sum().astype(int),
        "median_price": g["_p"].median(),
        "iqr_price": g["_p"].quantile(0.75) - g["_p"].quantile(0.25),}).reset_index()

    out.insert(0, "snapshot_date", snapshot)
    out["currency"] = config["currency"]

    # Giữ các cột cũ theo đúng thứ tự, thêm iqr_price ở cuối.
    out = out[["snapshot_date", AREA, "n_listings", "n_price_valid","median_price", "currency", "iqr_price",]]
    return _round(out, ["median_price", "iqr_price"])


def _aspects(value):
    # cột aspects_negative lưu dạng chuỗi JSON, vd '["noise"]' -> list; lỗi thì trả []
    try:
        data = json.loads(value) if isinstance(value, str) else []
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def kpi_llm(config, qa_paths, llm_path):
    """Tính KPI LLM theo khu vực ở snapshot được chọn."""

    cf = _cfg(config)
    AREA, snapshot = cf["area"], cf["llm_snap"]
    llm = pd.read_csv(llm_path, low_memory=False)
    llm = llm[llm["snapshot_date"].astype(str) == snapshot].copy()

    # Lấy khu vực của review từ listing tương ứng.
    lst = _valid_listings(qa_paths[snapshot]["listings"], AREA)
    area = lst.set_index(lst["id"].astype("int64"))[AREA]

    llm["area"] = llm["listing_id"].astype("int64").map(area)
    llm = llm.dropna(subset=["area"]).copy()

    # Chuẩn hóa cờ để chuỗi "False" không bị hiểu nhầm thành True.
    flags = [c for c in llm.columns if c.startswith("llm_flag_")]

    flag_text = llm[flags].astype("string").apply( lambda col: col.str.strip().str.lower()).fillna("false")

    if not flag_text.isin(["true", "false"]).all().all():
        raise ValueError("Cờ llm_flag_* phải là True, False hoặc để trống.")

    # Kết quả hợp lệ: gọi thành công và không dính cờ cảnh báo.
    llm["ok"] = llm["llm_status"].eq("success") & ~flag_text.eq("true").any(axis=1)

    # Parse danh sách aspect tiêu cực một lần.
    negative_aspects = llm["aspects_negative"].map(_aspects)

    llm["neg"] = llm["ok"] & llm["sentiment"].eq("negative")
    llm["neg_clean"] = (llm["ok"] & negative_aspects.map(lambda a: "cleanliness" in a))

    llm["any_complaint"] = (llm["ok"] & negative_aspects.map(bool))

    llm["neg_amenities"] = (llm["ok"] & negative_aspects.map(lambda a: "amenities" in a))

    llm["neg_noise"] = (llm["ok"] & negative_aspects.map(lambda a: "noise" in a))

    g = llm.groupby("area")

    out = pd.DataFrame({
        "n_llm_sample": g.size(),
        "n_llm_success": g["ok"].sum().astype(int),
        "n_negative": g["neg"].sum().astype(int),
        "n_negative_cleanliness": g["neg_clean"].sum().astype(int),
        "n_any_complaint": g["any_complaint"].sum().astype(int),
        "n_negative_amenities": g["neg_amenities"].sum().astype(int),
        "n_negative_noise": g["neg_noise"].sum().astype(int),})

    # Không chia cho 0 khi khu vực không có kết quả LLM hợp lệ.
    ok = out["n_llm_success"].where(out["n_llm_success"] > 0)

    out["pct_negative"] = out["n_negative"] / ok * 100
    out["pct_negative_cleanliness"] = out["n_negative_cleanliness"] / ok * 100
    out["pct_any_complaint"] = out["n_any_complaint"] / ok * 100
    out["pct_negative_amenities"] = out["n_negative_amenities"] / ok * 100
    out["pct_negative_noise"] = out["n_negative_noise"] / ok * 100

    out = out.rename_axis(AREA).reset_index()
    out.insert(0, "snapshot_date", snapshot)

    # Giữ các cột cũ theo đúng thứ tự, thêm cột mới ở cuối.
    out = out[[
        "snapshot_date", AREA, "n_llm_sample", "n_llm_success",
        "n_negative", "pct_negative",
        "n_negative_cleanliness", "pct_negative_cleanliness",
        "n_any_complaint", "pct_any_complaint",
        "n_negative_amenities", "pct_negative_amenities",
        "n_negative_noise", "pct_negative_noise"]]

    return _round(out, ["pct_negative", "pct_negative_cleanliness", "pct_any_complaint",
        "pct_negative_amenities", "pct_negative_noise"])


def run_kpi(config, qa_paths, llm_path):
    """Tính KPI theo neighbourhood và theo analysis_area."""

    out_dir = Path(config["paths"]["processed"])
    out_dir.mkdir(parents=True, exist_ok=True)

    # Tạo bản sao cấu hình để nhóm theo analysis_area.
    # Không thay đổi config gốc đang được dùng cho các bước khác.
    area_col = config.get("kpi", {}).get("analysis_area_col", "analysis_area")

    area_config = {
        **config,
        "kpi": {
            **config.get("kpi", {}),
            "area_col": area_col}}

    tables = {
        # Các bảng cũ theo neighbourhood_cleansed.
        "listings_calendar": kpi_listings_calendar(config, qa_paths),
        "price": kpi_price(config, qa_paths),
        "llm": kpi_llm(config, qa_paths, llm_path),

        # Các bảng mới theo analysis_area.
        "listings_calendar_by_analysis_area": kpi_listings_calendar(area_config, qa_paths),
        "price_by_analysis_area": kpi_price(area_config, qa_paths),
        "llm_by_analysis_area": kpi_llm(area_config, qa_paths, llm_path),}

    paths = {}
    for name, df in tables.items():
        path = out_dir / f"kpi_{name}.csv"
        df.sort_values(list(df.columns[:2])).to_csv(path, index=False, encoding="utf-8-sig")

        paths[name] = path
        print(f"KPI {name}: {len(df)} dòng -> {path}")

    return paths