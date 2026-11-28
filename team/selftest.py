"""Send the assignment's "Test it yourself" table to a LIVE worker and print PASS/FAIL for each row.

    python -m team.selftest verifier   # uses VERIFIER_URL / VERIFIER_TOKEN
    python -m team.selftest researcher # uses RESEARCHER_URL / RESEARCHER_TOKEN

The duplicate-while-running row sends two copies at once, so it costs one real model call on the verifier. The
researcher rows use a one-second time budget, which makes the agent stop at once, so they cost at most one call.
"""
import json
import os
import sys
import threading
import time
import uuid

import httpx
from dotenv import load_dotenv

load_dotenv("tracker/.env.local")


def envelope(kind: str, **over) -> dict:
    payload = {"claims": [{"claim_id": "c1", "text": "Example Domain is for use in documentation examples.", "source_url": "https://example.com/"}]} \
        if kind == "verifier" else {"topic": "AI memory vault competitors", "k": 3}
    e = {"request_id": str(uuid.uuid4()), "run_id": str(uuid.uuid4()), "time_budget_ms": 60000 if kind == "verifier" else 1000,
         "budget": {"max_steps": 5, "max_fetches": 4, "max_tokens": 20000}, "payload": payload}
    e.update(over)
    return e


def main(kind: str) -> int:
    url, token = os.environ[f"{kind.upper()}_URL"].rstrip("/"), os.environ[f"{kind.upper()}_TOKEN"]
    path = "/verify" if kind == "verifier" else "/research"
    http = httpx.Client(timeout=180)
    results: list[tuple[str, bool, str]] = []

    def post(body, tok=token, raw: bytes | None = None):
        h = {"Authorization": f"Bearer {tok}"} if tok else {}
        return http.post(url + path, content=raw if raw is not None else json.dumps(body), headers=h)

    def check(name: str, ok: bool, detail: str = "") -> None:
        results.append((name, ok, detail))
        print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""))

    print(f"waking {kind} at {url} ...")
    t = time.monotonic()
    while http.get(url + "/healthz").status_code != 200 and time.monotonic() - t < 150:
        time.sleep(3)
    print(f"awake after {time.monotonic() - t:.1f}s (cold start)")

    check("no token -> 401", post(envelope(kind), tok="").status_code == 401)
    check("wrong token -> 401", post(envelope(kind), tok="wrong").status_code == 401)
    check("bad token + garbage body -> 401 (schema not revealed)", post(None, tok="wrong", raw=b"{nope").status_code == 401)
    bad = envelope(kind)
    bad["budget"].pop("max_steps")
    check("body that fails the schema -> 400", post(bad).status_code == 400)

    e = envelope(kind)
    r1, r2 = post(e), post(e)
    check("same request_id and body twice -> same response", r1.status_code == r2.status_code == 200 and r1.json() == r2.json(), f"{r1.status_code}/{r2.status_code}")
    e2 = json.loads(json.dumps(e))
    e2["time_budget_ms"] += 1
    check("same request_id, different body -> 409", post(e2).status_code == 409)

    e3, out = envelope(kind, time_budget_ms=60000 if kind == "verifier" else 15000), {}
    if kind == "verifier":  # several claims, so the first copy is still busy when the second arrives, however fast the model is
        e3["payload"]["claims"] = [{"claim_id": f"c{i}", "text": f"Example Domain statement number {i} about documentation use.", "source_url": "https://example.com/"}
                                   for i in range(1, 7)]
    th = threading.Thread(target=lambda: out.setdefault("first", post(e3)))
    th.start()
    time.sleep(0.4)
    second = post(e3)
    th.join()
    check("same request_id while the first is running -> 503 with Retry-After", second.status_code == 503 and "retry-after" in second.headers,
          f"{second.status_code}, first finished {out['first'].status_code}")

    if kind == "verifier":
        ssrf = envelope(kind)
        ssrf["payload"]["claims"] = [{"claim_id": "m", "text": "x", "source_url": "http://169.254.169.254/latest/meta-data/"},
                                      {"claim_id": "l", "text": "x", "source_url": "http://localhost/"}]
        r = post(ssrf).json()
        v = [x["verdict"] for x in r["result"]["verdicts"]]
        check("metadata / localhost URLs -> unreachable, nothing fetched", v == ["unreachable"] * 2 and r["usage"]["fetches"] == 0, f"{v}, fetches={r['usage']['fetches']}")
    tiny = post(envelope(kind, time_budget_ms=1))
    body = tiny.json()
    check("tiny time_budget_ms -> 200 partial with what it had", tiny.status_code == 200 and body["status"] == "partial", f"{tiny.status_code} {body['status']}")
    failed = [n for n, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("verifier", "researcher"):
        sys.exit("usage: python -m team.selftest verifier|researcher")
    sys.exit(main(sys.argv[1]))
