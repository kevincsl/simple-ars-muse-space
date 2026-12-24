# simple-ars built by your AI agent

Your AI agent builds simple-ars for you on its own VM: the core, which runs the live votes, and the console, where you make question sets, start classes and get reports. You use the console's page inside your agent's app. Nothing is installed on your computer.

This works with any AI agent that has a VM and can show you a page. It is the general version of the [Muse space](../muse-space/README.md).

## Will it work with your agent?

The build prompt asks your agent these three key questions first, before it installs anything. If the answer to 1 or 2 is no, it can't host simple-ars.

```text
1. Does your VM keep running, with its files, between our messages?
   (Yes also if it is replaced now and then, as long as the files stay.)
2. Can you show me a page, or a private address, that reaches a program
   on your VM?
3. Can a schedule, a hook or a background command wake you when there is
   work?
```

If only 3 is no, you need another AI service (or no AI), and the page must be able to download files.

| Agent | Result |
|---|---|
| Muse | Works (2026-12-23) |
| Google Antigravity | Works, but needs at least the Google AI Pro plan: the free plan doesn't have enough token credit to finish the build (checked by Kevin, a math teacher, [@kevincsl](https://github.com/kevincsl), 2026-12-24) |
| Gemini app | Doesn't work: no to 1, 2 and 3, by its own check (2026-12-23) |
| DOT (OpenAI) | Doesn't work as it is: the console runs on its VM, but no to 2 and 3, by its own check (2026-12-23) |

The VM also needs Linux or macOS, Python 3.12 or newer, and internet access. The agent checks this before it builds.

## Start here

Copy a build prompt and paste it into your agent's chat:

- [English](prompts/build-en.md)
- [中文](prompts/build-zh-TW.md)

The agent then clones this repository and follows the [build procedure](build-procedure.md). It may ask you to approve some steps, such as network access.

## What you get

- **The real console**, in English or Traditional Chinese, on a computer or a phone.
- **Live votes on the audience's phones**, through a link and a QR code. No account is needed.
- **AI without a key.** Your agent groups the answers, writes the report's summary and drafts questions for you.
- **Reports and results**, downloaded from the page or sent to you in the chat.

## In this folder

| File | For |
|---|---|
| [prompts/](prompts/) | You: the prompts to paste |
| [build-procedure.md](build-procedure.md) | The agent: how to build, check and repair it |
| [ars_host.py](ars_host.py) | The agent: runs everything on the VM |
| [page/](page/) | The agent: connects the console's page to its app |
| [platforms/](platforms/) | The agent: what is different in one app. So far: [Muse](platforms/muse/README.md), [Google Antigravity](platforms/antigravity/README.md) ([中文](platforms/antigravity/README.zh-TW.md)) |

Status: we know it works in Muse and Google Antigravity (Google AI Pro plan or higher) at the moment we released these instructions (2026-12-24), but each vendor may change its policies at any time. For Muse, the [Muse space](../muse-space/README.md) documents stay the main way.
