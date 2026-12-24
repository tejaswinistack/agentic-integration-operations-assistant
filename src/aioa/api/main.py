from fastapi import FastAPI

from aioa.api.routes.investigations import router

app = FastAPI(
    title="Agentic Integration Operations Assistant",
    description="Enterprise integration incident investigation service.",
    version="0.1.0",
)

app.include_router(
    router=router,
    prefix="/api/v1",
)
