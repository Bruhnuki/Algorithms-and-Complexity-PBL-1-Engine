"""Request limits for everyone (spam clicking, digging for pages) and a stricter AI-chat budget for VPN-like connections.

Stricter AI-chat limits for people who look like they come through a VPN or proxy, so one person cannot hop addresses to drain the AI.

No third-party lookup (nothing about students leaves the server). An address is "VPN-like" when
  1. it is inside a range listed in the file FIXIT_VPN_CIDRS (one CIDR per line, '#' comments; paste a public VPN/datacenter list), or
  2. one address served 4+ different accounts in the last hour (a shared exit node), or
  3. one account came from 3+ different addresses in the last 10 minutes (address hopping).
Memory only: nothing here is written to the database.
"""
from __future__ import annotations

import ipaddress
import os
from collections import defaultdict, deque

NORMAL = {"minute": 15, "hour": 300}    # per account, AI chat lines
VPN = {"minute": 4, "hour": 40}         # per account; the address as a whole also gets minute * 3
SHARED_ACCOUNTS, SHARED_WINDOW = 4, 3600
HOP_ADDRESSES, HOP_WINDOW = 3, 600
# whole-site limits per address. The game polls about once a second per open tab, so these leave room for a classroom behind one address.
SITE = {"normal": {"burst": 60, "minute": 600, "probe": 25, "block": 30}, "vpn": {"burst": 30, "minute": 150, "probe": 10, "block": 60}}
DEMO = {"burst": 14, "minute": 600, "probe": 4, "block": 20}   # FIXIT_RATE_DEMO=1: a few fast clicks are enough, so it can be shown live
PROBE_CODES = (403, 404, 405, 422)   # 401 is left out: an expired login makes the page ask again every second


def load_cidrs(path: str | None) -> list:
    nets = []
    for line in (open(path, encoding="utf-8").read().splitlines() if path and os.path.exists(path) else []):
        line = line.split("#")[0].strip()
        if line:
            try:
                nets.append(ipaddress.ip_network(line, strict=False))
            except ValueError:
                pass
    return nets


class VpnLimiter:
    def __init__(self, cidr_file: str | None = None):
        self.nets = load_cidrs(cidr_file if cidr_file is not None else os.environ.get("FIXIT_VPN_CIDRS"))
        self.ip_users: dict[str, dict[int, float]] = defaultdict(dict)   # address -> {account: last seen}
        self.user_ips: dict[int, dict[str, float]] = defaultdict(dict)   # account -> {address: last seen}
        self.hits: dict[str, deque] = defaultdict(deque)
        self.blocked: dict[str, tuple] = {}   # address -> (until, tier, reason)
        self.demo = os.environ.get("FIXIT_RATE_DEMO") == "1"

    def note(self, ip: str, uid: int, t: float) -> None:
        self.ip_users[ip][uid] = t
        self.user_ips[uid][ip] = t

    def reason(self, ip: str, uid: int, t: float) -> str | None:
        try:
            addr = ipaddress.ip_address(ip)
            if any(addr in n for n in self.nets):
                return "listed"
        except ValueError:
            pass
        if sum(1 for s in self.ip_users[ip].values() if t - s < SHARED_WINDOW) >= SHARED_ACCOUNTS:
            return "shared"
        if sum(1 for s in self.user_ips[uid].values() if t - s < HOP_WINDOW) >= HOP_ADDRESSES:
            return "hopping"
        return None

    def _take(self, key: str, window: int, limit: int, t: float) -> int:
        """0 when allowed (and counted), else the seconds to wait."""
        q = self.hits[key]
        while q and t - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return int(window - (t - q[0])) + 1
        q.append(t)
        return 0

    def check(self, ip: str, uid: int, t: float) -> dict:
        """{"tier", "reason", "wait"}: wait > 0 means refuse this AI request for that many seconds."""
        self.note(ip, uid, t)
        why = self.reason(ip, uid, t)
        lim = VPN if why else NORMAL
        wait = max(self._take(f"m:{uid}", 60, lim["minute"], t), self._take(f"h:{uid}", 3600, lim["hour"], t))
        if why and not wait:
            wait = self._take(f"i:{ip}", 60, lim["minute"] * 3, t)
        return {"tier": "vpn" if why else "normal", "reason": why, "wait": wait}

    def _site(self, tier: str) -> dict:
        return DEMO if self.demo else SITE[tier]

    def guard(self, ip: str, t: float) -> dict | None:
        """Before a request: None to let it through, else {"tier", "reason", "wait"} to refuse it (the penalty runs for a fixed time)."""
        b = self.blocked.get(ip)
        if b and t < b[0]:
            return {"tier": b[1], "reason": b[2], "wait": int(b[0] - t) + 1}
        tier = "vpn" if self.reason(ip, -1, t) else "normal"
        lim = self._site(tier)
        if self._take(f"sb:{ip}", 5, lim["burst"], t):
            return self._ban(ip, tier, "burst", t)
        if self._take(f"sm:{ip}", 60, lim["minute"], t):
            return self._ban(ip, tier, "burst", t)
        return None

    def probe(self, ip: str, t: float) -> dict | None:
        """After a request that came back 403/404/405/422: many in a minute means someone is digging."""
        tier = "vpn" if self.reason(ip, -1, t) else "normal"
        if self._take(f"sp:{ip}", 60, self._site(tier)["probe"], t):
            return self._ban(ip, tier, "probing", t)
        return None

    def _ban(self, ip: str, tier: str, why: str, t: float) -> dict:
        n = self._site(tier)["block"]
        self.blocked[ip] = (t + n, tier, why)
        for k in [k for k, v in self.blocked.items() if v[0] < t]:
            del self.blocked[k]
        return {"tier": tier, "reason": why, "wait": n}
