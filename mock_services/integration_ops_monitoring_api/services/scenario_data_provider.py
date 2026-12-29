# Loads mock scenarios and retrieves data for the FastAPI monitoring API.

import json
import os
from pathlib import Path
from typing import Any, cast

SCENARIO_DIRECTORY = Path(__file__).resolve().parents[3] / "data" / "monitoring" / "scenarios"


# loads the monitoring scenario selected for this API process.
def load_active_scenario() -> dict[str, Any]:

    # set default scenario to healthy
    scenario_name = os.getenv("AIOA_MONITORING_SCENARIO", "healthy")
    scenario_path = SCENARIO_DIRECTORY / f"{scenario_name}.json"

    if not scenario_path.is_file():
        raise RuntimeError(f"Monitoring scenario not found: {scenario_name}")

    # loads the complete file
    with scenario_path.open("r", encoding="utf-8") as scenario_file:
        return cast(dict[str, Any], json.load(scenario_file))


# retrive health status details corresponding to an application for given scenario
def get_application_health(
    application_id: str,
    environment: str,
) -> dict[str, Any] | None:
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


# retrive health status details corresponding to specific component for given scenario
def get_component_health(
    component_id: str,
    environment: str,
) -> dict[str, Any] | None:
    scenario = load_active_scenario()

    component = scenario.get("components", {}).get(component_id)

    if component is None:
        return None

    if component["environment"] != environment:
        return None

    return {
        "component_id": component_id,
        **component,
        "observed_at": scenario["observed_at"],
    }
