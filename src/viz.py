#   sinh hình vào figures/
"""Tạo hình KPI và hình tọa độ từ dữ liệu đã xử lý."""

from pathlib import Path
import math
import json
import matplotlib
from typing import cast
from matplotlib.collections import LineCollection

from src.download import ensure_neighbourhoods_geojson
# Dùng backend không cần giao diện, phù hợp khi chạy pipeline.
matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import pandas as pd

# Dùng cùng nhóm cờ loại listing như file KPI hiện tại.
from src.kpi import LISTING_BAD, CALENDAR_BAD, _valid_listings, _bad

def read_table(path, required):
    """Đọc CSV và kiểm tra các cột bắt buộc."""

    path = Path(path)

    if not path.is_file():
        raise FileNotFoundError(f"Không tìm thấy file: {path}")

    df = pd.read_csv(path, low_memory=False)
    missing = set(required) - set(df.columns)
    if missing:
        raise ValueError(f"{path} thiếu cột: {sorted(missing)}")
    return df


def read_kpi(path, area_col, numeric_cols):
    """Đọc bảng KPI và chuẩn hóa các cột cần dùng."""

    required = ["snapshot_date", area_col] + numeric_cols
    df = read_table(path, required)

    df["snapshot_date"] = df["snapshot_date"].astype("string").str.strip()
    df[area_col] = df[area_col].astype("string").str.strip()

    if df["snapshot_date"].isna().any() or df["snapshot_date"].eq("").any():
        raise ValueError(f"{path}: snapshot_date bị thiếu.")

    if df[area_col].isna().any() or df[area_col].eq("").any():
        raise ValueError(f"{path}: khu vực bị thiếu.")

    if df.duplicated(["snapshot_date", area_col]).any():
        raise ValueError(f"{path}: trùng snapshot và khu vực.")

    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


def require_data(df, message):
    """Báo lỗi rõ ràng nếu không còn dữ liệu để vẽ."""

    if df.empty:
        raise ValueError(message)


def save_figure(fig, path, caption):
    """Thêm nguồn, lưu hình và đóng figure."""

    fig.text(0.02, 0.02, caption, fontsize=8, va="bottom", wrap=True)
    fig.tight_layout(rect=(0, 0.08, 1, 0.94))
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)

    print(f"Đã lưu hình: {path}")

    return path.resolve()


def plot_price_by_neighbourhood(config, kpi_path, output_path, qa_paths):
    """So sánh giá theo khu vực và theo số đêm tối thiểu."""

    area = config["kpi"]["area_col"]
    snapshot = str(config["kpi"].get("price_snapshot") or max(config["snapshots"]))
    settings = config.get("viz", {})

    min_n = int(settings.get("min_price_listings", 20))
    max_n = int(settings.get("max_price_areas", 10))
    night_cutoff = int(config["kpi"].get("long_stay_nights", 28))

    if qa_paths is None or snapshot not in qa_paths or "listings" not in qa_paths[snapshot]:
        raise ValueError(f"Cần file listings QA cho snapshot giá {snapshot}.")

    # Dùng cùng bộ lọc listing và giá như kpi_price().
    listings = _valid_listings(qa_paths[snapshot]["listings"], area)

    valid_price = (listings["price_clean"].notna() & ~listings["qa_price_invalid"].astype(bool))

    listings = listings.loc[valid_price].copy()

    listings["price_clean"] = pd.to_numeric(listings["price_clean"], errors="coerce")
    listings["minimum_nights_clean"] = pd.to_numeric(listings["minimum_nights_clean"], errors="coerce")

    listings = listings.dropna(subset=["price_clean"])

    require_data(listings, f"Không có giá hợp lệ ở snapshot {snapshot}.")

    # Trung vị trên toàn bộ mẫu listing có giá hợp lệ.
    sample_median = listings["price_clean"].median()

    # Chọn tối đa 10 neighbourhood theo số giá hợp lệ.
    df = read_kpi(kpi_path, area, ["median_price", "n_price_valid"])
    df = df.loc[df["snapshot_date"].eq(snapshot)].copy()

    total = len(df)

    df = df.loc[ df["n_price_valid"].ge(min_n) & df["median_price"].notna()].copy()

    eligible = len(df)

    require_data(df, f"Không có khu giá nào đạt n >= {min_n}.")

    df = df.sort_values(["n_price_valid", area], ascending=[False, True]).head(max_n)

    # Tô màu ba khu có giá trung vị cao nhất trong các khu được chọn.
    highlight = set(df.nlargest(3, "median_price")[area])
    df = df.sort_values(["median_price", area], ascending=[True, True])

    # So sánh trên mẫu có cả giá và số đêm tối thiểu hợp lệ.
    short_prices = listings.loc[ listings["minimum_nights_clean"].lt(night_cutoff), "price_clean"]

    long_prices = listings.loc[ listings["minimum_nights_clean"].ge(night_cutoff), "price_clean"]

    if short_prices.empty or long_prices.empty:
        raise ValueError("Cần có giá hợp lệ ở cả hai nhóm số đêm để vẽ boxplot.")

    fig, axes = plt.subplots(1, 2, figsize=(15, max(5.5, len(df) * 0.5 + 2)))

    # Khung trái: giá trung vị theo neighbourhood.
    labels = [ f"{name} (n={int(n)})"  for name, n in zip(df[area], df["n_price_valid"])]

    colors = [ "#E78C4B" if name in highlight else "#287C91" for name in df[area]]

    bars = axes[0].barh(labels, df["median_price"], color=colors)
    axes[0].bar_label(bars, fmt="%.2f", padding=3, fontsize=8)

    axes[0].axvline(
        sample_median,
        color="#555555",
        linestyle="--",
        linewidth=1.4,
        label=f"Trung vị mẫu: {sample_median:.2f}")

    max_price = max(float(df["median_price"].max()), float(sample_median))

    axes[0].set_xlim(left=0, right=max_price * 1.2)
    axes[0].set_xlabel(f"Giá trung vị ({config['currency']}/đêm)")
    axes[0].set_ylabel("Neighbourhood")
    axes[0].set_title("Giá trung vị theo khu vực")
    axes[0].legend(fontsize=8)

    # Khung phải: phân phối giá theo số đêm tối thiểu.
    axes[1].boxplot([short_prices, long_prices], showfliers=False)

    axes[1].set_xticks([1, 2], [
        f"< {night_cutoff} đêm\n(n={len(short_prices)})",
        f"≥ {night_cutoff} đêm\n(n={len(long_prices)})"])

    axes[1].set_ylabel(f"Giá niêm yết ({config['currency']}/đêm)")
    axes[1].set_title("Phân phối giá theo số đêm tối thiểu")
    axes[1].grid(axis="y", alpha=0.2)

    fig.suptitle(f"Giá niêm yết trong mẫu nhóm — {snapshot}", fontsize=14)

    caption = (
        f"Nguồn: Inside Airbnb, mẫu listing được phân công; snapshot {snapshot}. "
        f"Trái: chọn tối đa {max_n} khu theo số giá, n ≥ {min_n}: "
        f"{eligible}/{total} khu; màu cam là 3 khu giá trung vị cao nhất "
        f"trong các khu được chọn. "
        "Phải: boxplot trên toàn mẫu có giá và số đêm hợp lệ; "
        "điểm ngoại lệ được ẩn trên hình nhưng vẫn nằm trong dữ liệu tính toán.")

    return save_figure(fig, output_path, caption)


