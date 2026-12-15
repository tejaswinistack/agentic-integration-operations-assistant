# mock service : this service loads the mock json and retrieves specific scenariio response to fast api service

import json
import os
from pathlib import Path
from typing import Any

SCENARIO_DIRECTORY = (
    Path(__file__).resolve().parents[3]/"data"/"monitoring"/"scenarios")

# loads the monitoring scenario selected for this API process.
def load_active_scenario() -> dict[str, Any]:

    # set default scenario to healthy
    scenario_name = os.getenv("AIOA_MONITORING_SCENARIO", "healthy")
    scenario_path = SCENARIO_DIRECTORY / f"{scenario_name}.json"

    if not scenario_path.is_file():
        raise RuntimeError(
            f"Monitoring scenario not found: {scenario_name}"
        )

    # loads the complete file
    with scenario_path.open("r", encoding="utf-8") as scenario_file:
        return json.load(scenario_file)


# retrive health status details corresponding to an application for given scenario
def get_application_health(application_id: str, environment: str,) -> dict[str, Any] | None:
    scenario = load_active_scenario()

    application = scenario.get("applications", {}).get(application_id)

    if application is None:
        return None

    if application["environment"] != environment:
        return None

    return {
        "application_id": application_id,
        **application,
        "observed_at": scenario["observed_at"],
    }