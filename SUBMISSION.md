# Assignment submission: Agentic Orchestration (coding)

CSCI-GA.2630 · Foundations of Networks and Mobile Systems · Sumit Singh

**Repository:** https://github.com/sugabubba7/ezwallet, branch `a3-agentic-orchestration`

**Tracker screen (Vercel preview of this branch):** https://ezwallet-heqc5wgt0-sumits-projects-61989183.vercel.app/tracker (may sit behind Vercel login; screenshots of runs #33 and #34 are in the submission)

**Verifier (Render):** https://ezwallet-vxyg.onrender.com/healthz

## 1. What was built

The A2 competitor tracker became a team of three services that talk only over HTTP:

```
                 ┌─────────────── orchestrator (plain Python CLI) ───────────────┐
                 │  budget split · retries · timeouts · report · all saved state │
                 └──────┬──────────────────────────────────────────┬─────────────┘
          Bearer token  │ POST /research                           │ POST /verify  Bearer token
                        ▼                                          ▼
              researcher (A2 tracker)                    verifier (new agent, Render free tier)
              searches, ranks, splits                    fetches each cited URL ITSELF,
              developments into claims                   gets only {claim_id, text, source_url}
                        │                                          │
                        └─ no database ─┐                          └─ no database
                                        ▼
        A1 backend API → Neon database (run history and last top K: orchestrator only)
```

| Part | Where |
|---|---|
| Wire contract, trace log, request lifecycle (token → 400 → idempotency → work) | [team/shared/](team/shared/) |
| Researcher (the tracker behind `POST /research`) | [team/researcher/](team/researcher/) |
| Verifier (fetch guardrails, verdict rules) | [team/verifier/](team/verifier/) |
| Orchestrator (run loop, retries, budget ledger, report) | [team/orchestrator/](team/orchestrator/) |
| Tracker screen: claim labels, evidence, failed worker | [frontend/src/app/tracker/page.tsx](frontend/src/app/tracker/page.tsx) |
| Budget and timeouts | `team:` block in [config.yaml](config.yaml) |
| Every secret the services read | [.env.example](.env.example) |
| Render service for the verifier | [render.yaml](render.yaml) (`relay-verifier`) |

## 2. The written answers and evidence

| Deliverable | File |
|---|---|
| ORCHESTRATION.md (the five questions) | [ORCHESTRATION.md](ORCHESTRATION.md) |
| Every requirement on the sheet, checked against the code and tests | [docs/A3_REQUIREMENTS_REPORT.md](docs/A3_REQUIREMENTS_REPORT.md) |
| Hand check of the verifier's verdicts | [docs/HAND_CHECK.md](docs/HAND_CHECK.md) |
| Report of each final run | [reports/hand-checked/run-33.md](reports/hand-checked/run-33.md), [reports/hand-checked/run-34.md](reports/hand-checked/run-34.md) |
| Trace logs (JSON lines; follow a request by `run_id` and `request_id`) | [traces/local-runs-33-34/orchestrator.jsonl](traces/local-runs-33-34/orchestrator.jsonl), [researcher.jsonl](traces/local-runs-33-34/researcher.jsonl), [verifier.jsonl](traces/local-runs-33-34/verifier.jsonl) |

## 3. How to run it

```bash
python3.11 -m venv team/.venv && source team/.venv/bin/activate && pip install -r team/requirements.txt
# fill tracker/.env.local from .env.example (tokens, URLs, model keys, backend login)
uvicorn team.researcher.app:app --port 8101      # terminal 1
uvicorn team.verifier.app:app --port 8102        # terminal 2 (or the Render URL in VERIFIER_URL)
python -m team.orchestrator run --report reports/team-run1.md --trace traces/orchestrator.jsonl

pytest -q team/tests tracker/tests               # 124 passed, 1 skipped
python -m team.selftest verifier                 # the sheet's "Test it yourself" table, live
python -m team.selftest researcher
```

## 4. Evidence that it works

