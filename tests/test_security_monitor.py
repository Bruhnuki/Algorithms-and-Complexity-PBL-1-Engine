"""Encrypted personal data, the activity log, the database viewer and the encryption demos: all read the real tables and run the real code."""
import re
import sqlite3

import pytest

from fixit.rules import content as content_mod
from api_helpers import PW, Env


@pytest.fixture()
def content():
    return content_mod.get()


def raw(env, sql, *a):
    con = sqlite3.connect(env.db)
    try:
        return con.execute(sql, a).fetchall()
    finally:
        con.close()


def test_SEC1_email_and_name_are_encrypted_in_the_database_but_login_still_works(tmp_path, content):
    env = Env(tmp_path, content)
    env.signup("Ana.Cruz@Example.com", name="Ana Cruz")
    email, name, h, pwh = raw(env, "SELECT email, display_name, email_hash, password_hash FROM users")[0]
    assert email.startswith("pii:") and name.startswith("pii:") and "example" not in email.lower() and "Ana" not in name
    assert len(h) == 64 and pwh.startswith("$argon2id$") and PW not in pwh
    c = env.client()
    assert c.post("/api/v1/auth/login", json={"email": "ana.cruz@example.COM", "password": PW}).status_code == 200      # found through the keyed hash
    assert c.get("/api/v1/me").json()["display_name"] == "Ana Cruz" and c.get("/api/v1/me").json()["email"] == "ana.cruz@example.com"
    assert env.client().post("/api/v1/auth/register", json={"email": "ANA.cruz@example.com", "password": PW, "display_name": "x"}).status_code == 409


def test_SEC2_the_same_text_is_encrypted_differently_each_time(tmp_path, content):
    env = Env(tmp_path, content)
    env.signup("a@x.com", name="Same")
    env.signup("b@x.com", name="Same")
    names = [r[0] for r in raw(env, "SELECT display_name FROM users")]
    assert len(set(names)) == 2                                                 # a random IV per value


def test_SEC3_existing_plain_accounts_are_encrypted_at_startup_after_a_backup(tmp_path, content):
    env = Env(tmp_path, content)
    env.signup("old@x.com", name="Old Timer")
    con = sqlite3.connect(env.db)
    con.execute("UPDATE users SET email='old@x.com', display_name='Old Timer', email_hash=NULL")   # how a pre-encryption database looked
    con.commit()
    con.close()
    env2 = Env(tmp_path, content)                                                  # starting again runs the migration
    email, name, h = raw(env2, "SELECT email, display_name, email_hash FROM users")[0]
    assert email.startswith("pii:") and name.startswith("pii:") and h
    assert list((tmp_path / "backups").glob("pre-encryption-*.db"))
    assert env2.client().post("/api/v1/auth/login", json={"email": "old@x.com", "password": PW}).status_code == 200


def test_SEC4_the_overview_counts_plain_text_from_the_real_tables(tmp_path, content):
    env = Env(tmp_path, content)
    env.signup("a@x.com")
    c = env.client()
    ck = c.get("/api/v1/security/overview").json()["checks"]
    assert ck["accounts"] == 1 and ck["emails_in_plain_text"] == 0 and ck["passwords_not_argon2id"] == 0 and ck["names_in_plain_text"] == 0
    con = sqlite3.connect(env.db)
    con.execute("UPDATE users SET email='plain@x.com'")
    con.commit()
    con.close()
    assert c.get("/api/v1/security/overview").json()["checks"]["emails_in_plain_text"] == 1       # not a fixed answer


def test_SEC5_the_activity_log_records_what_really_happened_and_leaks_no_address(tmp_path, content):
    env = Env(tmp_path, content, require_verified=True)
    c = env.client()
    c.post("/api/v1/auth/register", json={"email": "log@x.com", "password": PW, "display_name": "Secret Name"})
    c.post("/api/v1/auth/login", json={"email": "log@x.com", "password": "wrong-password-here"})
    c.post("/api/v1/auth/verify-otp", json={"email": "log@x.com", "code": "999999"})
    code = re.search(r"code is (\d{6})", env.app.state.mailer.outbox[-1]["body"]).group(1)
    c.post("/api/v1/auth/verify-otp", json={"email": "log@x.com", "code": code})
    c.post("/api/v1/auth/login", json={"email": "log@x.com", "password": PW})
    r = c.get("/api/v1/security/events").json()
    kinds = [e["kind"] for e in r["events"]]
    for k in ("register", "pw_hashed", "pii_encrypted", "otp_sent", "login_fail", "otp_failed", "otp_ok", "email_verified", "login_ok", "session_issued"):
        assert k in kinds, k
    assert "Argon2id" in next(e for e in r["events"] if e["kind"] == "pw_hashed")["detail"]
    body = c.get("/api/v1/security/events").text + c.get("/api/v1/security/db").text + c.get("/api/v1/security/overview").text
    assert "log@x.com" not in body and "Secret Name" not in body and code not in body and PW not in body
    last = r["events"][-1]["id"]
    assert c.get(f"/api/v1/security/events?since={last}").json()["events"] == []                      # live polling: only newer rows
    c.post("/api/v1/auth/login", json={"email": "log@x.com", "password": "nope-nope-nope-nope"})
    assert [e["kind"] for e in c.get(f"/api/v1/security/events?since={last}").json()["events"]] == ["login_fail"]


