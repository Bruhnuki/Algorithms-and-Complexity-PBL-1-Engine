"""Account safety helpers: TOTP (RFC 6238, stdlib only) and the mailer for verification and reset links."""
from __future__ import annotations

import base64
import re
import hashlib
import hmac
import os
import smtplib
import struct
import threading
from email.message import EmailMessage

from cryptography.fernet import Fernet


def totp(secret: str, step: int) -> str:
    d = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), "sha1").digest()
    o = d[-1] & 15
    return f"{(struct.unpack('>I', d[o:o + 4])[0] & 0x7FFFFFFF) % 10 ** 6:06d}"


def check_totp(secret: str, code: str, t: float, last_step: int) -> int | None:
    """The step the code belongs to (one step of clock drift either way), or None. A step is accepted once: replays fail."""
    now = int(t // 30)
    for s in (now - 1, now, now + 1):
        if s > last_step and hmac.compare_digest(totp(secret, s), code.strip()):
            return s
    return None


class Mailer:
    """SMTP when SMTP_HOST is set; otherwise the message is kept in `outbox` and printed, so the operator can pass the link on by hand."""

    def __init__(self, console: bool = True):
        self.console = console   # print the link only for a developer: a log must never hold a live reset or verification link (ASVS 7.1.1)
        self.outbox: list[dict] = []
        self.base = os.environ.get("FIXIT_BASE_URL", "http://localhost:8000").rstrip("/")

    def link(self, kind: str, token: str | None = None) -> str:
        return f"{self.base}/play/#{kind}" + (f"={token}" if token else "")   # in the fragment: it never reaches a server log or a Referer header

    def send(self, to: str, subject: str, body: str, html: str | None = None) -> None:
        host = os.environ.get("SMTP_HOST")
        if not host:
            self.outbox[:] = (self.outbox + [{"to": to, "subject": subject, "body": body, "html": html}])[-50:]
            print(f"[mail to {to}] {subject}\n{body}" if self.console else f"[mail to {to} not sent: SMTP_HOST is not set] {subject}")
            return
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = os.environ.get("SMTP_FROM", "no-reply@localhost"), to, subject
        msg.set_content(body)
        if html:
            msg.add_alternative(html, subtype="html")   # mail programs that can show it use this one; the plain text above is the fallback

        def work():
            try:
                with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=10) as s:
                    if os.environ.get("SMTP_STARTTLS", "1") != "0":   # off only for a relay on this PC; a real mail server needs it
                        s.starttls()
                    if os.environ.get("SMTP_USER"):
                        s.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASS", ""))
                    s.send_message(msg)
            except Exception as e:   # a mail failure must not break sign-up; the user can ask for a new link
                print(f"mail to {to} failed: {e}")
        threading.Thread(target=work, daemon=True).start()


class Vault:
    """Encrypts the authenticator secrets in the database with a key derived from SESSION_SECRET (Fernet: AES-128-CBC + HMAC).
    A value without the prefix is a secret stored before encryption existed; it still reads, and is sealed the next time it is written."""

    def __init__(self, secret: str):
        self.f = Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"totp|" + secret.encode()).digest()))

    def seal(self, plain: str) -> str:
        return "enc:" + self.f.encrypt(plain.encode()).decode()

    def unseal(self, stored: str) -> str:
        return self.f.decrypt(stored[4:].encode()).decode() if stored.startswith("enc:") else stored


COMMON = set("""1234567890123 12345678910 123456789012 1234567890123456 0123456789012 qwertyuiopas qwertyuiop123 1q2w3e4r5t6y
1qaz2wsx3edc qazwsxedcrfv zaq12wsxcde3 asdfghjkl123 asdfghjklzxcv zxcvbnm12345 iloveyou1234 iloveyou12345 letmein12345 welcome12345
admin1234567 adminadmin123 abcdefghijkl abcd12345678 changeme1234 passwordpassword trustno1trustno1 mypasswordis1 aaaaaaaaaaaa
000000000000 111111111111 999999999999 football1234 baseball1234 superman1234 starwars1234 pokemon12345 fixitwithscrum scrummaster12""".split())
BASES = {"password", "passw0rd", "qwerty", "qwertyuiop", "letmein", "iloveyou", "welcome", "admin", "administrator", "abcdefghijkl", "asdfghjkl",
         "zxcvbnm", "passwordpassword", "football", "baseball", "monkey", "dragon", "sunshine", "princess", "master", "login", "trustno", "changeme",
         "fixitwithscrum", "scrummaster", "philippines"}
