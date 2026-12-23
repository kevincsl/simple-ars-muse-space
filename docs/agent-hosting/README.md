# simple-ars built by your AI agent

Your AI agent builds simple-ars for you on its own VM: the core, which runs the live votes, and the console, where you make question sets, start classes and get reports. You use the console's page inside your agent's app. Nothing is installed on your computer.

This works with any AI agent that has a VM and can show you a page. It is the general version of the [Muse space](../muse-space/README.md).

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

## What your agent needs

A VM (Linux or macOS) with Python 3.12 or newer, that stays on during your class, keeps its files, and can reach the internet. The agent checks this first and tells you if something is missing.

## In this folder

| File | For |
|---|---|
| [prompts/](prompts/) | You: the prompts to paste |
| [build-procedure.md](build-procedure.md) | The agent: how to build, check and repair it |
| [ars_host.py](ars_host.py) | The agent: runs everything on the VM |
| [page/](page/) | The agent: connects the console's page to its app |
| [platforms/](platforms/) | The agent: what is different in one app. So far: [Muse](platforms/muse/README.md) |

Status: new, being tested. `init`, `start`, `work`, `answer`, `done`, `page` and `stop` were tried on a Mac and on Linux, and classes without a tunnel and with a Cloudflare Quick Tunnel on Linux. The page in a browser or an app, the other tunnels, and the [Muse](platforms/muse/README.md) version are not tested yet.
