#!/usr/bin/env python3
"""
cortex/scripts/fetch-youtube-science.py

Pulls recent videos for the Cortex newspaper, grouped into three
categories (Tech / Science / Business), from three sources:
  1. A curated channel list (cortex/cortex-content/youtube-channels.json)
  2. The user's actual YouTube subscriptions (via OAuth) — classified
     into a category by a keyword heuristic, since subscriptions carry
     no category metadata of their own
  3. Newly discovered science channels not already followed

Writes results to cortex/cortex-content/youtube-picks.json for the site
to consume, and keeps a small history file to avoid repeats.
"""

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

# --- Config -------------------------------------------------------------

API_KEY = os.environ.get("CODEX_YOUTUBE_DATA_API")
if not API_KEY:
    print("ERROR: CODEX_YOUTUBE_DATA_API env var not set.", file=sys.stderr)
    sys.exit(1)

CLIENT_ID = os.environ.get("CODEX_YOUTUBE_OAUTH_CLIENT_ID")
CLIENT_SECRET = os.environ.get("CODEX_YOUTUBE_OAUTH_CLIENT_SECRET")
REFRESH_TOKEN = os.environ.get("CODEX_YOUTUBE_OAUTH_REFRESH_TOKEN")

MAX_PER_CHANNEL = 2          # recent videos to pull per known channel
MAX_PER_CATEGORY = 5         # final count of picks per category
MAX_DISCOVERY_PICKS = 2      # final count of "new channels to try"
LOOKBACK_DAYS = 10           # only consider videos published in this window

CATEGORIES = ["Tech", "Science", "Business"]

CHANNELS_FILE = Path("cortex/cortex-content/youtube-channels.json")
HISTORY_FILE = Path("cortex/cortex-content/youtube-seen.json")
OUTPUT_FILE = Path("cortex/cortex-content/youtube-picks.json")

SEARCH_API = "https://www.googleapis.com/youtube/v3/search"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SUBSCRIPTIONS_API = "https://www.googleapis.com/youtube/v3/subscriptions"

# name -> {channel_id, category, genre}
DEFAULT_CHANNELS = {
    "Veritasium": {"channel_id": "UCHnyfMqiRRG1u-2MsSQLbXA", "category": "Science", "genre": "Physics"},
    "Kurzgesagt": {"channel_id": "UCsXVk37bltHxD1rDPwtNM8Q", "category": "Science", "genre": "General Science"},
    "PBS Space Time": {"channel_id": "UC7_gcs09iThXybpVgjHZ_7g", "category": "Science", "genre": "Physics"},
    "SciShow": {"channel_id": "UCZYTClx2T1of7BRZ86-8fow", "category": "Science", "genre": "General Science"},
    "MKBHD": {"channel_id": "UCBJycsmduvYEL83R_U4JriQ", "category": "Tech", "genre": "Product Reviews"},
    "The Verge": {"channel_id": "UCddiUEpeqJcYeBxX1IVBKvQ", "category": "Tech", "genre": "Tech News"},
    "Business Insider": {"channel_id": "UCcyq283he07B7_KUX07mmtA", "category": "Business", "genre": "Entrepreneurship"},
}

# Fallback keyword classifier for channels we have no metadata for
# (mainly: the user's live YouTube subscriptions, which carry no
# category/genre of their own).
_CATEGORY_KEYWORDS = {
    "Business": ["business insider", "bloomberg", "cnbc", "forbes", "entrepreneur", "wsj", "yahoo finance"],
    "Tech": ["mkbhd", "the verge", "techcrunch", "wired", "linus tech", "unbox", "engadget", "ars technica"],
}
_GENRE_KEYWORDS = {
    "Physics": ["space", "universe", "physics", "particle", "quantum", "relativity"],
    "Biology": ["brain", "alzheimer", "biology", "cell", "dna", "genetic"],
    "Entrepreneurship": ["business", "startup", "founder", "credit card", "entrepreneur"],
    "Product Reviews": ["review", "unboxing", "hands-on", "hands on"],
    "Tech News": ["tech news", "announc", "launch"],
}


