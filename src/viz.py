#   sinh hình vào figures/
"""Tạo hình KPI và hình tọa độ từ dữ liệu đã xử lý."""

from pathlib import Path
import math

import matplotlib

# Dùng backend không cần giao diện, phù hợp khi chạy pipeline.
matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import pandas as pd

# Dùng cùng nhóm cờ loại listing như file KPI hiện tại.
from src.kpi import LISTING_BAD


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


def plot_price_by_neighbourhood(config, kpi_path, output_path):
    """Vẽ giá trung vị theo neighbourhood tại mốc giá."""

    area = config["kpi"]["area_col"]
    snapshot = str(config["kpi"].get("price_snapshot") or max(config["snapshots"]))
    settings = config.get("viz", {})

    min_n = int(settings.get("min_price_listings", 10))
    max_n = int(settings.get("max_price_areas", 10))

    df = read_kpi(kpi_path, area, ["median_price", "n_price_valid"])
    df = df.loc[df["snapshot_date"].eq(snapshot)].copy()

    require_data(df, f"Không có KPI giá cho snapshot {snapshot}.")

    total = len(df)

    # Chỉ giữ khu vực có đủ số giá hợp lệ.
    df = df.loc[df["n_price_valid"].ge(min_n) & df["median_price"].ge(0)].copy()
    eligible = len(df)

    require_data(df, f"Không có khu giá nào đạt n >= {min_n}; kiểm tra viz.min_price_listings.")

    # Chọn các khu có mẫu lớn nhất, sau đó sắp xếp thanh theo giá.
    df = df.sort_values(["n_price_valid", area], ascending=[False, True]).head(max_n)
    df = df.sort_values(["median_price", area], ascending=[True, True])

    fig, ax = plt.subplots(figsize=(10, max(4.5, len(df) * 0.55 + 1.8)))

    labels = [f"{name} (n={int(n)})" for name, n in zip(df[area], df["n_price_valid"])]

    bars = ax.barh(labels, df["median_price"], color="#287C91")
    ax.bar_label(bars, fmt="%.2f", padding=3, fontsize=8)

    ax.set_xlim(left=0, right=max(float(df["median_price"].max()) * 1.18, 1))
    ax.set_xlabel(f"Giá niêm yết trung vị ({config['currency']}/đêm)")
    ax.set_ylabel("Neighbourhood")
    ax.set_title(f"Giá trung vị theo neighbourhood — {snapshot}")

    caption = (
        f"Nguồn: Inside Airbnb; mẫu được phân công. "
        f"Chọn tối đa {max_n} khu có n giá lớn nhất; "
        f"n >= {min_n}: {eligible}/{total} khu. "
        f"n là số giá dùng tính KPI."
    )

    return save_figure(fig, output_path, caption)


def plot_reviews_30d_over_time(config, kpi_path, output_path):
    """Vẽ số review trung bình trong 30 ngày qua các snapshot."""

    area = config["kpi"]["area_col"]
    snapshots = sorted(str(day) for day in config["snapshots"])
    settings = config.get("viz", {})

    min_n = int(settings.get("min_trend_listings", 10))
    max_n = int(settings.get("max_trend_areas", 4))

    # Đọc KPI review trung bình và số listing theo khu vực.
    df = read_kpi(kpi_path, area, ["avg_reviews_30d", "n_listings"])
    df = df.loc[df["snapshot_date"].isin(snapshots)].copy()

    require_data(df, "Không có KPI review cho các snapshot trong config.")

    invalid = df["avg_reviews_30d"].notna() & df["avg_reviews_30d"].lt(0)

    if invalid.any():
        raise ValueError("avg_reviews_30d không được âm.")

    all_areas = df[area].nunique()

    # Giữ khu có đủ số listing và có KPI review hợp lệ.
    df = df.loc[df["n_listings"].ge(min_n) & df["avg_reviews_30d"].notna()].copy()

    stats = df.groupby(area).agg(
        n_snapshots=("snapshot_date", "nunique"),
        n_min=("n_listings", "min"),
    )

    # Chỉ chọn khu có đủ cả các mốc trong config.
    stats = stats.loc[stats["n_snapshots"].eq(len(snapshots))].reset_index()
    eligible = len(stats)

    require_data(stats, f"Không có khu đủ {len(snapshots)} mốc với n >= {min_n}.")

    # Chọn theo cỡ mẫu, không chọn theo số review cao nhất.
    stats = stats.sort_values(["n_min", area], ascending=[False, True]).head(max_n)

    fig, ax = plt.subplots(figsize=(10, 5.5))
    dates = pd.to_datetime(snapshots)

    for name, _, n_min in stats.itertuples(index=False, name=None):
        values = df.loc[df[area].eq(name)].set_index("snapshot_date").reindex(snapshots)

        ax.plot(dates, values["avg_reviews_30d"], marker="o", linewidth=2, label=f"{name} (n≥{int(n_min)})")

    ax.set_xticks(dates, snapshots, rotation=20)
    ax.set_ylim(bottom=0)

    ax.set_xlabel("Snapshot")
    ax.set_ylabel("Số review trung bình 30 ngày / listing")
    ax.set_title("Số review trung bình 30 ngày qua các snapshot")
    ax.legend(title="Neighbourhood; n là số listing", fontsize=8, title_fontsize=9)
    ax.grid(axis="y", alpha=0.25)

    caption = (
        f"Nguồn: Inside Airbnb; mẫu listing được phân công. "
        f"Chọn tối đa {max_n} khu theo n nhỏ nhất qua các mốc; "
        f"đủ điều kiện: {eligible}/{all_areas}. "
        f"n là số listing sau QA."
    )

    return save_figure(fig, output_path, caption)


