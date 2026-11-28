# Agentic Orchestration: requirements check

Every line of the assignment sheet, checked against what exists in this repo. **Status key:** ✅ done and tested · 🟡 done in code but not yet shown on the live system · 🔴 not done · ⚠️ done, but with a risk or a deviation you should know about.

Run the whole local suite with `team/.venv/bin/python -m pytest -q team/tests tracker/tests` (124 passed, 1 skipped at the time of writing). "Live" means: deployed verifier, real keys, real backend. The workers have run live **on this laptop** (real model, real search, real backend); the verifier is not yet deployed on Render.

## Before you start

| # | Sheet says | Status | Evidence / what is left |
|---|---|---|---|
| B1 | Check the A2 tracker still runs from a clean clone | ✅ | Fresh clone of GitHub `main` in `assignment/`: `pip install -r tracker/requirements.txt` works and **64 passed, 1 skipped** on Python 3.11. It fails on the macOS system Python 3.9 (the code uses `X \| None` types), so the README should say 3.11+. A real run (search + model + backend) has since been done from this clone: six team runs, the last two are the submitted ones. |
| B2 | Stub researcher only if A2 never worked | ✅ not needed | The real tracker is wrapped. A stub is the fallback if the first live run fails. |
| B3 | Deploy the verifier on Render's free tier; handle the cold start | 🟡 | Service entry written in `render.yaml` (`relay-verifier`). **Not deployed yet.** Cold start handling is coded and tested: `WorkerClient.wake` polls `/healthz`, the verifier is woken in a background thread while the researcher works, and the orchestrator's timeout is `time_budget_ms + 30 s`. The measured cost goes in ORCHESTRATION §2. |
| B4 | A1 database must be awake for grading | 🔴 to confirm | The backend is on Render with Neon (not Supabase). Neon suspends idle compute but wakes on the first query. Before submission: open the live site, log in as the grader account and check the tracker page loads. |
| B5 | Hard spend cap on every paid key before the first request | ✅ | The OpenRouter key has a **$1 monthly limit** (screenshot of the usage page: $0.08 of $1 used, $0.92 remaining). The researcher and verifier share this one key. Tavily and Gemini/Groq are free tiers; check each dashboard shows no card or a cap. Do this before run 1. |

## Requirements

### 1. You write the orchestration yourself ✅
No agent or multi-agent framework. The loop and routing are in [team/orchestrator/run.py](../team/orchestrator/run.py) (plain Python). Dependencies are FastAPI/uvicorn (web server), httpx (HTTP), PyYAML, python-dotenv. The model is called with raw REST in [team/verifier/verify.py](../team/verifier/verify.py) and `tracker/llm.py`, no SDK agent features.

### 2. Three services, one network ⚠️
- ✅ Separate processes and ports (`uvicorn team.researcher.app:app --port 8101`, `team.verifier.app:app --port 8102`, orchestrator is a CLI). The workers exchange data only over HTTP (`WorkerClient`). Neither worker touches the database (the researcher gets an in-memory `MemoryStore`).
- ⚠️ **"No importing another service's code to call it directly. Sharing a schema file is fine."** Two things go beyond a schema file, and a strict grader could object:
  1. Both workers import `team/shared/worker.py`, `trace.py`, `http.py` and `env.py` (request lifecycle, logging, glue), not only `contract.py`. These are shared libraries, not one service calling another, but the sheet only names a schema file.
  2. The orchestrator imports `tracker.store` (backend client), `tracker.dedupe` and `tracker.config`. It never imports the researcher's *service* code to call it, but the researcher is "the tracker".
  **Decision for you:** keep as is and justify it in ORCHESTRATION.md, or copy the shared pieces into each service (about 150 duplicated lines). I recommend keeping it, with one sentence of explanation, unless Lakshmi says otherwise.

### 3. The contract
| Item | Status | Evidence |
|---|---|---|
| Envelope `request_id, run_id, time_budget_ms, budget{max_steps,max_fetches,max_tokens}, payload` | ✅ | `validate_envelope`; unknown or missing keys are a 400 |
| `GET /healthz`, no auth, `{"status":"ok"}` | ✅ | `team/shared/http.py`; `test_health_needs_no_token` |
| `POST /research` `{topic,k}` → developments with `claims[{claim_id,text,source_url}]` | ✅ | `to_developments`; `test_returns_developments_made_of_claims_that_each_cite_one_url` |
| `POST /verify` `{claims}` → `verdicts[{claim_id,verdict,evidence}]` | ✅ | `verify()` |
| Partial/failed carry `error{code,message,retryable}` | ✅ | `make_response`, `error_obj`; tested |
| `evidence` is a string on supported, `null` otherwise | ✅ | `validate_verify_result` enforces both directions |
| 200 / 400 / 401 / 409 / 500 / 503 (with Retry-After) as specified | ✅ | `team/shared/worker.py`, tests in `test_verifier.py` |
| Token checked before the body is validated | ✅ | `Worker.handle` order; `test_no_token_and_wrong_token_are_401_even_with_a_bad_body` |