def classify_channel(channel_name: str) -> str:
    name = channel_name.lower()
    for category, keywords in _CATEGORY_KEYWORDS.items():
        if any(kw in name for kw in keywords):
            return category
    return "Science"  # default: this feed started life as a science feed


def classify_genre(title: str) -> str:
    text = title.lower()
    for genre, keywords in _GENRE_KEYWORDS.items():
        if any(kw in text for kw in keywords):
            return genre
    return "General"


# --- Curated channel list -------------------------------------------------

def load_curated_channels() -> dict[str, dict]:
    """Returns {name: {channel_id, category, genre}}.

    Supports both the new object format and the old flat
    name -> channel_id format (treated as Science/General so existing
    files don't break).
    """
    if not CHANNELS_FILE.exists():
        return dict(DEFAULT_CHANNELS)
    try:
        raw = json.loads(CHANNELS_FILE.read_text())
    except json.JSONDecodeError:
        print("WARN: youtube-channels.json malformed, using defaults", file=sys.stderr)
        return dict(DEFAULT_CHANNELS)

    channels = {}
    for name, value in raw.items():
        if isinstance(value, str):
            # old format: name -> channel_id
            channels[name] = {"channel_id": value, "category": "Science", "genre": "General"}
        elif isinstance(value, dict) and "channel_id" in value:
            channels[name] = {
                "channel_id": value["channel_id"],
                "category": value.get("category", "Science"),
                "genre": value.get("genre", "General"),
            }
    return channels or dict(DEFAULT_CHANNELS)


# --- OAuth: subscriptions -------------------------------------------------

def get_access_token() -> str | None:
    if not (CLIENT_ID and CLIENT_SECRET and REFRESH_TOKEN):
        print("INFO: OAuth env vars not set, skipping subscriptions fetch", file=sys.stderr)
        return None
    data = urlencode({
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "refresh_token": REFRESH_TOKEN,
        "grant_type": "refresh_token",
    }).encode()
    req = Request(TOKEN_URL, data=data, method="POST")
    try:
        with urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode())["access_token"]
    except (HTTPError, URLError) as e:
        print(f"WARN: couldn't refresh access token: {e}", file=sys.stderr)
        return None


def fetch_subscribed_channels(access_token: str) -> dict[str, dict]:
    """Returns {channel_title: {channel_id, category, genre}} for all
    subscriptions, paginated. Category/genre are guessed by keyword
    since subscriptions carry no metadata of their own."""
    channels: dict[str, dict] = {}
    page_token = None
    while True:
        params = {"part": "snippet", "mine": "true", "maxResults": 50}
        if page_token:
            params["pageToken"] = page_token
        url = f"{SUBSCRIPTIONS_API}?{urlencode(params)}"
        req = Request(url, headers={"Authorization": f"Bearer {access_token}"})
        try:
            with urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode())
        except (HTTPError, URLError) as e:
            print(f"WARN: subscriptions fetch failed: {e}", file=sys.stderr)
            break

        for item in data.get("items", []):
            snippet = item["snippet"]
            title = snippet.get("title", "")
            channel_id = snippet.get("resourceId", {}).get("channelId")
            if channel_id:
                channels[title] = {
                    "channel_id": channel_id,
                    "category": classify_channel(title),
                    "genre": None,  # filled in per-video from the title instead
                }

        page_token = data.get("nextPageToken")
        if not page_token:
            break

    return channels


# --- Fetch recent videos per channel -------------------------------------

