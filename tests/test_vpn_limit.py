from fixit.api.vpn_limit import VpnLimiter


def test_VPN1_listed_address_gets_the_small_budget_and_a_normal_one_does_not(tmp_path):
    f = tmp_path / "vpn.txt"; f.write_text("# vpn\n203.0.113.0/24\n")
    v = VpnLimiter(str(f))
    assert [v.check("203.0.113.9", 1, 0)["wait"] for _ in range(4)] == [0, 0, 0, 0]
    r = v.check("203.0.113.9", 1, 1)
    assert r["tier"] == "vpn" and r["reason"] == "listed" and r["wait"] > 0
    assert all(VpnLimiter("").check("198.51.100.1", 2, i)["wait"] == 0 for i in range(10))   # normal: 15/min allowed


def test_VPN2_shared_address_and_hopping_are_flagged():
    v = VpnLimiter("")
    for u in range(4):
        r = v.check("198.51.100.7", u, 0)
    assert r["reason"] == "shared"
    h = VpnLimiter("")
    for i in range(3):
        r = h.check(f"192.0.2.{i}", 9, i)
    assert r["reason"] == "hopping"


def test_VPN3_the_wait_ends():
    v = VpnLimiter("")
    for u in range(4):
        v.check("198.51.100.7", u, 0)
    for i in range(4):
        v.check("198.51.100.7", 0, 1)
    assert v.check("198.51.100.7", 0, 2)["wait"] > 0
    assert v.check("198.51.100.7", 0, 4000)["wait"] == 0


def test_VPN4_spam_clicks_and_digging_are_blocked_for_a_normal_address_too():
    v = VpnLimiter("")
    assert all(v.guard("198.51.100.1", i * 0.01) is None for i in range(60))      # 60 in 5 s is allowed
    r = v.guard("198.51.100.1", 1.0)
    assert r["tier"] == "normal" and r["reason"] == "burst" and r["wait"] == 30
    assert v.guard("198.51.100.1", 10)["reason"] == "burst"                          # still blocked
    assert v.guard("198.51.100.1", 40) is None                                       # penalty over
    d = VpnLimiter("")
    assert all(d.probe("203.0.113.5", i) is None for i in range(25))
    assert d.probe("203.0.113.5", 26)["reason"] == "probing"


def test_VPN5_the_site_answers_429_with_the_banner_detail(tmp_path, monkeypatch):
    monkeypatch.delenv("FIXIT_RATE_OFF")
    from fastapi.testclient import TestClient
    from fixit.api.app import Settings, create_app
    from fixit.rules import content as content_mod
    c = TestClient(create_app(str(tmp_path / "a.db"), content_mod.load(), settings=Settings(secret="s" * 40, login_per_minute=100, dialogue_inline=True)))
    codes = [c.get("/api/v1/nope").status_code for _ in range(30)]
    assert codes[0] == 404 and 429 in codes
    r = c.get("/api/v1/me")
    assert r.status_code == 429 and r.json()["code"] == "RATE_LIMITED" and r.json()["detail"].startswith("normal:probing:")
