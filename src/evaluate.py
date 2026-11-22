"""Đánh giá LLM và baseline trên cùng tập review có nhãn tay."""

import json
from pathlib import Path

import pandas as pd


SENTIMENTS = ("positive", "mixed", "negative")


def read_csv_strings(path):
    """Đọc CSV và giữ ID dưới dạng chuỗi."""
    path = Path(path)

    if not path.is_file():
        raise FileNotFoundError(f"Không tìm thấy file: {path}")

    return pd.read_csv(path, dtype="string", keep_default_na=False, encoding="utf-8-sig")


def require_columns(df, columns, file_name):
    """Kiểm tra file có đủ các cột cần thiết."""
    missing = set(columns) - set(df.columns)

    if missing:
        raise ValueError(f"{file_name} thiếu cột: {sorted(missing)}")


def validate_ids(df, file_name):
    """Kiểm tra review_id không rỗng và không trùng."""
    df["review_id"] = df["review_id"].str.strip()

    if df["review_id"].eq("").any():
        raise ValueError(f"{file_name} có review_id rỗng.")

    if df["review_id"].duplicated().any():
        duplicates = (df.loc[df["review_id"].duplicated(False), "review_id"].unique().tolist())

        raise ValueError(f"{file_name} có review_id trùng: {duplicates[:10]}")


