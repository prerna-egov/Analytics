"""
Step 3: Aggregate enriched parquets → summary_worker_day.parquet

One row per (worker, date). ~50K rows total. This is the backbone of the dashboard.
"""

import sys
import glob
import os
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from utils.constants import HIGH_DAILY_COUNT, DENSE_SESSION_COUNT, DENSE_SESSION_MAX_HOURS
from utils.backfill_score import compute_backfill_score, score_to_risk_band

ENRICHED_DIR = os.path.join(os.path.dirname(__file__), "aggregated", "enriched")
OUT_PATH     = os.path.join(os.path.dirname(__file__), "aggregated", "summary_worker_day.parquet")


def aggregate_file(path: str) -> pd.DataFrame:
    df = pd.read_parquet(path)
    df["time"] = pd.to_datetime(df["time"])

    grp = df.groupby(["userName", "date", "lga", "ward", "healthFacility"])

    agg = grp.agg(
        total_deliveries      = ("userName",         "count"),
        first_delivery_time   = ("time",             "min"),
        last_delivery_time    = ("time",             "max"),
        night_records         = ("flag_night",        "sum"),
        impossible_intervals  = ("flag_impossible",   "sum"),
        short_intervals       = ("flag_short",        "sum"),
        session_count         = ("session_id",        "nunique"),
        cycle_indices         = ("cycleIndex",        lambda x: sorted(x.dropna().unique().tolist())),
        communities           = ("community",         lambda x: ", ".join(sorted(x.dropna().unique()))),
    ).reset_index()

    # Burst flag: any record in a burst for this worker-day
    if "flag_burst" in df.columns:
        burst_agg = grp["flag_burst"].any().reset_index(name="has_burst_window")
        agg = agg.merge(burst_agg, on=["userName", "date", "lga", "ward", "healthFacility"], how="left")
    else:
        agg["has_burst_window"] = False

    # Derived metrics
    agg["active_minutes"] = (
        (agg["last_delivery_time"] - agg["first_delivery_time"])
        .dt.total_seconds() / 60
    )
    agg["pct_short_intervals"] = (agg["short_intervals"] / agg["total_deliveries"]).fillna(0)
    agg["pct_night"]           = (agg["night_records"]   / agg["total_deliveries"]).fillna(0)

    # Dense session flag: many records, short active span
    agg["has_dense_session"] = (
        (agg["total_deliveries"] >= DENSE_SESSION_COUNT) &
        (agg["active_minutes"]   <= DENSE_SESSION_MAX_HOURS * 60)
    )

    # Composite backfill score
    agg["backfill_score"] = agg.apply(
        lambda r: compute_backfill_score(
            has_impossible_interval = r["impossible_intervals"] > 0,
            has_burst_window        = bool(r["has_burst_window"]),
            night_record_fraction   = r["pct_night"],
            daily_count             = r["total_deliveries"],
            has_dense_session       = bool(r["has_dense_session"]),
        ),
        axis=1,
    )
    agg[["risk_band", "risk_color"]] = agg["backfill_score"].apply(
        lambda s: pd.Series(score_to_risk_band(s))
    )

    return agg


def main():
    out_dir = os.path.dirname(OUT_PATH)
    os.makedirs(out_dir, exist_ok=True)

    parquet_files = sorted(glob.glob(os.path.join(ENRICHED_DIR, "enriched_*.parquet")))
    total = len(parquet_files)
    print(f"Step 3/5 — Aggregating {total} files to worker-day summary...")

    chunks = []
    for i, path in enumerate(parquet_files, 1):
        chunks.append(aggregate_file(path))
        print(f"  [{i}/{total}] done")

    summary = pd.concat(chunks, ignore_index=True)
    summary["date"] = pd.to_datetime(summary["date"])
    summary.to_parquet(OUT_PATH, index=False)
    print(f"Step 3 complete — {len(summary):,} worker-day rows → {OUT_PATH}\n")


if __name__ == "__main__":
    main()
