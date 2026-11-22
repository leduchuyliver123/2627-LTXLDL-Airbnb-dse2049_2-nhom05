import csv
import gzip
import json
import zlib
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
# Đọc file CSV chứa danh sách phân công , kiểm tra tính hợp lệ
def _read_assignment_table(path, required_columns, assignment):
    """Đọc CSV phân công và kiểm tra toàn bộ dòng đúng nhóm."""
    frame = pd.read_csv(path,encoding="utf-8-sig",dtype="string",keep_default_na=False)

    frame.columns = frame.columns.str.strip()

    missing_columns = set(required_columns) - set(frame.columns)
    if missing_columns:
        raise ValueError(
            f"{path.name}: missing columns "
            f"{sorted(missing_columns)}")

    if frame.empty:
        raise ValueError(f"{path.name}: empty assignment file.")

    for column in required_columns:
        frame[column] = frame[column].str.strip()
    # Kiểm tra chuẩn mã lớp với file config chuaw
    checks = {
        "class": frame["Lớp"].eq(assignment["class_name"]),
        "group": pd.to_numeric( frame["Nhóm"], errors="coerce").eq(int(assignment["group"])),
        "data_code": frame["Mã dữ liệu"].eq( assignment["data_code"])}

    for field, valid_rows in checks.items():
        if not valid_rows.all():
            invalid_count = int((~valid_rows).sum())
            raise ValueError(
                f"{path.name}: {invalid_count} rows "
                f"have an incorrect {field}.")

    return frame

# Xem cột ids chuẩn dạng ch
def _validate_ids(frame, column, unique=True):
    """Kiểm tra ID có nội dung hợp lệ, không chuyển ID sang số."""
    valid_ids = frame[column].str.fullmatch(r"[0-9]+",na=False,)

    if not valid_ids.all():
        raise ValueError(f"Column {column}: empty or invalid IDs.")

    if unique and frame[column].duplicated().any():
        raise ValueError(f"Column {column}: duplicate assigned IDs.")

# check đúng số lượng phân công ch 
def _check_count(name, actual, expected):
    if actual != expected:
        raise ValueError(
            f"Unexpected {name} count: "
            f"{actual}; expected {expected}.")

# Check giá trị valid cho cột gán nhãn
def _sample_mask(frame, column):
    """Cột chọn mẫu chỉ chấp nhận x hoặc ô trống."""
    flags = frame[column].str.lower()

    if not flags.isin(["", "x"]).all():
        raise ValueError(f"Column {column}: only 'x' or blank is allowed.")

    return flags.eq("x")

# Kiểm tra file phân công có lỗi gì ko 
def load_assignment(config):
    """Trả về bảng phân công và các tập ID đã kiểm tra."""
    assignment = config["assignment"]

    listing_columns = ["Lớp","Nhóm","Mã dữ liệu","listing_id",  "analysis_area",]

    review_columns = ["Lớp","Nhóm", "Mã dữ liệu","review_id", "listing_id","Mẫu LLM","Nhãn tay",]

    listings = _read_assignment_table(config["inputs"]["listing_ids"],listing_columns, assignment)
    reviews = _read_assignment_table(config["inputs"]["review_ids"],review_columns,assignment,)

    _validate_ids(listings, "listing_id")
    _validate_ids(reviews, "review_id")

    # Một listing có thể có nhiều review.
    _validate_ids(reviews, "listing_id", unique=False)

    if listings["analysis_area"].eq("").any():
        raise ValueError("Some assigned listings have no analysis_area.")

    _check_count("assigned listings",len(listings), assignment["expected_listings"],)

    _check_count( "assigned reviews",len(reviews), assignment["expected_reviews"],)

    listing_ids = set(listings["listing_id"])
    review_ids = set(reviews["review_id"])
    # Check xem có review nào có listings_id nằm ngoài id listing dc giao k
    unknown_listing_ids = ( set(reviews["listing_id"]) - listing_ids)

    if unknown_listing_ids:
        raise ValueError(
            "Some assigned reviews refer to listings "
            "outside the assignment.")

    # Lấy set id listing cho phần review để dùng LLM và nhãn tay
    llm_mask = _sample_mask(reviews, "Mẫu LLM")
    manual_mask = _sample_mask(reviews, "Nhãn tay")

    llm_ids = set(reviews.loc[llm_mask, "review_id"])
    manual_ids = set(reviews.loc[manual_mask, "review_id"])

    _check_count("LLM sample", len(llm_ids),config["llm"]["sample_size"],)

    _check_count( "manual sample", len(manual_ids),config["llm"]["manual_sample_size"],)

    if not manual_ids <= llm_ids:
        raise ValueError("The manual sample must be a subset of the LLM sample.")

    return {
        "listing_assignment": listings,
        "review_assignment": reviews,
        "listing_ids": listing_ids, #set
        "review_ids": review_ids, #set
        "llm_ids": llm_ids, # set id  
        "manual_ids": manual_ids, # set id
        }




