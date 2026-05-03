import pandas as pd
import glob
from collections import defaultdict

# ---------------------------------------------------
# 1. INITIALIZE AGGREGATORS
# ---------------------------------------------------
population_map = defaultdict(set)
distributed_map = defaultdict(float)
allocated_map = defaultdict(float)

# ---------------------------------------------------
# 2. PROCESS PROJECT TASK FILES ONE BY ONE
# ---------------------------------------------------
task_files = glob.glob(
    "/home/admin1/Downloads/SMC-20260427T093914Z-3-001/SMC/Project Task Index/project_task_data_updated/*.csv"
)

print(f"Total project task files: {len(task_files)}")

required_task_cols = [
    "ward",
    "lga",
    "uniqueBeneficiaryId",
    "quantity",
    "administrationStatus"
]

for i, file in enumerate(task_files, 1):

    print(f"Processing task file {i}/{len(task_files)}")

    try:
        df = pd.read_csv(
            file,
            usecols=required_task_cols,
            low_memory=False
        )

        # Filter successful administration
        df = df[
            df["administrationStatus"] == "ADMINISTRATION_SUCCESS"
        ]

        # Drop null wards
        df = df.dropna(subset=["ward"])

        # Update aggregations
        for _, row in df.iterrows():

            key = (row["lga"], row["ward"])

            # Population covered
            population_map[key].add(row["uniqueBeneficiaryId"])

            # Distributed stock
            qty = pd.to_numeric(row["quantity"], errors="coerce")

            if pd.notnull(qty):
                distributed_map[key] += qty

        del df

    except Exception as e:
        print(f"Error processing {file}: {e}")

# ---------------------------------------------------
# 3. PROCESS STOCK FILES ONE BY ONE
# ---------------------------------------------------
stock_files = glob.glob(
    "/home/admin1/Downloads/SMC-20260427T093914Z-3-001/SMC/Stock Index/stock_data/*.csv"
)

print(f"Total stock files: {len(stock_files)}")

required_stock_cols = [
    "ward",
    "lga",
    "eventType",
    "physicalCount"
]

for i, file in enumerate(stock_files, 1):

    print(f"Processing stock file {i}/{len(stock_files)}")

    try:
        df = pd.read_csv(
            file,
            usecols=required_stock_cols,
            low_memory=False
        )

        # Filter received stock
        df = df[
            df["eventType"] == "RECEIVED"
        ]

        df = df.dropna(subset=["ward"])

        # Update aggregation
        for _, row in df.iterrows():

            key = (row["lga"], row["ward"])

            count = pd.to_numeric(
                row["physicalCount"],
                errors="coerce"
            )

            if pd.notnull(count):
                allocated_map[key] += count

        del df

    except Exception as e:
        print(f"Error processing {file}: {e}")

# ---------------------------------------------------
# 4. BUILD FINAL DATAFRAME
# ---------------------------------------------------
all_keys = set()

all_keys.update(population_map.keys())
all_keys.update(distributed_map.keys())
all_keys.update(allocated_map.keys())

rows = []

for key in all_keys:

    lga, ward = key

    population_covered = len(population_map.get(key, set()))
    distributed_stock = distributed_map.get(key, 0)
    allocated_stock = allocated_map.get(key, 0)

    # Metrics
    distribution_efficiency = (
        distributed_stock / allocated_stock
        if allocated_stock else 0
    )

    stock_per_person = (
        distributed_stock / population_covered
        if population_covered else 0
    )

    rows.append({
        "lga": lga,
        "ward": ward,
        "population_covered": population_covered,
        "distributed_stock": distributed_stock,
        "allocated_stock": allocated_stock,
        "distribution_efficiency": distribution_efficiency,
        "stock_per_person": stock_per_person
    })

result = pd.DataFrame(rows)

# ---------------------------------------------------
# 5. SAVE OUTPUT
# ---------------------------------------------------
result.to_csv(
    "stock_allocation_distribution_analysis.csv",
    index=False
)

print("Done ✅")
print(result.head())