**Automated tests: 124 passed, 1 skipped** (64 are the A2 tracker's; 60 are new). The new ones include each row of the sheet's test table for both workers, the SSRF cases (loopback, private, link-local, metadata, IPv6, a public URL that redirects to the metadata address), and the orchestrator against down workers, 503s, a timeout after the work was done (the retry gets the stored copy: no new model calls), malformed answers, and the budget ledger.

**Live self-test, workers running locally with the real model:** verifier 9/9, researcher 8/8 (including "same `request_id` while the first is running → 503 with Retry-After").

**Final runs (saved as backend runs #33 and #34):**

| | Status | Researcher | Verifier | Claims | Tokens |
|---|---|---|---|---|---|
| Run 1 | PARTIAL (researcher hit its search budget; the report names it) | 96.7 s | 8.5 s | 2 supported, 3 unsupported, 0 unreachable | 124,769 |
| Run 2 | PARTIAL (same) | 81.7 s | 6.0 s | 0 supported, 2 unsupported, 0 unreachable | 136,931 |

Earlier development runs also showed: a `COMPLETE` run, a run where the researcher returned nothing (the report said "no new results" and showed last run's top K as stale), and "still in top K" and "dropped" sections filled from the previous run's saved state.

### Screenshots of the tracker screen (Vercel preview)

| Run | Status | Screenshot |
|---|---|---|
| #33 (hand-checked) | PARTIAL, "search budget exhausted" | ![run 33](docs/screenshots/run-33.png) |
| #34 (hand-checked) | PARTIAL, "step budget exhausted (max_steps=17)" | ![run 34](docs/screenshots/run-34.png) |
| #35 (Render verifier) | PARTIAL, "step budget exhausted (max_steps=17)" | ![run 35](docs/screenshots/run-35.png) |
| Latest report, 12:54 (Render verifier) | COMPLETE, 3 supported / 1 unsupported | ![complete run](docs/screenshots/latest-report-complete.png) |

Each shows the claim label, the evidence quote (supported claims) and the failed worker named in the partial banner. In #33 and in the COMPLETE run, one development's title (PuppyGraph, Supermemory) does not match the claim sentence under it (Mem0). The verifier checks a claim against its page, not against the title; see ORCHESTRATION §4.

## 5. Known limits (stated, not hidden)

- **Most final runs are PARTIAL.** The researcher stops on its own search/step budget and the report names it (ORCHESTRATION, "Why most final runs are PARTIAL"). One Render run was COMPLETE. This is the sheet's partial-result behaviour, left as is.
- **Spend:** $0.0775 in total on the $1-capped OpenRouter key across all development and final runs (OpenRouter usage page, 2026-11-28).
- **The verifier is deployed on Render** (https://ezwallet-vxyg.onrender.com; selftest 9/9 against it). After 21 idle minutes it still answered `/healthz` in 198 ms, so no cold start was observed (ORCHESTRATION §2); run #35 used the local researcher and this Render verifier.
- **The hand check is not done.** `docs/HAND_CHECK.md` is a prepared sheet; the result is blank. Only 2 `supported` claims exist across the two final runs, so the "10 random supported" part needs more runs.
- **The verifier's model is small and varies between runs.** Three causes of wrong `unsupported` labels were found by replaying claims and fixed (ORCHESTRATION §5); the hand check found none wrong in 7. A `supported` label is backed by a code-checked excerpt; an `unsupported` label is the less reliable one.
- **Code can prove an excerpt is on the page, not that it supports the claim** (ORCHESTRATION §4).
- **A worker can overrun its `time_budget_ms` by up to one model call**; the orchestrator's 30 s margin absorbs it.
- **Shared code.** Both workers import `team/shared/` (more than the contract file alone), and the orchestrator reuses `tracker.store` and `tracker.dedupe`. They never import each other's service code to call it.
- **The researcher keeps no memory** (the orchestrator owns state), so it may re-fetch pages it saw before.
- **The tracker screen** is deployed as a Vercel preview and shows the claim labels, evidence quotes and failed-worker text for runs #33 and #34.
- **The deployed backend** (Render + Neon) is used for run history; it must be awake when this is graded.

## 6. Before handing in

1. ~~Deploy the verifier on Render~~ Done; selftest 9/9; cold start not observed (it stayed awake), stated in ORCHESTRATION §2.
2. ~~Do the hand check~~ Done: 7 checked, 0 wrong.
3. ~~Read the dollar spend off the OpenRouter usage page~~ Done: $0.0775 in total, 8% of the $1 cap (ORCHESTRATION §5).
4. ~~Deploy the frontend~~ Done (preview URL above); add the screenshots of runs #33 and #34.
5. `git grep` for key-looking strings; confirm `tracker/.env.local` is not tracked.
