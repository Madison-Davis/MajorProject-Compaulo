#!/usr/bin/env python3

import html
import json
import os
import smtplib
import sys
from datetime import date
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
        return date.today().strftime("%m/%d/%y")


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


def render_news_cards(items, limit=8):
    cards = ""
    for item in items[:limit]:
        url = escape(item.get("url") or item.get("sourceUrl") or "https://compaulo.com/cortex/")
        cards += (
            '<tr><td style="padding:12px 0;border-bottom:1px solid #e5e5e5;">'
            f'<a href="{url}" style="color:#171717;text-decoration:none;font-size:16px;font-weight:700;line-height:1.25;">'
            f'{escape(item.get("title", "Untitled"))}</a>'
            f'<p style="margin:6px 0 0;color:#666666;font-size:14px;line-height:1.45;">'
            f'{escape(item.get("description", ""))}</p></td></tr>'
        )
    return cards


def build_html(payload):
    short = escape(short_date(payload))
    top_news = payload.get("topNews") or payload.get("stories") or []
    ai_news, hardware_news = group_top_news(top_news)
    learning = payload.get("technologyToLearn") or []

    learning_cards = ""
    for item in learning[:6]:
        url = escape(item.get("url") or item.get("sourceUrl") or "https://compaulo.com/cortex/")
        learning_cards += (
            '<tr><td style="padding:10px 0;border-bottom:1px solid #e5e5e5;">'
            f'<a href="{url}" style="color:#171717;text-decoration:none;font-size:15px;font-weight:700;">'
            f'{escape(item.get("title", "Untitled"))}</a>'
            f'<p style="margin:5px 0 0;color:#666666;font-size:13px;line-height:1.42;">'
            f'{escape(item.get("description", ""))}</p></td></tr>'
        )

    ai_cards = render_news_cards(ai_news)
    hardware_cards = render_news_cards(hardware_news)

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
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-bottom:18px;">
<tr>
<td width="49%" align="center" style="padding:14px 6px;background:#ededed;border:1px solid #dedede;border-radius:10px;">
<div style="font-size:28px;font-weight:800;color:#262626;">{len(top_news)}</div><div style="font-size:11px;color:#666666;letter-spacing:.08em;">NEWS STORIES</div>
</td>
<td width="2%"></td>
<td width="49%" align="center" style="padding:14px 6px;background:#ededed;border:1px solid #dedede;border-radius:10px;">
<div style="font-size:28px;font-weight:800;color:#262626;">{len(learning)}</div><div style="font-size:11px;color:#666666;letter-spacing:.08em;">TOPICS TO LEARN</div>
</td>
</tr></table>

<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 24px;">
<tr><td align="center">
<a href="https://compaulo.com/cortex/newsletter/" style="display:inline-block;padding:14px 18px;background:#171717;color:#ffffff;text-decoration:none;border-radius:999px;font-size:13px;font-weight:800;">SELECT ARTICLES TO LEARN MORE</a>
</td></tr></table>

<h2 style="margin:24px 0 12px;font-family:Georgia,'Times New Roman',serif;font-size:24px;color:#171717;">Top News</h2>

<details style="margin:0 0 12px;border:1px solid #d6d6d6;border-radius:10px;background:#ffffff;">
<summary style="cursor:pointer;padding:16px 18px;font-family:Georgia,'Times New Roman',serif;font-size:20px;font-weight:700;color:#171717;">TLDR AI <span style="float:right;color:#777777;font-family:Arial,Helvetica,sans-serif;font-size:12px;">{len(ai_news)} stories</span></summary>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:0 18px 4px;">
{ai_cards}
</table>
</details>

<details style="margin:0 0 24px;border:1px solid #d6d6d6;border-radius:10px;background:#ffffff;">
<summary style="cursor:pointer;padding:16px 18px;font-family:Georgia,'Times New Roman',serif;font-size:20px;font-weight:700;color:#171717;">TLDR Hardware <span style="float:right;color:#777777;font-family:Arial,Helvetica,sans-serif;font-size:12px;">{len(hardware_news)} stories</span></summary>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:0 18px 4px;">
{hardware_cards}
</table>
</details>

<h2 style="margin:28px 0 8px;font-family:Georgia,'Times New Roman',serif;font-size:24px;color:#171717;">Technology to Learn</h2>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0">{learning_cards}</table>
</td></tr>
</table>
</td></tr></table>
</body></html>
"""


def build_plain(payload):
    short = short_date(payload)
    top_news = payload.get("topNews") or payload.get("stories") or []
    ai_news, hardware_news = group_top_news(top_news)
    learning = payload.get("technologyToLearn") or []
    lines = [
        f"Compaulo Cortex - {short}",
        "",
        "TLDR AI",
    ]
    lines += [f"- {item.get('title', 'Untitled')}: {item.get('url', '')}" for item in ai_news]
    lines += ["", "TLDR HARDWARE"]
    lines += [f"- {item.get('title', 'Untitled')}: {item.get('url', '')}" for item in hardware_news]
    lines += ["", "TECHNOLOGY TO LEARN"]
    lines += [f"- {item.get('title', 'Untitled')}: {item.get('url', '')}" for item in learning[:6]]
    lines += ["", "Select articles to learn more: https://compaulo.com/cortex/newsletter/"]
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
        print("COMPAULO_EMAIL repository secret is required.", file=sys.stderr)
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
