# Relay: presentation content (12 min: 5 slides about 5 min, demo and results 6-7 min)

## Slide 1. Problem statement (purely technical)
**Headline:** AI context is siloed by design.
- Picture: three isolated boxes (ChatGPT, Gemini, Claude), each with its own private memory. Crossed-out arrows between them: "no API to read chats".
- Setup: a user has chats C1..Cn spread over n tools. Moving to tool j means re-entering C_i by hand, a cost that grows with |C_i|.
- Constraints (three chips):
  1. No official API to read a user's chats; only the page itself.
  2. Token budget k for whatever is carried over.
  3. Privacy: raw conversations must not be stored by a third party.
- Real example: Claude Desktop and the Claude web app are siloed from each other even on the same account.
- Question: how do we move useful context between tools with no vendor API, no server-side retention and no model call?

## Slide 2. Core solution idea (what is novel)
**Headline:** Pass the baton, not the transcript.
- Picture: Chat A -> on-device summarizer S(C) -> chat box in B, with a lock and "never leaves the browser".
- Novel parts:
  1. No AI reads the page. Plain keyword extraction (regex-style rules) picks the key words and key points from the chat box on the device, and only the next AI makes sense of them. Zero-model summary: score(w) = 2 * count_user(w) + count_assistant(w); output is goal, questions, key points, key terms.
  2. Baton drop (you paste) vs baton pass (auto-insert into a new empty chat, never sends).
  3. Relevance by word overlap (stemmed, at least 2 shared terms), so context is only offered when it relates to what you type.
  4. One shortcut (Option+Shift+R) brings up the rabbit and carries the context over.
  5. Local MCP server so Claude Desktop or Cursor can read the same summary. This also bridges Claude web and Claude Desktop, which do not share chats.
  6. Privacy by default: close the window and the recorded content is deleted. Keeping anything is a choice you make.

## Slide 3. System design (what is implemented)
**Headline:** Three parts, one rule: zero retention.
Draw this (see the diagram below): extension, backend, local MCP server.
- Blue path (conversations): page DOM -> content script -> service worker -> chrome.storage.session (memory only, ~8 MB cap, wiped when the last window closes).
- Gray path (metadata only): app and extension -> FastAPI -> Postgres. Title, tags, timestamps and message count; never prompts or replies.
- Local path (opt-in): service worker -> 127.0.0.1:8765 -> MCP server -> Claude Desktop / Cursor.
- Planned (dashed in the drawing): opt-in saving through MCP, with earlier chats cached in a compressed folder you can export. Not built yet.
- Security chips: argon2id passwords, JWT with revocation, Fernet-encrypted vault behind a PIN, other users' resources return 404.

## Slide 4. Comparison to related efforts
**Headline:** Where Relay sits.
Table with Relay highlighted. Columns: Relay | built-in memory (ChatGPT, Claude, Gemini) | Supermemory.
Rows: works across vendors | summary built on device | no server-side retention of chats | user chooses what is pasted | encrypted vault | team features.
Supermemory (checked 2026-11-17 against its README and privacy policy): a memory layer for AI with an API, an MCP server (memory, recall, context tools), plugins for Claude Code and Cursor, and a self-hosted local option. Its cloud service uses AI to extract facts and build a profile, and its policy says content may go to third-party AI providers (OpenAI, Google Gemini). Encryption at rest and training use are not stated. The README does not mention a browser extension, and I could not confirm pricing. Be honest: Supermemory already has an MCP server and a local option, so Relay's edge is on-device keyword summaries with no AI reading the chat, deleting on window close, and the handoff between chat sites. Relay's MCP side is early. Aicoo comparison stays in `docs/EZ_WALLET_VS_AICOO.md`.

## Slide 5. Summary of empirical results
**Headline:** What the measurements show.
Known today:
- Tracker agent tests from a clean clone: 64 passed, 1 skipped.
- Extension storage tests: 5 passed.
- Backend: run `cd backend && pytest -q` and put the count here.
To measure before presenting (do not present a number you have not measured):
1. Time to get context into a new chat: manual retyping vs baton drop vs baton pass (stopwatch, 5+ trials each).
2. Summary length / chat length over 5-10 real chats.
3. Relevance precision: 20 typed prompts (10 related, 10 unrelated); count correct match decisions.
Next (one line): grow the MCP side so Relay reaches into your whole computer (Claude Desktop, Cursor, files), with opt-in saving and export.
Limits (one line): site selectors can break; word overlap misses topics worded very differently.

## Demo (6-7 min)
1. (1 min) Chat on ChatGPT about a real task. Show the toolbar badge counting messages.
2. (1 min) Open Gemini. Press Option+Shift+R: the rabbit appears, the summary types into the box. Say what it left out (the AI brand names).
3. (1 min) Switch to baton pass in the popup; open a new empty chat; it appears on its own, and is never sent.
4. (1 min) Open the page where it is relevant vs unrelated: the edge glow and the blue "Relay" tab group.
5. (1.5 min) MCP: tick "Share with local MCP", ask Claude Code "what was my latest handoff?".
6. (1 min) Website: vault card behind the PIN, chat list showing metadata only, proof that no raw chat is stored.
7. (0.5 min) Results and limits.

## System design diagram
```
 AI site page (ChatGPT / Gemini / Claude ...)
   | DOM read (per-site selectors, MutationObserver)
   v
 content script ---- summary built here (keyword scoring, no model) ----> chat box (typed in, never sent)
   | messages                                                              ^
   v                                                                       | Option+Shift+R / baton pass
 service worker --> chrome.storage.session (memory only, ~8 MB, wiped when last window closes)
   |
   | opt-in, 127.0.0.1 only, extension origin only
   v
 local MCP server (stdio) --> Claude Desktop / Claude Code / Cursor
   | list_chat_summaries (Bearer token)
   v
 FastAPI backend (Render) --> Postgres (Neon)      metadata only: title, tags, timestamps, message_count
   ^                          Fernet vault cards behind a PIN (user-saved, encrypted)
   |  /api/* rewrite
 Next.js site (Vercel)        Gemini proxy: forwards prompts, stores no conversation
   ^
 tracker agent (Python, runs locally, saves via the backend)
```

## Pitch deck, last slide: future goals (planned, not built)
New goal: **Fix Journal** for people who code with AI. A local-first record of bugs and exactly how they were fixed.
- Press the shortcut: Relay reads the chat. If it looks like a bug fix, Relay ASKS "Save this fix?". Nothing is saved without a yes (no auto-save).
  - Subtext: **Secrets are blanked out before anything is written.** API keys, tokens and passwords found in the error text are replaced with [hidden].
- Stored in an encrypted file on your own computer. Relay hosts nothing.
- Same journal on all your computers: keep the folder in your own iCloud, Dropbox or private Git repo. Relay never sees it.
- Your coding AI (Claude Code, Cursor) can look up past fixes through MCP.
- Export the whole journal as a zip.
