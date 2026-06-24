"""
Step 4: Aggregate summary_worker_day.parquet → summary_worker.parquet

One row per worker. ~5K rows. Drives the risk leaderboard.
"""

import sys
import os
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from utils.backfill_score import score_to_risk_band

WD_PATH  = os.path.join(os.path.dirname(__file__), "aggregated", "summary_worker_day.parquet")
OUT_PATH = os.path.join(os.path.dirname(__file__), "aggregated", "summary_worker.parquet")


def main():
    print("Step 4/5 — Aggregating to worker-level summary...")
    wd = pd.read_parquet(WD_PATH)

    grp = wd.groupby(["userName", "lga", "ward", "healthFacility"])

    summary = grp.agg(
        active_days           = ("date",              "nunique"),
        total_deliveries      = ("total_deliveries",  "sum"),
        avg_daily_deliveries  = ("total_deliveries",  "mean"),
        max_daily_deliveries  = ("total_deliveries",  "max"),
        total_impossible      = ("impossible_intervals", "sum"),
        total_night_records   = ("night_records",     "sum"),
        high_risk_days        = ("risk_band",         lambda x: (x == "High Risk").sum()),
        suspicious_days       = ("risk_band",         lambda x: (x == "Suspicious").sum()),
        avg_backfill_score    = ("backfill_score",    "mean"),
        peak_backfill_score   = ("backfill_score",    "max"),
        first_active_date     = ("date",              "min"),
        last_active_date      = ("date",              "max"),
    ).reset_index()

    summary["pct_high_risk_days"] = (summary["high_risk_days"] / summary["active_days"]).fillna(0)

    summary[["overall_risk_band", "overall_risk_color"]] = summary["peak_backfill_score"].apply(
        lambda s: pd.Series(score_to_risk_band(int(s)))
    )

    summary.to_parquet(OUT_PATH, index=False)
    print(f"Step 4 complete — {len(summary):,} workers → {OUT_PATH}\n")


if __name__ == "__main__":
    main()
