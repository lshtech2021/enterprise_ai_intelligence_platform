"""EAIP Core FastAPI entrypoint."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from eaip_api.routes.agent import router as agent_router
from eaip_api.routes.analytics import router as analytics_router
from eaip_api.routes.documents import router as documents_router
from eaip_api.routes.workspaces import router as workspaces_router
from eaip_api.routes.workflows import router as workflows_router
from eaip_api.settings import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(documents_router)
    app.include_router(agent_router)
    app.include_router(analytics_router)
    app.include_router(workspaces_router)
    app.include_router(workflows_router)
    return app


app = create_app()


def run() -> None:
    import uvicorn

    uvicorn.run("eaip_api.main:app", host="0.0.0.0", port=8000, reload=False)


if __name__ == "__main__":
    run()
