"""The wire contract between the orchestrator and the two workers. This file is the only thing the three
services share (the assignment allows a shared schema file). It has no I/O and imports no service code.

Request envelope (POST /research, POST /verify):
    {request_id, run_id, time_budget_ms, budget: {max_steps, max_fetches, max_tokens}, payload}
Response envelope (every 200, and the 4xx/5xx bodies reuse `error`):
    {request_id, run_id, status: complete|partial|failed, result, usage: {steps, fetches, tokens}, error}
"""
import hashlib
import json
import re
import uuid
from urllib.parse import urlsplit

VERDICTS = ("supported", "unsupported", "unreachable")
STATUSES = ("complete", "partial", "failed")
MAX_EVIDENCE = 300
MAX_CLAIMS = 60
MAX_TEXT = 2000
MAX_URL = 2048


class SchemaError(ValueError):
    """The message is safe to send back to the caller as the 400 reason."""


def _is_uuid(v) -> bool:
    try:
        return isinstance(v, str) and str(uuid.UUID(v)) == v.lower()
    except ValueError:
        return False


def _obj(v, what: str) -> dict:
    if not isinstance(v, dict):
        raise SchemaError(f"{what} must be an object")
    return v


def _exact(d: dict, keys: set[str], what: str) -> None:
    extra, missing = set(d) - keys, keys - set(d)
    if missing:
        raise SchemaError(f"{what}: missing {', '.join(sorted(missing))}")
    if extra:
        raise SchemaError(f"{what}: unexpected {', '.join(sorted(extra))}")


def _int(v, what: str, lo: int, hi: int) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise SchemaError(f"{what} must be an integer from {lo} to {hi}")
    return v


def _str(v, what: str, lo: int = 1, hi: int = MAX_TEXT) -> str:
    if not isinstance(v, str) or not lo <= len(v.strip()) or len(v) > hi:
        raise SchemaError(f"{what} must be a string of {lo} to {hi} characters")
    return v


# ------------------------------------------------------------------ requests
def validate_envelope(body) -> dict:
    """Checks the envelope and returns it. The payload is checked by the endpoint's own validator."""
    b = _obj(body, "request")
    _exact(b, {"request_id", "run_id", "time_budget_ms", "budget", "payload"}, "request")
    if not _is_uuid(b["request_id"]):
        raise SchemaError("request_id must be a uuid")
    if not _is_uuid(b["run_id"]):
        raise SchemaError("run_id must be a uuid")
    _int(b["time_budget_ms"], "time_budget_ms", 0, 600_000)
    bud = _obj(b["budget"], "budget")
    _exact(bud, {"max_steps", "max_fetches", "max_tokens"}, "budget")
    _int(bud["max_steps"], "budget.max_steps", 0, 1000)
    _int(bud["max_fetches"], "budget.max_fetches", 0, 1000)
    _int(bud["max_tokens"], "budget.max_tokens", 0, 5_000_000)
    _obj(b["payload"], "payload")
    return b


def _validate_claims(claims, what: str, require_url: bool = True) -> list[dict]:
    if not isinstance(claims, list) or not 1 <= len(claims) <= MAX_CLAIMS:
        raise SchemaError(f"{what} must be a list of 1 to {MAX_CLAIMS} claims")
    seen: set[str] = set()
    for c in claims:
        c = _obj(c, "claim")
        _exact(c, {"claim_id", "text", "source_url"}, "claim")
        cid = _str(c["claim_id"], "claim_id", 1, 64)
        if cid in seen:
            raise SchemaError(f"duplicate claim_id {cid!r}")
        seen.add(cid)
        _str(c["text"], "claim.text", 1, MAX_TEXT)
        _str(c["source_url"], "claim.source_url", 1, MAX_URL)
    return claims


def validate_research_payload(p: dict) -> dict:
    _exact(p, {"topic", "k"}, "payload")
    _str(p["topic"], "topic", 1, 1000)
    _int(p["k"], "k", 1, 10)
    return p


def validate_verify_payload(p: dict) -> dict:
    _exact(p, {"claims"}, "payload")
    _validate_claims(p["claims"], "claims")
    return p


# ----------------------------------------------------------------- responses
def _validate_usage(u, what: str) -> dict:
    u = _obj(u, what)
    _exact(u, {"steps", "fetches", "tokens"}, what)
    for k in ("steps", "fetches", "tokens"):
        _int(u[k], f"usage.{k}", 0, 10**9)
    return u


def _validate_error(e) -> dict | None:
    if e is None:
        return None
    e = _obj(e, "error")
    _exact(e, {"code", "message", "retryable"}, "error")
    _str(e["code"], "error.code", 1, 100)
    _str(e["message"], "error.message", 1, 500)
    if not isinstance(e["retryable"], bool):
        raise SchemaError("error.retryable must be a boolean")
    return e


