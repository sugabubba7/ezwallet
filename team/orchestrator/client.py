"""How the orchestrator talks to one worker over HTTP, and what it does when the network misbehaves.

Rules (assignment sections 6 and 7):
  * Transient failures are retried with exponential backoff and a cap: connection refused, timeouts, and 502/503/504
    (Render's gateway answers 502/503 while a sleeping instance wakes). A Retry-After header is honoured.
  * A retry resends the EXACT SAME bytes with the same request_id. The body is built once and never changed,
    so a worker that already did the work recognises the copy and replies from its table instead of redoing it.
  * 400, 401, 409 and 500 are terminal: they stop at once with the worker's reason, and are never retried.
  * The orchestrator's own timeout is time_budget_ms + a margin, so it always outlasts the worker's clock.
  * Before the first request the worker's /healthz is polled until it answers: a cold start happens BEFORE the
    worker receives anything, so it must not eat the request's time budget.
  * An answer that breaks the contract is that worker failing (no retry); its content never reaches the report.
Latency is measured here, on the caller's clock.
"""
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx

from ..shared.contract import SchemaError, validate_response_envelope
from ..shared.trace import Timer, Trace
from .config import Network, WorkerCfg

TRANSIENT_STATUS = (502, 503, 504)
TERMINAL_STATUS = (400, 401, 409, 500)


@dataclass
class CallResult:
    worker: str
    request_id: str
    ok: bool = False
    body: dict | None = None  # the validated response envelope, only when ok
    kind: str = ""  # ok | no_answer | busy | terminal | malformed | not_awake
    reason: str = ""
    attempts: int = 0
    latency_ms: int = 0
    usage: dict = field(default_factory=lambda: {"steps": 0, "fetches": 0, "tokens": 0})
    answered: bool = False  # did the worker ever send a valid reply? (if not, the full share is charged)
    status: int | None = None  # the last HTTP status received, if any
    parsed: object = None  # what the result validator returned (the checked developments or verdicts)


class WorkerClient:
    def __init__(self, cfg: WorkerCfg, net: Network, trace: Trace, *, client: httpx.Client | None = None,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic):
        self.cfg, self.net, self.trace = cfg, net, trace
        self.http = client or httpx.Client()
        self.sleep, self.clock = sleep, clock
        self.cold_start_ms: int | None = None

    # ------------------------------------------------------------------ wake
    def wake(self, run_id: str) -> bool:
        """Poll /healthz until the worker answers. The time this takes is the cold start, reported in the trace."""
        t = Timer()
        deadline = self.clock() + self.net.wake_max_seconds
        attempt = 0
        while True:
            attempt += 1
            tt = Timer()
            status: int | str
            try:
                r = self.http.get(f"{self.cfg.url}/healthz", timeout=min(30.0, max(5.0, self.net.wake_poll_seconds * 4)))
                status = r.status_code
            except (httpx.TimeoutException, httpx.TransportError) as e:
                r, status = None, type(e).__name__
            self.trace.log(run_id=run_id, request_id="-", step="wake", direction="out", endpoint_or_tool=f"GET {self.cfg.name}/healthz", status=status,
                           latency_ms=tt.ms(), attempt=attempt)
            if r is not None and r.status_code == 200:
                self.cold_start_ms = t.ms()
                return True
            if self.clock() + self.net.wake_poll_seconds > deadline:
                self.cold_start_ms = t.ms()
                return False
            self.sleep(self.net.wake_poll_seconds)

    # ------------------------------------------------------------------ call
    def call(self, path: str, envelope: dict, validate_result: Callable[[dict], object], *, step: str) -> CallResult:
        rid, run = envelope["request_id"], envelope["run_id"]
        payload = json.dumps(envelope).encode()  # built ONCE: every retry sends these exact bytes
        timeout = (envelope["time_budget_ms"] + self.net.margin_ms) / 1000
        out = CallResult(self.cfg.name, rid)
        total = Timer()
        headers = {"Authorization": f"Bearer {self.cfg.token}", "Content-Type": "application/json"}
        for attempt in range(1, self.net.max_attempts + 1):
            out.attempts = attempt
            t = Timer()
            retry_after: float | None = None
            try:
                r = self.http.post(f"{self.cfg.url}{path}", content=payload, headers=headers, timeout=timeout)
            except (httpx.TimeoutException, httpx.TransportError) as e:
                self.trace.log(run_id=run, request_id=rid, step=step, direction="out", endpoint_or_tool=f"POST {self.cfg.name}{path}",
                               status=type(e).__name__, latency_ms=t.ms(), attempt=attempt)
                out.kind, out.reason = "no_answer", f"no answer ({type(e).__name__})"
            else:
                self.trace.log(run_id=run, request_id=rid, step=step, direction="out", endpoint_or_tool=f"POST {self.cfg.name}{path}",
                               status=r.status_code, latency_ms=t.ms(), attempt=attempt, tokens=_tokens(r))
                out.status = r.status_code
                if r.status_code == 200:
                    out.latency_ms = total.ms()
                    return self._accept(out, r, validate_result, run, rid)
                reason = _reason(r)
                if r.status_code in TERMINAL_STATUS:
                    out.kind, out.reason, out.answered, out.latency_ms = "terminal", f"HTTP {r.status_code}: {reason}", True, total.ms()
                    return out  # never retried
                if r.status_code in TRANSIENT_STATUS:
                    out.kind, out.reason, out.answered = "busy", f"HTTP {r.status_code}: {reason}", True
                    retry_after = _retry_after(r)
                else:
                    out.kind, out.reason, out.answered, out.latency_ms = "terminal", f"unexpected HTTP {r.status_code}", True, total.ms()
                    return out
            if attempt == self.net.max_attempts:
                break
            if retry_after is not None and retry_after > self.net.max_retry_after_seconds:
                out.reason += f" (asked for {retry_after:.0f}s, more than the {self.net.max_retry_after_seconds:.0f}s allowed)"
                break
            delay = retry_after if retry_after is not None else min(self.net.max_delay_seconds, self.net.base_delay_seconds * 2 ** (attempt - 1))
            self.sleep(delay)
        out.latency_ms = total.ms()
        out.reason = f"gave up after {out.attempts} attempts: {out.reason}"
        return out

    def _accept(self, out: CallResult, r: httpx.Response, validate_result, run: str, rid: str) -> CallResult:
        try:
            body = validate_response_envelope(r.json(), rid, run)
            out.parsed = validate_result(body["result"])
        except (ValueError, SchemaError, KeyError, TypeError) as e:
            out.kind, out.answered = "malformed", True
            out.reason = f"malformed response: {e if isinstance(e, SchemaError) else 'not valid JSON'}"  # worker text is not echoed
            return out
        out.ok, out.body, out.kind, out.answered, out.usage = True, body, "ok", True, body["usage"]
        return out


def _reason(r: httpx.Response) -> str:
    try:
        e = r.json().get("error") or {}
        return f"{e.get('code', 'error')}: {str(e.get('message', ''))[:200]}"
    except (ValueError, AttributeError):
        return "no reason given"


def _retry_after(r: httpx.Response) -> float | None:
    v = r.headers.get("retry-after")
    try:
        return max(0.0, float(v)) if v is not None else None
    except ValueError:
        return None


def _tokens(r: httpx.Response) -> int | None:
    try:
        t = r.json()["usage"]["tokens"]
        return t if isinstance(t, int) and not isinstance(t, bool) else None
    except (ValueError, KeyError, TypeError):
        return None