def plot_llm_by_neighbourhood(config, kpi_path, output_path):
    """Vẽ tỷ lệ review tiêu cực và tỷ lệ review chê vệ sinh."""

    area = config["kpi"]["area_col"]
    snapshot = str(config["kpi"].get("llm_snapshot") or max(config["snapshots"]))
    settings = config.get("viz", {})

    min_n = int(settings.get("min_llm_reviews", 10))
    max_n = int(settings.get("max_llm_areas", 8))

    cols = ["n_llm_success", "pct_negative", "pct_negative_cleanliness"]
    df = read_kpi(kpi_path, area, cols)

    df = df.loc[df["snapshot_date"].eq(snapshot)].copy()

    require_data(df, f"Không có KPI LLM cho snapshot {snapshot}.")

    total = len(df)

    for col in ["pct_negative", "pct_negative_cleanliness"]:
        if (df[col].notna() & ~df[col].between(0, 100)).any():
            raise ValueError(f"{col} phải nằm trong khoảng 0–100%.")

    df = df.loc[
        df["n_llm_success"].ge(min_n)
        & df["pct_negative"].notna()
        & df["pct_negative_cleanliness"].notna()
    ].copy()

    eligible = len(df)

    require_data(df, f"Không có khu LLM nào đạt n >= {min_n}; kiểm tra viz.min_llm_reviews.")

    # Chọn khu theo cỡ mẫu, không chọn theo tỷ lệ tiêu cực.
    df = df.sort_values(["n_llm_success", area], ascending=[False, True]).head(max_n)
    df = df.sort_values(["n_llm_success", area], ascending=[True, True])

    labels = [f"{name} (n={int(n)})" for name, n in zip(df[area], df["n_llm_success"])]

    fig, axes = plt.subplots(
        1, 2, figsize=(13, max(4.5, len(df) * 0.55 + 1.8)), sharey=True
    )

    charts = [
        (axes[0], "pct_negative", "Cảm xúc tiêu cực", "#B75B4C"),
        (axes[1], "pct_negative_cleanliness", "Chê vệ sinh", "#D8954E"),
    ]

    for ax, col, title, color in charts:
        bars = ax.barh(labels, df[col], color=color)

        ax.bar_label(bars, fmt="%.1f%%", padding=3, fontsize=8)
        ax.set_xlim(0, 110)
        ax.set_xlabel("Tỷ lệ review được dùng (%)")
        ax.set_title(title)

    axes[0].set_ylabel("Neighbourhood")
    fig.suptitle(f"Phản hồi trong mẫu review LLM — {snapshot}")

    caption = (
        f"Nguồn: Inside Airbnb và kết quả LLM; "
        f"chọn tối đa {max_n} khu theo n; n >= {min_n}: {eligible}/{total} khu. "
        f"n là số review dùng trong KPI; hai tỷ lệ có thể chồng lấn."
    )

    return save_figure(fig, output_path, caption)


