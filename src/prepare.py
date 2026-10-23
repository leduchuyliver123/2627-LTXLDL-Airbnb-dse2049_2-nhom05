import json
from pathlib import Path

import pandas as pd


_TABLES = ("listings", "calendar", "reviews")


def _check_table(frame, required_columns, snapshot, label):
    """Kiểm tra cấu trúc và ngày snapshot."""
    missing = set(required_columns) - set(frame.columns)

    if missing:
        raise ValueError(f"{label}: missing columns {sorted(missing)}")

    if not frame["snapshot_date"].eq(snapshot).all():
        raise ValueError(f"{label}: inconsistent snapshot_date values.")


def _read_table(path, required_columns, snapshot):
    frame = pd.read_csv(path, dtype="string", keep_default_na=False, encoding="utf-8-sig")
    _check_table(frame, required_columns, snapshot, path.name)
    return frame


def _write_sample(frame, path):
    """Ghi mẫu qua tệp tạm để tránh công bố tệp đang ghi dở."""
    partial = path.with_name(path.name + ".part")
    frame.to_csv(partial, index=False, encoding="utf-8-sig")
    partial.replace(path)


def prepare_samples(config, filtered_paths):
    """Tạo bộ mẫu phát triển từ dữ liệu đã lọc theo ID."""

    settings = config.get("prepare", {})
    snapshot = str(settings.get("snapshot") or max(config["snapshots"]))
    review_count = int(settings.get("review_count", 50))
    calendar_days = int(settings.get("calendar_days", 7))
    seed = int(config.get("seed", 42))
    chunksize = int(config.get("download", {}).get("chunksize", 100000))

    if snapshot not in config["snapshots"]:
        raise ValueError("prepare.snapshot is not among the configured snapshots.")

    if min(review_count, calendar_days, chunksize) <= 0:
        raise ValueError("Sample sizes and chunksize must be greater than zero.")

    sources = {table: Path(filtered_paths[snapshot][table]) for table in _TABLES}

    listings = _read_table(
        sources["listings"],
        {"id", "snapshot_date", "analysis_area"},
        snapshot
    )

    reviews = _read_table(
        sources["reviews"],
        {"id", "listing_id", "date", "comments", "snapshot_date",
        "analysis_area", "llm_sample", "manual_sample"},
        snapshot
    )

    # Chọn review có listing xuất hiện trong cùng snapshot.
    available_listing_ids = set(listings["id"])
    eligible = reviews.loc[
        reviews["llm_sample"].eq("x")
        & reviews["listing_id"].isin(available_listing_ids)
    ]

    candidate_ids = eligible["id"].drop_duplicates()

    if candidate_ids.empty:
        raise ValueError("No LLM sample reviews can be linked to listings in this snapshot.")

    chosen_ids = set(
        candidate_ids.sample(n=min(review_count, len(candidate_ids)), random_state=seed)
    )

    # Giữ các dòng trùng của ID đã chọn để QA có thể kiểm tra.
    review_sample = reviews.loc[reviews["id"].isin(chosen_ids)].copy()
    listing_ids = set(review_sample["listing_id"])
    listing_sample = listings.loc[listings["id"].isin(listing_ids)].copy()

    calendar_parts = []
    calendar_source_rows = 0
    calendar_required = {"listing_id", "date", "snapshot_date", "analysis_area"}

    with pd.read_csv(
        sources["calendar"], dtype="string", keep_default_na=False,
        encoding="utf-8-sig", chunksize=chunksize
    ) as reader:
        for chunk in reader:
            _check_table(chunk, calendar_required, snapshot, "calendar")
            calendar_source_rows += len(chunk)
            selected = chunk.loc[chunk["listing_id"].isin(listing_ids)].copy()

            if not selected.empty:
                calendar_parts.append(selected)

    if not calendar_parts:
        raise ValueError("No calendar rows found for the sample listings.")

    calendar = pd.concat(calendar_parts, ignore_index=True)

    if not listing_ids <= set(calendar["listing_id"]):
        raise ValueError("Some sample listings have no calendar rows.")

    # Chọn các ngày phân biệt, nhưng giữ nguyên dòng trùng trong ngày được chọn.
    distinct_days = (
        calendar[["listing_id", "date"]]
        .drop_duplicates()
        .sort_values(["listing_id", "date"])
    )
    chosen_days = distinct_days.groupby("listing_id", sort=False).head(calendar_days)

    calendar_sample = calendar.merge(
        chosen_days, on=["listing_id", "date"], how="inner", validate="many_to_one"
    )

    samples = {
        "listings": listing_sample,
        "calendar": calendar_sample,
        "reviews": review_sample,
    }

    sample_dir = config["paths"]["samples"]
    sample_dir.mkdir(parents=True, exist_ok=True)

    metadata = {
        "snapshot": snapshot,
        "seed": seed,
        "selected_review_ids": len(chosen_ids),
        "selected_listing_ids": len(listing_ids),
        "calendar_days_per_listing": calendar_days,
        "source_rows": {
            "listings": len(listings),
            "calendar": calendar_source_rows,
            "reviews": len(reviews),
        },
        "files": {},
    }

    for table, frame in samples.items():
        destination = sample_dir / f"{table}_sample.csv"
        _write_sample(frame, destination)

        metadata["files"][table] = {
            "path": str(destination),
            "rows": len(frame),
            "columns": list(frame.columns),
        }

    manifest_path = sample_dir / "sample_manifest.json"
    metadata["manifest_path"] = str(manifest_path)

    manifest_path.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return metadata