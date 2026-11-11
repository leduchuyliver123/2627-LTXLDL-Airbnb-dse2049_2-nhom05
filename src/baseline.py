"""Baseline phân tích review bằng từ khóa, không dùng LLM."""

import json
import re
from pathlib import Path

import pandas as pd


# Từ khóa để phát hiện aspect.
ASPECT_WORDS = {
    "location": {
        "location", "located", "neighborhood", "neighbourhood",
        "transport", "subway", "station",
    },
    "cleanliness": {"clean", "cleanliness", "dirty", "spotless", "filthy"},
    "host": {"host", "owner", "responsive", "communication"},
    "value": {
        "value", "price", "priced", "expensive", "affordable",
        "cheap", "cost",
    },
    "amenities": {
        "amenities", "wifi", "kitchen", "bed", "bathroom",
        "shower", "furniture",
    },
    "noise": {"noise", "noisy", "quiet", "loud"},
    "safety": {"safe", "safety", "unsafe", "secure"},
}

# Từ thể hiện cảm xúc.
POSITIVE_WORDS = {
    "good", "great", "excellent", "wonderful", "amazing",
    "perfect", "nice", "friendly", "helpful", "comfortable",
    "clean", "spotless", "quiet", "safe", "secure",
    "responsive", "affordable", "love", "loved",}

NEGATIVE_WORDS = {
    "bad", "terrible", "awful", "poor", "dirty", "filthy",
    "noisy", "loud", "unsafe", "expensive", "uncomfortable",
    "broken", "disappointing", "disappointed", "hate", "hated",}

NEGATIONS = {"not", "no", "never", "neither", "nor"}

# Các nhãn được sử dụng trong file nhãn tay và kết quả LLM.
SENTIMENTS = {"positive", "mixed", "negative"}


def tokenize(text):
    """Tách văn bản thành các từ tiếng Anh viết thường."""
    return re.findall(r"[a-z]+", text.lower())


def sentence_signals(words):
    """
    Phát hiện tín hiệu tích cực/tiêu cực trong một đoạn.

    Nếu có từ phủ định trong 3 từ trước từ cảm xúc,
    đảo chiều tín hiệu. Đây chỉ là quy tắc đơn giản.
    """
    positive = False
    negative = False

    for index, word in enumerate(words):
        if word not in POSITIVE_WORDS and word not in NEGATIVE_WORDS:
            continue

        negated = any( token in NEGATIONS for token in words[max(0, index - 3):index])

        is_positive = word in POSITIVE_WORDS

        if negated:
            is_positive = not is_positive

        if is_positive:
            positive = True
        else:
            negative = True

    return positive, negative


def predict_review(text, aspects):
    """
    Dự đoán sentiment và aspect khen/chê bằng từ khóa.

    Nếu không tìm thấy tín hiệu cảm xúc, trả sentiment='unknown'.
    Khi đánh giá, 'unknown' được tính là dự đoán không đúng,
    không bị âm thầm bỏ khỏi mẫu.
    """
    unknown_aspects = set(aspects) - set(ASPECT_WORDS)

    if unknown_aspects:
        raise ValueError(f"Baseline chưa có từ khóa cho các aspect: {sorted(unknown_aspects)}")

    # Tách câu/đoạn để giảm việc gán cảm xúc của một câu
    # sang aspect ở câu khác.
    parts = re.split(r"[.!?;\n]+|\bbut\b|\bhowever\b", text, flags=re.IGNORECASE)

    overall_positive = False
    overall_negative = False
    aspects_positive = set()
    aspects_negative = set()

    for part in parts:
        words = tokenize(part)

        if not words:
            continue

        word_set = set(words)
        positive, negative = sentence_signals(words)

        overall_positive |= positive
        overall_negative |= negative

        for aspect in aspects:
            mentioned = bool(word_set & ASPECT_WORDS[aspect])

            if not mentioned:
                continue

            # Gán cảm xúc trong cùng đoạn cho aspect được nhắc đến.
            if positive:
                aspects_positive.add(aspect)

            if negative:
                aspects_negative.add(aspect)

    if overall_positive and overall_negative:
        sentiment = "mixed"
    elif overall_positive:
        sentiment = "positive"
    elif overall_negative:
        sentiment = "negative"
    else:
        sentiment = "unknown"

    return {
        "sentiment": sentiment,
        "aspects_positive": sorted(aspects_positive),
        "aspects_negative": sorted(aspects_negative),}


