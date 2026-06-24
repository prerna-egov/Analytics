"""
Pipeline orchestrator. Runs all 5 steps in order.

Usage:
    python run_pipeline.py           # run all steps
    python run_pipeline.py --resume  # skip steps whose output already exists
"""

import argparse
import importlib
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

STEPS = [
    ("01_enrich_flags",        "aggregated/enriched"),
    ("02_compute_bursts",      None),                          # modifies in-place, no simple check
    ("03_aggregate_worker_day","aggregated/summary_worker_day.parquet"),
    ("04_aggregate_worker",    "aggregated/summary_worker.parquet"),
    ("05_aggregate_hourly",    "aggregated/summary_hourly.parquet"),
]

BASE = os.path.dirname(__file__)


def output_exists(output_hint: str | None) -> bool:
    if output_hint is None:
        return False
    full = os.path.join(BASE, output_hint)
    return os.path.exists(full)


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume", action="store_true",
                        help="Skip steps whose output already exists")
    args = parser.parse_args()

    total_start = time.time()
    for i, (module_name, output_hint) in enumerate(STEPS, 1):
        if args.resume and output_exists(output_hint):
            print(f"[{i}/{len(STEPS)}] {module_name} — SKIPPED (output exists)")
            continue

        print(f"\n{'='*60}")
        print(f"[{i}/{len(STEPS)}] Running {module_name} ...")
        print(f"{'='*60}")

        step_start = time.time()
        mod = importlib.import_module(module_name.replace("-", "_"))
        mod.main()
        elapsed = time.time() - step_start
        print(f"  Finished in {elapsed:.1f}s")

    total = time.time() - total_start
    print(f"\nAll steps complete in {total:.1f}s.")
    print(f"\nStart the dashboard with:")
    print(f"  streamlit run {os.path.join(BASE, 'app.py')}")


if __name__ == "__main__":
    run()
