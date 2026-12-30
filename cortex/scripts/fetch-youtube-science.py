#!/usr/bin/env python3
"""
cortex/scripts/fetch-youtube-science.py

Pulls recent science videos for the Cortex newspaper from three sources:
  1. A curated channel list (cortex/cortex-content/youtube-channels.json)
  2. The user's actual YouTube subscriptions (via OAuth)
  3. Newly discovered science channels not already followed

Writes results to cortex/cortex-content/youtube-picks.json for the site
to consume, and keeps a small history file to avoid repeats.

Required env vars:
  CODEX_YOUTUBE                       - YouTube Data API key
  CODEX_YOUTUBE_OAUTH_CLIENT_ID        - OAuth client ID (for subscriptions)
  CODEX_YOUTUBE_OAUTH_CLIENT_SECRET    - OAuth client secret
  CODEX_YOUTUBE_OAUTH_REFRESH_TOKEN    - OAuth refresh token
(The OAuth vars are optional — if missing, subscriptions are skipped and
the script falls back to curated channels + discovery only.)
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

API_KEY = os.environ.get("CODEX_YOUTUBE")
if not API_KEY:
    print("ERROR: CODEX_YOUTUBE env var not set.", file=sys.stderr)
    sys.exit(1)

CLIENT_ID = os.environ.get("CODEX_YOUTUBE_OAUTH_CLIENT_ID")
CLIENT_SECRET = os.environ.get("CODEX_YOUTUBE_OAUTH_CLIENT_SECRET")
REFRESH_TOKEN = os.environ.get("CODEX_YOUTUBE_OAUTH_REFRESH_TOKEN")

MAX_PER_CHANNEL = 2          # recent videos to pull per known channel
MAX_TOTAL_PICKS = 5          # final count of "from channels you follow"
MAX_DISCOVERY_PICKS = 2      # final count of "new channels to try"
LOOKBACK_DAYS = 10           # only consider videos published in this window

CHANNELS_FILE = Path("cortex/cortex-content/youtube-channels.json")
HISTORY_FILE = Path("cortex/cortex-content/youtube-seen.json")
OUTPUT_FILE = Path("cortex/cortex-content/youtube-picks.json")

SEARCH_API = "https://www.googleapis.com/youtube/v3/search"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SUBSCRIPTIONS_API = "https://www.googleapis.com/youtube/v3/subscriptions"

DEFAULT_CHANNELS = {
    "Veritasium": "UCHnyfMqiRRG1u-2MsSQLbXA",
    "Kurzgesagt": "UCsXVk37bltHxD1rDPwtNM8Q",
    "PBS Space Time": "UC7_gcs09iThXybpVgjHZ_7g",
    "SciShow": "UCZYTClx2T1of7BRZ86-8fow",
}

# --- Curated channel list -------------------------------------------------

def load_curated_channels() -> dict[str, str]:
    if CHANNELS_FILE.exists():
        try:
            return json.loads(CHANNELS_FILE.read_text())
        except json.JSONDecodeError:
            print("WARN: youtube-channels.json malformed, using defaults", file=sys.stderr)
    return DEFAULT_CHANNELS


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


def fetch_subscribed_channels(access_token: str) -> dict[str, str]:
    """Returns {channel_title: channel_id} for all subscriptions, paginated."""
    channels: dict[str, str] = {}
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
                channels[title] = channel_id

        page_token = data.get("nextPageToken")
        if not page_token:
            break

    return channels


# --- Fetch recent videos per channel -------------------------------------

def fetch_channel_videos(channel_id: str, published_after: str) -> list[dict]:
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
        videos.append({
            "video_id": vid,
            "title": snippet.get("title", "").strip(),
            "channel": snippet.get("channelTitle", "").strip(),
            "published_at": snippet.get("publishedAt", ""),
            "thumbnail": snippet.get("thumbnails", {}).get("medium", {}).get("url", ""),
            "url": f"https://www.youtube.com/watch?v={vid}",
        })
    return videos


# --- Discovery: channels not already known --------------------------------

def discover_new_channels(exclude_ids: set[str], max_results: int = MAX_DISCOVERY_PICKS) -> list[dict]:
    params = {
        "key": API_KEY,
        "q": "science",
        "type": "channel",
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

    # Merge curated + subscribed channels (name -> id), deduped by id
    channels = load_curated_channels()
    access_token = get_access_token()
    if access_token:
        subscribed = fetch_subscribed_channels(access_token)
        channels = {**channels, **subscribed}

    seen_ids = load_history()
    candidates = []
    for channel_id in channels.values():
        candidates.extend(fetch_channel_videos(channel_id, published_after))

    candidates.sort(key=lambda v: v["published_at"], reverse=True)
    fresh = [v for v in candidates if v["video_id"] not in seen_ids]

    picks = fresh[:MAX_TOTAL_PICKS]
    if len(picks) < MAX_TOTAL_PICKS:
        fallback = [v for v in candidates if v not in picks]
        picks.extend(fallback[: MAX_TOTAL_PICKS - len(picks)])

    # Discovery: new channels not in our known set
    known_channel_ids = set(channels.values())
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