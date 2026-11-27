"""The staff pages (head admin, security monitor) live on their own private server, and an account unused for 180 days must reset its password."""
import re

from fastapi.testclient import TestClient

from fixit.api.app import Settings, create_app
from fixit.rules import content as content_mod


def make(tmp_path, surface, **kw):
    st = Settings(secret="s" * 40, admin_key="k" * 24, surface=surface, **kw)
    return TestClient(create_app(str(tmp_path / f"{surface}.db"), content_mod.load(), settings=st))


def test_SRF1_the_game_server_does_not_serve_the_staff_pages_or_their_api(tmp_path):
    game = make(tmp_path, "game")
    for path in ("/admin/", "/admin/page.js", "/security/", "/Security/index.html", "/api/v1/admin/invites", "/api/v1/security/overview"):
        assert game.get(path).status_code == 404, path
    assert game.get("/").status_code == 200 and game.get("/play/").status_code == 200


def test_SRF2_the_staff_server_serves_them(tmp_path):
    staff = make(tmp_path, "staff")
    assert staff.get("/admin/").status_code == 200 and staff.get("/security/").status_code == 200
    assert staff.get("/api/v1/admin/invites", headers={"X-Admin-Key": "k" * 24}).status_code == 200


def test_SRF3_a_bad_surface_is_refused():
    import pytest
    with pytest.raises(ValueError):
        Settings(surface="everything")


def test_SRF4_a_dormant_account_gets_a_clear_message_and_can_reset_its_password(tmp_path):
    c = make(tmp_path, "all", dialogue_inline=True, require_verified=False)
    c.post("/api/v1/auth/register", json={"email": "d@x.com", "password": "a-long-password", "display_name": "D"})
    app = c.app
    from sqlalchemy import text
    with app.state.engine.begin() as e:
        e.execute(text("UPDATE users SET password_hash = '!dormant'"))                # what tools/maintain.py retain does after 180 days
    r = c.post("/api/v1/auth/login", json={"email": "d@x.com", "password": "a-long-password"})
    assert r.status_code == 403 and r.json()["code"] == "PASSWORD_EXPIRED"
    assert c.post("/api/v1/auth/password-reset/request", json={"email": "d@x.com"}).status_code in (200, 202, 204)


def test_CAP1_the_picture_test_must_be_passed_once_for_sign_up_and_reset(tmp_path):
    import base64
    from fixit.api.captcha import Captcha
    c = make(tmp_path, "all", dialogue_inline=True, captcha=True)
    body = lambda t, a: {"email": "c@x.com", "password": "a-long-password", "display_name": "C", "captcha": t, "captcha_answer": a}   # noqa: E731
    r = c.get("/api/v1/auth/captcha").json()
    assert r["image"].startswith("data:image/svg+xml;base64,") and "<svg" in base64.b64decode(r["image"].split(",")[1]).decode()
    assert c.post("/api/v1/auth/register", json=body(None, None)).json()["code"] == "CAPTCHA_FAILED"       # no token at all
    assert c.post("/api/v1/auth/register", json=body(r["token"], "WRONG")).json()["code"] == "CAPTCHA_FAILED"
    assert c.post("/api/v1/auth/password-reset/request", json={"email": "c@x.com"}).json()["code"] == "CAPTCHA_FAILED"
    assert c.post("/api/v1/auth/login", json={"email": "c@x.com", "password": "a-long-password"}).json()["code"] == "CAPTCHA_FAILED"   # log in needs it too


def test_CAP2_the_right_answer_works_once_and_expires():
    from fixit.api.captcha import Captcha
    cp, t = Captcha("s" * 40), 1000.0
    tok, answer = cp.issue(t)
    assert cp.check(tok, answer.lower(), t + 1) is True         # case does not matter
    assert cp.check(tok, answer, t + 2) is False                # the same picture cannot be used twice
    tok2, a2 = cp.issue(t)
    assert cp.check(tok2, "XXXXX" if a2 != "XXXXX" else "YYYYY", t + 1) is False and cp.check(tok2, a2, t + 2) is False   # a wrong guess burns the picture
    tok3, a3 = cp.issue(t)
    assert cp.check(tok3, a3, t + 10_000) is False              # expired
