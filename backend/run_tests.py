"""Clean test runner that prints only: Test | Description | Result."""

import io
import logging
import os
import sys
import unittest
import warnings

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "freightcast.settings")
warnings.filterwarnings("ignore")
logging.disable(logging.WARNING)
django.setup()

from django.test.utils import (  # noqa: E402
    setup_databases,
    setup_test_environment,
    teardown_databases,
    teardown_test_environment,
)

DESCRIPTIONS = {
    "test_analyze_routes_end_to_end_persists_trip": "End-to-end analyze API, 3 routes, heatmap, DB save & history",
    "test_departure_time_validation_rejects_past_and_far_future": "Rejects past (>15m) and far-future (>72h) departure times",
    "test_gemini_falls_back_to_backup_then_deterministic": "Gemini primary -> backup -> deterministic fallback chain",
    "test_health_endpoint": "Health endpoint returns ok status",
    "test_route_service_generates_three_options_with_offset_fallback": "Guarantees 3 distinct routes via offset waypoint fallback",
    "test_checkpoint_sampling_includes_endpoints": "Checkpoint sampling includes origin, intervals & destination",
    "test_load_weight_override_rules": "Load-weight wind overrides (>30k lb & >40k lb boundaries)",
    "test_overall_checkpoint_risk_takes_max": "Overall risk uses worst of wind, rain, snow & load rules",
    "test_rain_thresholds": "Exact rain threshold boundaries (in/hr)",
    "test_recommend_avoids_no_travel_even_if_faster": "Safety guard never recommends No Travel over safe route",
    "test_recommend_best_route_priority_order": "Strict ranking: No Travel -> Severe -> High -> avg -> time",
    "test_snow_thresholds": "Exact snow threshold boundaries (in/hr)",
    "test_wind_thresholds_light_load": "Exact wind threshold boundaries (mph)",
}


class CleanResult(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.rows: list[tuple[str, str, str]] = []

    def addSuccess(self, test):
        super().addSuccess(test)
        name = test._testMethodName
        self.rows.append((name, DESCRIPTIONS.get(name, name), "PASS"))

    def addFailure(self, test, err):
        super().addFailure(test, err)
        name = test._testMethodName
        self.rows.append((name, DESCRIPTIONS.get(name, name), "FAIL"))

    def addError(self, test, err):
        super().addError(test, err)
        name = test._testMethodName
        self.rows.append((name, DESCRIPTIONS.get(name, name), "ERROR"))


def main() -> int:
    # Suppress migration output during clean summary run
    old_stdout = sys.stdout
    sys.stdout = io.StringIO()
    try:
        setup_test_environment()
        old_config = setup_databases(verbosity=0, interactive=False)
        suite = unittest.defaultTestLoader.discover("routing/tests")
        result = CleanResult()
        suite.run(result)
        teardown_databases(old_config, verbosity=0)
        teardown_test_environment()
    finally:
        sys.stdout = old_stdout

    print(f"\n{'TEST':<62} | {'DESCRIPTION':<62} | RESULT")
    print("-" * 136)
    for name, desc, status in result.rows:
        print(f"{name:<62} | {desc:<62} | {status}")
    print("-" * 136)
    passed = sum(1 for _, _, s in result.rows if s == "PASS")
    print(f"Summary: {passed}/{len(result.rows)} passed\n")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
