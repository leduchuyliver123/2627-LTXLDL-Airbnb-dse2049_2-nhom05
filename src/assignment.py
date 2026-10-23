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


_COLUMNS = {
    "listing_ids": ["Lớp", "Nhóm", "Mã dữ liệu", "listing_id", "analysis_area"],
    "review_ids": ["Lớp", "Nhóm", "Mã dữ liệu", "review_id", "listing_id", "Mẫu LLM", "Nhãn tay"],}

def prepare_assignment(config):
    """Trích xuất, kiểm tra rồi lưu hai CSV phân công."""
    excel_path = config["inputs"]["assignment_excel"]
    targets = {name: config["inputs"][name] for name in _COLUMNS}
    assignment = config["assignment"]

    if not excel_path.is_file():
        raise FileNotFoundError(f"Assignment workbook not found: {excel_path}")

    if excel_path in targets.values() or len(set(targets.values())) != 2:
        raise ValueError("Workbook and assignment CSVs must have distinct paths.")

    sheet_names = {
        "listing_ids": assignment.get("listing_sheet", "Listing"),
        "review_ids": assignment.get("review_sheet", "Review"),}

    print(f"Reading assignment workbook: {excel_path.name}", flush=True)
    frames = {}

    try:
        with pd.ExcelFile(excel_path, engine="openpyxl") as book:
            for name, columns in _COLUMNS.items():
                print(f"Reading sheet: {sheet_names[name]}", flush=True)
                frames[name] = _select_assignment(book, sheet_names[name], columns, assignment)

    except ImportError as error:
        raise ValueError("Reading XLSX requires openpyxl. Install requirements.txt.") from error

    except BadZipFile as error:
        raise ValueError(f"Invalid or damaged XLSX workbook: {excel_path}") from error

    staged = {}

    try:
        # Ghi ra tệp tạm cùng thư mục với từng CSV đầu ra.
        for name, target in targets.items():
            target.parent.mkdir(parents=True, exist_ok=True)
            # file tạm
            descriptor, temp_name = mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
            os.close(descriptor)

            staged[name] = Path(temp_name)
            frames[name].to_csv(staged[name], index=False, encoding="utf-8-sig")

        # Dùng lại toàn bộ kiểm tra phân công đã viết.
        staged_config = {**config, "inputs": {**config["inputs"], **staged}}
        assigned = load_assignment(staged_config)

        # Chỉ thay CSV đầu ra sau khi cả hai bảng đã hợp lệ.
        for name, temp_path in staged.items():
            temp_path.replace(targets[name])
    # dọn file tạm
    finally:
        for temp_path in staged.values():
            temp_path.unlink(missing_ok=True)

    print("Assignment CSVs created and validated.", flush=True)
    return assigned