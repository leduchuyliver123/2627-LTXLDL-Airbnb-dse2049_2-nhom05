from datetime import date
from pathlib import Path

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def resolve_path(value):
    """Chuyển đường dẫn cấu hình thành đường dẫn từ gốc repo."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Configured paths must be non-empty strings.")

    path = Path(value)

    if not path.is_absolute():
        path = PROJECT_ROOT / path

    return path.resolve()


def load_config(config_path):
    """Đọc, kiểm tra và chuẩn hóa cấu hình."""
    config_path = resolve_path(str(config_path))

    if not config_path.is_file():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    try:
        with config_path.open(encoding="utf-8") as stream:
            config = yaml.safe_load(stream)
    except yaml.YAMLError as error:
        raise ValueError(f"Invalid YAML: {error}") from error

    if not isinstance(config, dict):
        raise ValueError("Config must contain a YAML mapping.")

    required_fields = (
        "city",
        "data_root",
        "currency",
        "assignment",
        "snapshots",
        "inputs",
        "paths",)

    for field in required_fields:
        if field not in config:
            raise ValueError(f"Missing config field: {field}")

    required_sections = {
        "assignment": ("class_name", "group", "data_code", "area_sheet", "area_city", "area_ids"),
        "inputs": ("assignment_excel", "listing_ids", "review_ids", "analysis_areas"),
        "paths": ("raw", "processed","samples", "reports", "figures",),}

    for section, fields in required_sections.items():
        if not isinstance(config[section], dict):
            raise ValueError(f"Config section must be a mapping: {section}")

        for field in fields:
            if field not in config[section]:
                raise ValueError(f"Missing config field: {section}.{field}")

    snapshots = config["snapshots"]

    if not isinstance(snapshots, list) or not snapshots:
        raise ValueError("snapshots must be a non-empty list.")

    try:
        snapshots = [ date.fromisoformat(str(day)).isoformat()  for day in snapshots]
    except ValueError as error:
        raise ValueError( "Invalid snapshot date. Use YYYY-MM-DD.") from error

    if len(snapshots) != len(set(snapshots)):
        raise ValueError("Duplicate snapshot dates.")
    config["snapshots"] = snapshots

    snapshot_fields = [
    ("kpi", "price_snapshot"),
    ("kpi", "llm_snapshot"),
    ("viz", "map_snapshot"),
    ("prepare", "snapshot"),
]

    for section, key in snapshot_fields:
        settings = config.setdefault(section, {})

        if not isinstance(settings, dict):
            raise ValueError(f"Config section must be a mapping: {section}")

        value = settings.get(key)

        try:
            selected = max(snapshots) if value is None else date.fromisoformat(str(value)).isoformat()
        except ValueError as error:
            raise ValueError(f"Invalid date for {section}.{key}: {value}") from error

        if selected not in snapshots:
            raise ValueError(f"{section}.{key}={selected} không thuộc danh sách snapshots.")

        settings[key] = selected

    for section in ("inputs", "paths"):
        for name, value in config[section].items():
            config[section][name] = resolve_path(value)

    config["project_root"] = PROJECT_ROOT

    return config