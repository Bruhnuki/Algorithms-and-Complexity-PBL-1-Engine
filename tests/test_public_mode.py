"""Public mode (FIXIT_PUBLIC=1): the server refuses weak settings, and strangers cannot register without a class code."""
import pytest
from fastapi.testclient import TestClient

from fixit.api.app import Settings, create_app
from fixit.rules import content as content_mod

STRONG = dict(public=True, secret="s" * 40, instructor_code="i" * 20, login_per_minute=100, dialogue_inline=True)


def test_PUB1_a_public_server_will_not_start_with_weak_settings():
    for weak in ({"secret": "dev-secret-change-me"}, {"instructor_code": "dev-instructor"}, {"debug": True}):
        with pytest.raises(RuntimeError):
            Settings(**{**STRONG, **weak}).check_public()
    Settings(**STRONG).check_public()
    Settings(**{**STRONG, "instructor_code": ""}).check_public()   # no instructor sign-up at all is fine


def test_PUB2_the_class_code_is_optional_but_must_be_right_and_instructors_need_the_long_code(tmp_path):
    app = create_app(str(tmp_path / "a.db"), content_mod.load(), settings=Settings(**STRONG))
    c = TestClient(app, base_url="https://testserver")
    reg = lambda **kw: c.post("/api/v1/auth/register", json={"password": "a-long-password", "display_name": "x", **kw})
    assert c.get("/api/v1/me").headers["strict-transport-security"].startswith("max-age=")   # a public site is https-only
    assert reg(email="s0@x.com").status_code == 201                                    # a class code is optional: join one later
    assert reg(email="i0@x.com", role="instructor", instructor_code="short").status_code == 403
    ins = reg(email="i1@x.com", role="instructor", instructor_code=STRONG["instructor_code"])
    assert ins.status_code == 201 and ins.json()["pending"] is True                    # not an instructor yet: the emailed code comes first
    import re
    import sqlite3
    code = re.search(r"is (\d{6})", app.state.mailer.outbox[-1]["body"]).group(1)
    assert c.post("/api/v1/auth/verify-otp", json={"email": "i1@x.com", "code": code}).status_code == 200
    join = sqlite3.connect(str(tmp_path / "a.db")).execute("SELECT join_code FROM cohorts").fetchone()[0]
    assert reg(email="s1@x.com", cohort_code="nope").status_code == 422                # unknown class code
    assert reg(email="s2@x.com", cohort_code=join.lower()).status_code == 201          # not case sensitive
