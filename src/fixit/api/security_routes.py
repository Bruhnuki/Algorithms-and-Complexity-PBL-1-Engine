"""The security monitor: live activity log, a view of what the database really stores, and encryption demonstrations that run the real code.

Everything here reads the real tables or calls the real functions (Argon2id, Fernet, the entropy pool). Nothing is hard-coded or simulated.
The page is open, so it never returns a plain email, name or secret: only the stored (encrypted or hashed) form, and masked values."""
from __future__ import annotations

import base64
import binascii
import hashlib
import os
import re
import time

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

from . import entropy

SEVERITY = {"login_ok": "ok", "otp_ok": "ok", "email_verified": "ok", "session_issued": "ok", "pw_hashed": "ok", "pii_encrypted": "ok", "register": "ok",
            "mfa_on": "ok", "pw_changed": "ok", "pw_reset": "ok",
            "login_fail": "bad", "locked_out": "bad", "otp_locked": "bad", "otp_failed": "warn", "otp_expired": "warn", "login_blocked": "warn",
            "otp_sent": "info", "otp_resent": "info", "reset_asked": "info", "mfa_off": "warn", "erased": "warn"}
TABLES = {
    "users": ("id", "role", "email", "display_name", "email_hash", "password_hash", "totp_secret", "totp_recovery", "email_verified_at"),
    "email_otps": ("user_id", "code_hash", "expires_at", "attempts"),
    "sessions": ("id_hash", "user_id", "csrf_hash", "expires_at"),
    "pending_registrations": ("email_hash", "email", "display_name", "password_hash", "role", "code_hash", "expires_at", "attempts"),
    "auth_tokens": ("token_hash", "user_id", "purpose", "expires_at"),
    "auth_events": ("id", "user_id", "kind", "ip_hash", "detail", "created_at"),
}
NOTES = {"email": "personal data", "display_name": "personal data", "password_hash": "password", "totp_secret": "authenticator secret", "totp_recovery": "recovery codes",
         "email_hash": "lookup key", "code_hash": "one-time code", "id_hash": "session token", "csrf_hash": "CSRF token", "token_hash": "emailed link token"}
HEX64 = re.compile(r"^[0-9a-f]{64}$")


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=200)


class TokenIn(BaseModel):
    token: str = Field(min_length=1, max_length=1000)


class PwIn(BaseModel):
    password: str = Field(min_length=1, max_length=64)


class VerifyIn(BaseModel):
    password: str = Field(min_length=1, max_length=64)
    hash: str = Field(min_length=1, max_length=300)


def classify(v) -> str:
    """What the stored value actually is, decided from the value itself: if something were plain text it would say so."""
    if v is None or v == "":
        return "empty"
    s = str(v)
    if s.startswith(("pii:", "enc:")):
        return "encrypted"
    if s.startswith("$argon2id$"):
        return "argon2id"
    if HEX64.match(s):
        return "hashed"
    if s.startswith("["):
        return "hashed"   # a JSON list of SHA-256 hashes (recovery codes)
    return "plain"


def short(v, n=58):
    if v is None:
        return None
    s = str(v)
    return s if len(s) <= n else s[:n] + "…"


def mask_email(e: str) -> str:
    local, _, dom = e.partition("@")
    return (local[:1] + "•••@•••." + dom.rsplit(".", 1)[-1]) if dom else "•••"


def mask_name(n: str) -> str:
    return (n[:1] + "•••") if n else "•••"


