"""
Generate a Kibana saved-objects NDJSON that can be imported via
  Stack Management → Saved Objects → Import

Creates:
  - 1 data view  (touchpoint_distance_outliers)
  - 4 Lens visualizations
  - 1 dashboard  (Distance Outlier Analysis)

Output: kibana_distance_dashboard.ndjson
No external dependencies — stdlib only.
"""

import json
import os
import uuid

INDEX_NAME      = "touchpoint_distance_outliers"
DASHBOARD_TITLE = "Distance Outlier Analysis"
OUTPUT_FILE     = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "kibana_distance_dashboard.ndjson")


def _uid():
    return str(uuid.uuid4())


def _ref_name(layer_id):
    return f"indexpattern-datasource-layer-{layer_id}"


# ── Visualization builders ─────────────────────────────────────────────────────
# Each returns (attributes_dict, references_list) — references live at the
# top level of the saved object, not inside attributes.

def viz_outlier_by_lga(dv_id):
    lid, c_lga, c_lbl, c_cnt = _uid(), _uid(), _uid(), _uid()
    state = {
        "datasourceStates": {
            "formBased": {
                "layers": {
                    lid: {
                        "columnOrder": [c_lga, c_lbl, c_cnt],
                        "columns": {
                            c_lga: {
                                "label": "LGA", "dataType": "string",
                                "operationType": "terms", "sourceField": "lga",
                                "isBucketed": True, "scale": "ordinal",
                                "params": {
                                    "size": 20,
                                    "orderBy": {"type": "column", "columnId": c_cnt},
                                    "orderDirection": "desc",
                                    "otherBucket": False, "missingBucket": False,
                                },
                            },
                            c_lbl: {
                                "label": "Outlier label", "dataType": "string",
                                "operationType": "terms", "sourceField": "label",
                                "isBucketed": True, "scale": "ordinal",
                                "params": {
                                    "size": 5,
                                    "orderBy": {"type": "alphabetical"},
                                    "orderDirection": "asc",
                                    "otherBucket": False, "missingBucket": False,
                                },
                            },
                            c_cnt: {
                                "label": "Count", "dataType": "number",
                                "operationType": "count", "isBucketed": False,
                                "scale": "ratio", "sourceField": "___records___",
                            },
                        },
                        "incompleteColumns": {},
                    }
                }
            }
        },
        "visualization": {
            "legend": {"isVisible": True, "position": "right"},
            "valueLabels": "hide",
            "fittingFunction": "None",
            "preferredSeriesType": "bar_horizontal_stacked",
            "layers": [{
                "layerId": lid, "layerType": "data",
                "seriesType": "bar_horizontal_stacked",
                "xAccessor": c_lga, "accessors": [c_cnt], "splitAccessor": c_lbl,
            }],
        },
        "query": {"language": "kuery", "query": ""},
        "filters": [],
    }
    attrs = {"title": "Outlier Distribution by LGA", "visualizationType": "lnsXY", "state": state}
    refs  = [{"type": "index-pattern", "id": dv_id, "name": _ref_name(lid)}]
    return attrs, refs


def viz_daily_trend(dv_id):
    lid, c_dt, c_lbl, c_cnt = _uid(), _uid(), _uid(), _uid()
    state = {
        "datasourceStates": {
            "formBased": {
                "layers": {
                    lid: {
                        "columnOrder": [c_dt, c_lbl, c_cnt],
                        "columns": {
                            c_dt: {
                                "label": "date", "dataType": "date",
                                "operationType": "date_histogram", "sourceField": "date",
                                "isBucketed": True, "scale": "interval",
                                "params": {"interval": "1d", "includeEmptyRows": True},
                            },
                            c_lbl: {
                                "label": "Outlier label", "dataType": "string",
                                "operationType": "terms", "sourceField": "label",
                                "isBucketed": True, "scale": "ordinal",
                                "params": {
                                    "size": 5,
                                    "orderBy": {"type": "alphabetical"},
                                    "orderDirection": "asc",
                                    "otherBucket": False, "missingBucket": False,
                                },
                            },
                            c_cnt: {
                                "label": "Count", "dataType": "number",
                                "operationType": "count", "isBucketed": False,
                                "scale": "ratio", "sourceField": "___records___",
                            },
                        },
                        "incompleteColumns": {},
                    }
                }
            }
        },
        "visualization": {
            "legend": {"isVisible": True, "position": "right"},
            "valueLabels": "hide",
            "fittingFunction": "None",
            "preferredSeriesType": "line",
            "layers": [{
                "layerId": lid, "layerType": "data", "seriesType": "line",
                "xAccessor": c_dt, "accessors": [c_cnt], "splitAccessor": c_lbl,
            }],
        },
        "query": {"language": "kuery", "query": ""},
        "filters": [],
    }
    attrs = {"title": "Daily Outlier Trend", "visualizationType": "lnsXY", "state": state}
    refs  = [{"type": "index-pattern", "id": dv_id, "name": _ref_name(lid)}]
    return attrs, refs


