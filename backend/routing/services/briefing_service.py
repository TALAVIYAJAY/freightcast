"""Optional Gemini driver safety briefing with deterministic fallback.

Core routing, weather, risk, and recommendation logic NEVER depends on this module.
"""

import logging
from typing import Any

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


def _deterministic_briefing(
    origin_label: str,
    destination_label: str,
    load_weight_lb: float,
    routes: list[dict[str, Any]],
    recommended_index: int,
    recommendation_reason: str,
) -> str:
    rec = routes[recommended_index]
    s = rec["summary"]
    hours = int(s["duration_minutes"] // 60)
    mins = int(round(s["duration_minutes"] % 60))

    parts = [
        f"{rec['name']} is recommended for {origin_label} → {destination_label} ({s['total_distance_miles']:.0f} mi, {hours}h {mins}m) with a {load_weight_lb:,.0f} lb load.",
        recommendation_reason,
    ]
    if s["has_no_travel"]:
        parts.append("Consider delaying departure until high-wind or heavy-precipitation cells clear the corridor.")
    elif s["severe_miles"] > 0:
        parts.append(f"Use extra caution across {s['severe_miles']:.1f} Severe-risk miles and monitor gust speeds closely.")
    elif s["high_miles"] > 0:
        parts.append(f"Expect {s['high_miles']:.1f} High-risk miles; reduce speed during peak wind/precipitation windows.")
    else:
        parts.append("Forecast shows manageable conditions across all sampled checkpoints.")
    return " ".join(parts)


def generate_driver_briefing(
    origin_label: str,
    destination_label: str,
    load_weight_lb: float,
    routes: list[dict[str, Any]],
    recommended_index: int,
    recommendation_reason: str,
) -> tuple[str, str]:
    """Return (briefing_text, source) where source is 'gemini' or 'deterministic'."""
    fallback = _deterministic_briefing(
        origin_label, destination_label, load_weight_lb, routes, recommended_index, recommendation_reason
    )
    api_key = getattr(settings, "GEMINI_API_KEY", "")
    if not api_key:
        return fallback, "deterministic"

    rec = routes[recommended_index]
    prompt_lines = [
        "You are a trucking dispatch safety assistant. Write a concise 2-3 sentence briefing (plain text, no markdown, no bullets).",
        f"Trip: {origin_label} to {destination_label}. Load: {load_weight_lb:,.0f} lb.",
        f"Recommended: {rec['name']} ({recommendation_reason})",
        "Route summaries:",
    ]
    for r in routes:
        s = r["summary"]
        prompt_lines.append(
            f"- {r['name']}: {s['total_distance_miles']} mi, {s['duration_minutes']:.0f} min, "
            f"no_travel={s['no_travel_miles']} mi, severe={s['severe_miles']} mi, high={s['high_miles']} mi, avg_risk={s['avg_risk_score']:.2f}"
        )
    prompt = "\n".join(prompt_lines)

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent"
    try:
        resp = requests.post(
            url,
            params={"key": api_key},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 180},
            },
            timeout=8,
        )
        resp.raise_for_status()
        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        if text:
            return text, "gemini"
    except Exception as exc:
        logger.warning("Gemini briefing unavailable, using deterministic fallback: %s", exc)

    return fallback, "deterministic"
