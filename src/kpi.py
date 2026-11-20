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
def temporal_listings(listings):
    """
    Chọn mẫu listing dùng cho KPI thời gian.

    Listing nghi vấn không hoạt động:
    availability_365 = 0 và number_of_reviews_ltm = 0.
    """

    required = {
        "availability_365",
        "number_of_reviews_ltm",
        "minimum_nights_clean",
        "number_of_reviews_l30d_clean",
    }

    missing = required - set(listings.columns)

    if missing:
        raise ValueError(
            f"Listings QA thiếu các cột {sorted(missing)}; hãy chạy lại QA."
        )

    base = listings.copy()

    availability = pd.to_numeric(base["availability_365"], errors="coerce")
    reviews = pd.to_numeric(base["number_of_reviews_ltm"], errors="coerce")

    availability = availability.replace(
        [float("inf"), -float("inf")], float("nan")
    )

    reviews = reviews.replace(
        [float("inf"), -float("inf")], float("nan")
    )

    # Chỉ xác định trạng thái khi cả hai giá trị hợp lệ.
    valid_availability = (
        availability.between(0, 366) & availability.mod(1).eq(0)
    )

    valid_reviews = reviews.ge(0) & reviews.mod(1).eq(0)

    known = (valid_availability & valid_reviews).fillna(False)

    base["_suspected_inactive"] = (
        known & availability.eq(0) & reviews.eq(0)
    )

    # Thiếu hoặc sai dữ liệu: chưa xác định, không tự loại.
    base["_inactive_unknown"] = ~known

    base["minimum_nights_clean"] = pd.to_numeric(
        base["minimum_nights_clean"], errors="coerce"
    )

    base["number_of_reviews_l30d_clean"] = pd.to_numeric(
        base["number_of_reviews_l30d_clean"], errors="coerce"
    )

    active = base.loc[~base["_suspected_inactive"]].copy()

    return base, active


def temporal_calendar(path, active, snapshot, window_days, area):
    """Chọn calendar hợp lệ từ snapshot + 1 đến snapshot + window_days."""

    cols = ["listing_id", "date", "available"] + CALENDAR_BAD

    calendar = pd.read_csv(
        path,
        usecols=lambda col: col in cols,
        dtype={"listing_id": "string"},
        low_memory=False,
    )

    missing = set(cols) - set(calendar.columns)

    if missing:
        raise ValueError(
            f"{snapshot}: calendar QA thiếu cột {sorted(missing)}; "
            "hãy chạy lại QA."
        )

    # Chuẩn hóa cờ để chuỗi "False" không bị hiểu nhầm là True.
    flags = calendar[CALENDAR_BAD].astype("string").apply(
        lambda col: col.str.strip().str.lower()
    )

    if not flags.isin(["true", "false"]).all().all():
        raise ValueError(
            f"{snapshot}: cờ QA calendar phải có giá trị True hoặc False."
        )

    calendar = calendar.loc[~flags.eq("true").any(axis=1)].copy()

    calendar["date"] = pd.to_datetime(calendar["date"], errors="coerce")
    calendar["listing_id"] = calendar["listing_id"].str.strip()

    start = pd.Timestamp(snapshot) + pd.Timedelta(days=1)
    end = start + pd.Timedelta(days=window_days - 1)

    available = calendar["available"].astype("string").str.strip().str.lower()

    mask = calendar["date"].between(start, end) & available.isin(["t", "f"])

    calendar = calendar.loc[mask].copy()
    calendar["is_av"] = available.loc[mask].eq("t")

    # Chỉ giữ calendar của các listing thuộc mẫu KPI thời gian.
    lookup = active[["id", area, "minimum_nights_clean"]].rename(
        columns={"id": "listing_id"}
    )

    calendar = calendar.merge(
        lookup,
        on="listing_id",
        how="inner",
        validate="many_to_one",
    )

    return calendar, start, end