def plot_time_groups(config, kpi_path, output_path, metric):
    """Vẽ hai nhóm số đêm tối thiểu trên toàn mẫu nhóm."""

    area = config["kpi"].get("area_col", "neighbourhood_cleansed")
    snapshots = sorted(str(day) for day in config["snapshots"])

    days = int(config["kpi"].get("window_days", 30))
    cutoff = int(config["kpi"].get("long_stay_nights", 28))

    if days != 30 or cutoff != 28:
        raise ValueError( "Các tên KPI và hình yêu cầu window_days=30,long_stay_nights=28.")

    if metric not in {"reviews", "availability"}:
        raise ValueError(f"Chỉ số không hợp lệ: {metric}")

    groups = [ ("under_28", "Tối thiểu < 28 đêm", "#0072B2", "o"), ("28plus", "Tối thiểu ≥ 28 đêm", "#D55E00", "s")]

    bases = [
        "sum_reviews_30d",
        "n_reviews_30d",
        "n_calendar_available",
        "n_calendar_valid",
        "n_listings"]

    cols = [
        f"{base}_{suffix}"
        for suffix, _, _, _ in groups
        for base in bases]

    df = read_kpi(kpi_path, area, cols)
    df = df.loc[df["snapshot_date"].isin(snapshots)].copy()

    if df.empty:
        raise ValueError("Không có KPI thời gian cho các snapshot trong config.")

    if df[cols].isna().any().any() or df[cols].lt(0).any().any():
        raise ValueError("Các cột tổng và mẫu số KPI thời gian phải là số không âm.")

    missing = set(snapshots) - set(df["snapshot_date"])

    if missing:
        raise ValueError(f"KPI thời gian thiếu snapshot: {sorted(missing)}")

    # Cộng tử số và mẫu số của các khu trước khi tính toàn mẫu.
    totals = df.groupby("snapshot_date")[cols].sum().reindex(snapshots)

    dates = pd.to_datetime(snapshots)
    fig, ax = plt.subplots(figsize=(11, 6))

    for suffix, label, color, marker in groups:
        n_listings = totals[f"n_listings_{suffix}"]
        n_reviews = totals[f"n_reviews_30d_{suffix}"]

        n_available = totals[f"n_calendar_available_{suffix}"]
        n_calendar = totals[f"n_calendar_valid_{suffix}"]

        n_expected = n_listings * days

        if ( (n_reviews > n_listings).any()  or (n_available > n_calendar).any() or (n_calendar > n_expected).any()):
            plt.close(fig)
            raise ValueError(f"Tổng hoặc mẫu số không hợp lệ ở nhóm {suffix}.")

        if metric == "reviews":
            numerator = totals[f"sum_reviews_30d_{suffix}"]
            values = numerator / n_reviews.where(n_reviews > 0)

        else:
            values = 100 * n_available / n_calendar.where(n_calendar > 0)

        ax.plot(dates,values,marker=marker,color=color,linewidth=2,label=label)
        # Tính giá trị của nhóm còn lại để đặt nhãn tránh chồng nhau.
        other = "28plus" if suffix == "under_28" else "under_28"

        if metric == "reviews":
            other_n = totals[f"n_reviews_30d_{other}"]

            other_values = (totals[f"sum_reviews_30d_{other}"]/ other_n.where(other_n > 0) )

        else:
            other_n = totals[f"n_calendar_valid_{other}"]

            other_values = (100* totals[f"n_calendar_available_{other}"] / other_n.where(other_n > 0))

        # Ghi giá trị và mẫu số tại từng snapshot.
        for index, (date, value) in enumerate(zip(dates, values)):
            if pd.isna(value):
                continue

            if metric == "reviews":
                annotation = (
                    f"{value:.2f}\n"
                    f"n={int(n_reviews.iloc[index])}")

            else:
                coverage = (
                    100 * n_calendar.iloc[index] / n_expected.iloc[index]
                    if n_expected.iloc[index]
                    else float("nan"))

                annotation = (
                    f"{value:.1f}%\n"
                    f"n={int(n_listings.iloc[index])}; "
                    f"phủ {coverage:.1f}%")

            other_value = other_values.iloc[index]

            if metric == "reviews":
                # Hình review: đặt nhãn phía trên điểm để không che trục X.
                above = True

            elif pd.isna(other_value):
                above = True

            elif value == other_value:
                # Nếu hai giá trị bằng nhau, đặt hai nhãn về hai phía.
                above = suffix == "under_28"

            else:
                above = value > other_value

            offset = (0, 10) if above else (0, -10)

            ax.annotate(
                annotation,
                (date, value),
                xytext=offset,
                textcoords="offset points",
                ha="center",
                va="bottom" if above else "top",
                fontsize=8,
                color=color,
                bbox={
                    "facecolor": "white",
                    "edgecolor": "none",
                    "alpha": 0.8,
                    "pad": 1})

    if metric == "reviews":
        ax.set_title("Review trung bình trong 30 ngày trước snapshot")
        ax.set_ylabel("Review / listing / 30 ngày")
        ax.set_ylim(bottom=0)

        caption = (
            "Nguồn: Inside Airbnb; mẫu nhóm sau QA và loại listing nghi vấn.\n"
            "Nhóm theo minimum_nights tại từng snapshot; "
            "n là số listing có review 30 ngày hợp lệ.")

    else:
        ax.set_title("Tỷ lệ ngày còn khả dụng trong 30 ngày sau snapshot")
        ax.set_ylabel("Ngày còn khả dụng (%)")
        ax.set_ylim(0, 100)

        caption = (
            "Nguồn: Inside Airbnb; mẫu nhóm sau QA và loại listing nghi vấn.\n"
            "n là số listing trong nhóm; độ phủ = listing-ngày hợp lệ / (n × 30). "
            "Không khả dụng không đồng nghĩa đã được đặt.")

    ax.set_xlabel("Snapshot")
    ax.set_xticks(dates, snapshots, rotation=20)
    ax.margins(x=0.10)
    ax.grid(axis="y", alpha=0.25)
    ax.legend(title="Số đêm tối thiểu")

    return save_figure(fig, output_path, caption)

