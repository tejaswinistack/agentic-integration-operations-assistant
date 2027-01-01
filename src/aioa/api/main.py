from collections.abc import AsyncGenerator
from contextlib import ExitStack, asynccontextmanager

from fastapi import FastAPI

from aioa.api.routes.investigations import router
from aioa.application.services.investigation_execution_service import InvestigationExecutionService
from aioa.application.services.investigation_recovery_service import InvestigationRecoveryService
from aioa.application.services.investigation_service import InvestigationService
from aioa.application.services.tool_execution_service import ToolExecutionService
from aioa.config.settings import get_settings
from aioa.llm.model_factory import create_llm
from aioa.persistence.checkpointer import open_checkpointer
from aioa.persistence.database import initialize_database
from aioa.workflow.graph import build_graph


# application initialization
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:

    # database initialization | creates the DB, tables if not present
    initialize_database()

    # read config from config settings
    settings = get_settings()

    # manage infrastructure resources for the application lifetime.
    with ExitStack() as stack:
        # open persistent LangGraph checkpoint storage.
        checkpointer = stack.enter_context(open_checkpointer(settings.checkpoint_database_path))

        # checkpointer initialization
        app.state.checkpointer = checkpointer

        # compile graph with persistent checkpoint support.
        app.state.graph = build_graph(checkpointer=checkpointer)

        # llm model initialization with configured model parameters
        app.state.llm = create_llm()

        # tool execution instance object initialzed for reuse
        app.state.tool_execution_service = ToolExecutionService()

        # initialize investigation service
        investigation_service = InvestigationService()

        # actual investigation ececution initialization
        investigation_execution_service = InvestigationExecutionService(
            investigation_service=investigation_service,
            graph=app.state.graph,
            llm=app.state.llm,
            tool_execution_service=app.state.tool_execution_service,
        )

        app.state.investigation_execution_service = investigation_execution_service

        # initiate investigation recovery service
        investigation_recovery_service = InvestigationRecoveryService(
            investigation_service=investigation_service,
            investigation_execution_service=investigation_execution_service,
        )
        # trigger recover service
        investigation_recovery_service.recover_interrupted_investigations()

        yield


# define the application
app = FastAPI(
    title="Agentic Integration Operations Assistant",
    description="Enterprise integration incident investigation service.",
    version="0.1.0",
    lifespan=lifespan,
)

# add all routers for the app
app.include_router(
    router=router,
    prefix="/api/v1",
)
