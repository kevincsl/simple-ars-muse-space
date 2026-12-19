# Contributing to simple-ars

Thanks for helping. Fixes, new features, translations, and versions of simple-ars that run somewhere other than a laptop are all welcome. This page says how to send them so they end up in this project, not in a copy of it.

## The short version

1. For anything bigger than a small fix, [open an issue](https://github.com/samsonchen/simple-ars/issues) first and say what you want to do. A few lines are enough. This saves you work on something that can't be merged.
2. **Fork** this repo with GitHub's Fork button. Please don't clone it and push it as a new repo: a fork keeps the link back here, so your pull request can be merged.
3. Make a branch in your fork, do the work, and run the tests.
4. Open a pull request against `main` here. Samson reviews it, may ask for changes, and merges it.

## Before you start

simple-ars has some decisions that look strange until you know why. They are in [docs/decisions.md](docs/decisions.md). Please don't change them in a pull request; open an issue to discuss first. The ones people run into most:

- Phones **poll**, and polling stays the source of truth: no Server-Sent Events, and no WebSocket carrying state. The one WebSocket (`/api/signal`) only tells phones that voting started or stopped; everything works without it.
- No Supabase, AWS or other cloud backend for the main app (a variant may use one, see below).
- No results on phones, except a guest's own quiz result after Stop.
- No keyboard shortcuts, no `confirm()` dialogs, no add-question screen.
- The front end has **no build step and no CDNs**: plain HTML, CSS and ES modules.
- The phone page stays small (under 50 KB) and must not disturb other tabs.
- UI text and AI-written text are in English or Traditional Chinese (Taiwan). Never Simplified Chinese.

How it works, in this order: [docs/product-plan.md](docs/product-plan.md), [docs/design-plan.md](docs/design-plan.md), [docs/decisions.md](docs/decisions.md).

## Set up and test

You need Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest                                          # a few seconds, no network
uv run simple-ars questions/sample.yaml --no-tunnel    # try it from a phone on the same Wi-Fi
```

If you changed the phone page (`src/simple_ars/static/audience.js`), also run the recovery check. That and the rest are in [docs/testing-and-releasing.md](docs/testing-and-releasing.md).

## Commits and pull requests

- **Commit subjects go into the changelog**, so write them for people who run simple-ars: "Phones show the countdown in red for the last 5 seconds", not "fix timer css".
- One pull request per change. A fix and a new feature are two pull requests.
- Keep your fork's `main` up to date with this repo before you start a new branch (GitHub's **Sync fork** button, or `git pull upstream main`).
- Say in the pull request what you changed, why, and how you tested it. The template asks for this.
- Shared docs and the English samples are in English. Chinese goes in the zh-TW files (`questions/*.zh-TW.yaml`, `site/zh-tw/`).
- **Never commit keys, passwords, tokens, spreadsheet IDs or other secrets.** Read them from the environment or a settings store, and put a placeholder in the docs.

## Variants: simple-ars on another platform

A version that runs somewhere else can go either way:

- **Part of simple-ars**: its own folder under [variants/](variants/README.md), sent as a pull request. Samson merges it, and it is listed with simple-ars. The rules are in [variants/README.md](variants/README.md).
- **Your own project**, when you want to run it your way. Keep the MIT copyright notice, and open an issue here so it can be linked from the README and the website.

## License

simple-ars is under the [MIT License](LICENSE). By sending a pull request you agree that your work is shared under the same license.

## For the maintainer: merging a pull request

1. Read the change. To try it locally: `gh pr checkout <number>`, then `uv run pytest`.
2. Merge it on GitHub (**Create a merge commit** keeps the contributor's commit subjects for the changelog).
3. Back here: `git checkout main && git pull --rebase`. The release script stops if you forget.