def parse_aspects(value, allowed_aspects, label):
    """
    Chuyển JSON list thành set.

    [] là đã xác nhận không có aspect.
    Ô rỗng được coi là chưa có dữ liệu.
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label}: ô aspect rỗng Dùng [] nếu đã xác nhận không có aspect.")

    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        raise ValueError(f'{label}: aspect phải là JSON list, ví dụ ["location"].') from error

    if not isinstance(parsed, list):
        raise ValueError(f"{label}: giá trị phải là JSON list.")

    if any(not isinstance(item, str) for item in parsed):
        raise ValueError(f"{label}: mỗi aspect phải là chuỗi.")

    if len(parsed) != len(set(parsed)):
        raise ValueError(f"{label}: có aspect bị lặp.")

    unknown = set(parsed) - set(allowed_aspects)

    if unknown:
        raise ValueError(f"{label}: aspect không hợp lệ: {sorted(unknown)}")

    return set(parsed)


def f1_score(tp, fp, fn):
    """Tính F1; trả 0 nếu mẫu số bằng 0."""
    denominator = 2 * tp + fp + fn

    if denominator == 0:
        return 0.0

    return 2 * tp / denominator
def class_counts(method, task, labels, truth_sets, pred_sets, snapshot):
    """Tính support và lỗi dự đoán cho từng lớp hoặc aspect."""

    if len(truth_sets) != len(pred_sets):
        raise ValueError(f"{task}: số nhãn thật và dự đoán không khớp.")

    rows = []

    for label in labels:
        support = sum(label in values for values in truth_sets)
        predicted = sum(label in values for values in pred_sets)

        tp = sum(label in actual and label in predicted_set for actual, predicted_set in zip(truth_sets, pred_sets))
        fp = predicted - tp
        fn = support - tp

        denominator = 2 * tp + fp + fn

        rows.append({
            "snapshot": snapshot,
            "method": method,
            "task": task,
            "label": label,
            "support": support,
            "predicted_count": predicted,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": tp / predicted if predicted else None,
            "recall": tp / support if support else None,
            "f1": 2 * tp / denominator if denominator else None,
            "n_reviews": len(truth_sets)})

    return rows

def sentiment_metrics(truth, prediction):
    """Tính accuracy và macro F1 trên ba lớp sentiment."""
    total = len(truth)

    if total == 0 or total != len(prediction):
        raise ValueError("Dữ liệu sentiment rỗng hoặc không khớp số dòng.")

    accuracy = sum( actual == predicted for actual, predicted in zip(truth, prediction)) / total

    scores = []

    for label in SENTIMENTS:
        tp = sum( actual == label and predicted == label for actual, predicted in zip(truth, prediction))

        fp = sum( actual != label and predicted == label  for actual, predicted in zip(truth, prediction))

        fn = sum( actual == label and predicted != label  for actual, predicted in zip(truth, prediction))

        scores.append(f1_score(tp, fp, fn))

    return {"accuracy": accuracy, "macro_f1": sum(scores) / len(scores)}


def language_metrics(truth, prediction, languages):
    """Tính accuracy và macro F1 cho ngôn ngữ."""
    total = len(truth)

    if total == 0 or total != len(prediction):
        raise ValueError("Dữ liệu ngôn ngữ rỗng hoặc không khớp số dòng.")

    if not languages:
        raise ValueError("Danh sách mã ngôn ngữ đang rỗng.")

    accuracy = sum(actual == predicted for actual, predicted in zip(truth, prediction)) / total

    scores = []

    for language in languages:
        tp = sum(actual == language and predicted == language  for actual, predicted in zip(truth, prediction))

        fp = sum(actual != language and predicted == language  for actual, predicted in zip(truth, prediction))

        fn = sum(actual == language and predicted != language  for actual, predicted in zip(truth, prediction))

        scores.append(f1_score(tp, fp, fn))

    return {"accuracy": accuracy, "macro_f1": sum(scores) / len(scores)}


def aspect_metrics(truth_sets, prediction_sets, aspects):
    """
    Tính exact-match accuracy, micro F1 và macro F1 cho aspect.
    """
    total = len(truth_sets)

    if total == 0 or total != len(prediction_sets):
        raise ValueError("Dữ liệu aspect rỗng hoặc không khớp số dòng.")

    if not aspects:
        raise ValueError("Danh sách aspect đang rỗng.")

    exact_match = sum(actual == predicted  for actual, predicted in zip(truth_sets, prediction_sets)) / total

    total_tp = 0
    total_fp = 0
    total_fn = 0
    scores = []

    for aspect in aspects:
        tp = sum(aspect in actual and aspect in predicted  for actual, predicted in zip(truth_sets, prediction_sets))

        fp = sum(  aspect not in actual and aspect in predicted   for actual, predicted in zip(truth_sets, prediction_sets))

        fn = sum(aspect in actual and aspect not in predicted  for actual, predicted in zip(truth_sets, prediction_sets))

        total_tp += tp
        total_fp += fp
        total_fn += fn
        scores.append(f1_score(tp, fp, fn))

    return {
        "exact_match_accuracy": exact_match,
        "micro_f1": f1_score(total_tp, total_fp, total_fn),
        "macro_f1": sum(scores) / len(scores)}


def prepare_predictions(path, snapshot, status_column, prefix):
    """Đọc dự đoán của một phương pháp trong một snapshot."""
    df = read_csv_strings(path)

    required = {"snapshot_date", "review_id", "sentiment","aspects_positive", "aspects_negative", "language", status_column}

    require_columns(df, required, str(path))
    df = df.loc[df["snapshot_date"].eq(snapshot)].copy()

    

    validate_ids(df, str(path))

    selected = ["review_id", "sentiment", "aspects_positive","aspects_negative", "language", status_column]

    # Kiểm tra nhãn tay có thuộc tập được chọn theo phân công.
    if prefix == "baseline":
        require_columns(df, {"manual_sample"}, str(path))
        selected.append("manual_sample")

    return df[selected].rename(columns={col: f"{prefix}_{col}" for col in selected if col != "review_id"})


def evaluate_results(config, manual_labels_path, llm_path, baseline_path, snapshot):
    """Đánh giá LLM và baseline trên cùng tập review đủ điều kiện."""
    labels = read_csv_strings(manual_labels_path)

    required_labels = {"review_id", "sentiment", "aspects_positive","aspects_negative", "language"}

    require_columns(labels, required_labels, str(manual_labels_path))

    if labels.empty:
        raise ValueError("File nhãn tay không có dữ liệu.")

    validate_ids(labels, str(manual_labels_path))

    labels["sentiment"] = labels["sentiment"].str.strip().str.lower()
    invalid_sentiment = ~labels["sentiment"].isin(SENTIMENTS)

    if invalid_sentiment.any():
        bad_ids = labels.loc[invalid_sentiment, "review_id"].tolist()
        raise ValueError(f"Nhãn sentiment thiếu hoặc không hợp lệ: {bad_ids[:10]}")

    # Giữ nội dung review nếu file nhãn tay có cột review_text.
    label_columns = ["review_id", "sentiment", "aspects_positive","aspects_negative", "language"]

    if "review_text" in labels.columns:
        label_columns.append("review_text")

    labels = labels[label_columns].rename(
        columns={
            "sentiment": "manual_sentiment",
            "aspects_positive": "manual_aspects_positive",
            "aspects_negative": "manual_aspects_negative",
            "language": "manual_language"})

    llm = prepare_predictions(llm_path, snapshot, "llm_status", "llm")
    baseline = prepare_predictions(baseline_path, snapshot, "baseline_status", "baseline")

    # Left join từ nhãn tay để không làm mất review thiếu dự đoán.
    combined = labels.merge( llm, on="review_id", how="left",
        validate="one_to_one", indicator="llm_merge")

    combined = combined.merge(
        baseline, on="review_id", how="left",
        validate="one_to_one", indicator="baseline_merge")

    # Đọc review QA để đối chiếu nội dung với nhãn tay.
    reviews_path = Path(config["paths"]["processed"]) / snapshot / "reviews_qa.csv.gz"
    reviews = read_csv_strings(reviews_path)

    require_columns(reviews, {"id", "comments_clean"}, str(reviews_path))

    reviews = reviews[["id", "comments_clean"]].rename(columns={"id": "review_id"})
    validate_ids(reviews, str(reviews_path))

    combined = combined.merge(reviews, on="review_id", how="left", validate="one_to_one", indicator="review_merge")

    # Một review có thể có nhiều lý do không đủ điều kiện.
    llm_present = combined["llm_merge"].eq("both")
    baseline_present = combined["baseline_merge"].eq("both")
    review_present = combined["review_merge"].eq("both")

    flags = pd.DataFrame(index=combined.index)

    flags["missing_review"] = ~review_present
    flags["missing_llm"] = ~llm_present
    flags["missing_baseline"] = ~baseline_present

    flags["llm_not_success"] = llm_present & combined["llm_llm_status"].fillna("").ne("success")
    flags["baseline_not_success"] = baseline_present & combined["baseline_baseline_status"].fillna("").ne("success")

    flags["manual_marker_invalid"] = baseline_present & ~combined["baseline_manual_sample"].fillna("").str.strip().str.lower().eq("x")

    # Đối chiếu nội dung review trong nhãn tay với dữ liệu QA.
    if "review_text" in combined.columns:
        reference_text = combined["review_text"].fillna("").str.strip()
        current_text = combined["comments_clean"].fillna("").str.strip()

        # Không có nội dung nhãn tay để đối chiếu.
        flags["text_unchecked"] = review_present & reference_text.eq("")

        # Có nội dung nhãn tay nhưng khác dữ liệu QA.
        flags["text_changed"] = review_present & reference_text.ne("") & reference_text.ne(current_text)
    else:
        # Không có cột review_text nên không thể đối chiếu.
        flags["text_unchecked"] = review_present.copy()
        flags["text_changed"] = False

    # Ghi lại đầy đủ review bị loại và lý do.
    coverage = pd.concat([combined[["review_id"]], flags], axis=1)
    coverage["eligible"] = ~flags.any(axis=1)
    coverage["reasons"] = flags.apply(lambda row: ", ".join(row.index[row]), axis=1)

    report_dir = Path(config["paths"]["reports"])
    report_dir.mkdir(parents=True, exist_ok=True)

    coverage_path = report_dir / "evaluation_coverage.csv"
    coverage.to_csv(coverage_path, index=False, encoding="utf-8-sig")

    print(f"Nhãn tay: {len(coverage)}; đủ điều kiện: {int(coverage['eligible'].sum())}; bị loại: {int((~coverage['eligible']).sum())}")

    for reason in flags.columns:
        print(f"  {reason}: {int(flags[reason].sum())}")


    print(f"Chi tiết độ phủ: {coverage_path}")

    # Cả LLM và baseline được đánh giá trên cùng tập review hợp lệ.
    combined = combined.loc[coverage["eligible"]].copy()

    if combined.empty:
        print("Bỏ qua đánh giá: không có review đủ điều kiện. Xem evaluation_coverage.csv.")

        return {
            "status": "skipped",
            "snapshot": snapshot,
            "reason": "Không có review đủ điều kiện đánh giá.",
            "coverage": coverage_path.resolve(),
            "summary": None,
            "details": None,
            "errors": None,
            "by_label": None}

    aspects = config["llm"]["aspects"]

    if not aspects:
        raise ValueError("Danh sách llm.aspects đang rỗng.")

    # Kiểm tra sentiment của LLM và baseline.
    for method in ("llm", "baseline"):
        column = f"{method}_sentiment"
        combined[column] = combined[column].str.strip().str.lower()

        allowed = set(SENTIMENTS)

        if method == "baseline":
            allowed.add("unknown")

        invalid = ~combined[column].isin(allowed)

        if invalid.any():
            bad_ids = combined.loc[invalid, "review_id"].tolist()
            raise ValueError(f"{column} không hợp lệ ở review_id: {bad_ids[:10]}")

    # Chuẩn hóa và kiểm tra mã ngôn ngữ.
    for column in ("manual_language", "llm_language", "baseline_language"):
        combined[column] = combined[column].str.strip().str.lower()
        valid = combined[column].str.fullmatch(r"[a-z]{2}|und", na=False)

        if not valid.all():
            bad_ids = combined.loc[~valid, "review_id"].tolist()
            raise ValueError(f"{column} thiếu hoặc sai định dạng: {bad_ids[:10]}")

    # Đọc và kiểm tra danh sách aspect.
    parsed = {}

    for source in ("manual", "llm", "baseline"):
        for polarity in ("positive", "negative"):
            column = f"{source}_aspects_{polarity}"

            parsed[column] = [
                parse_aspects(value, aspects, f"{column}, review_id={review_id}")
                for review_id, value in zip(combined["review_id"], combined[column])]

    n = len(combined)
    summary_rows = []

    # Hai phương pháp dùng cùng tập mã khi tính macro F1 ngôn ngữ.
    language_labels = sorted(
        set(combined["manual_language"])
        | set(combined["llm_language"])
        | set(combined["baseline_language"]))

    for method in ("llm", "baseline"):
        sentiment = sentiment_metrics(
            combined["manual_sentiment"].tolist(),
            combined[f"{method}_sentiment"].tolist())

        language = language_metrics(
            combined["manual_language"].tolist(),
            combined[f"{method}_language"].tolist(),
            language_labels )

        for task, metrics in (("sentiment", sentiment), ("language", language)):
            for metric_name, value in metrics.items():
                summary_rows.append(
                    {
                        "method": method,
                        "task": task,
                        "metric": metric_name,
                        "value": value,
                        "n_reviews": n,
                    }
                )

        for polarity in ("positive", "negative"):
            manual_sets = parsed[f"manual_aspects_{polarity}"]
            predicted_sets = parsed[f"{method}_aspects_{polarity}"]

            metrics = aspect_metrics(manual_sets, predicted_sets, aspects)

            for metric_name, value in metrics.items():
                summary_rows.append(
                    {
                        "method": method,
                        "task": f"aspects_{polarity}",
                        "metric": metric_name,
                        "value": value,
                        "n_reviews": n }
                )

            combined[f"{method}_{polarity}_aspects_correct"] = [actual == predicted  for actual, predicted in zip(manual_sets, predicted_sets)]

            # Dự đoán có aspect không xuất hiện trong nhãn tay.
            combined[f"{method}_{polarity}_aspect_thua"] = [
                json.dumps(sorted(predicted - actual), ensure_ascii=False)
                for actual, predicted in zip(manual_sets, predicted_sets)]

            # Nhãn tay có aspect mà phương pháp không dự đoán.
            combined[f"{method}_{polarity}_aspect_thieu"] = [
                json.dumps(sorted(actual - predicted), ensure_ascii=False)
                for actual, predicted in zip(manual_sets, predicted_sets)]

        combined[f"{method}_sentiment_correct"] = (  combined["manual_sentiment"].eq(combined[f"{method}_sentiment"]))

        combined[f"{method}_language_correct"] = (  combined["manual_language"].eq(combined[f"{method}_language"]))
    # Tạo cùng danh sách lớp cho cả LLM và baseline.
    # "unknown" là dự đoán của baseline, được giữ để phân tích riêng.
    sentiment_labels = [*SENTIMENTS, "unknown"]
    label_rows = []

    for method in ("llm", "baseline"):
        tasks = [
            ("sentiment",sentiment_labels,[{value} for value in combined["manual_sentiment"]],[{value} for value in combined[f"{method}_sentiment"]],),
            ("language", language_labels,[{value} for value in combined["manual_language"]], [{value} for value in combined[f"{method}_language"]]),
            ("aspects_positive",aspects,parsed["manual_aspects_positive"],parsed[f"{method}_aspects_positive"]),
            ("aspects_negative",aspects,parsed["manual_aspects_negative"],parsed[f"{method}_aspects_negative"]),]

        for task, labels, truth_sets, pred_sets in tasks:
            rows = class_counts(method, task, labels, truth_sets, pred_sets, snapshot)
            label_rows.extend(rows)

            # Trung bình trên cùng các lớp có nhãn thật.
            supported_rows = [row for row in rows if row["support"] > 0]

            macro_supported = (sum(row["f1"] for row in supported_rows) / len(supported_rows)  if supported_rows else None)

            summary_rows.append({
                "method": method,
                "task": task,
                "metric": "macro_f1_supported",
                "value": macro_supported,
                "n_reviews": n,
                "n_labels_used": len(supported_rows)})
    summary = pd.DataFrame(summary_rows)

    reports_dir = Path(config["paths"]["reports"])
    reports_dir.mkdir(parents=True, exist_ok=True)

    summary_path = reports_dir / "evaluation_summary.csv"
    details_path = reports_dir / "evaluation_details.csv"
    errors_path = reports_dir / "evaluation_errors.csv"
    by_label_path = reports_dir / "evaluation_by_label.csv"

    # Chọn các review có ít nhất một dự đoán khác nhãn tay.
    correct_columns = []

    for method in ("llm", "baseline"):
        correct_columns.extend(
            [
                f"{method}_sentiment_correct",
                f"{method}_positive_aspects_correct",
                f"{method}_negative_aspects_correct",
                f"{method}_language_correct"])

    has_error = ~combined[correct_columns].all(axis=1)

    details = combined.drop(columns=["llm_merge", "baseline_merge", "review_merge"])
    errors = details.loc[has_error]

    summary.to_csv(summary_path, index=False, encoding="utf-8-sig")
    details.to_csv(details_path, index=False, encoding="utf-8-sig")
    errors.to_csv(errors_path, index=False, encoding="utf-8-sig")
    pd.DataFrame(label_rows).to_csv(by_label_path, index=False, encoding="utf-8-sig")
    print(f"Báo cáo theo lớp: {by_label_path}")

    if n < 100:
        print(f"CẢNH BÁO: mới có {n} review; đề bài yêu cầu ít nhất 100 nhãn tay.")

    print(f"Snapshot đánh giá: {snapshot}")
    print(f"Số review có nhãn tay: {n}")
    print(f"Số review có ít nhất một lỗi: {len(errors)}")

    print("\nPhân bố sentiment trong nhãn tay:")
    print(combined["manual_sentiment"].value_counts().to_string())

    print("\nPhân bố ngôn ngữ trong nhãn tay:")
    print(combined["manual_language"].value_counts().to_string())

    print("\nKết quả:")
    print(summary.to_string(index=False))

    print(f"\nBáo cáo tổng hợp: {summary_path}")
    print(f"Chi tiết từng review: {details_path}")
    print(f"Review cần xem lỗi: {errors_path}")

    return {
    "status": "success",
    "snapshot": snapshot,
    "reason": None,
    "coverage": coverage_path.resolve(),
    "summary": summary_path.resolve(),
    "details": details_path.resolve(),
    "errors": errors_path.resolve(),
    "by_label": by_label_path.resolve()
}