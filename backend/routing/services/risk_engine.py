"""Deterministic weather risk, load-weight override, and route recommendation engine.

All thresholds match the exact specification:
  Wind (mph):     Low <25 | Moderate 25-34 | High 35-44 | Severe 45-54 | No Travel >=55
  Rain (in/hr):   Low <0.10 | Moderate 0.10-0.25 | High 0.25-0.50 | Severe 0.50-1.00 | No Travel >1.00
  Snow (in/hr):   Low <0.5 | Moderate 0.5-1.0 | High 1.0-2.0 | Severe 2.0-3.0 | No Travel >3.0

Load rules:
  - wind >= 55 mph                       -> No Travel (any load)
  - 45 <= wind < 55 mph and load > 30000 -> No Travel
  - 35 <= wind < 45 mph and load > 40000 -> Severe
"""

from enum import IntEnum
from typing import Any


class RiskLevel(IntEnum):
    LOW = 1
    MODERATE = 2
    HIGH = 3
    SEVERE = 4
    NO_TRAVEL = 5


RISK_LABELS: dict[RiskLevel, str] = {
    RiskLevel.LOW: "low",
    RiskLevel.MODERATE: "moderate",
    RiskLevel.HIGH: "high",
    RiskLevel.SEVERE: "severe",
    RiskLevel.NO_TRAVEL: "no_travel",
}

RISK_DISPLAY_NAMES: dict[str, str] = {
    "low": "Low",
    "moderate": "Moderate",
    "high": "High",
    "severe": "Severe",
    "no_travel": "No Travel",
}


def classify_wind_risk(wind_mph: float, load_weight_lb: float = 0.0) -> tuple[RiskLevel, str | None]:
    """Classify wind risk and return optional load-rule override reason."""
    w = max(0.0, float(wind_mph))
    load = max(0.0, float(load_weight_lb))

    if w >= 55.0:
        return RiskLevel.NO_TRAVEL, "Wind ≥55 mph: No Travel for any load"
    if w >= 45.0:
        if load > 30_000.0:
            return RiskLevel.NO_TRAVEL, f"Wind {w:.0f} mph + load {load:,.0f} lb (>30,000 lb): upgraded to No Travel"
        return RiskLevel.SEVERE, None
    if w >= 35.0:
        if load > 40_000.0:
            return RiskLevel.SEVERE, f"Wind {w:.0f} mph + load {load:,.0f} lb (>40,000 lb): upgraded to Severe"
        return RiskLevel.HIGH, None
    if w >= 25.0:
        return RiskLevel.MODERATE, None
    return RiskLevel.LOW, None


def classify_rain_risk(rain_in_hr: float) -> RiskLevel:
    r = max(0.0, float(rain_in_hr))
    if r > 1.00:
        return RiskLevel.NO_TRAVEL
    if r >= 0.50:
        return RiskLevel.SEVERE
    if r >= 0.25:
        return RiskLevel.HIGH
    if r >= 0.10:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def classify_snow_risk(snow_in_hr: float) -> RiskLevel:
    s = max(0.0, float(snow_in_hr))
    if s > 3.0:
        return RiskLevel.NO_TRAVEL
    if s >= 2.0:
        return RiskLevel.SEVERE
    if s >= 1.0:
        return RiskLevel.HIGH
    if s >= 0.5:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def evaluate_checkpoint_risk(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_weight_lb: float,
) -> dict[str, Any]:
    """Evaluate all risk factors for a single checkpoint and return structured breakdown."""
    wind_level, load_override = classify_wind_risk(wind_mph, load_weight_lb)
    rain_level = classify_rain_risk(rain_in_hr)
    snow_level = classify_snow_risk(snow_in_hr)

    overall_level = max(wind_level, rain_level, snow_level)

    reasons: list[str] = []
    if load_override:
        reasons.append(load_override)
    elif wind_level > RiskLevel.LOW:
        reasons.append(f"Wind {wind_mph:.1f} mph ({RISK_DISPLAY_NAMES[RISK_LABELS[wind_level]]})")
    if rain_level > RiskLevel.LOW:
        reasons.append(f"Rain {rain_in_hr:.2f} in/hr ({RISK_DISPLAY_NAMES[RISK_LABELS[rain_level]]})")
    if snow_level > RiskLevel.LOW:
        reasons.append(f"Snow {snow_in_hr:.2f} in/hr ({RISK_DISPLAY_NAMES[RISK_LABELS[snow_level]]})")

    if not reasons:
        reasons.append("Clear travel conditions")

    return {
        "risk_level": RISK_LABELS[overall_level],
        "risk_score": int(overall_level),
        "wind_risk": RISK_LABELS[wind_level],
        "rain_risk": RISK_LABELS[rain_level],
        "snow_risk": RISK_LABELS[snow_level],
        "load_override": load_override,
        "reasons": reasons,
    }


