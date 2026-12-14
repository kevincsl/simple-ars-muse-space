# Sharing one domain with a group

How a group of people (a team, a department, a school) can share one domain for simple-ars: how it works, what the domain owner and each presenter do, and the risks. For one person with their own domain, [tunnel-setup.md §2](tunnel-setup.md#2-your-own-public-url-optional-later) is enough. For a one-off talk, the Quick Tunnel needs none of this.

Nothing here is checked by simple-ars. The app only needs a working `--public-url`. The Cloudflare steps follow Cloudflare's docs and haven't been tried end to end here. Check the menu names against your own dashboard.

## 1. How it works

- One person or team owns the domain and the Cloudflare account. Below, "the owner": for a school, usually IT.
- Each presenter gets their own address on the domain, such as `p1.example.site`, and their own **tunnel**.
- The owner sets each tunnel's route in the Cloudflare dashboard: `p1.example.site → http://127.0.0.1:8000`. The presenter can't change it.
- The owner sends each presenter a **token** for their tunnel. With it, `cloudflared` on the presenter's laptop connects to Cloudflare, and phones that open `https://p1.example.site` reach simple-ars on that laptop.
- Presenters need no Cloudflare account and never log in to Cloudflare.

```
phones ──HTTPS──> p1.example.site (Cloudflare) ──tunnel──> cloudflared on the presenter's laptop ──> 127.0.0.1:8000 (simple-ars)
```

### One domain, many tunnels

The domain (`example.site`) is one DNS zone in the owner's Cloudflare account. Each presenter's address is one DNS record in that zone, and each record points to one named tunnel:

| Address (DNS record) | Points to | Runs on |
|---|---|---|
| `p1.example.site` | tunnel `simple-ars-chen` | Chen's laptop, while `cloudflared` runs there |
| `p2.example.site` | tunnel `simple-ars-lin` | Lin's laptop, while `cloudflared` runs there |
| `example.site` | nothing | not used |

- **A named tunnel** is a fixed id in the owner's account. The laptop that has the tunnel's token (or credentials file) connects out to Cloudflare under that id. The laptop needs no open port and no fixed IP address, so it works on any network.
- **The DNS record** is a CNAME from the address to `<tunnel-id>.cfargotunnel.com`. Cloudflare creates it when the owner adds a public hostname to the tunnel (or runs `cloudflared tunnel route dns`).
- **A phone opens `https://p1.example.site`.** Cloudflare looks up the record, finds tunnel `simple-ars-chen` and sends the request to the laptop connected to that tunnel right now. If no laptop is connected, the phone gets an error page (530).
- **Addresses don't conflict:** each record points to a different tunnel, so every presenter can run at the same time. Only two laptops on the *same* tunnel conflict (§5, risk 5).
- **HTTPS:** Cloudflare's free certificate covers `example.site` and `*.example.site`. Use addresses one level below the domain (`p1.example.site`). A deeper one such as `p1.vote.example.site` gets a certificate error on phones.
- **Adding or removing a presenter** adds or removes one tunnel and its record. The other presenters are not affected.

## 2. Choosing the domain

- **Use a separate domain only for this, not the organization's main domain** (the one with the login portal and email). See risk 1 in §5.
- **Pick a name that says nothing about your organization.** No school or company name, initials or brand: `quickpoll-room.site`, not `ndhu-vote.site`. The domain is only for ARS, so the name doesn't need to mean anything. If a token leaks and someone puts a bad page on it, the page doesn't carry your organization's name, and people are less likely to trust it because of the name. The same goes for each presenter's address: `room7.example.site` or `p1.example.site` is safer than a person's name.
- On Cloudflare's free plan the whole domain must use Cloudflare's nameservers. A separate cheap domain makes that easy.
- Tips on price, TLD and renewal are in [tunnel-setup.md, Option A](tunnel-setup.md#option-a-cloudflare-named-tunnel-free-needs-a-domain-on-cloudflare-dns).

## 3. Owner: setup

Once:

1. Buy the domain, add it to a Cloudflare account, and switch its nameservers to Cloudflare's.

For each presenter, in the Cloudflare dashboard (Zero Trust → Networks → Tunnels):

1. Create a tunnel. Name it after the presenter, for example `simple-ars-chen`, so the list stays readable. Tunnel names are seen only in the dashboard; the public address is what needs a neutral name.
2. Add a public hostname: `p1.example.site`, service `http://127.0.0.1:8000`.
3. Copy the tunnel's token and send it to the presenter privately (not in a group chat, not in a repository).

To remove access (someone leaves, or a token leaked): delete that presenter's tunnel, or make a new token for it. Nobody else is affected.

Now and then: the tunnel list shows every tunnel and whether it is connected right now. Delete the ones nobody uses.

## 4. Presenter: each talk

One-time install: `cloudflared` (see [tunnel-setup.md §1](tunnel-setup.md#one-time-install)).

```bash
cloudflared tunnel run --token <your token>
# in another terminal:
uv run simple-ars questions/<talk>.yaml --public-url https://p1.example.site
```

simple-ars checks `https://p1.example.site` at startup (a GET and a POST through it) and puts that address in the QR code. Stop `cloudflared` with Ctrl-C after the talk.

Keep the token like a password: in a password manager, not in the question file, not in a repository, not on a slide.

## 5. Risks

**1. Using the organization's main domain.** If teachers or staff got addresses like `chen.school.edu.tw` on the real domain:
- a leaked token puts any page under the organization's name, for example a fake login page that looks official;
- sites on the same domain can affect each other through cookies: a presenter's address could set cookies that the organization's real sites receive.

Use a separate domain. Most organizations' main DNS isn't on Cloudflare anyway, and moving it just for this is not worth it.

**2. A leaked token.** Whoever has it can put their own laptop behind that presenter's address and serve any content there. One token per presenter limits the damage to one address. A domain name that doesn't point to your organization (§2) keeps the harm away from its name. The owner ends it by deleting the tunnel.

**3. The owner controls what address goes where, not what content is served.** Whatever runs on port 8000 of the presenter's laptop is what phones see. Usually that is simple-ars, but nothing enforces it.

**4. Port 8000 is public while the tunnel runs.** The tunnel reaches only `127.0.0.1:8000`, not files or other programs on the laptop. But if some other program uses port 8000 while `cloudflared` is running, that program is on the internet.

**5. Two laptops on one tunnel.** If two people run the same token at the same time, Cloudflare splits the phones' requests between the two laptops, and the votes are split. Not an attack, but another reason for one tunnel per presenter.

**6. Everyone depends on the domain.** If it lapses or its DNS changes, every presenter's address stops working. Keep it renewed, or move everyone to a new domain before it lapses.

**7. Privacy.** Cloudflare decrypts the traffic at its edge, so answers pass through Cloudflare. The Quick Tunnel works the same way. If your organization has rules about student or staff data, check them.

**8. simple-ars's own risks** are the same with or without a shared domain:
- The presenter link (with `key=`) controls the presentation. Treat it like a password and don't show it on the projector.
- Audience pages are public by design. Answers are anonymous by default. A named talk (`audience: named`, for party games) collects the names guests type, kept only in `runs/` on the presenter's laptop. Results stay there too.

## 6. Not for the public

Don't hand out tunnels to people you don't know. You can't control what they serve, abuse reports go to the domain owner, and filters may block the whole domain, which breaks everyone else's address. Doing it automatically would mean running a hosted service. People outside the group can use the Quick Tunnel, or buy their own domain.

## 7. Checklist for the owner

- [ ] A separate domain, not the main one, on Cloudflare
- [ ] Its name doesn't point to the organization
- [ ] One tunnel and one token per presenter, named after them
- [ ] Each route points to `http://127.0.0.1:8000`
- [ ] Tokens sent privately
- [ ] Unused tunnels deleted
- [ ] Domain renewal date noted
