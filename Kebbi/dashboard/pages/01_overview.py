"""
Page 1 — Program Overview

Shows:
- Deliveries by hour of day (bar chart, colored by team)
- Interval distribution histogram (log scale, annotated zones)
- Daily delivery trend over time
"""

import os
import sys
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from utils.constants import IMPOSSIBLE_INTERVAL_MIN, SHORT_INTERVAL_MIN, SESSION_BREAK_MINUTES

st.set_page_config(page_title="Program Overview", layout="wide")
st.title("Program Overview")

if "hr_df" not in st.session_state:
    st.warning("Please open the app from the main page to load filters.")
    st.stop()

hr_df = st.session_state["hr_df"]
wd_df = st.session_state["wd_df"]

# ── 1. Deliveries by Hour of Day ─────────────────────────────────────────────
st.subheader("When are deliveries being recorded?")
st.caption(
    "Each bar = total deliveries in that hour. "
    "The red zone (10pm–5am) is outside normal working hours — records here are suspicious."
)

hour_agg = hr_df.groupby("hour", as_index=False)["delivery_count"].sum()

fig_hour = px.bar(
    hour_agg, x="hour", y="delivery_count",
    labels={"hour": "Hour of Day", "delivery_count": "Number of Deliveries"},
    color_discrete_sequence=["#2980b9"],
)
# Shade night hours
fig_hour.add_vrect(x0=-0.5, x1=4.5,  fillcolor="red", opacity=0.1, line_width=0, annotation_text="Night", annotation_position="top left")
fig_hour.add_vrect(x0=21.5, x1=23.5, fillcolor="red", opacity=0.1, line_width=0)
fig_hour.update_layout(xaxis=dict(tickmode="linear", tick0=0, dtick=1), height=350)
st.plotly_chart(fig_hour, use_container_width=True)

# ── 2. Deliveries over time ──────────────────────────────────────────────────
st.subheader("Daily delivery volume over the campaign")

daily = wd_df.groupby("date", as_index=False)["total_deliveries"].sum()
fig_trend = px.line(
    daily, x="date", y="total_deliveries",
    labels={"date": "Date", "total_deliveries": "Deliveries"},
    color_discrete_sequence=["#16a085"],
)
fig_trend.update_layout(height=300)
st.plotly_chart(fig_trend, use_container_width=True)

# ── 3. Interval Distribution ─────────────────────────────────────────────────
st.subheader("How fast are deliveries being recorded? (Interval Distribution)")
st.caption(
    "Each delivery's gap since the previous one by the same worker. "
    "The **red zone** (< 30 seconds) is physically impossible — workers can't visit two separate households that fast."
)
st.markdown(
    "| Zone | Interval | Interpretation |\n"
    "|------|----------|----------------|\n"
    "| 🔴 Impossible | < 0.5 min | Backfilling — cannot be real |\n"
    "| 🟠 Suspicious | 0.5 – 1 min | Very unlikely in field conditions |\n"
    "| 🟢 Normal | 1 – 30 min | Typical household delivery pace |\n"
    "| 🟡 Gap | 30 – 240 min | Lunch / travel to remote area |\n"
    "| ⚪ Long gap | > 240 min | End of day / cross-session |"
)

# Load interval sample from enriched parquets for histogram
enriched_dir = os.path.join(st.session_state["agg_dir"], "enriched")
if os.path.exists(enriched_dir):
    import glob
    sample_files = sorted(glob.glob(os.path.join(enriched_dir, "enriched_*.parquet")))[:5]  # first 5 files
    iv_frames = [pd.read_parquet(f, columns=["interval_minutes"]) for f in sample_files]
    iv_series = pd.concat(iv_frames)["interval_minutes"].dropna()
    iv_series = iv_series[iv_series > 0]  # exclude zeros

    fig_hist = px.histogram(
        iv_series[iv_series <= 1440],  # cap at 24 hours for readability
        nbins=200, log_x=True,
        labels={"value": "Interval (minutes)", "count": "Number of Records"},
        color_discrete_sequence=["#8e44ad"],
    )
    fig_hist.add_vline(x=IMPOSSIBLE_INTERVAL_MIN, line_color="red",    line_dash="dash", annotation_text="Impossible (0.5 min)", annotation_position="top right")
    fig_hist.add_vline(x=SHORT_INTERVAL_MIN,      line_color="orange", line_dash="dash", annotation_text="Suspicious (1 min)")
    fig_hist.add_vline(x=30,                      line_color="green",  line_dash="dot",  annotation_text="Lunch start (30 min)")
    fig_hist.add_vline(x=SESSION_BREAK_MINUTES,   line_color="gray",   line_dash="dot",  annotation_text="Session end (240 min)")
    fig_hist.add_vrect(x0=0.01, x1=IMPOSSIBLE_INTERVAL_MIN, fillcolor="red", opacity=0.1, line_width=0)
    fig_hist.update_layout(height=400, showlegend=False)
    st.plotly_chart(fig_hist, use_container_width=True)
    st.caption("Note: Showing a sample of the data (first 5 files). Distribution shape is representative of the full dataset.")
else:
    st.info("Run the pipeline first to see the interval distribution chart.")
