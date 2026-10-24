import os
from pathlib import Path
from tempfile import mkstemp
from zipfile import BadZipFile

import pandas as pd

from src.download import load_assignment



# Tạo mask theo lớp và nhóm
def _select_assignment(book, sheet_name, columns, assignment):
    """Đọc một sheet và chọn đúng lớp, nhóm."""
    # Check xem đúng tên tab chưa 
    if sheet_name not in book.sheet_names:
        raise ValueError(f"Assignment sheet not found: {sheet_name}")
    # usecol các cột nằm trong tham số columns
    frame = book.parse(sheet_name=sheet_name, dtype="string", keep_default_na=False, usecols=lambda name: str(name).strip() in columns) # Trả về dataframe
    frame.columns = frame.columns.str.strip()

    if frame.columns.duplicated().any():
        raise ValueError(f"{sheet_name}: duplicate column names.")

    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError(f"{sheet_name}: missing columns {sorted(missing)}")

    frame = frame.loc[:, columns].copy()

    for column in columns:
        frame[column] = frame[column].str.strip()

    class_mask = frame["Lớp"].eq(assignment["class_name"])
    group_mask = pd.to_numeric(frame["Nhóm"], errors="coerce").eq(int(assignment["group"]))
    selected = frame.loc[class_mask & group_mask].copy()

    if selected.empty:
        raise ValueError(f"{sheet_name}: no rows match the configured class and group.")

    return selected

def _select_areas(book, assignment):
    sheet_name = assignment["area_sheet"]
    columns = ["Thành phố", "analysis_area", "lon_min", "lat_min", "lon_max", "lat_max"]

    if sheet_name not in book.sheet_names:
        raise ValueError(f"Area sheet not found: {sheet_name}")

    frame = book.parse(sheet_name=sheet_name, dtype="string", keep_default_na=False, usecols=lambda name: str(name).strip() in columns)
    frame.columns = frame.columns.str.strip()

    if frame.columns.duplicated().any() or not set(columns) <= set(frame.columns):
        raise ValueError("Area sheet has missing or duplicate columns.")

    frame = frame.loc[:, columns].copy()

    for column in columns:
        frame[column] = frame[column].str.strip()

    city = str(assignment["area_city"]).strip().casefold()
    frame = frame.loc[frame["Thành phố"].str.casefold().eq(city)].copy()
    frame["analysis_area"] = frame["analysis_area"].str.upper()

    expected = [str(value).strip().upper() for value in assignment["area_ids"]]

    if not expected or len(expected) != len(set(expected)):
        raise ValueError("assignment.area_ids must contain unique area codes.")

    if frame["analysis_area"].duplicated().any() or set(frame["analysis_area"]) != set(expected):
        raise ValueError("Area rows do not match assignment.area_ids.")

    for column, limit in (("lon_min", 180), ("lon_max", 180), ("lat_min", 90), ("lat_max", 90)):
        values = pd.to_numeric(frame[column].str.replace(",", ".", regex=False), errors="coerce")

        if values.isna().any() or not values.between(-limit, limit).all():
            raise ValueError(f"Invalid area coordinates: {column}")

        frame[column] = values

    if not (frame["lon_min"].lt(frame["lon_max"]) & frame["lat_min"].lt(frame["lat_max"])).all():
        raise ValueError("Area minimum coordinates must be smaller than maximum coordinates.")

    return frame.rename(columns={"Thành phố": "city"}).sort_values("analysis_area").reset_index(drop=True)

_COLUMNS = {"listing_ids": ["Lớp", "Nhóm", "Mã dữ liệu", "listing_id", "analysis_area"],
        "review_ids": ["Lớp", "Nhóm", "Mã dữ liệu", "review_id", "listing_id", "Mẫu LLM", "Nhãn tay"],}

def prepare_assignment(config):
    """Đọc, kiểm tra và tạo CSV phân công cùng bảng ranh giới vùng."""
    excel_path = config["inputs"]["assignment_excel"]
    targets = {name: config["inputs"][name] for name in _COLUMNS}
    targets["analysis_areas"] = config["inputs"]["analysis_areas"]
    assignment = config["assignment"]

    if not excel_path.is_file():
        raise FileNotFoundError(f"Assignment workbook not found: {excel_path}")

    if excel_path in targets.values() or len(set(targets.values())) != len(targets):
        raise ValueError("Workbook and generated CSVs must have distinct paths.")

    sheet_names = {
        "listing_ids": assignment.get("listing_sheet", "Listing"),
        "review_ids": assignment.get("review_sheet", "Review"),
    }

    frames = {}

    try:
        with pd.ExcelFile(excel_path, engine="openpyxl") as book:
            for name, columns in _COLUMNS.items():
                print(f"Reading sheet: {sheet_names[name]}", flush=True)
                frames[name] = _select_assignment(book, sheet_names[name], columns, assignment)

            frames["analysis_areas"] = _select_areas(book, assignment)
            unknown = set(frames["listing_ids"]["analysis_area"]) - set(frames["analysis_areas"]["analysis_area"])

            if unknown:
                raise ValueError(f"Assigned listings contain unknown areas: {sorted(unknown)}")

    except ImportError as error:
        raise ValueError("Reading XLSX requires openpyxl. Install requirements.txt.") from error
    except BadZipFile as error:
        raise ValueError(f"Invalid or damaged XLSX workbook: {excel_path}") from error

    staged = {}

    try:
        for name, target in targets.items():
            target.parent.mkdir(parents=True, exist_ok=True)
            descriptor, temp_name = mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
            os.close(descriptor)
            staged[name] = Path(temp_name)
            frames[name].to_csv(staged[name], index=False, encoding="utf-8-sig")

        staged_config = {**config, "inputs": {**config["inputs"], **staged}}
        assigned = load_assignment(staged_config)

        for name, temp_path in staged.items():
            temp_path.replace(targets[name])

    finally:
        for temp_path in staged.values():
            temp_path.unlink(missing_ok=True)

    print(f"Assignment CSVs created; analysis areas: {len(frames['analysis_areas'])}", flush=True)
    return assigned