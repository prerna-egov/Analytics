import pandas as pd
import glob
import os
from collections import defaultdict

# -----------------------------
# CONFIG
# -----------------------------
INPUT_FOLDER = "/home/prerna/Health/Burundi/analysis/scripts/kebbi-analysis/project_task_data_updated"

VALID_STATUSES = {
    "DELIVERED",
    "ADMINISTRATION_SUCCESS",
    "VISITED"
}

use_cols = [
    "lga",
    "ward",
    "healthFacility",
    "community",
    "administrationStatus",
    "uniqueBeneficiaryId",
    "quantity",
    "cycleIndex"
]

# -----------------------------
# STORAGE
# -----------------------------
# Nested dict: cycle → key → set / sum
beneficiary_sets = defaultdict(lambda: defaultdict(set))
quantity_sum = defaultdict(lambda: defaultdict(float))

# -----------------------------
# LOAD + PROCESS
# -----------------------------
all_files = glob.glob(os.path.join(INPUT_FOLDER, "project_task_data_*.csv"))

for file in all_files:
    print(f"Processing: {file}")
    
    for chunk in pd.read_csv(file, usecols=use_cols, chunksize=100000):
        
        # Normalize text
        for col in ["lga", "ward", "healthFacility", "community"]:
            chunk[col] = chunk[col].astype(str).str.strip()
        
        # Filter valid statuses
        chunk = chunk[chunk["administrationStatus"].isin(VALID_STATUSES)]
        
        # Quantity clean
        chunk["quantity"] = pd.to_numeric(chunk["quantity"], errors="coerce").fillna(0)
        
        # Normalize cycle
        chunk["cycleIndex"] = chunk["cycleIndex"].astype(str).str.strip()
        
        # Build grouping key
        chunk["key"] = list(zip(
            chunk["lga"],
            chunk["ward"],
            chunk["healthFacility"],
            chunk["community"]
        ))
        
        # Aggregate
        for _, row in chunk.iterrows():
            cycle = row["cycleIndex"]
            key = row["key"]
            
            beneficiary_sets[cycle][key].add(row["uniqueBeneficiaryId"])
            quantity_sum[cycle][key] += row["quantity"]

# -----------------------------
# BUILD RESULTS PER CYCLE
# -----------------------------
writer = pd.ExcelWriter("wastage_analysis_by_cycle.xlsx", engine="openpyxl")

for cycle in beneficiary_sets:
    records = []
    
    for key in beneficiary_sets[cycle]:
        lga, ward, hf, community = key
        
        unique_beneficiaries = len(beneficiary_sets[cycle][key])
        total_quantity = quantity_sum[cycle][key]
        
        avg = 0
        if unique_beneficiaries > 0:
            avg = total_quantity / unique_beneficiaries
        
        records.append({
            "state": "Kebbi",
            "lga": lga,
            "ward": ward,
            "healthFacility": hf,
            "community": community,
            "unique_beneficiaries": unique_beneficiaries,
            "total_quantity": total_quantity,
            "avg_quantity_per_child": round(avg, 2)
        })
    
    df_cycle = pd.DataFrame(records)
    
    # Optional: sort by highest consumption
    df_cycle = df_cycle.sort_values("avg_quantity_per_child", ascending=False)
    
    # Sheet name per cycle
    sheet_name = f"Cycle_{cycle}"
    df_cycle.to_excel(writer, sheet_name=sheet_name[:31], index=False)

# -----------------------------
# SAVE FILE
# -----------------------------
writer.close()

print("✅ Done: Wastage analysis split by cycle exported")