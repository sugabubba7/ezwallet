"""Build docs/HAND_CHECK.md: every `unsupported` claim plus 10 randomly chosen `supported` ones from the saved runs, each with its
source URL, so they can be checked by hand against the page (assignment, ORCHESTRATION question 5).

    python -m team.handcheck 27 29 30        # run ids as printed by the orchestrator
"""
import os
import random
import sys

import httpx
from dotenv import load_dotenv

load_dotenv("tracker/.env.local")


def main(run_ids: list[int]) -> None:
    base = os.environ["TRACKER_API_URL"].rstrip("/")
    c = httpx.Client(timeout=120)
    tok = c.post(f"{base}/api/v1/auth/login", json={"identifier": os.environ["TRACKER_LOGIN"], "password": os.environ["TRACKER_PASSWORD"]}).json()["access_token"]
    claims = []
    for rid in run_ids:
        d = c.get(f"{base}/api/v1/tracker/runs/{rid}", headers={"Authorization": f"Bearer {tok}"}).json()
        for rank, lst in (d["stats"].get("team", {}).get("claims", {})).items():
            claims += [{**x, "run": rid, "rank": rank} for x in lst]
    uns = [x for x in claims if x["label"] == "unsupported"]
    sup = [x for x in claims if x["label"] == "supported"]
    random.Random(2026).shuffle(sup)
    pick = sup[:10]
    out = ["# Hand check of the verifier's verdicts", "",
           f"Runs: {', '.join(map(str, run_ids))}. Total claims: {len(claims)} ({len(sup)} supported, {len(uns)} unsupported, "
           f"{sum(x['label'] == 'unreachable' for x in claims)} unreachable, {sum(x['label'] == 'unverified' for x in claims)} unverified).",
           "Open each URL, search the page for the claim, and write what the PAGE says. The verdict is **wrong** if the page does not match it.", "",
           f"## A. Every `unsupported` claim ({len(uns)}): is the claim really absent from the page?", "",
           "| # | Run | Claim | URL | Page states it? (yes / no / partly) | Verdict wrong? |", "|---|---|---|---|---|---|"]
    out += [f"| {i} | {x['run']} | {x['text']} | {x['source_url']} |  |  |" for i, x in enumerate(uns, 1)]
    out += ["", f"## B. {len(pick)} randomly chosen `supported` claims (fixed seed 2026; the assignment asks for 10, so run more rounds if fewer exist): does the excerpt really support the claim?", "",
            "| # | Run | Claim | Excerpt the verifier gave | URL | Supports the claim? (yes / no) | Verdict wrong? |", "|---|---|---|---|---|---|---|"]
    out += [f"| {i} | {x['run']} | {x['text']} | \"{x['evidence']}\" | {x['source_url']} |  |  |" for i, x in enumerate(pick, 1)]
    out += ["", "## Result (fill in)", "", "- Verdicts checked: ____", "- Verdicts wrong: ____ (unsupported-but-actually-true: ____, supported-but-actually-false: ____)",
            "- Notes (for example: a claim that is the researcher's inference, not a statement on the page):"]
    open("docs/HAND_CHECK.md", "w").write("\n".join(out).replace("\n\n\n", "\n\n") + "\n")
    print(f"{len(claims)} claims; {len(uns)} unsupported listed, {len(pick)} supported sampled -> docs/HAND_CHECK.md")


if __name__ == "__main__":
    main([int(a) for a in sys.argv[1:]])
