"""
Page 3 — Worker Drilldown

Shows for a selected worker + date:
- Session timeline (dot plot, color by interval flag)
- Summary stats for that day
- All records table
"""

import os
import sys
import glob
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from utils.constants import IMPOSSIBLE_INTERVAL_MIN, SHORT_INTERVAL_MIN

st.set_page_config(page_title="Worker Drilldown", layout="wide")
st.title("Worker Drilldown")

if "w_df" not in st.session_state:
    st.warning("Please open the app from the main page to load filters.")
    st.stop()

w_df  = st.session_state["w_df"]
wd_df = st.session_state["wd_df"]

# ── Worker selection ──────────────────────────────────────────────────────────
workers = sorted(w_df["userName"].unique())
sel_worker = st.selectbox("Select worker", workers)

worker_days = wd_df[wd_df["userName"] == sel_worker].copy()
worker_days = worker_days.sort_values("date")

if worker_days.empty:
    st.info("No data for this worker in the current filter selection.")
    st.stop()

# Show worker summary
wrow = w_df[w_df["userName"] == sel_worker].iloc[0]
col1, col2, col3, col4 = st.columns(4)
col1.metric("Total touchpoints", f"{int(wrow['total_deliveries']):,}")
col2.metric("Active days",        f"{int(wrow['active_days'])}")
col3.metric("Impossible intervals", f"{int(wrow['total_impossible'])}")
col4.metric("Peak risk score",    f"{int(wrow['peak_backfill_score'])}/100",
            delta=wrow["overall_risk_band"])

# ── Day selection ─────────────────────────────────────────────────────────────
sel_date = st.selectbox(
    "Select a day to inspect",
    sorted(worker_days["date"].dt.date.unique(), reverse=True),
    format_func=lambda d: d.strftime("%A, %d %b %Y"),
)

day_row = worker_days[worker_days["date"].dt.date == sel_date].iloc[0]

col1, col2, col3, col4 = st.columns(4)
col1.metric("Deliveries this day", int(day_row["total_deliveries"]))
col2.metric("Impossible intervals", int(day_row["impossible_intervals"]))
col3.metric("Night records", int(day_row["night_records"]))
col4.metric("Backfill score", f"{int(day_row['backfill_score'])}/100",
            delta=day_row["risk_band"])

# ── Load raw records for this worker-day ─────────────────────────────────────
enriched_dir = os.path.join(st.session_state["agg_dir"], "enriched")
parquet_files = sorted(glob.glob(os.path.join(enriched_dir, "enriched_*.parquet")))

@st.cache_data(show_spinner="Loading records for this worker...")
def load_worker_day(worker_id: str, target_date):
    frames = []
    for path in parquet_files:
        try:
            df = pd.read_parquet(path, columns=[
                "userName", "date", "time", "interval_minutes",
                "flag_impossible", "flag_short", "flag_night", "flag_burst",
                "cycleIndex", "uniqueBeneficiaryId", "session_id",
            ])
            subset = df[(df["userName"] == worker_id) & (df["date"] == str(target_date))]
            if not subset.empty:
                frames.append(subset)
        except Exception:
            pass
    return pd.concat(frames).sort_values("time") if frames else pd.DataFrame()

if not parquet_files:
    st.info("Enriched parquet files not found — run the pipeline to enable the session timeline.")
    st.stop()

raw = load_worker_day(sel_worker, sel_date)

if raw.empty:
    st.info("No raw records found for this worker on this day in the enriched files.")
    st.stop()

raw["time"] = pd.to_datetime(raw["time"])
raw["interval_minutes"] = pd.to_numeric(raw["interval_minutes"], errors="coerce")

# ── Session timeline ──────────────────────────────────────────────────────────
st.subheader("Session timeline — when was each delivery recorded?")
st.caption(
    "Each dot = one delivery. "
    "🔴 Red = impossible gap (< 30 sec). "
    "🟠 Orange = suspicious (< 1 min). "
    "🟢 Green = normal. "
    "Gaps show lunch / travel breaks."
)

def classify(row):
    if pd.isna(row["interval_minutes"]):
        return "First of day"
    if row["interval_minutes"] < IMPOSSIBLE_INTERVAL_MIN:
        return "Impossible"
    if row["interval_minutes"] < SHORT_INTERVAL_MIN:
        return "Suspicious"
    return "Normal"

raw["category"] = raw.apply(classify, axis=1)

color_map = {
    "Impossible":   "#e74c3c",
    "Suspicious":   "#e67e22",
    "Normal":       "#27ae60",
    "First of day": "#7f8c8d",
}

fig_tl = go.Figure()
for cat, color in color_map.items():
    sub = raw[raw["category"] == cat]
    if sub.empty:
        continue
    fig_tl.add_trace(go.Scatter(
        x=sub["time"],
        y=[cat] * len(sub),
        mode="markers",
        name=cat,
        marker=dict(color=color, size=8),
        hovertemplate=(
            "<b>%{x}</b><br>"
            "Interval: %{customdata[0]:.2f} min<br>"
            "Beneficiary: %{customdata[1]}<br>"
            "Session: %{customdata[2]}"
            "<extra></extra>"
        ),
        customdata=sub[["interval_minutes", "uniqueBeneficiaryId", "session_id"]].values,
    ))

fig_tl.update_layout(
    height=350,
    xaxis_title="Time of day",
    yaxis=dict(categoryorder="array", categoryarray=["Normal", "Suspicious", "Impossible", "First of day"]),
    legend=dict(orientation="h", y=1.15),
)
st.plotly_chart(fig_tl, use_container_width=True)

# ── Interval histogram for this day ──────────────────────────────────────────
iv = raw["interval_minutes"].dropna()
if not iv.empty:
    fig_iv = px.histogram(iv[iv > 0], nbins=50, log_x=True,
                          labels={"value": "Interval (minutes)", "count": "Records"},
                          color_discrete_sequence=["#8e44ad"])
    fig_iv.add_vline(x=IMPOSSIBLE_INTERVAL_MIN, line_color="red",    line_dash="dash")
    fig_iv.add_vline(x=SHORT_INTERVAL_MIN,      line_color="orange", line_dash="dash")
    fig_iv.update_layout(height=250, title="Interval distribution for this day")
    st.plotly_chart(fig_iv, use_container_width=True)

# ── Records table ─────────────────────────────────────────────────────────────
st.subheader("All records for this day")
display = raw[["time", "interval_minutes", "category", "cycleIndex", "session_id", "uniqueBeneficiaryId"]].copy()
display = display.rename(columns={
    "time":                "Timestamp",
    "interval_minutes":    "Gap (min)",
    "category":            "Flag",
    "cycleIndex":          "Cycle",
    "session_id":          "Session",
    "uniqueBeneficiaryId": "Beneficiary ID",
})
display["Gap (min)"] = display["Gap (min)"].round(3)
st.dataframe(display, use_container_width=True, height=400)
