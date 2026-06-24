# pip install elasticsearch
"""
Ingest all parquet outputs into Elasticsearch.

Four indices are created:
  kebbi_enriched_records    — all 55 enriched per-record parquets  (~5.4M docs)
  kebbi_summary_worker_day  — one row per worker-day               (~71K docs)
  kebbi_summary_worker      — one row per worker                   (~5K docs)
  kebbi_summary_hourly      — one row per (facility, date, hour)   (~124K docs)

Usage:
  1. Fill in the config variables below.
  2. Start your ES port-forward: kubectl port-forward svc/elasticsearch 9200:9200 -n <namespace>
  3. python ingest_to_es.py
"""

import glob
import math
import os
import sys

import pandas as pd
from elasticsearch import Elasticsearch
from elasticsearch import helpers as es_helpers

# ── Connection ────────────────────────────────────────────────────────────────
ES_HOST     = "https://localhost:9200"
ES_USERNAME = "elastic"
ES_PASSWORD = "ZDRlODI0MTA3MWZiMTFlZmFk"

# ── Campaign metadata (appended to every document) ───────────────────────────
CAMPAIGN_TYPE       = "SMC"
CAMPAIGN_START_DATE = "2025-07-10"   # ISO format: YYYY-MM-DD
CAMPAIGN_END_DATE   = "2025-09-15"   # ISO format: YYYY-MM-DD
COUNTRY             = "Nigeria"
STATE = "Kebbi"

# ── Index names ───────────────────────────────────────────────────────────────
INDEX_ENRICHED   = "touchpoint_enriched_records"
INDEX_WORKER_DAY = "touchpoint_summary_worker_day"
INDEX_WORKER     = "touchpoint_summary_worker"
INDEX_HOURLY     = "touchpoint_summary_hourly"

# ── Paths ─────────────────────────────────────────────────────────────────────
_BASE = os.path.dirname(os.path.abspath(__file__))
AGG   = os.path.join(_BASE, "aggregated")

ENRICHED_GLOB    = os.path.join(AGG, "enriched", "enriched_*.parquet")
WORKER_DAY_PATH  = os.path.join(AGG, "summary_worker_day.parquet")
WORKER_PATH      = os.path.join(AGG, "summary_worker.parquet")
HOURLY_PATH      = os.path.join(AGG, "summary_hourly.parquet")

BULK_CHUNK = 2000

# ── ES index mappings ─────────────────────────────────────────────────────────
_DATE_FMT = "strict_date_optional_time||epoch_millis"
_CAMPAIGN_PROPS = {
    "campaignType":       {"type": "keyword"},
    "campaignStartDate":  {"type": "date", "format": _DATE_FMT},
    "campaignEndDate":    {"type": "date", "format": _DATE_FMT},
    "country":            {"type": "keyword"},
    "state" : {"type": "keyword"},
}