def viz_top_workers(dv_id):
    lid = _uid()
    c_user, c_lga, c_hf, c_dev, c_dist, c_hh = (
        _uid(), _uid(), _uid(), _uid(), _uid(), _uid()
    )
    state = {
        "datasourceStates": {
            "formBased": {
                "layers": {
                    lid: {
                        "columnOrder": [c_user, c_lga, c_hf, c_dev, c_dist, c_hh],
                        "columns": {
                            c_user: {
                                "label": "Worker", "dataType": "string",
                                "operationType": "terms", "sourceField": "userName",
                                "isBucketed": True, "scale": "ordinal",
                                "params": {
                                    "size": 50,
                                    "orderBy": {"type": "column", "columnId": c_dev},
                                    "orderDirection": "desc",
                                    "otherBucket": False, "missingBucket": False,
                                },
                            },
                            c_lga: {
                                "label": "LGA", "dataType": "string",
                                "operationType": "terms", "sourceField": "lga",
                                "isBucketed": True, "scale": "ordinal",
                                "params": {
                                    "size": 5,
                                    "orderBy": {"type": "alphabetical"},
                                    "orderDirection": "asc",
                                    "otherBucket": False, "missingBucket": False,
                                },
                            },
                            c_hf: {
                                "label": "Health Facility", "dataType": "string",
                                "operationType": "terms", "sourceField": "healthFacility",
                                "isBucketed": True, "scale": "ordinal",
                                "params": {
                                    "size": 5,
                                    "orderBy": {"type": "alphabetical"},
                                    "orderDirection": "asc",
                                    "otherBucket": False, "missingBucket": False,
                                },
                            },
                            c_dev: {
                                "label": "Max deviation (%)", "dataType": "number",
                                "operationType": "max", "sourceField": "deviation_pct",
                                "isBucketed": False, "scale": "ratio",
                                "params": {"emptyAsNull": True},
                            },
                            c_dist: {
                                "label": "Avg distance (km)", "dataType": "number",
                                "operationType": "average", "sourceField": "total_distance_km",
                                "isBucketed": False, "scale": "ratio",
                                "params": {"emptyAsNull": True},
                            },
                            c_hh: {
                                "label": "Total households", "dataType": "number",
                                "operationType": "sum", "sourceField": "households_visited",
                                "isBucketed": False, "scale": "ratio",
                                "params": {"emptyAsNull": True},
                            },
                        },
                        "incompleteColumns": {},
                    }
                }
            }
        },
        "visualization": {
            "columns": [
                {"columnId": c_user},
                {"columnId": c_lga},
                {"columnId": c_hf},
                {"columnId": c_dev,  "isTransposed": False},
                {"columnId": c_dist, "isTransposed": False},
                {"columnId": c_hh,   "isTransposed": False},
            ],
            "layerId": lid,
            "layerType": "data",
            "sorting": {"columnId": c_dev, "direction": "desc"},
        },
        "query": {"language": "kuery",
                  "query": 'label : "High Outlier" or label : "Low Outlier"'},
        "filters": [],
    }
    attrs = {"title": "Top Outlier Workers", "visualizationType": "lnsDatatable", "state": state}
    refs  = [{"type": "index-pattern", "id": dv_id, "name": _ref_name(lid)}]
    return attrs, refs


