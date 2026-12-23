#!/usr/bin/env python3

import html
import json
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path
import os
import urllib.error


ARCHIVES_URL = "https://tldr.tech/ai/archives"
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


def get_latest_issue_url():
    archive_html = fetch(ARCHIVES_URL)
    match = re.search(r'href="(/ai/\d{4}-\d{2}-\d{2})"', archive_html)
    if not match:
        raise RuntimeError("Could not find the latest TLDR AI issue in the archive.")
    return "https://tldr.tech" + match.group(1)


def parse_issue(issue_url):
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
            "sourceName": "TLDR AI",
            "sourceUrl": issue_url,
        })
        if len(stories) == 5:
            break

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
        '{"topNews":[{"title":"...","description":"...","url":"..."}],'
        '"technologyToLearn":[{"title":"...","description":"...","url":"..."}]}. '
        "Use exactly 5 items in each list. "
        "For topNews, rank the supplied TLDR AI stories by importance to Madison and keep factual descriptions concise. "
        "For technologyToLearn, recommend technologies he should learn next based on the learning profile. "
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
    if len(personalized.get("topNews", [])) != 5 or len(personalized.get("technologyToLearn", [])) != 5:
        raise RuntimeError("GitHub Models returned an unexpected newspaper shape.")
    return personalized


def main():
    try:
        issue_url = get_latest_issue_url()
        issue_date = re.search(r"/ai/(\d{4}-\d{2}-\d{2})$", issue_url).group(1)
        parsed_date = date.fromisoformat(issue_date)
        top_stories = parse_issue(issue_url)
        personalized = None
        try:
            personalized = personalize_with_github_models(top_stories)
        except Exception as error:
            print(f"GitHub Models unavailable; using the curated newspaper fallback: {error}", file=sys.stderr)
        learn_topics = [
            {
                "title": "MRDIMM",
                "description": "Explore next-generation DIMM signaling and buffering to understand how server memory bandwidth is expanding beyond DDR5.",
                "url": "https://www.google.com/search?q=MRDIMM+memory+architecture",
                "sourceName": "JEDEC",
                "sourceUrl": "https://www.jedec.org/",
            },
            {
                "title": "Compute Express Link (CXL)",
                "description": "Learn how CXL unifies CPU, accelerator, memory, and storage resources through a coherent interconnect.",
                "url": "https://www.computeexpresslink.org/",
                "sourceName": "CXL Consortium",
                "sourceUrl": "https://www.computeexpresslink.org/",
            },
            {
                "title": "HBM and 2.5D/3D Packaging",
                "description": "Study stacked memory, silicon interposers, and TSV-based packaging—the physical systems behind high-bandwidth AI accelerators.",
                "url": "https://www.google.com/search?q=HBM+2.5D+3D+packaging+TSV",
                "sourceName": "IEEE",
                "sourceUrl": "https://ieee.org/",
            },
            {
                "title": "Silicon Photonics",
                "description": "Learn how optical modulators and photonic links can move data between chips with lower latency and better scale.",
                "url": "https://www.google.com/search?q=silicon+photonics+chip+interconnect",
                "sourceName": "IEEE",
                "sourceUrl": "https://ieee.org/",
            },
            {
                "title": "Inference Disaggregation",
                "description": "Compare separate prefill and decode infrastructure, KV-cache transfer, routing, and memory-bound decode accelerators.",
                "url": "https://www.google.com/search?q=inference+disaggregation+prefill+decode",
                "sourceName": "Google Research",
                "sourceUrl": "https://research.google/",
            },
            {
                "title": "KV Cache and Speculative Decoding",
                "description": "Deepen your inference optimization knowledge through cache reuse, draft models, verification, and serving tradeoffs.",
                "url": "https://www.google.com/search?q=KV+cache+speculative+decoding",
                "sourceName": "NVIDIA",
                "sourceUrl": "https://developer.nvidia.com/blog/",
            },
            {
                "title": "Chiplets and Advanced Packaging",
                "description": "Study die partitioning, interposers, redistribution layers, and thermal constraints in multi-die systems.",
                "url": "https://www.google.com/search?q=chiplet+advanced+packaging+interposer",
                "sourceName": "SemiEngineering",
                "sourceUrl": "https://semiengineering.com/",
            },
            {
                "title": "GQA and Sparse Attention",
                "description": "Explore memory-efficient attention, shared KV heads, sparse key selection, and the serving implications for long contexts.",
                "url": "https://www.google.com/search?q=grouped+query+attention+sparse+attention",
                "sourceName": "AI But Simple",
                "sourceUrl": "https://www.aibutsimple.com/archive",
            },
        ]
        payload = {
            "issueDate": issue_date,
            "dateLabel": parsed_date.strftime("%A, %B %-d, %Y"),
            "url": issue_url,
            "topNews": (personalized["topNews"] if personalized else top_stories)[:5],
            "technologyToLearn": (personalized["technologyToLearn"] if personalized else learn_topics)[:5],
            "stories": (personalized["topNews"] if personalized else top_stories)[:5],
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
