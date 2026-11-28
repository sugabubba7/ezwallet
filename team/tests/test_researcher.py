"""The researcher service wrapped around the REAL tracker Agent, driven by a scripted model (no quota used)."""
import io
import json
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from tracker.agent import Agent
from tracker.dedupe import content_hash
from tracker.errors import AuthError
from tracker.llm import LlmResult
from team.researcher import app as rapp
from team.researcher.research import MemoryStore, to_developments
from team.shared.contract import validate_research_result
from team.shared.trace import Trace

TOKEN = "test-researcher-token"
URL = "https://news.example.com/acme-raises"
QUOTE = "Acme announced on March 3 that it raised a 20 million dollar seed round to build Vault, a private memory store."
TEXT = "Acme news\n" + QUOTE + "\nThe company says Vault will launch next year. Pricing has not been announced."


class Scripted:
    def __init__(self, turns):
        self.turns, self.i = turns, 0

    def generate(self, system, history, decls, allowed):
        if isinstance(self.turns, Exception):
            raise self.turns
        calls = self.turns[min(self.i, len(self.turns) - 1)]
        self.i += 1
        return LlmResult(calls=calls, call_ids=[f"c{i}" for i in range(len(calls))], prompt_tokens=500, output_tokens=50)


def fake_fetch(url, policy):
    return {"url": url, "final_url": url, "canonical_url": url, "status_code": 200, "title": "Acme raises", "published": None, "description": "",
            "text": TEXT, "content_hash": content_hash(TEXT), "bytes": len(TEXT), "fetched_at": datetime.now(timezone.utc).isoformat()}


DEV = {"rank": 1, "title": "Acme raises seed round", "summary": "Acme raised a 20 million dollar seed round. It will launch Vault next year.",
       "sources": [{"url": URL, "quote": QUOTE}]}
TURNS = [[("fetch_article", {"url": URL})], [("finish", {"report": {"developments": [DEV]}})]]


def make(turns):
    return lambda cfg, tracer: Agent(cfg, Scripted(turns), MemoryStore(), tracer, search=lambda q, c, t="general": {"results": [], "credits": 0}, fetch=fake_fetch)


@pytest.fixture
def svc(monkeypatch):
    monkeypatch.setenv("RESEARCHER_TOKEN", TOKEN)
    monkeypatch.setattr(rapp, "factory", make(TURNS))
    monkeypatch.setattr(rapp.worker, "trace", Trace("researcher", None, io.StringIO()))
    rapp.worker._table.clear()
    return TestClient(rapp.app)


def env(topic="AI memory vaults", k=1, **over):
    e = {"request_id": str(uuid.uuid4()), "run_id": str(uuid.uuid4()), "time_budget_ms": 60000,
         "budget": {"max_steps": 10, "max_fetches": 8, "max_tokens": 40000}, "payload": {"topic": topic, "k": k}}
    e.update(over)
    return e


def post(c, body, token=TOKEN):
    return c.post("/research", content=json.dumps(body), headers={"Authorization": f"Bearer {token}"} if token else {})


def test_returns_developments_made_of_claims_that_each_cite_one_url(svc):
    r = post(svc, env())
    body = r.json()
    assert r.status_code == 200 and body["status"] == "complete" and body["error"] is None
    devs = validate_research_result(body["result"])  # the contract's own validator accepts it
    assert devs[0]["id"] == "d1" and devs[0]["title"] == "Acme raises seed round"
    assert [c["text"] for c in devs[0]["claims"]] == ["Acme raised a 20 million dollar seed round.", "It will launch Vault next year."]
    assert {c["source_url"] for c in devs[0]["claims"]} == {URL}
    assert body["usage"]["fetches"] == 1 and body["usage"]["steps"] >= 2 and body["usage"]["tokens"] > 0


def test_auth_schema_and_duplicates(svc):
    assert post(svc, env(), token="nope").status_code == 401
    assert svc.post("/research", content="{}").status_code == 401
    bad = env()
    bad["payload"] = {"topic": "x"}  # k missing
    assert post(svc, bad).status_code == 400
    e = env()
    first, second = post(svc, e), post(svc, e)
    assert first.json() == second.json()
    e2 = json.loads(json.dumps(e))
    e2["payload"]["topic"] = "something else"
    assert post(svc, e2).status_code == 409


def test_the_researcher_never_calls_a_backend(svc, monkeypatch):
    monkeypatch.delenv("TRACKER_API_URL", raising=False)
    monkeypatch.delenv("TRACKER_PASSWORD", raising=False)
    assert post(svc, env()).status_code == 200  # no state API configured, and none is needed


def test_budget_from_the_envelope_is_enforced_and_gives_partial(svc):
    r = post(svc, env(budget={"max_steps": 1, "max_fetches": 8, "max_tokens": 40000}))
    body = r.json()
    assert r.status_code == 200 and body["status"] in ("partial", "complete")
    assert body["usage"]["steps"] <= 1  # including the reserved write-the-report call: never more than the share
    if body["status"] == "partial":
        assert body["error"]["code"] in ("budget_exhausted", "time_budget_exhausted", "no_report") and body["error"]["retryable"] is False


def test_a_dead_model_key_is_a_500_failed_not_retryable(svc, monkeypatch):
    class Dead(Scripted):
        def generate(self, *a, **k):
            raise AuthError("openrouter: the API key was rejected")

    monkeypatch.setattr(rapp, "factory", lambda cfg, tr: Agent(cfg, Dead([]), MemoryStore(), tr, search=lambda *a, **k: {"results": [], "credits": 0}, fetch=fake_fetch))
    r = post(svc, env())
    assert r.status_code == 500
    assert r.json()["status"] == "failed" and r.json()["error"]["retryable"] is False


def test_claim_split_handles_a_single_sentence_summary():
    class S:
        url = "https://a.example/x"

    class D:
        rank, title, summary, sources = 2, "T", "Just one short statement without a period", [S()]

    out = to_developments([D()])
    assert out[0]["id"] == "d2" and len(out[0]["claims"]) == 1 and out[0]["claims"][0]["claim_id"] == "d2-c1"


def test_sentence_split_does_not_cut_at_abbreviations_or_dates():
    from team.shared.contract import sentences

    assert sentences("Graphon Labs announced a $35 million Series A on Nov. 10, led by RRE Ventures. It plans to hire fifty more engineers.") == [
        "Graphon Labs announced a $35 million Series A on Nov. 10, led by RRE Ventures.", "It plans to hire fifty more engineers."]
    assert sentences("Acme Inc. announced a launch on Dec. 3. Pricing starts at $9.50 per month.") == [
        "Acme Inc. announced a launch on Dec. 3.", "Pricing starts at $9.50 per month."]
    assert sentences("One short statement without a period") == ["One short statement without a period"]
