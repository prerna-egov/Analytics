import math
import glob
import pandas as pd
from shapely.geometry import MultiPoint

# -----------------------------
# 1. Load all CSV files
# -----------------------------
files = glob.glob("/home/prerna/Health/Burundi/analysis/scripts/kebbi-analysis/project_task_data_updated/*.csv")
df = pd.concat([pd.read_csv(file) for file in files], ignore_index=True)

print(f"Total records loaded: {len(df)}")

# -----------------------------
# 2. Keep required fields
# -----------------------------
df = df[[
    "userName",
    "uniqueBeneficiaryId",
    "lga",
    "ward",
    "healthFacility",
    "community",
    "cycleIndex",
    "latitude",
    "longitude",
    "administrationStatus"
]]

# -----------------------------
# 3. Filter only actual coverage
# -----------------------------
df = df[df["administrationStatus"] == "ADMINISTRATION_SUCCESS"]

df = df.dropna(subset=["userName", "uniqueBeneficiaryId", "lga", "ward", "healthFacility", "community", "cycleIndex", "latitude", "longitude"])

# -----------------------------
# 4. Population per user per ward per cycle
# -----------------------------
GROUP_KEYS = ["userName", "lga", "ward", "healthFacility", "community", "cycleIndex"]

user_pop = df.groupby(GROUP_KEYS)["uniqueBeneficiaryId"].nunique().reset_index()
user_pop.columns = GROUP_KEYS + ["population_covered"]

# -----------------------------
# 5. Area covered per user per ward per cycle (km²)
#    Grouping by cycle keeps the GPS point window to ~7-10 days,
#    preventing cross-cycle GPS outliers from inflating the hull.
#    Convex hull on GPS points → square degrees → km²
#    Conversion: 1° lat ≈ 111.32 km; 1° lon ≈ 111.32 × cos(lat) km
# -----------------------------
area_list = []

for key, group in df.groupby(GROUP_KEYS):
    user, lga, ward, hf, community, cycle = key
    points   = list(zip(group["longitude"], group["latitude"]))
    mean_lat = group["latitude"].mean()

    if len(points) < 3:
        area_deg2 = 0.0
    else:
        area_deg2 = MultiPoint(points).convex_hull.area

    lat_km   = 111.32
    lon_km   = 111.32 * math.cos(math.radians(mean_lat))
    area_km2 = round(area_deg2 * lat_km * lon_km, 4)

    area_list.append({
        "userName":       user,
        "lga":            lga,
        "ward":           ward,
        "healthFacility": hf,
        "community":      community,
        "cycleIndex":     cycle,
        "area_km2":       area_km2,
    })

area_df = pd.DataFrame(area_list)

# -----------------------------
# 6. Merge population + area
# -----------------------------
result = user_pop.merge(area_df, on=GROUP_KEYS, how="left")

# -----------------------------
# 7. Save output
# -----------------------------
output = "user_area_population_coverage_v2.csv"
result.to_csv(output, index=False)

print(f"Done — {len(result):,} rows written to {output}")
print(result.head())