def viz_distance_by_facility(dv_id):
    lid, c_hf, c_lbl, c_avg = _uid(), _uid(), _uid(), _uid()
    state = {
        "datasourceStates": {
            "formBased": {
                "layers": {
                    lid: {
                        "columnOrder": [c_hf, c_lbl, c_avg],
                        "columns": {
                            c_hf: {
                                "label": "Health Facility", "dataType": "string",
                                "operationType": "terms", "sourceField": "healthFacility",
                                "isBucketed": True, "scale": "ordinal",
                                "params": {
                                    "size": 30,
                                    "orderBy": {"type": "column", "columnId": c_avg},
                                    "orderDirection": "desc",
                                    "otherBucket": False, "missingBucket": False,
                                },
                            },
                            c_lbl: {
                                "label": "Outlier label", "dataType": "string",
                                "operationType": "terms", "sourceField": "label",
                                "isBucketed": True, "scale": "ordinal",
                                "params": {
                                    "size": 5,
                                    "orderBy": {"type": "alphabetical"},
                                    "orderDirection": "asc",
                                    "otherBucket": False, "missingBucket": False,
                                },
                            },
                            c_avg: {
                                "label": "Avg distance (km)", "dataType": "number",
                                "operationType": "average", "sourceField": "total_distance_km",
                                "isBucketed": False, "scale": "ratio",
                                "params": {"emptyAsNull": True},
                            },
                        },
                        "incompleteColumns": {},
                    }
                }
            }
        },
        "visualization": {
            "legend": {"isVisible": True, "position": "right"},
            "valueLabels": "hide",
            "fittingFunction": "None",
            "preferredSeriesType": "bar_stacked",
            "layers": [{
                "layerId": lid, "layerType": "data", "seriesType": "bar_stacked",
                "xAccessor": c_hf, "accessors": [c_avg], "splitAccessor": c_lbl,
            }],
        },
        "query": {"language": "kuery", "query": ""},
        "filters": [],
    }
    attrs = {"title": "Avg Distance by Health Facility", "visualizationType": "lnsXY", "state": state}
    refs  = [{"type": "index-pattern", "id": dv_id, "name": _ref_name(lid)}]
    return attrs, refs


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    objects = []

    # 1. Data view
    dv_id = _uid()
    objects.append({
        "id":         dv_id,
        "type":       "index-pattern",
        "attributes": {
            "title":         INDEX_NAME,
            "name":          "Touchpoint Distance Outliers",
            "timeFieldName": "date",
        },
        "references": [],
        "managed":    False,
    })

    # 2–5. Lens visualizations
    viz_builders = [
        viz_outlier_by_lga,
        viz_daily_trend,
        viz_top_workers,
        viz_distance_by_facility,
    ]
    viz_ids = []
    for builder in viz_builders:
        attrs, refs = builder(dv_id)
        viz_id = _uid()
        viz_ids.append((viz_id, attrs["title"]))
        objects.append({
            "id":                   viz_id,
            "type":                 "lens",
            "typeMigrationVersion": "8.5.0",
            "attributes":           attrs,
            "references":           refs,
            "managed":              False,
        })

    # 6. Dashboard — 2×2 grid (Kibana grid width = 48)
    positions = [
        {"x": 0,  "y": 0,  "w": 24, "h": 15},
        {"x": 24, "y": 0,  "w": 24, "h": 15},
        {"x": 0,  "y": 15, "w": 24, "h": 15},
        {"x": 24, "y": 15, "w": 24, "h": 15},
    ]
    panels    = []
    dash_refs = []
    for i, ((viz_id, title), pos) in enumerate(zip(viz_ids, positions)):
        panel_ref = f"panel_{i}"
        panels.append({
            "version":    "8.5.0",
            "type":       "lens",
            "gridData":   pos,
            "panelIndex": str(i),
            "embeddableConfig": {},
            "panelRefName": panel_ref,
            "title":      title,
        })
        dash_refs.append({"name": panel_ref, "type": "lens", "id": viz_id})

    objects.append({
        "id":   _uid(),
        "type": "dashboard",
        "attributes": {
            "title":       DASHBOARD_TITLE,
            "description": (
                "Distance outlier analysis — High Outlier (GPS glitch / excessive travel) "
                "and Low Outlier (potential fraud) by LGA, health facility, worker, and date."
            ),
            "panelsJSON":  json.dumps(panels),
            "optionsJSON": json.dumps({
                "useMargins": True, "syncColors": True, "hidePanelTitles": False
            }),
            "timeRestore": False,
            "kibanaSavedObjectMeta": {
                "searchSourceJSON": json.dumps({
                    "query": {"language": "kuery", "query": ""}, "filter": []
                })
            },
        },
        "references": dash_refs,
        "managed":    False,
    })

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        for obj in objects:
            f.write(json.dumps(obj) + "\n")

    print(f"Written {len(objects)} saved objects → {OUTPUT_FILE}")
    print("\nTo import:")
    print("  Stack Management → Saved Objects → Import → select kibana_distance_dashboard.ndjson")
    print("  Check 'Overwrite conflicts' if re-importing.")


if __name__ == "__main__":
    main()
