from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core.config import settings
from app.database.session import init_db, session_scope

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("neuroroute")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    from app.services import workflow
    from app.services.orchestration.engine import mark_interrupted

    with session_scope() as db:
        workflow.default_user(db)
        workflow.sync_registry(db)
    n = mark_interrupted()
    if n:
        log.warning("marked %d interrupted execution(s) as failed", n)
    yield


app = FastAPI(title="NeuroRoute API", version="1.0.0", description="Adaptive Intelligence Orchestration Engine", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"], allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content={"error": {"status": exc.status_code, **detail}})


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"error": {"status": 422, "message": "invalid request", "problems": [
        {"loc": list(e.get("loc", [])), "msg": e.get("msg")} for e in exc.errors()]}})


app.include_router(router)

# Serve the built frontend (single-process demo). In development use the Vite dev server instead.
if settings.frontend_dist.exists():
    app.mount("/assets", StaticFiles(directory=settings.frontend_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, detail="not found")
        f = settings.frontend_dist / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(settings.frontend_dist / "index.html")
