from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from aioa.api.routes.investigations import router
from aioa.persistence.database import initialize_database
from aioa.workflow.graph import build_graph


# application initialization
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    initialize_database()
    app.state.graph = build_graph()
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