def kpi_listings_calendar(config, qa_paths):
    """Tính KPI listings/calendar và tách theo số đêm tối thiểu."""

    cf = _cfg(config)
    area = cf["area"]
    window_days = cf["window"]
    cutoff = cf["long_stay"]

    # Tên các cột hiện tại được đặt theo 30 ngày và ngưỡng 28 đêm.
    if window_days != 30 or cutoff != 28:
        raise ValueError(
            "Tên cột KPI yêu cầu window_days=30 và long_stay_nights=28."
        )

    rows = []

    for snapshot in config["snapshots"]:
        paths = qa_paths.get(snapshot, {})

        if not {"listings", "calendar"} <= set(paths):
            raise ValueError(f"{snapshot}: thiếu listings hoặc calendar QA.")

        base = _valid_listings(paths["listings"], area)
        base["id"] = base["id"].astype("string").str.strip()

        required = {"review_scores_rating", "qa_range_review_scores_rating"}
        missing = required - set(base.columns)

        if missing:
            raise ValueError(
                f"{snapshot}: listings QA thiếu cột {sorted(missing)}."
            )

        # Điểm review chỉ loại giá trị điểm không hợp lệ.
        rating_flag = (
            base["qa_range_review_scores_rating"]
            .astype("string")
            .str.strip()
            .str.lower()
        )

        if not rating_flag.isin(["true", "false"]).all():
            raise ValueError(
                "Cờ qa_range_review_scores_rating phải là True hoặc False."
            )

        rating = pd.to_numeric(base["review_scores_rating"], errors="coerce")

        base["review_scores_rating_clean"] = rating.mask(
            rating_flag.eq("true")
        )

        # base: mẫu listings sau QA.
        # active: mẫu dùng cho KPI thời gian, đã loại listing nghi vấn.
        base, active = temporal_listings(base)

        g = base.groupby(area)
        tg = active.groupby(area)

        # Các KPI này vẫn dùng mẫu listings sau QA ban đầu.
        out = pd.DataFrame({
            "n_listings": g.size(),

            "pct_min_nights_28plus": g["minimum_nights_clean"].apply(
                lambda s: s.dropna().ge(cutoff).mean() * 100
                if s.notna().any()
                else float("nan")
            ),

            "median_minimum_nights": g["minimum_nights_clean"].median(),
            "avg_review_score": g["review_scores_rating_clean"].mean(),

            "n_ghost_excluded": g["_suspected_inactive"].sum(),
            "n_ghost_unknown": g["_inactive_unknown"].sum(),
        })

        # KPI review và calendar dùng mẫu active.
        out["n_temporal_listings"] = tg.size().reindex(
            out.index, fill_value=0
        )

        out["avg_reviews_30d"] = tg["number_of_reviews_l30d_clean"].mean()

        out["n_reviews_30d_valid"] = (
            tg["number_of_reviews_l30d_clean"]
            .count()
            .reindex(out.index, fill_value=0)
        )

        out["n_min_nights_unknown"] = (
            active["minimum_nights_clean"]
            .isna()
            .groupby(active[area])
            .sum()
            .reindex(out.index, fill_value=0)
        )

        # Calendar trong 30 ngày sau snapshot.
        cal, start, end = temporal_calendar(
            paths["calendar"], active, snapshot, window_days, area
        )

        cg = cal.groupby(area)

        out["pct_available_30d"] = cg["is_av"].mean() * 100

        out["n_calendar_days_valid"] = cg.size().reindex(
            out.index, fill_value=0
        )

        out["n_calendar_days_expected"] = (
            out["n_temporal_listings"] * window_days
        )

        expected_all = out["n_calendar_days_expected"].where(
            out["n_calendar_days_expected"] > 0
        )

        out["pct_calendar_coverage_30d"] = (
            out["n_calendar_days_valid"] / expected_all * 100
        )

        # Tách KPI review và calendar thành hai nhóm.
        groups = [
            ("under_28", active["minimum_nights_clean"].lt(cutoff)),
            ("28plus", active["minimum_nights_clean"].ge(cutoff)),
        ]

        for label, mask in groups:
            subset = active.loc[mask]
            review_group = subset.groupby(area)["number_of_reviews_l30d_clean"]

            out[f"n_listings_{label}"] = (
                subset.groupby(area).size().reindex(out.index, fill_value=0)
            )

            # Giữ tổng và mẫu số để vẽ toàn mẫu chính xác.
            out[f"sum_reviews_30d_{label}"] = (
                review_group.sum().reindex(out.index, fill_value=0)
            )

            out[f"n_reviews_30d_{label}"] = (
                review_group.count().reindex(out.index, fill_value=0)
            )

            out[f"avg_reviews_30d_{label}"] = review_group.mean()

            if label == "under_28":
                calendar_mask = cal["minimum_nights_clean"].lt(cutoff)
            else:
                calendar_mask = cal["minimum_nights_clean"].ge(cutoff)

            calendar_group = cal.loc[calendar_mask].groupby(area)["is_av"]

            out[f"n_calendar_available_{label}"] = (
                calendar_group.sum().reindex(out.index, fill_value=0)
            )

            out[f"n_calendar_valid_{label}"] = (
                calendar_group.size().reindex(out.index, fill_value=0)
            )

            valid_days = out[f"n_calendar_valid_{label}"].where(
                out[f"n_calendar_valid_{label}"] > 0
            )

            out[f"pct_available_30d_{label}"] = (
                out[f"n_calendar_available_{label}"] / valid_days * 100
            )

            expected_days = out[f"n_listings_{label}"] * window_days

            out[f"pct_calendar_coverage_{label}"] = (
                out[f"n_calendar_valid_{label}"]
                / expected_days.where(expected_days > 0)
                * 100
            )

        out["calendar_window_start"] = start.strftime("%Y-%m-%d")
        out["calendar_window_end"] = end.strftime("%Y-%m-%d")

        out.insert(0, "snapshot_date", snapshot)
        rows.append(out.reset_index())

    if not rows:
        raise ValueError("Không có snapshot để tính KPI listings/calendar.")

    res = pd.concat(rows, ignore_index=True)

    res["pct_min_nights_under_28"] = 100 - res["pct_min_nights_28plus"]

    # Giữ các cột cũ ở đầu bảng để tương thích với các phần khác.
    old_columns = [
        "snapshot_date",
        area,
        "n_listings",
        "avg_reviews_30d",
        "pct_available_30d",
        "pct_min_nights_28plus",
        "median_minimum_nights",
        "avg_review_score",
        "pct_min_nights_under_28",
    ]

    res = res[old_columns + [col for col in res.columns if col not in old_columns]]

    rounding = [
        "avg_reviews_30d",
        "pct_available_30d",
        "pct_min_nights_28plus",
        "avg_review_score",
        "pct_min_nights_under_28",
        "pct_calendar_coverage_30d",
    ]

    for label in ["under_28", "28plus"]:
        rounding.extend([
            f"avg_reviews_30d_{label}",
            f"pct_available_30d_{label}",
            f"pct_calendar_coverage_{label}",
        ])

    return _round(res, rounding)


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