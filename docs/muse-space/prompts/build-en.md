# Build Simple-ARS on Muse Space (English version)

Paste everything below into your Muse conversation:

---

```text
Please build "Simple-ARS on Muse Space" for me: the complete simple-ars live-voting system inside a Muse space, so I can create question sets, generate sets with AI, start a class with one button for students to vote on their phones, and automatically receive the final report when the session ends.

The build documents are in the simple-ars repo:
https://github.com/samsonchen/simple-ars/tree/main/docs/muse-space

First read README.md, architecture.md, specification.md, and build-procedure.md in that directory in full, plus the reference code under reference/. Then build stage by stage following build-procedure.md, completing each stage's verification checklist before moving on. The reference/ code is a proven baseline — copy it and adapt as needed. If the Muse platform now offers better native mechanisms (file download, tunnelling, hooks, etc.), follow the future-proofing guidance in build-procedure.md: prefer the native feature, keep the interface contracts in specification.md, and tell me what you changed.

Language requirements:
- The space UI must be entirely in English, including buttons, panels, hints, and error messages.
- Communicate with me in English.
- Question sets default to language `en`, named audience; the sample set should be in English. (The final scoreboard title the relay appends should read "Leaderboard".)

Other requirements:
- Running the simple-ars engine and its tunnel from the cloned repo (including the end-to-end test class) is part of the build I am requesting. I will stay present during the build in case approval cards appear; if one times out, tell me which test leg is unverified instead of claiming it passed.
- AI word-cloud grouping, name checks, and report summaries must use Muse's own AI (the bridge approach in the documents). Do not ask me for any external API key.
- Never ask me to paste passwords, tokens, or keys in chat; use secure entry if one is ever needed.
- Only ask me when a real choice is needed; otherwise use the defaults in the documents and tell me what you chose.
- Use simple-ars 1.6.0 (simple-ars is not on PyPI; always install from the git clone, never `pip install simple-ars`). Question sets import/export in the native simple-ars format only (no JSON import/export): plain YAML when a set has no pictures/logo, otherwise a zip bundle in exactly the upstream layout (root `<stem>.yaml` + `figures/<stem>/...` + `logos/...`, no Muse manifest). Import accepts `.yaml` or `.zip`; plain YAML referencing missing pictures must error clearly, naming them. The space main page shows the core simple-ars version live from the relay (GET /version, not hard-coded). The space needs a name-check checkbox (nameCheck, default OFF for school teachers even though simple-ars defaults on; import preserves absent name_check as true, export writes it explicitly for named sets), a math toggle (`math: true` LaTeX sets), question/option picture uploads with thumbnails, and a theme logo. The final report is always delivered to my main chat; the space button should say "Send to the main chat" (send-to-main-chat for a set attaches YAML or ZIP, whichever applies).
- Before publishing presenter/student links, the tunnel launcher must run the link gate (連結把關) through the public tunnel URL using the engine's fixed self-test contract (simple-ars docs/for-ai-agents.md): GET /api/healthz → 200 {"ok": true, "version": ...} AND POST /api/echo with a fresh random nonce → same nonce back; never scrape the audience page. Retries/rebuilds up to 3 attempts within ~90 s; diagnosis modes ok / no_post (GET ok, POST echo fails) / none; older engines (≤1.5.0) fall back to plain GET /healthz "ok" (POST unverified). Links only after a pass, otherwise an error with the link gate diagnosis and no links in the space. Pinggy Pro HTTPS gets the same verification (untested live without a token — report it as unverified).
- The running panel should display elapsed session time, not an expiry countdown, because Pinggy Pro has no fixed session expiry.
- When a session starts, the space must not show the student QR code or join code, but should still show clickable presenter and student URLs for sharing; it must direct me to open the original presenter page, whose first page shows joining information and joined audience members in real time in named sessions (anonymous sessions show just the QR and code).
- AI question creation and modification of existing sets must both support prompt + image/PDF upload and return a proposal I preview and accept/reject in the space; nothing is created or changed before I accept; my create/modify selection and target set must stick until final acceptance, and I can keep sending revision prompts (with attachments) round after round. AI proposals must handle math (LaTeX rules, `--check` catches broken LaTeX) and pictures (attachments are source material first, embedded only when asked or clearly the question figure; proposal carries the assets mapping; preview shows thumbnails + math badge; revisions preserve untouched pictures).
- Finally, run the full end-to-end test for real (start class with tunnel link gate passing, a simulated link gate failure showing error + diagnosis with no links, open the presenter page, scan its QR and vote from a phone, AI grouping, stop, report + zip arriving in my main chat, resend button, an empty no-vote session, math set round-trip + formula rendering, picture zip import/export layout + picture tunnel session, AI create proposal including a PDF upload with reject + accept, AI math proposal, AI modify proposal on a temporary set, AI picture modify proposal) and report each result honestly — not just "it should work".
```