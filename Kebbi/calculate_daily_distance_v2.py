import math
import csv
from collections import defaultdict
from datetime import datetime, timezone
import glob
import os
import statistics
from openpyxl import Workbook

# -----------------------------
# CONFIG
# -----------------------------
START_DATE = datetime(2024, 9, 1, tzinfo=timezone.utc)

# High Outlier: dist > median + BUFFER_HIGH_KM  (catches GPS glitches & excessive travel)
BUFFER_HIGH_KM = 5.0

# Low Outlier: dist < median × LOW_RATIO  (potential fraud — worker barely moved)
# 0.25 means "travelled less than 25% of what a typical peer travelled today"
# Increase toward 0.5 to flag more workers; decrease toward 0.1 to flag only extreme cases
LOW_RATIO = 0.25

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "project_task_data_updated")

INPUT_PATTERN = os.path.join(DATA_DIR, "project_task_data_*.csv")
OUTPUT_FILE   = os.path.join(BASE_DIR, "distance_outliers_v2.xlsx")

# -----------------------------
# HELPER: HAVERSINE
# -----------------------------
def haversine(lat1, lon1, lat2, lon2):
    R = 6371
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

# -----------------------------
# STEP 1: LOAD DATA
# -----------------------------
# GPS track points per (user, day)
user_day_points = defaultdict(lambda: defaultdict(list))

# Boundary fields — first non-null value seen for (user, day)
user_day_boundary = defaultdict(lambda: defaultdict(lambda: {
    "lga": None, "ward": None, "healthFacility": None, "community": None
}))

# Unique beneficiaries visited per (user, day)
user_day_beneficiaries = defaultdict(lambda: defaultdict(set))

files = sorted(glob.glob(INPUT_PATTERN))
print(f"Found {len(files)} files")

for file in files:
    print(f"  Processing {os.path.basename(file)}")
    with open(file, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)

        for row in reader:
            try:
                user = row.get("userName", "")
                lat  = row.get("latitude", "")
                lon  = row.get("longitude", "")
                ts   = row.get("timestamp", "")

                if not user or not lat or not lon or not ts:
                    continue

                lat = float(lat)
                lon = float(lon)
                dt  = datetime.fromisoformat(ts.replace("Z", "+00:00"))

                if dt < START_DATE:
                    continue

                day = dt.date()
                acc = float(row["locationAccuracy"]) if row.get("locationAccuracy") else None

                user_day_points[user][day].append((dt, lat, lon, acc))

                # Fill boundary fields from the first non-null values seen
                bnd = user_day_boundary[user][day]
                for field in ("lga", "ward", "healthFacility", "community"):
                    if bnd[field] is None:
                        val = row.get(field, "")
                        if val:
                            bnd[field] = val

                # Unique beneficiaries
                uid = row.get("uniqueBeneficiaryId", "")
                if uid:
                    user_day_beneficiaries[user][day].add(uid)

            except Exception:
                continue

# -----------------------------
# STEP 2: CALCULATE TOTAL DISTANCE
# -----------------------------
results = []

for user, days in user_day_points.items():
    for day, points in days.items():
        points.sort(key=lambda x: x[0])

        total_distance = 0.0
        accuracy_sum   = 0.0
        accuracy_count = 0

        for i in range(1, len(points)):
            _, lat1, lon1, _    = points[i - 1]
            _, lat2, lon2, acc2 = points[i]

            total_distance += haversine(lat1, lon1, lat2, lon2)

            if acc2 is not None:
                try:
                    accuracy_sum   += float(acc2)
                    accuracy_count += 1
                except Exception:
                    pass

        avg_accuracy = accuracy_sum / accuracy_count if accuracy_count else None
        accuracy_pct = (
            max(0.0, min(100.0, 100.0 - (avg_accuracy / 50.0)))
            if avg_accuracy is not None else None
        )

        bnd               = user_day_boundary[user][day]
        households        = len(user_day_beneficiaries[user][day])
        dist_per_hh       = round(total_distance / households, 4) if households else None

        results.append({
            "userName":                user,
            "date":                    str(day),
            "lga":                     bnd["lga"],
            "ward":                    bnd["ward"],
            "healthFacility":          bnd["healthFacility"],
            "community":               bnd["community"],
            "total_distance_km":       round(total_distance, 3),
            "avg_accuracy_m":          round(avg_accuracy, 2) if avg_accuracy is not None else None,
            "accuracy_pct":            round(accuracy_pct, 2) if accuracy_pct is not None else None,
            "households_visited":      households,
            "distance_per_household_km": dist_per_hh,
        })