def run_baseline(config, reviews_path, snapshot):
    """
    Chạy baseline cho mẫu LLM trong một snapshot.

    Parameters
    ----------
    config:
        Cấu hình được trả về bởi load_config().
    reviews_path:
        Đường dẫn tới reviews_qa.csv.gz của snapshot.
    snapshot:
        Ngày snapshot, ví dụ '2026-06-15'.

    Returns
    -------
    pathlib.Path:
        Đường dẫn tới file baseline_results.csv.
    """
    reviews_path = Path(reviews_path)

    if not reviews_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy file review QA: {reviews_path}")

    df = pd.read_csv(reviews_path, dtype="string", keep_default_na=False, encoding="utf-8-sig")
    required = {"id", "listing_id", "date", "comments_clean","llm_sample", "manual_sample", "snapshot_date",}

    missing = required - set(df.columns)

    if missing:
        raise ValueError(f"File review thiếu các cột: {sorted(missing)}")

    # Chỉ dùng các review thuộc mẫu LLM theo phân công.
    sample = df.loc[df["llm_sample"].str.strip().str.lower().eq("x")].copy()
    sample["id"] = sample["id"].str.strip()

    if sample.empty:
        raise ValueError("Không tìm thấy review thuộc mẫu LLM.")

    if sample["id"].eq("").any():
        raise ValueError("Mẫu LLM có review_id rỗng.")

    if sample["id"].duplicated().any():
        raise ValueError(f"Snapshot {snapshot} có review_id trùng trong mẫu LLM.")

    if not sample["snapshot_date"].eq(snapshot).all():
        raise ValueError("snapshot_date trong file không khớp snapshot được chọn.")

    expected_count = int(config["llm"]["sample_size"])

    if len(sample) != expected_count:
        raise ValueError(
            f"Có {len(sample)} review LLM, nhưng cấu hình yêu cầu {expected_count}."
        )

    aspects = config["llm"]["aspects"]
    rows = []

    for row in sample.to_dict("records"):
        text = row["comments_clean"].strip()

        output = {
            "snapshot_date": snapshot,
            "review_id": row["id"],
            "listing_id": row["listing_id"],
            "review_date": row["date"],
            "llm_sample": row["llm_sample"],
            "manual_sample": row["manual_sample"],
            "sentiment": "",
            "aspects_positive": "",
            "aspects_negative": "",
            "baseline_status": "",
        }

        if not text or text == ".":
            output["baseline_status"] = "empty_comment"
            rows.append(output)
            continue

        automated = (
            str(row.get("qa_comment_automated", "")).strip().lower() == "true"
        )

        if automated:
            output["baseline_status"] = "automated_comment"
            rows.append(output)
            continue

        prediction = predict_review(text, aspects)

        output["sentiment"] = prediction["sentiment"]
        output["aspects_positive"] = json.dumps(
            prediction["aspects_positive"], ensure_ascii=False
        )
        output["aspects_negative"] = json.dumps(
            prediction["aspects_negative"], ensure_ascii=False
        )
        output["baseline_status"] = "success"

        rows.append(output)

    result = pd.DataFrame(rows)
    output_path = Path(config["paths"]["processed"]) / "baseline_results.csv"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output_path, index=False, encoding="utf-8-sig")

    print(f"Đã lưu baseline: {output_path}")
    print(f"Số dòng: {len(result)}")
    print("Trạng thái:")
    print(result["baseline_status"].value_counts().to_string())

    unknown_count = result["sentiment"].eq("unknown").sum()
    print(f"Số review không tìm được tín hiệu sentiment: {unknown_count}")

    return output_path.resolve()