def _make_session(retries):
    """Tạo kết nối HTTP với số lần thử lại có giới hạn."""
    retry_policy = Retry(
        total=retries, connect=retries, read=retries, backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],       # Các mã lỗi http kích hoạt việc thử lại
        allowed_methods=frozenset(["GET"]), raise_on_status=False,)   # Chỉ thử lại vs phương thức GET, nếu đủ số retries vẫn ko được thì trả về KQ lỗi 

    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry_policy))  # gắn luật retries vào session
    session.headers.update({"Accept-Encoding": "identity"}) # Yêu cầu gửi dữ liệu gốc k mã hóa
    return session


def validate_csv_gzip(path, required_columns):
    """Kiểm tra header và tính toàn vẹn của gzip."""
    path = Path(path)
    # Kiểm tra kích thước file
    if path.stat().st_size == 0:
        raise ValueError("Empty gzip file.")

    with gzip.open(path, mode="rt", encoding="utf-8-sig", newline="") as stream:
        columns = next(csv.reader(stream), None) # Đọc dòng đầu tiên của file

        if not columns:
            raise ValueError("Missing CSV header.")

        missing_columns = set(required_columns) - set(columns)
        if missing_columns:
            raise ValueError(f"Missing source columns: {sorted(missing_columns)}")

        # Bắt buộc file phải giải nén để xem trong quá trình này có lỗi gì k 
        while stream.read(1024 * 1024):
            pass

    return columns

_RAW_COLUMNS = {
    "listings": {"id"},
    "calendar": {"listing_id", "date"},
    "reviews": {"id", "listing_id", "date", "comments"}}
# Lỗi khi tải 
_RAW_FILE_ERRORS = (OSError, EOFError, UnicodeError, csv.Error, zlib.error, ValueError)
_DOWNLOAD_ERRORS = (requests.exceptions.RequestException,) + _RAW_FILE_ERRORS

def download_file(session, url, destination, required_columns, timeout, force=False): # force là --force = True khi muốn bắt buộc tải mới
    """Dùng tệp hợp lệ có sẵn hoặc tải và kiểm tra tệp mới."""
    # Check xem destination có chưa , chưa thì tạo thư mục chứa 
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    cache_error = None

    if destination.is_file() and not force:
        try:
            columns = validate_csv_gzip(destination, required_columns) # Đọc columns của file

            return {"status": "cached", "bytes": destination.stat().st_size,
                "columns": columns, "cache_error": None,}

        except _RAW_FILE_ERRORS as error:
            cache_error = f"{type(error).__name__}: {error}"
            print("Existing file failed validation; downloading again.", flush=True)
    # Tạo file tạm thay vì tải thẳng vào file chính
    partial = destination.with_name(destination.name + ".part")

    with session.get(url, stream=True, timeout=timeout) as response: # stream =True giúp tải từng phần tránh tràn ram
        response.raise_for_status() # check server cho tải k 

        with partial.open("wb") as stream:
            for block in response.iter_content(chunk_size=1024 * 1024): # mỗi lần viết  1 mb 
                if block:
                    stream.write(block)

    # Chỉ thay thế tệp chính khi bản file tạm đã hợp lệ.
    columns = validate_csv_gzip(partial, required_columns)
    partial.replace(destination)

    return {
        "status": "downloaded", "bytes": destination.stat().st_size,
        "columns": columns, "cache_error": cache_error}

