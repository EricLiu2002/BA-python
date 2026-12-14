"""The ASGI app: sign-in endpoints, the GraphQL endpoint and (in the dev profile) GraphiQL."""

from __future__ import annotations

import json
import logging
import sys
from contextlib import asynccontextmanager

import uvicorn
from ariadne import graphql_sync
from ariadne.explorer import ExplorerGraphiQL
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from bookingapp import auth
from bookingapp.config import ConfigError, Settings
from bookingapp.db import Database
from bookingapp.errors import expand_errors, format_error
from bookingapp.migrations import MigrationError, migrate
from bookingapp.schema import build_schema
from bookingapp.security import SecurityMiddleware, error_body
from bookingapp.sessions import SessionStore

log = logging.getLogger("bookingapp")

GRAPHQL_PATH = "/graphql"
GRAPHIQL_PATH = "/graphiql"
_JSON_TYPES = ("application/json", "application/graphql-response+json", "application/graphql+json")


def create_app(settings: Settings | None = None, sessions: SessionStore | None = None) -> FastAPI:
    """Builds the app. Raises ConfigError or MigrationError when it must not start."""
    settings = settings or Settings.load()
    account = auth.Account(settings)
    db = Database(settings.db_path)
    try:
        migrate(db)
    except MigrationError:
        db.close()
        raise
    schema = build_schema()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        # Closing the connection leaves no -journal file next to the ledger.
        db.close()

    app = FastAPI(
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        # A local single-user app exports no telemetry. (Leaving it on also breaks with
        # opentelemetry-api 1.46, whose logs API FastAPI 0.165 calls with the old signature.)
        telemetry={"tracing": False, "metrics": False, "logs": False},
    )
    app.state.settings = settings
    app.state.db = db
    app.include_router(auth.router(account))

    @app.post(GRAPHQL_PATH)
    async def graphql_endpoint(request: Request) -> Response:
        content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type not in _JSON_TYPES:
            return Response(error_body(415, GRAPHQL_PATH), status_code=415, media_type="application/json")
        try:
            data = json.loads(await request.body())
        except ValueError:
            return Response(error_body(400, GRAPHQL_PATH), status_code=400, media_type="application/json")
        _, result = await run_in_threadpool(
            graphql_sync,
            schema,
            data,
            context_value={"request": request, "db": db},
            error_formatter=format_error,
            debug=False,
        )
        # Always 200, errors included, as the UI's GraphQL client expects.
        return JSONResponse(expand_errors(result))

    if settings.graphiql_enabled:
        page = _graphiql_page()

        @app.get(GRAPHIQL_PATH)
        async def graphiql() -> HTMLResponse:
            return HTMLResponse(page)

    app.add_middleware(SecurityMiddleware, sessions=sessions or SessionStore())
    return app


def _graphiql_page() -> str:
    """Ariadne's GraphiQL page, pointed at /graphql and sending the CSRF token from its cookie."""
    html = ExplorerGraphiQL(title="BookingApp GraphiQL").html(None)
    original = "url: window.location.href,"
    if original not in html:
        raise RuntimeError("Unexpected GraphiQL template; update _graphiql_page")
    csrf = (
        "url: '/graphql', headers: { 'X-XSRF-TOKEN': decodeURIComponent("
        "(document.cookie.match(/(?:^|; )XSRF-TOKEN=([^;]*)/) || [])[1] || '') },"
    )
    return html.replace(original, csrf)


def run() -> None:
    """Entry point of ``uv run bookingapp``."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        settings = Settings.load()
        app = create_app(settings)
    except (ConfigError, MigrationError) as e:
        log.error("%s", e)
        sys.exit(1)
    log.info("Ledger: %s (profile %s)", settings.db_path, settings.profile)
    uvicorn.run(app, host=settings.server_address, port=settings.server_port)