def summarize_route_risk(checkpoints: list[dict[str, Any]], total_distance_miles: float, duration_minutes: float) -> dict[str, Any]:
    """Aggregate segment miles by risk level using checkpoint spacing."""
    miles_by_level: dict[str, float] = {
        "low": 0.0,
        "moderate": 0.0,
        "high": 0.0,
        "severe": 0.0,
        "no_travel": 0.0,
    }

    if not checkpoints:
        return {
            "total_distance_miles": round(total_distance_miles, 1),
            "duration_minutes": round(duration_minutes, 1),
            "avg_risk_score": 1.0,
            "max_risk_level": "low",
            "low_miles": round(total_distance_miles, 1),
            "moderate_miles": 0.0,
            "high_miles": 0.0,
            "severe_miles": 0.0,
            "no_travel_miles": 0.0,
            "has_no_travel": False,
            "load_overrides_count": 0,
            "checkpoint_count": 0,
        }

    weighted_score_sum = 0.0
    weighted_miles_sum = 0.0
    max_score = 1
    overrides = 0

    for idx, cp in enumerate(checkpoints):
        if idx < len(checkpoints) - 1:
            seg_miles = max(0.0, checkpoints[idx + 1]["distance_miles"] - cp["distance_miles"])
        else:
            seg_miles = max(0.0, total_distance_miles - cp["distance_miles"])

        level = cp["risk_level"]
        score = int(cp["risk_score"])
        miles_by_level[level] += seg_miles
        weighted_score_sum += score * max(seg_miles, 1.0)
        weighted_miles_sum += max(seg_miles, 1.0)
        if score > max_score:
            max_score = score
        if cp.get("load_override"):
            overrides += 1

    avg_score = weighted_score_sum / weighted_miles_sum if weighted_miles_sum > 0 else 1.0

    return {
        "total_distance_miles": round(total_distance_miles, 1),
        "duration_minutes": round(duration_minutes, 1),
        "avg_risk_score": round(avg_score, 3),
        "max_risk_level": RISK_LABELS[RiskLevel(max_score)],
        "low_miles": round(miles_by_level["low"], 1),
        "moderate_miles": round(miles_by_level["moderate"], 1),
        "high_miles": round(miles_by_level["high"], 1),
        "severe_miles": round(miles_by_level["severe"], 1),
        "no_travel_miles": round(miles_by_level["no_travel"], 1),
        "has_no_travel": miles_by_level["no_travel"] > 0,
        "load_overrides_count": overrides,
        "checkpoint_count": len(checkpoints),
    }


def route_rank_key(route_summary: dict[str, Any]) -> tuple[float, float, float, float, float]:
    """Ranking key (lower is better):
    1. Fewest No Travel miles (safety guard)
    2. Fewest Severe miles
    3. Fewest High miles
    4. Lowest average risk
    5. Shortest travel time
    """
    return (
        float(route_summary.get("no_travel_miles", 0.0)),
        float(route_summary.get("severe_miles", 0.0)),
        float(route_summary.get("high_miles", 0.0)),
        float(route_summary.get("avg_risk_score", 1.0)),
        float(route_summary.get("duration_minutes", 0.0)),
    )


def recommend_best_route(routes: list[dict[str, Any]]) -> tuple[int, str]:
    """Pick the best route index and return a concise human-readable reason."""
    if not routes:
        return 0, "No routes available."

    ranked_indices = sorted(range(len(routes)), key=lambda i: route_rank_key(routes[i]["summary"]))
    best_idx = ranked_indices[0]
    best = routes[best_idx]["summary"]

    if len(ranked_indices) == 1:
        return best_idx, "Only one route available."

    runner_up = routes[ranked_indices[1]]["summary"]

    if best["no_travel_miles"] < runner_up["no_travel_miles"]:
        reason = (
            f"Lowest No Travel exposure ({best['no_travel_miles']:.1f} mi vs {runner_up['no_travel_miles']:.1f} mi)."
        )
    elif best["severe_miles"] < runner_up["severe_miles"]:
        reason = f"Fewest Severe miles ({best['severe_miles']:.1f} mi vs {runner_up['severe_miles']:.1f} mi)."
    elif best["high_miles"] < runner_up["high_miles"]:
        reason = f"Fewest High-risk miles ({best['high_miles']:.1f} mi vs {runner_up['high_miles']:.1f} mi)."
    elif best["avg_risk_score"] < runner_up["avg_risk_score"]:
        reason = f"Lowest average risk score ({best['avg_risk_score']:.2f} vs {runner_up['avg_risk_score']:.2f})."
    else:
        reason = f"Shortest travel time ({best['duration_minutes']:.0f} min vs {runner_up['duration_minutes']:.0f} min) with tied weather risk."

    if best["has_no_travel"]:
        reason = f"Warning: all routes contain No Travel zones. Best option has {reason.lower()}"

    return best_idx, reason
