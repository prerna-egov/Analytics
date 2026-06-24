"""
Step 5: Aggregate enriched parquets → summary_hourly.parquet

One row per (team, date, hour, cycleIndex). ~500K rows. Drives heatmaps and bar charts.
"""

import sys
import glob
import os
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))

ENRICHED_DIR = os.path.join(os.path.dirname(__file__), "aggregated", "enriched")
OUT_PATH     = os.path.join(os.path.dirname(__file__), "aggregated", "summary_hourly.parquet")


def aggregate_file(path: str) -> pd.DataFrame:
    df = pd.read_parquet(path, columns=[
        "userName", "lga", "ward", "healthFacility",
        "date", "hour", "cycleIndex", "flag_impossible", "flag_night",
    ])
    grp = df.groupby(["lga", "ward", "healthFacility", "date", "hour", "cycleIndex"])
    return grp.agg(
        delivery_count       = ("userName",        "count"),
        impossible_count     = ("flag_impossible", "sum"),
        night_count          = ("flag_night",      "sum"),
        worker_count         = ("userName",        "nunique"),
    ).reset_index()


def main():
    out_dir = os.path.dirname(OUT_PATH)
    os.makedirs(out_dir, exist_ok=True)

    parquet_files = sorted(glob.glob(os.path.join(ENRICHED_DIR, "enriched_*.parquet")))
    total = len(parquet_files)
    print(f"Step 5/5 — Building hourly distribution from {total} files...")

    chunks = []
    for i, path in enumerate(parquet_files, 1):
        chunks.append(aggregate_file(path))
        print(f"  [{i}/{total}] done")

    hourly = pd.concat(chunks, ignore_index=True)
    hourly["date"] = pd.to_datetime(hourly["date"])

    # Re-aggregate in case different files had overlapping (team, date, hour) combos
    hourly = hourly.groupby(
        ["lga", "ward", "healthFacility", "date", "hour", "cycleIndex"],
        as_index=False,
    ).agg(
        delivery_count   = ("delivery_count",   "sum"),
        impossible_count = ("impossible_count", "sum"),
        night_count      = ("night_count",      "sum"),
        worker_count     = ("worker_count",     "sum"),
    )

    hourly.to_parquet(OUT_PATH, index=False)
    print(f"Step 5 complete — {len(hourly):,} hourly rows → {OUT_PATH}\n")


if __name__ == "__main__":
    main()