def register(app, *, st, engine, M, HASHER, rate, iphash, now):
    demo = Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"demo|" + st.secret.encode()).digest()))   # its own key: the demo can never read real data

    def guard(request: Request):
        rate("secmon:" + iphash(request), 240, now())

    def heavy(request: Request):
        rate("secheavy:" + iphash(request), 20, now())

    def q(sql, **p):
        with engine.connect() as c:
            return c.execute(text(sql), p).all()

    def one(sql, **p):
        r = q(sql, **p)
        return (r[0][0] or 0) if r else 0

    @app.get("/api/v1/security/overview")
    def overview(_=Depends(guard)):
        scalar = one
        day = now() - 86400
        kinds = {k: n for k, n in q("SELECT kind, COUNT(*) FROM auth_events WHERE created_at > :t GROUP BY kind", t=day)}
        users = scalar("SELECT COUNT(*) FROM users")
        return {
            "config": {
                "password_hash": {"algorithm": "Argon2id", "memory_kib": HASHER.memory_cost, "iterations": HASHER.time_cost, "parallelism": HASHER.parallelism, "salt_bytes": HASHER.salt_len, "hash_bytes": HASHER.hash_len},
                "personal_data": {"cipher": "Fernet: AES-128-CBC + HMAC-SHA256, random IV per value", "fields": ["email", "display_name"], "lookup": "HMAC-SHA256 blind index of the email"},
                "authenticator_secret": {"cipher": "Fernet (AES-128-CBC + HMAC-SHA256)", "key_from": "SESSION_SECRET (kept outside the database)"},
                "sessions": {"stored_as": "SHA-256 of a 256-bit token", "idle_seconds": st.idle_seconds, "absolute_seconds": st.absolute_seconds, "cookie": ("__Host-sid; Secure; HttpOnly; SameSite=Lax" if st.public else "sid; HttpOnly; SameSite=Lax")},
                "email_otp": {"enforced": bool(st.require_verified), "mail_configured": bool(os.environ.get("SMTP_HOST")), "digits": 6, "valid_seconds": st.otp_seconds, "max_wrong_tries": st.otp_attempts, "stored_as": "HMAC-SHA256, never the code", "resend_wait_seconds": st.otp_resend_seconds},
                "transport": {"public_mode": bool(st.public), "hsts": bool(st.public), "csp": "default-src 'self'", "csrf": "per-session token on every change"},
                "randomness": {"source": "OS secure random + our own timing jitter, mixed with SHA3-512", **entropy.status()},
            },
            "database": {"accounts": users, "active_sessions": scalar("SELECT COUNT(*) FROM sessions WHERE expires_at > :t", t=now()), "pending_otps": scalar("SELECT COUNT(*) FROM email_otps"), "pending_registrations": scalar("SELECT COUNT(*) FROM pending_registrations"),
                         "events_total": scalar("SELECT COUNT(*) FROM auth_events")},
            "checks": {   # counted from the real tables right now
                "accounts": users,
                "emails_in_plain_text": scalar("SELECT COUNT(*) FROM users WHERE email NOT LIKE 'pii:%'"),
                "names_in_plain_text": scalar("SELECT COUNT(*) FROM users WHERE display_name NOT LIKE 'pii:%'"),
                "passwords_not_argon2id": scalar("SELECT COUNT(*) FROM users WHERE password_hash NOT LIKE '$argon2id$%' AND password_hash NOT LIKE '!%'"),
                "authenticator_secrets_in_plain_text": scalar("SELECT COUNT(*) FROM users WHERE totp_secret IS NOT NULL AND totp_secret NOT LIKE 'enc:%'"),
                "accounts_without_lookup_key": scalar("SELECT COUNT(*) FROM users WHERE email_hash IS NULL"),
            },
            "last_24h": kinds,
        }

    @app.get("/api/v1/security/events")
    def events(since: int = 0, limit: int = 60, _=Depends(guard)):
        limit = max(1, min(limit, 200))
        if since > 0:
            rows = q("SELECT id, user_id, kind, ip_hash, detail, created_at FROM auth_events WHERE id > :s ORDER BY id ASC LIMIT :n", s=since, n=limit)
        else:
            rows = list(reversed(q("SELECT id, user_id, kind, ip_hash, detail, created_at FROM auth_events ORDER BY id DESC LIMIT :n", n=limit)))
        return {"events": [{"id": r[0], "user": f"user #{r[1]}" if r[1] else None, "kind": r[2], "severity": SEVERITY.get(r[2], "info"), "source": (r[3] or "")[:8], "detail": r[4], "at": r[5]} for r in rows],
                "now": now()}

    @app.get("/api/v1/security/db")
    def database(_=Depends(guard)):
        out = []
        for name, cols in TABLES.items():
            total = one(f"SELECT COUNT(*) FROM {name}")   # names come from the TABLES constant above, never from the request
            rows = q(f"SELECT {', '.join(cols)} FROM {name} ORDER BY rowid DESC LIMIT 8")
            body = []
            for r in rows:
                rec = dict(zip(cols, r))
                cells = {c: {"stored": short(rec[c], 44), "length": len(str(rec[c])) if rec[c] is not None else 0, "kind": classify(rec[c]) if c in NOTES else "value"} for c in cols}
                row = {"cells": cells}
                if name == "users":
                    from ..store.db import PiiCipher
                    try:
                        row["seen_by_the_app"] = {"email": mask_email(PiiCipher.unseal(rec["email"])), "display_name": mask_name(PiiCipher.unseal(rec["display_name"]))}
                    except Exception:
                        row["seen_by_the_app"] = {"email": "cannot be decrypted with this key", "display_name": "–"}
                body.append(row)
            out.append({"table": name, "rows": total, "columns": [{"name": c, "holds": NOTES.get(c)} for c in cols], "latest": body})
        return {"tables": out, "append_only": ["run_events"], "note": "Values are shown exactly as stored, shortened. Emails and names are masked after decryption; no secret is ever returned."}

    # ---- demonstrations: the real functions, with their own demo key, throwaway salts and nothing stored
    @app.post("/api/v1/security/demo/encrypt")
    def demo_encrypt(body: TextIn, _=Depends(guard)):
        t0 = time.perf_counter()
        token = demo.encrypt(body.text.encode())
        ms = (time.perf_counter() - t0) * 1000
        raw = base64.urlsafe_b64decode(token)
        return {"algorithm": "Fernet: AES-128-CBC + HMAC-SHA256", "plaintext_bytes": len(body.text.encode()), "token": token.decode(), "ms": round(ms, 3),
                "parts": {"version": f"0x{raw[0]:02x}", "timestamp": int.from_bytes(raw[1:9], "big"), "iv_random_16_bytes": raw[9:25].hex(), "ciphertext_aes_cbc": raw[25:-32].hex(), "hmac_sha256_tag": raw[-32:].hex()}}

    @app.post("/api/v1/security/demo/decrypt")
    def demo_decrypt(body: TokenIn, _=Depends(guard)):
        try:
            return {"ok": True, "plaintext": demo.decrypt(body.token.encode()).decode(), "message": "The HMAC matched, so the data was not changed. It was decrypted with the demo key."}
        except (InvalidToken, binascii.Error, ValueError):
            return {"ok": False, "message": "Rejected: the HMAC check failed or the token is not valid. Anything changed after encryption is detected and refused."}

    @app.post("/api/v1/security/demo/hash")
    def demo_hash(body: PwIn, _=Depends(heavy)):
        t0 = time.perf_counter()
        h = HASHER.hash(body.password)   # the password is hashed and forgotten: not stored, not logged
        ms = (time.perf_counter() - t0) * 1000
        p = h.split("$")
        return {"algorithm": "Argon2id", "hash": h, "ms": round(ms, 1), "parameters": p[3] if len(p) > 3 else "", "salt_base64": p[4] if len(p) > 4 else "", "digest_base64": p[5] if len(p) > 5 else "",
                "note": "A new random salt is used every time, so the same password gives a different hash each time. A hash cannot be turned back into the password."}

    @app.post("/api/v1/security/demo/verify")
    def demo_verify(body: VerifyIn, _=Depends(heavy)):
        t0 = time.perf_counter()
        try:
            HASHER.verify(body.hash, body.password)
            ok = True
        except Exception:
            ok = False
        return {"match": ok, "ms": round((time.perf_counter() - t0) * 1000, 1)}

    @app.get("/api/v1/security/demo/random")
    def demo_random(_=Depends(guard)):
        return entropy.explain(16)

    @app.get("/api/v1/security/demo/stream")
    def demo_stream(_=Depends(guard)):
        """One real encryption per call (the page asks once a second): a fresh payload, a fresh random IV, so every line differs."""
        plain = f"live-{time.time_ns()}"
        t0 = time.perf_counter()
        token = demo.encrypt(plain.encode())
        ms = (time.perf_counter() - t0) * 1000
        raw = base64.urlsafe_b64decode(token)
        ex = entropy.explain(16)
        return {"at": time.time(), "plaintext": plain, "iv": raw[9:25].hex(), "ciphertext": raw[25:-32].hex(), "hmac": raw[-32:].hex(), "ms": round(ms, 3),
                "os_random": ex["os_random"], "token": ex["result"], "jitter": ex["jitter_now"], "pool_samples": ex["samples_in_pool"]}