def plot_llm_by_neighbourhood(config, kpi_path, output_path):
    """Vẽ aspect khen/chê của mẫu LLM và tỷ lệ bị chê theo khu vực."""

    area = config["kpi"]["area_col"]
    snapshot = str(config["kpi"].get("llm_snapshot") or max(config["snapshots"]))
    settings = config.get("viz", {})

    min_n = int(settings.get("min_llm_reviews", 15))
    max_n = int(settings.get("max_llm_areas", 8))
    aspects = config["llm"]["aspects"]

    if not aspects or len(aspects) != len(set(aspects)):
        raise ValueError("llm.aspects phải là danh sách không rỗng và không trùng.")

    pct_columns = [
        "pct_any_complaint",
        "pct_negative_amenities",
        "pct_negative_noise",
        "pct_negative_cleanliness"]

    # Đọc KPI theo neighbourhood để vẽ khung bên phải.
    df = read_kpi(kpi_path, area, ["n_llm_success"] + pct_columns)
    df = df.loc[df["snapshot_date"].eq(snapshot)].copy()

    require_data(df, f"Không có KPI LLM cho snapshot {snapshot}.")

    if df["n_llm_success"].isna().any() or df["n_llm_success"].lt(0).any():
        raise ValueError("n_llm_success không hợp lệ.")

    for col in pct_columns:
        invalid = df[col].notna() & ~df[col].between(0, 100)

        if invalid.any():
            raise ValueError(f"{col} phải nằm trong khoảng 0–100%.")

    # Tổng review hợp lệ để đối chiếu với dữ liệu ở khung bên trái.
    total_kpi_reviews = int(df["n_llm_success"].sum())
    total_areas = len(df)

    selected = df.loc[
        df["n_llm_success"].ge(min_n)
        & df[pct_columns].notna().all(axis=1)].copy()

    eligible_areas = len(selected)

    if selected.empty:
        print(f"Bỏ qua biểu đồ LLM: không có khu nào đạt n >= {min_n}.")
        return None

    # Chọn khu theo số review, không chọn theo tỷ lệ phàn nàn.
    selected = selected.sort_values(["n_llm_success", area], ascending=[False, True]).head(max_n)

    selected = selected.sort_values(["n_llm_success", area], ascending=[True, True]).reset_index(drop=True)

    # Đọc kết quả LLM và listings QA để tính khen/chê trên toàn mẫu.
    processed = Path(config["paths"]["processed"])
    llm_path = processed / "llm_results.csv"
    listing_path = processed / snapshot / "listings_qa.csv.gz"

    required = [
        "snapshot_date",
        "listing_id",
        "llm_status",
        "aspects_positive",
        "aspects_negative"]

    llm = read_table(llm_path, required)
    llm = llm.loc[llm["snapshot_date"].astype(str).eq(snapshot)].copy()

    listings = _valid_listings(listing_path, area)
    valid_listing_ids = listings["id"].astype("int64")

    # Giống kpi_llm(): giữ review gắn được với listing hợp lệ.
    llm["listing_id"] = llm["listing_id"].astype("int64")
    llm = llm.loc[llm["listing_id"].isin(valid_listing_ids)].copy()

    flags = [col for col in llm.columns if col.startswith("llm_flag_")]

    flag_text = llm[flags].astype("string").apply(lambda col: col.str.strip().str.lower()).fillna("false")

    if not flag_text.isin(["true", "false"]).all().all():
        raise ValueError("Cờ llm_flag_* phải là True, False hoặc để trống.")

    valid = ( llm["llm_status"].eq("success") & ~flag_text.eq("true").any(axis=1))

    llm = llm.loc[valid].copy()

    require_data(llm, "Không có kết quả LLM hợp lệ để tính aspect.")

    sample_n = len(llm)

    if sample_n != total_kpi_reviews:
        raise ValueError(
            f"Số review LLM hợp lệ ({sample_n}) không khớp KPI "
            f"({total_kpi_reviews}). Hãy chạy lại bước KPI.")

    # JSON sai không được tự coi là danh sách rỗng.
    def parse_aspects(value):
        try:
            parsed = json.loads(value)

        except (TypeError, json.JSONDecodeError) as error:
            raise ValueError("Danh sách aspect trong llm_results.csv không hợp lệ.") from error

        if not isinstance(parsed, list):
            raise ValueError("Danh sách aspect phải là JSON array.")

        if any(not isinstance(item, str) for item in parsed):
            raise ValueError("Các phần tử trong danh sách aspect phải là chuỗi.")

        return parsed

    positive = llm["aspects_positive"].map(parse_aspects)
    negative = llm["aspects_negative"].map(parse_aspects)

    positive_pct = [ positive.map(lambda values: aspect in values).mean() * 100  for aspect in aspects]

    negative_pct = [negative.map(lambda values: aspect in values).mean() * 100 for aspect in aspects]

    # Tên tiếng Việt đi kèm tên aspect trong dữ liệu.
    aspect_names = {
        "location": "Vị trí (location)",
        "cleanliness": "Vệ sinh (cleanliness)",
        "host": "Chủ nhà (host)",
        "value": "Giá trị (value)",
        "amenities": "Tiện nghi (amenities)",
        "noise": "Tiếng ồn (noise)",
        "safety": "An toàn (safety)",}

    fig, axes = plt.subplots(1, 2, figsize=(18, max(7.5, len(selected) * 0.8 + 2.0)), gridspec_kw={"width_ratios": [1.0, 1.45]})

    # Khung trái: tỷ lệ khen/chê theo từng aspect.
    positions = list(range(len(aspects)))
    bar_height = 0.36

    bars_positive = axes[0].barh(
        [y - bar_height / 2 for y in positions],
        positive_pct,
        height=bar_height,
        color="#0072B2",
        label="Được khen")

    bars_negative = axes[0].barh(
        [y + bar_height / 2 for y in positions],
        negative_pct,
        height=bar_height,
        color="#D55E00",
        label="Bị chê")

    axes[0].bar_label(bars_positive, fmt="%.1f%%", padding=3, fontsize=8)
    axes[0].bar_label(bars_negative, fmt="%.1f%%", padding=3, fontsize=8)

    axes[0].set_yticks(positions, [aspect_names.get(aspect, aspect) for aspect in aspects])

    axes[0].invert_yaxis()
    axes[0].set_xlim(0, 110)
    axes[0].set_xticks([0, 25, 50, 75, 100])

    axes[0].set_xlabel("Tỷ lệ review hợp lệ (%)")
    axes[0].set_title(f"Aspect được khen / bị chê · n={sample_n}")
    axes[0].legend(fontsize=8, loc="lower right")
    axes[0].grid(axis="x", alpha=0.2)

    # Khung phải: tỷ lệ review có lời chê theo khu vực.

    positions = list(range(len(selected)))

    labels = [f"{name} (n={int(n)})"  for name, n in zip(selected[area], selected["n_llm_success"])]

    metrics = [
        ("pct_any_complaint", "Có ít nhất một lời chê", "#495057"),
        ("pct_negative_amenities", "Chê tiện nghi", "#D55E00"),
        ("pct_negative_noise", "Chê tiếng ồn", "#7B2CBF"),
        ("pct_negative_cleanliness", "Chê vệ sinh", "#0072B2")]

    bar_height = 0.18

    for index, (col, label, color) in enumerate(metrics):
        offset = (index - 1.5) * bar_height

        bars = axes[1].barh(
            [y + offset for y in positions],
            selected[col],
            height=bar_height,
            color=color,
            label=label)

        axes[1].bar_label(bars, fmt="%.1f", padding=2, fontsize=7)

    # Trục tự mở rộng theo dữ liệu, không cố định cứng ở 25%.
    max_pct = float(selected[pct_columns].max().max())

    upper = min(110,max(5, math.ceil((max_pct * 1.25 + 1) / 5) * 5))

    axes[1].set_xlim(0, upper)
    axes[1].set_yticks(positions, labels)

    axes[1].set_xlabel("Tỷ lệ review hợp lệ (%)")
    axes[1].set_title("Review có lời chê theo khu vực")
    axes[1].legend(fontsize=8, loc="lower right")
    axes[1].grid(axis="x", alpha=0.2)

    fig.suptitle(f"Phản hồi trong mẫu review LLM — {snapshot}",fontsize=14,)

    caption = (
        f"Nguồn: Inside Airbnb và kết quả LLM; "
        f"mẫu được phân công, n={sample_n}. "
        f"Phải: tối đa {max_n} khu có n ≥ {min_n} review LLM hợp lệ; "
        f"{eligible_areas}/{total_areas} khu đạt điều kiện.\n"
        "Một review có thể nhắc nhiều aspect hoặc vừa khen vừa chê. "
        "Các tỷ lệ ở khung phải có thể chồng lấn.")

    return save_figure(fig, output_path, caption)



