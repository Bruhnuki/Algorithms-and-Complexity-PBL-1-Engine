"""Pilot housekeeping the report promises.

  python tools/maintain.py backup [--db fixit.db] [--to backups] [--keep 14]
  python tools/maintain.py retain [--db fixit.db] [--archive archive/fixit-archive.db] [--log-days 30]   # the retention policy (docs/retention-policy.md): archive old logs with SQL, delete expired rows, dormant accounts
  python tools/maintain.py purge --days 90 [--db fixit.db]     # drop dialogue transcripts and login records older than N days
  python tools/maintain.py verify-existing [--yes] [--db fixit.db]   # accounts made before email verification existed: count them, or with --yes mark them verified

backup uses SQLite's online backup, so it is safe while the game is running (WAL mode); a plain file copy is not.
Schedule it (Windows):  schtasks /Create /SC DAILY /ST 02:00 /TN FixItBackup /TR "python <repo>\\tools\\maintain.py backup"
"""
import argparse
import os
import sqlite3
import sys
import time
from pathlib import Path

DAY = 86400
LOG_DAYS = 30            # security log (auth_events) stays in the live database this long, then moves to the archive (use 7 for a weekly cut)
ARCHIVE_KEEP_DAYS = 365  # the archive keeps it this long, then deletes it
CHAT_DAYS = 30           # dialogue text is deleted (not archived: it holds what students typed)
DORMANT_PASSWORD_DAYS = 180   # no login for this long: the stored password is deleted, a reset by email is needed
DORMANT_ERASE_DAYS = 365      # no login for this long: the account is erased like "Delete my account" does
DORMANT = "!dormant"
EVENT_COLS = "id, user_id, kind, ip_hash, created_at, detail"


def backup(db: str, to: str, keep: int) -> Path:
    out = Path(to)
    out.mkdir(parents=True, exist_ok=True)
    dest = out / f"{Path(db).stem}-{time.strftime('%Y%m%d-%H%M%S')}.db"
    src, dst = sqlite3.connect(db), sqlite3.connect(dest)
    with dst:
        src.backup(dst)
    src.close(), dst.close()
    for old in sorted(out.glob(f"{Path(db).stem}-*.db"))[:-keep]:
        old.unlink()
    return dest


def purge(db: str, days: int, now: float | None = None) -> dict:
    """Run events are append-only (a trigger blocks deletes) and are the research record; only chat text and login records expire."""
    cutoff = (now or time.time()) - days * 86400
    con = sqlite3.connect(db)
    with con:
        out = {t: con.execute(f"DELETE FROM {t} WHERE created_at < ?", (cutoff,)).rowcount for t in ("auth_events", "transcript_lines")}
    con.close()
    return out


def retain(db: str, archive: str, log_days: int = LOG_DAYS, now: float | None = None) -> dict:
    """The retention policy in plain SQL. Safe to run every day: archiving copies first, then deletes, and copying the same row twice is ignored."""
    t = now or time.time()
    out: dict = {}
    con = sqlite3.connect(db)
    Path(archive).parent.mkdir(parents=True, exist_ok=True)
    con.execute("ATTACH DATABASE ? AS arch", (archive,))
    with con:
        con.execute("CREATE TABLE IF NOT EXISTS arch.auth_events (id INTEGER PRIMARY KEY, user_id INTEGER, kind TEXT, ip_hash TEXT, created_at REAL, detail TEXT, archived_at REAL)")
        con.execute(f"INSERT OR IGNORE INTO arch.auth_events ({EVENT_COLS}, archived_at) SELECT {EVENT_COLS}, ? FROM main.auth_events WHERE created_at < ?", (t, t - log_days * DAY))
        out["events_archived"] = con.execute("DELETE FROM main.auth_events WHERE created_at < ?", (t - log_days * DAY,)).rowcount
        out["archive_expired"] = con.execute("DELETE FROM arch.auth_events WHERE created_at < ?", (t - ARCHIVE_KEEP_DAYS * DAY,)).rowcount
        out["chat_deleted"] = con.execute("DELETE FROM main.transcript_lines WHERE created_at < ?", (t - CHAT_DAYS * DAY,)).rowcount
        for table, col, grace in (("sessions", "expires_at", 1), ("email_otps", "expires_at", 1), ("auth_tokens", "expires_at", 1),
                                  ("pending_registrations", "expires_at", 1), ("instructor_invites", "expires_at", 30)):
            out[f"{table}_deleted"] = con.execute(f"DELETE FROM main.{table} WHERE {col} < ?", (t - grace * DAY,)).rowcount
        out["passwords_removed"] = con.execute("UPDATE users SET password_hash = ? WHERE last_login_at < ? AND password_hash <> ?", (DORMANT, t - DORMANT_PASSWORD_DAYS * DAY, DORMANT)).rowcount
    con.close()
    out["accounts_erased"] = erase_dormant(db, t)
    return out


