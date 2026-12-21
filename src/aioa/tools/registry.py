from langchain_core.tools import BaseTool

# import all the tools defined
from aioa.tools.api_gateway.policy_tools import search_gateway_policy_logs
from aioa.tools.api_gateway.runtime_tools import search_gateway_runtime_logs
from aioa.tools.api_gateway.transaction_tools import search_api_transaction_logs
from aioa.tools.cicd.jenkins_tools import search_jenkins_build_evidence
from aioa.tools.integration_platform.application_log_tools import search_integration_app_logs
from aioa.tools.integration_platform.runtime_tools import search_integration_server_runtime_logs
from aioa.tools.monitoring.application_health_tools import get_application_health
from aioa.tools.monitoring.component_health_tools import get_component_health


def get_tool_registry() -> dict[str, BaseTool]:

    tools: list[BaseTool] = [
        search_gateway_policy_logs,
        search_gateway_runtime_logs,
        search_api_transaction_logs,
        search_jenkins_build_evidence,
        search_integration_server_runtime_logs,
        search_integration_app_logs,
        get_application_health,
        get_component_health,
    ]

    tool_registry = {tool.name: tool for tool in tools}

    # validate duplicate tool names
    tool_len = len(tools)
    tool_registry_len = len(tool_registry)

    if tool_len != tool_registry_len:
        raise ValueError("Duplicate tool name detected")

    return tool_registry


def retrieve_tool(tool_name: str) -> BaseTool | None:
    tool_registry = get_tool_registry()

    tool = tool_registry.get(tool_name)

    return tool