def plot_listing_locations(config, qa_paths, output_path):
    """Vẽ vị trí và so sánh giá, thời gian thuê tối thiểu theo vùng."""

    settings = config.get("viz", {})

    price_snapshot = str(config["kpi"].get("price_snapshot") or max(config["snapshots"]))

    snapshot = str(settings.get("map_snapshot") or price_snapshot)
    area_col = config["kpi"].get("analysis_area_col", "analysis_area")

    # Giá chỉ được tính ở snapshot giá theo cấu hình QA hiện tại.
    if snapshot != price_snapshot:
        raise ValueError("map_snapshot phải trùng price_snapshot để vẽ bản đồ giá.")

    if qa_paths is None or snapshot not in qa_paths or "listings" not in qa_paths[snapshot]:
        raise ValueError(f"Không thấy listings sau QA cho {snapshot}.")

    # Dùng cùng bộ lọc listing và giá như trong kpi_price().
    listings = _valid_listings(qa_paths[snapshot]["listings"], area_col)

    required = {"latitude", "longitude", "price_clean", "qa_price_invalid", area_col}
    missing = required - set(listings.columns)

    if missing:
        raise ValueError(f"Listings thiếu các cột: {sorted(missing)}")

    listings["latitude"] = pd.to_numeric(listings["latitude"], errors="coerce")
    listings["longitude"] = pd.to_numeric(listings["longitude"], errors="coerce")
    listings["price_clean"] = pd.to_numeric(listings["price_clean"], errors="coerce")

    listings[area_col] = (listings[area_col].astype("string").str.strip().str.upper())

    price_flag = (listings["qa_price_invalid"].astype("string").str.strip().str.lower())

    if not price_flag.isin(["true", "false"]).all():
        raise ValueError("Cờ qa_price_invalid phải là True hoặc False.")

    listings["price_valid"] = listings["price_clean"].notna() & price_flag.eq("false")
    prices = listings.loc[listings["price_valid"], "price_clean"]

    if prices.empty:
        raise ValueError(f"Không có giá hợp lệ trong mẫu tại {snapshot}.")

    # Trung vị tính trên các listing có giá hợp lệ trong mẫu nhóm.
    sample_median = prices.median()

    # Chỉ listing có tọa độ hợp lệ mới được đặt lên bản đồ.
    listings = listings.dropna(subset=["latitude", "longitude", area_col])

    listings = listings.loc[
        listings["latitude"].between(-90, 90)
        & listings["longitude"].between(-180, 180)
        & listings[area_col].ne("")].copy()

    require_data(listings, f"Không có tọa độ listing hợp lệ ở {snapshot}.")

    # Đọc giới hạn hình chữ nhật của các vùng được phân công.
    box_cols = ["city", "analysis_area", "lon_min", "lat_min", "lon_max", "lat_max"]
    boxes = read_table(config["inputs"]["analysis_areas"], box_cols)

    city = str(config["assignment"].get("area_city", config["city"]))

    boxes = boxes.loc[boxes["city"].astype("string").str.strip().str.casefold().eq(city.casefold())].copy()

    boxes["analysis_area"] = (boxes["analysis_area"].astype("string").str.strip().str.upper())

    for col in ("lon_min", "lat_min", "lon_max", "lat_max"):
        boxes[col] = pd.to_numeric(boxes[col], errors="coerce")

    if boxes.empty or boxes[box_cols[2:]].isna().any().any():
        raise ValueError("Dữ liệu hình chữ nhật vùng bị thiếu.")

    if boxes["analysis_area"].duplicated().any():
        raise ValueError("Mã vùng trong bảng hình chữ nhật bị trùng.")

    if (boxes["lon_min"].ge(boxes["lon_max"]) | boxes["lat_min"].ge(boxes["lat_max"])).any():
        raise ValueError("Tọa độ min/max của vùng không hợp lệ.")

    known_areas = set(boxes["analysis_area"])

    if not set(listings[area_col]).issubset(known_areas):
        raise ValueError("Có analysis_area trong listings không có trong bảng vùng.")

    # Đọc hai bảng KPI đã tính trực tiếp theo analysis_area.
    processed = Path(config["paths"]["processed"])

    price_path = processed / "kpi_price_by_analysis_area.csv"
    stay_path = processed / "kpi_listings_calendar_by_analysis_area.csv"

    price = read_kpi(price_path, area_col, ["median_price", "n_price_valid"])
    stay = read_kpi(stay_path, area_col, ["pct_min_nights_28plus"])

    price = price.loc[price["snapshot_date"].eq(snapshot)].copy()
    stay = stay.loc[stay["snapshot_date"].eq(snapshot)].copy()

    require_data(price, f"Không có KPI giá theo vùng ở {snapshot}.")
    require_data(stay, f"Không có KPI số đêm theo vùng ở {snapshot}.")

    data = price.merge(
        stay[["snapshot_date", area_col, "pct_min_nights_28plus"]],
        on=["snapshot_date", area_col],
        how="outer",
        validate="one_to_one",
        indicator=True)

    if not data["_merge"].eq("both").all():
        raise ValueError("Hai bảng KPI theo vùng không có cùng danh sách vùng.")

    # Sắp xếp để A01 nằm phía trên trong biểu đồ thanh ngang.
    data = data.sort_values(area_col, ascending=False)

    # Bên trái là bản đồ; bên phải gồm hai trục riêng cho CAD và %.
    fig, axes = plt.subplots(1, 3, figsize=(17, 7.5), gridspec_kw={"width_ratios": [1.6, 1.0, 0.9]})

    ax_map, ax_price, ax_stay = axes
        # Tải hoặc đọc GeoJSON ranh giới neighbourhood của snapshot bản đồ.
    geo_path = ensure_neighbourhoods_geojson(config, snapshot)

    with geo_path.open(encoding="utf-8") as file:
        geojson = json.load(file)

    boundaries = []

    for feature in geojson["features"]:
        geometry = feature.get("geometry") or {}

        geometry_type = geometry.get("type")
        coordinates = geometry.get("coordinates") or []

        if geometry_type == "Polygon":
            polygons = [coordinates]

        elif geometry_type == "MultiPolygon":
            polygons = coordinates

        else:
            continue

        # GeoJSON lưu tọa độ theo thứ tự: kinh độ, vĩ độ.
        for polygon in polygons:
            for ring in polygon:
                if len(ring) >= 2:
                    line = [(point[0], point[1]) for point in ring]
                    boundaries.append(line)

    if not boundaries:
        raise ValueError(f"GeoJSON không có ranh giới Polygon hoặc MultiPolygon: {geo_path}")

    # Vẽ ranh giới neighbourhood phía dưới vùng A01–A08 và các listing.
    neighbourhood_lines = LineCollection(
        boundaries,
        colors="#8A8A8A",
        linewidths=0.45,
        alpha=0.65,
        zorder=0)

    # Giữ phạm vi bản đồ theo listing và các vùng A01–A08.
    ax_map.add_collection(neighbourhood_lines, autolim=False)

    # Vẽ đường bao các vùng hình chữ nhật.
    for row in boxes.itertuples(index=False):
        lon_min = float(cast(float, row.lon_min))
        lon_max = float(cast(float, row.lon_max))
        lat_min = float(cast(float, row.lat_min))
        lat_max = float(cast(float, row.lat_max))

        area_name = str(row.analysis_area)

        ax_map.add_patch(
            Rectangle((lon_min, lat_min),lon_max - lon_min,lat_max - lat_min,fill=False,
                edgecolor="#777777",linewidth=0.8,zorder=1))

        ax_map.text(
            (lon_min + lon_max) / 2,
            (lat_min + lat_max) / 2,
            area_name,
            fontsize=8,
            ha="center",
            color="#333333",
            bbox={
                "facecolor": "white",
                "edgecolor": "none",
                "alpha": 0.7},zorder=4)

    # Chia listing thành ba nhóm màu theo giá.
        # Mỗi nhóm có màu và ký hiệu riêng để dễ phân biệt.
    groups = [
        (listings["price_valid"] & listings["price_clean"].le(sample_median), "#0055B3", "o", 18, 0.80, "Giá ≤ trung vị mẫu"),
        (listings["price_valid"] & listings["price_clean"].gt(sample_median), "#D55E00", "^", 22, 0.80, "Giá > trung vị mẫu"),
        (~listings["price_valid"], "#222222", "x", 36, 0.95, "Giá thiếu/không hợp lệ")]

    for mask, color, marker, size, opacity, label in groups:
        group = listings.loc[mask]

        ax_map.scatter(
            group["longitude"], group["latitude"],
            s=size,
            alpha=opacity,
            marker=marker,
            color=color,
            label=f"{label} (n={len(group)})",
            zorder=3)

    ax_map.autoscale_view()

    # Điều chỉnh tương đối thang kinh độ/vĩ độ theo vĩ độ trung bình.
    ax_map.set_aspect( 1 / math.cos(math.radians(float(listings["latitude"].mean()))),  adjustable="box" )

    ax_map.set_xlabel("Kinh độ")
    ax_map.set_ylabel("Vĩ độ")

    ax_map.set_title(  f"Vị trí listing · trung vị mẫu {sample_median:.2f} {config['currency']}")

    ax_map.legend(fontsize=7, loc="best")

    # Biểu đồ giá: n là số giá hợp lệ trong từng vùng.
    bars_price = ax_price.barh(data[area_col], data["median_price"], color="#287C91")

    price_labels = [ f"{value:.2f} (n={int(n)})" if pd.notna(value) and pd.notna(n) else ""
        for value, n in zip(data["median_price"], data["n_price_valid"])]

    ax_price.bar_label(bars_price, labels=price_labels, padding=3, fontsize=8)

    max_price = data["median_price"].max()

    if pd.notna(max_price) and max_price > 0:
        ax_price.set_xlim(0, max_price * 1.45)

    ax_price.set_xlabel(f"Giá trung vị ({config['currency']}/đêm)")
    ax_price.set_title("Giá theo vùng")
    ax_price.grid(axis="x", alpha=0.2)

    # Biểu đồ tỷ lệ dùng mẫu số là listing có số đêm tối thiểu hợp lệ.
    bars_stay = ax_stay.barh(data[area_col], data["pct_min_nights_28plus"], color="#E78C4B")

    stay_labels = [
        f"{value:.1f}%" if pd.notna(value) else ""
        for value in data["pct_min_nights_28plus"]]

    ax_stay.bar_label(bars_stay, labels=stay_labels, padding=3, fontsize=8)

    ax_stay.set_xlim(0, 110)
    ax_stay.set_xticks([0, 25, 50, 75, 100])
    ax_stay.tick_params(axis="y", labelleft=False, length=0)

    ax_stay.set_xlabel("Tỷ lệ listing (%)")
    ax_stay.set_title("Số đêm tối thiểu ≥ 28")
    ax_stay.grid(axis="x", alpha=0.2)

    fig.suptitle(f"Vị trí, giá và thời gian thuê tối thiểu theo vùng — {snapshot}",fontsize=14,)

    caption = (
        f"Nguồn: Inside Airbnb và vùng phân công; "
        f"{len(listings)} listing có tọa độ. "
        "Đường xám mảnh: ranh giới neighbourhood từ GeoJSON; "
        "hình chữ nhật A01–A08: vùng phân tích được phân công.\n"
        "Màu theo trung vị giá của mẫu nhóm; n ở biểu đồ giá là số giá hợp lệ. "
        "Tỷ lệ ≥ 28 dùng số listing có số đêm tối thiểu hợp lệ.")

    return save_figure(fig, output_path, caption)

