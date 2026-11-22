import argparse
import sys


from src.assignment import prepare_assignment
from src.config import load_config
from src.download import download_snapshots, filter_downloads
from src.prepare import prepare_samples
from src.qa import run_qa
from src.llm import run_llm, run_llm_cost
from src.kpi import run_kpi
from src.viz import run_viz
from src.baseline import run_baseline
from src.evaluate import evaluate_results

def main():
    parser = argparse.ArgumentParser(description="Airbnb data processing pipeline.")
    parser.add_argument("--config", default="configs/toronto.yaml", help="YAML config path.")
    parser.add_argument("--force-download", action="store_true", help="Download files again.")
    parser.add_argument("--prepare-samples", action="store_true", help="Create development samples.")
    parser.add_argument("--assignment-only", action="store_true", help="Create assignment CSVs, then stop.")
    parser.add_argument("--qa-only", action="store_true", help="Chỉ chạy QA trên các file *_filtered đã có.")
    parser.add_argument("--kpi-only", action="store_true", help="Chỉ tính KPI từ data/processed đã có (không tải, không QA, không gọi LLM).")
    parser.add_argument("--viz-only", action="store_true", help="Chỉ vẽ hình từ KPI và dữ liệu QA đã có.")
    llm_group = parser.add_mutually_exclusive_group()
    llm_group.add_argument("--skip-llm",action="store_true",help="Chỉ đọc cache LLM, không gọi API.")
    llm_group.add_argument("--refresh-llm",action="store_true",help="Bỏ qua cache cũ và gọi lại API LLM.")
    args = parser.parse_args()

    try:
        config = load_config(args.config)

        # Chạy riêng KPI
        if args.kpi_only:
            processed = config["paths"]["processed"]
            qa_paths = {snapshot: {table: processed / snapshot / f"{table}_qa.csv.gz"
                                for table in ("listings", "calendar", "reviews")}
                        for snapshot in config["snapshots"]}
            kpi_paths = run_kpi(config, qa_paths, processed / "llm_results.csv")
            print(f"KPI xong: {len(kpi_paths)} file")
            return 0

        # Chạy riêng QA: không cần phan_cong.xlsx, không tải, không lọc lại.
        if args.qa_only:
            for path in config["paths"].values():
                path.mkdir(parents=True, exist_ok=True)

            filtered_paths = {snapshot: {table: config["paths"]["raw"] / snapshot / f"{table}_filtered.csv.gz" 
                        for table in ("listings", "calendar", "reviews")}  for snapshot in config["snapshots"]}
            qa_paths = run_qa(config, filtered_paths)
            print(f"QA xong: {sum(len(v) for v in qa_paths.values())} file")
            return 0
        # Chỉ vẽ từ các file đã có; không tải dữ liệu, chạy QA hay gọi LLM.
        if args.viz_only:
            processed = config["paths"]["processed"]

            kpi_paths = {
                "listings_calendar": processed / "kpi_listings_calendar.csv",
                "price": processed / "kpi_price.csv",
                "llm": processed / "kpi_llm.csv"}

            qa_paths = {snapshot: {"listings": processed / snapshot / "listings_qa.csv.gz"}
                for snapshot in config["snapshots"]}

            evaluation_path = config["paths"]["reports"] / "evaluation_summary.csv"
            figure_paths = run_viz(config, kpi_paths, qa_paths, evaluation_path=evaluation_path)
            print(f"VIZ xong: {len(figure_paths)} hình")

            return 0

        assigned = prepare_assignment(config)

        for path in config["paths"].values():
            path.mkdir(parents=True, exist_ok=True)

        print(f"City: {config['city']}")
        print(f"Assigned listings: {len(assigned['listing_ids'])}")
        print(f"Assigned reviews: {len(assigned['review_ids'])}")
        print(f"LLM sample: {len(assigned['llm_ids'])}")
        print(f"Manual sample: {len(assigned['manual_ids'])}")

        if args.assignment_only:
            return 0

        downloaded = download_snapshots(config, force=args.force_download)

        download_failed = sum(item["status"] == "failed" for item in downloaded)
        print(f"Download failures: {download_failed}")

        if download_failed:
            print("Check reports/download_manifest.json.", file=sys.stderr)
            return 1

        filtered_paths = filter_downloads(config, downloaded, assigned)
        qa_paths = run_qa(config, filtered_paths)
        print(f"QA snapshots: {len(qa_paths)}")
        llm_path = run_llm(config, qa_paths, skip_llm=args.skip_llm, refresh_llm=args.refresh_llm)
        print(f"LLM results: {llm_path}")
        cost_path = run_llm_cost(config, llm_path)
        if cost_path is not None:
            print(f"LLM cost report: {cost_path}")
        else:
            print("LLM cost report: skipped")
        snapshot = str(config["kpi"]["llm_snapshot"])
        reviews_path = qa_paths[snapshot]["reviews"]

        # Chạy baseline trên file reviews đã QA.
        baseline_path = run_baseline(config, reviews_path, snapshot)
        print(f"Baseline results: {baseline_path}")

        # So sánh LLM và baseline với nhãn tay.
        # So sánh LLM và baseline với nhãn tay.
        manual_labels_path = config["paths"]["samples"] / "manual_labels.csv"
        evaluation_paths = evaluate_results(config, manual_labels_path, llm_path, baseline_path, snapshot)
        print(f"Evaluation status: {evaluation_paths['status']}")
        print(f"Evaluation coverage: {evaluation_paths['coverage']}")

        kpi_paths = run_kpi(config, qa_paths, llm_path)
        print(f"KPI files: {len(kpi_paths)}")

        figure_paths = run_viz(config, kpi_paths, qa_paths, evaluation_path=evaluation_paths["summary"])
        print(f"Figure files: {len(figure_paths)}")

        if args.prepare_samples:
            samples = prepare_samples(config, filtered_paths)
            print(f"Sample snapshot: {samples['snapshot']}")
            print(f"Sample review IDs: {samples['selected_review_ids']}")
            print(f"Sample listing IDs: {samples['selected_listing_ids']}")
            print(f"Sample manifest: {samples['manifest_path']}", flush=True)

        print(f"Filtered snapshots: {len(filtered_paths)}")
        print(f"Filter report: {config['paths']['reports'] / 'filter_report.csv'}")
        print("Stage completed: filtering.", flush=True)
        return 0

    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())