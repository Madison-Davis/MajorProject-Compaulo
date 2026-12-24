#!/usr/bin/env python3

import html
import json
import os
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path


DEFAULT_RECIPIENT = "madisondaviiis@gmail.com"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
NEWSPAPER_PATH = REPOSITORY_ROOT / "cortex" / "cortex-content" / "tldr-ai.json"
CODEX_PATH = REPOSITORY_ROOT / "codex" / "codex-content"


def escape(value):
    return html.escape(str(value or ""), quote=True)


def count_obsidian_notes():
    career_root = CODEX_PATH / "Learn" / "Learn - Career"
    if not career_root.exists():
        career_root = CODEX_PATH / "Learn"
    if not career_root.exists():
        return 0
    return sum(1 for path in career_root.rglob("*.md") if not any(part.startswith(".") for part in path.parts))


def list_featured_notes(limit=5):
    career_root = CODEX_PATH / "Learn" / "Learn - Career"
    if not career_root.exists():
        career_root = CODEX_PATH / "Learn"
    if not career_root.exists():
        return []

    notes = [
        path for path in career_root.rglob("*.md")
        if not any(part.startswith(".") for part in path.parts)
    ]
    notes.sort(key=lambda path: str(path).casefold())
    featured = []
    for path in notes:
        title = path.stem
        featured.append((title, "https://compaulo.com/codex/"))
        if len(featured) >= limit:
            break
    return featured


def build_html(payload):
    date_label = escape(payload.get("dateLabel", "Today"))
    top_news = payload.get("topNews") or payload.get("stories") or []
    learning = payload.get("technologyToLearn") or []
    note_count = count_obsidian_notes()

    news_cards = ""
    for item in top_news[:8]:
        url = escape(item.get("url") or item.get("sourceUrl") or "https://compaulo.com/cortex/")
        news_cards += (
            '<tr><td style="padding:12px 0;border-bottom:1px solid #eee8dc;">'
            f'<p style="margin:0 0 5px;font-size:11px;color:#78866a;text-transform:uppercase;letter-spacing:.12em;">'
            f'{escape(item.get("sourceName", "Source"))}</p>'
            f'<a href="{url}" style="color:#171713;text-decoration:none;font-size:17px;font-weight:700;line-height:1.25;">'
            f'{escape(item.get("title", "Untitled"))}</a>'
            f'<p style="margin:6px 0 0;color:#5f5d55;font-size:14px;line-height:1.45;">'
            f'{escape(item.get("description", ""))}</p></td></tr>'
        )

    learning_cards = ""
    for item in learning[:6]:
        url = escape(item.get("url") or item.get("sourceUrl") or "https://compaulo.com/cortex/")
        learning_cards += (
            '<tr><td style="padding:10px 0;border-bottom:1px solid #eee8dc;">'
            f'<a href="{url}" style="color:#171713;text-decoration:none;font-size:15px;font-weight:700;">'
            f'{escape(item.get("title", "Untitled"))}</a>'
            f'<p style="margin:5px 0 0;color:#5f5d55;font-size:13px;line-height:1.42;">'
            f'{escape(item.get("description", ""))}</p></td></tr>'
        )

    featured_notes = ""
    for title, url in list_featured_notes():
        featured_notes += (
            f'<tr><td style="padding:8px 0;border-bottom:1px solid #eee8dc;">'
            f'<a href="{escape(url)}" style="color:#171713;text-decoration:none;font-size:14px;font-weight:700;">'
            f'{escape(title)}</a></td></tr>'
        )

    return f"""<!doctype html>
<html>
<body style="margin:0;padding:0;background:#f3f0e8;font-family:Arial,Helvetica,sans-serif;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f3f0e8;">
<tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="640" cellspacing="0" cellpadding="0" style="max-width:640px;width:100%;background:#fffdf8;border:1px solid #ded8c9;border-radius:16px;overflow:hidden;">
<tr><td style="padding:28px 32px;background:#171713;color:#fff;">
<p style="margin:0 0 8px;font-size:11px;color:#cdd6c1;text-transform:uppercase;letter-spacing:.18em;">Compaulo Daily Brief</p>
<h1 style="margin:0;font-family:Georgia,'Times New Roman',serif;font-size:34px;line-height:1.08;">{date_label}</h1>
</td></tr>
<tr><td style="padding:24px 32px;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-bottom:20px;">
<tr>
<td width="33%" align="center" style="padding:14px 6px;background:#edf1e8;border-radius:10px;">
<div style="font-size:28px;font-weight:800;color:#4d5d40;">{len(top_news)}</div><div style="font-size:11px;color:#777;letter-spacing:.08em;">NEWS STORIES</div>
</td>
<td width="3%"></td>
<td width="33%" align="center" style="padding:14px 6px;background:#edf1e8;border-radius:10px;">
<div style="font-size:28px;font-weight:800;color:#4d5d40;">{len(learning)}</div><div style="font-size:11px;color:#777;letter-spacing:.08em;">TOPICS TO LEARN</div>
</td>
<td width="3%"></td>
<td width="33%" align="center" style="padding:14px 6px;background:#edf1e8;border-radius:10px;">
<div style="font-size:28px;font-weight:800;color:#4d5d40;">{note_count}</div><div style="font-size:11px;color:#777;letter-spacing:.08em;">OBSIDIAN NOTES</div>
</td>
</tr></table>

<h2 style="margin:24px 0 8px;font-family:Georgia,'Times New Roman',serif;font-size:24px;color:#171713;">Top News</h2>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0">{news_cards}</table>

<h2 style="margin:28px 0 8px;font-family:Georgia,'Times New Roman',serif;font-size:24px;color:#171713;">Technology to Learn</h2>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0">{learning_cards}</table>

<h2 style="margin:28px 0 8px;font-family:Georgia,'Times New Roman',serif;font-size:24px;color:#171713;">From Your Obsidian Vault</h2>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0">{featured_notes}</table>

<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-top:28px;">
<tr><td align="center">
<a href="https://compaulo.com/cortex/" style="display:inline-block;padding:14px 18px;background:#171713;color:#fff;text-decoration:none;border-radius:999px;font-size:13px;font-weight:800;">OPEN COMPAULO CORTEX</a>
</td></tr></table>
</td></tr>
</table>
</td></tr></table>
</body></html>
"""


def build_plain(payload):
    top_news = payload.get("topNews") or payload.get("stories") or []
    learning = payload.get("technologyToLearn") or []
    lines = [
        f"Compaulo Daily Brief - {payload.get('dateLabel', 'Today')}",
        "",
        "TOP NEWS",
    ]
    lines += [f"- {item.get('title', 'Untitled')}: {item.get('url', '')}" for item in top_news[:8]]
    lines += ["", "TECHNOLOGY TO LEARN"]
    lines += [f"- {item.get('title', 'Untitled')}: {item.get('url', '')}" for item in learning[:6]]
    lines += ["", "From your Obsidian vault:", f"{count_obsidian_notes()} Markdown notes"]
    lines += ["", "Open Compaulo Cortex: https://compaulo.com/cortex/"]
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
    subject = f"Compaulo Daily Brief - {payload.get('dateLabel', 'Today')}"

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
