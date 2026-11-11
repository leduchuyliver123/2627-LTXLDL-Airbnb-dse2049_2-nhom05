#   chấm LLM vs đối chứng trên nhãn tay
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

    return pd.read_csv(
        path, dtype="string", keep_default_na=False, encoding="utf-8-sig"
    )


def require_columns(df, columns, file_name):
    missing = set(columns) - set(df.columns)

    if missing:
        raise ValueError(f"{file_name} thiếu cột: {sorted(missing)}")


def validate_ids(df, file_name):
    df["review_id"] = df["review_id"].str.strip()

    if df["review_id"].eq("").any():
        raise ValueError(f"{file_name} có review_id rỗng.")

    if df["review_id"].duplicated().any():
        duplicates = (
            df.loc[df["review_id"].duplicated(False), "review_id"]
            .unique()
            .tolist()
        )

        raise ValueError(f"{file_name} có review_id trùng: {duplicates[:10]}")


def parse_aspects(value, allowed_aspects, label):
    """
    Chuyển JSON list thành set.

    [] là đã gán nhãn và không có aspect.
    Ô rỗng là chưa có dữ liệu và bị báo lỗi.
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"{label}: ô aspect rỗng. "
            "Dùng [] nếu đã xác nhận không có aspect."
        )

    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        raise ValueError(
            f'{label}: aspect phải là JSON list, ví dụ ["location"].'
        ) from error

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
    denominator = 2 * tp + fp + fn

    if denominator == 0:
        return 0.0

    return 2 * tp / denominator


def sentiment_metrics(truth, prediction):
    """Accuracy và macro F1 trên ba lớp sentiment."""
    total = len(truth)

    if total == 0:
        raise ValueError("Không có dữ liệu để đánh giá.")

    accuracy = sum(
        actual == predicted for actual, predicted in zip(truth, prediction)
    ) / total

    class_scores = []

    for label in SENTIMENTS:
        tp = sum(
            actual == label and predicted == label
            for actual, predicted in zip(truth, prediction)
        )

        fp = sum(
            actual != label and predicted == label
            for actual, predicted in zip(truth, prediction)
        )

        fn = sum(
            actual == label and predicted != label
            for actual, predicted in zip(truth, prediction)
        )

        class_scores.append(f1_score(tp, fp, fn))

    return {
        "accuracy": accuracy,
        "macro_f1": sum(class_scores) / len(class_scores),
    }


def aspect_metrics(truth_sets, prediction_sets, aspects):
    """
    Đánh giá multi-label.

    exact_match_accuracy:
        Tỷ lệ review có tập aspect dự đoán khớp hoàn toàn nhãn tay.

    micro_f1:
        Tính F1 từ tổng TP, FP và FN của tất cả aspect.

    macro_f1:
        Trung bình F1 của từng aspect.
    """
    total = len(truth_sets)

    if total == 0:
        raise ValueError("Không có dữ liệu để đánh giá aspect.")

    exact_match = sum(
        actual == predicted
        for actual, predicted in zip(truth_sets, prediction_sets)
    ) / total

    total_tp = 0
    total_fp = 0
    total_fn = 0
    aspect_f1s = []

    for aspect in aspects:
        tp = sum(
            aspect in actual and aspect in predicted
            for actual, predicted in zip(truth_sets, prediction_sets)
        )

        fp = sum(
            aspect not in actual and aspect in predicted
            for actual, predicted in zip(truth_sets, prediction_sets)
        )

        fn = sum(
            aspect in actual and aspect not in predicted
            for actual, predicted in zip(truth_sets, prediction_sets)
        )

        total_tp += tp
        total_fp += fp
        total_fn += fn
        aspect_f1s.append(f1_score(tp, fp, fn))

    return {
        "exact_match_accuracy": exact_match,
        "micro_f1": f1_score(total_tp, total_fp, total_fn),
        "macro_f1": sum(aspect_f1s) / len(aspect_f1s),
    }


def prepare_predictions(path, snapshot, status_column, prefix):
    """Đọc kết quả dự đoán của một phương pháp trong một snapshot."""
    df = read_csv_strings(path)

    required = {
        "snapshot_date", "review_id", "sentiment",
        "aspects_positive", "aspects_negative", status_column,
    }

    require_columns(df, required, str(path))

    df = df.loc[df["snapshot_date"].eq(snapshot)].copy()

    if df.empty:
        raise ValueError(f"{path}: không có kết quả ở snapshot {snapshot}.")

    validate_ids(df, str(path))

    selected = [
        "review_id", "sentiment", "aspects_positive",
        "aspects_negative", status_column,
    ]

    # Giữ manual_sample của baseline để kiểm tra nhãn tay
    # có thuộc tập được chọn theo phân công không.
    if prefix == "baseline":
        require_columns(df, {"manual_sample"}, str(path))
        selected.append("manual_sample")

    return df[selected].rename(
        columns={
            col: f"{prefix}_{col}"
            for col in selected
            if col != "review_id"
        }
    )


def evaluate_results(config, manual_labels_path, llm_path, baseline_path, snapshot):
    """
    Đánh giá LLM và baseline trên cùng tập nhãn tay.

    Không tự loại review lỗi hoặc thiếu dự đoán:
    chương trình báo lỗi để nhóm kiểm tra trước khi chấm.
    """
    labels = read_csv_strings(manual_labels_path)

    required_labels = {
        "review_id", "sentiment", "aspects_positive", "aspects_negative",
    }

    require_columns(labels, required_labels, str(manual_labels_path))

    if labels.empty:
        raise ValueError("File nhãn tay không có dữ liệu.")

    validate_ids(labels, str(manual_labels_path))

    labels["sentiment"] = labels["sentiment"].str.strip().str.lower()
    invalid_sentiment = ~labels["sentiment"].isin(SENTIMENTS)

    if invalid_sentiment.any():
        bad_ids = labels.loc[invalid_sentiment, "review_id"].tolist()

        raise ValueError(
            "Nhãn sentiment không hợp lệ hoặc bị thiếu "
            f"ở review_id: {bad_ids[:10]}"
        )

    labels = labels[
        ["review_id", "sentiment", "aspects_positive", "aspects_negative"]
    ].rename(
        columns={
            "sentiment": "manual_sentiment",
            "aspects_positive": "manual_aspects_positive",
            "aspects_negative": "manual_aspects_negative",
        }
    )

    llm = prepare_predictions(llm_path, snapshot, "llm_status", "llm")
    baseline = prepare_predictions(
        baseline_path, snapshot, "baseline_status", "baseline"
    )

    # Left join từ nhãn tay để không làm mất các review chưa có dự đoán.
    combined = labels.merge(
        llm, on="review_id", how="left",
        validate="one_to_one", indicator="llm_merge",
    )

    combined = combined.merge(
        baseline, on="review_id", how="left",
        validate="one_to_one", indicator="baseline_merge",
    )

    missing_llm = combined["llm_merge"].ne("both")
    missing_baseline = combined["baseline_merge"].ne("both")

    if missing_llm.any() or missing_baseline.any():
        raise ValueError(
            f"Thiếu dự đoán: LLM={int(missing_llm.sum())}, "
            f"baseline={int(missing_baseline.sum())}. "
            "Kiểm tra review_id và snapshot."
        )

    marked_manual = (
        combined["baseline_manual_sample"].str.strip().str.lower().eq("x")
    )

    if not marked_manual.all():
        bad_ids = combined.loc[~marked_manual, "review_id"].tolist()

        raise ValueError(
            "Một số review trong file nhãn tay không được đánh dấu "
            f"manual_sample=x: {bad_ids[:10]}"
        )

    llm_failed = combined["llm_llm_status"].ne("success")
    baseline_failed = combined["baseline_baseline_status"].ne("success")

    if llm_failed.any() or baseline_failed.any():
        raise ValueError(
            f"Có dòng chưa xử lý thành công: "
            f"LLM={int(llm_failed.sum())}, "
            f"baseline={int(baseline_failed.sum())}. "
            "Kiểm tra trạng thái trước khi đánh giá."
        )

    aspects = config["llm"]["aspects"]

    if not aspects:
        raise ValueError("Danh sách llm.aspects đang rỗng.")

    for method in ("llm", "baseline"):
        combined[f"{method}_sentiment"] = (
            combined[f"{method}_sentiment"].str.strip().str.lower()
        )

        allowed = set(SENTIMENTS)

        if method == "baseline":
            allowed.add("unknown")

        invalid = ~combined[f"{method}_sentiment"].isin(allowed)

        if invalid.any():
            bad_ids = combined.loc[invalid, "review_id"].tolist()

            raise ValueError(
                f"{method} có sentiment không hợp lệ ở review_id: {bad_ids[:10]}"
            )

    # Đọc và kiểm tra toàn bộ danh sách aspect trước khi tính điểm.
    parsed = {}

    for source in ("manual", "llm", "baseline"):
        for polarity in ("positive", "negative"):
            column = f"{source}_aspects_{polarity}"

            parsed[column] = [
                parse_aspects(value, aspects, f"{column}, review_id={review_id}")
                for review_id, value in zip(combined["review_id"], combined[column])
            ]

    n = len(combined)
    summary_rows = []

    for method in ("llm", "baseline"):
        sentiment = sentiment_metrics(
            combined["manual_sentiment"].tolist(),
            combined[f"{method}_sentiment"].tolist(),
        )

        summary_rows.extend(
            [
                {
                    "method": method,
                    "task": "sentiment",
                    "metric": "accuracy",
                    "value": sentiment["accuracy"],
                    "n_reviews": n,
                },
                {
                    "method": method,
                    "task": "sentiment",
                    "metric": "macro_f1",
                    "value": sentiment["macro_f1"],
                    "n_reviews": n,
                },
            ]
        )

        for polarity in ("positive", "negative"):
            metrics = aspect_metrics(
                parsed[f"manual_aspects_{polarity}"],
                parsed[f"{method}_aspects_{polarity}"],
                aspects,
            )

            for metric_name, value in metrics.items():
                summary_rows.append(
                    {
                        "method": method,
                        "task": f"aspects_{polarity}",
                        "metric": metric_name,
                        "value": value,
                        "n_reviews": n,
                    }
                )

        # Cột hỗ trợ tìm nhanh review có dự đoán sai.
        combined[f"{method}_sentiment_correct"] = (
            combined["manual_sentiment"].eq(combined[f"{method}_sentiment"])
        )

        for polarity in ("positive", "negative"):
            combined[f"{method}_{polarity}_aspects_correct"] = [
                actual == predicted
                for actual, predicted in zip(
                    parsed[f"manual_aspects_{polarity}"],
                    parsed[f"{method}_aspects_{polarity}"],
                )
            ]

    summary = pd.DataFrame(summary_rows)

    reports_dir = Path(config["paths"]["reports"])
    reports_dir.mkdir(parents=True, exist_ok=True)

    summary_path = reports_dir / "evaluation_summary.csv"
    details_path = reports_dir / "evaluation_details.csv"

    summary.to_csv(summary_path, index=False, encoding="utf-8-sig")

    combined.drop(columns=["llm_merge", "baseline_merge"]).to_csv(
        details_path, index=False, encoding="utf-8-sig"
    )

    if n < 100:
        print(
            f"CẢNH BÁO: mới có {n} review được gán nhãn tay; "
            "đề bài yêu cầu ít nhất 100."
        )

    print(f"Snapshot đánh giá: {snapshot}")
    print(f"Số review có nhãn tay được đánh giá: {n}")
    print("\nKết quả:")
    print(summary.to_string(index=False))
    print(f"\nBáo cáo tổng hợp: {summary_path}")
    print(f"Chi tiết từng review: {details_path}")

    return {
        "summary": summary_path.resolve(),
        "details": details_path.resolve(),
    }