ROWS = "qwertyuiopasdfghjklzxcvbnm"


def weak_password(pw: str, email: str, rules: bool = False) -> str | None:
    """A reason to refuse the password, or None (ASVS 2.1.7, checked locally: nothing about the password leaves this machine).
    Refuses listed passwords, a common word with digits or symbols around it, repeats, digit-only strings, and runs along the alphabet, digits or keyboard."""
    if rules and not (re.search(r"[a-z]", pw) and re.search(r"[A-Z]", pw) and re.search(r"\d", pw) and re.search(r"[^A-Za-z0-9]", pw)):
        return "the password needs a lowercase letter, a capital letter, a number and a special character"
    low = pw.lower()
    letters = "".join(c for c in low if c.isalpha())
    run = lambda src: any(low[i:i + 8] in src or low[i:i + 8] in src[::-1] for i in range(len(low) - 7))
    if (low in COMMON or letters in BASES or len(set(low)) < 5 or low.isdigit()
            or run("abcdefghijklmnopqrstuvwxyz") or run("0123456789") or run(ROWS)):
        return "that password is too common or too predictable; choose a longer, less guessable one"
    local = email.split("@")[0].lower()
    if len(local) >= 4 and local in low:
        return "the password must not contain your email name"
    return None


def _head(sub: str) -> str:
    """The shared email header: a green band with a round badge, the name and a one-line subtitle. Inline styles only: mail programs ignore stylesheets."""
    return ('<tr><td style="background:#58cc02;background-image:linear-gradient(135deg,#58cc02,#2fa800);padding:30px 32px 26px 32px;border-bottom:5px solid #46a302;">'
            '<table role="presentation" cellpadding="0" cellspacing="0"><tr>'
            '<td style="width:52px;height:52px;background:#ffffff;border-radius:16px;text-align:center;vertical-align:middle;font-size:26px;font-weight:900;color:#46a302;font-family:Consolas,\'Courier New\',monospace;">&gt;_</td>'
            '<td style="padding-left:16px;vertical-align:middle;"><div style="font-size:26px;font-weight:800;color:#ffffff;line-height:1.1;">Fix it with Scrum</div>'
            f'<div style="font-size:14px;color:#e8ffd0;margin-top:5px;letter-spacing:.3px;">{sub}</div></td></tr></table></td></tr>')



