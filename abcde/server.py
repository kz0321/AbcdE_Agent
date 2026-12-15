import asyncio
import os
import secrets
import sqlite3
import threading
import time
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent import research
from .consult import consult
from .interview import QUESTION_COUNT
from .library import ROOT, Library

jobs = {}
lock = threading.RLock()


@asynccontextmanager
async def lifespan(app):
    app.state.library = await asyncio.to_thread(Library)
    yield
    with lock:
        for job in jobs.values():
            job["stop"].set()


app = FastAPI(title="AbcdE Agent", lifespan=lifespan, docs_url=None, redoc_url=None)


@app.middleware("http")
async def local_request(request: Request, call_next):
    # The local service can incur API costs. Reject cross-origin writes and DNS rebinding.
    host = request.url.hostname
    origin = request.headers.get("origin")
    allowed = {"localhost", "127.0.0.1", "::1", "testserver"}
    if host not in allowed or (
        request.method == "POST"
        and origin
        and origin != str(request.base_url).rstrip("/")
    ):
        return JSONResponse({"detail": "Local requests only"}, status_code=403)
    return await call_next(request)


class Exchange(BaseModel):
    patient: str = Field(min_length=1, max_length=1200)
    summary: str = Field(max_length=2400)
    followup: str = Field(max_length=800)
    options: list[Annotated[str, Field(max_length=60)]] = Field(
        default_factory=list, max_length=5
    )
    plan: list[Annotated[str, Field(max_length=120)]] = Field(
        default_factory=list, max_length=QUESTION_COUNT
    )
    phase: Literal["ask", "assessment", "urgent"] = "ask"


class Ask(BaseModel):
    question: str = Field(min_length=1, max_length=1200)
    history: list[Exchange] = Field(default_factory=list, max_length=24)
    finalize: bool = False
    mode: Literal["consult", "agent", "single", "expanded"] = "consult"
    online: bool = True
    personalize: bool = True
    extended: bool | None = None


@app.get("/api/library")
def library(request: Request):
    lib = request.app.state.library
    ext = {}
    if lib.external.exists():
        with sqlite3.connect(lib.external) as db:
            ext = {
                n: {"documents": d, "passages": p}
                for n, d, p in db.execute("SELECT * FROM stats")
            }
    return {
        "consultation": True,
        "interview_version": 2,
        "retrieval": lib.encoder.info,
        "books": [
            {"name": b, "passages": sum(r["book"] == b for r in lib.rows)}
            for b in lib.books
        ],
        "passages": len(lib.rows),
        "pages": len(lib.sources),
        "external": ext,
        "extended_retrieval_ready": lib.extended_index is not None,
        "configured": bool(os.getenv("DEEPSEEK_API_KEY") or os.getenv("LLM_API_KEY")),
    }


@app.get("/api/book")
def book(request: Request, name: str, offset: int = 0):
    lib = request.app.state.library
    if name not in lib.books or offset < 0:
        raise HTTPException(400, "Unknown book or offset")
    indices = [i for i, r in enumerate(lib.rows) if r["book"] == name]
    return {
        "total": len(indices),
        "rows": [lib.describe(i) for i in indices[offset : offset + 20]],
    }


@app.post("/api/runs", status_code=201)
def start(body: Ask, request: Request):
    if not body.question.strip():
        raise HTTPException(422, "请输入问题")
    lib = request.app.state.library
    if body.mode != "consult" and body.extended and lib.extended_index is None:
        raise HTTPException(409, "扩展馆藏的混合索引尚未构建")
    with lock:
        for k in list(jobs):
            if (
                jobs[k]["state"] in {"done", "cancelled", "failed"}
                and time.monotonic() - jobs[k]["created"] > 3600
            ):
                del jobs[k]
        if (
            sum(j["state"] in {"running", "stopping"} for j in jobs.values()) >= 3
            or len(jobs) >= 150
        ):
            raise HTTPException(429, "请等待已有任务结束")
        key = secrets.token_urlsafe(18)
        job = {
            "stop": threading.Event(),
            "events": [],
            "state": "running",
            "result": None,
            "error": None,
            "created": time.monotonic(),
        }
        jobs[key] = job

    def emit(e):
        with lock:
            job["events"].append(e)

    def run():
        try:
            if body.mode == "consult":
                result = consult(
                    lib,
                    body.question,
                    emit,
                    job["stop"],
                    body.online,
                    body.extended is not False,
                    personalize=body.personalize,
                    history=[t.model_dump() for t in body.history],
                    finalize=body.finalize,
                )
            else:
                result = research(
                    lib,
                    body.question,
                    emit,
                    job["stop"],
                    body.mode,
                    bool(body.extended),
                )
            with lock:
                if job["stop"].is_set():
                    job["state"] = "cancelled"
                else:
                    job.update(state="done", result=result)
        except InterruptedError:
            with lock:
                job["state"] = "cancelled"
        except Exception as exc:
            with lock:
                msg = (
                    str(exc)
                    if isinstance(exc, ValueError)
                    else "请求未完成，请检查模型网络连接后重试。"
                )
                job.update(
                    state="cancelled" if job["stop"].is_set() else "failed",
                    error=msg[:300],
                )

    threading.Thread(target=run, daemon=True).start()
    return {"id": key}


@app.get("/api/runs/{key}")
def status(key: str):
    with lock:
        if key not in jobs:
            raise HTTPException(404, "运行记录已过期")
        return {k: jobs[key][k] for k in ("state", "events", "result", "error")}


@app.post("/api/runs/{key}/cancel")
def cancel(key: str):
    with lock:
        if key not in jobs:
            raise HTTPException(404, "运行记录已过期")
        job = jobs[key]
        if job["state"] == "running":
            job["state"] = "stopping"
            job["stop"].set()
        return {"state": job["state"]}


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="workbench")