def plot_llm_evaluation_comparison(config, summary_path, output_path):
    """So sánh LLM và baseline trên cùng tập nhãn tay."""

    required = ["method", "task", "metric", "value", "n_reviews"]
    df = read_table(summary_path, required)

    # Mỗi phần tử: task, metric, nhãn hiển thị.
    metrics = [
        ("sentiment", "accuracy", "Cảm xúc\nAccuracy"),
        ("aspects_positive", "micro_f1", "Aspect tích cực\nMicro F1"),
        ("aspects_negative", "micro_f1", "Aspect tiêu cực\nMicro F1")]

    methods = ("llm", "baseline")
    values = {method: [] for method in methods}
    sample_counts = set()

    for task, metric, _ in metrics:
        for method in methods:
            selected = df.loc[
                df["method"].eq(method)
                & df["task"].eq(task)
                & df["metric"].eq(metric)]

            if len(selected) != 1:
                raise ValueError( f"Cần đúng một dòng đánh giá: {method}, {task}, {metric}.")

            value = pd.to_numeric(selected["value"], errors="coerce").iloc[0]

            n = pd.to_numeric(selected["n_reviews"], errors="coerce").iloc[0]

            if pd.isna(value) or not math.isfinite(float(value)) or not 0 <= value <= 1:
                raise ValueError( f"Giá trị {method}/{task}/{metric} phải nằm trong [0, 1].")

            if pd.isna(n) or not math.isfinite(float(n)) or n <= 0 or n % 1 != 0:
                raise ValueError( f"n_reviews không hợp lệ cho {method}/{task}/{metric}.")

            # Chuyển từ khoảng 0–1 sang phần trăm.
            values[method].append(float(value) * 100)
            sample_counts.add(int(n))

    if len(sample_counts) != 1:
        raise ValueError("Các chỉ số không có cùng số review đánh giá.")

    sample_n = sample_counts.pop()
    positions = list(range(len(metrics)))
    width = 0.34

    model = config.get("llm", {}).get("model", "LLM")

    fig, ax = plt.subplots(figsize=(10.5, 6))

    # Cột LLM.
    bars_llm = ax.bar( [x - width / 2 for x in positions],values["llm"],width=width,color="#0072B2",label=f"LLM ({model})", zorder=3)

    # Cột baseline.
    bars_baseline = ax.bar(
        [x + width / 2 for x in positions],
        values["baseline"],
        width=width,
        color="#D55E00",
        label="Baseline từ khóa",
        zorder=3)

    ax.bar_label(bars_llm, fmt="%.1f%%", padding=3, fontsize=9)
    ax.bar_label(bars_baseline, fmt="%.1f%%", padding=3, fontsize=9)

    ax.set_xticks(positions,[label for _, _, label in metrics] )

    ax.set_ylabel("Giá trị chỉ số (%)")
    ax.set_ylim(0, 110)
    ax.set_yticks([0, 20, 40, 60, 80, 100])
    ax.grid(axis="y", alpha=0.25, zorder=0)

    ax.legend(fontsize=9, loc="upper right")
    ax.set_title("Accuracy cảm xúc và Micro F1 theo aspect", fontsize=11)

    fig.suptitle(f"So sánh LLM và baseline trên {sample_n} review gán nhãn tay", fontsize=14)

    caption = (
        f"Nguồn: reports/evaluation_summary.csv; "
        f"n={sample_n} review gán nhãn tay.\n"
        "Accuracy và Micro F1 đánh giá các nhiệm vụ khác nhau; "
        "cần diễn giải cùng phân bố nhãn và kết quả phân tích lỗi.")

    return save_figure(fig, output_path, caption)

