"""
Page 4 — Backfill Analysis

Shows:
- Workers with the most impossible intervals (ranked)
- Night records distribution by team
- Flagged worker-days table (exportable)
- Explanation of scoring methodology
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

st.set_page_config(page_title="Backfill Analysis", layout="wide")
st.title("Backfill Analysis")

if "wd_df" not in st.session_state:
    st.warning("Please open the app from the main page to load filters.")
    st.stop()

wd_df = st.session_state["wd_df"]
w_df  = st.session_state["w_df"]

# ── Score methodology explainer ───────────────────────────────────────────────
with st.expander("How is the Backfill Score calculated?"):
    st.markdown("""
The **Backfill Score** (0-100) is a composite indicator for each worker-day.
It combines five signals:

| Signal | Weight | What it means |
|--------|--------|---------------|
| Impossible interval | 30 | Any interval < 30 sec between households (physically impossible) |
| Burst window | 20 | 10+ consecutive records within 5 minutes total |
| Night records | 20 | Fraction of that day's records submitted between 10pm and 5am |
| Over-count | 15 | More than 570 deliveries in a single day |
| Dense session | 15 | 50+ records in under 2 hours of active time |

**Score bands:**
- 🟢 0–20: Normal
- 🟡 21–40: Watch (worth monitoring)
- 🟠 41–60: Suspicious (consider follow-up)
- 🔴 61–100: High Risk (prioritise investigation)

All thresholds are configurable in `dashboard/utils/constants.py`.
A worker-day can score 0 even if they work fast — the flags must co-occur to reach high scores.
""")

st.markdown("---")

# ── Top workers by impossible intervals ──────────────────────────────────────
st.subheader("Workers with the most physically-impossible intervals")
st.caption("An impossible interval (< 30 seconds between two different households) cannot happen in real field work.")

top_impossible = w_df[["userName", "lga", "healthFacility", "total_deliveries",
                        "total_impossible", "overall_risk_band"]].copy()
top_impossible["impossible_%"] = (100 * top_impossible["total_impossible"] / top_impossible["total_deliveries"].clip(lower=1)).round(2)
top_impossible = top_impossible.sort_values("total_impossible", ascending=False).head(30)

fig_imp = px.bar(
    top_impossible, x="userName", y="total_impossible",
    color="overall_risk_band",
    color_discrete_map={"Normal": "#27ae60", "Watch": "#f1c40f", "Suspicious": "#e67e22", "High Risk": "#e74c3c"},
    labels={"userName": "Worker", "total_impossible": "Impossible interval count", "overall_risk_band": "Risk band"},
    hover_data=["lga", "healthFacility", "impossible_%"],
)
fig_imp.update_layout(height=400, xaxis_tickangle=-45)
st.plotly_chart(fig_imp, use_container_width=True)

# ── Night records by team ─────────────────────────────────────────────────────
st.subheader("Night-hour submissions by team")
st.caption("Deliveries recorded between 10pm and 5am — outside any realistic field work window.")

team_night = wd_df.groupby("healthFacility").agg(
    total_night   = ("night_records",     "sum"),
    total_records = ("total_deliveries",  "sum"),
).reset_index()
team_night["night_%"] = (100 * team_night["total_night"] / team_night["total_records"].clip(lower=1)).round(2)
team_night = team_night.sort_values("total_night", ascending=False)

fig_night = px.bar(
    team_night, x="healthFacility", y="total_night",
    hover_data=["night_%"],
    labels={"healthFacility": "Health Facility", "total_night": "Night records"},
    color_discrete_sequence=["#2c3e50"],
)
fig_night.update_layout(height=350)
st.plotly_chart(fig_night, use_container_width=True)

# ── Flagged worker-days table ─────────────────────────────────────────────────
st.subheader("Flagged worker-days (score ≥ 40)")

threshold = st.slider("Minimum backfill score to show", 0, 100, 40, step=5)

flagged = wd_df[wd_df["backfill_score"] >= threshold][[
    "date", "userName", "lga", "ward", "healthFacility",
    "total_deliveries", "impossible_intervals", "short_intervals",
    "night_records", "has_burst_window", "backfill_score", "risk_band",
]].copy().sort_values("backfill_score", ascending=False)

flagged["date"] = flagged["date"].dt.strftime("%Y-%m-%d")
flagged = flagged.rename(columns={
    "date":                  "Date",
    "userName":              "Worker ID",
    "lga":                   "LGA",
    "ward":                  "Ward",
    "healthFacility":        "Health Facility",
    "total_deliveries":      "Deliveries",
    "impossible_intervals":  "Impossible gaps",
    "short_intervals":       "Short gaps",
    "night_records":         "Night records",
    "has_burst_window":      "Burst detected",
    "backfill_score":        "Score",
    "risk_band":             "Risk Band",
})

st.write(f"Showing **{len(flagged):,}** worker-days with score ≥ {threshold}")
st.dataframe(flagged, use_container_width=True, height=500)

csv = flagged.to_csv(index=False).encode("utf-8")
st.download_button(
    label="Download flagged records as CSV",
    data=csv,
    file_name=f"flagged_worker_days_score{threshold}.csv",
    mime="text/csv",
)

# ── Cycle comparison ──────────────────────────────────────────────────────────
st.subheader("Does backfilling get worse across cycles?")

cycle_risk = wd_df.copy()
cycle_risk["cycle"] = cycle_risk["cycle_indices"].apply(
    lambda x: x[0] if isinstance(x, list) and x else None
)
cycle_risk = cycle_risk.dropna(subset=["cycle"])
cycle_agg = cycle_risk.groupby("cycle").agg(
    high_risk_pct = ("risk_band", lambda x: 100 * (x == "High Risk").mean()),
    avg_score     = ("backfill_score", "mean"),
    total_records = ("total_deliveries", "sum"),
).reset_index()

fig_cycle = go.Figure()
fig_cycle.add_bar(x=cycle_agg["cycle"].astype(str), y=cycle_agg["high_risk_pct"],
                  name="% High Risk days", marker_color="#e74c3c")
fig_cycle.add_scatter(x=cycle_agg["cycle"].astype(str), y=cycle_agg["avg_score"],
                      name="Avg backfill score", yaxis="y2",
                      line=dict(color="#8e44ad", width=2), mode="lines+markers")
fig_cycle.update_layout(
    height=350,
    xaxis_title="Cycle",
    yaxis=dict(title="% High Risk worker-days"),
    yaxis2=dict(title="Avg backfill score", overlaying="y", side="right"),
    legend=dict(orientation="h", y=1.1),
)
st.plotly_chart(fig_cycle, use_container_width=True)