def test_SEC6_the_database_viewer_shows_the_stored_form_decided_from_the_value(tmp_path, content):
    env = Env(tmp_path, content)
    env.signup("view@x.com", name="Viewer")
    d = env.client().get("/api/v1/security/db").json()
    users = next(t for t in d["tables"] if t["table"] == "users")
    cells = users["latest"][0]["cells"]
    assert cells["email"]["kind"] == "encrypted" and cells["display_name"]["kind"] == "encrypted" and cells["password_hash"]["kind"] == "argon2id"
    assert users["latest"][0]["seen_by_the_app"]["email"] == "v•••@•••.com" and "view@x.com" not in str(d)
    con = sqlite3.connect(env.db)
    con.execute("UPDATE users SET display_name='Viewer'")
    con.commit()
    con.close()
    cells = next(t for t in env.client().get("/api/v1/security/db").json()["tables"] if t["table"] == "users")["latest"][0]["cells"]
    assert cells["display_name"]["kind"] == "plain"                                                    # it would say so if something were in the clear


def test_SEC7_the_demos_run_the_real_ciphers_and_detect_tampering(tmp_path, content):
    c = Env(tmp_path, content).client()
    e = c.post("/api/v1/security/demo/encrypt", json={"text": "hello"}).json()
    assert e["parts"]["version"] == "0x80" and len(e["parts"]["iv_random_16_bytes"]) == 32 and len(e["parts"]["hmac_sha256_tag"]) == 64
    assert c.post("/api/v1/security/demo/encrypt", json={"text": "hello"}).json()["token"] != e["token"]
    assert c.post("/api/v1/security/demo/decrypt", json={"token": e["token"]}).json()["plaintext"] == "hello"
    t = e["token"]
    bad = t[:40] + ("A" if t[40] != "A" else "B") + t[41:]
    assert c.post("/api/v1/security/demo/decrypt", json={"token": bad}).json()["ok"] is False
    h1 = c.post("/api/v1/security/demo/hash", json={"password": "demo-pass"}).json()
    h2 = c.post("/api/v1/security/demo/hash", json={"password": "demo-pass"}).json()
    assert h1["hash"].startswith("$argon2id$") and h1["hash"] != h2["hash"]
    assert c.post("/api/v1/security/demo/verify", json={"password": "demo-pass", "hash": h1["hash"]}).json()["match"] is True
    assert c.post("/api/v1/security/demo/verify", json={"password": "other", "hash": h1["hash"]}).json()["match"] is False
    r = c.get("/api/v1/security/demo/random").json()
    assert len(r["result"]) == 32 and len(r["os_random"]) == 32 and r["counter"] >= 1


def test_SEC8_the_demo_key_cannot_open_real_data(tmp_path, content):
    env = Env(tmp_path, content)
    env.signup("real@x.com")
    stored = raw(env, "SELECT email FROM users")[0][0][4:]                                              # the real ciphertext, without the 'pii:' prefix
    assert env.client().post("/api/v1/security/demo/decrypt", json={"token": stored}).json()["ok"] is False


def test_SEC9_an_older_password_hash_is_upgraded_at_login(tmp_path, content):
    from argon2 import PasswordHasher
    env = Env(tmp_path, content)
    env.signup("up@x.com")
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PW)
    con = sqlite3.connect(env.db)
    con.execute("UPDATE users SET password_hash=?", (weak,))
    con.commit()
    con.close()
    assert env.client().post("/api/v1/auth/login", json={"email": "up@x.com", "password": PW}).status_code == 200
    assert "m=19456,t=2,p=1" in raw(env, "SELECT password_hash FROM users")[0][0]


def test_SEC10_the_live_stream_is_a_new_real_encryption_every_call(tmp_path, content):
    c = Env(tmp_path, content).client()
    a, b = c.get("/api/v1/security/demo/stream").json(), c.get("/api/v1/security/demo/stream").json()
    assert a["iv"] != b["iv"] and a["ciphertext"] != b["ciphertext"] and a["token"] != b["token"] and len(a["hmac"]) == 64


