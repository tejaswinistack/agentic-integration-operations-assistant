from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from aioa.api.routes.investigations import router
from aioa.application.services.investigation_execution_service import InvestigationExecutionService
from aioa.application.services.investigation_service import InvestigationService
from aioa.application.services.tool_execution_service import ToolExecutionService
from aioa.llm.model_factory import create_llm
from aioa.persistence.database import initialize_database
from aioa.workflow.graph import build_graph


# application initialization
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    initialize_database()
    app.state.graph = build_graph()
    app.state.llm = create_llm()
    app.state.tool_execution_service = ToolExecutionService()

    app.state.investigation_execution_service = InvestigationExecutionService(
        investigation_service=InvestigationService(),
        graph=app.state.graph,
        llm=app.state.llm,
        tool_execution_service=app.state.tool_execution_service,
    )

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
