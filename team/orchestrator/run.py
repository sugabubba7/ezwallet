"""The orchestrator: plain code, no model, no agent framework. It decides nothing that code cannot decide.

One run, in order:
  1. wake the backend, log in, load last run's state (the orchestrator is the ONLY service that touches the database)
  2. split the run's total budget between the workers (config.yaml `team:`), wake the verifier in the background
     while the researcher works (its cold start overlaps the researcher's time instead of adding to it)
  3. POST /research -> validate the answer against the contract
  4. POST /verify with every claim and its cited URL (and nothing else) -> validate: every claim_id must be one we sent
  5. write the report from both results and save the whole run through the backend API
Failure rules: a worker that fails or never answers makes the report PARTIAL and is named in it. If the verifier is
down, its claims show as `unverified`. If the researcher is down, the report says there are no new results and shows
last run's top K as STALE. A response that breaks the contract counts as that worker failing and none of its content
is used. Nothing a worker returns can change routing, instructions or budget: the only fields the orchestrator acts
on are validated integers (usage) and enumerations (status, verdict).
"""
import re
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from tracker.dedupe import canonical_url, similarity
from tracker.errors import TrackerError

from ..shared.contract import validate_research_result, validate_verify_result
from ..shared.trace import Trace
from . import report as report_mod
from .client import CallResult, WorkerClient
from .config import RESOURCES, TeamCfg

USAGE_KEY = {"max_steps": "steps", "max_fetches": "fetches", "max_tokens": "tokens"}
_HTTP_URL = re.compile(r"^https?://[^\s<>\"']+$", re.IGNORECASE)


class Ledger:
    """One budget per run. Each request_id is counted once, however many retries or stored copies came back."""

    def __init__(self, total: dict):
        self.total = dict(total)
        self.charged = {k: 0 for k in RESOURCES}
        self._counted: set[str] = set()

    def charge(self, res: CallResult, share: dict) -> None:
        if res.request_id in self._counted:
            return
        self._counted.add(res.request_id)
        for k in RESOURCES:
            if res.ok:
                n = res.usage[USAGE_KEY[k]]  # what the worker reported
            elif res.status in (400, 401, 409):
                n = 0  # refused before any work started
            else:
                n = share[k]  # no answer, a bad answer, or a failure mid-work: we cannot know what it spent, so charge the full share
            self.charged[k] += n

    def remaining(self) -> dict:
        return {k: self.total[k] - self.charged[k] for k in RESOURCES}

    @property
    def over(self) -> bool:
        return any(self.charged[k] > self.total[k] for k in RESOURCES)


@dataclass
class RunResult:
    status: str
    run_id: int | None
    saved: bool
    report_md: str
    failed: list[dict] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    ledger: dict = field(default_factory=dict)


def match_existing(dev: dict, known: list[dict], used: set[int], auto_merge: float) -> int | None:
    """Is this the same development we reported before? By a shared source URL, else by text similarity (the same
    rule the A2 tracker used). Each earlier development can be matched once per run (the backend demands it)."""
    urls = {canonical_url(c["source_url"]) for c in dev["claims"]}
    for k in known:
        if k["id"] not in used and any(canonical_url(s["url"]) in urls for s in k["sources"]):
            return k["id"]
    best, best_id = 0.0, None
    for k in known:
        if k["id"] in used:
            continue
        s = similarity(dev["title"] + " " + dev["summary"], k["title"] + " " + k["summary"])
        if s > best:
            best, best_id = s, k["id"]
    return best_id if best >= auto_merge else None


