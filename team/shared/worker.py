"""The request lifecycle every worker shares: authenticate, validate, de-duplicate, run, remember.

Order matters (assignment, section 3): the token is checked BEFORE the body is parsed, so an unauthenticated
caller learns nothing about the schema. Then: 400 bad body, then the idempotency table, then the work.

Idempotency table (request_id -> body hash, state, stored response), kept in memory:
  * same id, same body, finished   -> the stored response again; no model calls, no fetches
  * same id, same body, running    -> 503 + Retry-After; the work is NOT started a second time
  * same id, different body        -> 409, never retried
  * 503 results are not stored: the caller is told to try again, so the next copy must be allowed to run.
The table lives in the process. When Render spins the verifier down it is lost; see ORCHESTRATION.md.
"""
import hmac
import json
import os
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass

from .contract import SchemaError, body_hash, error_obj, validate_envelope
from .trace import Timer, Trace

MAX_BODY_BYTES = 256 * 1024
MAX_STORED = 500
RETRY_AFTER_RUNNING = 5


class WorkerBusy(Exception):
    """Transient: rate limit, overload. Becomes a 503 with Retry-After (and is not stored)."""

    def __init__(self, message: str, retry_after: int = 10):
        super().__init__(message)
        self.retry_after = max(1, int(retry_after))


class WorkerFailed(Exception):
    """Retrying will not help (bad model key, exhausted daily quota). Becomes a 500, status failed."""

    def __init__(self, message: str, code: str = "worker_failed"):
        super().__init__(message)
        self.code = code


@dataclass
class Reply:
    status: int
    body: dict
    headers: dict


@dataclass
class _Entry:
    digest: str
    state: str  # running | done
    reply: Reply | None = None


class Worker:
    def __init__(self, service: str, token_env: str, endpoint: str, validate_payload: Callable[[dict], dict],
                 handler: Callable[[dict], dict], trace: Trace):
        self.service, self.token_env, self.endpoint = service, token_env, endpoint
        self.validate_payload, self.handler, self.trace = validate_payload, handler, trace
        self._lock = threading.Lock()
        self._table: "OrderedDict[str, _Entry]" = OrderedDict()

    # ----------------------------------------------------------------- auth
    def authorized(self, authorization: str | None) -> bool:
        expected = os.environ.get(self.token_env, "")
        if not expected or not authorization or not authorization.startswith("Bearer "):
            return False  # no token configured = nobody gets in
        return hmac.compare_digest(authorization[7:].strip().encode(), expected.encode())

    # --------------------------------------------------------------- handle
    def handle(self, authorization: str | None, raw: bytes) -> Reply:
        t = Timer()
        if not self.authorized(authorization):
            return self._done(None, None, "-", 401, error_obj("unauthorized", "missing or wrong service token", False), t)
        if len(raw) > MAX_BODY_BYTES:
            return self._done(None, None, "-", 400, error_obj("bad_request", "request body too large", False), t)
        body = None
        try:
            body = json.loads(raw)
            env = validate_envelope(body)
            self.validate_payload(env["payload"])
        except (ValueError, SchemaError, RecursionError) as e:
            msg = str(e) if isinstance(e, SchemaError) else "body is not valid JSON"
            ids = body if isinstance(body, dict) else {}
            rid, rrun = ids.get("request_id"), ids.get("run_id")
            return self._done(rrun if isinstance(rrun, str) else None, rid if isinstance(rid, str) else None, "-", 400,
                              error_obj("bad_request", msg, False), t)

        rid, run = env["request_id"], env["run_id"]
        digest = body_hash(body)
        with self._lock:
            entry = self._table.get(rid)
            if entry is not None:
                if entry.digest != digest:
                    return self._done(run, rid, "replay", 409, error_obj("request_id_reused", "this request_id was used with a different body", False), t)
                if entry.state == "running":
                    return self._done(run, rid, "replay", 503, error_obj("in_progress", "the same request_id is still being processed", True), t,
                                      headers={"Retry-After": str(RETRY_AFTER_RUNNING)})
                self.trace.log(run_id=run, request_id=rid, step="replay", direction="in", endpoint_or_tool=self.endpoint,
                               status=entry.reply.status, latency_ms=t.ms())
                return entry.reply
            self._table[rid] = _Entry(digest, "running")
            while len(self._table) > MAX_STORED:
                self._table.popitem(last=False)

        self.trace.log(run_id=run, request_id=rid, step="start", direction="in", endpoint_or_tool=self.endpoint, status="received", latency_ms=0)
        try:
            result = self.handler(env)
            reply = Reply(200, result, {})
            tokens = result.get("usage", {}).get("tokens")
            status: int | str = f"200 {result.get('status')}"
        except WorkerBusy as e:
            with self._lock:
                self._table.pop(rid, None)  # not stored: the retry has to be allowed to run
            return self._done(run, rid, "end", 503, error_obj("busy", str(e), True), t, headers={"Retry-After": str(e.retry_after)})
        except WorkerFailed as e:
            reply = Reply(500, {"request_id": rid, "run_id": run, "status": "failed", "result": {}, "usage": {"steps": 0, "fetches": 0, "tokens": 0},
                                "error": error_obj(e.code, str(e), False)}, {})
            tokens, status = None, 500
        except Exception as e:  # noqa: BLE001 - a bug must become a 500, never a hung or crashed worker
            reply = Reply(500, {"request_id": rid, "run_id": run, "status": "failed", "result": {}, "usage": {"steps": 0, "fetches": 0, "tokens": 0},
                                "error": error_obj("internal_error", f"{type(e).__name__}", False)}, {})
            tokens, status = None, 500
        with self._lock:
            ent = self._table.get(rid)
            if ent is not None:
                ent.state, ent.reply = "done", reply
        self.trace.log(run_id=run, request_id=rid, step="end", direction="in", endpoint_or_tool=self.endpoint, status=status,
                       latency_ms=t.ms(), tokens=tokens)
        return reply

    def _done(self, run_id, request_id, step, status: int, err: dict, t: Timer, headers: dict | None = None) -> Reply:
        self.trace.log(run_id=run_id, request_id=request_id, step=step, direction="in", endpoint_or_tool=self.endpoint, status=status, latency_ms=t.ms())
        return Reply(status, {"request_id": request_id, "run_id": run_id, "status": "failed", "result": {}, "usage": {"steps": 0, "fetches": 0, "tokens": 0},
                              "error": err}, headers or {})