def fetch_channel_videos(channel_id: str, category: str, genre: str | None, published_after: str) -> list[dict]:
    params = {
        "key": API_KEY,
        "channelId": channel_id,
        "part": "snippet",
        "order": "date",
        "type": "video",
        "maxResults": MAX_PER_CHANNEL,
        "publishedAfter": published_after,
    }
    url = f"{SEARCH_API}?{urlencode(params)}"
    try:
        with urlopen(url, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (HTTPError, URLError) as e:
        print(f"WARN: HTTP error for channel {channel_id}: {e}", file=sys.stderr)
        return []

    videos = []
    for item in data.get("items", []):
        vid = item["id"].get("videoId")
        if not vid:
            continue
        snippet = item["snippet"]
        title = snippet.get("title", "").strip()
        videos.append({
            "video_id": vid,
            "title": title,
            "channel": snippet.get("channelTitle", "").strip(),
            "channel_id": channel_id,
            "channelUrl": f"https://www.youtube.com/channel/{channel_id}",
            "published_at": snippet.get("publishedAt", ""),
            "thumbnail": snippet.get("thumbnails", {}).get("medium", {}).get("url", ""),
            "url": f"https://www.youtube.com/watch?v={vid}",
            "category": category,
            "genre": genre or classify_genre(title),
        })
    return videos


# --- Discovery: channels not already known --------------------------------

def discover_new_channels(exclude_ids: set[str], max_results: int = MAX_DISCOVERY_PICKS) -> list[dict]:
    params = {
        "key": API_KEY,
        "q": "science",
        "type": "channel",
        "part": "snippet",
        "order": "relevance",
        "maxResults": max_results + len(exclude_ids),
    }
    url = f"{SEARCH_API}?{urlencode(params)}"
    try:
        with urlopen(url, timeout=15) as resp:
            data = json.loads(resp.read().decode())
    except (HTTPError, URLError) as e:
        print(f"WARN: discovery search failed: {e}", file=sys.stderr)
        return []

    found = []
    for item in data.get("items", []):
        cid = item["id"].get("channelId")
        if cid and cid not in exclude_ids:
            found.append({
                "channel_id": cid,
                "title": item["snippet"]["title"],
                "description": item["snippet"].get("description", "").strip(),
                "url": f"https://www.youtube.com/channel/{cid}",
            })
        if len(found) >= max_results:
            break
    return found


# --- History (dedup) -------------------------------------------------

def load_history() -> set[str]:
    if HISTORY_FILE.exists():
        try:
            return set(json.loads(HISTORY_FILE.read_text()).get("seen_ids", []))
        except (json.JSONDecodeError, OSError):
            return set()
    return set()


def save_history(seen_ids: set[str]) -> None:
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    trimmed = list(seen_ids)[-500:]  # cap growth
    HISTORY_FILE.write_text(json.dumps({"seen_ids": trimmed}, indent=2))


# --- Main -------------------------------------------------------------

def main() -> None:
    published_after = (
        datetime.now(timezone.utc) - timedelta(days=LOOKBACK_DAYS)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Merge curated + subscribed channels (name -> {channel_id, category, genre}),
    # deduped by channel_id (curated entries win so you can override a
    # subscription's guessed category).
    channels = load_curated_channels()
    access_token = get_access_token()
    if access_token:
        subscribed = fetch_subscribed_channels(access_token)
        known_ids = {c["channel_id"] for c in channels.values()}
        for name, info in subscribed.items():
            if info["channel_id"] not in known_ids:
                channels[name] = info

    seen_ids = load_history()
    candidates = []
    for info in channels.values():
        candidates.extend(
            fetch_channel_videos(info["channel_id"], info["category"], info.get("genre"), published_after)
        )

    candidates.sort(key=lambda v: v["published_at"], reverse=True)

    picks: list[dict] = []
    for category in CATEGORIES:
        cat_candidates = [v for v in candidates if v["category"] == category]
        fresh = [v for v in cat_candidates if v["video_id"] not in seen_ids]
        cat_picks = fresh[:MAX_PER_CATEGORY]
        if len(cat_picks) < MAX_PER_CATEGORY:
            fallback = [v for v in cat_candidates if v not in cat_picks]
            cat_picks.extend(fallback[: MAX_PER_CATEGORY - len(cat_picks)])
        picks.extend(cat_picks)

    # Discovery: new channels not in our known set
    known_channel_ids = {info["channel_id"] for info in channels.values()}
    discoveries = discover_new_channels(known_channel_ids)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(json.dumps({
        "youtube_picks": picks,
        "youtube_discoveries": discoveries,
    }, indent=2))

    seen_ids.update(v["video_id"] for v in picks)
    save_history(seen_ids)

    print(f"Wrote {len(picks)} picks and {len(discoveries)} discoveries to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()