class Orchestrator:
    def __init__(self, team: TeamCfg, store, researcher: WorkerClient, verifier: WorkerClient, trace: Trace, *, topic: str, k: int,
                 auto_merge: float = 0.70, clock: Callable[[], float] = time.monotonic):
        self.team, self.store, self.researcher, self.verifier, self.trace = team, store, researcher, verifier, trace
        self.topic, self.k, self.auto_merge, self.clock = topic, k, auto_merge, clock

    # ---------------------------------------------------------------- helpers
    def _envelope(self, run_uuid: str, time_budget_ms: int, share: dict, payload: dict) -> dict:
        return {"request_id": str(uuid.uuid4()), "run_id": run_uuid, "time_budget_ms": time_budget_ms, "budget": dict(share), "payload": payload}

    @staticmethod
    def _worker_summary(client: WorkerClient, res: CallResult | None, status: str) -> dict | None:
        if res is None:
            return None
        return {"status": status, "request_id": res.request_id, "attempts": res.attempts, "latency_ms": res.latency_ms, "usage": res.usage,
                "kind": res.kind, "cold_start_ms": client.cold_start_ms}

    @staticmethod
    def _share_envelope_budget(share: dict) -> dict:
        return {k: share[k] for k in RESOURCES}

    # -------------------------------------------------------------------- run
    def run(self) -> RunResult:
        t0 = self.clock()
        run_uuid = str(uuid.uuid4())
        if hasattr(getattr(self.store, "tracer", None), "run_id"):
            self.store.tracer.run_id = run_uuid  # backend calls get the same run_id as the worker calls
        self.store.wake()
        self.store.login()
        state = self.store.state()
        db_run = self.store.start_run(self.topic, self.k)
        r_share, v_share = self.team.split()
        ledger = Ledger(self.team.total)
        failed: list[dict] = []
        res_r = res_v = None
        devs: list[dict] = []
        verdicts: dict[str, dict] = {}

        # the verifier's cold start (about a minute on Render's free tier) overlaps the researcher's work
        awake: dict[str, bool] = {}
        waker = threading.Thread(target=lambda: awake.setdefault("v", self.verifier.wake(run_uuid)), daemon=True)
        waker.start()

        # ---- researcher
        if self.researcher.wake(run_uuid):
            env = self._envelope(run_uuid, self.team.researcher.time_budget_ms, r_share, {"topic": self.topic, "k": self.k})
            res_r = self.researcher.call("/research", env, validate_research_result, step="research")
        else:
            res_r = CallResult("researcher", str(uuid.uuid4()), kind="not_awake", reason="did not wake up in time")
        ledger.charge(res_r, r_share)
        if res_r.ok:
            devs = list(res_r.parsed)[: self.k]
            if res_r.body["status"] != "complete":
                e = res_r.body["error"]
                failed.append({"worker": "researcher", "reason": f"{e['code']}: {e['message']}"})
        else:
            failed.append({"worker": "researcher", "reason": res_r.reason})

        # ---- verifier
        claims = [dict(c) for d in devs for c in d["claims"]]
        waker.join()
        if claims:
            rem = ledger.remaining()
            v_budget = {k: min(v_share[k], rem[k]) for k in RESOURCES}
            if ledger.over or any(v_budget[k] <= 0 for k in RESOURCES):
                failed.append({"worker": "verifier", "reason": "skipped: the run's budget is spent"})
            elif not awake.get("v"):
                res_v = CallResult("verifier", str(uuid.uuid4()), kind="not_awake", reason="did not wake up in time")
                ledger.charge(res_v, v_budget)
                failed.append({"worker": "verifier", "reason": res_v.reason})
            else:
                sent = {c["claim_id"] for c in claims}
                env = self._envelope(run_uuid, self.team.verifier.time_budget_ms, v_budget, {"claims": claims})
                res_v = self.verifier.call("/verify", env, lambda result: validate_verify_result(result, sent), step="verify")
                ledger.charge(res_v, v_budget)
                if res_v.ok:
                    verdicts = {v["claim_id"]: v for v in res_v.parsed}
                    if res_v.body["status"] != "complete":
                        e = res_v.body["error"]
                        failed.append({"worker": "verifier", "reason": f"{e['code']}: {e['message']}"})
                else:
                    failed.append({"worker": "verifier", "reason": res_v.reason})

        # ---- label every claim: a verdict only if the verifier gave one, else `unverified`
        counts = {l: 0 for l in report_mod.LABELS}
        for d in devs:
            for c in d["claims"]:
                v = verdicts.get(c["claim_id"])
                c["label"], c["evidence"] = (v["verdict"], v["evidence"]) if v else ("unverified", None)
                counts[c["label"]] += 1

        # ---- save (only the orchestrator writes the database)
        known = state.get("developments", [])
        used: set[int] = set()
        persisted: list[dict] = []
        dev_payload: list[dict] = []
        for d in devs:
            sources, seen_urls = [], set()
            for c in d["claims"]:
                if _HTTP_URL.match(c["source_url"]) and c["source_url"] not in seen_urls:
                    seen_urls.add(c["source_url"])
                    ev = next((x["evidence"] for x in d["claims"] if x["source_url"] == c["source_url"] and x["label"] == "supported" and x["evidence"]), "")
                    sources.append({"url": c["source_url"], "title": "", "quote": ev})
            if not sources:
                continue
            ex = match_existing(d, known, used, self.auto_merge)
            if ex is not None:
                used.add(ex)
            rank = len(persisted) + 1
            persisted.append({**d, "rank": rank})
            dev_payload.append({"existing_id": ex, "title": d["title"][:200], "summary": d["summary"][:4000], "rank": rank, "sources": sources[:12]})

        status = "complete" if not failed else "partial"
        reason = ("; ".join(f"{f['worker']} failed: {f['reason']}" for f in failed))[:300] or None
        stats = {
            "steps": sum(w.usage["steps"] for w in (res_r, res_v) if w), "fetches": sum(w.usage["fetches"] for w in (res_r, res_v) if w),
            "tokens": sum(w.usage["tokens"] for w in (res_r, res_v) if w), "wall_seconds": round(self.clock() - t0, 1),
            "retries": sum(max(0, w.attempts - 1) for w in (res_r, res_v) if w),
            "team": {"failed_workers": [f["worker"] for f in failed], "claims": {str(d["rank"]): [
                {"claim_id": c["claim_id"], "text": c["text"][:500], "source_url": c["source_url"][:2048], "label": c["label"], "evidence": c["evidence"]}
                for c in d["claims"]] for d in persisted}, "counts": counts, "stale": bool(failed and any(f["worker"] == "researcher" for f in failed) and not devs),
                "budget": {"total": ledger.total, "charged": ledger.charged},
                "workers": {"researcher": self._worker_summary(self.researcher, res_r, "ok" if res_r and res_r.ok else "failed"),
                            "verifier": self._worker_summary(self.verifier, res_v, "ok" if res_v and res_v.ok else "failed")}},
        }
        saved, ranked, dropped = False, [], []
        try:
            detail = self.store.finish_run(db_run, {"status": status, "partial_reason": reason, "report_md": "", "stats": stats, "articles": [],
                                                    "developments": dev_payload})
            ranked, dropped, saved = detail["developments"], detail["dropped"], True
        except TrackerError as e:
            failed.append({"worker": "backend", "reason": f"could not save the run: {str(e)[:200]}"})
            status = "partial"
        section_by_rank = {r["rank"]: r["section"] for r in ranked}
        stale: list[dict] = []
        if not devs and any(f["worker"] == "researcher" for f in failed):
            by_id = {d["id"]: d for d in known}
            stale = [{"rank": t["rank"], "title": by_id[t["development_id"]]["title"], "summary": by_id[t["development_id"]]["summary"]}
                     for t in sorted(state.get("last_topk", []), key=lambda t: t["rank"]) if t["development_id"] in by_id]
        shown = [{**d, "section": section_by_rank.get(d["rank"], "new")} for d in persisted]
        md = report_mod.render(topic=self.topic, k=self.k, run_id=db_run if saved else None, status=status, failed=failed, developments=shown,
                               stale=stale, dropped=dropped, workers=stats["team"]["workers"], budget=stats["team"]["budget"], counts=counts)
        if saved:
            try:
                self.store.attach_report(db_run, md)
            except TrackerError:
                pass
        return RunResult(status, db_run, saved, md, failed, stats, {"total": ledger.total, "charged": ledger.charged})
