# pip install elasticsearch openpyxl pandas
"""
Ingest consumption_analysis_by_cycle.xlsx into Elasticsearch.

Creates one index: consumption_analysis  (~29K docs, one row per community-cycle)
Each sheet (Cycle_1 … Cycle_4) is loaded and tagged with a cycle number.

Usage:
  1. Fill in the config variables below.
  2. Start your ES port-forward: kubectl port-forward svc/elasticsearch 9200:9200 -n <namespace>
  3. source ../venv/bin/activate && python ingest_consumption_to_es.py
"""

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

# ── Index ─────────────────────────────────────────────────────────────────────
INDEX_NAME = "consumption_analysis"

# ── Path ──────────────────────────────────────────────────────────────────────
_BASE      = os.path.dirname(os.path.abspath(__file__))
EXCEL_PATH = os.path.join(_BASE, "consumption_analysis_by_cycle.xlsx")

# Sheet name → cycle number
CYCLE_SHEETS = {
    "Cycle_1": 1,
    "Cycle_2": 2,
    "Cycle_3": 3,
    "Cycle_4": 4,
}

BULK_CHUNK = 2000

# ── ES mapping ────────────────────────────────────────────────────────────────
_DATE_FMT = "strict_date_optional_time||epoch_millis"

MAPPING = {
    "properties": {
        "state":                   {"type": "keyword"},
        "lga":                     {"type": "keyword"},
        "ward":                    {"type": "keyword"},
        "healthFacility":          {"type": "keyword"},
        "community":               {"type": "keyword"},
        "unique_beneficiaries":    {"type": "integer"},
        "total_quantity":          {"type": "integer"},
        "avg_quantity_per_child":  {"type": "float"},
        "cycle":                   {"type": "integer"},
        "campaignType":            {"type": "keyword"},
        "campaignStartDate":       {"type": "date", "format": _DATE_FMT},
        "campaignEndDate":         {"type": "date", "format": _DATE_FMT},
        "country":                 {"type": "keyword"},
    }
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _campaign_meta():
    return {
        "campaignType":      CAMPAIGN_TYPE,
        "campaignStartDate": CAMPAIGN_START_DATE or None,
        "campaignEndDate":   CAMPAIGN_END_DATE or None,
        "country":           COUNTRY,
        "state":             STATE,
    }


def _coerce(val):
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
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

    resp = es.indices.create(index=INDEX_NAME, body={"mappings": MAPPING}, ignore=400)
    if resp.get("acknowledged"):
        print(f"Created index '{INDEX_NAME}'")
    else:
        print(f"Index '{INDEX_NAME}' already exists — skipping creation")

    print(f"\nLoading {EXCEL_PATH}...")
    frames = []
    for sheet, cycle_num in CYCLE_SHEETS.items():
        df = pd.read_excel(EXCEL_PATH, sheet_name=sheet)
        df["cycle"] = cycle_num
        # Excel sheet has 'healthFacility' stored as a different casing — normalise
        if "healthFacility" not in df.columns and "healthfacility" in df.columns:
            df.rename(columns={"healthfacility": "healthFacility"}, inplace=True)
        frames.append(df)
        print(f"  {sheet}: {len(df):,} rows")

    combined = pd.concat(frames, ignore_index=True)
    total    = len(combined)
    print(f"\nTotal rows: {total:,}\n")

    meta    = _campaign_meta()
    indexed = errors = 0

    for ok, info in es_helpers.streaming_bulk(
        es,
        _actions(combined, meta),
        chunk_size=BULK_CHUNK,
        raise_on_error=False,
    ):
        if ok:
            indexed += 1
        else:
            errors += 1
            if errors <= 5:
                print(f"  [error] {info}", file=sys.stderr)

    print(f"\nDone — {indexed:,} docs indexed, {errors} errors")
    print(f"\nVerify: curl -k -u {ES_USERNAME or 'elastic'}:<password> {ES_HOST}/{INDEX_NAME}/_count")


if __name__ == "__main__":
    main()