# Hàm tải snapshot 
def download_snapshots(config, force=False):
    """Tải/kiểm tra dữ liệu nguồn và ghi manifest."""
    settings = config.get("download", {})
    timeout = (settings.get("connect_timeout", 15), settings.get("read_timeout", 120))
    retries = settings.get("retries", 2)
    records = []

    with _make_session(retries) as session:
        for snapshot in config["snapshots"]:
            for table, required_columns in _RAW_COLUMNS.items():  # tải 3 file listing,calendar , review mỗi snapshot
                url = (
                    f"https://data.insideairbnb.com/{config['data_root'].strip('/')}/"
                    f"{snapshot}/data/{table}.csv.gz")
                
                destination = config["paths"]["raw"] / snapshot / f"{table}.csv.gz"

                record = {
                    "snapshot": snapshot, "table": table, "url": url,
                    "path": str(destination), "status": "failed",
                    "bytes": None, "columns": None, "cache_error": None,
                    "http_status": None, "error": None,}

                print(f"{snapshot} {table}: checking/downloading...", flush=True)

                try:
                    result = download_file(session, url, destination, required_columns, timeout, force=force)
                    record.update(result)
                    
                    print(f"  {record['status']}: {record['bytes']} bytes", flush=True)

                except _DOWNLOAD_ERRORS as error:
                    response = getattr(error, "response", None)
                    record["http_status"] = getattr(response, "status_code", None)
                    record["error"] = f"{type(error).__name__}: {error}"
                    print(f"  FAILED: {type(error).__name__}", flush=True)

                records.append(record)
    # ghi lại kết quả tải vào trong thư mục report 
    manifest = {
        "city": config["city"],
        "data_root": config["data_root"],
        "checked_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "validation": "gzip_crc_and_header",
        "files": records,}

    manifest_path = config["paths"]["reports"] / "download_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    return records

def ensure_neighbourhoods_geojson(config, snapshot):
    """Đọc GeoJSON đã tải hoặc tải ranh giới neighbourhood của snapshot."""

    settings = config.get("download", {})

    timeout = (settings.get("connect_timeout", 15),settings.get("read_timeout", 120),)
    retries = settings.get("retries", 2)

    destination = (Path(config["paths"]["raw"]) / snapshot/ "neighbourhoods.geojson")

    destination.parent.mkdir(parents=True, exist_ok=True)

    def validate_geojson(path):
        """Kiểm tra cấu trúc cơ bản của GeoJSON."""

        with path.open(encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, dict):
            raise ValueError(f"GeoJSON không hợp lệ: {path}")

        if data.get("type") != "FeatureCollection":
            raise ValueError(f"GeoJSON không phải FeatureCollection: {path}")

        features = data.get("features")

        if not isinstance(features, list) or not features:
            raise ValueError(f"GeoJSON không có danh sách features: {path}")

        return data

    # Nếu file đã tồn tại và hợp lệ thì sử dụng lại.
    if destination.is_file():
        try:
            validate_geojson(destination)
            print(f"GeoJSON cache: {destination}", flush=True)
            return destination
        except (OSError, UnicodeError, ValueError):
            print(f"GeoJSON đã lưu không hợp lệ, tải lại: {destination}",flush=True)

    url = (
        f"https://data.insideairbnb.com/"
        f"{config['data_root'].strip('/')}/"
        f"{snapshot}/visualisations/neighbourhoods.geojson")

    partial = destination.with_name(destination.name + ".part")

    print(f"Đang tải GeoJSON: {url}", flush=True)

    try:
        with _make_session(retries) as session:
            with session.get(url, timeout=timeout) as response:
                response.raise_for_status()
                partial.write_bytes(response.content)

        # Chỉ thay file chính sau khi kiểm tra file tải về.
        validate_geojson(partial)
        partial.replace(destination)

    except requests.exceptions.RequestException as error:
        raise ValueError(f"Không tải được GeoJSON từ {url}: {error}") from error

    finally:
        if partial.exists():
            partial.unlink()

    print(f"Đã lưu GeoJSON: {destination}", flush=True)
    return destination

