#!/usr/bin/env python3

import html
import json
import os
import smtplib
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo
from email.message import EmailMessage
from pathlib import Path


DEFAULT_RECIPIENT = "madisondaviiis@gmail.com"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
NEWSPAPER_PATH = REPOSITORY_ROOT / "cortex" / "cortex-content" / "tldr-ai.json"


def escape(value):
    return html.escape(str(value or ""), quote=True)


def short_date(payload):
    issue_date = payload.get("issueDate", "")
    try:
        return date.fromisoformat(issue_date).strftime("%m/%d/%y")
    except ValueError:
        return datetime.now(ZoneInfo("America/Los_Angeles")).date().strftime("%m/%d/%y")


def group_top_news(top_news):
    ai = []
    hardware = []
    for item in top_news:
        source = str(item.get("sourceName") or "").casefold()
        if "hardware" in source:
            hardware.append(item)
        else:
            ai.append(item)
    return ai, hardware


def build_html(payload):
    short = escape(short_date(payload))
    return f"""<!doctype html>
<html>
<body style="margin:0;padding:0;background:#f2f2f2;font-family:Arial,Helvetica,sans-serif;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f2f2f2;">
<tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="640" cellspacing="0" cellpadding="0" style="max-width:640px;width:100%;background:#ffffff;border:1px solid #d6d6d6;border-radius:16px;overflow:hidden;">
<tr><td style="padding:28px 32px;background:#171717;color:#ffffff;">
<p style="margin:0 0 8px;font-size:11px;color:#c9c9c9;text-transform:uppercase;letter-spacing:.18em;">Daily Technology Brief</p>
<h1 style="margin:0;font-family:Georgia,'Times New Roman',serif;font-size:34px;line-height:1.08;">Compaulo Cortex - {short}</h1>
</td></tr>
<tr><td style="padding:24px 32px;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 24px;">
<tr><td align="center">
<a href="https://compaulo.com/cortex/newsletter/" style="display:inline-block;padding:16px 20px;background:#171717;color:#ffffff;text-decoration:none;border-radius:999px;font-size:13px;font-weight:800;">SEE TODAY'S SELECTION</a>
</td></tr></table>
</td></tr>
</table>
</td></tr></table>
</body></html>
"""


def build_plain(payload):
    short = short_date(payload)
    lines = [
        f"Compaulo Cortex - {short}",
        "",
        "See today's selection:",
        "https://compaulo.com/cortex/newsletter/",
    ]
    return "\n".join(lines)


def main():
    if not NEWSPAPER_PATH.exists():
        print(f"Missing newspaper data: {NEWSPAPER_PATH}", file=sys.stderr)
        return 1

    sender = os.environ.get("GMAIL_ADDRESS", "").strip()
    recipient = os.environ.get("GMAIL_TO", DEFAULT_RECIPIENT).strip() or DEFAULT_RECIPIENT
    if not sender:
        sender = recipient
    password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not password:
        print("CORTEX_NEWSLETTER_SMTP repository secret is required.", file=sys.stderr)
        return 1

    payload = json.loads(NEWSPAPER_PATH.read_text(encoding="utf-8"))
    short = short_date(payload)
    subject = f"Compaulo Cortex - {short}"

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = f"Compaulo <{sender}>"
    message["To"] = recipient
    message.set_content(build_plain(payload))
    message.add_alternative(build_html(payload), subtype="html")

    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(sender, password)
            smtp.send_message(message)
    except Exception as error:
        print(f"Could not send Gmail digest: {error}", file=sys.stderr)
        return 1

    print(f"Sent Gmail digest to {recipient}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())