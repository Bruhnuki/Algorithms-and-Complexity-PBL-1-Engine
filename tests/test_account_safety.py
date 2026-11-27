"""Email verification, password reset and change, and the authenticator app (TOTP)."""
import re

from api_helpers import PW, Env
from fixit.api.account import check_totp, totp


def token_from(env, kind):
    return re.search(rf"#{kind}=([\w-]+)", env.app.state.mailer.outbox[-1]["body"]).group(1)


def test_ACC0_totp_matches_the_rfc6238_vector_and_rejects_replay():
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"   # RFC 6238 test key "12345678901234567890"
    assert totp(secret, 1)[-6:] == "287082"   # RFC value 94287082 at T=59
    assert check_totp(secret, "287082", 59, 0) == 1
    assert check_totp(secret, "287082", 59, 1) is None   # the same step is not accepted twice
    assert check_totp(secret, "000000", 59, 0) is None


def otp_from(env):
    return re.search(r"code is (\d{6})", env.app.state.mailer.outbox[-1]["body"]).group(1)


def test_ACC1_the_account_only_works_after_the_emailed_code_is_entered(tmp_path, content):
    env = Env(tmp_path, content, require_verified=True)
    c = env.client()
    r = c.post("/api/v1/auth/register", json={"email": "a@x.com", "password": PW, "display_name": "A"})
    assert r.status_code == 201 and r.json()["otp_required"] is True
    login = lambda pw=PW: c.post("/api/v1/auth/login", json={"email": "a@x.com", "password": pw})
    assert login().status_code == 403 and login().json()["code"] == "EMAIL_NOT_VERIFIED"
    assert login("wrong-password").status_code == 401   # a wrong password never learns the account state
    code = otp_from(env)
    wrong = "000000" if code != "000000" else "111111"
    bad = c.post("/api/v1/auth/verify-otp", json={"email": "a@x.com", "code": wrong})
    assert bad.status_code == 422 and "4 tries left" in bad.json()["detail"]
    assert login().status_code == 403                       # still inactive
    assert c.post("/api/v1/auth/verify-otp", json={"email": "a@x.com", "code": code}).status_code == 200
    assert c.post("/api/v1/auth/verify-otp", json={"email": "a@x.com", "code": code}).status_code == 422   # works once
    assert login().status_code == 200


def test_ACC2_the_code_expires_burns_after_wrong_tries_and_resend_waits(tmp_path, content):
    env = Env(tmp_path, content, require_verified=True)
    c = env.client()
    c.post("/api/v1/auth/register", json={"email": "a@x.com", "password": PW, "display_name": "A"})
    code = otp_from(env)
    assert c.post("/api/v1/auth/resend-verification", json={"email": "a@x.com"}).status_code == 429      # too soon after the first one
    env.clock[0] += 601
    assert c.post("/api/v1/auth/verify-otp", json={"email": "a@x.com", "code": code}).status_code == 422   # expired
    assert c.post("/api/v1/auth/resend-verification", json={"email": "a@x.com"}).status_code == 202
    fresh = otp_from(env)
    wrong = "000000" if fresh != "000000" else "111111"
    for _ in range(5):
        assert c.post("/api/v1/auth/verify-otp", json={"email": "a@x.com", "code": wrong}).status_code == 422
    assert c.post("/api/v1/auth/verify-otp", json={"email": "a@x.com", "code": fresh}).status_code == 422   # five wrong tries destroyed it
    env.clock[0] += 31
    assert c.post("/api/v1/auth/resend-verification", json={"email": "a@x.com"}).status_code == 202
    assert c.post("/api/v1/auth/verify-otp", json={"email": "a@x.com", "code": otp_from(env)}).status_code == 200


