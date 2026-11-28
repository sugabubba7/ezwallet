"""The researcher: the A2 tracker agent, unchanged, behind an HTTP endpoint.

Two differences from running `python -m tracker run`:
  * It has NO memory. The tracker used to load and save its state through the backend; now only the orchestrator
    touches the database, so the agent is handed an empty in-memory store and everything it would have saved is
    returned in the response instead. "New / still / dropped" is decided by the orchestrator, from its own history.
  * The envelope's budget and clock replace the limits in config.yaml (never above them), and a developed report
    is turned into the contract's shape: developments made of claims, every claim citing exactly one source URL.
"""
import dataclasses
from collections.abc import Callable

from tracker.agent import Agent
from tracker.config import load_config
from tracker.errors import RetriesExhausted, TerminalError
from tracker.llm import make_llm
from tracker.tracer import Tracer

from ..shared.contract import error_obj, make_response, sentences
from ..shared.trace import Trace
from ..shared.worker import WorkerBusy, WorkerFailed


class MemoryStore:
    """Stands in for tracker.store.ApiStore. Remembers nothing between requests and never touches a network."""

    retries = 0

    def wake(self, *a, **k) -> None: ...
    def login(self) -> None: ...
    def reset(self) -> None: ...
    def attach_report(self, *a, **k) -> None: ...

    def state(self) -> dict:
        return {"developments": [], "seen_urls": [], "last_topk": []}

    def start_run(self, topic: str, k: int) -> int:
        return 0

    def finish_run(self, run_id: int, payload: dict) -> dict:
        ranked = [{"rank": d["rank"], "title": d["title"], "summary": d["summary"], "id": None, "section": "new", "sources": d["sources"]}
                  for d in payload["developments"]]
        return {"developments": ranked, "dropped": []}


class TeamTracer(Tracer):
    """The tracker's own trace rows, mirrored into the team's JSON-lines log (run_id and request_id on every line)."""

    def __init__(self, team: Trace, run_id: str, request_id: str):
        super().__init__(None)
        self.team, self.run_id, self.request_id = team, run_id, request_id

    def log(self, *, step, kind, service, tool, args=None, status, latency_ms, tokens_in=None, tokens_out=None, credits=None, note=None) -> None:
        super().log(step=step, kind=kind, service=service, tool=tool, args=args, status=status, latency_ms=latency_ms, tokens_in=tokens_in,
                    tokens_out=tokens_out, credits=credits, note=note)
        self.team.log(run_id=self.run_id, request_id=self.request_id, step=step if step is not None else "-", direction="out",
                      endpoint_or_tool=f"{service}:{tool}", status=status, latency_ms=latency_ms,
                      tokens=(tokens_in or 0) + (tokens_out or 0) if (tokens_in or tokens_out) else None)


def to_developments(final) -> list[dict]:
    """tracker Dev objects -> contract developments. A claim is one sentence of the summary; it cites the development's first source."""
    out = []
    for d in sorted(final, key=lambda x: x.rank):
        did = f"d{d.rank}"
        url = d.sources[0].url
        claims = [{"claim_id": f"{did}-c{i + 1}", "text": s, "source_url": url} for i, s in enumerate(sentences(d.summary))]
        out.append({"id": did, "title": d.title, "summary": d.summary, "claims": claims})
    return out


def default_factory(cfg, tracer):
    return Agent(cfg, make_llm(cfg), MemoryStore(), tracer)


def research(env: dict, *, trace: Trace, factory: Callable = default_factory, config_path: str | None = None) -> dict:
    p, bud = env["payload"], env["budget"]
    cfg = load_config(config_path)
    L = cfg.limits
    seconds = max(1, int(env["time_budget_ms"] / 1000 * 0.85))  # leave room to write the response before the caller's clock runs out
    limits = dataclasses.replace(L, max_steps=min(L.max_steps, max(0, bud["max_steps"] - 1)),  # the reserved write-the-report call is extra, so the whole run stays inside the share
                                  max_fetches=min(L.max_fetches, bud["max_fetches"]),
                                 max_total_tokens=min(L.max_total_tokens, bud["max_tokens"]), max_wall_seconds=min(L.max_wall_seconds, seconds))
    cfg = dataclasses.replace(cfg, topic=p["topic"], k=p["k"], limits=limits)
    tracer = TeamTracer(trace, env["run_id"], env["request_id"])
    agent = factory(cfg, tracer)
    outcome = agent.run(None)
    usage = {"steps": agent.step, "fetches": agent.fetches, "tokens": agent.tokens}

    if agent.final is None:  # nothing reportable came out
        fatal = agent.fatal
        if isinstance(fatal, TerminalError):
            raise WorkerFailed(str(fatal), type(fatal).__name__.lower())
        if isinstance(fatal, RetriesExhausted):
            raise WorkerBusy(str(fatal), 30)
        return make_response(env, "partial", {"developments": []}, usage, error_obj("no_report", outcome.message[:300], False))

    devs = to_developments(agent.final)
    if outcome.status == "complete":
        return make_response(env, "complete", {"developments": devs}, usage)
    code = "time_budget_exhausted" if "time budget" in outcome.message else "budget_exhausted"
    return make_response(env, "partial", {"developments": devs}, usage, error_obj(code, outcome.message[:300], False))
