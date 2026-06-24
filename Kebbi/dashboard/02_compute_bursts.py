"""
Step 2: Add burst-window flag to each enriched parquet (in-place rewrite).

A burst = any 10 consecutive records within a worker-day where total elapsed time < 5 min.
Burst detection resets at session boundaries (gaps > SESSION_BREAK_MINUTES already
encoded as session_id in step 1).
"""

import sys
import glob
import os
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from utils.constants import BURST_WINDOW_SIZE, BURST_WINDOW_MAX_MINUTES, SESSION_BREAK_MINUTES

ENRICHED_DIR = os.path.join(os.path.dirname(__file__), "aggregated", "enriched")


def detect_bursts(group: pd.DataFrame) -> pd.Series:
    """
    Return a boolean Series (same index as group) marking records inside a burst window.
    Works within a single (worker, date, session_id) group.
    """
    times = group["time"].values.astype("datetime64[s]").astype("int64")  # seconds
    n = len(times)
    in_burst = np.zeros(n, dtype=bool)
    w = BURST_WINDOW_SIZE
    max_sec = BURST_WINDOW_MAX_MINUTES * 60.0

    if n < w:
        return pd.Series(in_burst, index=group.index)

    for i in range(n - w + 1):
        elapsed = (times[i + w - 1] - times[i])
        if elapsed <= max_sec:
            in_burst[i: i + w] = True

    return pd.Series(in_burst, index=group.index)


def process_file(path: str) -> None:
    df = pd.read_parquet(path)
    df["time"] = pd.to_datetime(df["time"])

    # Sort within each worker-day-session before burst detection
    df = df.sort_values(["userName", "date", "session_id", "time"])

    burst_flags = (
        df.groupby(["userName", "date", "session_id"], group_keys=False)
          .apply(detect_bursts)
    )
    df["flag_burst"] = burst_flags.values
    df.to_parquet(path, index=False)


def main():
    parquet_files = sorted(glob.glob(os.path.join(ENRICHED_DIR, "enriched_*.parquet")))
    total = len(parquet_files)
    print(f"Step 2/5 — Computing burst flags across {total} parquet files...")

    for i, path in enumerate(parquet_files, 1):
        import pyarrow.parquet as pq
        schema_cols = pq.read_schema(path).names
        if "flag_burst" in schema_cols:
            print(f"  [{i}/{total}] enriched_{i} — skipped (already has burst flags)")
            continue
        process_file(path)
        print(f"  [{i}/{total}] enriched_{i} — burst flags added")

    print("Step 2 complete.\n")


if __name__ == "__main__":
    main()