def test_ACC3_password_reset_says_so_for_an_unknown_email_is_one_use_and_ends_old_sessions(tmp_path, content):
    env = Env(tmp_path, content)
    old = env.signup("a@x.com")
    n = len(env.app.state.mailer.outbox)
    c = env.client()
    ask = lambda e: c.post("/api/v1/auth/password-reset/request", json={"email": e})
    assert ask("ghost@x.com").status_code == 404 and ask("ghost@x.com").json()["code"] == "NOT_REGISTERED"
    assert ask("a@x.com").status_code == 202
    assert len(env.app.state.mailer.outbox) == n + 1   # only the real account got a mail
    tok = token_from(env, "reset")
    assert c.post("/api/v1/auth/password-reset/confirm", json={"token": tok, "password": "short"}).status_code == 422
    assert c.post("/api/v1/auth/password-reset/confirm", json={"token": tok, "password": "a-brand-new-password"}).status_code == 200
    assert c.post("/api/v1/auth/password-reset/confirm", json={"token": tok, "password": "another-new-password"}).status_code == 400
    assert old.get("/api/v1/me").status_code == 401   # the old session was ended
    assert c.post("/api/v1/auth/login", json={"email": "a@x.com", "password": PW}).status_code == 401
    assert c.post("/api/v1/auth/login", json={"email": "a@x.com", "password": "a-brand-new-password"}).status_code == 200


def test_ACC4_change_password_needs_the_current_one_and_keeps_this_session(tmp_path, content):
    env = Env(tmp_path, content)
    a, other = env.signup("a@x.com"), env.client()
    other.login("a@x.com")
    assert a.post("/api/v1/auth/password", json={"current": "wrong-password", "new": "a-brand-new-password"}).status_code == 401
    assert a.post("/api/v1/auth/password", json={"current": PW, "new": "a-brand-new-password"}).status_code == 200
    assert a.get("/api/v1/me").status_code == 200 and other.get("/api/v1/me").status_code == 401


