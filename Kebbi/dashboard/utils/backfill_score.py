"""
Composite backfill score (0–100) for a worker-day.

Used by both the pipeline aggregation step and the dashboard display layer
so the scoring logic lives in exactly one place.
"""

from .constants import SCORE_WEIGHTS, RISK_BANDS, HIGH_DAILY_COUNT


def compute_backfill_score(
    has_impossible_interval: bool,
    has_burst_window: bool,
    night_record_fraction: float,
    daily_count: int,
    has_dense_session: bool,
) -> int:
    """Return integer score 0–100."""
    w = SCORE_WEIGHTS
    score = (
        w["impossible"] * int(has_impossible_interval)
        + w["burst"]    * int(has_burst_window)
        + w["night"]    * min(1.0, night_record_fraction * 5)
        + w["overcount"]* int(daily_count > HIGH_DAILY_COUNT)
        + w["dense"]    * int(has_dense_session)
    )
    return min(100, int(round(score)))


def score_to_risk_band(score: int) -> tuple[str, str]:
    """Return (label, hex_color) for the given score."""
    for lo, hi, label, color in RISK_BANDS:
        if lo <= score <= hi:
            return label, color
    return "High Risk", "#e74c3c"
