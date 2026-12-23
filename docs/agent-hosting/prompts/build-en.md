# Build prompt (English)

Copy the text box below with the copy button at its top right, and paste it into your AI agent's chat.

```text
Please build simple-ars for me on your VM: the core and the console. I want
to use the console's own page inside your app to run live votes in my
classes. I install nothing on my computer.

First answer these three questions, before you install anything:
a. Does your VM keep running, with its files, between our messages? (Yes also
   if it is replaced now and then, as long as the files stay.)
b. Can you show me a page, or a private address, that reaches a program on
   your VM?
c. Can a schedule, a hook or a background command wake you when there is work?
If a or b is no, stop and tell me why: simple-ars can't run here. If only c is
no, tell me what I would have to do without, and wait for my answer. If all
three are yes, go on:

1. Clone https://github.com/samsonchen/simple-ars on your VM.
2. Read docs/agent-hosting/build-procedure.md in the clone and follow it step
   by step. If docs/agent-hosting/platforms/ has a folder for your app, follow
   its README.md too.
3. Use the scripts and the console page from the clone. Don't write your own
   versions.

My choices:
- Language: English, for the console and for your messages to me.
- AI: you, through the local bridge. No other AI service and no API key.
- Tunnel: a free one without an account. Cloudflare Quick Tunnel, or Pinggy
  Free if you know that your VM blocks Cloudflare tunnels. Don't try them out.

Please also:
- Tell me before a step that needs my approval, and what it is for.
- Never ask me to paste a password, token or key into this chat.
- Only the class itself may have a public address, never the console.
- Don't test the tunnel connection: don't start a tunnel or a class, and
  don't open any public address. I will test the connection myself with my
  first class.

When you are done, tell me where to open the console, how I start my first
class to test the connection, where my files arrive, and which checks passed,
failed or were not tested.
```
