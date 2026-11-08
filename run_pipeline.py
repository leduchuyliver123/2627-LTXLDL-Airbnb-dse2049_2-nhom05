import argparse
import sys

from src.assignment import prepare_assignment
from src.config import load_config
from src.download import download_snapshots, filter_downloads
from src.prepare import prepare_samples
from src.qa import run_qa
from src.llm import run_llm
from src.kpi import run_kpi

def main():
    parser = argparse.ArgumentParser(description="Airbnb data processing pipeline.")
    parser.add_argument("--config", default="configs/toronto.yaml", help="YAML config path.")
    parser.add_argument("--force-download", action="store_true", help="Download files again.")
    parser.add_argument("--prepare-samples", action="store_true", help="Create development samples.")
    parser.add_argument("--assignment-only", action="store_true", help="Create assignment CSVs, then stop.")
    parser.add_argument("--qa-only", action="store_true", help="Chỉ chạy QA trên các file *_filtered đã có.")
    parser.add_argument("--kpi-only", action="store_true", help="Chỉ tính KPI từ data/processed đã có (không tải, không QA, không gọi LLM).")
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
        llm_path = run_llm(config, qa_paths)
        print(f"LLM results: {llm_path}")

        kpi_paths = run_kpi(config, qa_paths, llm_path, filtered_paths)
        print(f"KPI files: {len(kpi_paths)}")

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