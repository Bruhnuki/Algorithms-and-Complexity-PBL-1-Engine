# Rate limits (and how to show them)

Per address, whole site (`src/fixit/api/vpn_limit.py`, applied to every `/api/` call):

| | Normal | VPN-like |
|---|---|---|
| Clicks/requests in 5 s | 60 | 30 |
| Requests per minute | 600 | 150 |
| Requests for things that do not exist (404/403/405/422) per minute | 25 | 10 |
| Penalty | 30 s | 60 s |

AI chat on top of that: normal 15/min and 300/h per account; VPN-like 4/min and 40/h. "VPN-like" = address in `FIXIT_VPN_CIDRS`, 4+ accounts on one address in an hour, or one account on 3+ addresses in 10 minutes. No outside lookup.

When refused, the server answers 429 `RATE_LIMITED` and the game shows a banner across the top with a countdown (yellow for normal, purple for VPN-like). Nothing is lost: the game is saved.

## Presenting it
1. Instant preview, no server load needed: open the game with `#ratedemo` (normal) or `#ratedemo-vpn` at the end of the address, e.g. `http://127.0.0.1:8100/play/#ratedemo`.
2. Real trigger: start with `tools\start_public.ps1 -RateDemo` (thresholds drop to 14 clicks in 5 s, or 4 bad requests a minute, 20 s penalty). Then click around fast in the game. Digging is caught too: in the browser console run `for (let i=0;i<6;i++) fetch("/api/v1/nope")`, and the next click shows the banner.
3. Design sheet: `docs/design/rate-limit.html`.
