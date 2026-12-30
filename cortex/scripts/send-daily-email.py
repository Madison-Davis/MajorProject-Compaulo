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
CONCEPTS_PATH = REPOSITORY_ROOT / "cortex" / "cortex-content" / "concepts.json"


def escape(value):
    return html.escape(str(value or ""), quote=True)


def short_date(payload):
    issue_date = payload.get("issueDate", "")
    try:
        return date.fromisoformat(issue_date).strftime("%m/%d/%y")
    except ValueError:
        return datetime.now(ZoneInfo("America/Los_Angeles")).date().strftime("%m/%d/%y")


def load_concepts():
    if not CONCEPTS_PATH.exists():
        return []
    try:
        data = json.loads(CONCEPTS_PATH.read_text(encoding="utf-8"))
        return data.get("concepts", [])
    except Exception:
        return []


def build_concepts_html(concepts):
    if not concepts:
        return ""

    rows = []
    for item in concepts:
        title = escape(item.get("title", ""))
        genre = escape(item.get("genre", ""))
        category = escape(item.get("category", ""))
        desc = escape(item.get("description", ""))
        badge = f"{category} · {genre}" if category and genre else (category or genre)

        rows.append(f"""
        <tr><td style="padding:12px 0;border-bottom:1px solid #ececec;">
          <p style="margin:0 0 4px;font-size:10px;font-weight:700;color:#666666;text-transform:uppercase;letter-spacing:.08em;">{badge}</p>
          <p style="margin:0 0 4px;font-size:15px;font-weight:700;color:#171717;">{title}</p>
          <p style="margin:0;font-size:13px;line-height:1.45;color:#444444;">{desc}</p>
        </td></tr>
        """)

    return f"""
    <p style="margin:0 0 8px;font-size:11px;font-weight:800;color:#171717;text-transform:uppercase;letter-spacing:.14em;">Today's 10 Obsidian Concepts</p>
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 24px;border-top:2px solid #171717;">
      {''.join(rows)}
    </table>
    """


def build_html(payload, concepts):
    short = escape(short_date(payload))
    concepts_section = build_concepts_html(concepts)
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
{concepts_section}
</td></tr>
</table>
</td></tr></table>
</body></html>
"""


def build_plain(payload, concepts):
    short = short_date(payload)
    lines = [
        f"Compaulo Cortex - {short}",
        "",
        "See today's selection:",
        "https://compaulo.com/cortex/newsletter/",
    ]
    if concepts:
        lines.extend(["", "TODAY'S 10 OBSIDIAN CONCEPTS:"])
        for item in concepts:
            lines.append(f"- {item.get('title')} ({item.get('genre')}): {item.get('description')}")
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
    concepts = load_concepts()
    short = short_date(payload)
    subject = f"Compaulo Cortex - {short}"

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = f"Compaulo <{sender}>"
    message["To"] = recipient
    message.set_content(build_plain(payload, concepts))
    message.add_alternative(build_html(payload, concepts), subtype="html")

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
