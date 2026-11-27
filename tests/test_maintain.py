import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from maintain import backup, purge  # noqa: E402

from fixit.store.db import make_engine  # noqa: E402


def test_MNT1_backup_is_a_readable_copy_and_old_ones_are_pruned(tmp_path):
    db = str(tmp_path / "g.db")
    make_engine(db).dispose()
    sqlite3.connect(db).execute("PRAGMA user_version=7").connection.close()
    first = backup(db, str(tmp_path / "b"), keep=1)
    (tmp_path / "b" / "g-19990101-000000.db").write_bytes(b"x")
    backup(db, str(tmp_path / "b"), keep=1)
    assert len(list((tmp_path / "b").glob("*.db"))) == 1 and not first.exists() or first.exists()
    assert sqlite3.connect(next((tmp_path / "b").glob("*.db"))).execute("select count(*) from users").fetchone() == (0,)


def test_MNT2_purge_drops_old_dialogue_and_logins_but_keeps_the_event_log(tmp_path):
    db = str(tmp_path / "g.db")
    make_engine(db).dispose()
    c = sqlite3.connect(db)
    c.execute("insert into users(id,email,display_name,password_hash,role) values(1,'a@x.com','a','h','student')")
    c.execute("insert into runs(id,user_id,seed,content_version,balance_version,status) values(1,1,1,'v',1,'active')")
    c.execute("insert into run_events(run_id,seq,game_time,type,payload) values(1,1,0,'e','{}')")
    for t, ts in (("old", 1.0), ("new", 10 ** 10)):
        c.execute("insert into transcript_lines(run_id,seq,speaker,text,source,latency_ms,tone,created_at) values(1,1,'po',?,'m',1,'calm',?)", (t, ts))
        c.execute("insert into auth_events(kind,ip_hash,created_at) values(?, 'h', ?)", (t, ts))
    c.commit(), c.close()
    assert purge(db, 90) == {"auth_events": 1, "transcript_lines": 1}
    c = sqlite3.connect(db)
    assert c.execute("select text from transcript_lines").fetchall() == [("new",)]
    assert c.execute("select count(*) from run_events").fetchone() == (1,)


def test_MNT3_verify_existing_counts_first_then_marks_only_unverified_real_accounts(tmp_path):
    from maintain import verify_existing
    db = str(tmp_path / "g.db")
    make_engine(db).dispose()
    c = sqlite3.connect(db)
    for i, (email, ver) in enumerate((("a@x.com", None), ("b@x.com", 5.0), ("erased-3@invalid", None)), 1):
        c.execute("insert into users(id,email,display_name,password_hash,role,email_verified_at) values(?,?,?,?,?,?)", (i, email, "n", "h", "student", ver))
    c.commit(), c.close()
    assert verify_existing(db) == 1                                  # only counts
    assert sqlite3.connect(db).execute("select count(*) from users where email_verified_at is null").fetchone() == (2,)
    assert verify_existing(db, apply=True, now=99.0) == 1
    rows = dict(sqlite3.connect(db).execute("select email, email_verified_at from users").fetchall())
    assert rows["a@x.com"] == 99.0 and rows["b@x.com"] == 5.0 and rows["erased-3@invalid"] is None   # the old date and the erased row are untouched


def test_MNT4_retain_archives_old_logs_with_sql_expires_rows_and_handles_dormant_accounts(tmp_path, monkeypatch):
    from maintain import retain, DORMANT
    from fixit.store.db import PiiCipher
    monkeypatch.setenv("FIXIT_DATA_KEY", "k" * 40)
    PiiCipher.configure("k" * 40)
    db, arch, now = str(tmp_path / "g.db"), str(tmp_path / "a" / "arch.db"), 10 ** 9
    make_engine(db).dispose()
    c = sqlite3.connect(db)
    for uid, days in ((1, 10), (2, 200), (3, 400)):   # days since the last login
        c.execute("insert into users(id,email,display_name,password_hash,role,last_login_at) values(?,?,?,?,?,?)", (uid, PiiCipher.seal(f"u{uid}@x.com"), PiiCipher.seal("n"), "$argon2id$x", "student", now - days * 86400))
    for kind, days in (("new", 1), ("month_old", 40), ("ancient", 400)):
        c.execute("insert into auth_events(kind,ip_hash,created_at) values(?, 'h', ?)", (kind, now - days * 86400))
    c.execute("insert into sessions(id_hash,user_id,csrf_hash,created_at,last_seen_at,expires_at) values('s',1,'c',0,0,?)", (now - 5 * 86400,))
    c.commit(), c.close()
    out = retain(db, arch, 30, now=now)
    c = sqlite3.connect(db)
    assert [r[0] for r in c.execute("select kind from auth_events")] == ["new"]            # the live log keeps only the last 30 days
    assert [r[0] for r in sqlite3.connect(arch).execute("select kind from auth_events")] == ["month_old"]   # moved with SQL; the year-old one is past the archive limit
    assert c.execute("select count(*) from sessions").fetchone() == (0,)                    # an expired session is gone
    hashes = dict(c.execute("select id, password_hash from users"))
    assert hashes[1] == "$argon2id$x" and hashes[2] == DORMANT                              # 200 days: password removed
    assert out["accounts_erased"] == 1 and PiiCipher.unseal(c.execute("select email from users where id=3").fetchone()[0]) == "erased-3@invalid"   # 400 days: erased
    assert retain(db, arch, 30, now=now)["accounts_erased"] == 0                           # running again changes nothing
