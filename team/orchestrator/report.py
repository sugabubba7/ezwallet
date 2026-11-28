"""The final report, written by plain code from what both workers returned. Everything that came from the web or from a
worker is shown as text; this is Markdown that the web app renders as text, never as HTML."""
from datetime import datetime, timezone
from urllib.parse import urlsplit

LABELS = ("supported", "unsupported", "unreachable", "unverified")


def _one_line(s: str, n: int = 400) -> str:
    return " ".join(str(s).split())[:n]


def render(*, topic: str, k: int, run_id, status: str, failed: list[dict], developments: list[dict], stale: list[dict], dropped: list[dict],
           workers: dict, budget: dict, counts: dict) -> str:
    """developments: [{rank, section, title, summary, claims: [{text, source_url, label, evidence}]}]; stale: last run's top K."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = ["# Relay team report", "", f"- **Topic:** {_one_line(topic)}", f"- **Run:** {run_id if run_id else '(not saved)'} · {now}",
           f"- **Status:** {status.upper()}"]
    for f in failed:
        out.append(f"- **{f['worker'].capitalize()} failed:** {_one_line(f['reason'], 300)}")
    out.append(f"- **Claims:** " + " · ".join(f"{counts.get(l, 0)} {l}" for l in LABELS))
    out.append(f"- **Budget used:** {budget['charged']['max_steps']}/{budget['total']['max_steps']} steps · "
               f"{budget['charged']['max_fetches']}/{budget['total']['max_fetches']} fetches · "
               f"{budget['charged']['max_tokens']}/{budget['total']['max_tokens']} tokens")
    if status != "complete":
        out += ["", "> **PARTIAL REPORT.** At least one worker did not finish. Read the failure above before trusting the gaps below."]

    if stale:
        out += ["", "## No new results this run", "", "_The researcher did not deliver, so nothing new is reported. Below is the top "
                f"{k} from the last successful run, **STALE**._", ""]
        for d in stale:
            out += [f"{d['rank']}. **{_one_line(d['title'], 200)}** (stale)  ", f"   {_one_line(d['summary'])}"]
    else:
        for title, sect, empty in (("New since last run", "new", "Nothing new made the top K."),
                                   ("Still in top K", "still", "Nothing carried over from the last run.")):
            out += ["", f"## {title}", ""]
            items = [d for d in developments if d["section"] == sect]
            if not items:
                out.append(f"_{empty}_")
            for d in items:
                out += [f"{d['rank']}. **{_one_line(d['title'], 200)}**  ", f"   {_one_line(d['summary'])}"]
                for c in d["claims"]:
                    host = urlsplit(c["source_url"]).hostname or c["source_url"][:60]
                    out.append(f"   - `{c['label']}` {_one_line(c['text'], 300)} ({host})")
                    if c["label"] == "supported" and c.get("evidence"):
                        out.append(f'     > "{_one_line(c["evidence"], 300)}"')
                out.append("")
        out += ["", "## Dropped", ""]
        out += [f"- **{_one_line(d['title'], 200)}** fell out of the top {k}." for d in dropped] or ["_Nothing dropped._"]

    out += ["", "## Workers", ""]
    for name, w in workers.items():
        if not w:
            out.append(f"- **{name}:** not called")
            continue
        out.append(f"- **{name}:** {w['status']} · {w['attempts']} attempt(s) · {w['latency_ms']} ms · "
                   f"{w['usage']['steps']} steps, {w['usage']['fetches']} fetches, {w['usage']['tokens']} tokens · request `{w['request_id']}`"
                   + (f" · cold start {w['cold_start_ms']} ms" if w.get("cold_start_ms") else ""))
    return "\n".join(out).rstrip() + "\n"