### 4. Service authentication ✅
Separate `RESEARCHER_TOKEN` and `VERIFIER_TOKEN`; Bearer check with constant-time compare; a worker with no token configured refuses everyone (401). The orchestrator reads both from the environment. Not yet shown live (selftest below).

### 5. Validate both directions ✅
Workers: 400 on any bad request. Orchestrator: `validate_response_envelope` plus per-endpoint result validators, including "every `claim_id` in the verdicts is one it sent". A malformed answer is that worker failing; its text never reaches the report. Tests: `test_a_verdict_for_a_claim_that_was_not_sent_...` and `test_malformed_json_and_wrong_ids_are_a_worker_failure_not_a_crash`.

### 6. Deadlines and partial results ⚠️
| Item | Status | Evidence / note |
|---|---|---|
| A worker out of time or budget stops and returns partial with what it has | ⚠️ | Verifier checks the clock before each claim; researcher gets 85% of the time budget. **An in-flight model call can run past the deadline** (verifier caps a call at `min(60 s, time left)`; the researcher's model client allows 90 s). The 30 s margin on the orchestrator's timeout absorbs most of this, but a worker can overrun `time_budget_ms` by up to one model call. Worth a sentence in ORCHESTRATION §2. |
| Orchestrator's timeout is longer than the budget it gave | ✅ | `timeout = time_budget_ms + margin_ms`; `test_orchestrator_timeout_is_longer_...` |
| Worker fails or never answers → still a report, marked partial, worker named | ✅ | `test_verifier_down_...`, `test_researcher_down_...` |
| Verifier down → claims `unverified` | ✅ | same test |
| Researcher down → "no new results" + last run's top K marked stale | ✅ | `test_researcher_down_shows_last_top_k_as_stale...` (with a fake store; confirm against the real backend in run 2) |

### 7. Retries and duplicates ✅
| Item | Evidence |
|---|---|
| Retry connection refused / timeouts / 503 with exponential backoff and a cap | `WorkerClient.call`; `test_backoff_is_exponential_and_capped_by_max_attempts` (also retries 502/504, which Render's gateway returns while waking) |
| Honour `Retry-After` | `test_a_retry_resends_the_same_bytes_and_request_id_and_honours_retry_after` |
| Retry resends the exact same body and `request_id` | same test (identical bytes); body serialised once |
| "Same body" = same parsed JSON | `body_hash` with sorted keys; `test_same_request_twice...` sends reordered keys |
| Idempotent: stored response, no new model calls or fetches | `test_same_request_twice_returns_stored_response_without_new_work` |
| First copy still running → 503 + Retry-After, work not started twice | `test_same_request_id_while_running_is_503_with_retry_after` |
| In-memory store acceptable; discuss restart | ORCHESTRATION §3 |
| 400/401/409/500 never retried | `test_terminal_errors_are_never_retried` |
| The "timed out but the first request went through" scenario | `test_timeout_after_the_work_went_through_is_safe_for_a_finished_copy` |

### 8. One budget per run ⚠️
| Item | Status | Evidence / note |
|---|---|---|
| `config.yaml` sets the total; orchestrator splits and passes shares | ✅ | `team:` block; `TeamCfg.split()` adds up to the total exactly (tested) |
| Workers enforce their share | ⚠️ | Verifier: steps, fetches (redirect hops included) and tokens, tested. Researcher: the tracker's loop enforces steps/fetches/tokens; I now give it `max_steps - 1` because its reserved final report call is extra, so the whole run stays within the share (tested). Token limits are checked between calls, so a single large reply can still cross the line. |
| Orchestrator sums usage, each `request_id` once | ✅ | `Ledger`; `test_ledger_counts_each_request_id_once_...` |
| Worker never answers → charge its full share | ✅ | same test |
| Refuses to go past the total | ✅ | verifier is skipped when nothing is left (`test_split_adds_up_to_the_total_and_the_verifier_is_skipped_...`). Note: the check happens before the verifier call, not mid-call. |

### 9. Verdicts are checked by code ✅
Evidence ≤ 300 characters and must appear in the fetched text after the four normalisation steps in the required order (`normalize` in `verify.py`); failing that, `supported` becomes `unsupported`. Extras (a final `.strip()`, matching against visible text rather than raw bytes) are stated in ORCHESTRATION.md as the sheet requires. Tests: `test_supported_needs_evidence_that_is_really_in_the_page`, `test_normalisation_matches_the_assignment`.

### 10. Fetch guardrails ✅
http(s) only; no credentials in URL; ports 80/443; timeout and size limit; loopback, private, link-local, CGNAT, multicast, reserved, unspecified blocked, IPv6 included (`::1`, `fc00::/7`, `fe80::/10`, IPv4-mapped, 6to4, Teredo); metadata address blocked. **Additions:** the hostname is resolved and the **IP is checked** (not the URL text), the request is pinned to the checked IP, **every redirect hop is re-checked** with a hop cap. Tests: `test_guard_checks_the_resolved_ip_not_the_name`, `test_a_public_url_that_redirects_to_metadata_is_stopped_on_the_hop`, `test_redirect_cap_and_pinning`. A refused URL costs no fetch and gives `unreachable`.

### 11. Untrusted text crosses agents ✅ (with a stated limit)
Claim and page text are fenced as data in the verifier's prompt; the model can only pick `supported`/`unsupported`; code decides `unreachable` and checks the excerpt. The orchestrator acts only on validated integers and enums. **Limit, stated honestly in ORCHESTRATION §4:** code can prove an excerpt is on the page, not that it supports the claim.

### 12. Display in the A1 app 🟡
Tracker screen shows each claim's label (supported / unsupported / unreachable / unverified), the evidence excerpt for supported claims, and run history shows complete/partial and which worker failed. Everything renders as React text (no HTML). `tsc --noEmit` passes. **Not yet looked at in a browser, and not yet deployed to Vercel.** To do: run a real run, open the page locally, take screenshots, deploy.

### 13. Trace log ⚠️ → mostly ✅
Fields `ts, service, run_id, request_id, step, direction, endpoint_or_tool, status, latency_ms, attempt, tokens` on every line (`test_one_request_can_be_followed_across_all_three_logs` checks the exact key set). Orchestrator logs each attempt with caller-side latency, plus the verifier wake-up polls and (new) its backend calls. Researcher logs every model, search and fetch call. Verifier logs its fetches and model calls. No token or key is ever in a log line (tested). Left: files `traces/*.jsonl` come from the real run, and the verifier's Render log has to be downloaded for the submission since Render's disk is ephemeral.

### 14. Secrets ✅
Tokens, model keys and search keys are in environment variables; `.env.example` at the root lists every one (service tokens, URLs, verifier model key/URL/model, all provider keys, Tavily, backend login). The verifier's keys go in Render's environment settings. `tracker/.env.local` is git-ignored. Check before submitting: `git grep` for key-looking strings and confirm `git status` shows no `.env.local`.

## "Test it yourself" table
| Request | Expected | Unit test (done) | Live (`python -m team.selftest <worker>`) |
|---|---|---|---|
| No token / wrong token | 401 | ✅ both workers | ✅ local, both workers |
| Body fails schema | 400 | ✅ both workers | ✅ local, both workers |
| Same `request_id` + body twice | same response, no new calls | ✅ both workers | ✅ local, both workers |
| Same `request_id`, different body | 409 | ✅ both workers | ✅ local, both workers |
| Same `request_id` while running | 503 + Retry-After | ✅ verifier only | ✅ local, both workers |
| Claim URL `http://169.254.169.254/` or `http://localhost/` | unreachable, no fetch | ✅ verifier (n/a to researcher) | ✅ local (verifier) |
| Tiny `time_budget_ms` | partial with what it had | ✅ both workers | ✅ local, both workers |

## ORCHESTRATION.md
| Question | Status |
|---|---|
| 1. The contract: why these fields, what the verifier does not receive | ✅ drafted |
| 2. The network: every cross-service call in run 1 with latency, where time went, cold start, timeouts | 🟡 call table, latencies and timeout reasoning are in, from real traces. The verifier's cold start on Render is still TODO (not deployed). |
| 3. Duplicates: both cases with quoted code, and a Render restart | ✅ drafted |
| 4. Injection across agents: attack, defence, how it still gets through | ✅ drafted |
| 5. Was the second agent worth it: cost and latency vs A2, unsupported and unreachable counts, hand check of every unsupported + 10 supported | 🟡 cost, latency and counts are in. The hand check is done (7 verdicts checked, 0 wrong; sample smaller than asked), and the dollar figure is in: $0.0775 in total on the capped key. |

## What is left, in order
1. Set the $1 cap on the OpenRouter verifier key; put the key in `VERIFIER_API_KEY`.
2. Deploy the verifier on Render; set `VERIFIER_URL`.
3. Run `team.selftest` against both workers; keep the output.
4. Run 1 (and a second run so "still / dropped" is exercised); keep the traces and reports.
5. Open the tracker page, screenshot, deploy the frontend.
6. Fill ORCHESTRATION §2 and §5 from the traces; do the hand check.
7. Decide the two ⚠️ items (shared code, deadline overrun note), then freeze and submit.
