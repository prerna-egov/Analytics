"""
Parse the CDD username hierarchy.

CSV format:  CDD-KB-01-02-03-004
JSON format: CDD/KB/01/02/03/004

Both are normalised to a dict with string fields.
"""

import re

# Format: CDD-KB-[region 2d]-[district 2d]-[team/facility 2d]-[worker 3d]
# e.g.    CDD-KB-01-01-01-015  →  region=01, district=01, team=01, worker_code=015
_PATTERN = re.compile(r"CDD[-/]KB[-/](\d+)[-/](\d+)[-/](\d+)[-/](\d+)", re.IGNORECASE)


def parse_username(name: str) -> dict:
    """Return {region, district, team, worker_code, worker_id} or empty strings on failure."""
    if not isinstance(name, str):
        return {"region": "", "district": "", "team": "", "worker_code": "", "worker_id": ""}
    m = _PATTERN.search(name)
    if not m:
        return {"region": "", "district": "", "team": "", "worker_code": "", "worker_id": ""}
    return {
        "region":      m.group(1),
        "district":    m.group(2),
        "team":        m.group(3),   # facility/team — the natural grouping level
        "worker_code": m.group(4),   # individual worker number within team
        "worker_id":   name,
    }


def add_hierarchy_columns(df):
    """Add region/district/team columns to a DataFrame that has a userName column."""
    import pandas as pd
    parsed = df["userName"].map(parse_username)
    df["region"]      = parsed.map(lambda d: d["region"])
    df["district"]    = parsed.map(lambda d: d["district"])
    df["team"]        = parsed.map(lambda d: d["team"])
    df["worker_code"] = parsed.map(lambda d: d["worker_code"])
    return df
