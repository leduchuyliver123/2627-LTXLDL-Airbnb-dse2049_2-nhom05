#   phương pháp đối chứng không LLM
import pandas as pd
import re
import json
from pathlib import Path
import nltk
from nltk.sentiment.vader import SentimentIntensityAnalyzer
from langdetect import detect, DetectorFactory
from langdetect.lang_detect_exception import LangDetectException
analyzer = SentimentIntensityAnalyzer()
def predict_sentiment(comment):
    """Dự đoán cảm xúc chung bằng từ điển hoặc regex."""
    
    raw_sentences = re.split(r'(?<=[.!?])\s+', comment.strip())
    
    # Lọc bỏ các chuỗi rỗng (trường hợp thừa khoảng trắng ở cuối chuỗi)
    sentences = [s.strip() for s in raw_sentences if s.strip()]
    
    if not sentences:
        return "Neutral", []

    pos_count = 0
    neg_count = 0
    sentence_details = []

    # 2. Phân tích cảm xúc cho từng câu
    for sentence in sentences:
        compound = analyzer.polarity_scores(sentence)['compound']
        
        if compound >= 0.5:
            label = "Positive"
            pos_count += 1
        elif compound <= -0.05:
            label = "Negative"
            neg_count += 1
        else:
            label = "Neutral"
            
        sentence_details.append({
            "sentence": sentence, 
            "compound": compound, 
            "label": label
        })

    # 3. Tổng hợp cảm xúc chính của cả bình luận
    if pos_count > 0 and neg_count > 0:
        overall_sentiment = "Mixed"
    elif pos_count > 0 and neg_count == 0:
        overall_sentiment = "Positive"
    elif neg_count > 0 and pos_count == 0:
        overall_sentiment = "Negative"
    else:
        overall_sentiment = "Neutral"

    return overall_sentiment
    
TU_KHOA = {
    "location": r"location|neighborhood|area|subway|station|train|bus|walk|close|convenient|view|restaurant|supermarket|street",
    "cleanliness": r"clean|dirty|spotless|dust|smell|roach|bug|spider|stain|messy|tidy|hygiene|trash|mold|filthy",
    "amenities": r"wifi|internet|ac|air condition|heater|heating|kitchen|coffee|towel|bed|mattress|shower|bathroom|tv|pool|parking|elevator",
    "host_service": r"host|co-host|communication|responsive|helpful|friendly|welcoming|check-in|check out|instruction|accommodating|rude|reply",
    "value": r"value|price|expensive|cheap|worth|money|affordable|cost|overpriced|bargain|budget",
    "noise": r"noise|noisy|loud|quiet|sound|hear"
}

def find_aspects(text):
    aspect = []
    
    # Ép kiểu về chuỗi để tránh lỗi nếu dữ liệu có chứa NaN hoặc Float
    text = str(text) 
    
    for khia_canh, mau in TU_KHOA.items():
        # Dùng re.search thay cho text.contains
        # re.IGNORECASE có tác dụng giống hệt case=False (không phân biệt hoa thường)
        if re.search(mau, text, re.IGNORECASE):
            aspect.append(khia_canh)
            
    return aspect


def predict_language(text):
    """Dự đoán ngôn ngữ bằng phương pháp không dùng LLM."""
    text = str(text).strip()
    text = str(text).strip()
    if not text:
        return "und"
    try:
        return detect(text)
    except  LangDetectException:
            return "und"
    


def run_baseline(config, qa_paths):
    
    frames = []
    
    # 1. Đọc và lọc dữ liệu
    for snapshot in config["snapshots"]:
        path = Path(qa_paths[snapshot]["reviews"])
        df = pd.read_csv(path, dtype="string", keep_default_na=False)
        
        # Chỉ chọn các dòng được đánh dấu thuộc mẫu LLM
        sample = df.loc[df["llm_sample"].str.strip().str.lower().eq("x")].copy()
        sample["snapshot_date"] = snapshot
        frames.append(sample)
        
    baseline_df = pd.concat(frames, ignore_index=True)
    
    # Dùng cột comments_clean để xử lý như LLM yêu cầu
    baseline_df['comments_clean'] = baseline_df['comments_clean'].fillna("").str.strip()
    
    # 2. Áp dụng 3 hàm dự đoán Baseline
    baseline_df['language'] = baseline_df['comments_clean'].apply(predict_language)
    baseline_df['sentiment'] = baseline_df['comments_clean'].apply(predict_sentiment)
    baseline_df['aspects'] = baseline_df['comments_clean'].apply(find_aspects)
    
    # Chuyển list khía cạnh thành chuỗi JSON
    baseline_df['aspects'] = baseline_df['aspects'].apply(lambda x: json.dumps(x, ensure_ascii=False) if isinstance(x, list) else x)
    
    # 3. Định hình cấu trúc dữ liệu đầu ra để map trực tiếp với LLM
    # Đổi tên cột id và date để khớp với output của LLM
    baseline_df = baseline_df.rename(columns={"id": "review_id", "date": "review_date"})
    
    columns_to_keep = [
        "snapshot_date",
        "review_id",
        "listing_id",
        "review_date",
        "llm_sample",
        "manual_sample",
        "sentiment",
        "aspects", 
        "language"
    ]
    
    result_df = baseline_df[columns_to_keep].copy()
    
    # 4. Lưu kết quả ra file csv
    output_path = Path(config["paths"]["processed"]) / "baseline_results.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result_df.to_csv(output_path, index=False, encoding="utf-8")
    
    print(f"Đã lưu kết quả Baseline: {output_path}")
    return output_path
"""
Dạng file của qa_paths:
{
    "2026-06-15": {
        "listings": Path(".../data/processed/2026-06-15/listings_qa.csv.gz"),
        "calendar": Path(".../data/processed/2026-06-15/calendar_qa.csv.gz"),
        "reviews": Path(".../data/processed/2026-06-15/reviews_qa.csv.gz"),
    },

    # Các snapshot khác có cấu trúc tương tự
}
"""   

