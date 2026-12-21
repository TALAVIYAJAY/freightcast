"""Optional Gemini driver safety briefing with model fallback and deterministic fallback.

Core routing, weather, risk, and recommendation logic NEVER depends on this module.
"""

import logging
import time
from typing import Any

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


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


def _call_gemini(model: str, api_key: str, prompt: str, timeout: int = 5) -> str | None:
    """Call Gemini REST endpoint with 1 fast retry on transient 429/5xx errors."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 180},
    }

    for attempt in range(2):
        try:
            resp = requests.post(
                url,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=payload,
                timeout=timeout,
            )
            if resp.status_code in RETRYABLE_STATUS_CODES and attempt == 0:
                time.sleep(0.5)
                continue
            resp.raise_for_status()
            data = resp.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            return text or None
        except requests.Timeout:
            if attempt == 0:
                continue
            logger.warning("Gemini model %s timed out.", model)
            return None
        except Exception as exc:
            logger.warning("Gemini model %s failed (attempt %d): %s", model, attempt + 1, exc)
            return None
    return None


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

    primary_model = getattr(settings, "GEMINI_MODEL", "gemini-3.1-flash-lite")
    backup_model = getattr(settings, "GEMINI_BACKUP_MODEL", "gemini-2.5-flash-lite")
    models_to_try = [m for i, m in enumerate([primary_model, backup_model]) if m and m not in [primary_model][:i]]

    for model in models_to_try:
        text = _call_gemini(model, api_key, prompt, timeout=5)
        if text:
            return text, "gemini"

    return fallback, "deterministic"
