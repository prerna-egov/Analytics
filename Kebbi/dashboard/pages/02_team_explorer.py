"""
Page 2 — Team Explorer

Shows:
- Work hour heatmap (worker × hour, filterable by team)
- Risk leaderboard (sortable table of all workers)
- Team comparison bar chart
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

st.set_page_config(page_title="Team Explorer", layout="wide")
st.title("Team Explorer")

if "wd_df" not in st.session_state:
    st.warning("Please open the app from the main page to load filters.")
    st.stop()

wd_df = st.session_state["wd_df"]
w_df  = st.session_state["w_df"]
hr_df = st.session_state["hr_df"]

# ── Team comparison ───────────────────────────────────────────────────────────
st.subheader("Which teams have the most suspicious activity?")

team_risk = wd_df.groupby("healthFacility").agg(
    total_worker_days = ("userName",     "count"),
    high_risk_days    = ("risk_band",    lambda x: (x == "High Risk").sum()),
    suspicious_days   = ("risk_band",    lambda x: (x == "Suspicious").sum()),
    total_deliveries  = ("total_deliveries", "sum"),
    total_impossible  = ("impossible_intervals", "sum"),
).reset_index()
team_risk["pct_high_risk"] = 100 * team_risk["high_risk_days"] / team_risk["total_worker_days"].clip(lower=1)

fig_team = go.Figure()
fig_team.add_bar(x=team_risk["healthFacility"], y=team_risk["high_risk_days"],   name="High Risk days",   marker_color="#e74c3c")
fig_team.add_bar(x=team_risk["healthFacility"], y=team_risk["suspicious_days"],  name="Suspicious days",  marker_color="#e67e22")
fig_team.update_layout(
    barmode="stack",
    xaxis_title="Health Facility", yaxis_title="Worker-days",
    height=350,
    legend=dict(orientation="h", y=1.1),
)
st.plotly_chart(fig_team, use_container_width=True)

# ── Work hour heatmap ─────────────────────────────────────────────────────────
st.subheader("When does each worker record deliveries?")
st.caption("Rows = workers, columns = hour of day. Red cells in the 10pm–5am range are suspicious.")

teams_avail = sorted(wd_df["healthFacility"].dropna().unique())
sel_team_heat = st.selectbox("Select health facility for heatmap", teams_avail)

hr_team = hr_df[hr_df["healthFacility"] == sel_team_heat].copy()
if hr_team.empty:
    st.info("No data for this health facility in the current filter selection.")
else:
    # Get workers in this health facility
    workers = sorted(wd_df[wd_df["healthFacility"] == sel_team_heat]["userName"].unique())

    pivot = hr_team.groupby(["healthFacility", "hour"])["delivery_count"].sum().reset_index()
    pivot_wide = pivot.pivot(index="healthFacility", columns="hour", values="delivery_count").fillna(0)

    st.info(
        "Showing health facility-level hourly activity. "
        "For per-worker detail, use the **Worker Drilldown** page."
    )

    all_hours = list(range(24))
    for h in all_hours:
        if h not in pivot_wide.columns:
            pivot_wide[h] = 0
    pivot_wide = pivot_wide[sorted(pivot_wide.columns)]

    fig_heat = px.imshow(
        pivot_wide,
        labels=dict(x="Hour of Day", y="Health Facility", color="Deliveries"),
        color_continuous_scale="Blues",
        aspect="auto",
    )
    fig_heat.add_vrect(x0=-0.5, x1=4.5,   fillcolor="red", opacity=0.07, line_width=0)
    fig_heat.add_vrect(x0=21.5, x1=23.5,  fillcolor="red", opacity=0.07, line_width=0)
    fig_heat.update_layout(height=250)
    st.plotly_chart(fig_heat, use_container_width=True)

# ── Risk leaderboard ──────────────────────────────────────────────────────────
st.subheader("Worker Risk Leaderboard")
st.caption("Sort by any column. Focus follow-up on workers with High Risk or Suspicious scores.")

BAND_EMOJI = {"Normal": "🟢", "Watch": "🟡", "Suspicious": "🟠", "High Risk": "🔴"}

leaderboard = w_df[[
    "userName", "lga", "ward", "healthFacility",
    "active_days", "total_deliveries", "avg_daily_deliveries",
    "total_impossible", "high_risk_days", "peak_backfill_score", "overall_risk_band",
]].copy()

leaderboard["Risk"] = leaderboard["overall_risk_band"].map(lambda b: f"{BAND_EMOJI.get(b, '')} {b}")
leaderboard["Avg deliveries/day"] = leaderboard["avg_daily_deliveries"].round(1)
leaderboard = leaderboard.rename(columns={
    "userName":          "Worker ID",
    "lga":               "LGA",
    "ward":              "Ward",
    "healthFacility":    "Health Facility",
    "active_days":       "Active days",
    "total_deliveries":  "Total touchpoints",
    "total_impossible":  "Impossible intervals",
    "high_risk_days":    "High Risk days",
    "peak_backfill_score": "Peak score",
})
leaderboard = leaderboard.drop(columns=["overall_risk_band", "avg_daily_deliveries"])
leaderboard = leaderboard.sort_values("Peak score", ascending=False)

st.dataframe(leaderboard, use_container_width=True, height=500)