def otp_email(code: str, minutes: int) -> tuple[str, str]:
    """The verification email: (plain text, HTML). The HTML uses inline styles and tables because mail programs ignore stylesheets."""
    text = (f"Your Fix it with Scrum verification code is {code}\n\nIt is valid for {minutes} minutes and works once.\n"
            "Never share this code with anyone. If you did not try to register, ignore this email.")
    html = f"""<!doctype html><html><body style="margin:0;padding:0;background:#eaf4ff;">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;">Your code is {code}. It is valid for {minutes} minutes.</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#eaf4ff;padding:32px 12px;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
<tr><td align="center">
<table role="presentation" width="560" cellpadding="0" cellspacing="0" style="max-width:560px;width:100%;background:#ffffff;border-radius:24px;overflow:hidden;border:2px solid #d6e6f7;">
{_head("Learn Scrum by running the team")}
<tr><td style="padding:34px 32px 8px 32px;">
<div style="font-size:24px;font-weight:800;color:#1f2a37;">Confirm your email</div>
<div style="font-size:16px;line-height:1.55;color:#4b5563;margin-top:10px;">Welcome aboard! Enter this code in the game to finish creating your account.</div></td></tr>
<tr><td align="center" style="padding:20px 32px 6px 32px;">
<div style="font-size:44px;font-weight:800;letter-spacing:14px;padding:20px 0 20px 14px;color:#0b6aa8;background:#eaf6ff;border:2px dashed #1cb0f6;border-radius:18px;font-family:Consolas,'Courier New',monospace;">{code}</div></td></tr>
<tr><td align="center" style="padding:10px 32px 4px 32px;">
<span style="display:inline-block;background:#fff4cc;color:#8a6500;font-size:14px;font-weight:700;border-radius:999px;padding:6px 16px;">&#9201; Valid for {minutes} minutes &middot; works once</span></td></tr>
<tr><td style="padding:22px 32px 8px 32px;">
<div style="background:#f3f6fa;border-radius:14px;padding:14px 16px;font-size:14px;line-height:1.5;color:#4b5563;"><b style="color:#1f2a37;">&#128274; Keep it private.</b> We will never ask you for this code in a chat, call or message. Nobody from the game needs it.</div></td></tr>
<tr><td style="padding:18px 32px 30px 32px;font-size:13px;line-height:1.5;color:#8a94a3;">Did not sign up? You can safely ignore this email: no account is created until the code is entered.</td></tr>
</table>
<div style="font-size:12px;color:#8a94a3;margin-top:16px;">Fix it with Scrum &middot; a learning game about Scrum and reading code</div>
</td></tr></table></body></html>"""
    return text, html


def invite_email(code: str, link: str, days: int) -> tuple[str, str]:
    """The instructor invite: the 6-digit code to copy, and a button that opens the sign-up with the code already filled in."""
    text = (f"You are invited to be an instructor on Fix it with Scrum.\n\nYour instructor code: {code}\nOpen this link to sign up (the code is filled in for you):\n{link}\n\n"
            f"The code works once, only with this email address, and is valid for {days} days.")
    html = f"""<!doctype html><html><body style="margin:0;padding:0;background:#eaf4ff;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#eaf4ff;padding:32px 12px;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
<tr><td align="center"><table role="presentation" width="560" cellpadding="0" cellspacing="0" style="max-width:560px;width:100%;background:#ffffff;border-radius:24px;overflow:hidden;border:2px solid #d6e6f7;">
{_head("Instructor invitation")}
<tr><td style="padding:34px 32px 8px 32px;"><div style="font-size:24px;font-weight:800;color:#1f2a37;">You are invited to teach</div>
<div style="font-size:16px;line-height:1.55;color:#4b5563;margin-top:10px;">Create your class, share its join code with students and follow how they do. Your instructor code:</div></td></tr>
<tr><td align="center" style="padding:20px 32px 6px 32px;"><div style="font-size:44px;font-weight:800;letter-spacing:14px;padding:20px 0 20px 14px;color:#0b6aa8;background:#eaf6ff;border:2px dashed #1cb0f6;border-radius:18px;font-family:Consolas,'Courier New',monospace;">{code}</div></td></tr>
<tr><td align="center" style="padding:18px 32px 4px 32px;"><a href="{link}" style="display:inline-block;background:#1cb0f6;color:#ffffff;font-size:17px;font-weight:800;text-decoration:none;border-radius:14px;padding:14px 28px;border-bottom:4px solid #1899d6;">Sign up as instructor</a></td></tr>
<tr><td align="center" style="padding:14px 32px 4px 32px;"><span style="display:inline-block;background:#fff4cc;color:#8a6500;font-size:14px;font-weight:700;border-radius:999px;padding:6px 16px;">Valid for {days} days &middot; works once &middot; only with this email</span></td></tr>
<tr><td style="padding:18px 32px 30px 32px;font-size:13px;line-height:1.5;color:#8a94a3;">Not expecting this? Ignore it: nothing happens until someone signs up with this code.</td></tr>
</table></td></tr></table></body></html>"""
    return text, html