def plot_listing_locations(config, qa_paths, output_path):
    """Vẽ vị trí listing và tám hình chữ nhật vùng phân tích."""

    settings = config.get("viz", {})

    snapshot = str(
        settings.get("map_snapshot")
        or config["kpi"].get("price_snapshot")
        or max(config["snapshots"])
    )

    area_col = config["kpi"].get("analysis_area_col", "analysis_area")

    try:
        listing_path = qa_paths[snapshot]["listings"]
    except KeyError as error:
        raise ValueError(f"Không tìm thấy listings sau QA cho {snapshot}.") from error

    cols = ["id", "latitude", "longitude", area_col] + LISTING_BAD
    listings = read_table(listing_path, cols)

    # Áp dụng cùng nhóm cờ loại listing như KPI hiện tại.
    keep = pd.Series(True, index=listings.index)

    for col in LISTING_BAD:
        flag = listings[col].astype("string").fillna("").str.strip().str.lower()

        if not flag.isin(["true", "false"]).all():
            raise ValueError(f"Cờ QA {col} không hợp lệ.")

        keep &= flag.eq("false")

    listings = listings.loc[keep].copy()

    listings["latitude"] = pd.to_numeric(listings["latitude"], errors="coerce")
    listings["longitude"] = pd.to_numeric(listings["longitude"], errors="coerce")
    listings[area_col] = listings[area_col].astype("string").str.strip().str.upper()

    listings = listings.dropna(subset=["latitude", "longitude", area_col])
    listings = listings.loc[listings["latitude"].between(-90, 90) & listings["longitude"].between(-180, 180)]

    require_data(listings, f"Không có tọa độ listing hợp lệ ở {snapshot}.")

    box_cols = ["city", "analysis_area", "lon_min", "lat_min", "lon_max", "lat_max"]
    boxes = read_table(config["inputs"]["analysis_areas"], box_cols)

    city = str(config["assignment"].get("area_city", config["city"]))

    boxes = boxes.loc[
        boxes["city"].astype("string").str.strip().str.casefold().eq(city.casefold())
    ].copy()

    boxes["analysis_area"] = boxes["analysis_area"].astype("string").str.strip().str.upper()

    for col in ["lon_min", "lat_min", "lon_max", "lat_max"]:
        boxes[col] = pd.to_numeric(boxes[col], errors="coerce")

    if boxes.empty or boxes[box_cols[2:]].isna().any().any() or boxes["analysis_area"].duplicated().any():
        raise ValueError("Dữ liệu hình chữ nhật vùng bị thiếu hoặc trùng.")

    if (boxes["lon_min"].ge(boxes["lon_max"]) | boxes["lat_min"].ge(boxes["lat_max"])).any():
        raise ValueError("Tọa độ min/max của vùng không hợp lệ.")

    known = set(boxes["analysis_area"])

    if not set(listings[area_col]).issubset(known):
        raise ValueError("Có analysis_area trong listings không có trong bảng vùng.")

    fig, ax = plt.subplots(figsize=(10, 8))

    # Vẽ đường bao của các vùng hình chữ nhật.
    for row in boxes.itertuples(index=False):
        ax.add_patch(
            Rectangle(
                (row.lon_min, row.lat_min), row.lon_max - row.lon_min, row.lat_max - row.lat_min,
                fill=False, edgecolor="#777777", linewidth=0.8,
            )
        )

        ax.text(
            (row.lon_min + row.lon_max) / 2, (row.lat_min + row.lat_max) / 2,
            row.analysis_area, fontsize=8, color="#555555", ha="center",
        )

    # Mỗi màu tương ứng một analysis_area.
    for name, group in listings.groupby(area_col, sort=True):
        ax.scatter(group["longitude"], group["latitude"], s=13, alpha=0.65, label=f"{name} (n={len(group)})")

    ax.autoscale_view()

    # Điều chỉnh tương đối thang kinh độ/vĩ độ theo vĩ độ trung bình.
    ax.set_aspect(1 / math.cos(math.radians(float(listings["latitude"].mean()))), adjustable="box")

    ax.set_xlabel("Kinh độ")
    ax.set_ylabel("Vĩ độ")
    ax.set_title(f"Vị trí listing theo vùng phân tích — {snapshot}")
    ax.legend(title="Vùng được giao", fontsize=8, title_fontsize=9, loc="best")

    caption = (
        f"Nguồn: Inside Airbnb và sheet Vùng; {len(listings)} listing sau QA. "
        f"A01–A08 là vùng phân tích, không phải ranh giới hành chính."
    )

    return save_figure(fig, output_path, caption)


def run_viz(config, kpi_paths, qa_paths=None):
    """Đọc KPI, tạo hình vào figures và trả dict đường dẫn."""

    output_dir = Path(config["paths"]["figures"])
    output_dir.mkdir(parents=True, exist_ok=True)

    settings = config.get("viz", {})

    for key in [
        "min_price_listings",
        "max_price_areas",
        "min_trend_listings",
        "max_trend_areas",
        "min_llm_reviews",
        "max_llm_areas",
    ]:
        if key in settings and int(settings[key]) <= 0:
            raise ValueError(f"viz.{key} phải là số dương.")

    for key in ["price", "listings_calendar", "llm"]:
        if key not in kpi_paths:
            raise ValueError(f"kpi_paths thiếu khóa {key}.")

    paths = {}

    paths["price"] = plot_price_by_neighbourhood(
        config, kpi_paths["price"], output_dir / "price_by_neighbourhood.png"
    )

    paths["reviews_30d"] = plot_reviews_30d_over_time(
    config, kpi_paths["listings_calendar"], output_dir / "reviews_30d_over_time.png"
)

    paths["llm"] = plot_llm_by_neighbourhood(
        config, kpi_paths["llm"], output_dir / "llm_by_neighbourhood.png"
    )

    if settings.get("draw_map", True):
        if qa_paths is None:
            raise ValueError("Cần qa_paths để vẽ vị trí listing.")

        paths["locations"] = plot_listing_locations(
            config, qa_paths, output_dir / "listings_by_analysis_area.png"
        )

    return paths