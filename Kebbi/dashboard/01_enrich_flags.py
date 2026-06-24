"""
Step 1: Read each split CSV, add hierarchy columns + per-record flags, write as parquet.

Input:  split_output/touchpoint_with_intervals_N.csv  (N = 1..55)
Output: aggregated/enriched/enriched_N.parquet
"""

import sys
import glob
import os
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from utils.constants import (
    IMPOSSIBLE_INTERVAL_MIN, SHORT_INTERVAL_MIN,
    NIGHT_HOURS, TWILIGHT_HOURS, SESSION_BREAK_MINUTES, CROSS_CYCLE_GAP_MINUTES,
)

SPLIT_DIR = os.path.join(os.path.dirname(__file__), "..", "split_output_v2")
OUT_DIR   = os.path.join(os.path.dirname(__file__), "aggregated", "enriched")


def process_file(csv_path: str, out_path: str) -> None:
    df = pd.read_csv(
        csv_path,
        parse_dates=["time", "prev_time"],
        dtype={"interval_minutes": "float64", "cycleIndex": "Int64"},
        low_memory=False,
    )

    # Time features
    df["date"]          = df["time"].dt.date
    df["hour"]          = df["time"].dt.hour
    df["minute_of_day"] = df["time"].dt.hour * 60 + df["time"].dt.minute

    # Per-record flags
    iv = df["interval_minutes"]
    df["flag_impossible"] = iv.lt(IMPOSSIBLE_INTERVAL_MIN) & iv.notna()
    df["flag_short"]      = iv.lt(SHORT_INTERVAL_MIN)      & iv.notna()
    df["flag_night"]      = df["hour"].isin(NIGHT_HOURS)
    df["flag_twilight"]   = df["hour"].isin(TWILIGHT_HOURS)
    df["flag_long_gap"]   = iv.gt(SESSION_BREAK_MINUTES) & iv.lt(CROSS_CYCLE_GAP_MINUTES) & iv.notna()

    # Session ID per worker (increments when gap > SESSION_BREAK_MINUTES)
    df = df.sort_values(["userName", "time"])
    session_break = iv.gt(SESSION_BREAK_MINUTES).fillna(True)  # first delivery = new session
    df["session_id"] = session_break.groupby(df["userName"]).cumsum().astype("int32")

    df.to_parquet(out_path, index=False)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    csv_files = sorted(glob.glob(os.path.join(SPLIT_DIR, "touchpoint_with_intervals_*.csv")))
    total = len(csv_files)
    print(f"Step 1/5 — Enriching {total} CSV files...")

    for i, csv_path in enumerate(csv_files, 1):
        stem = os.path.splitext(os.path.basename(csv_path))[0]
        out_path = os.path.join(OUT_DIR, f"enriched_{stem.split('_')[-1]}.parquet")
        if os.path.exists(out_path):
            print(f"  [{i}/{total}] {stem} — skipped (already exists)")
            continue
        process_file(csv_path, out_path)
        print(f"  [{i}/{total}] {stem} → enriched_{stem.split('_')[-1]}.parquet")

    print("Step 1 complete.\n")


if __name__ == "__main__":
    main()
