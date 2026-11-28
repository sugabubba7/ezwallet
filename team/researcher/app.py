"""Researcher service. Run from the repo root:  uvicorn team.researcher.app:app --port 8101

Env: RESEARCHER_TOKEN (required: callers send it as a Bearer token), plus the tracker's own keys in
tracker/.env.local (the model key for config.yaml's provider, and TAVILY_API_KEY). RESEARCHER_TRACE is an
optional file for the JSON-lines log. It does not need TRACKER_API_URL: it never talks to the backend.
"""
import os

from fastapi import FastAPI

from ..shared.env import load_local_env
from ..shared.contract import validate_research_payload
from ..shared.http import mount
from ..shared.trace import Trace
from ..shared.worker import Worker
from . import research as research_mod

load_local_env()  # before anything reads the environment: the token is checked on the very first request
app = FastAPI(title="Relay researcher", docs_url=None, redoc_url=None, openapi_url=None)
trace = Trace("researcher", os.environ.get("RESEARCHER_TRACE"))
factory = research_mod.default_factory  # tests swap this for a fake agent

worker = Worker("researcher", "RESEARCHER_TOKEN", "POST /research", validate_research_payload,
                lambda env: research_mod.research(env, trace=trace, factory=lambda cfg, tr: factory(cfg, tr)), trace)
mount(app, "/research", worker)
