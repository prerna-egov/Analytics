# pip install elasticsearch openpyxl pandas
"""
Ingest the Summary sheet of stock_reconciliation_report.xlsx into Elasticsearch.

Creates one index: stock_reconciliation_summary  (16K docs, one row per stock flow)

Derived fields added at ingest time:
  lga               — extracted from from_facility (e.g. "Aleiro LGA Facility" → "Aleiro")
  is_reconciled     — true when final_balance == 0
  reconciliation_pct — total_received / total_dispatched * 100
  mismatch_type     — "Reconciled" | "Excess Received" | "Shortfall"

Usage:
  1. Fill in the config variables below.
  2. Start your ES port-forward: kubectl port-forward svc/elasticsearch 9200:9200 -n <namespace>
  3. source ../venv/bin/activate && python ingest_stock_reconciliation_to_es.py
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
INDEX_NAME = "stock_reconciliation_summary"

# ── Path ──────────────────────────────────────────────────────────────────────
_BASE      = os.path.dirname(os.path.abspath(__file__))
EXCEL_PATH = os.path.join(_BASE, "stock_reconciliation_report_v2.xlsx")

BULK_CHUNK = 2000

# ── ES mapping ────────────────────────────────────────────────────────────────
_DATE_FMT = "strict_date_optional_time||epoch_millis"

MAPPING = {
    "properties": {
        "flow":                {"type": "keyword"},
        "product":             {"type": "keyword"},
        "from_facility":       {"type": "keyword"},
        "to_facility":         {"type": "keyword"},
        "total_dispatched":    {"type": "integer"},
        "total_received":      {"type": "integer"},
        "final_balance":       {"type": "integer"},
        "last_event_time":     {"type": "date", "format": _DATE_FMT},
        # geographic
        "lga":                 {"type": "keyword"},
        "ward":                {"type": "keyword"},
        "healthFacility":      {"type": "keyword"},
        # derived
        "is_reconciled":       {"type": "boolean"},
        "reconciliation_pct":  {"type": "float"},
        "mismatch_type":       {"type": "keyword"},
        # campaign
        "campaignType":        {"type": "keyword"},
        "campaignStartDate":   {"type": "date", "format": _DATE_FMT},
        "campaignEndDate":     {"type": "date", "format": _DATE_FMT},
        "country":             {"type": "keyword"},
        "state":               {"type": "keyword"},
    }
}

# ── Helpers ───────────────────────────────────────────────────────────────────

def _mismatch_type(balance):
    if balance == 0:
        return "Reconciled"
    if balance < 0:
        return "Excess Received"
    return "Shortfall"


def _recon_pct(dispatched, received):
    if not dispatched or dispatched == 0:
        return None
    return round(received / dispatched * 100, 2)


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
    if isinstance(val, pd.Timestamp):
        return val.isoformat()
    if hasattr(val, "item"):
        return val.item()
    return val


def _actions(df, meta):
    for _, row in df.iterrows():
        doc = {k: _coerce(v) for k, v in row.items()}

        balance    = doc.get("final_balance") or 0
        dispatched = doc.get("total_dispatched") or 0
        received   = doc.get("total_received") or 0

        doc["is_reconciled"]     = (balance == 0)
        doc["reconciliation_pct"] = _recon_pct(dispatched, received)
        doc["mismatch_type"]     = _mismatch_type(balance)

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

    print(f"\nLoading Summary sheet from {EXCEL_PATH}...")
    df    = pd.read_excel(EXCEL_PATH, sheet_name="Summary")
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
