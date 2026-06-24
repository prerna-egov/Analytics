"""
Kebbi Field Worker Delivery Analytics Dashboard

Run: streamlit run app.py
"""

import os
import sys
import streamlit as st
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))

st.set_page_config(
    page_title="Kebbi CDD Delivery Analytics",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)

AGG_DIR = os.path.join(os.path.dirname(__file__), "aggregated")


@st.cache_data(show_spinner="Loading data...")
def load_data():
    wd  = pd.read_parquet(os.path.join(AGG_DIR, "summary_worker_day.parquet"))
    w   = pd.read_parquet(os.path.join(AGG_DIR, "summary_worker.parquet"))
    hr  = pd.read_parquet(os.path.join(AGG_DIR, "summary_hourly.parquet"))

    wd["date"] = pd.to_datetime(wd["date"])
    hr["date"] = pd.to_datetime(hr["date"])
    return wd, w, hr


def pipeline_not_run():
    st.error("Aggregated data not found. Please run the pipeline first:")
    st.code("python run_pipeline.py", language="bash")
    st.stop()


# Check data exists
if not os.path.exists(os.path.join(AGG_DIR, "summary_worker_day.parquet")):
    pipeline_not_run()

wd_df, w_df, hr_df = load_data()

# ── Sidebar filters ─────────────────────────────────────────────────────────
st.sidebar.title("Filters")

lgas = sorted(w_df["lga"].dropna().unique())
sel_lgas = st.sidebar.multiselect("LGA", lgas, default=lgas)

wards = sorted(w_df[w_df["lga"].isin(sel_lgas)]["ward"].dropna().unique())
sel_wards = st.sidebar.multiselect("Ward", wards, default=wards)

health_facilities = sorted(w_df[
    w_df["lga"].isin(sel_lgas) & w_df["ward"].isin(sel_wards)
]["healthFacility"].dropna().unique())
sel_facilities = st.sidebar.multiselect("Health Facility", health_facilities, default=health_facilities)

cycles = sorted(hr_df["cycleIndex"].dropna().unique().tolist())
sel_cycles = st.sidebar.multiselect("Cycle", [int(c) for c in cycles], default=[int(c) for c in cycles])

date_min = wd_df["date"].min().date()
date_max = wd_df["date"].max().date()
sel_dates = st.sidebar.date_input("Date range", value=(date_min, date_max), min_value=date_min, max_value=date_max)

risk_bands = ["Normal", "Watch", "Suspicious", "High Risk"]
sel_risks = st.sidebar.multiselect("Risk band", risk_bands, default=risk_bands)

# ── Apply filters ────────────────────────────────────────────────────────────
def filter_wd(df):
    mask = (
        df["lga"].isin(sel_lgas) &
        df["ward"].isin(sel_wards) &
        df["healthFacility"].isin(sel_facilities) &
        df["risk_band"].isin(sel_risks)
    )
    if len(sel_dates) == 2:
        mask &= (df["date"].dt.date >= sel_dates[0]) & (df["date"].dt.date <= sel_dates[1])
    return df[mask]

def filter_w(df):
    return df[
        df["lga"].isin(sel_lgas) &
        df["ward"].isin(sel_wards) &
        df["healthFacility"].isin(sel_facilities) &
        df["overall_risk_band"].isin(sel_risks)
    ]

def filter_hr(df):
    mask = (
        df["lga"].isin(sel_lgas) &
        df["ward"].isin(sel_wards) &
        df["healthFacility"].isin(sel_facilities) &
        df["cycleIndex"].isin(sel_cycles)
    )
    if len(sel_dates) == 2:
        mask &= (df["date"].dt.date >= sel_dates[0]) & (df["date"].dt.date <= sel_dates[1])
    return df[mask]

# Store filtered views in session state so pages can access them
st.session_state["wd_df"]  = filter_wd(wd_df)
st.session_state["w_df"]   = filter_w(w_df)
st.session_state["hr_df"]  = filter_hr(hr_df)
st.session_state["agg_dir"] = AGG_DIR

# ── Landing page ─────────────────────────────────────────────────────────────
st.title("Kebbi CDD Delivery Analytics")
st.markdown(
    "Use the **sidebar** to filter by LGA, ward, health facility, cycle, and date range. "
    "Navigate to a page using the left sidebar."
)

wd = st.session_state["wd_df"]
w  = st.session_state["w_df"]

col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Total touchpoints", f"{wd['total_deliveries'].sum():,.0f}")
col2.metric("Active workers", f"{w['userName'].nunique():,}")
col3.metric("Active days covered", f"{wd['date'].nunique():,}")
col4.metric("High Risk worker-days",
            f"{(wd['risk_band'] == 'High Risk').sum():,}",
            delta=f"{100*(wd['risk_band']=='High Risk').mean():.1f}% of days",
            delta_color="inverse")
col5.metric("Records with impossible intervals",
            f"{wd['impossible_intervals'].sum():,.0f}",
            delta=f"{100*wd['impossible_intervals'].sum()/max(wd['total_deliveries'].sum(),1):.2f}% of all records",
            delta_color="inverse")

st.markdown("---")
st.markdown(
    "### What to look for\n"
    "- **Red (High Risk)** rows in the leaderboard → investigate those workers first\n"
    "- **Night deliveries** (10pm–5am) → not realistic field work\n"
    "- **Impossible intervals** (< 30 sec between households) → clear sign of backfilling\n"
    "- **Burst windows** → many records entered in a very short time\n\n"
    "Navigate to **Team Explorer** or **Worker Drilldown** to dig deeper."
)
