"""python -m team.orchestrator run [--report reports/team-run1.md] [--trace traces/orchestrator.jsonl]

Needs (see .env.example): RESEARCHER_URL, RESEARCHER_TOKEN, VERIFIER_URL, VERIFIER_TOKEN, and the tracker's backend login
(TRACKER_API_URL, TRACKER_LOGIN, TRACKER_PASSWORD) in tracker/.env.local. Policy comes from config.yaml.
"""
import argparse
import os
import sys
from pathlib import Path

from tracker.config import load_config, need_env
from tracker.errors import TrackerError
from tracker.store import ApiStore

from ..shared.trace import Trace
from .client import WorkerClient
from .config import load_team
from .run import Orchestrator
from .storelog import StoreTracer


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m team.orchestrator")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the team once")
    r.add_argument("--report", default="reports/team-latest.md")
    r.add_argument("--trace", default="traces/orchestrator.jsonl")
    r.add_argument("--config", default=None)
    a = ap.parse_args(argv)

    cfg = load_config(a.config)  # also loads tracker/.env.local
    try:
        team = load_team(cfg.path, dict(os.environ))
        trace = Trace("orchestrator", a.trace)
        s = cfg.state
        store = ApiStore(need_env(s["api_url_env"]), need_env(s["login_env"]), need_env(s["password_env"]), cfg.retry, StoreTracer(trace))
        orch = Orchestrator(team, store, WorkerClient(team.researcher, team.network, trace), WorkerClient(team.verifier, team.network, trace), trace,
                            topic=cfg.topic, k=cfg.k, auto_merge=cfg.dedupe_auto_merge)
        out = orch.run()
    except (TrackerError, ValueError) as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        return 2
    Path(a.report).parent.mkdir(parents=True, exist_ok=True)
    Path(a.report).write_text(out.report_md)
    names = ", ".join(f["worker"] for f in out.failed)
    print(f"{out.status.upper()}" + (f" (failed: {names})" if names else "") + f"\nreport: {a.report}\ntrace:  {a.trace}\nrun id: {out.run_id}"
          f"  steps={out.stats['steps']} fetches={out.stats['fetches']} tokens={out.stats['tokens']}")
    return {"complete": 0, "partial": 1}.get(out.status, 2)


if __name__ == "__main__":
    sys.exit(main())
