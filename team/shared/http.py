"""Glue between FastAPI and a Worker. The route reads the raw bytes itself, so the token is checked before any
parsing and every schema failure is a 400 from our own validator (FastAPI's automatic 422 never appears)."""
import json

from fastapi import FastAPI, Request, Response
from starlette.concurrency import run_in_threadpool

from .worker import Worker


def mount(app: FastAPI, path: str, worker: Worker) -> None:
    @app.get("/healthz")
    def healthz() -> dict:  # no auth, as the contract says
        return {"status": "ok"}

    @app.post(path)
    async def endpoint(request: Request) -> Response:
        raw = await request.body()
        reply = await run_in_threadpool(worker.handle, request.headers.get("authorization"), raw)  # long work stays off the event loop
        return Response(content=json.dumps(reply.body), status_code=reply.status, media_type="application/json", headers=reply.headers)
