# Data Privacy Act of 2012 (RA 10173): what the system does

A **developer checklist, not legal advice or a registered compliance opinion**. Have the school's data protection officer review it before the pilot.

| Principle / right | What the system does | Where |
|---|---|---|
| Transparency | The consent screen says what is kept, where, for how long, and names the rights below | consent screen in `app.js` |
| Legitimate purpose, consent | Play is blocked until the student agrees; the time is stored | `POST /consent`, `consented_at` |
| Proportionality (data minimisation) | Only email, display name, password hash, game moves, chat text, login times. IP addresses are stored only as a salted hash | `store/db.py` |
| Right to access / portability | `GET /api/v1/me/export` and the **Download my data** button return all of it as JSON | test ACC9 |
| Right to erasure | `POST /api/v1/me/erase` (password required) deletes identity, chat text, login records, sessions and tokens; the address can be registered again | test ACC9 |
| Retention limit | `python tools/maintain.py purge --days 90` deletes old chat text and login records. Schedule it, and run it at the end of the pilot | test MNT2 |
| Security measures | Argon2id, hashed sessions, CSRF, lockout, TOTP MFA with recovery codes, encrypted authenticator secrets, email verification, instructor MFA, access control per student, HSTS in public mode, tailnet-only AI server. See `asvs-l1-self-assessment.md` | |
| Network path | Players reach the game over HTTPS. With the Cloudflare Tunnel route Cloudflare terminates the HTTPS and can see traffic between players and the game; with Tailscale only your tailnet is involved. State which route you use | docs/deploy.md |
| Data stays local | Data is stored on the host PC and the language model runs there. The one thing that leaves it is the verification and password-reset email, which passes through whatever mail (SMTP) server the host configures; that provider will see the student's email address | |
| Backups | `python tools/maintain.py backup` (online copy, keeps 14). Backups hold the same personal data: store them on the host only and delete them after the pilot. An erased user can still be present in older backups until they are pruned | |

## What the system cannot do for you

- Appoint a **data protection officer**, register with the **National Privacy Commission** if required, or write a **privacy impact assessment**. These are organisational duties.
- Obtain parental consent if any student is a minor.
- Erase game moves from the **append-only event log**. It cannot be edited by design (it is the research record). After erasure these moves have no name or email attached, but whether that counts as anonymous for your study is a call for your DPO.
- Delete data already copied into backups or exported files by others.
- Breach notification (within 72 hours): the system keeps `auth_events`, but you need a written procedure.
