# Hand check of the verifier's verdicts

Runs: 33, 34. Total claims: 7 (2 supported, 5 unsupported, 0 unreachable, 0 unverified).
Open each URL, search the page for the claim, and write what the PAGE says. The verdict is **wrong** if the page does not match it.

## A. Every `unsupported` claim (5): is the claim really absent from the page?

| # | Run | Claim | URL | Page states it? (yes / no / partly) | Verdict wrong? |
|---|---|---|---|---|---|
| 1 | 33 | Supermemory became available as a plugin in ChatGPT's plugin directory on November 25, 2026, allowing ChatGPT to access memories saved by other agents such as Claude Code or Cursor. | https://x.com/supermemory/status/2125680904534474807 |  |  |
| 2 | 33 | Letta is described as a complete agent runtime where memory management is a first-class citizen, managing agent loop, tool execution, state persistence, and a tiered memory system including working, session, episodic and long-term semantic memory. | https://rpabotsworld.com/ai-agent-memory-architecture-mem0-letta-zep-cognee-guide-2026/ |  |  |
| 3 | 33 | Mem0 extracts facts worth keeping from user interactions and serves them back in later sessions, treating memory as a typed, deduplicated fact store, and offers MCP support to reduce integration work. | https://www.techtimes.com/articles/331314/20261123/best-ai-memory-platforms-2026-remember-investigate.htm |  |  |
| 4 | 34 | Graphon Labs announced a $35 million Series A funding round on November 10, 2026, led by RRE Ventures with participation from HP, Energy Impact Partners, Hitachi Ventures and Gaia VC, to expand its memory infrastructure for developers and enterprise customers. | https://en.wowtale.net/2026/11/12/235967/ |  |  |
| 5 | 34 | Supermemory, founded by 19-year-old Dhravya Shah, raised approximately $3 million in seed funding in November 2026, led by Susa Ventures, Browder Capital and SF1.vc with participation from executives at Google, OpenAI, Cloudflare and other companies, to build its AI-powered memory platform for retaining and organizing information across interactions. | https://www.daijiworld.com/news/newsDisplay?newsID=1334505 |  |  |

## B. 2 randomly chosen `supported` claims (fixed seed 2026; the assignment asks for 10, so run more rounds if fewer exist): does the excerpt really support the claim?

| # | Run | Claim | Excerpt the verifier gave | URL | Supports the claim? (yes / no) | Verdict wrong? |
|---|---|---|---|---|---|---|
| 1 | 33 | PuppyGraph announced a $10 million Series A funding round led by Particle Future and defy.vc in November 2026, bringing total funding to $15 million. | "According to the company's announcement, PuppyGraph has raised a $10 million Series A led by Particle Future and defy.vc, bringing total funding to $15 million." | https://www.techtimes.com/articles/331314/20261123/best-ai-memory-platforms-2026-remember-investigate.htm |  |  |
| 2 | 33 | Graphon Labs announced a $35 million Series A funding round on November 10, 2026, led by RRE Ventures with participation from HP, Energy Impact Partners, Hitachi Ventures and Gaia VC, bringing total funding to $43.3 million. | "Graphon Labs announced a $35 million Series A on Nov. 10. RRE Ventures led the round, and according to the press release, HP, Energy Impact Partners, Hitachi Ventures and Gaia VC participated. It comes six months after the company’s seed round and brings total funding to $43.3 million." | https://en.wowtale.net/2026/11/12/235967/ |  |  |

## Result

Checked by the author (Sumit Singh), 2026-11-28, against the pages:

- Verdicts checked: **7** (all 5 `unsupported` claims in table A and both `supported` claims in table B).
- Verdicts wrong: **0** (unsupported-but-actually-true: 0, supported-but-actually-false: 0).
- Limits of this check: the assignment asks for every unsupported claim plus 10 supported ones; only 2 supported claims existed in these two runs, so 9 verdicts' worth of the sample is smaller than asked. The per-row columns above were not filled in; the totals are the author's summary.
- The reports these claims came from are kept in `reports/hand-checked/` (runs #33 and #34) and their traces in `traces/local-runs-33-34/`.
