# Tunnel scripts

Two scripts for the owner of a domain on Cloudflare who gives presenters their own named tunnel (see [shared-domain.md](../shared-domain.md)). They run on the owner's Mac or Linux computer, in `~/.cloudflared`. The presenter can use Windows, macOS or Linux.

| Script | What it does |
|---|---|
| `cf_tunnel_create <name> <domain>` | Creates the tunnel `<name>.<domain>`, points `https://<name>.<domain>` to it, and makes a zip for the presenter. |
| `cf_tunnel_delete <name> <domain> [--force]` | Deletes that tunnel on Cloudflare and its files in `~/.cloudflared`. |

Run either script without arguments to see its help.

## Before you start

- Install `cloudflared` and log in once with `cloudflared tunnel login`, choosing the domain you will use. This writes `~/.cloudflared/cert.pem`.
- The scripts need `zip`. `dig` is used to check the domain; without it that check is skipped.

## cf_tunnel_create

```bash
docs/tunnel-scripts/cf_tunnel_create room7 example.site
```

1. Checks the name (letters, digits and `-`) and the domain:
   - the domain must exist in DNS and use Cloudflare's nameservers, so a typo such as `exmaple.site` stops here;
   - `room7.example.site` must not have a DNS record yet;
   - `room7.example.site.yml` and `.zip` must not exist in `~/.cloudflared`;
   - no tunnel named `room7.example.site` may exist on Cloudflare.
2. Creates the tunnel `room7.example.site`. cloudflared writes its credentials to `~/.cloudflared/<tunnel-id>.json`.
3. Adds the DNS record `room7.example.site` for the tunnel. If that fails, or if your `cloudflared tunnel login` is for another domain, the tunnel and its files are deleted again.
4. Writes `~/.cloudflared/room7.example.site.yml`, with no `credentials-file:` line:

   ```yaml
   tunnel: <tunnel-id>
   ingress:
     - hostname: room7.example.site
       service: http://127.0.0.1:8000
     - service: http_status:404
   ```

   For another port, run it as `PORT=8080 docs/tunnel-scripts/cf_tunnel_create room7 example.site`.
5. Makes `~/.cloudflared/room7.example.site.zip` with `<tunnel-id>.json` and `room7.example.site.yml`.

Send the zip to the presenter privately: anyone who has it can run the tunnel.

### What the presenter does

Put both files from the zip in the `.cloudflared` folder in your home folder:

- Windows: `C:\Users\<you>\.cloudflared\`
- macOS: `/Users/<you>/.cloudflared/`
- Linux: `/home/<you>/.cloudflared/`

Then start simple-ars with `--cloudflare-tunnel-config` and the path of the `.yml` file. With no `credentials-file:` line, cloudflared finds `<tunnel-id>.json` in that folder by itself, so the same files work on every computer. Keep the JSON file's name as it is.

## cf_tunnel_delete

```bash
docs/tunnel-scripts/cf_tunnel_delete room7 example.site
```

1. Stops unless `~/.cloudflared/room7.example.site.yml` exists, and reads the tunnel id from it.
2. Shows what it will delete and asks you to type `yes`.
3. Deletes the tunnel on Cloudflare. While a laptop is connected to it this fails; stop that laptop, or add `--force`. If the tunnel is already gone on Cloudflare, only the files are removed.
4. Deletes `<tunnel-id>.json`, `room7.example.site.yml` and `room7.example.site.zip`.

The DNS record `room7.example.site` is not deleted, because cloudflared can't remove DNS records. While it is there, `cf_tunnel_create room7 example.site` refuses to run. Remove it in the Cloudflare dashboard (your domain → DNS → Records), or keep it and point it to another tunnel with `cloudflared tunnel route dns --overwrite-dns <tunnel> room7.example.site`.

## Notes

- If a domain has a wildcard record (`*.example.site`), every name already has a DNS record, so `cf_tunnel_create` refuses to run. Use a domain without one.
- The tunnel name is the full address, such as `room7.example.site`, so `cloudflared tunnel list` shows which address each tunnel serves.
- If the `.yml` file is lost, `cf_tunnel_delete` can't be used. Delete the tunnel by hand with `cloudflared tunnel delete <tunnel-id>`, then remove `<tunnel-id>.json`.