def test_SEC11_the_register_reply_says_when_no_email_can_be_sent(tmp_path, content, monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    env = Env(tmp_path, content, require_verified=True)
    r = env.client().post("/api/v1/auth/register", json={"email": "n@x.com", "password": PW, "display_name": "N"}).json()
    assert r["otp_required"] is True and r["mail_configured"] is False
    assert env.client().get("/api/v1/security/overview").json()["config"]["email_otp"]["mail_configured"] is False


def code_of(env):
    return re.search(r"is (\d{6})", env.app.state.mailer.outbox[-1]["body"]).group(1)


def test_SEC12_no_account_exists_until_the_code_is_entered(tmp_path, content):
    env = Env(tmp_path, content, require_verified=True)
    c = env.client()
    r = c.post("/api/v1/auth/register", json={"email": "later@x.com", "password": PW, "display_name": "Later"})
    assert r.status_code == 201 and r.json()["pending"] is True and "id" not in r.json()
    assert raw(env, "SELECT COUNT(*) FROM users")[0][0] == 0                                   # nothing in the accounts table
    pend = raw(env, "SELECT email, display_name, password_hash FROM pending_registrations")[0]
    assert pend[0].startswith("pii:") and pend[1].startswith("pii:") and pend[2].startswith("$argon2id$")   # held encrypted and hashed
    assert c.post("/api/v1/auth/login", json={"email": "later@x.com", "password": PW}).json()["code"] == "EMAIL_NOT_VERIFIED"
    assert c.post("/api/v1/auth/verify-otp", json={"email": "later@x.com", "code": "000000"}).status_code == 422
    assert raw(env, "SELECT COUNT(*) FROM users")[0][0] == 0                                   # a wrong code creates nothing
    assert c.post("/api/v1/auth/verify-otp", json={"email": "later@x.com", "code": code_of(env)}).status_code == 200
    assert raw(env, "SELECT COUNT(*) FROM users")[0][0] == 1 and raw(env, "SELECT COUNT(*) FROM pending_registrations")[0][0] == 0
    assert c.post("/api/v1/auth/login", json={"email": "later@x.com", "password": PW}).status_code == 200
    assert c.get("/api/v1/me").json()["display_name"] == "Later"


def test_SEC13_registering_again_replaces_the_pending_sign_up_and_an_existing_account_is_refused(tmp_path, content):
    env = Env(tmp_path, content, require_verified=True)
    c = env.client()
    reg = lambda pw: c.post("/api/v1/auth/register", json={"email": "again@x.com", "password": pw, "display_name": "A"})
    reg(PW)
    first = code_of(env)
    reg("another-long-password-1")
    assert raw(env, "SELECT COUNT(*) FROM pending_registrations")[0][0] == 1
    assert c.post("/api/v1/auth/verify-otp", json={"email": "again@x.com", "code": first}).status_code == 422 or first == code_of(env)   # the old code is replaced
    assert c.post("/api/v1/auth/verify-otp", json={"email": "again@x.com", "code": code_of(env)}).status_code == 200
    assert reg(PW).status_code == 409                                                           # now it is a real account


def test_SEC14_an_instructor_and_a_class_code_work_through_a_pending_sign_up(tmp_path, content):
    env = Env(tmp_path, content, require_verified=True)
    c = env.client()
    c.post("/api/v1/auth/register", json={"email": "t@x.com", "password": PW, "display_name": "T", "role": "instructor", "instructor_code": "inst-code"})
    c.post("/api/v1/auth/verify-otp", json={"email": "t@x.com", "code": code_of(env)})
    c.post("/api/v1/auth/login", json={"email": "t@x.com", "password": PW})
    me = c.get("/api/v1/me").json()
    assert me["role"] == "instructor" and me["cohort_id"]


def test_SEC15_the_email_is_a_designed_html_message_with_a_plain_text_fallback(tmp_path, content):
    env = Env(tmp_path, content, require_verified=True)
    env.client().post("/api/v1/auth/register", json={"email": "pretty@x.com", "password": PW, "display_name": "P"})
    m = env.app.state.mailer.outbox[-1]
    code = code_of(env)
    assert "<html" in m["html"] and code in m["html"] and "Fix it with Scrum" in m["html"] and "10 minutes" in m["html"]
    assert code in m["body"] and code not in m["subject"]
    from fixit.api.account import Mailer
    assert Mailer.send.__code__.co_varnames[:5] == ("self", "to", "subject", "body", "html")
