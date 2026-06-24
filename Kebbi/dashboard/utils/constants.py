# All detection thresholds in one place — change here to recalibrate without touching logic

# Interval thresholds (minutes)
IMPOSSIBLE_INTERVAL_MIN = 0.5     # < 30 seconds between households: physically impossible
SHORT_INTERVAL_MIN = 1.0          # < 60 seconds: strongly suspicious
SESSION_BREAK_MINUTES = 240.0     # gap that ends a session (legitimate travel / end of day)

# Burst detection
BURST_WINDOW_SIZE = 10            # consecutive records to check
BURST_WINDOW_MAX_MINUTES = 5.0   # total elapsed time across that window to flag as burst

# Hours of day (0–23)
NIGHT_HOURS = {22, 23, 0, 1, 2, 3, 4}
TWILIGHT_HOURS = {5, 21}

# Daily count threshold
HIGH_DAILY_COUNT = 570            # deliveries in one day — flag for review

# Dense session: many records in a short active window
DENSE_SESSION_COUNT = 50          # records
DENSE_SESSION_MAX_HOURS = 2.0     # total active span (hours)

# Backfill score weights (must sum to 100)
SCORE_WEIGHTS = {
    "impossible": 30,   # any interval < IMPOSSIBLE_INTERVAL_MIN
    "burst":      20,   # any burst window detected
    "night":      20,   # fraction of records at night (scaled, capped at 1.0)
    "overcount":  15,   # daily count > HIGH_DAILY_COUNT
    "dense":      15,   # dense session (many records, short timespan)
}

# Risk band boundaries (score 0–100)
RISK_BANDS = [
    (0,  20,  "Normal",     "#27ae60"),
    (21, 40,  "Watch",      "#f1c40f"),
    (41, 60,  "Suspicious", "#e67e22"),
    (61, 100, "High Risk",  "#e74c3c"),
]

# Cross-cycle gap: ignore entirely (not a field day)
CROSS_CYCLE_GAP_MINUTES = 10_080  # 1 week
