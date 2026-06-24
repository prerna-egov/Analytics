# pip install elasticsearch pandas
"""
Ingest user_area_population_coverage_v2.csv into Elasticsearch.

Creates one index: user_population_coverage  (~5K docs, one row per worker-ward)

Run user_area_population_coverage_v2.py first to generate the input CSV.

Usage:
  1. Fill in the config variables below.
  2. Start your ES port-forward: kubectl port-forward svc/elasticsearch 9200:9200 -n <namespace>
  3. source ../../../../venv/bin/activate && python ingest_population_coverage_to_es.py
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
INDEX_NAME = "user_area_population_coverage"

# ── Path ──────────────────────────────────────────────────────────────────────
_BASE    = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(_BASE, "user_area_population_coverage_v2.csv")

BULK_CHUNK = 1000

# ── ES mapping ────────────────────────────────────────────────────────────────
_DATE_FMT = "strict_date_optional_time||epoch_millis"

MAPPING = {
    "properties": {
        "userName":          {"type": "keyword"},
        "lga":               {"type": "keyword"},
        "ward":              {"type": "keyword"},
        "healthFacility":    {"type": "keyword"},
        "community":         {"type": "keyword"},
        "population_covered": {"type": "integer"},
        "area_km2":          {"type": "float"},
        "campaignType":      {"type": "keyword"},
        "campaignStartDate": {"type": "date", "format": _DATE_FMT},
        "campaignEndDate":   {"type": "date", "format": _DATE_FMT},
        "country":           {"type": "keyword"},
        "state":             {"type": "keyword"},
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

    print(f"\nLoading {CSV_PATH}...")
    df    = pd.read_csv(CSV_PATH)
    total = len(df)
    print(f"Loaded {total:,} rows\n")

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

    print(f"\nDone — {indexed:,} docs indexed, {errors} errors")
    print(f"\nVerify: curl -k -u {ES_USERNAME or 'elastic'}:<password> {ES_HOST}/{INDEX_NAME}/_count")


if __name__ == "__main__":
    main()