def erase_dormant(db: str, t: float) -> int:
    """Accounts with no login for DORMANT_ERASE_DAYS are erased exactly as the Delete-my-account button does (needs the data key to seal the placeholder)."""
    key = os.environ.get("FIXIT_DATA_KEY", "")
    if len(key) < 32:
        print("FIXIT_DATA_KEY is not set: dormant accounts were not erased (the password removal still ran).")
        return 0
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from fixit.store.db import PiiCipher
    PiiCipher.configure(key)
    con = sqlite3.connect(db)
    ids = [i for i, e in con.execute("SELECT id, email FROM users WHERE last_login_at < ?", (t - DORMANT_ERASE_DAYS * DAY,)) if not PiiCipher.unseal(e).startswith("erased-")]
    for i in ids:
        with con:
            con.execute("DELETE FROM transcript_lines WHERE run_id IN (SELECT id FROM runs WHERE user_id = ?)", (i,))
            for table in ("sessions", "auth_tokens", "auth_events", "email_otps"):
                con.execute(f"DELETE FROM {table} WHERE user_id = ?", (i,))
            ph = f"erased-{i}@invalid"
            con.execute("UPDATE users SET email=?, display_name=?, email_hash=?, password_hash=?, cohort_id=NULL, consent_at=NULL, totp_on=0, totp_secret=NULL, totp_recovery=NULL WHERE id=?",
                        (PiiCipher.seal(ph), PiiCipher.seal("Erased user"), PiiCipher.blind_index(ph), DORMANT, i))
    con.close()
    return len(ids)


def verify_existing(db: str, apply: bool = False, now: float | None = None) -> int:
    """Public mode refuses to log in an unverified email. Accounts created before verification existed would be locked out, so the operator can
    mark those as verified. This asserts the addresses are real WITHOUT proof: use it only for accounts you know."""
    con = sqlite3.connect(db)
    where = "email_verified_at IS NULL AND email NOT LIKE 'erased-%@invalid'"
    n = con.execute(f"SELECT COUNT(*) FROM users WHERE {where}").fetchone()[0]
    if apply:
        with con:
            con.execute(f"UPDATE users SET email_verified_at = ? WHERE {where}", (now or time.time(),))
    con.close()
    return n


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["backup", "purge", "retain", "verify-existing"])
    p.add_argument("--archive", default="archive/fixit-archive.db")
    p.add_argument("--log-days", type=int, default=LOG_DAYS, help="retain: days the security log stays in the live database (7 = one week, 30 = one month)")
    p.add_argument("--db", default="fixit.db")
    p.add_argument("--to", default="backups")
    p.add_argument("--keep", type=int, default=14)
    p.add_argument("--days", type=int, default=90)
    p.add_argument("--yes", action="store_true", help="verify-existing: really change the accounts (without it only the count is shown)")
    a = p.parse_args()
    if a.cmd == "backup":
        print(backup(a.db, a.to, a.keep))
    elif a.cmd == "retain":
        print(retain(a.db, a.archive, a.log_days))
    elif a.cmd == "purge":
        print(purge(a.db, a.days))
    else:
        n = verify_existing(a.db, a.yes)
        print(f"{n} unverified account(s)" + (" marked verified" if a.yes else ": run again with --yes to mark them verified (take a backup first)"))
