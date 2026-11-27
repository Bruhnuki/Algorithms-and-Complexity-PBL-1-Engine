# Retention, archiving, inactive accounts, CAPTCHA, staff pages

Answers to the professor's points. Everything here is in the code, not only on paper.

## 1. Retention policy (what we keep, how long, what happens next)

| Data | Table | Live database | Then | Why |
|---|---|---|---|---|
| Security log (logins, failed logins, OTP, resets) | `auth_events` | **30 days** (7 with `--log-days 7`) | moved to the archive with SQL, kept **365 days**, then deleted | needed to investigate incidents; no name or email in it, only a user number and a hashed address |
| Chat text students typed | `transcript_lines` | **30 days** | deleted (not archived) | it is what students wrote: keep as little as possible |
| Sessions, email codes, reset links, sign-ups waiting for a code | `sessions`, `email_otps`, `auth_tokens`, `pending_registrations` | until they expire | deleted 1 day after expiry | they are useless once expired |
| Instructor invites | `instructor_invites` | until they expire | deleted 30 days after expiry | short audit trail of who was invited |
| Game moves (research record) | `run_events` | kept for the study | anonymous after "Delete my account"; the table is append-only on purpose | the study needs it; it holds no name or email |
| Accounts | `users` | while the account is used | password removed after **180 days** without login; account erased after **365 days** | see section 2 |
| Backups | `backups/*.db` | newest 14 | older ones deleted | `maintain.py backup --keep 14` |

Run it daily (Windows Task Scheduler):

```powershell
python tools\maintain.py retain --db fixit.db --archive archive\fixit-archive.db --log-days 30
```

`retain` is plain SQL: it attaches the archive file (`ATTACH DATABASE`), copies the old rows (`INSERT OR IGNORE ... SELECT`), then deletes them from the live file. Running it twice changes nothing. Set `FIXIT_DATA_KEY` in the same shell, or the dormant-account erase is skipped (it needs the key to write the placeholder name).

Limit: a person who deletes their own account loses their rows in the live database, but their pseudonymous user number can stay in the archive for up to 365 days. The archive holds no name, email or chat text.

## 2. How long is a password kept while the user is inactive, and why not just reset it on return?

- A password is never stored. Only an Argon2id hash is. It stays as long as the account is used.
- We do **not** expire passwords on a calendar (NIST SP 800-63B says forced periodic changes make passwords weaker).
- After **180 days without a login** the hash is **deleted** (`!dormant` is stored instead) and the old password cannot work any more.
- Resetting when the person returns is exactly what happens: the login says "This account was not used for a long time... use Forgot password", and the emailed link (proof they own the mailbox) sets a new password. Nothing has to be reset in advance by an admin.
- After **365 days** without a login the whole account is erased, like the "Delete my account" button.

The inactivity clock is `users.last_login_at`, updated on every successful login. Accounts that existed before this column started their clock the day it was added.

## 3. CAPTCHA

Done, self-hosted (`src/fixit/api/captcha.py`): a picture of 5 warped letters on **sign-up** and **forgot password**, switched on by `FIXIT_CAPTCHA=1` (the public start script does it). No Google or other third party, so nothing about students leaves the server. A picture works once and expires in 5 minutes; a wrong answer burns it.

Limits to be honest about: a picture is hard for screen-reader users and a determined bot or a person paid to solve it can pass. The email code, the per-address and per-IP limits and the global invite-guess limit still stand behind it.

## 4. Theme feature

Not built. The professor called it future use: a light/dark/high-contrast theme switch. The colours already live in `src/fixit/web/theme.css` variables, so it is a small change later.

## 5. Staff pages are not in the main app

The head admin (`/admin/`) and the security monitor (`/security/`) now run on their **own server**, started by `tools\start_public.ps1`:

| Server | Address | Reachable from |
|---|---|---|
| Game (`FIXIT_SURFACE=game`) | `127.0.0.1:8100`, behind the Cloudflare tunnel | the internet |
| Staff (`FIXIT_SURFACE=staff`) | `http://127.0.0.1:8101/admin/` and `/security/` | this PC only |

The game server returns 404 for `/admin/`, `/security/` and their `/api/v1/admin/*`, `/api/v1/security/*` routes, and nothing in the game links to them. Both servers share the same `fixit.db`. The tunnel only points at port 8100. To use the staff pages from another machine, use an SSH or Tailscale tunnel to port 8101 rather than exposing it.
