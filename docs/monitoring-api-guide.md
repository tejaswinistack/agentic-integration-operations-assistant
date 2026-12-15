# AIOA Monitoring API

The AIOA Monitoring API is a local FastAPI service that exposes application availability and component health information using mock monitoring scenarios.

## Start the API

Run from the project root.

Healthy (default):
uv run uvicorn mock_services.integration_ops_monitoring_api.main:app --reload

Degraded:
AIOA_MONITORING_SCENARIO=degraded uv run uvicorn mock_services.integration_ops_monitoring_api.main:app --reload

Down:
AIOA_MONITORING_SCENARIO=down uv run uvicorn mock_services.integration_ops_monitoring_api.main:app --reload

Unknown:
AIOA_MONITORING_SCENARIO=unknown uv run uvicorn mock_services.integration_ops_monitoring_api.main:app --reload

The scenario is selected at startup. Restart the API to switch scenarios. Press Ctrl+C to stop the server.

## API URLs

Swagger: http://127.0.0.1:8000/docs

Service health: http://127.0.0.1:8000/health

## Application availability

Endpoint:
`GET /api/v1/applications/{application_id}/health?environment=prod`

Supported application IDs: `apigee-gateway`, `is-int-01`, `is-int-02`, `oms`, `sap`, `wms`, `tms`

Example:
`http://127.0.0.1:8000/api/v1/applications/oms/health?environment=prod`

## Component / dependency health

Endpoint:
`GET /api/v1/components/{component_id}/status?environment=prod`

Supported component IDs:

- `db-oms-primary`
- `db-sap-primary`
- `mq-orders-outbound`
- `mq-sap-inbound`
- `pubsub-orders-trigger`
- `pubsub-inventory-trigger`

Example:
`http://127.0.0.1:8000/api/v1/components/mq-orders-outbound/status?environment=prod`

## Health statuses

- UP – Operational.
- DEGRADED – Available with an operational issue.
- DOWN – Confirmed unavailable.
- UNKNOWN – Current health cannot be established.

Unknown application/component IDs or environment mismatches return HTTP 404.

## Scenario files

Located under `data/monitoring/scenarios/`:

- healthy.json
- degraded.json
- down.json
- unknown.json

`AIOA_MONITORING_SCENARIO` selects the scenario. The `environment` query parameter identifies the target deployment environment.

Note: This is a mock monitoring service using local JSON fixtures. It does not connect to live enterprise monitoring systems.