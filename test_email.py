#!/usr/bin/env python3
"""
Standalone Gmail SMTP test — run directly to verify credentials before the app uses them.

Usage:
    python3 test_email.py
"""

import smtplib
import sys
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


def test_gmail(sender: str, password: str, recipient: str) -> None:
    # Strip ALL whitespace — Google displays App Passwords as "xxxx xxxx xxxx xxxx"
    # and users often copy them with those spaces intact.
    password_clean = "".join(password.split())

    print(f"  sender    : {sender}")
    print(f"  recipient : {recipient}")
    print(f"  password  : {'*' * len(password_clean)} ({len(password_clean)} chars)")

    if len(password_clean) != 16:
        print(
            f"\n⚠  App Password should be exactly 16 chars after removing spaces "
            f"(got {len(password_clean)}). "
            "Make sure you copied the full password from "
            "myaccount.google.com → Security → App Passwords."
        )

    print("\nConnecting to smtp.gmail.com:465 (SSL) …")
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as smtp:
            smtp.set_debuglevel(1)          # prints the raw SMTP conversation
            print("Authenticating …")
            smtp.login(sender, password_clean)
            print("Login OK — sending test message …")

            msg = MIMEMultipart("alternative")
            msg["Subject"] = "✅ Strixagon Monitor — SMTP test"
            msg["From"] = sender
            msg["To"] = recipient
            msg.attach(MIMEText("SMTP test passed.", "plain", "utf-8"))

            smtp.sendmail(sender, recipient, msg.as_string())
            print(f"\n✅  Test email sent to {recipient}")
    except smtplib.SMTPAuthenticationError as e:
        print(f"\n❌  Authentication failed: {e}")
        print(
            "\nCommon causes:\n"
            "  1. Password copied with spaces — make sure there are no spaces\n"
            "  2. 2-Step Verification not enabled on the Google account\n"
            "  3. App Password was revoked — generate a new one\n"
            "  4. 'Less secure app access' setting is unrelated; App Passwords bypass it"
        )
        sys.exit(1)
    except Exception as e:
        print(f"\n❌  Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    print("=== Strixagon Monitor — Gmail SMTP test ===\n")

    # Try loading from config.json first
    import json, os

    config_path = os.path.join(os.path.dirname(__file__), "config.json")
    sender = recipient = password = ""

    if os.path.exists(config_path):
        try:
            cfg = json.load(open(config_path)).get("email", {})
            sender = cfg.get("sender", "")
            password = cfg.get("password", "")
            recipient = cfg.get("recipient", "")
            if sender:
                print(f"Loaded credentials from config.json")
        except Exception:
            pass

    if not sender:
        sender = input("Gmail sender address: ").strip()
    if not password:
        import getpass
        password = getpass.getpass("App Password (spaces OK): ")
    if not recipient:
        recipient = input("Recipient address: ").strip()

    print()
    test_gmail(sender, password, recipient)
