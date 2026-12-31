#!/usr/bin/env python3

import os
import smtplib
from datetime import datetime
from zoneinfo import ZoneInfo
from email.message import EmailMessage


DEFAULT_RECIPIENT = "madisondaviiis@gmail.com"
NEWSLETTER_URL = "https://compaulo.com/cortex/newsletter/"


def today():
    return datetime.now(
        ZoneInfo("America/Los_Angeles")
    ).strftime("%m/%d/%y")


def build_html(short_date):
    return f"""<!doctype html>
<html>
<body style="margin:0;padding:0;background:#f2f2f2;font-family:Arial,Helvetica,sans-serif;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f2f2f2;">
<tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="640" cellspacing="0" cellpadding="0" style="max-width:640px;width:100%;background:#ffffff;border:1px solid #d6d6d6;border-radius:16px;overflow:hidden;">
<tr><td style="padding:28px 32px;background:#171717;color:#ffffff;">
<p style="margin:0 0 8px;font-size:11px;color:#c9c9c9;text-transform:uppercase;letter-spacing:.18em;">Daily Technology Brief</p>
<h1 style="margin:0;font-family:Georgia,'Times New Roman',serif;font-size:34px;line-height:1.08;">Compaulo Cortex - {short_date}</h1>
</td></tr>
<tr><td style="padding:32px;text-align:center;">
<a href="{NEWSLETTER_URL}" style="display:inline-block;padding:16px 24px;background:#171717;color:#ffffff;text-decoration:none;border-radius:999px;font-size:13px;font-weight:800;">SEE TODAY'S SELECTION</a>
</td></tr>
</table>
</td></tr></table>
</body>
</html>"""


def build_plain(short_date):
    return (
        f"Compaulo Cortex - {short_date}\n\n"
        f"See today's selection:\n{NEWSLETTER_URL}"
    )


def main():
    sender = os.environ.get("GMAIL_ADDRESS", "").strip()
    recipient = (
        os.environ.get("GMAIL_TO", DEFAULT_RECIPIENT).strip()
        or DEFAULT_RECIPIENT
    )

    if not sender:
        sender = recipient

    password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()

    if not password:
        print("CORTEX_NEWSLETTER_SMTP repository secret is required.")
        return 1

    short_date = today()

    message = EmailMessage()
    message["Subject"] = f"Compaulo Cortex - {short_date}"
    message["From"] = f"Compaulo <{sender}>"
    message["To"] = recipient
    message.set_content(build_plain(short_date))
    message.add_alternative(build_html(short_date), subtype="html")

    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(sender, password)
            smtp.send_message(message)

    except Exception as error:
        print(f"Could not send Gmail notification: {error}")
        return 1

    print(f"Sent Compaulo Cortex notification to {recipient}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
