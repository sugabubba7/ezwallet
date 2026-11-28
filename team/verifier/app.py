"""Verifier service. Run from the repo root:  uvicorn team.verifier.app:app --port 8102

Env: VERIFIER_TOKEN (required: callers send it as a Bearer token), VERIFIER_API_KEY, VERIFIER_BASE_URL and
VERIFIER_MODEL (any OpenAI-compatible endpoint), VERIFIER_TRACE (optional file for the JSON-lines log).
"""
import os

from fastapi import FastAPI

from ..shared.env import load_local_env
from ..shared.contract import validate_verify_payload
from ..shared.http import mount
from ..shared.trace import Trace
from ..shared.worker import Worker
from .fetch import fetch_page
from .verify import ChatLLM, verify

load_local_env()  # before anything reads the environment: the token is checked on the very first request
app = FastAPI(title="Relay verifier", docs_url=None, redoc_url=None, openapi_url=None)  # nothing about the schema is public
trace = Trace("verifier", os.environ.get("VERIFIER_TRACE"))
_llm: ChatLLM | None = None
fetcher = fetch_page  # tests swap this for a fake


def llm() -> ChatLLM:
    global _llm
    if _llm is None:
        _llm = ChatLLM(os.environ.get("VERIFIER_BASE_URL", "https://openrouter.ai/api/v1"), os.environ.get("VERIFIER_API_KEY", ""),
                       os.environ.get("VERIFIER_MODEL", "openai/gpt-oss-20b:free"))
    return _llm


worker = Worker("verifier", "VERIFIER_TOKEN", "POST /verify", validate_verify_payload, lambda env: verify(env, llm=llm(), trace=trace, fetch=lambda *a, **k: fetcher(*a, **k)), trace)
mount(app, "/verify", worker)