def test_ACC5_authenticator_app_login_flow(tmp_path, content):
    env = Env(tmp_path, content)
    c = env.signup("a@x.com")
    secret = c.post("/api/v1/auth/mfa/setup").json()["secret"]
    step = lambda: int(env.clock[0] // 30)
    assert c.post("/api/v1/auth/mfa/enable", json={"otp": "000000"}).status_code == 422
    assert c.post("/api/v1/auth/mfa/enable", json={"otp": totp(secret, step())}).status_code == 200
    assert c.get("/api/v1/me").json()["mfa"] is True
    d = env.client()
    login = lambda **kw: d.post("/api/v1/auth/login", json={"email": "a@x.com", "password": PW, **kw})
    assert login().json()["code"] == "MFA_REQUIRED"
    assert login(otp="000000").status_code == 401
    assert login(otp=totp(secret, step())).status_code == 401   # that code was just used to enable MFA
    env.clock[0] += 30
    assert login(otp=totp(secret, step())).status_code == 200
    d.headers["X-CSRF-Token"] = d.post("/api/v1/auth/login", json={"email": "a@x.com", "password": PW, "otp": totp(secret, step() + 1)}).json()["csrf"]
    assert d.post("/api/v1/auth/mfa/disable", json={"otp": totp(secret, step() + 1), "password": PW}).status_code == 422   # replay
    env.clock[0] += 60
    assert d.post("/api/v1/auth/mfa/disable", json={"otp": totp(secret, step()), "password": "wrong-password"}).status_code == 401
    assert d.post("/api/v1/auth/mfa/disable", json={"otp": totp(secret, step()), "password": PW}).status_code == 200
    assert env.client().post("/api/v1/auth/login", json={"email": "a@x.com", "password": PW}).status_code == 200


def test_ACC6_instructors_need_mfa_when_required(tmp_path, content):
    env = Env(tmp_path, content, require_mfa_staff=True)
    i = env.signup("i@x.com", role="instructor")
    assert i.get("/api/v1/me").json()["mfa_required"] is True
    r = i.get("/api/v1/instructor/cohorts/1/runs")
    assert r.status_code == 403 and r.json()["code"] == "MFA_REQUIRED"
    secret = i.post("/api/v1/auth/mfa/setup").json()["secret"]
    assert i.post("/api/v1/auth/mfa/enable", json={"otp": totp(secret, int(env.clock[0] // 30))}).status_code == 200
    assert i.get("/api/v1/instructor/cohorts/1/runs").status_code != 403


def test_ACC7_common_passwords_are_refused(tmp_path, content):
    env = Env(tmp_path, content)
    c = env.client()
    reg = lambda pw, email="stud@x.com": c.post("/api/v1/auth/register", json={"email": email, "password": pw, "display_name": "A"})
    assert reg("password123").status_code == 422
    assert reg("aaaaaaaaaaaa").status_code == 422
    assert reg("my-stud-secret").status_code == 422   # contains the email name
    assert reg("a-fine-long-passphrase").status_code == 201


def test_ACC8_authenticator_secret_is_encrypted_and_recovery_codes_work_once(tmp_path, content):
    import sqlite3
    env = Env(tmp_path, content)
    c = env.signup("a@x.com")
    secret = c.post("/api/v1/auth/mfa/setup").json()["secret"]
    codes = c.post("/api/v1/auth/mfa/enable", json={"otp": totp(secret, int(env.clock[0] // 30))}).json()["recovery_codes"]
    assert len(codes) == 8
    raw = sqlite3.connect(env.db).execute("select totp_secret, totp_recovery from users").fetchone()
    assert secret not in raw[0] and raw[0].startswith("enc:") and codes[0] not in raw[1]   # nothing usable at rest
    d = env.client()
    login = lambda otp: d.post("/api/v1/auth/login", json={"email": "a@x.com", "password": PW, "otp": otp})
    assert login(codes[0]).status_code == 200
    assert login(codes[0]).status_code == 401   # spent
    assert login(codes[1]).status_code == 200


def test_ACC9_export_then_erase(tmp_path, content):
    from api_helpers import new_run
    env = Env(tmp_path, content)
    c = env.signup("a@x.com", name="Real Name")
    new_run(c)
    out = c.get("/api/v1/me/export").json()
    assert out["account"]["email"] == "a@x.com" and len(out["runs"]) == 1 and out["run_events"]
    assert c.post("/api/v1/me/erase", json={"password": "wrong-password"}).status_code == 401
    assert c.post("/api/v1/me/erase", json={"password": PW}).json() == {"erased": True}
    assert c.get("/api/v1/me").status_code == 401   # sessions are gone
    assert env.client().post("/api/v1/auth/login", json={"email": "a@x.com", "password": PW}).status_code == 401
    import sqlite3
    u = sqlite3.connect(env.db).execute("select email, display_name, password_hash from users").fetchone()
    from fixit.store.db import PiiCipher
    assert "a@x.com" not in u[0] and u[0].startswith("pii:") and PiiCipher.unseal(u[1]) == "Erased user"   # still encrypted at rest, and no longer the real name
    assert env.client().post("/api/v1/auth/register", json={"email": "a@x.com", "password": PW, "display_name": "Again"}).status_code == 201   # the address is free again


def test_ACC10_password_length_rules_follow_asvs(tmp_path, content):
    env = Env(tmp_path, content)
    c = env.client()
    reg = lambda pw, n: c.post("/api/v1/auth/register", json={"email": f"u{n}@x.com", "password": pw, "display_name": "A"}).status_code
    assert reg("Zq7-mK2-pL9", 1) == 422                    # 11 characters
    assert reg("Zq7-mK2-pL9v", 2) == 201                   # 12
    assert reg("Zq7-" + "mK2-pL9v" * 8, 3) == 201          # 68: more than 64 is allowed
    assert reg("Zq7-" + "mK2-pL9v" * 16, 4) == 422         # 132: more than 128 is refused


def test_ACC11_predictable_passwords_are_refused():
    from fixit.api.account import weak_password as w
    for bad in ("password123456", "Password!2026!", "abcdefghijklmn", "12345678901234", "qwertyuiop-asdf", "aaaaaaaaaaaaaa", "1q2w3e4r5t6y"):
        assert w(bad, "u@x.com"), bad
    for ok in ("correct-horse-battery", "x7!Kq-92mZ-pL4v", "a-brand-new-password"):
        assert not w(ok, "u@x.com"), ok


def test_ACC12_api_responses_are_never_rendered_as_pages_and_allow_no_other_origin(tmp_path, content):
    c = Env(tmp_path, content).client()
    r = c.get("/api/v1/me")
    assert r.headers["content-disposition"] == 'attachment; filename="api.json"'
    assert r.headers["x-content-type-options"] == "nosniff" and "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert "access-control-allow-origin" not in r.headers
    assert c.options("/api/v1/me", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"}).headers.get("access-control-allow-origin") is None


def test_ACC13_public_server_cookie_docs_and_logs(tmp_path, content, capsys):
    env = Env(tmp_path, content, public=True, secret="s" * 40, instructor_code="i" * 20, dialogue_inline=True)
    c = env.client()
    assert c.get("/docs").status_code == 404 and c.get("/openapi.json").status_code == 404   # the API map is not published
    r = c.post("/api/v1/auth/register", json={"email": "i@x.com", "password": PW, "display_name": "I", "role": "instructor", "instructor_code": "i" * 20})
    assert r.status_code == 201
    assert not re.search(r"code is \d{6}", capsys.readouterr().out)   # a live code is never written to a log
    c.post("/api/v1/auth/verify-otp", json={"email": "i@x.com", "code": otp_from(env)})
    ck = c.post("/api/v1/auth/login", json={"email": "i@x.com", "password": PW}).headers["set-cookie"].lower()
    assert ck.startswith("__host-sid=") and "secure" in ck and "httponly" in ck and "samesite=lax" in ck and "path=/" in ck and "domain" not in ck


def test_ACC14_owner_is_told_when_a_sign_in_factor_changes(tmp_path, content):
    env = Env(tmp_path, content)
    c = env.signup("a@x.com")
    c.post("/api/v1/auth/password", json={"current": PW, "new": "a-brand-new-password"})
    mail = env.app.state.mailer.outbox[-1]
    assert mail["to"] == "a@x.com" and "changed" in mail["subject"] and "http" not in mail["body"]


def test_ACC15_odd_paths_are_404_never_a_server_error_and_csp_has_form_action(tmp_path, content):
    """Found by OWASP ZAP: a malformed path fell through to the static-file handler and ended as a 500 on Windows."""
    c = Env(tmp_path, content).client()
    for p in ("/api/v1/runs/http://x.example/state", "/api/v1/runs/a:b/debrief", "/api/v1/sim/jobs/<p>/export.csv", "/api/v1/runs/www.google.com:80/search?q=ZAP/state"):
        assert c.get(p).status_code in (401, 404), p
    assert "form-action 'self'" in c.get("/api/v1/me").headers["content-security-policy"]


def test_ACC16_mail_really_goes_out_over_smtp(monkeypatch):
    """The SMTP path, tested against a tiny mail server on this PC: the link, subject and recipient arrive."""
    import socketserver
    import threading
    import time

    from fixit.api.account import Mailer

    class Smtp(socketserver.StreamRequestHandler):
        def handle(self):
            w = lambda s: self.wfile.write((s + "\r\n").encode())
            w("220 test")
            for raw in self.rfile:
                cmd = raw.decode().strip().upper()
                if cmd.startswith(("EHLO", "HELO")):
                    w("250 test")
                elif cmd == "DATA":
                    w("354 go")
                    body = []
                    for r in self.rfile:
                        if r.decode().rstrip("\r\n") == ".":
                            break
                        body.append(r.decode().rstrip("\r\n"))
                    self.server.mail.append("\n".join(body))
                    w("250 queued")
                elif cmd == "QUIT":
                    w("221 bye")
                    return
                else:
                    w("250 ok")

    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Smtp)
    srv.mail = []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for k, v in (("SMTP_HOST", "127.0.0.1"), ("SMTP_PORT", str(srv.server_address[1])), ("SMTP_STARTTLS", "0"), ("SMTP_FROM", "game@example.test"), ("FIXIT_BASE_URL", "https://play.example.test")):
        monkeypatch.setenv(k, v)
    m = Mailer(console=False)
    m.send("student@example.test", "Fix it with Scrum: confirm your email", f"Open: {m.link('verify', 'TOKEN123')}")
    for _ in range(50):
        if srv.mail:
            break
        time.sleep(0.1)
    srv.shutdown()
    assert srv.mail, "no mail arrived"
    text = srv.mail[0]
    assert "To: student@example.test" in text and "From: game@example.test" in text and "https://play.example.test/play/#verify=TOKEN123" in text
