# pip install elasticsearch openpyxl
"""
Ingest distance_outliers_v2.xlsx into Elasticsearch.

Creates one index: touchpoint_distance_outliers  (~69K docs, one row per worker-day)

Usage:
  1. Fill in the config variables below.
  2. Start your ES port-forward: kubectl port-forward svc/elasticsearch 9200:9200 -n <namespace>
  3. source ../venv/bin/activate && python ingest_distance_to_es.py
"""

import os
import sys
import datetime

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

# ── Index ─────────────────────────────────────────────────────────────────────
INDEX_NAME = "touchpoint_distance_outliers"

# ── Path ──────────────────────────────────────────────────────────────────────
_BASE      = os.path.dirname(os.path.abspath(__file__))
EXCEL_PATH = os.path.join(_BASE, "distance_outliers_v2.xlsx")

BULK_CHUNK = 2000

# ── ES mapping ────────────────────────────────────────────────────────────────
_DATE_FMT = "strict_date_optional_time||epoch_millis"

_CAMPAIGN_PROPS = {
    "campaignType":       {"type": "keyword"},
    "campaignStartDate":  {"type": "date", "format": _DATE_FMT},
    "campaignEndDate":    {"type": "date", "format": _DATE_FMT},
    "country":            {"type": "keyword"},
    "state":              {"type": "keyword"},
}

MAPPING = {
    "properties": {
        "userName":                  {"type": "keyword"},
        "date":                      {"type": "date", "format": _DATE_FMT},
        "lga":                       {"type": "keyword"},
        "ward":                      {"type": "keyword"},
        "healthFacility":            {"type": "keyword"},
        "community":                 {"type": "keyword"},
        "total_distance_km":         {"type": "float"},
        "median_distance_km":        {"type": "float"},
        "low_threshold_km":          {"type": "float"},
        "high_threshold_km":         {"type": "float"},
        "deviation_km":              {"type": "float"},
        "deviation_pct":             {"type": "float"},
        "households_visited":        {"type": "integer"},
        "distance_per_household_km": {"type": "float"},
        "avg_accuracy_m":            {"type": "float"},
        "accuracy_pct":              {"type": "float"},
        "label":                     {"type": "keyword"},
        **_CAMPAIGN_PROPS,
    }
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _campaign_meta():
    return {
        "campaignType":       CAMPAIGN_TYPE,
        "campaignStartDate":  CAMPAIGN_START_DATE or None,
        "campaignEndDate":    CAMPAIGN_END_DATE or None,
        "country":            COUNTRY,
        "state":              STATE,
    }


def _coerce(val):
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(val, pd.Timestamp):
        return val.isoformat()
    if isinstance(val, (datetime.date, datetime.datetime)):
        return val.isoformat()
    if hasattr(val, "item"):
        return val.item()
    return val


def _actions(df, meta):
    for _, row in df.iterrows():
        doc = {k: _coerce(v) for k, v in row.items()}
        doc.update(meta)
        yield {"_index": INDEX_NAME, "_source": doc}


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    auth = (ES_USERNAME, ES_PASSWORD) if ES_USERNAME else None
    es   = Elasticsearch(ES_HOST, basic_auth=auth, verify_certs=False)

    try:
        info = es.info()
        print(f"Connected to Elasticsearch {info['version']['number']} at {ES_HOST}\n")
    except Exception as exc:
        print(f"Cannot connect to Elasticsearch: {exc}", file=sys.stderr)
        sys.exit(1)

    # Create index
    resp = es.indices.create(index=INDEX_NAME, body={"mappings": MAPPING}, ignore=400)
    if resp.get("acknowledged"):
        print(f"Created index '{INDEX_NAME}'")
    else:
        print(f"Index '{INDEX_NAME}' already exists — skipping creation")

    # Load all 99 date sheets from Excel
    print(f"\nLoading {EXCEL_PATH}...")
    xl     = pd.ExcelFile(EXCEL_PATH)
    frames = [pd.read_excel(xl, sheet_name=s) for s in xl.sheet_names]
    df     = pd.concat(frames, ignore_index=True)
    total  = len(df)
    print(f"Loaded {total:,} rows from {len(xl.sheet_names)} sheets\n")

    # Bulk index
    meta    = _campaign_meta()
    indexed = errors = 0

    for ok, info in es_helpers.streaming_bulk(
        es,
        _actions(df, meta),
        chunk_size=BULK_CHUNK,
        raise_on_error=False,
    ):
        if ok:
            indexed += 1
        else:
            errors += 1
            if errors <= 5:
                print(f"  [error] {info}", file=sys.stderr)
        if indexed % 10_000 == 0 and indexed > 0:
            print(f"  {indexed:,} / {total:,}  ({100 * indexed / total:.1f}%)")

    print(f"\nDone — {indexed:,} docs indexed, {errors} errors")
    print(f"\nVerify: curl -k -u {ES_USERNAME or 'elastic'}:<password> {ES_HOST}/{INDEX_NAME}/_count")


if __name__ == "__main__":
    main()
