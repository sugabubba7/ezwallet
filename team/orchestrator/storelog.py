"""The orchestrator's calls to the A1 backend (wake, login, load state, start run, save run, attach report) go through
tracker.store.ApiStore, which reports to a tracker `Tracer`. This adapter writes those rows into the team's JSON-lines log
so that EVERY call the orchestrator makes is in it, with the run_id."""
from tracker.tracer import Tracer

from ..shared.trace import Trace


class StoreTracer(Tracer):
    def __init__(self, team: Trace):
        super().__init__(None)
        self.team, self.run_id = team, "-"

    def log(self, *, step, kind, service, tool, args=None, status, latency_ms, tokens_in=None, tokens_out=None, credits=None, note=None) -> None:
        super().log(step=step, kind=kind, service=service, tool=tool, args=args, status=status, latency_ms=latency_ms, tokens_in=tokens_in,
                    tokens_out=tokens_out, credits=credits, note=note)
        self.team.log(run_id=self.run_id, request_id="-", step="state", direction="out", endpoint_or_tool=f"backend:{tool}", status=status,
                      latency_ms=latency_ms)