def validate_response_envelope(body, request_id: str, run_id: str) -> dict:
    b = _obj(body, "response")
    _exact(b, {"request_id", "run_id", "status", "result", "usage", "error"}, "response")
    if b["request_id"] != request_id or b["run_id"] != run_id:
        raise SchemaError("response ids do not match the request")
    if b["status"] not in STATUSES:
        raise SchemaError("response status is not complete, partial or failed")
    _validate_usage(b["usage"], "usage")
    err = _validate_error(b["error"])
    if b["status"] != "complete" and err is None:
        raise SchemaError("a partial or failed response must carry an error")
    _obj(b["result"], "result")
    return b


def validate_research_result(result: dict) -> list[dict]:
    """Returns the developments. Raises SchemaError on anything off-contract."""
    _exact(result, {"developments"}, "result")
    devs = result["developments"]
    if not isinstance(devs, list) or len(devs) > 10:
        raise SchemaError("developments must be a list of at most 10")
    ids: set[str] = set()
    claim_ids: set[str] = set()
    for d in devs:
        d = _obj(d, "development")
        _exact(d, {"id", "title", "summary", "claims"}, "development")
        did = _str(d["id"], "development.id", 1, 64)
        if did in ids:
            raise SchemaError(f"duplicate development id {did!r}")
        ids.add(did)
        _str(d["title"], "development.title", 1, 300)
        _str(d["summary"], "development.summary", 1, 4000)
        for c in _validate_claims(d["claims"], "development.claims"):
            if c["claim_id"] in claim_ids:
                raise SchemaError(f"duplicate claim_id {c['claim_id']!r}")
            claim_ids.add(c["claim_id"])
    return devs


def validate_verify_result(result: dict, sent_claim_ids: set[str]) -> list[dict]:
    """Every claim_id must be one the orchestrator sent, and each may appear once."""
    _exact(result, {"verdicts"}, "result")
    vs = result["verdicts"]
    if not isinstance(vs, list) or len(vs) > len(sent_claim_ids):
        raise SchemaError("verdicts must be a list no longer than the claims sent")
    seen: set[str] = set()
    for v in vs:
        v = _obj(v, "verdict")
        _exact(v, {"claim_id", "verdict", "evidence"}, "verdict")
        if v["claim_id"] not in sent_claim_ids:
            raise SchemaError("verdict for a claim_id that was not sent")
        if v["claim_id"] in seen:
            raise SchemaError("two verdicts for one claim_id")
        seen.add(v["claim_id"])
        if v["verdict"] not in VERDICTS:
            raise SchemaError("verdict must be supported, unsupported or unreachable")
        if v["verdict"] == "supported":
            if not isinstance(v["evidence"], str) or not v["evidence"].strip() or len(v["evidence"]) > MAX_EVIDENCE:
                raise SchemaError(f"a supported verdict needs evidence of 1 to {MAX_EVIDENCE} characters")
        elif v["evidence"] is not None:
            raise SchemaError("evidence must be null unless the verdict is supported")
    return vs


# ------------------------------------------------------------------- helpers
def body_hash(body: dict) -> str:
    """Same JSON once parsed means the same hash: key order and whitespace do not matter."""
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def error_obj(code: str, message: str, retryable: bool) -> dict:
    return {"code": code, "message": message[:500], "retryable": retryable}


def make_response(env: dict, status: str, result: dict, usage: dict, error: dict | None = None) -> dict:
    return {"request_id": env["request_id"], "run_id": env["run_id"], "status": status, "result": result,
            "usage": {"steps": int(usage.get("steps", 0)), "fetches": int(usage.get("fetches", 0)), "tokens": int(usage.get("tokens", 0))},
            "error": error}


def host_of(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


# A sentence ends at . ! ? followed by space and a capital letter. Not after an abbreviation ("Nov. 10", "Inc. announced",
# "U.S. firms"), and never before a digit, so "on Nov. 10, led by" stays in one claim.
_ABBREV = {"jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec", "inc", "ltd", "co", "corp", "mr", "mrs", "ms", "dr",
           "vs", "etc", "approx", "no", "st", "u.s", "e.g", "i.e", "fig"}
_END = re.compile(r"[.!?][\"')]*\s+(?=[A-Z])")


def sentences(text: str, limit: int = 3) -> list[str]:
    """Plain sentence split used to turn a development summary into claims."""
    text, parts, start = " ".join(text.split()), [], 0
    for m in _END.finditer(text):
        last = text[start:m.start() + 1].split()[-1].rstrip(".!?\"')").lower() if text[start:m.start() + 1].split() else ""
        if m.group(0)[0] == "." and last in _ABBREV:
            continue
        parts.append(text[start:m.end()].strip())
        start = m.end()
    parts.append(text[start:].strip())
    parts = [p for p in parts if len(p) >= 20]
    return (parts or [text])[:limit]