def run_viz(config, kpi_paths, qa_paths=None, evaluation_path=None):
    """Đọc KPI, tạo hình vào figures và trả dict đường dẫn."""

    output_dir = Path(config["paths"]["figures"])
    output_dir.mkdir(parents=True, exist_ok=True)

    settings = config.get("viz", {})

    for key in ["min_price_listings","max_price_areas", "min_trend_listings","max_trend_areas","min_llm_reviews","max_llm_areas"]:
        if key in settings and int(settings[key]) <= 0:
            raise ValueError(f"viz.{key} phải là số dương.")

    for key in ["price", "listings_calendar"]:
        if key not in kpi_paths:
            raise ValueError(f"kpi_paths thiếu khóa {key}.")

    paths = {}

    paths["price"] = plot_price_by_neighbourhood(config, kpi_paths["price"],output_dir / "price_by_neighbourhood.png",qa_paths,)
    paths["reviews_30d"] = plot_time_groups(
        config,
        kpi_paths["listings_calendar"],output_dir / "reviews_30d_over_time.png","reviews")
    paths["availability"] = plot_time_groups(
        config,
        kpi_paths["listings_calendar"],output_dir / "availability_over_time.png","availability")
    if "llm" in kpi_paths:
        llm_figure = plot_llm_by_neighbourhood(config, kpi_paths["llm"], output_dir / "llm_by_neighbourhood.png")
        if llm_figure is not None:
            paths["llm"] = llm_figure
    else:
        print("Bỏ qua biểu đồ LLM: không có KPI LLM hợp lệ.")

    if evaluation_path is not None:
        paths["llm_evaluation"] = plot_llm_evaluation_comparison(config, evaluation_path, output_dir / "llm_evaluation_comparison.png")
    else:
        print("Bỏ qua biểu đồ đánh giá: không có kết quả evaluate cho lần chạy này.")

    if settings.get("draw_map", True):
        if qa_paths is None:
            raise ValueError("Cần qa_paths để vẽ vị trí listing.")

        paths["locations"] = plot_listing_locations(config, qa_paths, output_dir / "listings_by_analysis_area.png")

    return paths