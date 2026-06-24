import pandas as pd
import glob
import os

# -----------------------------
# CONFIG
# -----------------------------
INPUT_FOLDER = "/home/prerna/Health/Burundi/analysis/scripts/kebbi-analysis/stock_data"
OUTPUT_FILE = "stock_reconciliation_report_v2.xlsx"

# -----------------------------
# LOAD MULTIPLE FILES
# -----------------------------
all_files = glob.glob(os.path.join(INPUT_FOLDER, "stock_data_*.csv"))

df_list = []

for file in all_files:
    print(f"Reading: {file}")
    temp_df = pd.read_csv(file)
    df_list.append(temp_df)

# Combine all files
df = pd.concat(df_list, ignore_index=True)

print(f"Total records loaded: {len(df)}")

# -----------------------------
# CLEAN + PREPARE
# -----------------------------
def normalize_flow(row):
    if row["eventType"] == "DISPATCHED":
        return pd.Series({
            "from_facility": row["facilityName"],
            "to_facility": row["transactingFacilityName"]
        })
    elif row["eventType"] == "RECEIVED":
        return pd.Series({
            "from_facility": row["transactingFacilityName"],
            "to_facility": row["facilityName"]
        })
    else:
        return pd.Series({
            "from_facility": None,
            "to_facility": None
        })

df[["from_facility", "to_facility"]] = df.apply(normalize_flow, axis=1)

df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
df["timestamp"] = df["timestamp"].dt.tz_localize(None)

df = df.dropna(subset=["timestamp", "physicalCount"])

df["physicalCount"] = pd.to_numeric(df["physicalCount"], errors="coerce").fillna(0)

# -----------------------------
# CREATE FLOW KEY
# -----------------------------
df["flow"] = (
    df["productName"].astype(str) + "|" +
    df["from_facility"].astype(str) + "|" +
    df["to_facility"].astype(str)
)

# -----------------------------
# SORT BY TIME
# -----------------------------
df = df.sort_values(["flow", "timestamp"])

# -----------------------------
# SIGNED QUANTITY
# -----------------------------
df["qty"] = df["physicalCount"]

df.loc[df["eventType"] == "RECEIVED", "qty"] *= -1

# -----------------------------
# RUNNING BALANCE
# -----------------------------
df["running_balance"] = df.groupby("flow")["qty"].cumsum()

# -----------------------------
# TIME GAP ANALYSIS
# -----------------------------
df["prev_time"] = df.groupby("flow")["timestamp"].shift(1)
df["time_diff"] = df["timestamp"] - df["prev_time"]

# -----------------------------
# SUMMARY
# -----------------------------
summary = df.groupby("flow").agg(
    product=("productName", "first"),
    from_facility=("from_facility", "first"),
    to_facility=("to_facility", "first"),
    lga=("lga", "first"),
    ward=("ward", "first"),
    healthFacility=("healthFacility", "first"),
    total_dispatched=("qty", lambda x: x[x > 0].sum()),
    total_received=("qty", lambda x: -x[x < 0].sum()),
    final_balance=("running_balance", "last"),
    last_event_time=("timestamp", "max"),
).reset_index()

summary["total_received"] = summary["total_received"].fillna(0)

# -----------------------------
# FILTER MISMATCHES
# -----------------------------
mismatch = summary[summary["final_balance"] != 0]

# -----------------------------
# NEGATIVE BALANCE
# -----------------------------
negative_balance = df[df["running_balance"] < 0]

# -----------------------------
# SAVE TO EXCEL
# -----------------------------
with pd.ExcelWriter(OUTPUT_FILE, engine="openpyxl") as writer:
    df.to_excel(writer, sheet_name="Full Timeline", index=False)
    summary.to_excel(writer, sheet_name="Summary", index=False)
    mismatch.to_excel(writer, sheet_name="Mismatches", index=False)
    negative_balance.to_excel(writer, sheet_name="Negative Balance Issues", index=False)

print(f"Report generated: {OUTPUT_FILE}")
