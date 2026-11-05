#   trích xuất bằng LLM (có cache, --skip-llm)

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
# Dùng cột comments_clean để xử lí nhé
def run_llm(config, qa_paths, *, skip_llm=False, refresh_llm=False):
    ...