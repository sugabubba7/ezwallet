# team/: orchestrator + researcher + verifier (assignment 3)

```
orchestrator (CLI, owns the A1 database via the backend API)
   │  HTTP + Bearer token          │  HTTP + Bearer token
   ▼                               ▼
researcher  POST /research     verifier  POST /verify   (Render free tier)
(the A2 tracker, no memory)    (fetches each cited URL itself)
```

| Part | Path | Port (local) |
|---|---|---|
| Shared contract, trace log, worker lifecycle | `team/shared/` | |
| Researcher | `team/researcher/` | 8101 |
| Verifier | `team/verifier/` | 8102 |
| Orchestrator | `team/orchestrator/` | CLI |
| Tests | `team/tests/` | |

## Run locally (from the repo root, Python 3.11+)

```bash
python3 -m venv team/.venv && source team/.venv/bin/activate && pip install -r team/requirements.txt
# keys: see .env.example (service tokens and URLs; the tracker's own keys live in tracker/.env.local)
RESEARCHER_TOKEN=... uvicorn team.researcher.app:app --port 8101   # terminal 1
VERIFIER_TOKEN=... VERIFIER_API_KEY=... uvicorn team.verifier.app:app --port 8102   # terminal 2
python -m team.orchestrator run --report reports/team-run1.md --trace traces/orchestrator.jsonl   # terminal 3
```

Tests: `team/.venv/bin/python -m pytest -q team/tests tracker/tests`.
"Test it yourself" against a live worker: `python -m team.selftest verifier` (or `researcher`).
Design answers: [ORCHESTRATION.md](../ORCHESTRATION.md).
