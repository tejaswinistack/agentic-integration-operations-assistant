# defines the runtime context for the langgraph graph workflow

from typing import TypedDict

from langchain_core.language_models.chat_models import BaseChatModel

from aioa.application.services.tool_execution_service import ToolExecutionService


# define app dependencies fr investigation workflow
class InvestigationRuntimeContext(TypedDict):
    # configure language model used by workflow nodes for reasoning
    llm: BaseChatModel

    # define the tool exec service which nodes needs to be invoke for tool execution
    tool_execution_service: ToolExecutionService