MAPPINGS = {
    INDEX_ENRICHED: {
        "properties": {
            "userName":            {"type": "keyword"},
            "uniqueBeneficiaryId": {"type": "keyword"},
            "cycleIndex":          {"type": "integer"},
            "lga":                 {"type": "keyword"},
            "ward":                {"type": "keyword"},
            "healthFacility":      {"type": "keyword"},
            "community":           {"type": "keyword"},
            "taskType":            {"type": "keyword"},
            "createdTime":         {"type": "long"},
            "administrationStatus":{"type": "keyword"},
            "time":                {"type": "date", "format": _DATE_FMT},
            "prev_time":           {"type": "date", "format": _DATE_FMT},
            "interval_minutes":    {"type": "float"},
            "date":                {"type": "date", "format": _DATE_FMT},
            "hour":                {"type": "integer"},
            "minute_of_day":       {"type": "integer"},
            "session_id":          {"type": "integer"},
            "flag_impossible":     {"type": "boolean"},
            "flag_short":          {"type": "boolean"},
            "flag_night":          {"type": "boolean"},
            "flag_twilight":       {"type": "boolean"},
            "flag_long_gap":       {"type": "boolean"},
            "flag_burst":          {"type": "boolean"},
            **_CAMPAIGN_PROPS,
        }
    },
    INDEX_WORKER_DAY: {
        "properties": {
            "userName":              {"type": "keyword"},
            "date":                  {"type": "date", "format": _DATE_FMT},
            "lga":                   {"type": "keyword"},
            "ward":                  {"type": "keyword"},
            "healthFacility":        {"type": "keyword"},
            "total_deliveries":      {"type": "integer"},
            "first_delivery_time":   {"type": "date", "format": _DATE_FMT},
            "last_delivery_time":    {"type": "date", "format": _DATE_FMT},
            "night_records":         {"type": "integer"},
            "impossible_intervals":  {"type": "integer"},
            "short_intervals":       {"type": "integer"},
            "session_count":         {"type": "integer"},
            "cycle_indices":         {"type": "integer"},
            "communities":           {"type": "keyword"},
            "has_burst_window":      {"type": "boolean"},
            "active_minutes":        {"type": "float"},
            "pct_short_intervals":   {"type": "float"},
            "pct_night":             {"type": "float"},
            "has_dense_session":     {"type": "boolean"},
            "backfill_score":        {"type": "integer"},
            "risk_band":             {"type": "keyword"},
            "risk_color":            {"type": "keyword"},
            **_CAMPAIGN_PROPS,
        }
    },
    INDEX_WORKER: {
        "properties": {
            "userName":             {"type": "keyword"},
            "lga":                  {"type": "keyword"},
            "ward":                 {"type": "keyword"},
            "healthFacility":       {"type": "keyword"},
            "active_days":          {"type": "integer"},
            "total_deliveries":     {"type": "integer"},
            "avg_daily_deliveries": {"type": "float"},
            "max_daily_deliveries": {"type": "integer"},
            "total_impossible":     {"type": "integer"},
            "total_night_records":  {"type": "integer"},
            "high_risk_days":       {"type": "integer"},
            "suspicious_days":      {"type": "integer"},
            "avg_backfill_score":   {"type": "float"},
            "peak_backfill_score":  {"type": "integer"},
            "first_active_date":    {"type": "date", "format": _DATE_FMT},
            "last_active_date":     {"type": "date", "format": _DATE_FMT},
            "pct_high_risk_days":   {"type": "float"},
            "overall_risk_band":    {"type": "keyword"},
            "overall_risk_color":   {"type": "keyword"},
            **_CAMPAIGN_PROPS,
        }
    },
    INDEX_HOURLY: {
        "properties": {
            "lga":             {"type": "keyword"},
            "ward":            {"type": "keyword"},
            "healthFacility":  {"type": "keyword"},
            "date":            {"type": "date", "format": _DATE_FMT},
            "hour":            {"type": "integer"},
            "cycleIndex":      {"type": "integer"},
            "delivery_count":  {"type": "integer"},
            "impossible_count":{"type": "integer"},
            "night_count":     {"type": "integer"},
            "worker_count":    {"type": "integer"},
            **_CAMPAIGN_PROPS,
        }
    },
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _campaign_meta():
    return {
        "campaignType":       CAMPAIGN_TYPE,
        "campaignStartDate":  CAMPAIGN_START_DATE or None,
        "campaignEndDate":    CAMPAIGN_END_DATE or None,
        "country":            COUNTRY,
        "state" : STATE,
    }


def _coerce(val):
    """Convert a single pandas value to a JSON-serialisable Python type."""
    if val is None:
        return None
    # NaT / NaN
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    # Timestamps → ISO string
    if isinstance(val, pd.Timestamp):
        return val.isoformat()
    # date objects
    import datetime
    if isinstance(val, datetime.date):
        return val.isoformat()
    # numpy / pandas booleans
    if hasattr(val, "item"):
        return val.item()
    # lists (cycle_indices etc.) — recurse
    if isinstance(val, list):
        return [_coerce(v) for v in val]
    return val


def serialize_row(row: pd.Series, meta: dict) -> dict:
    doc = {k: _coerce(v) for k, v in row.items()}
    doc.update(meta)
    return doc


def create_index(es: Elasticsearch, index_name: str, mappings: dict) -> None:
    resp = es.indices.create(
        index=index_name,
        body={"mappings": mappings},
        ignore=400,
    )
    if resp.get("acknowledged"):
        print(f"  Created index '{index_name}'")
    else:
        print(f"  Index '{index_name}' already exists — skipping creation")


# ── Ingest functions ──────────────────────────────────────────────────────────

def _bulk_actions(df: pd.DataFrame, index_name: str, meta: dict):
    for _, row in df.iterrows():
        yield {
            "_index": index_name,
            "_source": serialize_row(row, meta),
        }


def ingest_enriched(es: Elasticsearch) -> int:
    files = sorted(glob.glob(ENRICHED_GLOB))
    if not files:
        print(f"  [enriched] No parquet files found at {ENRICHED_GLOB}")
        return 0

    meta = _campaign_meta()
    total_indexed = 0

    # Count total rows across all files for progress display
    print(f"  [enriched] {len(files)} parquet files found — counting rows...")
    total_rows = sum(
        len(pd.read_parquet(f, columns=["userName"])) for f in files
    )
    print(f"  [enriched] {total_rows:,} records to index")

    def _generator():
        for f in files:
            df = pd.read_parquet(f)
            yield from _bulk_actions(df, INDEX_ENRICHED, meta)

    for ok, info in es_helpers.streaming_bulk(
        es,
        _generator(),
        chunk_size=BULK_CHUNK,
        raise_on_error=False,
    ):
        if ok:
            total_indexed += 1
        else:
            print(f"  [enriched] Failed doc: {info}", file=sys.stderr)
        if total_indexed % 50_000 == 0 and total_indexed > 0:
            pct = 100 * total_indexed / max(total_rows, 1)
            print(f"  [enriched] {total_indexed:,} / {total_rows:,} ({pct:.1f}%)")

    return total_indexed


def ingest_parquet(es: Elasticsearch, path: str, index_name: str) -> int:
    if not os.path.exists(path):
        print(f"  [{index_name}] File not found: {path}")
        return 0

    meta  = _campaign_meta()
    df    = pd.read_parquet(path)
    total = len(df)
    print(f"  [{index_name}] {total:,} rows to index")

    indexed = 0
    errors  = 0
    for ok, info in es_helpers.streaming_bulk(
        es,
        _bulk_actions(df, index_name, meta),
        chunk_size=BULK_CHUNK,
        raise_on_error=False,
    ):
        if ok:
            indexed += 1
        else:
            errors += 1
            if errors <= 5:
                print(f"  [{index_name}] Failed doc: {info}", file=sys.stderr)

    return indexed


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    # Validate campaign variables are set
    missing = [k for k, v in [
        ("CAMPAIGN_TYPE", CAMPAIGN_TYPE),
        ("CAMPAIGN_START_DATE", CAMPAIGN_START_DATE),
        ("CAMPAIGN_END_DATE", CAMPAIGN_END_DATE),
        ("COUNTRY", COUNTRY),
        ("STATE", STATE),
    ] if not v]
    if missing:
        print(f"Warning: the following campaign fields are empty: {', '.join(missing)}")
        print("Documents will be indexed with empty string / null for those fields.\n")

    # Connect
    auth = (ES_USERNAME, ES_PASSWORD) if ES_USERNAME else None
    es   = Elasticsearch(ES_HOST, basic_auth=auth,  verify_certs=False,)

    try:
        info = es.info()
        print(f"Connected to Elasticsearch {info['version']['number']} at {ES_HOST}\n")
    except Exception as exc:
        print(f"Could not connect to Elasticsearch at {ES_HOST}: {exc}", file=sys.stderr)
        sys.exit(1)

    # Create indices
    print("Creating indices...")
    for idx_name, mapping in MAPPINGS.items():
        create_index(es, idx_name, mapping)
    print()

    # Ingest
    results = {}

    print("Indexing enriched records (this may take several minutes)...")
    results[INDEX_ENRICHED] = ingest_enriched(es)
    print(f"  [enriched] Done — {results[INDEX_ENRICHED]:,} docs indexed\n")

    print("Indexing summary_worker_day...")
    results[INDEX_WORKER_DAY] = ingest_parquet(es, WORKER_DAY_PATH, INDEX_WORKER_DAY)
    print(f"  [worker_day] Done — {results[INDEX_WORKER_DAY]:,} docs indexed\n")

    print("Indexing summary_worker...")
    results[INDEX_WORKER] = ingest_parquet(es, WORKER_PATH, INDEX_WORKER)
    print(f"  [worker] Done — {results[INDEX_WORKER]:,} docs indexed\n")

    print("Indexing summary_hourly...")
    results[INDEX_HOURLY] = ingest_parquet(es, HOURLY_PATH, INDEX_HOURLY)
    print(f"  [hourly] Done — {results[INDEX_HOURLY]:,} docs indexed\n")

    # Summary
    total = sum(results.values())
    print("=" * 50)
    print("Ingestion complete")
    print(f"  {INDEX_ENRICHED:<30} {results[INDEX_ENRICHED]:>10,}")
    print(f"  {INDEX_WORKER_DAY:<30} {results[INDEX_WORKER_DAY]:>10,}")
    print(f"  {INDEX_WORKER:<30} {results[INDEX_WORKER]:>10,}")
    print(f"  {INDEX_HOURLY:<30} {results[INDEX_HOURLY]:>10,}")
    print(f"  {'TOTAL':<30} {total:>10,}")
    print("=" * 50)


if __name__ == "__main__":
    main()
