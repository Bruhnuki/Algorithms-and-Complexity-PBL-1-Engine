"""Head admin: makes 6-digit instructor codes (from our own entropy pool) and emails invite links. Opened with the admin key, never with a game account."""
from __future__ import annotations

import hashlib
import hmac
import re

from fastapi import Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from . import entropy
from .account import invite_email
from .security_routes import mask_email

CODE = re.compile(r"^\d{6}$")


class InviteIn(BaseModel):
    email: str | None = Field(default=None, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    days: int = Field(default=7, ge=1, le=30)


class LockIn(BaseModel):
    locked: bool


def invite_hash(M, code: str) -> str:
    return hmac.new(M.PiiCipher.key_bytes, f"invite|{code}".encode(), hashlib.sha256).hexdigest()


def find_invite(db, M, code: str, email: str, t: float):
    """The open invite for this code (and this email, when the invite was sent to one), or None."""
    code = (code or "").strip()
    if not CODE.match(code):
        return None
    row = db.scalar(select(M.InstructorInvite).where(M.InstructorInvite.code_hash == invite_hash(M, code), M.InstructorInvite.used_at.is_(None), M.InstructorInvite.expires_at > t))
    if row and row.email_hash and row.email_hash != M.PiiCipher.blind_index(email):
        return None
    return row


LOCK_TRIES, LOCK_SECONDS = 5, 900   # a short PIN is only safe because wrong guesses are rationed for EVERYONE together


def register(app, *, erase, st, M, ApiError, DbSession, db_dep, mailer, rate, iphash, now):
    wrong: list[float] = []   # when the recent wrong keys were tried, from any address

    def admin(request: Request):
        if not st.admin_key:
            raise ApiError(404, "NOT_FOUND", "the head admin is not switched on (set FIXIT_ADMIN_KEY)")
        t = now()
        rate("admin:" + iphash(request), 60, t)
        wrong[:] = [x for x in wrong if t - x < LOCK_SECONDS]
        if len(wrong) >= LOCK_TRIES:
            raise ApiError(429, "LOCKED_OUT", f"too many wrong admin keys: locked for up to {LOCK_SECONDS // 60} minutes")
        if not hmac.compare_digest(request.headers.get("x-admin-key", "").encode(), st.admin_key.encode()):
            wrong.append(t)
            raise ApiError(401, "UNAUTHENTICATED", f"wrong admin key ({LOCK_TRIES - len(wrong)} tries left)")

    def status(r, t: float) -> str:
        return "used" if r.used_at else "expired" if t > r.expires_at else "open"

    @app.get("/api/v1/admin/invites", dependencies=[Depends(admin)])
    def invites(db: DbSession = Depends(db_dep)):
        t = now()
        rows = db.scalars(select(M.InstructorInvite).order_by(M.InstructorInvite.id.desc()).limit(100)).all()
        return {"invites": [{"id": r.id, "email": mask_email(r.email) if r.email else None, "status": status(r, t), "created_at": r.created_at, "expires_at": r.expires_at, "used_at": r.used_at} for r in rows]}

    @app.post("/api/v1/admin/invites", status_code=201, dependencies=[Depends(admin)])
    def make_invite(body: InviteIn, db: DbSession = Depends(db_dep)):
        t = now()
        while True:   # a code that is already open is never handed out twice
            code = f"{int.from_bytes(entropy.token_bytes(8), 'big') % 1_000_000:06d}"
            if not db.scalar(select(M.InstructorInvite.id).where(M.InstructorInvite.code_hash == invite_hash(M, code), M.InstructorInvite.used_at.is_(None), M.InstructorInvite.expires_at > t)):
                break
        email = body.email.strip().lower() if body.email else None
        row = M.InstructorInvite(code_hash=invite_hash(M, code), email=email, email_hash=M.PiiCipher.blind_index(email) if email else "", created_at=t, expires_at=t + body.days * 86400)
        db.add(row)
        db.commit()
        out = {"id": row.id, "code": code, "email": mask_email(email) if email else None, "expires_at": row.expires_at, "mailed": False}
        if email:
            link = f"{mailer.base}/play/#invite={code}"
            text_, html_ = invite_email(code, link, body.days)
            mailer.send(email, "Fix it with Scrum: your instructor invitation", text_, html_)   # the code stays out of the subject: that line can reach a log
            out["mailed"] = True
        return out

    # ---- accounts: the head admin can lock (the person is signed out and cannot log in), unlock, or delete (erase) a student or instructor account
    def person(db, uid: int):
        u = db.get(M.User, uid)
        if not u or u.role not in ("student", "instructor") or u.email.startswith("erased-"):
            raise ApiError(404, "NOT_FOUND", "no such account")
        return u

    @app.get("/api/v1/admin/accounts", dependencies=[Depends(admin)])
    def accounts(db: DbSession = Depends(db_dep)):
        rows = [{"id": u.id, "name": u.display_name, "email": u.email[:3] + "•••@" + u.email.partition("@")[2], "role": u.role, "locked": bool(u.locked_at), "last_login_at": u.last_login_at}
                for u in db.scalars(select(M.User).where(M.User.role.in_(("student", "instructor")))).all() if not u.email.startswith("erased-")]
        return {"accounts": sorted(rows, key=lambda r: (r["role"], r["name"].lower()))}   # names are encrypted in the database, so sort here

    @app.post("/api/v1/admin/accounts/{uid}/lock", dependencies=[Depends(admin)])
    def lock(uid: int, body: LockIn, db: DbSession = Depends(db_dep)):
        u = person(db, uid)
        u.locked_at = now() if body.locked else None
        if body.locked:
            db.execute(delete(M.Session).where(M.Session.user_id == u.id))   # signs them out at once
        db.commit()
        return {"id": u.id, "locked": bool(u.locked_at)}

    @app.delete("/api/v1/admin/accounts/{uid}", dependencies=[Depends(admin)])
    def delete_account(uid: int, db: DbSession = Depends(db_dep)):
        u = person(db, uid)
        erase(db, u.id)
        db.commit()
        return {"deleted": True}

    @app.delete("/api/v1/admin/invites/{invite_id}", dependencies=[Depends(admin)])
    def drop_invite(invite_id: int, db: DbSession = Depends(db_dep)):
        row = db.get(M.InstructorInvite, invite_id)
        if row:
            db.delete(row)
            db.commit()
        return {"deleted": bool(row)}
    return admin   # the simulation lab (staff server) opens with the same key