def filter_file(config, item, assigned, chunksize):
    """Lọc một tệp nguồn theo ID nhóm, giữ nguyên các dòng trùng."""
    table = item["table"]
    snapshot = item["snapshot"]
    source = Path(item["path"])

    key = "listing_id" if table == "calendar" else "id"
    allowed_ids = assigned["review_ids"] if table == "reviews" else assigned["listing_ids"]
    key_columns = ["listing_id", "date"] if table == "calendar" else ["id"]

    listing_table = assigned["listing_assignment"]
    review_table = assigned["review_assignment"]

    listing_area = listing_table.set_index("listing_id")["analysis_area"].to_dict()
    review_listing = review_table.set_index("review_id")["listing_id"].to_dict()

    source_columns = list(item["columns"])
    extra_columns = ["snapshot_date", "analysis_area"]

    if table == "reviews":
        extra_columns += ["llm_sample", "manual_sample"]
    # Check xem có sẵn cột trùng tên k
    collisions = set(source_columns) & set(extra_columns)
    if collisions:
        raise ValueError(f"Metadata columns already exist in source: {sorted(collisions)}")

    output_columns = source_columns + extra_columns
    destination = config["paths"]["raw"] / snapshot / f"{table}_filtered.csv.gz"
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".part")

    source_rows = 0
    kept_rows = 0
    duplicate_keys = 0
    seen_ids = set()
    seen_keys = set()

    with gzip.open(partial, mode="wt", encoding="utf-8-sig", newline="") as output:
        # Luôn có header, kể cả khi không tìm được dòng phù hợp.
        pd.DataFrame(columns=output_columns).to_csv(output, index=False)

        with pd.read_csv(source, compression="gzip", dtype="string",keep_default_na=False, chunksize=chunksize) as reader:
            for chunk in reader:
                source_rows += len(chunk)
                chunk[key] = chunk[key].str.strip()
                selected = chunk.loc[chunk[key].isin(allowed_ids)].copy()

                if selected.empty:
                    continue

                if table == "reviews":
                    selected["listing_id"] = selected["listing_id"].str.strip()
                    expected_listing = selected["id"].map(review_listing)
                    # check xem có bị lệch listing_id ko
                    if not selected["listing_id"].eq(expected_listing).all():
                        raise ValueError("Some reviews have listing_id values inconsistent with the assignment.")
                    # Đánh dấu nhãn dc phân công llm và manual
                    selected["llm_sample"] = selected["id"].isin(assigned["llm_ids"]).map({True: "x", False: ""})
                    selected["manual_sample"] = selected["id"].isin(assigned["manual_ids"]).map({True: "x", False: ""})

                listing_column = "id" if table == "listings" else "listing_id"
                selected["analysis_area"] = selected[listing_column].map(listing_area)
                selected["snapshot_date"] = snapshot

                if selected["analysis_area"].isna().any():
                    raise ValueError("Cannot map some listings to analysis_area.")
                # đếm duplicate
                chunk_keys = set(selected[key_columns].itertuples(index=False, name=None))
                duplicate_keys += len(selected) - len(chunk_keys - seen_keys)

                seen_keys.update(chunk_keys)
                seen_ids.update(selected[key])
                kept_rows += len(selected)

                selected.to_csv(output, index=False, header=False, columns=output_columns)

    # Chỉ công bố tệp đầu ra sau khi đọc và ghi xong toàn bộ nguồn.
    partial.replace(destination)
    missing_ids = sorted(allowed_ids - seen_ids)

    return {
        "status": "filtered",
        "source_columns": len(source_columns),
        "output_columns": len(output_columns),
        "source_rows": source_rows,
        "kept_rows": kept_rows,
        "unique_ids": len(seen_ids),
        "unique_keys": len(seen_keys),
        "duplicate_keys": duplicate_keys,
        "missing_ids_count": len(missing_ids),
        "missing_ids": missing_ids,
        "llm_ids_found": len(seen_ids & assigned["llm_ids"]) if table == "reviews" else None,
        "manual_ids_found": len(seen_ids & assigned["manual_ids"]) if table == "reviews" else None,
        "output_path": str(destination),
        "output_bytes": destination.stat().st_size}