# -----------------------------
# STEP 3: COMPUTE PER-DATE STATS (median → thresholds)
# -----------------------------
date_distances = defaultdict(list)

for row in results:
    date_distances[row["date"]].append(row["total_distance_km"])

date_stats = {}
for date, distances in date_distances.items():
    median = statistics.median(distances)
    date_stats[date] = {
        "median":          median,
        "high_threshold":  median + BUFFER_HIGH_KM,
        "low_threshold":   round(median * LOW_RATIO, 3),
    }

# -----------------------------
# STEP 4: LABEL OUTLIERS
#   High Outlier : dist > median + BUFFER_HIGH_KM
#   Low Outlier  : dist < median × LOW_RATIO
# -----------------------------
final_results = []

for row in results:
    date  = row["date"]
    dist  = row["total_distance_km"]
    stats = date_stats[date]

    median         = stats["median"]
    high_threshold = round(stats["high_threshold"], 3)
    low_threshold  = stats["low_threshold"]

    if median == 0:
        label = "No movement"
    elif dist > high_threshold:
        label = "High Outlier"
    elif dist < low_threshold:
        label = "Low Outlier"
    else:
        label = "Normal"

    deviation_km  = round(dist - median, 3)
    deviation_pct = round((dist - median) / median * 100, 2) if median else 0.0

    final_results.append({
        "userName":                  row["userName"],
        "date":                      date,
        "lga":                       row["lga"],
        "ward":                      row["ward"],
        "healthFacility":            row["healthFacility"],
        "community":                 row["community"],
        "total_distance_km":         dist,
        "median_distance_km":        round(median, 3),
        "low_threshold_km":          low_threshold,
        "high_threshold_km":         high_threshold,
        "deviation_km":              deviation_km,
        "deviation_pct":             deviation_pct,
        "households_visited":        row["households_visited"],
        "distance_per_household_km": row["distance_per_household_km"],
        "avg_accuracy_m":            row["avg_accuracy_m"],
        "accuracy_pct":              row["accuracy_pct"],
        "label":                     label,
    })

# -----------------------------
# STEP 5: SAVE TO EXCEL (one sheet per date)
# -----------------------------
wb = Workbook()
wb.remove(wb.active)

date_grouped = defaultdict(list)
for row in final_results:
    date_grouped[row["date"]].append(row)

HEADERS = [
    "userName",
    "date",
    "lga",
    "ward",
    "healthFacility",
    "community",
    "total_distance_km",
    "median_distance_km",
    "low_threshold_km",
    "high_threshold_km",
    "deviation_km",
    "deviation_pct",
    "households_visited",
    "distance_per_household_km",
    "avg_accuracy_m",
    "accuracy_pct",
    "label",
]

for date in sorted(date_grouped.keys()):
    rows = date_grouped[date]
    ws   = wb.create_sheet(title=date)
    ws.append(HEADERS)
    rows.sort(key=lambda x: x["total_distance_km"], reverse=True)
    for row in rows:
        ws.append([row[h] for h in HEADERS])

wb.save(OUTPUT_FILE)
print(f"\nSaved {len(final_results):,} rows across {len(date_grouped)} date sheets → {OUTPUT_FILE}")
print(f"High Outlier: dist > median + {BUFFER_HIGH_KM} km")
print(f"Low Outlier:  dist < median × {LOW_RATIO}  (less than {int(LOW_RATIO*100)}% of typical peer)")
