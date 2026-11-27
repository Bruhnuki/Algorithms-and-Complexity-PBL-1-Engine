"""A CAPTCHA we run ourselves: no third-party script, no tracking, nothing leaves the server. It is a picture of 5 warped letters.
The server keeps no list of questions: the token it hands out carries an HMAC of the answer, so only the right text passes, once, before it expires.
Limit: a picture is hard for a screen reader and weaker than a commercial service against a determined bot; the email code and the rate limits still stand behind it."""
from __future__ import annotations

import base64
import hashlib
import hmac

from . import entropy

ALPHABET = "ACDEFGHJKMNPRTUVWXY34679"   # no 0/O, 1/I/L, 2/Z, 5/S, 8/B: pairs people confuse
TTL = 300


def _pick(n: int, mod: int) -> int:
    return int.from_bytes(entropy.token_bytes(4), "big") % mod if n else 0


class Captcha:
    def __init__(self, secret: str):
        self.key = hashlib.sha256(b"captcha|" + secret.encode()).digest()
        self.used: dict[str, float] = {}   # one process; a token works once

    def _mac(self, exp: int, nonce: str, answer: str) -> str:
        return hmac.new(self.key, f"{exp}|{nonce}|{answer}".encode(), hashlib.sha256).hexdigest()[:32]

    def issue(self, t: float) -> tuple[str, str]:
        answer = "".join(ALPHABET[_pick(1, len(ALPHABET))] for _ in range(5))
        exp, nonce = int(t) + TTL, entropy.token_hex(8)
        return f"{exp}.{nonce}.{self._mac(exp, nonce, answer)}", answer

    def new(self, t: float) -> dict:
        token, answer = self.issue(t)
        return {"token": token, "image": self.svg(answer)}

    def check(self, token: str | None, answer: str | None, t: float) -> bool:
        try:
            exp_s, nonce, mac = (token or "").split(".")
            exp = int(exp_s)
        except ValueError:
            return False
        for k in [k for k, e in self.used.items() if e < t]:
            del self.used[k]
        ok = exp >= t and nonce not in self.used and hmac.compare_digest(mac, self._mac(exp, nonce, (answer or "").strip().upper()))
        if exp >= t:
            self.used[nonce] = exp   # a wrong answer burns the token too: guessing needs a new picture each time
        return ok

    @staticmethod
    def svg(answer: str) -> str:
        r = lambda lo, hi: lo + _pick(1, hi - lo + 1)   # noqa: E731
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="180" height="60" viewBox="0 0 180 60"><rect width="180" height="60" fill="#f4f1e8"/>',
                 '<filter id="w"><feTurbulence type="turbulence" baseFrequency="0.025" numOctaves="2" result="t"/><feDisplacementMap in="SourceGraphic" in2="t" scale="7"/></filter><g filter="url(#w)">']
        for i, ch in enumerate(answer):
            parts.append(f'<text x="{16 + i * 32}" y="{r(36, 46)}" font-family="Verdana,Arial,sans-serif" font-size="{r(30, 36)}" font-weight="700" fill="#{r(0x20, 0x55):02x}{r(0x20, 0x55):02x}{r(0x40, 0x88):02x}" transform="rotate({r(-24, 24)} {20 + i * 32} 30)">{ch}</text>')
        parts.append("</g>")
        for _ in range(7):
            parts.append(f'<line x1="{r(0, 180)}" y1="{r(0, 60)}" x2="{r(0, 180)}" y2="{r(0, 60)}" stroke="#{r(0x60, 0xc0):02x}{r(0x60, 0xc0):02x}{r(0x60, 0xc0):02x}" stroke-width="{r(1, 2)}"/>')
        for _ in range(40):
            parts.append(f'<circle cx="{r(0, 180)}" cy="{r(0, 60)}" r="1" fill="#{r(0x50, 0xb0):02x}{r(0x50, 0xb0):02x}{r(0x50, 0xb0):02x}"/>')
        parts.append("</svg>")
        return "data:image/svg+xml;base64," + base64.b64encode("".join(parts).encode()).decode()
