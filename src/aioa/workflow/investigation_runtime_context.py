# defines the runtime context for the langgraph graph workflow

from typing import TypedDict

from langchain_openai import ChatOpenAI

from aioa.application.services.investigation_service import InvestigationService
from aioa.application.services.tool_execution_service import ToolExecutionService
from aioa.config.settings import AIOASettings


# define app dependencies fr investigation workflow
class InvestigationRuntimeContext(TypedDict):
    # configure language model used by workflow nodes for reasoning
    llm: ChatOpenAI

    # define the tool exec service which tool call nodes needs to invoke tool execution
    tool_execution_service: ToolExecutionService

    # define investigation service which investigation node needs for investigation accesssment
    investigation_service: InvestigationService

    # fetch application configs
    settings: AIOASettings