def notice_email(what: str, link: str) -> tuple[str, str]:
    """The "your account changed" message: (plain text, HTML) with a button that opens the game's reset-password screen."""
    text = f"Your {what}." + chr(10) + f"If this was not you, reset your password now: {link}"
    html = f"""<!doctype html><html><body style="margin:0;padding:0;background:#eaf4ff;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#eaf4ff;padding:32px 12px;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
<tr><td align="center"><table role="presentation" width="560" cellpadding="0" cellspacing="0" style="max-width:560px;width:100%;background:#ffffff;border-radius:24px;overflow:hidden;border:2px solid #d6e6f7;">
{_head("Your account was just changed")}
<tr><td style="padding:34px 32px 8px 32px;"><div style="font-size:24px;font-weight:800;color:#1f2a37;">Your {what}</div>
<div style="font-size:16px;line-height:1.55;color:#4b5563;margin-top:10px;">If this was you, there is nothing to do. If it was not you, reset your password right away.</div></td></tr>
<tr><td align="center" style="padding:22px 32px 6px 32px;"><a href="{link}" style="display:inline-block;background:#ff4b4b;color:#ffffff;font-size:18px;font-weight:800;text-decoration:none;border-radius:14px;padding:15px 34px;border-bottom:4px solid #ea2b2b;">Reset my password</a></td></tr>
<tr><td style="padding:20px 32px 8px 32px;"><div style="background:#f3f6fa;border-radius:14px;padding:14px 16px;font-size:13px;line-height:1.5;color:#4b5563;">Button not working? Copy this address into your browser:<br><span style="word-break:break-all;color:#0b6aa8;">{link}</span></div></td></tr>
<tr><td style="padding:14px 32px 30px 32px;font-size:13px;line-height:1.5;color:#8a94a3;">This link opens the sign-in screen. You then type your email and press Forgot password to get a one-time reset link.</td></tr>
</table></td></tr></table></body></html>"""
    return text, html


def link_email(what: str, link: str, minutes: int) -> tuple[str, str]:
    """The reset-password / confirm-email message: (plain text, HTML) with one big button. `what` is e.g. "reset your password"."""
    title = what[:1].upper() + what[1:]
    text = f"Open this link to {what} (valid {minutes} minutes, works once):\n{link}\n\nIf you did not ask for this, ignore this email."
    html = f"""<!doctype html><html><body style="margin:0;padding:0;background:#eaf4ff;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#eaf4ff;padding:32px 12px;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
<tr><td align="center"><table role="presentation" width="560" cellpadding="0" cellspacing="0" style="max-width:560px;width:100%;background:#ffffff;border-radius:24px;overflow:hidden;border:2px solid #d6e6f7;">
{_head("Learn Scrum by running the team")}
<tr><td style="padding:34px 32px 8px 32px;"><div style="font-size:24px;font-weight:800;color:#1f2a37;">{title}</div>
<div style="font-size:16px;line-height:1.55;color:#4b5563;margin-top:10px;">Press the button to {what}. It opens the game in your browser.</div></td></tr>
<tr><td align="center" style="padding:22px 32px 6px 32px;"><a href="{link}" style="display:inline-block;background:#1cb0f6;color:#ffffff;font-size:18px;font-weight:800;text-decoration:none;border-radius:14px;padding:15px 34px;border-bottom:4px solid #1899d6;">{title}</a></td></tr>
<tr><td align="center" style="padding:14px 32px 4px 32px;"><span style="display:inline-block;background:#fff4cc;color:#8a6500;font-size:14px;font-weight:700;border-radius:999px;padding:6px 16px;">Valid for {minutes} minutes &middot; works once</span></td></tr>
<tr><td style="padding:20px 32px 8px 32px;"><div style="background:#f3f6fa;border-radius:14px;padding:14px 16px;font-size:13px;line-height:1.5;color:#4b5563;">Button not working? Copy this address into your browser:<br><span style="word-break:break-all;color:#0b6aa8;">{link}</span></div></td></tr>
<tr><td style="padding:14px 32px 30px 32px;font-size:13px;line-height:1.5;color:#8a94a3;">Did not ask for this? Ignore this email: nothing changes until the link is opened.</td></tr>
</table></td></tr></table></body></html>"""
    return text, html
