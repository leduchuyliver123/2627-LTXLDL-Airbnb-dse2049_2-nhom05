"""Baseline phân tích review bằng từ khóa, không dùng LLM."""

import json
import re
import unicodedata
from pathlib import Path

import pandas as pd
from langdetect import DetectorFactory, detect
from langdetect.lang_detect_exception import LangDetectException


# Từ khóa phát hiện aspect bằng tiếng Anh và tiếng Tây Ban Nha.
ASPECT_WORDS = {
    "location": {
        "location", "located", "neighborhood", "neighbourhood",
        "transport", "subway", "station", "ubicación", "barrio",
        "metro", "estación", "centro",
    },
    "cleanliness": {
        "clean", "cleanliness", "dirty", "spotless", "filthy",
        "limpieza", "limpio", "limpia", "limpios", "limpias",
        "sucio", "sucia", "sucios", "sucias",
    },
    "host": {
        "host", "owner", "responsive", "communication",
        "anfitrión", "anfitriona", "anfitriones",
        "dueño", "dueña", "propietario", "propietaria",
    },
    "value": {
        "value", "price", "priced", "expensive", "affordable",
        "cheap", "cost", "precio", "valor", "caro", "cara",
        "barato", "barata",
    },
    "amenities": {
        "amenities", "wifi", "kitchen", "bed", "bathroom",
        "shower", "furniture", "servicios", "cocina", "cama",
        "baño", "ducha", "muebles",
    },
    "noise": {
        "noise", "noisy", "quiet", "loud", "ruido", "ruidoso",
        "ruidosa", "ruidosos", "ruidosas", "tranquilo",
        "tranquila", "silencioso", "silenciosa",
    },
    "safety": {
        "safe", "safety", "unsafe", "secure", "seguridad",
        "seguro", "segura", "inseguro", "insegura",
    },
}

# Từ thể hiện cảm xúc tích cực.
POSITIVE_WORDS = {
    "good", "great", "excellent", "wonderful", "amazing",
    "perfect", "nice", "friendly", "helpful", "comfortable",
    "clean", "spotless", "quiet", "safe", "secure",
    "responsive", "affordable", "love", "loved",
    "bueno", "buena", "buenos", "buenas", "excelente",
    "maravilloso", "maravillosa", "perfecto", "perfecta",
    "agradable", "amable", "cómodo", "cómoda", "limpio",
    "limpia", "limpios", "limpias", "tranquilo", "tranquila",
    "seguro", "segura", "barato", "barata", "encantó", "gustó",
}

# Từ thể hiện cảm xúc tiêu cực.
NEGATIVE_WORDS = {
    "bad", "terrible", "awful", "poor", "dirty", "filthy",
    "noisy", "loud", "unsafe", "expensive", "uncomfortable",
    "broken", "disappointing", "disappointed", "hate", "hated",
    "malo", "mala", "malos", "malas", "mal", "horrible",
    "sucio", "sucia", "sucios", "sucias", "ruidoso",
    "ruidosa", "ruidosos", "ruidosas", "inseguro", "insegura",
    "caro", "cara", "incómodo", "incómoda",
}

NEGATIONS = {"not", "no", "never", "neither", "nor", "nunca", "jamás"}


def detect_language(text):
    """
    Phát hiện ngôn ngữ của review.

    Ví dụ: en, es, fr. Trả 'und' nếu không xác định được.
    """
    text = text.strip()

    if not text:
        return "und"

    try:
        language = detect(text)
    except LangDetectException:
        return "und"

    # Đưa mã tiếng Trung về dạng hai chữ cái như format của LLM.
    if language in {"zh-cn", "zh-tw"}:
        return "zh"

    return language


def tokenize(text):
    """Tách từ Unicode và giữ chữ có dấu tiếng Tây Ban Nha."""
    text = unicodedata.normalize("NFC", text).casefold()
    return re.findall(r"[^\W\d_]+", text)


def sentence_signals(words):
    """
    Phát hiện tín hiệu tích cực/tiêu cực trong một đoạn.

    Nếu có từ phủ định trong ba từ trước từ cảm xúc,
    đảo chiều tín hiệu.
    """
    positive = False
    negative = False

    for index, word in enumerate(words):
        if word not in POSITIVE_WORDS and word not in NEGATIVE_WORDS:
            continue

        negated = any(
            token in NEGATIONS for token in words[max(0, index - 3):index]
        )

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

    Trả sentiment='unknown' nếu không có tín hiệu cảm xúc.
    """
    unknown_aspects = set(aspects) - set(ASPECT_WORDS)

    if unknown_aspects:
        raise ValueError(
            f"Baseline chưa có từ khóa cho các aspect: {sorted(unknown_aspects)}"
        )

    # Tách câu/đoạn để giảm việc gán cảm xúc sang aspect của câu khác.
    parts = re.split(
        r"[.!?;¡¿\n]+|\b(?:but|however|pero|aunque|sin embargo)\b",
        text,
        flags=re.IGNORECASE,
    )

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
        "aspects_negative": sorted(aspects_negative),
    }


def run_baseline(config, reviews_path, snapshot):
    """
    Chạy baseline cho mẫu LLM của một snapshot.

    Trả về đường dẫn tới baseline_results.csv.
    """
    # Cố định seed để kết quả nhận diện ngôn ngữ có thể tái lập.
    DetectorFactory.seed = int(config.get("seed", 42))

    reviews_path = Path(reviews_path)

    if not reviews_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy file review QA: {reviews_path}")

    df = pd.read_csv(
        reviews_path, dtype="string", keep_default_na=False, encoding="utf-8-sig"
    )

    required = {
        "id", "listing_id", "date", "comments_clean",
        "llm_sample", "manual_sample", "snapshot_date",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(f"File review thiếu các cột: {sorted(missing)}")

    # Chỉ chọn các review thuộc mẫu LLM theo phân công.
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
            "language": "",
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

        output["language"] = detect_language(text)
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

    successful = result.loc[result["baseline_status"].eq("success")]

    if not successful.empty:
        print("\nNgôn ngữ được phát hiện:")
        print(successful["language"].value_counts().to_string())

    unknown_count = result["sentiment"].eq("unknown").sum()
    print(f"\nSố review không tìm được tín hiệu sentiment: {unknown_count}")

    return output_path.resolve()