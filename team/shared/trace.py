"""JSON-lines trace log shared by all three services.

One object per line with exactly these fields: ts, service, run_id, request_id, step, direction (in|out),
endpoint_or_tool, status, latency_ms, attempt, tokens. The fields are fixed in code, so a token or key
cannot end up in a log line by accident. Lines go to stdout (Render captures it) and, if a path is given,
to a file as well, so a single request can be followed across the three logs by run_id and request_id.
"""
import json
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

FIELDS = ("ts", "service", "run_id", "request_id", "step", "direction", "endpoint_or_tool", "status", "latency_ms", "attempt", "tokens")


class Trace:
    def __init__(self, service: str, path: str | None = None, stream=None):
        self.service = service
        self.path = Path(path) if path else None
        self.stream = stream if stream is not None else sys.stdout
        self._lock = threading.Lock()
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, *, run_id, request_id, step, direction: str, endpoint_or_tool: str, status, latency_ms: int | None = None,
            attempt: int = 1, tokens: int | None = None) -> dict:
        assert direction in ("in", "out")
        rec = {"ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "service": self.service, "run_id": run_id,
               "request_id": request_id, "step": step, "direction": direction, "endpoint_or_tool": endpoint_or_tool,
               "status": status, "latency_ms": None if latency_ms is None else int(latency_ms), "attempt": attempt, "tokens": tokens}
        line = json.dumps(rec, ensure_ascii=False)
        with self._lock:
            try:
                self.stream.write(line + "\n")
                self.stream.flush()
            except Exception:  # noqa: BLE001 - a broken log stream must never fail a request
                pass
            if self.path:
                with self.path.open("a") as f:
                    f.write(line + "\n")
        return rec


class Timer:
    def __init__(self):
        self.t0 = time.monotonic()

    def ms(self) -> int:
        return int((time.monotonic() - self.t0) * 1000)
