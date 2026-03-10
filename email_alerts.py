#!/usr/bin/env python3
"""Email alerts via Gmail SMTP — smtplib, no API keys needed."""

import json
import logging
import os
import re
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)

CONFIG_FILE = "config.json"


def load_config() -> dict:
    if not os.path.exists(CONFIG_FILE):
        return {}
    try:
        with open(CONFIG_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(config: dict):
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)


def _smtp_send(subject: str, body_html: str):
    cfg = load_config().get("email", {})
    sender = cfg.get("sender", "").strip()
    # Remove ALL whitespace — Google App Passwords are shown as "xxxx xxxx xxxx xxxx"
    # and users copy them with spaces. .strip() alone leaves the internal spaces.
    password = "".join(cfg.get("password", "").split())
    recipient = cfg.get("recipient", "").strip()

    if not all([sender, password, recipient]):
        return False, "Email not configured — open Settings to add Gmail credentials."

    logger.info(
        "SMTP send: from=%s to=%s password=%s (%d chars)",
        sender,
        recipient,
        "*" * len(password),
        len(password),
    )

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = recipient

        plain = re.sub(r"<br\s*/?>", "\n", body_html)
        plain = re.sub(r"</p>", "\n", plain)
        plain = re.sub(r"<[^>]+>", "", plain)
        msg.attach(MIMEText(plain, "plain", "utf-8"))
        msg.attach(MIMEText(body_html, "html", "utf-8"))

        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as smtp:
            smtp.login(sender, password)
            smtp.sendmail(sender, recipient, msg.as_string())

        logger.info("SMTP send OK: subject=%r", subject)
        return True, "Email sent successfully."
    except smtplib.SMTPAuthenticationError as e:
        msg_out = (
            f"Authentication failed ({e.smtp_code}). "
            "Check that: (1) 2-Step Verification is ON, "
            "(2) you used an App Password — not your regular Gmail password, "
            "(3) the App Password was copied without extra spaces."
        )
        logger.error("SMTP auth error for %s: %s", sender, e)
        return False, msg_out
    except Exception as e:
        logger.error("SMTP error: %s", e)
        return False, str(e)


def send_test_email():
    subject = "✅ Strixagon Monitor — Test Email"
    ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    body = f"""
<html><body style="font-family:Arial,sans-serif;background:#0a0a0a;color:#e8e8e8;padding:24px">
<h2 style="color:#c8972a">STRIXAGON MONITOR</h2>
<p style="font-size:14px">Your email alerts are configured correctly!</p>
<p style="color:#888;font-size:12px;margin-top:20px">Sent at {ts}</p>
</body></html>
"""
    return _smtp_send(subject, body)


def send_monitor_alert(monitor_name: str, new_results: list, alert_level: str):
    n = len(new_results)
    level_colors = {"HIGH": "#ef4444", "MEDIUM": "#f59e0b", "LOW": "#22c55e"}
    lc = level_colors.get(alert_level, "#c8972a")

    header_extra = ""
    if alert_level == "HIGH":
        header_extra = (
            f'<div style="background:#ef444422;border:1px solid #ef4444;padding:12px 16px;'
            f'border-radius:8px;margin-bottom:16px;color:#ef4444;font-weight:bold">'
            f"🚨 HIGH ALERT — {n} new results detected</div>"
        )

    rows = ""
    for r in new_results[:20]:
        src = r.get("source", "")
        title = r.get("title", "")[:120]
        url = r.get("url", "#")
        ts = r.get("time_str", "")
        rows += (
            f"<tr>"
            f'<td style="padding:8px 0;border-bottom:1px solid #1f1f1f;font-size:12px;color:#8a8a8a">{src}</td>'
            f'<td style="padding:8px 12px;border-bottom:1px solid #1f1f1f">'
            f'<a href="{url}" style="color:#c8972a;text-decoration:none">{title}</a></td>'
            f'<td style="padding:8px 0;border-bottom:1px solid #1f1f1f;font-size:11px;color:#555;white-space:nowrap">{ts}</td>'
            f"</tr>"
        )

    ts_footer = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    body = f"""
<html><body style="font-family:Arial,sans-serif;background:#0a0a0a;color:#e8e8e8;padding:0;margin:0">
<div style="max-width:680px;margin:0 auto;padding:24px">
  <h2 style="color:#c8972a;margin-bottom:4px">STRIXAGON MONITOR</h2>
  <p style="color:#555;font-size:12px;margin-bottom:24px">Automated Intelligence Alert</p>
  {header_extra}
  <div style="margin-bottom:16px">
    <span style="background:{lc}22;color:{lc};border:1px solid {lc}55;padding:4px 12px;border-radius:20px;font-size:13px;font-weight:bold">{alert_level}</span>
    <span style="margin-left:12px;font-size:14px">New results for: <strong>{monitor_name}</strong></span>
  </div>
  <p style="color:#8a8a8a;font-size:13px">{n} new mention{"s" if n != 1 else ""} detected since last check.</p>
  <table style="width:100%;border-collapse:collapse;margin-top:16px">
    <thead>
      <tr>
        <th style="text-align:left;font-size:11px;color:#555;padding-bottom:8px;border-bottom:1px solid #2a2a2a">SOURCE</th>
        <th style="text-align:left;font-size:11px;color:#555;padding-bottom:8px;padding-left:12px;border-bottom:1px solid #2a2a2a">TITLE</th>
        <th style="text-align:left;font-size:11px;color:#555;padding-bottom:8px;border-bottom:1px solid #2a2a2a">DATE</th>
      </tr>
    </thead>
    <tbody>{rows}</tbody>
  </table>
  <p style="margin-top:24px;font-size:11px;color:#333">Sent by Strixagon Monitor · {ts_footer}</p>
</div>
</body></html>
"""

    subject = f"🔔 Strixagon Alert — NEW results for: {monitor_name}"
    if alert_level == "HIGH":
        subject = f"🚨 Strixagon HIGH ALERT — NEW results for: {monitor_name}"

    return _smtp_send(subject, body)
