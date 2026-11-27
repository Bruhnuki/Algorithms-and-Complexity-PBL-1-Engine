# Publishing the game at https://fixwithscrum.xrnozy.me (from this PC, no router ports)

A Cloudflare Tunnel connects this PC OUT to Cloudflare, which serves the site over HTTPS. Nothing from the internet connects in, so the router needs no port forward and Windows needs no firewall rule. The game runs on `127.0.0.1:8100` and only the tunnel talks to it. Your private game on Tailscale (8000) and the AI server (8765) are separate and stay private.

Trade-off: Cloudflare terminates the HTTPS, so it can see the traffic between players and the game. In return it hides your home IP and absorbs floods.

## One-time setup
1. Install the tunnel program (PowerShell): `winget install --id Cloudflare.cloudflared`, then open a new PowerShell window.
2. `cloudflared tunnel login` opens a browser: sign in to Cloudflare and pick **xrnozy.me**. This saves a certificate in `%USERPROFILE%\.cloudflared` (keep it private, never commit it).
3. `cloudflared tunnel create fixit` (makes the tunnel and a credentials file in the same folder; also private).
4. `cloudflared tunnel route dns fixit fixwithscrum.xrnozy.me` (creates the DNS record for you; you do not add an A record by hand).

If you already have another tunnel in `%USERPROFILE%\.cloudflared\config.yml`, plain `cloudflared` commands use THAT tunnel, not `fixit`. `start_tunnel.ps1` avoids this with its own config file (`%LOCALAPPDATA%\fixit_tunnel.yml`). If `route dns` ever points the name at the wrong tunnel (the site shows error 522), fix it with:
`cloudflared tunnel --config "%LOCALAPPDATA%\fixit_tunnel.yml" route dns --overwrite-dns <fixit tunnel id> fixwithscrum.xrnozy.me` (the id is in `cloudflared tunnel list`).

## Run it (each in its own window)
1. (optional) AI server: `powershell -ExecutionPolicy Bypass -File tools\start_ai.ps1`
2. Game: `powershell -ExecutionPolicy Bypass -File tools\start_public.ps1`
3. Tunnel: `powershell -ExecutionPolicy Bypass -File tools\start_tunnel.ps1`
4. Open `https://fixwithscrum.xrnozy.me`, register as an instructor with the code in `%LOCALAPPDATA%\fixit_instructor_code.txt`, and give students the class code you get back.

## Email (needed: nobody can log in without it)
In public mode a student must open an emailed link before the first login, and password reset also uses email. Without a mail account the game starts but **no mail is sent**, so nobody can verify and nobody can log in.
1. Use a dedicated account for the pilot (for example a new Gmail account with 2-step verification and an App password).
2. Copy `deployixit_mail.example.txt` to `%LOCALAPPDATA%ixit_mail.txt` and fill in your own details. That file holds a password: keep it outside the project and never share or commit it. Only the `SMTP_*` and `FIXIT_BASE_URL` names are read from it.
3. Restart `tools\start_public.ps1`. It prints `Mail: sending through ...` when the file is read, or a yellow warning when it is missing.
4. Register a test student and check that the email arrives. Look in the spam folder the first time.
Privacy: the mail provider sees each student's email address, and the privacy notice and report say so.

## Accounts that already exist
Public mode blocks login for any account whose email was never verified, which includes every account created before this feature (the count is shown by the first command). To let known pilot users in without a link:
```
python tools\maintain.py backup
python tools\maintain.py verify-existing           # only counts them
python tools\maintain.py verify-existing --yes     # marks them verified: you are vouching for those addresses
```
Do this only for accounts you recognise; anyone can otherwise register again with a class code and verify by email.

## Which route to the internet? (decide before the report is final)
The report (section 4.3) describes Tailscale and says "no domain and no cloud hosting". The route above uses a **Cloudflare Tunnel and a domain**, so if you publish this way the report's network and "no third-party service" statements must say so: Cloudflare terminates the HTTPS and can see the traffic, and the mail provider sees student emails.
To stay with the report, serve over Tailscale instead (check `tailscale serve --help` for your version): `tailscale serve --bg 8100` makes `https://<this-pc>.<tailnet>.ts.net` reach the game for people on your tailnet, with a certificate from Tailscale. Then set `FIXIT_BASE_URL` in `fixit_mail.txt` to that address and skip the tunnel step. Add `tailscale funnel` only if players outside your tailnet must reach it.

## Turn it off
| Level | What | How | Undo |
|---|---|---|---|
| 1. Stop serving | Site goes offline at once | `powershell -ExecutionPolicy Bypass -File tools\stop_public.ps1` (or close the windows) | run steps 2 and 3 again |
| 2. Retire the name | `fixwithscrum.xrnozy.me` stops resolving | delete the `fixwithscrum` record in Cloudflare DNS | `cloudflared tunnel route dns fixit fixwithscrum.xrnozy.me` |
| 3. Remove the tunnel | The tunnel no longer exists | `cloudflared tunnel delete fixit` (stop it first) | create it again (setup 3 and 4) |

Level 1 is the emergency switch. To check from outside, open the site on your phone over mobile data: it should not load.

## Notes
- `deploy\Caddyfile` is only for a setup where you do open ports 80 and 443 yourself; the tunnel does not use it.
- Secrets made by `start_public.ps1` live in `%LOCALAPPDATA%` (`fixit_session_secret.txt`, `fixit_instructor_code.txt`). Delete them to rotate: the next start makes new ones and everyone is logged out.
- Behind the tunnel or Caddy each visitor has their own login limit (the game trusts this PC's proxy for the visitor address; checked on 16 Nov 2026), so one class does not lock itself out.
- Public mode only switches on with `FIXIT_PUBLIC=1` (set by `start_public.ps1`). `start_game.ps1` and `Start Fix it with Scrum.bat` are unchanged.
- Nothing is installed as a Windows service or scheduled task, so a reboot never brings the public site back by itself.

## Staff pages and housekeeping

The head admin and security monitor are NOT on the public site: `tools\start_public.ps1` starts a second server for them on `127.0.0.1:8101` (this PC only; the tunnel points at 8100). Retention, archiving and dormant accounts: see `docs/retention-policy.md` (`python tools\maintain.py retain` daily).
