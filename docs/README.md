# simple-ars docs

A small self-hosted audience response system: multiple-choice polls and AI-grouped word clouds, run from the presenter's laptop through a free tunnel. Built for talks and meetups of up to about 100 people.

Using simple-ars: [user-manual.md](user-manual.md) (Traditional Chinese: [user-manual.zh-TW.md](user-manual.zh-TW.md)).

Starting simple-ars from a script, launcher or AI agent, or checking a tunnel: [for-ai-agents.md](for-ai-agents.md).

Building simple-ars — read in this order:

1. [product-plan.md](product-plan.md) — what it does, user stories, rules, milestones, acceptance tests
2. [design-plan.md](design-plan.md) — architecture, state machine, API, AI pipeline, screens, Course Deck styling
3. [decisions.md](decisions.md) — every design decision from the 2026-12-02 interview and why
4. [tunnel-setup.md](tunnel-setup.md) — how phones reach the laptop; pre-talk checklist
   - [shared-domain.md](shared-domain.md) — sharing one domain with a group: setup and risks
5. [questions.sample.yaml](questions.sample.yaml) — sample question file from the "Software's 1811" talk (not final)
6. [testing-and-releasing.md](testing-and-releasing.md) — tests, the changelog, and the release script
7. [../CONTRIBUTING.md](../CONTRIBUTING.md) — how to send changes (fork + pull request); [../variants/](../variants/README.md) for other platforms

For Claude Code: implement milestones M1 → M5 in order (product-plan §7). Each milestone must work on its own. Don't reopen anything settled in decisions.md without asking Samson.
