import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from apps.api.routes import register
from shared.foundation.config import Settings
from shared.foundation.database import check_database, connect, migration_head
from shared.foundation.http import install_http

CONTRACT_VERSION = "0.1.0-rc.1"


def create_app(settings: Settings):
    @asynccontextmanager
    async def lifespan(app):
        logging.getLogger("uvicorn.error").info(
            "demo=%s contract=%s migration=%s", settings.demo, app.version, app.state.head
        )
        try:
            yield
        finally:
            if app.state.engine is not None:
                app.state.engine.dispose()

    api = FastAPI(title="EduAgent", version=CONTRACT_VERSION, lifespan=lifespan,
                  openapi_url=None, redirect_slashes=False)
    api.state.settings = settings
    api.state.engine = connect(settings) if settings.demo else None
    api.state.head = migration_head()
    install_http(api)

    @api.get("/health/live", include_in_schema=False)
    def live():
        return {"alive": True}

    @api.get("/health/ready", include_in_schema=False)
    def ready():
        if api.state.engine is None:
            raise RuntimeError("No database")
        with api.state.engine.connect() as db:
            check_database(db, settings, api.state.head)
        return {"ready": True}

    register(api)
    return api


app = create_app(Settings.load())
