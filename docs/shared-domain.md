# Sharing one domain with a group

How a group of people (a team, a department, a school) can share one domain for simple-ars: how it works, what the domain owner and each presenter do, and the risks. For one person with their own domain, [tunnel-setup.md §2](tunnel-setup.md#2-your-own-public-url-optional-later) is enough. Named tunnels were much faster than the Quick Tunnel in our tests. For a one-off talk, the Quick Tunnel needs none of this.

Nothing here is checked by simple-ars. The app only needs a working `--public-url`. The command-line steps in §3 are the same ones as in tunnel-setup.md. The dashboard steps (§3.8) follow Cloudflare's docs and haven't been tried end to end here; check the menu names against your own dashboard.

## 1. How it works

- One person or team owns the domain and the Cloudflare account. Below, "the owner": for a school, usually IT.
- Each presenter gets their own address on the domain, such as `p1.example.site`, and their own **tunnel**.
- **Only the owner** creates, lists and removes tunnels and addresses (§3). Presenters can't.
- The owner sends each presenter what their laptop needs to run their tunnel: a credentials file and a config file (or a token, §3.8). With it, `cloudflared` on the presenter's laptop connects to Cloudflare, and phones that open `https://p1.example.site` reach simple-ars on that laptop.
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
- **Pick a name that says nothing about your organization.** No school or company name, initials or brand: `quickpoll-room.site`, not `ndhu-vote.site`. The domain is only for ARS, so the name doesn't need to mean anything. If a presenter's files or token leak and someone puts a bad page on it, the page doesn't carry your organization's name, and people are less likely to trust it because of the name. The same goes for each presenter's address: `room7.example.site` or `p1.example.site` is safer than a person's name.
- On Cloudflare's free plan the whole domain must use Cloudflare's nameservers. A separate cheap domain makes that easy.
- Tips on price, TLD and renewal are in [tunnel-setup.md, Option A](tunnel-setup.md#option-a-cloudflare-named-tunnel-free-needs-a-domain-on-cloudflare-dns).

## 3. Owner: setup and upkeep

### 3.1 Only the owner can do this

Only someone with access to the Cloudflare account that holds the domain can create, list or remove presenters' tunnels and addresses:

- the account owner, or a member the owner invited with a role that may edit tunnels and DNS (dashboard: Manage Account → Members);
- or a computer with the owner's `cert.pem` (written by `cloudflared tunnel login`) or a Cloudflare API token that allows tunnel and DNS edits.

A presenter gets only their own tunnel's credentials file or token. With it they can connect their laptop to their own tunnel, and nothing else: no new tunnels, no new or changed addresses, nothing of anyone else's. Keep `cert.pem` on the owner's computer and never send it to a presenter.

### 3.2 Once: the domain and the owner's login

These are the first steps of [tunnel-setup.md, Option A](tunnel-setup.md#option-a-cloudflare-named-tunnel-free-needs-a-domain-on-cloudflare-dns):

1. Buy the domain, add it to the owner's Cloudflare account, and switch its nameservers to Cloudflare's.
2. On the owner's computer, install `cloudflared` ([tunnel-setup.md §1](tunnel-setup.md#one-time-install)) and run `cloudflared tunnel login`. It opens the browser: pick the domain, then Authorize. This writes `~/.cloudflared/cert.pem`. If it says `cert.pem` already exists, you're already logged in.
3. The steps below keep a copy of every presenter's two files in `~/.cloudflared/`, named after the tunnel (`simple-ars-chen.yml` and `simple-ars-chen.<tunnel-id>.json`), so you can see which key file goes with which config. The copies are only a convenience: the real record of tunnels and addresses is the Cloudflare account (§3.5), and every file can be made again from it (§3.7).

The owner's own address (for example `vote.example.site` from tunnel-setup.md) is just one more presenter.

### 3.3 Add a presenter

On the owner's computer. Pick the presenter's address (one level below the domain, see §1) and a tunnel name; here `p1.example.site` and `simple-ars-chen`.

```bash
cloudflared tunnel create simple-ars-chen
# prints the tunnel id and writes ~/.cloudflared/<tunnel-id>.json
cloudflared tunnel route dns simple-ars-chen p1.example.site
# creates the DNS record p1.example.site → <tunnel-id>.cfargotunnel.com
mv ~/.cloudflared/<tunnel-id>.json ~/.cloudflared/simple-ars-chen.<tunnel-id>.json
# the tunnel name in front shows which config file this key belongs to
cat > ~/.cloudflared/simple-ars-chen.yml <<'YML'
tunnel: <tunnel-id>
credentials-file: /Users/<presenter>/.cloudflared/simple-ars-chen.<tunnel-id>.json
ingress:
  - hostname: p1.example.site
    service: http://127.0.0.1:8000
  - service: http_status:404
YML
```

Replace `<tunnel-id>` with the id that `tunnel create` printed. `<presenter>` is the presenter's user name on their own laptop; they can also fix that line themselves. On Windows the path is `C:\Users\<presenter>\.cloudflared\simple-ars-chen.<tunnel-id>.json`.

The key file can have any name: cloudflared reads the file that `credentials-file:` names. Only keep the name in the `.yml` and the real file name the same.

### 3.4 What to send the presenter

Send these privately (not in a group chat, not in a repository):

| What | Example |
|---|---|
| The credentials file | `simple-ars-chen.<tunnel-id>.json` |
| The config file | `simple-ars-chen.yml` |
| Their address | `https://p1.example.site` |
| Where to put the files | both in `~/.cloudflared/` on their laptop (`C:\Users\<them>\.cloudflared\` on Windows) |
| The command for each talk | §4 |

The `.json` file is the key to their tunnel: tell them to keep it like a password.

### 3.5 List the presenters and their addresses

Both lists come from the Cloudflare account, not from files on the owner's computer, so they still work if the owner's copies of the presenters' files are lost.

- **Tunnels:** `cloudflared tunnel list` asks Cloudflare for every tunnel in the account, with its id, name and whether it is connected right now (a laptop is running it). `cloudflared tunnel info simple-ars-chen` shows one tunnel's connections. Only `cert.pem` is needed.
- **Addresses:** `cloudflared` can't list DNS records. In the dashboard: the domain → DNS → Records. Each presenter's address is a record whose target is `<tunnel-id>.cfargotunnel.com` (the dashboard may show it as type Tunnel, with the tunnel's name). Match the id with `tunnel list` to see which address belongs to which tunnel.

A record whose tunnel id is not in `tunnel list` any more is left over from a removed presenter (§3.6).

### 3.6 Remove a presenter

When someone leaves, or their `.json` file or token leaked:

```bash
cloudflared tunnel delete simple-ars-chen      # if it is still connected, add -f
rm ~/.cloudflared/simple-ars-chen.<tunnel-id>.json ~/.cloudflared/simple-ars-chen.yml
```

The tunnel is gone, so their files stop working at once. The DNS record for `p1.example.site` **stays**: `cloudflared` can't delete it. Either

- delete it in the dashboard (the domain → DNS → Records → `p1` → Delete); until then the address only shows an error page; or
- give the address to a new presenter: create their tunnel (§3.3) and route it with `cloudflared tunnel route dns --overwrite-dns <new-tunnel> p1.example.site`.

No other presenter is affected.

### 3.7 If files are lost

Nothing is lost for good while the Cloudflare account exists:

- **`cert.pem` lost** (the owner's computer): run `cloudflared tunnel login` again on any computer.
- **A credentials file lost** (the owner's copy or the presenter's): with `cert.pem`, write a new copy:
  ```bash
  cloudflared tunnel token --cred-file ~/.cloudflared/simple-ars-chen.<tunnel-id>.json simple-ars-chen
  ```
  It is the same key as before, so treat it the same way. If the old copy may have leaked, don't copy it: delete the tunnel and add the presenter again (§3.6, §3.3).
- **A config file lost:** write it again as in §3.3. The tunnel id comes from `cloudflared tunnel list`, the address from DNS → Records (§3.5).

### 3.8 Using the dashboard instead

The owner can also do all of this in the Cloudflare dashboard (Zero Trust → Networks → Tunnels) instead of on the command line:

- **Add:** create a tunnel, add a public hostname `p1.example.site` with service `http://127.0.0.1:8000`, and send the presenter the tunnel's **token** instead of the two files.
- **List:** the tunnel list shows each tunnel, its public hostnames and whether it is connected.
- **Remove:** delete the tunnel; its public hostname's DNS record may need deleting under DNS → Records too.

Tunnels made in the dashboard keep their route in Cloudflare, so change them in the dashboard; tunnels made with `cloudflared tunnel create` keep it in the `.yml` file. Pick one way and use it for everyone.

## 4. Presenter: each talk

One-time install: `cloudflared` (see [tunnel-setup.md §1](tunnel-setup.md#one-time-install)). Presenters need no Cloudflare account.

**With the two files from the owner (§3.4):** put them in `~/.cloudflared/`, check that `credentials-file:` in the `.yml` matches where the `.json` is, then for each talk:

```bash
uv run simple-ars questions/<talk>.yaml --cloudflare-tunnel-config ~/.cloudflared/simple-ars-chen.yml
```

simple-ars starts `cloudflared` itself, restarts it if it stops, and stops it on Ctrl-C.

**With a token from the owner (§3.8):**

```bash
cloudflared tunnel run --token <your token>
# in another terminal:
uv run simple-ars questions/<talk>.yaml --public-url https://p1.example.site
```

Stop `cloudflared` with Ctrl-C after the talk.

Either way, simple-ars checks `https://p1.example.site` at startup (a GET and a POST through it) and puts that address in the QR code. Keep the `.json` file or the token like a password: in a safe place, not in the question file, not in a repository, not on a slide.

## 5. Risks

**1. Using the organization's main domain.** If teachers or staff got addresses like `chen.school.edu.tw` on the real domain:
- a leaked credentials file or token puts any page under the organization's name, for example a fake login page that looks official;
- sites on the same domain can affect each other through cookies: a presenter's address could set cookies that the organization's real sites receive.

Use a separate domain. Most organizations' main DNS isn't on Cloudflare anyway, and moving it just for this is not worth it.

**2. A leaked credentials file or token.** Whoever has it can put their own laptop behind that presenter's address and serve any content there. One tunnel per presenter limits the damage to one address. A domain name that doesn't point to your organization (§2) keeps the harm away from its name. The owner ends it by deleting the tunnel (§3.6).

**3. The owner controls what address goes where, not what content is served.** Whatever runs on port 8000 of the presenter's laptop is what phones see. Usually that is simple-ars, but nothing enforces it.

**4. Port 8000 is public while the tunnel runs.** The tunnel reaches only `127.0.0.1:8000`, not files or other programs on the laptop. But if some other program uses port 8000 while `cloudflared` is running, that program is on the internet.

**5. Two laptops on one tunnel.** If two people run the same tunnel at the same time, Cloudflare splits the phones' requests between the two laptops, and the votes are split. Not an attack, but another reason for one tunnel per presenter.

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
- [ ] Owner logged in on one computer; `cert.pem` stays there
- [ ] One tunnel per presenter, named after them; a neutral address one level below the domain
- [ ] Each route points to `http://127.0.0.1:8000`
- [ ] Credentials files (or tokens) sent privately; `cert.pem` kept safe, since it can make every file again (§3.7)
- [ ] Unused tunnels deleted, and their DNS records deleted or reused
- [ ] Domain renewal date noted
