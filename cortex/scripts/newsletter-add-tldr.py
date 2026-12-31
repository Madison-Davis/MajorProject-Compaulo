#!/usr/bin/env python3

import html
import json
import re
import sys
import urllib.request
from datetime import date, datetime
from pathlib import Path
import os
import urllib.error
from zoneinfo import ZoneInfo


AI_ARCHIVES_URL = "https://tldr.tech/ai/archives"
HARDWARE_ARCHIVES_URL = "https://tldr.tech/hardware/archives"
OUTPUT_PATH = Path(__file__).resolve().parents[1] / "cortex-content" / "tldr-ai.json"
LEARNING_PROFILE_PATH = Path(__file__).resolve().parents[1] / "cortex-content" / "learning-profile.txt"
FEEDBACK_PATH = Path(__file__).resolve().parents[1] / "cortex-content" / "news-feedback.json"
GITHUB_MODELS_URL = "https://models.github.ai/inference/chat/completions"
AI_BUT_SIMPLE_ARCHIVE_URL = "https://www.aibutsimple.com/archive"
OTHER_SOURCE_URLS = [
    "https://spectrum.ieee.org/feeds/rss",
    "https://feeds.arstechnica.com/arstechnica/technology-lab",
]


def fetch(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "compaulo-cortex-daily-newspaper/1.0",
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8")


def strip_tags(value):
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def get_latest_issue_url(archive_url, newsletter_path):
    archive_html = fetch(archive_url)
    matches = re.findall(r'href="(' + re.escape(newsletter_path) + r'/(\d{4}-\d{2}-\d{2}))"', archive_html)
    if not matches:
        raise RuntimeError("Could not find the latest TLDR issue in " + archive_url)
    latest_issue_path, latest_issue_date = max(matches, key=lambda match: date.fromisoformat(match[1]))
    return "https://tldr.tech" + latest_issue_path


def parse_issue(issue_url, source_name):
    issue_html = fetch(issue_url)
    pattern = re.compile(
        r'<article class="mt-3">'
        r'<a[^>]*href="([^"]+)"[^>]*>'
        r'<h3>(.*?)</h3>'
        r'</a>'
        r'<div class="newsletter-html">(.*?)</div>'
        r'</article>',
        re.DOTALL,
    )

    stories = []
    seen_urls = set()
    for raw_url, raw_title, raw_description in pattern.findall(issue_html):
        title = strip_tags(raw_title)
        description = strip_tags(raw_description)
        url = html.unescape(raw_url)
        if not title or not description or url in seen_urls:
            continue
        if "(Sponsor)" in title or "advertise" in url:
            continue
        seen_urls.add(url)
        stories.append({
            "title": title,
            "description": description,
            "url": url,
            "sourceName": source_name,
            "sourceUrl": issue_url,
        })
        # Keep every story in the latest issue.

    if not stories:
        raise RuntimeError("Could not parse stories from the latest TLDR AI issue.")
    return stories


def personalize_with_github_models(top_stories):
    token = os.environ.get("GITHUB_MODELS_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        return None

    profile = LEARNING_PROFILE_PATH.read_text(encoding="utf-8") if LEARNING_PROFILE_PATH.exists() else ""
    feedback = {}
    if FEEDBACK_PATH.exists():
        feedback = json.loads(FEEDBACK_PATH.read_text(encoding="utf-8"))
    try:
        ai_but_simple_html = fetch(AI_BUT_SIMPLE_ARCHIVE_URL)
        ai_but_simple_context = "AI But Simple archive is available at " + AI_BUT_SIMPLE_ARCHIVE_URL
        ai_but_simple_context += "\n" + strip_tags(ai_but_simple_html)[:12000]
    except urllib.error.URLError:
        ai_but_simple_context = "AI But Simple archive: " + AI_BUT_SIMPLE_ARCHIVE_URL
    additional_source_context = []
    for source_url in OTHER_SOURCE_URLS:
        try:
            additional_source_context.append(source_url + "\n" + strip_tags(fetch(source_url))[:4000])
        except Exception:
            additional_source_context.append(source_url)
    prompt = (
        "Create a concise daily technology newspaper for Madison. "
        "Return only valid JSON with this shape: "
        '{"topNews":[{"title":"...","description":"...","url":"...","sourceName":"...","sourceUrl":"..."}],'
        '"topNewsBackup":[...],'
        '"technologyToLearn":[...],'
        '"technologyToLearnBackup":[...]}. '
        "Include every supplied TLDR story in topNews: all TLDR AI stories first, then all TLDR Hardware stories. "
        "Within each newsletter group, rank stories by importance to Madison. "
        "For technologyToLearn, recommend at least 20 technologies inspired by IEEE Spectrum, AI But Simple, and the Obsidian learning profile. "
        "For every item, include sourceName and sourceUrl so the reader can verify it. "
        "Use the archive and learning feedback to personalize the ranking. "
        "Prioritize concrete technologies and explain the connection to his existing notes. "
        "Do not invent product claims or URLs. Reuse supplied story URLs and use only authoritative URLs for learning topics.\n\n"
        "Learning profile:\n" + profile + "\n\n"
        "AI But Simple context:\n" + ai_but_simple_context + "\n\n"
        "Additional source context:\n" + "\n\n".join(additional_source_context) + "\n\n"
        "Reader feedback:\n" + json.dumps(feedback, ensure_ascii=False) + "\n\n"
        "Supplied top stories:\n" + json.dumps(top_stories, ensure_ascii=False)
    )
    body = json.dumps({
        "model": "openai/gpt-4o-mini",
        "messages": [
            {"role": "system", "content": "You are a precise technology editor. Return only JSON."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 3500,
    }).encode("utf-8")
    request = urllib.request.Request(
        GITHUB_MODELS_URL,
        data=body,
        method="POST",
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        result = json.loads(response.read().decode("utf-8"))
    content = result["choices"][0]["message"]["content"].strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content)
    personalized = json.loads(content)
    if not isinstance(personalized.get("topNews"), list):
        raise RuntimeError("GitHub Models returned an unexpected Top News shape.")
    if not isinstance(personalized.get("technologyToLearn"), list):
        raise RuntimeError("GitHub Models returned an unexpected Technology to Learn shape.")
    return personalized


def main():
    try:
        ai_issue_url = get_latest_issue_url(AI_ARCHIVES_URL, "/ai")
        hardware_issue_url = get_latest_issue_url(HARDWARE_ARCHIVES_URL, "/hardware")
        ai_issue_date = re.search(r"/ai/(\d{4}-\d{2}-\d{2})$", ai_issue_url).group(1)
        issue_date = ai_issue_date
        delivery_date = datetime.now(ZoneInfo("America/Los_Angeles")).date()
        ai_stories = parse_issue(ai_issue_url, "TLDR AI")
        hardware_stories = parse_issue(hardware_issue_url, "TLDR Hardware")
        top_stories = ai_stories + hardware_stories
        personalized = None
        try:
            personalized = personalize_with_github_models(top_stories)
        except Exception as error:
            print(f"GitHub Models unavailable; using the curated newspaper fallback: {error}", file=sys.stderr)
        payload = {
            "issueDate": delivery_date.isoformat(),
            "dateLabel": delivery_date.strftime("%A, %B %-d, %Y"),
            "sourceIssueDate": issue_date,
            "url": ai_issue_url,
            "hardwareUrl": hardware_issue_url,
            "topNews": personalized["topNews"] if personalized else [],
            "topNewsBackup": personalized.get("topNewsBackup", []) if personalized else [],
            "technologyToLearn": personalized["technologyToLearn"] if personalized else [],
            "technologyToLearnBackup": personalized.get("technologyToLearnBackup", []) if personalized else [],
            "stories": personalized["topNews"] if personalized else [],
        }
        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"Updated {OUTPUT_PATH} with {len(payload['stories'])} TLDR AI stories.")
    except Exception as error:
        print(f"Could not update TLDR AI newspaper: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