def filter_downloads(config, download_results, assigned):
    """Lọc các tệp nguồn đã tải và kiểm tra thành công."""
    if any(item["status"] not in {"cached", "downloaded"} for item in download_results):
        raise ValueError("Download stage contains failed files.")

    chunksize = int(config.get("download", {}).get("chunksize", 100000))
    if chunksize <= 0:
        raise ValueError("chunksize must be greater than zero.")

    records = []

    for item in download_results:
        record = {
            "snapshot": item["snapshot"],
            "table": item["table"],
            "source_path": item["path"],
            "url": item["url"],
            "status": "failed",
            "error": None,}

        print(f"{item['snapshot']} {item['table']}: filtering...", flush=True)

        try:
            result = filter_file(config, item, assigned, chunksize)
            record.update(result)
            assigned_ids = assigned["review_ids"] if item["table"] == "reviews" else assigned["listing_ids"]

            record["assigned_ids_count"] = len(assigned_ids)
            record["present_ids_count"] = result["unique_ids"]
            record["missing_ids_count"] = result["missing_ids_count"]
            if item["table"] == "reviews":
                record["llm_ids_expected"] = len(assigned["llm_ids"])
                record["manual_ids_expected"] = len(assigned["manual_ids"])
            


            print(f"  kept={result['kept_rows']}, missing_ids={result['missing_ids_count']}, "
                f"duplicate_keys={result['duplicate_keys']}",flush=True)

        except _RAW_FILE_ERRORS as error:
            record["error"] = f"{type(error).__name__}: {error}"
            print(f"  FAILED: {type(error).__name__}", flush=True)

        records.append(record)

    report_dir = config["paths"]["reports"]
    report_dir.mkdir(parents=True, exist_ok=True)

    # JSON giữ danh sách ID thiếu để đối chiếu chi tiết.
    manifest_path = report_dir / "filter_manifest.json"
    manifest_path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")

    # CSV chỉ chứa số lượng ID thiếu, tránh một ô chứa quá nhiều ID.
    report_rows = [{key: value for key, value in record.items() if key != "missing_ids"} for record in records]

    pd.DataFrame(report_rows).to_csv(report_dir / "filter_report.csv",
        index=False, encoding="utf-8-sig", na_rep="", float_format="%.0f")

    pairs = [(item["snapshot"], item["table"]) for item in records]
    expected = {(snapshot, table) for snapshot in config["snapshots"] for table in ("listings", "calendar", "reviews")}

    if len(pairs) != len(expected) or set(pairs) != expected:
        raise ValueError("Filter stage must contain exactly three tables per configured snapshot.")

    if any(item["status"] != "filtered" for item in records):
        raise ValueError("Filtering failed. Check reports/filter_manifest.json.")

    for item in records:
        snapshot = item["snapshot"]
        table = item["table"]

        if item["missing_ids_count"]:
            print(f"CẢNH BÁO {snapshot} {table}: thiếu {item['missing_ids_count']} ID được phân công.")

        if table == "reviews":
            llm_expected = len(assigned["llm_ids"])
            manual_expected = len(assigned["manual_ids"])

            llm_found = item["llm_ids_found"]
            manual_found = item["manual_ids_found"]

            if llm_found != llm_expected:
                print(f"CẢNH BÁO {snapshot}: mẫu LLM tìm thấy {llm_found}/{llm_expected} review.")

            if manual_found != manual_expected:
                print(f"CẢNH BÁO {snapshot}: mẫu nhãn tay tìm thấy {manual_found}/{manual_expected} review.")

        if not Path(item["output_path"]).is_file():
            raise FileNotFoundError(f"Filtered file not found: {item['output_path']}")

    duplicate_files = sum(item["duplicate_keys"] > 0 for item in records)
    print(f"Filtered files containing duplicate keys: {duplicate_files}")

    filtered_paths = {}

    for item in records:
        snapshot = item["snapshot"]
        table = item["table"]
        filtered_paths.setdefault(snapshot, {})[table] = Path(item["output_path"]).resolve()

    return filtered_paths