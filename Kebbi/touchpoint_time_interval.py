import pandas as pd
import glob

# 1. Load all CSV files
files = glob.glob("/home/prerna/Health/Burundi/analysis/scripts/kebbi-analysis/project_task_data_updated/*.csv")
df = pd.concat([pd.read_csv(file) for file in files], ignore_index=True)

# 2. Keep required fields
df = df[[
    "lga",
    "ward",
    "healthFacility",
    "community",
    "userName",
    "taskType",
    "createdTime",
    "uniqueBeneficiaryId",
    "cycleIndex",
    "administrationStatus"
]]

# 3. Filter touchpoints and actual coverage
df = df[df["taskType"].isin(["DELIVERY"])]
df = df[df["administrationStatus"] == "ADMINISTRATION_SUCCESS"]

# 4. Take earliest time per beneficiary (per user + cycle)
df = df.sort_values("createdTime")
df = df.groupby(
    ["userName", "uniqueBeneficiaryId", "cycleIndex"],
    as_index=False
).first()

# 5. Convert time
df["time"] = pd.to_datetime(df["createdTime"], unit="ms")

# 6. Sort
df = df.sort_values(["userName", "time"])

# 7. Calculate interval
df["prev_time"] = df.groupby("userName")["time"].shift(1)
df["interval_minutes"] = (df["time"] - df["prev_time"]).dt.total_seconds() / 60

# 8. Save output
df.to_csv("touchpoint_with_intervals_with_boundary.csv", index=False)

print("Done ✅")