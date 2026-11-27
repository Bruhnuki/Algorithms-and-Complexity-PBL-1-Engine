"""Head admin: 6-digit instructor codes and emailed invitations."""
import re

from fastapi.testclient import TestClient

from fixit.api.app import Settings, create_app
from fixit.rules import content as content_mod

KEY = "k" * 24


def make(tmp_path, **kw):
    st = Settings(public=True, secret="s" * 40, admin_key=KEY, login_per_minute=100, dialogue_inline=True, **kw)
    app = create_app(str(tmp_path / "a.db"), content_mod.load(), settings=st)
    return app, TestClient(app, base_url="https://testserver")


def reg(c, email, code):
    return c.post("/api/v1/auth/register", json={"email": email, "password": "a-long-password", "display_name": "T", "role": "instructor", "instructor_code": code})


def finish(app, c, email):
    otp = re.search(r"is (\d{6})", app.state.mailer.outbox[-1]["body"]).group(1)
    return c.post("/api/v1/auth/verify-otp", json={"email": email, "code": otp})


def test_ADM1_the_admin_page_needs_the_key(tmp_path):
    app, c = make(tmp_path)
    assert c.get("/api/v1/admin/invites").status_code == 401
    assert c.get("/api/v1/admin/invites", headers={"X-Admin-Key": "wrong"}).status_code == 401
    assert c.get("/api/v1/admin/invites", headers={"X-Admin-Key": KEY}).status_code == 200
    off = TestClient(create_app(str(tmp_path / "b.db"), content_mod.load(), settings=Settings(secret="s" * 40)))
    assert off.get("/api/v1/admin/invites").status_code == 404                       # no key set: the page is off


def test_ADM2_a_six_digit_code_works_once_and_is_spent_only_after_the_email_is_proven(tmp_path):
    app, c = make(tmp_path)
    h = {"X-Admin-Key": KEY}
    code = c.post("/api/v1/admin/invites", json={}, headers=h).json()["code"]
    assert re.fullmatch(r"\d{6}", code)
    assert code not in c.get("/api/v1/admin/invites", headers=h).text               # the list never shows a code
    assert reg(c, "bad@x.com", "000000" if code != "000000" else "111111").status_code == 403
    assert reg(c, "i@x.com", code).status_code == 201
    assert c.get("/api/v1/admin/invites", headers=h).json()["invites"][0]["status"] == "open"   # pending: not spent yet
    assert finish(app, c, "i@x.com").status_code == 200
    assert c.get("/api/v1/admin/invites", headers=h).json()["invites"][0]["status"] == "used"
    assert reg(c, "j@x.com", code).status_code == 403                                 # works once


def test_ADM3_an_emailed_invite_has_a_link_and_only_works_for_that_address(tmp_path):
    app, c = make(tmp_path)
    h = {"X-Admin-Key": KEY}
    r = c.post("/api/v1/admin/invites", json={"email": "Teach@X.com"}, headers=h).json()
    mail = app.state.mailer.outbox[-1]
    assert mail["to"] == "teach@x.com" and f"#invite={r['code']}" in mail["body"] and r["code"] not in mail["subject"]
    assert reg(c, "other@x.com", r["code"]).status_code == 403
    assert reg(c, "teach@x.com", r["code"]).status_code == 201


def test_ADM4_a_cancelled_invite_stops_working(tmp_path):
    app, c = make(tmp_path)
    h = {"X-Admin-Key": KEY}
    r = c.post("/api/v1/admin/invites", json={}, headers=h).json()
    assert c.delete(f"/api/v1/admin/invites/{r['id']}", headers=h).json()["deleted"] is True
    assert reg(c, "i@x.com", r["code"]).status_code == 403


def test_ADM5_an_unconfirmed_account_does_not_block_a_new_sign_up_with_the_same_email(tmp_path):
    app, c = make(tmp_path)
    from fixit.store.db import User, PiiCipher
    from sqlalchemy.orm import Session as S
    r = lambda: c.post("/api/v1/auth/register", json={"email": "d@x.com", "password": "a-long-password", "display_name": "D"})
    assert r().status_code == 201 and finish(app, c, "d@x.com").status_code == 200   # a confirmed account still blocks
    assert r().status_code == 409
    with S(app.state.engine) as db:
        u = db.scalar(__import__("sqlalchemy").select(User).where(User.email_hash == PiiCipher.blind_index("d@x.com")))
        u.email_verified_at = None
        db.commit()
    assert r().status_code == 201                                                      # unconfirmed: replaced by the new sign-up


def test_ADM6_a_short_pin_locks_everyone_out_after_five_wrong_tries(tmp_path):
    st = Settings(public=True, secret="s" * 40, admin_key="123456", login_per_minute=100, dialogue_inline=True)
    c = TestClient(create_app(str(tmp_path / "a.db"), content_mod.load(), settings=st), base_url="https://testserver")
    for _ in range(5):
        assert c.get("/api/v1/admin/invites", headers={"X-Admin-Key": "000000"}).status_code == 401
    assert c.get("/api/v1/admin/invites", headers={"X-Admin-Key": "123456"}).status_code == 429   # even the right PIN waits


def test_ADM_lock_unlock_and_delete_accounts(tmp_path):
    from fastapi.testclient import TestClient
    from fixit.api.app import Settings, create_app
    from fixit.rules import content as content_mod
    c = TestClient(create_app(str(tmp_path / "a.db"), content_mod.load(), settings=Settings(secret="s" * 40, admin_key="k" * 24, surface="all", dialogue_inline=True, require_verified=False, login_per_minute=100)))
    K = {"X-Admin-Key": "k" * 24}
    uid = c.post("/api/v1/auth/register", json={"email": "stu@x.com", "password": "a-long-password-1", "display_name": "Stu"}).json()["id"]
    assert c.post("/api/v1/auth/login", json={"email": "stu@x.com", "password": "a-long-password-1"}).status_code == 200
    assert [a["role"] for a in c.get("/api/v1/admin/accounts", headers=K).json()["accounts"]] == ["student"]
    assert c.post(f"/api/v1/admin/accounts/{uid}/lock", json={"locked": True}).status_code == 401   # needs the key
    assert c.post(f"/api/v1/admin/accounts/{uid}/lock", json={"locked": True}, headers=K).json()["locked"] is True
    assert c.get("/api/v1/me").status_code == 401                                                      # the open session ended at once
    r = c.post("/api/v1/auth/login", json={"email": "stu@x.com", "password": "a-long-password-1"})
    assert r.status_code == 403 and r.json()["code"] == "ACCOUNT_LOCKED"
    c.post(f"/api/v1/admin/accounts/{uid}/lock", json={"locked": False}, headers=K)
    assert c.post("/api/v1/auth/login", json={"email": "stu@x.com", "password": "a-long-password-1"}).status_code == 200
    assert c.delete(f"/api/v1/admin/accounts/{uid}", headers=K).json()["deleted"] is True
    assert c.get("/api/v1/admin/accounts", headers=K).json()["accounts"] == []
    assert c.post("/api/v1/auth/login", json={"email": "stu@x.com", "password": "a-long-password-1"}).status_code == 401
