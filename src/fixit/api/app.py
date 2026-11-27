"""FastAPI app: auth, runs, commands, instructor read, static front end. The server owns the rules."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import ipaddress
import os
import re
import secrets
import random
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from .vpn_limit import PROBE_CODES, VpnLimiter
from . import entropy
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Body, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from .admin_routes import find_invite
from .account import link_email, notice_email, otp_email, Mailer, Vault, check_totp, weak_password

from ..gateway import context as gctx
from ..gateway import drama
from ..gateway.chat import PLAIN, TAKE_AT, Chat, addressed, item_asked, judge as judge_text
from ..gateway.gateway import Gateway
from ..rules import content as content_mod, reducer
from ..rules.reducer import GameError
from ..store import db as M

TAILNET = ipaddress.ip_network("100.64.0.0/10")
WEB = Path(__file__).resolve().parents[1] / "web"
HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1, type=__import__("argon2").Type.ID)
DUMMY_HASH = HASHER.hash("dummy-password-for-timing")
LOCKED_MSG = "This account was locked by the head admin. Ask your instructor or the head admin to unlock it."
DORMANT = "!dormant"   # stored in place of the password hash once an account was inactive for 180 days (tools/maintain.py retain)
CSP = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"   # form-action does not fall back to default-src (found by OWASP ZAP)


class SafeStatic(StaticFiles):
    """A path the file system rejects (for example http://x on Windows) is a 404, not a 500 with a stack trace in the log (found by OWASP ZAP)."""

    hidden: tuple = ()   # first path segments this server does not serve at all (the staff pages, on the public game server)

    async def get_response(self, path, scope):
        if path.replace("\\", "/").lstrip("./").split("/")[0].lower() in self.hidden:
            raise StarletteHTTPException(status_code=404)
        try:
            return await super().get_response(path, scope)
        except OSError:
            raise StarletteHTTPException(status_code=404) from None


class ApiError(Exception):
    def __init__(self, status: int, code: str, detail: str = ""):
        self.status, self.code, self.detail = status, code, detail


def problem(status: int, code: str, detail: str = "") -> JSONResponse:
    return JSONResponse({"type": f"about:blank#{code}", "title": code.replace("_", " ").title(), "status": status,
                         "code": code, "detail": detail}, status_code=status, media_type="application/problem+json")


class Settings:
    def __init__(self, **kw):
        self.idle_seconds = kw.get("idle_seconds", 30 * 60)
        self.absolute_seconds = kw.get("absolute_seconds", 8 * 3600)
        self.login_per_minute = kw.get("login_per_minute", 5)
        self.instructor_code = kw.get("instructor_code", os.environ.get("INSTRUCTOR_CODE", ""))
        self.admin_key = kw.get("admin_key", os.environ.get("FIXIT_ADMIN_KEY", ""))   # opens the head admin page; empty = the page is off
        self.secret = kw.get("secret", os.environ.get("SESSION_SECRET", "dev-secret-change-me"))
        self.data_key = kw.get("data_key", os.environ.get("FIXIT_DATA_KEY") or self.secret)   # encrypts emails and names; a separate key so every server on one database agrees
        self.password_rules = kw.get("password_rules", os.environ.get("FIXIT_PASSWORD_RULES") == "1")   # also require a lowercase, a capital, a digit and a special character
        self.min_password = 12   # ASVS 2.1.1
        self.dialogue_inline = kw.get("dialogue_inline", False)
        self.debug = kw.get("debug", os.environ.get("FIXIT_DEBUG") == "1")   # developer shortcuts; never on in a class
        self.surface = kw.get("surface", os.environ.get("FIXIT_SURFACE", "all"))   # game = what students reach; staff = the admin and security pages, on a private port; all = both (tests, dev)
        if self.surface not in ("all", "game", "staff"):
            raise ValueError("FIXIT_SURFACE must be game, staff or all")
        self.captcha = kw.get("captcha", os.environ.get("FIXIT_CAPTCHA") == "1")   # a picture test on sign-up and password reset; the public start script switches it on
        self.public = kw.get("public", os.environ.get("FIXIT_PUBLIC") == "1")   # reachable from the internet: see check_public
        self.require_verified = kw.get("require_verified", self.public)   # log in only after the emailed link is opened
        self.require_mfa_staff = kw.get("require_mfa_staff", self.public)   # instructors see transcripts: they need an authenticator app
        self.token_seconds = kw.get("token_seconds", 3600)
        self.otp_seconds = kw.get("otp_seconds", 600)          # a registration code is valid this long
        self.otp_attempts = kw.get("otp_attempts", 5)          # wrong tries before the code is burned
        self.otp_resend_seconds = kw.get("otp_resend_seconds", 30)

    def check_public(self) -> None:
        """A public server refuses to start with a guessable secret, an easy instructor code or the developer shortcuts on."""
        if not self.public:
            return
        bad = [m for ok, m in ((len(self.secret) >= 32 and self.secret != "dev-secret-change-me", "SESSION_SECRET must be a random string of 32+ characters"),
                               (not self.instructor_code or len(self.instructor_code) >= 16, "INSTRUCTOR_CODE must be empty (no instructor sign-up) or 16+ characters"),
                               (not self.admin_key or len(self.admin_key) >= 6, "FIXIT_ADMIN_KEY must be empty (no head admin) or 6+ characters"),
                               (len(self.data_key) >= 32, "FIXIT_DATA_KEY must be 32+ characters"),
                               (not self.debug, "FIXIT_DEBUG must be off")) if not ok]
        if bad:
            raise RuntimeError("FIXIT_PUBLIC=1 is not safe: " + "; ".join(bad))


COMPLAINTS = {   # {what dropped: {level: {teammate: line}}}
    "morale": {35: {"dev1": "Honestly? I'm running out of motivation. Can we talk about how this Sprint is going?",
                    "dev2": "Sorry, I just feel like nothing I do is good enough lately. Could we talk?",
                    "po": "The mood on this team is dropping and it's showing in the work. I need us to talk."},
               20: {"dev1": "I'm close to checking out. If nobody backs us up, I'm done.",
                    "dev2": "I can't do this anymore... I really can't. Please, say something encouraging.",
                    "po": "This is a crisis. The team has lost faith and I can't cover for it. Say something, now."}},
    "sanity": {35: {"dev1": "I'm frayed. Every message lately feels like another hit. Please ease off.",
                    "dev2": "I'm shaking a bit, sorry. I can't think straight when it's like this.",
                    "po": "Tempers are short and nobody's thinking clearly. Let's reset."},
               20: {"dev1": "I can't think. Everything's noise. I need this to stop.",
                    "dev2": "I'm panicking, I can't focus on anything. Please, please be kind.",
                    "po": "We are one bad message from falling apart. Calm down and talk to us properly."}}}


IDLE_LINES = {   # a teammate you leave without work says so, each in their own voice
    "dev1": ["Not that I'm complaining, but I haven't touched a ticket in a while. Am I on this team or just decoration?",
             "You keep doing it all yourself. Fine. I'll just sit here being unproductive.",
             "I'm not doing a good enough job here, am I? Or you'd hand me something."],
    "dev2": ["Um, sorry, I feel like I'm not contributing at all. Did I do something wrong?",
             "I'm so useless to the team right now... you do everything. Maybe you don't trust me?",
             "I feel like I'm not doing a good enough job. Please, can I take something? Anything?"]}
PEER_LINES = {
    "peer_support": {("dev1", "dev2"): "Hey Tobi, you okay? You've been quiet. Tell me what's stuck and I'll look at it with you.",
                     ("dev2", "dev1"): "Ines, I know you're pretending it's fine, but you're doing really well. Want to talk it through?"},
    "peer_drag": {("dev1", "dev2"): "Tobi, I'm done with this. Honestly, nothing we do seems to matter. Don't look at me like that.",
                  ("dev2", "dev1"): "Ines... I just can't do this anymore. Everything we try goes wrong. I'm sorry, I'm sorry."}}


# ---------------------------------------------------------------- request models
class OtpVerifyIn(BaseModel):
    email: str = Field(max_length=254)
    code: str = Field(min_length=1, max_length=12)


class RegisterIn(BaseModel):
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(max_length=128)   # ASVS 2.1.2: 64+ allowed, more than 128 refused
    display_name: str = Field(min_length=1, max_length=80)
    role: str = Field(default="student", pattern="^(student|instructor)$")
    cohort_code: str | None = Field(default=None, max_length=24)
    instructor_code: str | None = Field(default=None, max_length=100)
    captcha: str | None = Field(default=None, max_length=100)
    captcha_answer: str | None = Field(default=None, max_length=12)


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    otp: str | None = Field(default=None, max_length=8)
    captcha: str | None = Field(default=None, max_length=100)
    captcha_answer: str | None = Field(default=None, max_length=12)


class EmailIn(BaseModel):
    email: str = Field(max_length=254)


class TokenIn(BaseModel):
    token: str = Field(max_length=100)


class ResetAskIn(EmailIn):
    captcha: str | None = Field(default=None, max_length=100)
    captcha_answer: str | None = Field(default=None, max_length=12)


class ResetIn(TokenIn):
    password: str = Field(max_length=128)


class PasswordIn(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(max_length=128)


class PasswordOnlyIn(BaseModel):
    password: str = Field(max_length=200)


class OtpIn(BaseModel):
    otp: str = Field(max_length=8)
    password: str | None = Field(default=None, max_length=200)   # needed to turn MFA off


class CommandIn(BaseModel):
    client_seq: int = Field(ge=0)
    type: str = Field(max_length=40)
    payload: dict = Field(default_factory=dict)


class NewRunIn(BaseModel):
    """Experimental branch: Heat modifiers, and the practice sprint used by the tutorial."""
    tutorial: bool = False
    heat: list[str] = Field(default_factory=list, max_length=10)
    project: int = Field(default=1, ge=1, le=3)   # 2 and 3 are the AI-written projects; they unlock after the project before them


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    channel: str = Field(default="team", pattern="^(team|mates)$")   # "mates": you step into what the teammates are saying to each other


class TickIn(BaseModel):
    real_ms: int = Field(ge=0, le=10 ** 9)


def public_event(e: dict) -> dict:
    """Events as the student sees them: a shipped bug or hole is not revealed until Review."""
    if e["type"] == "pushed" and e["result"] in ("buggy", "security_hole"):
        return {**e, "result": "pending", "label": "Pushed"}
    return e


def create_app(db_path: str, content=None, gateway: Gateway | None = None, settings: Settings | None = None,
               now=time.time, seed_fn=None, library=None, ai=None, runsets=None, projects=None) -> FastAPI:
    seed_fn = seed_fn or (lambda: secrets.randbelow(2 ** 31))
    content = content or content_mod.get()
    st = settings or Settings()
    st.check_public()
    M.PiiCipher.configure(st.data_key)   # the key for emails and names in the database
    engine = M.make_engine(db_path)
    migrated = M.encrypt_existing_personal_data(engine, db_path)
    if migrated:
        print(f"encrypted the personal data of {migrated} existing account(s); a copy of the database was saved in the backups folder first")
    off = {"docs_url": None, "redoc_url": None, "openapi_url": None} if st.public else {}   # a public server does not publish its API map
    app = FastAPI(title="Fix it with Scrum", version="1.0.0", **off)
    app.state.engine, app.state.gateway, app.state.settings = engine, gateway, st
    cache: dict[int, dict] = {}
    run_locks: dict[int, threading.Lock] = defaultdict(threading.Lock)
    attempts: dict[str, deque] = defaultdict(deque)
    counters: dict[int, int] = defaultdict(int)
    vpn = VpnLimiter()
    site_limits = os.environ.get("FIXIT_RATE_OFF") != "1"   # only the load tests switch it off: they click faster than any person

    def sha(x: str) -> str:
        return hashlib.sha256(x.encode()).hexdigest()

    def iphash(request: Request) -> str:
        host = request.client.host if request.client else "?"
        if host in ("127.0.0.1", "::1"):   # behind the tunnel on this PC every visitor arrives from loopback: the tunnel names the real visitor
            host = request.headers.get("cf-connecting-ip") or host
        return sha(st.secret + host)[:32]

    def auth_event(db, uid, kind, request, detail=None):
        db.add(M.AuthEvent(user_id=uid, kind=kind, ip_hash=iphash(request), created_at=now(), detail=detail))

    def by_email(db, email: str):
        return db.scalar(select(M.User).where(M.User.email_hash == M.PiiCipher.blind_index(email)))

    def code_hash(uid: int, code: str) -> str:
        return hmac.new(M.PiiCipher.key_bytes, f"otp|{uid}|{code}".encode(), hashlib.sha256).hexdigest()

    def db_dep():
        with DbSession(engine) as db:
            yield db

    SID = "__Host-sid" if st.public else "sid"   # ASVS 3.4.4: the prefix needs Secure, so it is used where https is certain
    sid_of = lambda request: request.cookies.get(SID)
    mailer = app.state.mailer = Mailer(console=not st.public or os.environ.get("FIXIT_MAIL_CONSOLE") == "1")

    def notify(user, what: str) -> None:   # ASVS 2.5.5: tell the owner when a sign-in factor changes
        text_, html_ = notice_email(what, mailer.link("forgot"))   # a link to the sign-in screen, never a live token
        mailer.send(user.email, "Fix it with Scrum: your account changed", text_, html_)
    entropy.start()   # our own timing jitter, mixed with the OS random source for every token
    vault = Vault(st.secret)

    def issue_token(db, user, purpose: str) -> None:
        """Email a one-time link (the older one for the same purpose stops working); only its hash is stored."""
        raw = entropy.token_urlsafe(32)
        db.execute(delete(M.AuthToken).where(M.AuthToken.user_id == user.id, M.AuthToken.purpose == purpose))
        db.add(M.AuthToken(token_hash=sha(raw), user_id=user.id, purpose=purpose, expires_at=now() + st.token_seconds))
        db.commit()
        what = "confirm your email" if purpose == "verify" else "reset your password"
        text_, html_ = link_email(what, mailer.link(purpose, raw), st.token_seconds // 60)
        mailer.send(user.email, f"Fix it with Scrum: {what}", text_, html_)

    def issue_otp(db, user, request, resend=False) -> None:
        """Make a 6-digit code, keep only a keyed hash of it, and email it. The older code stops working."""
        code = f"{int.from_bytes(entropy.token_bytes(8), 'big') % 1_000_000:06d}"
        db.execute(delete(M.EmailOtp).where(M.EmailOtp.user_id == user.id))
        db.add(M.EmailOtp(user_id=user.id, code_hash=code_hash(user.id, code), expires_at=now() + st.otp_seconds, attempts=0, sent_at=now()))
        mail_ok = bool(os.environ.get("SMTP_HOST"))
        auth_event(db, user.id, "otp_resent" if resend else "otp_sent", request,
                   f"6-digit code from OS random + timing jitter; HMAC-SHA256 stored; valid {st.otp_seconds // 60} min; mail via {'SMTP' if mail_ok else 'NOT CONFIGURED (not sent)'}")
        db.commit()
        mailer.send(user.email, "Fix it with Scrum: your verification code",   # the code stays out of the subject: that line can reach a log
                    f"Your verification code is {code}\n\nIt is valid for {st.otp_seconds // 60} minutes and works once. If you did not register, ignore this email.")

    def pending_hash(email_hash: str, code: str) -> str:
        return hmac.new(M.PiiCipher.key_bytes, f"otp|pending|{email_hash}|{code}".encode(), hashlib.sha256).hexdigest()

    def send_pending_code(db, pend, request, resend=False) -> None:
        """A fresh code for a sign-up that is not an account yet. Only a keyed hash of it is kept."""
        code = f"{int.from_bytes(entropy.token_bytes(8), 'big') % 1_000_000:06d}"
        pend.code_hash, pend.expires_at, pend.attempts, pend.sent_at = pending_hash(pend.email_hash, code), now() + st.otp_seconds, 0, now()
        mail_ok = bool(os.environ.get("SMTP_HOST"))
        auth_event(db, None, "otp_resent" if resend else "otp_sent", request,
                   f"6-digit code from OS random + timing jitter; HMAC-SHA256 stored; valid {st.otp_seconds // 60} min; mail via {'SMTP' if mail_ok else 'NOT CONFIGURED (not sent)'}")
        db.commit()
        text_, html_ = otp_email(code, st.otp_seconds // 60)
        mailer.send(pend.email, "Fix it with Scrum: your verification code", text_, html_)   # the code stays out of the subject: that line can reach a log

    def start_pending(db, request, email, body, cohort_id, invite_id=None):
        """Hold the sign-up in its own table. No account exists until the emailed code is entered."""
        old = by_email(db, email)
        if old and old.email_verified_at is not None:
            raise ApiError(409, "EMAIL_TAKEN", "could not register with that email")
        if old:   # an account whose email was never confirmed proves nothing: the new sign-up replaces it (the owner still has to enter the emailed code)
            for model in (M.Session, M.AuthToken, M.EmailOtp):
                db.execute(delete(model).where(model.user_id == old.id))
            old.email, old.display_name, old.email_hash = f"erased-{old.id}@invalid", "Erased user", M.PiiCipher.blind_index(f"erased-{old.id}@invalid")
            old.email_verified_at = now()
            db.flush()
        db.execute(delete(M.PendingRegistration).where(M.PendingRegistration.expires_at < now() - 86400))   # old unfinished sign-ups do not pile up
        eh = M.PiiCipher.blind_index(email)
        old = db.get(M.PendingRegistration, eh)
        if old:
            db.delete(old)
            db.flush()
        pend = M.PendingRegistration(email_hash=eh, email=email, display_name=body.display_name, password_hash=HASHER.hash(body.password), role=body.role, cohort_id=cohort_id, invite_id=invite_id,
                                     code_hash="", expires_at=now(), attempts=0, sent_at=0, created_at=now())
        db.add(pend)
        auth_event(db, None, "register", request, f"role {body.role}: kept as a PENDING sign-up, not an account until the code is entered")
        auth_event(db, None, "pw_hashed", request, f"Argon2id m={HASHER.memory_cost} KiB, t={HASHER.time_cost}, p={HASHER.parallelism}, random 16-byte salt; the password itself is never stored")
        auth_event(db, None, "pii_encrypted", request, "email and name sealed with Fernet (AES-128-CBC + HMAC-SHA256); email lookup uses an HMAC-SHA256 blind index")
        send_pending_code(db, pend, request)
        return {"role": body.role, "pending": True, "otp_required": True, "mail_configured": bool(os.environ.get("SMTP_HOST"))}

    def finish_pending(db, pend, code, request, fail):
        if not pend.code_hash or now() > pend.expires_at:
            if pend.code_hash:
                pend.code_hash = ""
                auth_event(db, None, "otp_expired", request, "the code was entered after its time ran out")
                db.commit()
            raise fail
        pend.attempts += 1
        if not hmac.compare_digest(pend.code_hash, pending_hash(pend.email_hash, code)):
            left = st.otp_attempts - pend.attempts
            if left <= 0:
                pend.code_hash = ""
                auth_event(db, None, "otp_locked", request, f"{st.otp_attempts} wrong codes: the code was destroyed, ask for a new one")
                db.commit()
                raise ApiError(422, "OTP_INVALID", "too many wrong codes: ask for a new one")
            auth_event(db, None, "otp_failed", request, f"wrong code, {left} tries left")
            db.commit()
            raise ApiError(422, "OTP_INVALID", f"that code is not right ({left} tries left)")
        if db.scalar(select(M.User).where(M.User.email_hash == pend.email_hash)):
            db.delete(pend)
            db.commit()
            raise fail
        if pend.invite_id:   # the instructor invite is spent now, and not before the email is proven
            inv = db.get(M.InstructorInvite, pend.invite_id)
            if not inv or inv.used_at or now() > inv.expires_at:
                db.delete(pend)
                db.commit()
                raise ApiError(403, "FORBIDDEN", "that instructor invite was already used or has expired: ask the head admin for a new one")
            inv.used_at = now()
        user = M.User(email=pend.email, email_hash=pend.email_hash, display_name=pend.display_name, password_hash=pend.password_hash, role=pend.role,
                      cohort_id=pend.cohort_id, email_verified_at=now())
        db.add(user)
        db.flush()
        if user.role == "instructor":
            c = M.Cohort(name=f"{user.display_name}'s class", join_code=entropy.token_urlsafe(8)[:10], instructor_id=user.id, active=1, created_at=now())
            db.add(c)
            db.flush()
            user.cohort_id = c.id
        db.delete(pend)
        auth_event(db, user.id, "otp_ok", request, "correct code: the code was deleted (works once)")
        auth_event(db, user.id, "email_verified", request, "the account was created now, and is active")
        db.commit()
        return {"verified": True}

    def take_token(db, raw: str, purpose: str):
        row = db.get(M.AuthToken, sha(raw))
        if not row or row.purpose != purpose or now() > row.expires_at:
            if row:
                db.delete(row)
                db.commit()
            raise ApiError(400, "INVALID_TOKEN", "this link is invalid or has expired")
        db.delete(row)
        return db.get(M.User, row.user_id)

    def set_password(db, user, password: str, keep_sid: str | None = None) -> None:
        if len(password) < st.min_password:
            raise ApiError(422, "VALIDATION_ERROR", f"password must be at least {st.min_password} characters")
        if bad := weak_password(password, user.email, st.password_rules):
            raise ApiError(422, "VALIDATION_ERROR", bad)
        user.password_hash = HASHER.hash(password)
        q = delete(M.Session).where(M.Session.user_id == user.id)   # a stolen session must not survive a password change
        db.execute(q.where(M.Session.id_hash != keep_sid) if keep_sid else q)

    # ------------------------------------------------------------ errors and headers
    @app.exception_handler(ApiError)
    async def _api_error(_, e: ApiError):
        return problem(e.status, e.code, e.detail)

    @app.exception_handler(GameError)
    async def _game_error(_, e: GameError):
        return problem(409, e.code, e.detail)

    from fastapi.exceptions import RequestValidationError

    @app.exception_handler(RequestValidationError)
    async def _validation(_, e):
        return problem(422, "VALIDATION_ERROR", "invalid request body")

    @app.middleware("http")
    async def headers(request: Request, call_next):
        ip, api = (request.client.host if request.client else "?"), request.url.path.startswith("/api/")
        v = vpn.guard(ip, time.time()) if api and site_limits else None
        if v:
            resp = problem(429, "RATE_LIMITED", f"{v['tier']}:{v['reason'] or '-'}:{v['wait']}")   # tier:why:seconds, read by the banner
            resp.headers["Retry-After"] = str(v["wait"])
        else:
            resp = await call_next(request)
            if site_limits and resp.status_code in PROBE_CODES:   # digging: pages or ids that do not exist, over and over (static pages count too)
                vpn.probe(ip, time.time())
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Cache-Control"] = "no-store"
        if request.url.path.startswith("/api/") and "content-disposition" not in resp.headers:
            resp.headers["Content-Disposition"] = 'attachment; filename="api.json"'   # ASVS 14.4.2: an API response is never rendered as a page
        if st.public:
            resp.headers["Strict-Transport-Security"] = "max-age=31536000"   # the tunnel or proxy in front serves https only
        return resp

    # ------------------------------------------------------------ auth dependencies
    def current(request: Request, db: DbSession = Depends(db_dep)):
        token = sid_of(request)
        if not token:
            raise ApiError(401, "UNAUTHENTICATED", "log in first")
        row = db.get(M.Session, sha(token))
        t = now()
        if not row or t > row.expires_at or t - row.last_seen_at > st.idle_seconds:
            if row:
                db.delete(row)
                db.commit()
            raise ApiError(401, "UNAUTHENTICATED", "session expired")
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            hdr = request.headers.get("x-csrf-token", "")
            if not hdr or sha(hdr) != row.csrf_hash:
                raise ApiError(403, "CSRF_FAILED", "missing or wrong CSRF header")
        user = db.get(M.User, row.user_id)
        if user.locked_at:   # locked by the head admin while logged in: the session ends here
            db.delete(row)
            db.commit()
            raise ApiError(403, "ACCOUNT_LOCKED", LOCKED_MSG)
        if t - row.last_seen_at > 60:  # touch at most once a minute: a write per request would serialise all players
            row.last_seen_at = t
            db.commit()
        return user

    def instructor(user=Depends(current)):
        if user.role != "instructor":
            raise ApiError(403, "FORBIDDEN", "instructors only")
        if st.require_mfa_staff and not user.totp_on:
            raise ApiError(403, "MFA_REQUIRED", "turn on the authenticator app before opening student data")
        return user

    # ------------------------------------------------------------ auth routes
    from .captcha import Captcha
    captcha = Captcha(st.secret)

    def need_captcha(body):
        if st.captcha and not captcha.check(body.captcha, body.captcha_answer, now()):
            raise ApiError(422, "CAPTCHA_FAILED", "The letters in the picture were not right. Try the new picture.")

    @app.get("/api/v1/auth/captcha")
    def captcha_new(request: Request):
        if not st.captcha:
            raise ApiError(404, "NOT_FOUND", "no picture test on this server")
        _rate(attempts, "captcha:" + iphash(request), 8, now())
        return captcha.new(now())

    @app.post("/api/v1/auth/register", status_code=201)
    def register(body: RegisterIn, request: Request, db: DbSession = Depends(db_dep)):
        need_captcha(body)
        key = "reg:" + iphash(request)
        _rate(attempts, key, 10, now())
        if len(body.password) < st.min_password:
            raise ApiError(422, "VALIDATION_ERROR", f"password must be at least {st.min_password} characters")
        email = body.email.strip().lower()
        if bad := weak_password(body.password, email, st.password_rules):
            raise ApiError(422, "VALIDATION_ERROR", bad)
        cohort_id, invite = None, None
        if body.role == "instructor":
            code = (body.instructor_code or "").strip()
            if not (st.instructor_code and hmac.compare_digest(code.encode(), st.instructor_code.encode())):   # the old fixed code still works where one is set
                invite = find_invite(db, M, code, email, now())
                if not invite:
                    _rate(attempts, "invitefail", 30, now())   # one shared budget for wrong guesses: 6 digits must not be guessable from many addresses
                    raise ApiError(403, "FORBIDDEN", "instructor sign-up needs a valid instructor code from the head admin")
        elif body.cohort_code and body.cohort_code.strip():
            c = find_class(db, body.cohort_code)
            if not c or not c.active:
                raise ApiError(422, "VALIDATION_ERROR", "that class code was not found or is closed")
            cohort_id = c.id
        if st.require_verified:
            return start_pending(db, request, email, body, cohort_id, invite.id if invite else None)   # no account yet: it is created when the emailed code is entered
        user = M.User(email=email, email_hash=M.PiiCipher.blind_index(email), display_name=body.display_name, password_hash=HASHER.hash(body.password),
                      role=body.role, cohort_id=cohort_id)
        db.add(user)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise ApiError(409, "EMAIL_TAKEN", "could not register with that email") from None
        out = {"id": user.id, "role": user.role}
        if invite:
            invite.used_at = now()
        if body.role == "instructor":
            c = M.Cohort(name=f"{body.display_name}'s class", join_code=entropy.token_urlsafe(8)[:10], instructor_id=user.id, active=1, created_at=now())
            db.add(c)
            db.flush()
            user.cohort_id = c.id
            out.update(cohort_id=c.id, join_code=c.join_code)
        auth_event(db, user.id, "register", request, f"role {body.role}")
        auth_event(db, user.id, "pw_hashed", request, f"Argon2id m={HASHER.memory_cost} KiB, t={HASHER.time_cost}, p={HASHER.parallelism}, random 16-byte salt; the password itself is never stored")
        auth_event(db, user.id, "pii_encrypted", request, "email and name sealed with Fernet (AES-128-CBC + HMAC-SHA256); email lookup uses an HMAC-SHA256 blind index")
        db.commit()
        issue_token(db, user, "verify")
        return out

    @app.post("/api/v1/auth/login")
    def login(body: LoginIn, request: Request, db: DbSession = Depends(db_dep)):
        email = body.email.strip().lower()
        t = now()
        try:
            _rate(attempts, "acct:" + sha(email), st.login_per_minute, t)
            _rate(attempts, "ip:" + iphash(request), st.login_per_minute, t)
        except ApiError:
            auth_event(db, None, "locked_out", request)
            db.commit()
            raise
        need_captcha(body)
        user = by_email(db, email)
        pend = None if user else db.get(M.PendingRegistration, M.PiiCipher.blind_index(email))
        if user and user.password_hash == DORMANT:   # inactive too long: the old password was deleted, only the emailed reset link can set a new one
            try:
                HASHER.verify(DUMMY_HASH, body.password)   # same time as a normal login
            except VerifyMismatchError:
                pass
            auth_event(db, user.id, "login_blocked", request, "password was removed after a long inactive period: a reset is needed")
            db.commit()
            raise ApiError(403, "PASSWORD_EXPIRED", "This account was not used for a long time, so for your safety its password was removed. Use 'Forgot password' to set a new one.")
        try:
            HASHER.verify(user.password_hash if user else (pend.password_hash if pend else DUMMY_HASH), body.password)
            ok = user is not None or pend is not None
        except VerifyMismatchError:
            ok = False
        if not ok:
            auth_event(db, user.id if user else None, "login_fail", request, "wrong password" if user or pend else "no such account (same answer shown)")
            db.commit()
            raise ApiError(401, "INVALID_CREDENTIALS", "Email or password is incorrect")
        if pend:   # right password, but the sign-up has not been confirmed: there is no account to log in to yet
            auth_event(db, None, "login_blocked", request, "password right, but the sign-up is still waiting for its email code")
            db.commit()
            raise ApiError(403, "EMAIL_NOT_VERIFIED", "enter the 6-digit code we emailed you first")
        # the password was right, so these answers reveal nothing to someone who only guessed an email
        if st.require_verified and not user.email_verified_at:
            auth_event(db, user.id, "login_blocked", request, "password right, but the email code was not entered yet")
            db.commit()
            raise ApiError(403, "EMAIL_NOT_VERIFIED", "enter the 6-digit code we emailed you first")
        if user.locked_at:   # only said after the password was right
            auth_event(db, user.id, "login_blocked", request, "the account is locked by the head admin")
            db.commit()
            raise ApiError(403, "ACCOUNT_LOCKED", LOCKED_MSG)
        if user.totp_on:
            if not body.otp:
                raise ApiError(401, "MFA_REQUIRED", "enter the 6-digit code from your authenticator app")
            rec = json.loads(user.totp_recovery or "[]")
            if len(body.otp.strip()) == 8 and sha(body.otp.strip().lower()) in rec:   # a recovery code: works once
                rec.remove(sha(body.otp.strip().lower()))
                user.totp_recovery = json.dumps(rec)
                step = user.totp_last_step
            else:
                step = check_totp(vault.unseal(user.totp_secret), body.otp, t, user.totp_last_step)
            if step is None:
                auth_event(db, user.id, "login_fail", request, "wrong authenticator code")
                db.commit()
                raise ApiError(401, "INVALID_CREDENTIALS", "Email, password or code is incorrect")
            user.totp_last_step = step
        if HASHER.check_needs_rehash(user.password_hash):   # a hash made with older or weaker settings is upgraded now, while the password is in hand
            user.password_hash = HASHER.hash(body.password)
        user.last_login_at = t
        token, csrf = entropy.token_urlsafe(32), entropy.token_urlsafe(24)
        db.add(M.Session(id_hash=sha(token), user_id=user.id, csrf_hash=sha(csrf), created_at=t, last_seen_at=t,
                         expires_at=t + st.absolute_seconds))
        auth_event(db, user.id, "login_ok", request, "password verified (Argon2id)" + ("; authenticator code accepted" if user.totp_on else ""))
        auth_event(db, user.id, "session_issued", request, "256-bit token from OS random + jitter; only its SHA-256 is stored; cookie HttpOnly, SameSite=Lax" + ("; Secure, __Host- prefix" if st.public else ""))
        db.commit()
        resp = JSONResponse({"id": user.id, "role": user.role, "display_name": user.display_name, "csrf": csrf})
        host = request.url.hostname or ""
        try:
            local = host == "localhost" or ipaddress.ip_address(host).is_loopback or ipaddress.ip_address(host) in TAILNET   # loopback, or Tailscale's encrypted tunnel
        except ValueError:
            local = host.endswith(".ts.net")   # a MagicDNS name: same tunnel, and Tailscale HTTPS is served on it
        # a Secure cookie is not sent back over plain http, so on loopback and the tailnet it is left off; any other plain-http host still gets Secure
        resp.set_cookie(SID, token, httponly=True, secure=st.public or request.url.scheme == "https" or not local, samesite="lax", max_age=st.absolute_seconds, path="/")
        return resp

    # ---- email verification, password reset, password change, authenticator app (TOTP)
    @app.post("/api/v1/auth/verify-email")
    def verify_email(body: TokenIn, request: Request, db: DbSession = Depends(db_dep)):
        _rate(attempts, "tok:" + iphash(request), 10, now())
        user = take_token(db, body.token, "verify")
        user.email_verified_at = user.email_verified_at or now()
        auth_event(db, user.id, "email_verified", request)
        db.commit()
        return {"verified": True}

    @app.post("/api/v1/auth/resend-verification", status_code=202)
    def resend_verification(body: EmailIn, request: Request, db: DbSession = Depends(db_dep)):
        _rate(attempts, "mail:" + iphash(request), 5, now())
        pend = db.get(M.PendingRegistration, M.PiiCipher.blind_index(body.email))
        if pend:
            if now() - pend.sent_at < st.otp_resend_seconds:
                raise ApiError(429, "TOO_SOON", f"wait {int(st.otp_resend_seconds - (now() - pend.sent_at)) + 1} seconds before asking for another code")
            send_pending_code(db, pend, request, resend=True)
            return {"ok": True, "mail_configured": bool(os.environ.get("SMTP_HOST"))}
        user = by_email(db, body.email)
        if user and not user.email_verified_at:
            if st.require_verified:
                last = db.get(M.EmailOtp, user.id)
                if last and now() - last.sent_at < st.otp_resend_seconds:
                    raise ApiError(429, "TOO_SOON", f"wait {int(st.otp_resend_seconds - (now() - last.sent_at)) + 1} seconds before asking for another code")
                issue_otp(db, user, request, resend=True)
            else:
                issue_token(db, user, "verify")
        return {"ok": True, "mail_configured": bool(os.environ.get("SMTP_HOST"))}   # the same answer whether or not the email exists

    @app.post("/api/v1/auth/verify-otp")
    def verify_otp(body: OtpVerifyIn, request: Request, db: DbSession = Depends(db_dep)):
        """Activate the account with the emailed code. Wrong tries are counted and the code is burned after a few; an expired code is deleted."""
        _rate(attempts, "otp:" + iphash(request), 10, now())
        fail = ApiError(422, "OTP_INVALID", "that code is not right or has expired")
        pend = db.get(M.PendingRegistration, M.PiiCipher.blind_index(body.email))
        if pend:
            return finish_pending(db, pend, body.code.strip(), request, fail)
        user = by_email(db, body.email)
        row = db.get(M.EmailOtp, user.id) if user else None
        if not user or not row or user.email_verified_at:
            raise fail
        if now() > row.expires_at:
            db.delete(row)
            auth_event(db, user.id, "otp_expired", request, "the code was entered after its time ran out")
            db.commit()
            raise fail
        row.attempts += 1
        if not hmac.compare_digest(row.code_hash, code_hash(user.id, body.code.strip())):
            left = st.otp_attempts - row.attempts
            if left <= 0:
                db.delete(row)
                auth_event(db, user.id, "otp_locked", request, f"{st.otp_attempts} wrong codes: the code was destroyed, ask for a new one")
                db.commit()
                raise ApiError(422, "OTP_INVALID", "too many wrong codes: ask for a new one")
            auth_event(db, user.id, "otp_failed", request, f"wrong code, {left} tries left")
            db.commit()
            raise ApiError(422, "OTP_INVALID", f"that code is not right ({left} tries left)")
        db.delete(row)
        user.email_verified_at = now()
        auth_event(db, user.id, "otp_ok", request, "correct code: the code was deleted (works once)")
        auth_event(db, user.id, "email_verified", request, "account activated")
        db.commit()
        return {"verified": True}

    @app.post("/api/v1/auth/password-reset/request", status_code=202)
    def reset_request(body: ResetAskIn, request: Request, db: DbSession = Depends(db_dep)):
        _rate(attempts, "mail:" + iphash(request), 5, now())
        need_captcha(body)
        user = by_email(db, body.email.strip().lower())
        if not user:   # a deliberate choice for the demo: the player is told. The 5-a-minute limit per address keeps this from being a fast way to list accounts
            raise ApiError(404, "NOT_REGISTERED", "that email is not registered")
        auth_event(db, user.id, "reset_asked", request, "one-time link emailed; only its SHA-256 is stored")
        issue_token(db, user, "reset")
        return {"ok": True}

    @app.post("/api/v1/auth/password-reset/confirm")
    def reset_confirm(body: ResetIn, request: Request, db: DbSession = Depends(db_dep)):
        _rate(attempts, "tok:" + iphash(request), 10, now())
        user = take_token(db, body.token, "reset")
        set_password(db, user, body.password)
        user.email_verified_at = user.email_verified_at or now()   # the link only reached the mailbox owner
        auth_event(db, user.id, "pw_reset", request)
        db.commit()
        notify(user, "password was reset")
        return {"ok": True}

    @app.post("/api/v1/auth/password")
    def change_password(body: PasswordIn, request: Request, user=Depends(current), db: DbSession = Depends(db_dep)):
        _rate(attempts, "acct:" + sha(user.email), st.login_per_minute, now())
        try:
            HASHER.verify(user.password_hash, body.current)
        except VerifyMismatchError:
            raise ApiError(401, "INVALID_CREDENTIALS", "current password is incorrect") from None
        user = db.get(M.User, user.id)
        set_password(db, user, body.new, keep_sid=sha(sid_of(request)))
        auth_event(db, user.id, "pw_changed", request)
        db.commit()
        notify(user, "password was changed")
        return {"ok": True}

    @app.post("/api/v1/auth/mfa/setup")
    def mfa_setup(user=Depends(current), db: DbSession = Depends(db_dep)):
        u = db.get(M.User, user.id)
        if u.totp_on:
            raise ApiError(409, "MFA_ALREADY_ON", "authenticator app is already on")
        secret = base64.b32encode(entropy.token_bytes(20)).decode()
        u.totp_secret = vault.seal(secret)
        db.commit()
        return {"secret": secret, "uri": f"otpauth://totp/Fix%20it%20with%20Scrum:{u.email}?secret={secret}&issuer=Fix%20it%20with%20Scrum"}

    @app.post("/api/v1/auth/mfa/enable")
    def mfa_enable(body: OtpIn, request: Request, user=Depends(current), db: DbSession = Depends(db_dep)):
        _rate(attempts, "acct:" + sha(user.email), st.login_per_minute, now())
        u = db.get(M.User, user.id)
        step = u.totp_secret and check_totp(vault.unseal(u.totp_secret), body.otp, now(), 0)
        if not step:
            raise ApiError(422, "VALIDATION_ERROR", "that code is not right; check the app and try again")
        codes = [entropy.token_hex(4) for _ in range(8)]   # shown once; only their hashes are kept
        u.totp_on, u.totp_last_step, u.totp_recovery = 1, step, json.dumps([sha(c) for c in codes])
        auth_event(db, u.id, "mfa_on", request)
        db.commit()
        notify(u, "authenticator app was turned on")
        return {"mfa": True, "recovery_codes": codes}

    @app.post("/api/v1/auth/mfa/disable")
    def mfa_disable(body: OtpIn, request: Request, user=Depends(current), db: DbSession = Depends(db_dep)):
        _rate(attempts, "acct:" + sha(user.email), st.login_per_minute, now())
        u = db.get(M.User, user.id)
        try:
            HASHER.verify(u.password_hash, body.password or "")
        except VerifyMismatchError:
            raise ApiError(401, "INVALID_CREDENTIALS", "password is incorrect") from None
        step = u.totp_on and check_totp(vault.unseal(u.totp_secret), body.otp, now(), u.totp_last_step)
        if not step:
            raise ApiError(422, "VALIDATION_ERROR", "that code is not right")
        u.totp_on, u.totp_secret, u.totp_recovery = 0, None, None
        auth_event(db, u.id, "mfa_off", request)
        db.commit()
        notify(u, "authenticator app was turned off")
        return {"mfa": False}

    @app.get("/api/v1/auth/csrf")
    def fresh_csrf(request: Request, user=Depends(current), db: DbSession = Depends(db_dep)):
        """After a page refresh the browser still holds the session cookie but has lost the CSRF token: issue a new one for this session."""
        row = db.get(M.Session, sha(sid_of(request)))
        csrf = entropy.token_urlsafe(24)
        row.csrf_hash = sha(csrf)
        db.commit()
        resp = JSONResponse({"csrf": csrf})
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.post("/api/v1/auth/logout")
    def logout(request: Request, user=Depends(current), db: DbSession = Depends(db_dep)):
        row = db.get(M.Session, sha(sid_of(request)))
        if row:
            db.delete(row)
            db.commit()
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(SID, path="/", secure=st.public, httponly=True)
        return resp

    @app.get("/api/v1/me")
    def me(user=Depends(current), db: DbSession = Depends(db_dep)):
        co = db.get(M.Cohort, user.cohort_id) if user.cohort_id and user.role == "student" else None
        return {"id": user.id, "email": user.email, "display_name": user.display_name, "role": user.role,
                "cohort_id": user.cohort_id, "class_name": co.name if co else None, "consented": user.consent_at is not None, "debug": st.debug,
                "mfa": bool(user.totp_on), "mfa_required": st.require_mfa_staff and user.role == "instructor"}

    @app.get("/api/v1/me/export")
    def export_mine(user=Depends(current), db: DbSession = Depends(db_dep)):
        """Data Privacy Act right of access: everything the system holds about this account, as JSON."""
        runs = db.scalars(select(M.Run).where(M.Run.user_id == user.id).order_by(M.Run.id)).all()
        ids = [r.id for r in runs]
        evs = db.scalars(select(M.RunEvent).where(M.RunEvent.run_id.in_(ids)).order_by(M.RunEvent.run_id, M.RunEvent.seq)).all() if ids else []
        lines = db.scalars(select(M.TranscriptLine).where(M.TranscriptLine.run_id.in_(ids)).order_by(M.TranscriptLine.id)).all() if ids else []
        auth = db.scalars(select(M.AuthEvent).where(M.AuthEvent.user_id == user.id).order_by(M.AuthEvent.id)).all()
        resp = JSONResponse({
            "account": {"email": user.email, "display_name": user.display_name, "role": user.role, "consented_at": user.consent_at,
                        "email_verified_at": user.email_verified_at, "mfa": bool(user.totp_on)},
            "runs": [{"id": r.id, "status": r.status, "ending": r.ending} for r in runs],
            "run_events": [{"run_id": e.run_id, "seq": e.seq, "type": e.type, "payload": e.payload} for e in evs],
            "dialogue": [{"run_id": ln.run_id, "speaker": ln.speaker, "text": ln.text, "at": ln.created_at} for ln in lines],
            "account_activity": [{"kind": a.kind, "at": a.created_at} for a in auth]})
        resp.headers["Content-Disposition"] = 'attachment; filename="my-fixit-data.json"'
        return resp

    def erase_user(db, uid: int):
        """Identity, dialogue text, login records and sessions are deleted; the append-only game-move log stays, without a name or email."""
        u = db.get(M.User, uid)
        ids = db.scalars(select(M.Run.id).where(M.Run.user_id == u.id)).all()
        if ids:
            db.execute(delete(M.TranscriptLine).where(M.TranscriptLine.run_id.in_(ids)))
        for model in (M.Session, M.AuthToken, M.AuthEvent):
            db.execute(delete(model).where(model.user_id == u.id))
        db.execute(delete(M.EmailOtp).where(M.EmailOtp.user_id == u.id))
        u.email, u.display_name, u.password_hash = f"erased-{u.id}@invalid", "Erased user", HASHER.hash(entropy.token_urlsafe(32))
        u.email_hash = M.PiiCipher.blind_index(f"erased-{u.id}@invalid")
        u.email_verified_at = u.email_verified_at or now()
        u.cohort_id, u.consent_at, u.totp_on, u.totp_secret, u.totp_recovery = None, None, 0, None, None

    @app.post("/api/v1/me/erase")
    def erase_mine(body: PasswordOnlyIn, request: Request, user=Depends(current), db: DbSession = Depends(db_dep)):
        """Right to erasure. Identity, dialogue text, login records and sessions are deleted. The append-only event log keeps only
        anonymous game moves (it cannot be edited by design) and is no longer linked to a name or an email."""
        _rate(attempts, "acct:" + sha(user.email), st.login_per_minute, now())
        try:
            HASHER.verify(user.password_hash, body.password)
        except VerifyMismatchError:
            raise ApiError(401, "INVALID_CREDENTIALS", "password is incorrect") from None
        erase_user(db, user.id)
        auth_event(db, None, "erased", request)
        db.commit()
        resp = JSONResponse({"erased": True})
        resp.delete_cookie(SID, path="/", secure=st.public, httponly=True)
        return resp

    @app.post("/api/v1/consent")
    def consent(user=Depends(current), db: DbSession = Depends(db_dep)):
        u = db.get(M.User, user.id)
        u.consent_at = u.consent_at or now()
        db.commit()
        return {"consented": True}

    # ------------------------------------------------------------ run helpers
    def load_run(db, run_id: int, user) -> M.Run:
        run = db.get(M.Run, run_id)
        if not run:
            raise ApiError(404, "NOT_FOUND", "no such run")
        if run.user_id != user.id:
            raise ApiError(403, "FORBIDDEN", "not your run")
        return run

    def replay(db, run: M.Run) -> dict:
        s, _ = reducer.start_run(run.seed, content)
        rows = db.scalars(select(M.RunEvent).where(M.RunEvent.run_id == run.id, M.RunEvent.type == "cmd")
                          .order_by(M.RunEvent.seq)).all()
        for r in rows:
            s, _ = reducer.apply(s, r.payload["command"], content)
        return {"state": s, "seq": db.scalar(select(func.coalesce(func.max(M.RunEvent.seq), 0)).where(M.RunEvent.run_id == run.id))}

    def get_cached(db, run: M.Run) -> dict:
        if run.id not in cache:
            cache[run.id] = replay(db, run)
        return cache[run.id]

    def append(db, run_id: int, seq: int, rows: list[tuple]) -> int:
        for typ, t, payload, cseq in rows:
            seq += 1
            db.add(M.RunEvent(run_id=run_id, seq=seq, game_time=t, type=typ, payload=payload, client_seq=cseq))
        return seq

    def dialogue(run_id: int, user_id: int, seq: int, state: dict, events: list[dict]):
        gw = app.state.gateway
        if gw is None or not events:
            return
        reqs = gctx.requests_for(events, state, content, f"u{user_id}", counters[run_id])
        counters[run_id] += len(reqs)
        if not reqs:
            return

        def work():
            for rq in reqs:
                line = gw.generate(rq)
                with DbSession(engine) as d2:
                    d2.add(M.TranscriptLine(run_id=run_id, seq=seq, speaker=rq.teammate_id, text=line.text, source=line.source,
                                            latency_ms=line.latency_ms, tone=line.tone, model=line.model,
                                            prompt_tokens=line.prompt_tokens))
                    d2.commit()
        if st.dialogue_inline:
            work()
        else:
            threading.Thread(target=work, daemon=True).start()

    def pub(run_id: int, state: dict) -> dict:
        """The player's view of the state, plus how the AI is doing on this run's new problems (the roadmap shows it)."""
        out = reducer.public_state(state, content)
        if runsets is not None and (a := runsets.status(run_id)):
            out["ai"] = a
        return out

    fights: set[int] = set()

    def fight_loop(run_id: int):
        """Once a fight starts it keeps going by itself, a line every few seconds, until you settle it or tell them to stop. Every few lines is a round that wears them down."""
        if st.dialogue_inline or run_id in fights:
            return
        fights.add(run_id)

        def loop():
            n = 0
            try:
                while True:
                    time.sleep(3.5 + random.random() * 2.5)
                    with DbSession(engine) as d:
                        run = d.get(M.Run, run_id)
                        if run is None or run.status != "active":
                            return
                        s = get_cached(d, run)["state"]
                        cf = s["x"].get("conflict")
                        if cf is None:
                            return
                        if cf.get("hush", 0) > 0 or cf.get("hearing"):
                            execute(d, run, {"type": "conflict_tick", "payload": {}}, None)   # counts the quiet spell (or the wait for your answer) down
                            continue
                        a, b = cf["a"], cf["b"]
                        last = d.scalars(select(M.TranscriptLine).where(M.TranscriptLine.run_id == run_id).order_by(M.TranscriptLine.id.desc()).limit(8)).all()
                        recent_heated = next((l for l in last if l.tone == "heated"), None)
                        who = (b if recent_heated is not None and recent_heated.speaker == a else a)
                        other = b if who == a else a
                        history = [f"{PLAIN.get(l.speaker, 'Scrum Master (the player)')}: {l.text}" for l in reversed(last)]
                        about = next(x[2] for pr, tps in reducer.TOPICS.items() for x in tps if x[0] == cf["topic"] and set(pr) == {a, b})
                        about += " " + reducer.CAUSES.get(s["x"].get("rel_why", {}).get("|".join(next(q for q in reducer.PAIRS if set(q) == {a, b}))), "")
                        facts = {"morale": s["x"]["mood"][who]["morale"], "sanity": s["x"]["mood"][who]["sanity"]}
                        ln = drama.line(content, ai, chat.model, who, other, cf["topic"], about, cf["round"] * 2 + n, facts, history)
                        now_cf = get_cached(d, run)["state"]["x"].get("conflict")
                        if now_cf is None or now_cf.get("hush", 0) > 0 or now_cf.get("hearing"):
                            continue   # you stepped in while this line was being written: it is stale, drop it
                        d.add(M.TranscriptLine(run_id=run_id, seq=get_cached(d, run)["seq"], speaker=who, text=ln["text"], source=ln["source"], latency_ms=0, tone="heated"))
                        d.commit()
                        n += 1
                        if n % 4 == 0:
                            try:
                                execute(d, run, {"type": "conflict_tick", "payload": {}}, None)
                            except GameError:
                                return
            except Exception:   # noqa: BLE001  (a failed line must never take the server down; the next request restarts the loop)
                pass
            finally:
                fights.discard(run_id)
        threading.Thread(target=loop, daemon=True, name=f"fight-{run_id}").start()

    def argue(run_id: int, seq: int, events: list[dict], state: dict):
        """The team's arguments: each conflict event becomes lines in the chat, written by the AI in the speaker's voice (authored lines if it is off)."""
        wanted = [e for e in events if e["type"] in ("conflict_started", "conflict_round", "conflict_break", "conflict_resolved", "conflict_unmoved", "conflict_dismissed", "team_banter", "conflict_hearing", "conflict_hearing_failed") and e.get("why") != "time"]   # timed rounds already have their lines from the fight loop
        if any(e["type"] == "conflict_started" for e in events):
            fight_loop(run_id)
        if not wanted:
            return

        def work():
            def put(who, text, tone, src, pause=True):
                with DbSession(engine) as d3:   # one line at a time, so they appear in Slackish like a fast, heated back-and-forth
                    d3.add(M.TranscriptLine(run_id=run_id, seq=seq, speaker=who, text=text, source=src, latency_ms=0, tone=tone))
                    d3.commit()
                if pause and not st.dialogue_inline:
                    time.sleep(0.7 + random.random() * 0.9)
            with DbSession(engine) as d2:
                last = d2.scalars(select(M.TranscriptLine).where(M.TranscriptLine.run_id == run_id).order_by(M.TranscriptLine.id.desc()).limit(8)).all()
            history = [f"{PLAIN.get(l.speaker, 'Scrum Master (the player)')}: {l.text}" for l in reversed(last)]
            mood = state["x"]["mood"]
            for e in wanted:
                t = e["type"]
                if t in ("conflict_started", "conflict_round"):
                    a, b = e["a"], e["b"]
                    first = e["speaker"] if t == "conflict_round" else a
                    n = 6 if t == "conflict_started" else 4
                    about = next(x[2] for pr, tps in reducer.TOPICS.items() for x in tps if x[0] == e["topic"] and set(pr) == {a, b})
                    about += " " + reducer.CAUSES.get(state["x"].get("rel_why", {}).get("|".join(next(q for q in reducer.PAIRS if set(q) == {a, b}))), "")
                    for k in range(n):
                        who = first if k % 2 == 0 else (b if first == a else a)
                        other = b if who == a else a
                        facts = {"morale": mood[who]["morale"], "sanity": mood[who]["sanity"]}
                        ln = drama.line(content, ai, chat.model, who, other, e["topic"], about, e.get("round", 0) * 2 + k, facts, history)
                        put(who, ln["text"], "heated", ln["source"])
                        history.append(f"{PLAIN[who]}: {ln['text']}")
                elif t == "conflict_hearing":   # each side says their piece to you, one after the other
                    about = next(x[2] for pr, tps in reducer.TOPICS.items() for x in tps if x[0] == e["topic"] and set(pr) == {e["a"], e["b"]}) if e.get("topic") else ""
                    for who in (e["a"], e["b"]):
                        other = e["b"] if who == e["a"] else e["a"]
                        ln = drama.explain(content, ai, chat.model, who, other, about or "their argument", {"morale": mood[who]["morale"], "sanity": mood[who]["sanity"]}, history)
                        put(who, ln["text"], "talk", ln["source"])
                        history.append(f"{PLAIN[who]}: {ln['text']}")
                elif t == "conflict_hearing_failed":
                    low = e["a"] if e["why"] == "rude" else min((e["a"], e["b"]), key=lambda x: mood[x]["morale"])
                    put(low, drama.UNMOVED[low] if e["why"] == "rude" else "You never answered us. Fine. Back to it, then.", "heated", "fallback")
                elif t == "team_banter":
                    a, b = e["a"], e["b"]
                    for k in range(3):
                        who = a if k % 2 == 0 else b
                        other = b if who == a else a
                        ln = drama.line(content, ai, chat.model, who, other, "", "", k, {"morale": mood[who]["morale"], "sanity": mood[who]["sanity"]}, history, friendly=True)
                        put(who, ln["text"], "banter", ln["source"])
                        history.append(f"{PLAIN[who]}: {ln['text']}")
                elif t == "conflict_break":
                    put(e["dev"], drama.BREAK[e["dev"]], "heated", "fallback")
                elif t == "conflict_resolved":
                    put(e["a"], drama.RESOLVED[e["how"]][e["a"]], "banter", "fallback")
                    put(e["b"], drama.RESOLVED[e["how"]][e["b"]], "banter", "fallback")
                elif t == "conflict_unmoved":
                    low = min((e["a"], e["b"]), key=lambda x: mood[x]["morale"])
                    put(low, drama.UNMOVED[low], "heated", "fallback")
                elif t == "conflict_dismissed":
                    put(e["a"], drama.DISMISSED[e["a"]], "heated", "fallback")
        if st.dialogue_inline:
            work()
        else:
            threading.Thread(target=work, daemon=True, name=f"argue-{run_id}").start()

    def speak_up(run_id: int, seq: int, events: list[dict]):
        """A teammate whose morale or sanity just dropped under a warning level says so in the chat (authored lines: it must not depend on the AI)."""
        lines = []
        for e in events:
            if e["type"] == "mood_low":
                lines.append((e["dev"], COMPLAINTS[e["what"]][e["level"]][e["dev"]], "panicked"))
            elif e["type"] == "feels_idle":
                pool = IDLE_LINES[e["dev"]]
                lines.append((e["dev"], pool[(e["n"] // 2) % len(pool)], "panicked" if e["dev"] == "dev2" else "pushy"))
            elif e["type"] in ("peer_support", "peer_drag"):
                lines.append((e["dev"], PEER_LINES[e["type"]][(e["dev"], e["to"])], "banter" if e["type"] == "peer_support" else "heated"))   # what teammates say to each other lives in their own channel
        if lines:
            with DbSession(engine) as d2:
                for who, text, tone in lines:
                    d2.add(M.TranscriptLine(run_id=run_id, seq=seq, speaker=who, text=text, source="fallback", latency_ms=0, tone=tone))
                d2.commit()

    def execute(db, run: M.Run, command: dict, client_seq: int | None) -> dict:
        with run_locks[run.id]:
            c = get_cached(db, run)
            base, pre, taken = c["state"], [], []
            if runsets is not None and command["type"] != "ai_set":
                taken = runsets.take_pending(run.id)   # problems the AI finished for this run: stored as a command, then used by later Sprints
                if taken:
                    acmd = {"type": "ai_set", "payload": {"ids": taken}}
                    base, aev = reducer.apply(base, acmd, content)
                    pre = [("cmd", base["clock_s"], {"command": acmd, "response": {"events": len(aev)}}, None)]
            try:
                state2, events = reducer.apply(base, command, content)
            except GameError:
                cache.pop(run.id, None)
                if taken:
                    runsets.put_back(run.id, taken)
                raise
            rows = pre + [("cmd", state2["clock_s"], {"command": command, "response": {"events": len(events)}}, client_seq)]
            rows += [(e["type"], e["t"], e, None) for e in events]
            try:
                seq = append(db, run.id, c["seq"], rows)
                if state2["status"] != "active":
                    run.status, run.ending = state2["status"], state2["ending"]
                db.commit()
            except Exception:
                db.rollback()
                cache.pop(run.id, None)
                if taken:
                    runsets.put_back(run.id, taken)
                raise
            c["state"], c["seq"] = state2, seq
        dialogue(run.id, run.user_id, seq, state2, events)
        speak_up(run.id, seq, events)
        argue(run.id, seq, events, state2)
        return {"seq": seq, "events": [public_event(e) for e in events], "state": pub(run.id, state2)}

    # ------------------------------------------------------------ run routes
    def meta_unlocks(db, user) -> list[str]:
        """M16: practices and Heat unlocked by achievements in the student's earlier runs."""
        got: set[str] = set()
        for r in db.scalars(select(M.Run).where(M.Run.user_id == user.id, M.Run.status == "ended")).all():
            try:
                x = get_cached(db, r)["state"].get("x") or {}
            except GameError:
                continue
            got.update(x.get("achievements", []))
        rules = content.balance["experimental"].get("meta_unlocks", {})
        return sorted({u for a in got for u in rules.get(a, [])})

    LEVELS = {1: "Easy", 2: "Medium", 3: "Hard"}

    def project_facts(db, user) -> tuple[set[int], set[str]]:
        """Which projects this player has finished (any ending), and which AI-written projects they have already played."""
        done, played = set(), set()
        for r in db.scalars(select(M.Run).where(M.Run.user_id == user.id)).all():
            try:
                x = get_cached(db, r)["state"].get("x") or {}
            except GameError:   # an old run the current rules can no longer replay: it just does not count
                continue
            if x.get("tutorial"):
                continue
            if x.get("pack"):
                played.add(x["pack"])
            if r.status == "ended":
                done.add(x.get("project_n", 1))
        return done, played

    def project_pack(user, n: int, played: set[str]) -> str | None:
        """The player's own project if the AI has finished it, else a ready-made one from the library that they have not played."""
        own = projects.status(user.id, n) if projects is not None else None
        if own and own["status"] == "ready":
            return own["pack"]   # the player's own project can be played again; only library projects are never dealt twice
        if own and own["status"] == "building" and user.id in projects.excluded:
            return None   # after a debug reset the player waits for their own new project (so its writing can be watched), not for a library one
        if library:
            library.merge_into(content)
        skip = played | (projects.excluded.get(user.id, set()) if projects is not None else set())
        spare = sorted(pid for pid, g in content.packs.items() if g["project_n"] == n and pid not in skip)
        if spare:
            return spare[0]
        again = sorted(pid for pid in played if pid in content.packs and content.packs[pid]["project_n"] == n)
        return again[-1] if again else None   # nothing new to offer: let them play one they have played before

    def project_list(db, user) -> list[dict]:
        done, played = project_facts(db, user)
        themes = lambda g: [g["sprints"][k]["theme"] for k in sorted(g.get("sprints", {}))]   # noqa: E731
        out = [{"n": 1, "level": LEVELS[1], "status": "open", "title": "The Checkout Fix", "themes": themes(content.guide), "ai": None}]
        for n in (2, 3):
            unlocked = (n - 1) in done or st.debug
            own = projects.status(user.id, n) if projects is not None else None
            pack = project_pack(user, n, played)
            title = content.packs[pack]["premise"]["title"] if pack else None
            if not unlocked:
                status = "locked"
            else:
                status = "open" if pack else ("building" if own and own["status"] == "building" else "waiting")
            out.append({"n": n, "level": LEVELS[n], "status": status, "title": title, "themes": themes(content.packs[pack]) if pack else [],
                        "ai": ({"status": own["status"], "made": own["made"], "target": own["target"], "stage": own["stage"]} if own else None)})
        return out

    @app.get("/api/v1/me/projects")
    def my_projects(user=Depends(current), db: DbSession = Depends(db_dep)):
        """Project 1 is always open; Projects 2 and 3 open after the one before is finished, and play once the AI has written them."""
        return {"projects": project_list(db, user), "ai": projects is not None}

    @app.post("/api/v1/debug/projects/reset")
    def reset_projects(user=Depends(current)):
        """Developer shortcut (FIXIT_DEBUG=1): start writing this player's Projects 2 and 3 again, so the progress can be watched."""
        if not st.debug:
            raise ApiError(403, "FORBIDDEN", "debug shortcuts are off (start the server with FIXIT_DEBUG=1)")
        if projects is None:
            raise ApiError(409, "AI_OFF", "the AI is not connected, so no project can be written")
        projects.reset(user.id, seed_fn())
        return {"ok": True}

    @app.post("/api/v1/runs", status_code=201)
    def create_run(body: NewRunIn | None = Body(default=None), user=Depends(current), db: DbSession = Depends(db_dep)):
        if user.role != "student":
            raise ApiError(403, "FORBIDDEN", "only students play")
        if user.consent_at is None:
            raise ApiError(403, "CONSENT_REQUIRED", "accept the consent screen before playing")
        body = body or NewRunIn()
        exp = reducer._exp(content)
        seed = seed_fn()
        project = {"n": 1, "pack": None}
        if body.project > 1 and not body.tutorial:
            done, played = project_facts(db, user)
            if (body.project - 1) not in done and not st.debug:
                raise ApiError(409, "PROJECT_LOCKED", f"finish Project {body.project - 1} first")
            pack = project_pack(user, body.project, played)
            if pack is None:
                if st.debug and projects is not None:
                    projects.enqueue(user.id, seed, levels=(body.project,))   # developer shortcut: start writing one now
                raise ApiError(409, "PROJECT_NOT_READY", "the AI is still writing this project")
            project = {"n": body.project, "pack": pack}
        run = M.Run(user_id=user.id, seed=seed, content_version=content.version,
                    balance_version=content.balance["version"])
        db.add(run)
        db.flush()
        s, events = reducer.start_run(run.seed, content)
        seq = append(db, run.id, 0, [(e["type"], e["t"], e, None) for e in events])
        if exp:   # stored as the run's first command, so replay rebuilds the same run
            if library:
                library.merge_into(content)   # pick up what the background generator added
            cfg = {"type": "configure", "payload": {"unlocks": meta_unlocks(db, user), "heat": body.heat, "tutorial": body.tutorial,
                                                    "lib": library.ids(content) if library else [], "project": project, "redeal": True}}   # frozen here so replay deals the same items
            s, ev2 = reducer.apply(s, cfg, content)
            seq = append(db, run.id, seq, [("cmd", 0.0, {"command": cfg, "response": {"events": len(ev2)}}, None)]
                         + [(e["type"], e["t"], e, None) for e in ev2])
            events += ev2
        db.commit()
        cache[run.id] = {"state": s, "seq": seq}
        if runsets is not None and exp and not body.tutorial:
            runsets.enqueue(run.id, run.seed)   # a new set of problems is written while Sprint 1 is played
        if projects is not None and exp and not body.tutorial and project["n"] == 1:
            projects.enqueue(user.id, run.seed)   # Project 2 and 3 are written for this player while they play Project 1
        dialogue(run.id, user.id, seq, s, events)
        return {"id": run.id, "seq": seq, "state": pub(run.id, s)}

    @app.get("/api/v1/ai/status")
    def ai_status(user=Depends(current)):
        """Is the AI helping right now? The game plays the same either way; this only reports it."""
        if ai is None or library is None:
            return {"enabled": False, "library": {}}
        return {"enabled": True, "circuit_open": ai.circuit_open, "last_error": ai.last_error, "last_ok": ai.last_ok, "library": library.count()}

    @app.get("/api/v1/me/unlocks")
    def my_unlocks(user=Depends(current), db: DbSession = Depends(db_dep)):
        if not reducer._exp(content):
            return {"unlocks": [], "heat": []}
        u = meta_unlocks(db, user)
        return {"unlocks": u, "heat": sorted(content.balance["experimental"]["heat"]["modifiers"]) if "heat" in u else []}

    @app.get("/api/v1/runs/{run_id}/state")
    def get_state(run_id: int, since: int = 0, since_line: int = 0, user=Depends(current), db: DbSession = Depends(db_dep)):
        run = load_run(db, run_id, user)
        c = get_cached(db, run)
        if run.status == "active" and (c["state"].get("x") or {}).get("conflict"):
            fight_loop(run.id)   # a fight that was going when the server restarted picks up again
        evs = db.scalars(select(M.RunEvent).where(M.RunEvent.run_id == run.id, M.RunEvent.seq > since,
                                                  M.RunEvent.type != "cmd").order_by(M.RunEvent.seq)).all()
        lines = db.scalars(select(M.TranscriptLine).where(M.TranscriptLine.run_id == run.id, M.TranscriptLine.id > since_line)
                           .order_by(M.TranscriptLine.id)).all()
        return {"seq": c["seq"], "state": pub(run.id, c["state"]),
                "events": [{"seq": e.seq, **public_event(e.payload)} for e in evs],
                "lines": [{"id": ln.id, "seq": ln.seq, "speaker": ln.speaker, "text": ln.text, "tone": ln.tone, "source": ln.source} for ln in lines]}

    @app.post("/api/v1/runs/{run_id}/commands")
    def post_command(run_id: int, body: CommandIn, user=Depends(current), db: DbSession = Depends(db_dep)):
        run = load_run(db, run_id, user)
        if body.type in reducer.SERVER_ONLY:
            raise ApiError(403, "FORBIDDEN", "this command is issued by the server")
        if body.type == "debug_skip" and not st.debug:
            raise ApiError(403, "FORBIDDEN", "debug shortcuts are off (start the server with FIXIT_DEBUG=1)")
        command = {"type": body.type, "payload": body.payload}
        prior = db.scalar(select(M.RunEvent).where(M.RunEvent.run_id == run.id, M.RunEvent.client_seq == body.client_seq))
        if prior is not None:
            if prior.payload["command"] != command:
                raise ApiError(409, "DUPLICATE_SEQ_MISMATCH", "client_seq was already used for a different command")
            c = get_cached(db, run)
            evs = db.scalars(select(M.RunEvent).where(M.RunEvent.run_id == run.id, M.RunEvent.seq > prior.seq,
                                                      M.RunEvent.type != "cmd").order_by(M.RunEvent.seq)).all()
            nxt = db.scalar(select(func.min(M.RunEvent.seq)).where(M.RunEvent.run_id == run.id, M.RunEvent.seq > prior.seq,
                                                                   M.RunEvent.type == "cmd"))
            evs = [e for e in evs if nxt is None or e.seq < nxt]
            return {"seq": c["seq"], "events": [public_event(e.payload) for e in evs], "state": pub(run.id, c["state"]),
                    "replayed": True}
        return execute(db, run, command, body.client_seq)

    @app.post("/api/v1/runs/{run_id}/tick")
    def post_tick(run_id: int, body: TickIn, user=Depends(current), db: DbSession = Depends(db_dep)):
        run = load_run(db, run_id, user)
        if run.status != "active":
            return {"seq": get_cached(db, run)["seq"], "events": [], "state": pub(run.id, get_cached(db, run)["state"])}
        return execute(db, run, {"type": "tick", "payload": {"real_ms": body.real_ms}}, None)

    @app.get("/api/v1/runs/{run_id}/debrief")
    def get_debrief(run_id: int, user=Depends(current), db: DbSession = Depends(db_dep)):
        run = load_run(db, run_id, user)
        s = get_cached(db, run)["state"]
        if s["status"] != "ended":
            raise ApiError(409, "RUN_ACTIVE", "the run has not ended")
        return reducer.debrief(s, content)

    # ------------------------------------------------------------ team chat (Slackish)
    chat = Chat(content, ai)
    app.state.chat = chat
    last_send: dict[int, tuple[str, float]] = {}

    def chat_work(run_id: int, text: str, targets: list[str], channel: str = "team", hearing_q: str | None = None):
        """Each addressed teammate answers in turn; the game applies the tolerance change and, when asked and earned, the delegation."""
        for dev in targets:
            with DbSession(engine) as d:
                run = d.get(M.Run, run_id)
                if run.status != "active":
                    return
                s = get_cached(d, run)["state"]
                mine = d.scalars(select(M.TranscriptLine).where(M.TranscriptLine.run_id == run_id, M.TranscriptLine.speaker == "you")
                                 .order_by(M.TranscriptLine.id.desc()).limit(5)).all()
                last = d.scalars(select(M.TranscriptLine).where(M.TranscriptLine.run_id == run_id).order_by(M.TranscriptLine.id.desc()).limit(10)).all()
                last = last[next((i for i, l in enumerate(last) if l.speaker == "you"), 0):]   # up to the player's message: replies from this same turn are not shown, so nobody answers a teammate instead of the player
                history = [f"{PLAIN.get(l.speaker, 'Scrum Master (the player)')}: {l.text}" for l in reversed(last)]
                card = item_asked(text, s["pile"], content) if dev != "po" else None
                title = content.tickets[card["ticket"]]["title"] if card else None
                code = [c for c in s["pile"] if c.get("ticket") and c.get("state") in ("pile", "open")]
                mood = {**s["x"]["mood"][dev], "feeling": reducer._g_feeling(s, dev)[0]}
                facts = {"player": (d.get(M.User, run.user_id).display_name or "the Scrum Master"), "stage": s["stage"], "sprint": s["sprint"], "morale": mood["morale"], "sanity": mood["sanity"], "feeling": mood["feeling"], "open_items": [content.tickets[c["ticket"]]["title"] for c in code][:6]}
                forbidden = [o["text"] for c in code for o in content.tickets[c["ticket"]]["options"] if o["effect"] == "correct"]
                rep = chat.reply(dev, text, tolerance=s["x"]["tolerance"][dev], history=history, facts=facts, recent_player=[l.text for l in mine[1:]],
                                 item=title, forbidden=forbidden, seed=run.seed)
                try:
                    delta = chat.allowed_gain((run_id, dev), rep["delta"])
                    morale = chat.allowed_morale((run_id, dev), rep["morale"])
                    cf = s["x"].get("conflict")
                    peace = ((5 if rep["delta"] >= 2 else 3 if rep["delta"] == 1 or rep["morale"] > 0 else 0) - (6 if rep["morale"] < 0 else 0)) if cf and dev in (cf["a"], cf["b"]) else 0
                    execute(d, run, {"type": "chat_effect", "payload": {"dev": dev, "delta": delta, "morale": morale, "sanity": rep["sanity"], "msg": 1, "peace": peace, "calm": bool(rep.get("calm")) or (channel == "mates" and rep["delta"] >= 1 and rep["morale"] >= 0)}}, None)   # stepping into their conversation with something constructive quietens them
                    if rep["intent"] == "agree_help" and card:
                        now_s = get_cached(d, run)["state"]
                        if now_s["x"]["tolerance"][dev] >= TAKE_AT:
                            try:
                                execute(d, run, {"type": "delegate", "payload": {"card_id": card["id"], "to": dev}}, None)
                            except GameError:
                                rep.update(text=f"I can't take \"{title}\" right now. Ask me again while we're working on the items.", intent="none")
                except GameError:
                    return
                d.add(M.TranscriptLine(run_id=run_id, seq=get_cached(d, run)["seq"], speaker=dev, text=rep["text"], source=rep["source"],
                                       latency_ms=rep["latency_ms"], tone="talk" if channel == "mates" else rep["tone"], model=rep.get("model")))   # replies stay in the channel you spoke in
                d.commit()
        if hearing_q:   # your answer to their two sides is judged once their replies are in, so "settled" never appears before they have answered
            with DbSession(engine) as d:
                try:
                    execute(d, d.get(M.Run, run_id), {"type": "hearing_reply", "payload": {"quality": hearing_q}}, None)
                except GameError:
                    pass

    @app.post("/api/v1/runs/{run_id}/chat", status_code=202)
    def post_chat(run_id: int, body: ChatIn, request: Request, user=Depends(current), db: DbSession = Depends(db_dep)):
        run = load_run(db, run_id, user)
        c = get_cached(db, run)
        if run.status != "active" or c["state"].get("guide") is None:
            raise ApiError(409, "CHAT_CLOSED", "the team chat is open while a run is being played")
        text = " ".join(body.text.split())
        if not text:
            raise ApiError(422, "EMPTY_MESSAGE", "write something first")
        if last_send.get(run.id, ("", 0.0))[0] == text and time.time() - last_send[run.id][1] < 4:
            return {"line": None, "to": [], "duplicate": True}   # a double click or a double Enter must not send twice
        v = vpn.check(request.client.host if request.client else "?", user.id, time.time())
        if v["wait"]:
            raise ApiError(429, "AI_RATE_LIMITED", f"{v['tier']}:{v['reason'] or '-'}:{v['wait']}")   # tier:why:seconds, read by the game screen
        last_send[run.id] = (text, time.time())
        _rate(attempts, f"chat:{run.id}", 15, now())
        line = M.TranscriptLine(run_id=run.id, seq=c["seq"], speaker="you", text=text, source="player_m" if body.channel == "mates" else "player", latency_ms=0, tone="mine")
        db.add(line)
        db.commit()
        targets = addressed(text)
        if body.channel == "mates" and not re.search(r"@(ines|tobi|marlo)\b", text, re.I):
            cf = c["state"]["x"].get("conflict")   # stepping in: you are talking to the two who are talking
            if cf:
                targets = [cf["a"], cf["b"]]
            else:
                recent = db.scalars(select(M.TranscriptLine).where(M.TranscriptLine.run_id == run.id, M.TranscriptLine.tone.in_(("heated", "banter", "talk"))).order_by(M.TranscriptLine.id.desc()).limit(8)).all()
                pair = list(dict.fromkeys(l.speaker for l in recent if l.speaker != "you"))[:2]
                targets = pair or targets
        hearing_q = None
        cfh = c["state"]["x"].get("conflict")
        if body.channel == "mates" and cfh and cfh.get("hearing"):
            v = judge_text(text, [])
            hearing_q = "bad" if v.morale < 0 else "good" if v.delta >= 1 and len(text.split()) >= 6 else "meh"
        if st.dialogue_inline:
            chat_work(run.id, text, targets, body.channel, hearing_q)
        else:
            threading.Thread(target=chat_work, args=(run.id, text, targets, body.channel, hearing_q), daemon=True, name=f"chat-{run.id}").start()
        return {"line": {"id": line.id, "seq": line.seq, "speaker": "you", "text": text, "tone": "mine", "source": line.source}, "to": targets}

    # ------------------------------------------------------------ instructor
    def cohort_students(db, cohort_id):
        return db.scalars(select(M.User).where(M.User.cohort_id == cohort_id, M.User.role == "student")).all()

    @app.get("/api/v1/instructor/cohorts/{cohort_id}/runs")
    def cohort_runs(cohort_id: int, user=Depends(instructor), db: DbSession = Depends(db_dep)):
        co = db.get(M.Cohort, cohort_id)
        if not co or co.instructor_id != user.id:
            raise ApiError(403, "FORBIDDEN", "not your cohort")
        out = []
        for stu in cohort_students(db, cohort_id):
            runs = db.scalars(select(M.Run).where(M.Run.user_id == stu.id).order_by(M.Run.id)).all()
            for r in runs:
                s = get_cached(db, r)["state"]
                if (s.get("x") or {}).get("tutorial"):
                    continue   # the practice sprint is not a real run
                out.append({"run_id": r.id, "student": stu.display_name, "status": r.status, "ending": r.ending,
                            "process_score": reducer.process_score(s, content), "process_saturating": reducer.e2.saturating(s["process_log"])["score"], "meters": s["meters"]})
        return {"cohort_id": cohort_id, "runs": out}

    @app.get("/api/v1/instructor/runs/{run_id}/transcript")
    def transcript(run_id: int, user=Depends(instructor), db: DbSession = Depends(db_dep)):
        run = db.get(M.Run, run_id)
        stu = db.get(M.User, run.user_id) if run else None
        co = db.get(M.Cohort, stu.cohort_id) if stu and stu.cohort_id else None
        if not run or not co or co.instructor_id != user.id:
            raise ApiError(403, "FORBIDDEN", "not your cohort")
        evs = db.scalars(select(M.RunEvent).where(M.RunEvent.run_id == run_id, M.RunEvent.type != "cmd").order_by(M.RunEvent.seq)).all()
        lines = db.scalars(select(M.TranscriptLine).where(M.TranscriptLine.run_id == run_id).order_by(M.TranscriptLine.id)).all()
        return {"run_id": run_id, "student": stu.display_name,
                "events": [{"seq": e.seq, **e.payload} for e in evs],
                "lines": [{"seq": ln.seq, "speaker": ln.speaker, "text": ln.text, "source": ln.source,
                           "latency_ms": ln.latency_ms, "model": ln.model, "prompt_tokens": ln.prompt_tokens} for ln in lines]}

    from . import classes
    find_class = classes.register(app, instructor=instructor, current=current, ApiError=ApiError, DbSession=DbSession, db_dep=db_dep, M=M, get_cached=get_cached, content=content,
                                  rate=lambda key, limit, t: _rate(attempts, key, limit, t), iphash=iphash, now=now)
    if st.surface != "game":   # the head admin and the security monitor are not part of the game server the internet reaches
        from . import admin_routes
        admin_key_check = admin_routes.register(app, erase=erase_user, st=st, M=M, ApiError=ApiError, DbSession=DbSession, db_dep=db_dep, mailer=mailer, rate=lambda key, limit, t: _rate(attempts, key, limit, t), iphash=iphash, now=now)
        # the simulation lab belongs to the head admin: staff server only, and it opens with the admin key (when one is set)
        from . import sim_routes

        def sim_guard(request: Request):
            _rate(attempts, "sim:" + iphash(request), 240, now())
            if st.admin_key:
                admin_key_check(request)

        def sim_heavy(request: Request):   # starting a job or calibrating costs real CPU: a few a minute per address
            sim_guard(request)
            _rate(attempts, "simheavy:" + iphash(request), 8, now())

        sim_routes.register(app, guard=sim_guard, heavy=sim_heavy, ApiError=ApiError, content=content, hasher=HASHER, ai_provider=lambda: ai)
        from . import engine_routes

        def engine_guard(request: Request):   # real runs and transcripts: head admin key always, never a game login
            _rate(attempts, "eng:" + iphash(request), 240, now())
            admin_key_check(request)

        engine_routes.register(app, guard=engine_guard, ApiError=ApiError, DbSession=DbSession, db_dep=db_dep, M=M, get_cached=get_cached, content=content)
        from . import security_routes
        security_routes.register(app, st=st, engine=engine, M=M, HASHER=HASHER, rate=lambda key, limit, t: _rate(attempts, key, limit, t), iphash=iphash, now=now)

    # ------------------------------------------------------------ ops
    @app.get("/healthz")
    def healthz():
        """Is the app up, and is the AI connected? (no secrets: just up, down or off)"""
        state = "off" if ai is None else "down" if ai.circuit_open else "up" if ai.last_ok else "unknown"
        return {"ok": True, "ai": state}

    @app.get("/api/v1/model/status")
    def model_status(user=Depends(current)):
        gw = app.state.gateway
        return gw.status() if gw else {"enabled": False, "queue_depth": 0, "last_latency_ms": None, "model": None}

    if WEB.exists():
        web = SafeStatic(directory=WEB, html=True)
        if st.surface == "game":
            web.hidden = ("admin", "security", "sim", "engines")
        app.mount("/", web, name="web")
    return app


def _rate(store: dict, key: str, limit: int, t: float) -> None:
    q = store[key]
    while q and t - q[0] > 60:
        q.popleft()
    if len(q) >= limit:
        raise ApiError(429, "LOCKED_OUT", "too many attempts; wait a minute")
    q.append(t)


def app_from_env() -> FastAPI:
    """uvicorn fixit.api.app:app_from_env --factory"""
    from ..gateway.gateway import HttpModelClient
    staff = os.environ.get("FIXIT_SURFACE") == "staff"   # the staff server only shows data: no AI, no chat model
    url = None if staff else os.environ.get("MODEL_URL")
    if url:
        from ..ai.client import tailnet_check
        try:
            tailnet_check(url)   # the chat model is the same AI PC: only a Tailscale address is accepted
        except ValueError as e:
            print(f"Live chat disabled: {e}")
            url = None
    gw = Gateway(content_mod.get(), HttpModelClient(url, os.environ.get("MODEL_NAME", "model"), token=os.environ.get("MODEL_TOKEN")) if url else None,
                 slots=int(os.environ.get("MODEL_SLOTS", "4")))
    ai = lib = None
    if os.environ.get("FIXIT_AI_URL") and not staff:   # optional: the AI server is never needed to play
        from ..ai.client import AiClient
        from ..ai.generator import Generator
        from ..ai.library import Library
        ai, lib = AiClient.from_env(), Library()
        if ai:
            lib.merge_into(content_mod.get())
            if os.environ.get("FIXIT_AI_GENERATE", "1") == "1":
                threading.Thread(target=Generator(ai, content_mod.get(), lib).run_forever, args=(threading.Event(),), daemon=True, name="ai-generator").start()
    runsets = None
    if ai and lib and os.environ.get("FIXIT_AI_PER_RUN", "1") == "1":
        from ..ai.generator import Generator as _G
        from ..ai.runset import RunSets
        runsets = RunSets(_G(ai, content_mod.get(), lib))   # background priority: live chat lines always go first
    projects = None
    if ai and lib and os.environ.get("FIXIT_AI_PROJECTS", "1") == "1":
        from ..ai.generator import Generator as _G2
        from ..ai.pack import PackBuilder, ProjectJobs
        g2 = _G2(ai, content_mod.get(), lib)   # background priority: chat lines always go first
        projects = ProjectJobs(PackBuilder(g2, lib, content_mod.get()), spare=int(os.environ.get("FIXIT_AI_SPARE_PROJECTS", "2")))
    return create_app(os.environ.get("DB_PATH", "fixit.db"), gateway=gw, library=lib, ai=ai, runsets=runsets, projects=projects)
