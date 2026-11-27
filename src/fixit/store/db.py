"""SQLite (WAL) via SQLAlchemy 2. run_events is append-only (enforced by triggers)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import time

from cryptography.fernet import Fernet
from sqlalchemy import JSON, Float, ForeignKey, Integer, String, Text, TypeDecorator, UniqueConstraint, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class PiiCipher:
    """Field encryption for personal data (email, display name). Fernet = AES-128-CBC with a random IV per value, authenticated by HMAC-SHA256.
    The key is derived from SESSION_SECRET and set once by create_app. A value that does not start with 'pii:' is an older plain value: it still reads
    and is encrypted by the startup migration. Writing without a key is refused, so nothing can be stored in the clear by mistake."""
    f: Fernet | None = None
    key_bytes = b""

    @classmethod
    def configure(cls, secret: str) -> None:
        cls.key_bytes = hashlib.sha256(b"pii|" + secret.encode()).digest()
        cls.f = Fernet(base64.urlsafe_b64encode(cls.key_bytes))

    @classmethod
    def seal(cls, plain: str) -> str:
        if cls.f is None:
            raise RuntimeError("the encryption key is not configured")
        return "pii:" + cls.f.encrypt(plain.encode()).decode()

    @classmethod
    def unseal(cls, stored: str) -> str:
        if not stored.startswith("pii:"):
            return stored
        if cls.f is None:
            raise RuntimeError("the encryption key is not configured")
        return cls.f.decrypt(stored[4:].encode()).decode()

    @classmethod
    def blind_index(cls, value: str) -> str:
        """A keyed hash of the email: lets the server find an account by email without a plain or searchable email in the database."""
        return hmac.new(cls.key_bytes, b"email-index|" + value.strip().lower().encode(), hashlib.sha256).hexdigest()


class Encrypted(TypeDecorator):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else PiiCipher.seal(value)

    def process_result_value(self, value, dialect):
        return None if value is None else PiiCipher.unseal(value)


class Cohort(Base):
    __tablename__ = "cohorts"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    join_code: Mapped[str] = mapped_column(String(24), unique=True)
    instructor_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    active: Mapped[int] = mapped_column(Integer, default=1, server_default="1")   # a closed class keeps its students but accepts no new ones
    created_at: Mapped[float | None] = mapped_column(Float, nullable=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(Encrypted, unique=True)   # stored encrypted: see PiiCipher
    email_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)   # keyed hash used to look the account up (unique index made at startup)
    display_name: Mapped[str] = mapped_column(Encrypted)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(12))
    cohort_id: Mapped[int | None] = mapped_column(ForeignKey("cohorts.id"), nullable=True)
    consent_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    email_verified_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    totp_secret: Mapped[str | None] = mapped_column(String(32), nullable=True)
    totp_on: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    totp_last_step: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    totp_recovery: Mapped[str | None] = mapped_column(Text, nullable=True)   # JSON list of SHA-256 hashes of unused recovery codes
    locked_at: Mapped[float | None] = mapped_column(Float, nullable=True)   # set by the head admin: the account cannot log in or use a session until it is cleared
    last_login_at: Mapped[float | None] = mapped_column(Float, default=time.time, nullable=True)   # drives the dormant-account rules in docs/retention-policy.md


class AuthToken(Base):
    """One-time email links: purpose is 'verify' or 'reset'. Only the hash is stored."""
    __tablename__ = "auth_tokens"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    purpose: Mapped[str] = mapped_column(String(10))
    expires_at: Mapped[float] = mapped_column(Float)


class EmailOtp(Base):
    """The one-time code sent at registration. Only a keyed hash of the code is kept; it expires and allows a few tries."""
    __tablename__ = "email_otps"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[float] = mapped_column(Float)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    sent_at: Mapped[float] = mapped_column(Float)


class PendingRegistration(Base):
    """A sign-up waiting for its emailed code. It is NOT an account until the code is entered: login finds no user, and nothing else in the game can see it.
    The email and name are encrypted here too; the password is already an Argon2id hash. An expired row is deleted a day later."""
    __tablename__ = "pending_registrations"
    email_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(Encrypted)
    display_name: Mapped[str] = mapped_column(Encrypted)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(12))
    cohort_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    invite_id: Mapped[int | None] = mapped_column(Integer, nullable=True)   # the head admin's invite an instructor sign-up is using
    code_hash: Mapped[str] = mapped_column(String(64), default="")   # empty once the code is burned or expired
    expires_at: Mapped[float] = mapped_column(Float)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    sent_at: Mapped[float] = mapped_column(Float)
    created_at: Mapped[float] = mapped_column(Float)


class InstructorInvite(Base):
    """A 6-digit instructor code made by the head admin. Only a keyed hash of the code is kept; it works once and expires.
    An invite sent to an email address only works for that address."""
    __tablename__ = "instructor_invites"
    id: Mapped[int] = mapped_column(primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64), index=True)
    email: Mapped[str | None] = mapped_column(Encrypted, nullable=True)
    email_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[float] = mapped_column(Float)
    expires_at: Mapped[float] = mapped_column(Float)
    used_at: Mapped[float | None] = mapped_column(Float, nullable=True)


class Session(Base):
    __tablename__ = "sessions"
    id_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    csrf_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[float] = mapped_column(Float)
    last_seen_at: Mapped[float] = mapped_column(Float)
    expires_at: Mapped[float] = mapped_column(Float)


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    seed: Mapped[int] = mapped_column(Integer)
    content_version: Mapped[str] = mapped_column(String(40))
    balance_version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), default="active")
    ending: Mapped[str | None] = mapped_column(String(20), nullable=True)


class RunEvent(Base):
    __tablename__ = "run_events"
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    game_time: Mapped[float] = mapped_column(Float)
    type: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON)
    client_seq: Mapped[int | None] = mapped_column(Integer, nullable=True)
    __table_args__ = (UniqueConstraint("run_id", "client_seq", name="uq_run_client_seq"),)


class TranscriptLine(Base):
    __tablename__ = "transcript_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    speaker: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(10))
    latency_ms: Mapped[int] = mapped_column(Integer)
    tone: Mapped[str] = mapped_column(String(10), default="calm")
    model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[float | None] = mapped_column(Float, default=time.time, nullable=True)   # for the retention purge


class AuthEvent(Base):
    __tablename__ = "auth_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    kind: Mapped[str] = mapped_column(String(20))
    ip_hash: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[float] = mapped_column(Float)
    detail: Mapped[str | None] = mapped_column(String(200), nullable=True)   # what was done, never a secret or an address


TRIGGERS = ("CREATE TRIGGER IF NOT EXISTS run_events_no_update BEFORE UPDATE ON run_events "
            "BEGIN SELECT RAISE(ABORT, 'run_events is append-only'); END;",
            "CREATE TRIGGER IF NOT EXISTS run_events_no_delete BEFORE DELETE ON run_events "
            "BEGIN SELECT RAISE(ABORT, 'run_events is append-only'); END;")


def make_engine(path: str):
    eng = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False, "timeout": 5})

    @event.listens_for(eng, "connect")
    def _pragmas(conn, _):
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(eng)
    with eng.begin() as c:
        have = {r[1] for r in c.execute(text("PRAGMA table_info(users)"))}   # a pilot database made before these columns existed
        for col, ddl in (("email_verified_at", "FLOAT"), ("totp_secret", "VARCHAR(32)"),
                         ("totp_on", "INTEGER NOT NULL DEFAULT 0"), ("totp_recovery", "TEXT"), ("locked_at", "FLOAT"), ("totp_last_step", "INTEGER NOT NULL DEFAULT 0")):
            if col not in have:
                c.execute(text(f"ALTER TABLE users ADD COLUMN {col} {ddl}"))
        if "last_login_at" not in have:
            c.execute(text("ALTER TABLE users ADD COLUMN last_login_at FLOAT"))
            c.execute(text("UPDATE users SET last_login_at = :t"), {"t": time.time()})   # accounts that already exist start their inactivity clock now
        if "email_hash" not in have:
            c.execute(text("ALTER TABLE users ADD COLUMN email_hash VARCHAR(64)"))
        if "invite_id" not in {r[1] for r in c.execute(text("PRAGMA table_info(pending_registrations)"))}:
            c.execute(text("ALTER TABLE pending_registrations ADD COLUMN invite_id INTEGER"))
        if "detail" not in {r[1] for r in c.execute(text("PRAGMA table_info(auth_events)"))}:
            c.execute(text("ALTER TABLE auth_events ADD COLUMN detail VARCHAR(200)"))
        c.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email_hash ON users(email_hash)"))
        have_c = {r[1] for r in c.execute(text("PRAGMA table_info(cohorts)"))}
        for col, ddl in (("active", "INTEGER NOT NULL DEFAULT 1"), ("created_at", "FLOAT")):
            if col not in have_c:
                c.execute(text(f"ALTER TABLE cohorts ADD COLUMN {col} {ddl}"))
        if "created_at" not in {r[1] for r in c.execute(text("PRAGMA table_info(transcript_lines)"))}:
            c.execute(text("ALTER TABLE transcript_lines ADD COLUMN created_at FLOAT"))
        c.execute(text("UPDATE transcript_lines SET created_at = :t WHERE created_at IS NULL"), {"t": time.time()})   # old lines start their retention clock now
        for t in TRIGGERS:
            c.execute(text(t))
    return eng


def encrypt_existing_personal_data(engine, db_path: str) -> int:
    """Startup migration: encrypt any email or name still stored in the clear and fill the lookup hash. A copy of the database is made first.
    Returns how many accounts were changed."""
    import os
    import sqlite3
    with engine.begin() as c:
        rows = c.execute(text("SELECT id, email, display_name FROM users WHERE email_hash IS NULL OR email NOT LIKE 'pii:%' OR display_name NOT LIKE 'pii:%'")).all()
    if not rows:
        return 0
    if db_path and db_path != ":memory:" and os.path.exists(db_path):
        folder = os.path.join(os.path.dirname(os.path.abspath(db_path)), "backups")
        os.makedirs(folder, exist_ok=True)
        dst = sqlite3.connect(os.path.join(folder, f"pre-encryption-{int(time.time())}.db"))
        src = sqlite3.connect(db_path)
        src.backup(dst)
        src.close(); dst.close()
    with engine.begin() as c:
        for uid, email, name in rows:
            plain_email, plain_name = PiiCipher.unseal(email), PiiCipher.unseal(name)
            c.execute(text("UPDATE users SET email=:e, display_name=:n, email_hash=:h WHERE id=:i"),
                      {"e": PiiCipher.seal(plain_email), "n": PiiCipher.seal(plain_name), "h": PiiCipher.blind_index(plain_email), "i": uid})
    return len(rows)
