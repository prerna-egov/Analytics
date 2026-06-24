import geopandas as gpd
import pandas as pd
import matplotlib.pyplot as plt
import glob
import os
from collections import defaultdict
import folium
import json

# -----------------------------
# CONFIG
# -----------------------------
SHAPE_FILE = "/home/prerna/Health/Burundi/analysis/scripts/kebbi-analysis/nigeria_lgas_bh.geojson"
TASK_FOLDER = "/home/prerna/Health/Burundi/analysis/scripts/kebbi-analysis/project_task_data_updated"
TARGET_JSON = "/home/prerna/Health/Burundi/analysis/scripts/kebbi-analysis/lga_level_project_data.json"

LGA_NAME_MAP = {
    "danko/wasagu": "wasagu-danko",
    "arewa": "arewa dandi",
    "bagudo": "bagudu",
    "koko/besse": "koko-besse"
}

def normalize_lga(lga):
    if pd.isna(lga):
        return lga
    
    lga = lga.strip().lower()
    
    return LGA_NAME_MAP.get(lga, lga)

# -----------------------------
# LOAD SHAPEFILE
# -----------------------------
gdf = gpd.read_file(SHAPE_FILE)
gdf = gdf[gdf["state_name"].str.lower() == "kebbi"]
gdf["lga_name"] = gdf["lga_name"].str.strip().str.lower()

# -----------------------------
# LOAD TASK DATA (CHUNKED)
# -----------------------------
use_cols = [
    "lga",
    "administrationStatus",
    "uniqueBeneficiaryId"
]

lga_counts = defaultdict(int)

all_files = glob.glob(os.path.join(TASK_FOLDER, "project_task_data_*.csv"))

for file in all_files:
    print(f"Processing: {file}")
    
    for chunk in pd.read_csv(file, usecols=use_cols, chunksize=100000):
        
        chunk["lga"] = chunk["lga"].apply(normalize_lga)
        
        # Only successful administrations
        chunk = chunk[chunk["administrationStatus"] == "ADMINISTRATION_SUCCESS"]
        
        # Unique beneficiaries
        chunk = chunk.drop_duplicates(subset=["uniqueBeneficiaryId"])
        
        counts = chunk["lga"].value_counts()
        
        for lga, count in counts.items():
            lga_counts[lga] += count

actual_df = pd.DataFrame(list(lga_counts.items()), columns=["lga", "actual"])

# -----------------------------
# LOAD TARGET JSON
# -----------------------------
with open(TARGET_JSON, "r") as f:
    target_json = json.load(f)

records = target_json["hits"]["hits"]

target_data = []

for rec in records:
    data = rec["_source"]["Data"]
    
    lga = data["boundaryHierarchy"]["lga"].strip().lower()
    target = data.get("overallTarget", 0)
    
    target_data.append({
        "lga": lga,
        "target": target
    })

target_df = pd.DataFrame(target_data)
target_df["lga"] = target_df["lga"].apply(normalize_lga)

# -----------------------------
# MERGE ACTUAL + TARGET
# -----------------------------
coverage_df = actual_df.merge(target_df, on="lga", how="left")

coverage_df["target"] = coverage_df["target"].fillna(0)

# -----------------------------
# COVERAGE %
# -----------------------------
coverage_df["coverage"] = (
    coverage_df["actual"] / coverage_df["target"]
) * 100

coverage_df["coverage"] = coverage_df["coverage"].replace([float("inf")], 0)
coverage_df["coverage"] = coverage_df["coverage"].fillna(0)

# Optional cap
coverage_df["coverage"] = coverage_df["coverage"].round(2)


missing = set(coverage_df["lga"]) - set(gdf["lga_name"])
print("Still unmatched LGAs:", missing)
# -----------------------------
# MERGE WITH GEO DATA
# -----------------------------
gdf = gdf.merge(
    coverage_df,
    left_on="lga_name",
    right_on="lga",
    how="left"
)

gdf["actual"] = gdf["actual"].fillna(0)
gdf["target"] = gdf["target"].fillna(0)
gdf["coverage"] = gdf["coverage"].fillna(0)

# -----------------------------
# STATIC MAP
# -----------------------------
fig, ax = plt.subplots(figsize=(10, 10))

gdf.plot(
    column="coverage",
    cmap="YlGn",
    legend=True,
    edgecolor="black",
    ax=ax
)

plt.title("Kebbi LGA Coverage (%)")
plt.axis("off")

plt.savefig("kebbi_coverage_map.png", dpi=300, bbox_inches="tight")
# plt.show()

# -----------------------------
# INTERACTIVE MAP
# -----------------------------
m = folium.Map(location=[12.5, 4.2], zoom_start=7)

def get_color(val):
    if val >= 90:
        return "#006400"
    elif val >= 70:
        return "#66c2a5"
    elif val >= 50:
        return "#ffff99"
    elif val > 0:
        return "#fdae61"
    else:
        return "#d7191c"

gdf["lga_display"] = gdf["lga_name"].str.title()

folium.GeoJson(
    gdf,
    tooltip=folium.GeoJsonTooltip(
        fields=["lga_display", "actual", "target", "coverage"],
        aliases=["LGA:", "Actual:", "Target:", "Coverage %:"]
    ),
    style_function=lambda x: {
        "fillColor": get_color(x["properties"]["coverage"]),
        "color": "black",
        "weight": 1,
        "fillOpacity": 0.7
    }
).add_to(m)

m.save("kebbi_coverage_map.html")

# -----------------------------
# EXPORT
# -----------------------------
coverage_df.to_excel("kebbi_coverage_summary.xlsx", index=False)

print("✅ Done: Coverage computed + maps exported")