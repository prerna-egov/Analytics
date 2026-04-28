import pandas as pd
import glob
from shapely.geometry import MultiPoint

# -----------------------------
# 1. Load all CSV files
# -----------------------------
files = glob.glob("/home/admin1/Downloads/SMC-20260427T093914Z-3-001/SMC/Project Task Index/project_task_data/*.csv")
df = pd.concat([pd.read_csv(file) for file in files], ignore_index=True)

print(f"Total records loaded: {len(df)}")

# -----------------------------
# 2. Keep required fields
# -----------------------------
df = df[[
    "userName",
    "uniqueBeneficiaryId",
    "ward",
    "latitude",
    "longitude",
    "administrationStatus"
]]

# -----------------------------
# 3. Filter only actual coverage
# -----------------------------
df = df[df["administrationStatus"] == "ADMINISTRATION_SUCCESS"]

# Drop nulls
df = df.dropna(subset=["userName", "uniqueBeneficiaryId", "ward", "latitude", "longitude"])

# -----------------------------
# 4. Population per user per ward
# -----------------------------
user_pop = df.groupby(
    ["userName", "ward"]
)["uniqueBeneficiaryId"].nunique().reset_index()

user_pop.columns = ["userName", "ward", "population_covered"]

# -----------------------------
# 5. Area covered per user per ward
# -----------------------------
area_list = []

for (user, ward), group in df.groupby(["userName", "ward"]):
    points = list(zip(group["longitude"], group["latitude"]))
    
    if len(points) < 3:
        area = 0
    else:
        area = MultiPoint(points).convex_hull.area

    area_list.append({
        "userName": user,
        "ward": ward,
        "area_covered": area
    })

area_df = pd.DataFrame(area_list)

# -----------------------------
# 6. Merge population + area
# -----------------------------
result = user_pop.merge(area_df, on=["userName", "ward"], how="left")

# -----------------------------
# 7. Save output
# -----------------------------
result.to_csv("user_area_population_coverage.csv", index=False)

print("Done ✅")
print(result.head())