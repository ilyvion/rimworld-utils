#!/usr/bin/env python3
"""Saves all comments on a Steam Workshop item to steam_comments_<item id>_<ddmmyy>.json, newest first.

Uses Steam's Web API and only the standard library. ICommunityService/GetCommentThread
is not in Steam's published API list, so it can change without notice.

Comments carry only their author's Steam ID. Set STEAM_API_KEY to a Steam Web API key
to look up display names; without it, "author" holds the Steam ID.

Nothing is written unless every comment was fetched. Exits with 1 on failure.
"""

from datetime import datetime, timezone
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

WEBAPI_BASE = "https://api.steampowered.com"
HTTP_TIMEOUT = 30
MAX_ATTEMPTS = 5
MAX_RETRY_DELAY = 60
PAGE_DELAY = 1
COMMENTS_PER_PAGE = 500
PLAYERS_PER_REQUEST = 100  # GetPlayerSummaries' limit
WORKSHOP_ITEM_THREAD_TYPE = 5
ERESULT_OK = 1


class SteamError(Exception):
    """A Steam request failed or returned something unusable."""


def retry_delay(retry_after, attempt):
    """Seconds to wait before the next attempt, or None if Steam asks for more than MAX_RETRY_DELAY."""
    if retry_after and retry_after.isdecimal():
        delay = int(retry_after)
        return delay if delay <= MAX_RETRY_DELAY else None
    return min(2 ** (attempt + 1), MAX_RETRY_DELAY)


def call_api(method, params, post=False):
    """Calls a Web API method ("Interface/Method/v1") and returns its "response" object."""
    url = f"{WEBAPI_BASE}/{method}/"
    query = urllib.parse.urlencode(params)
    request = (
        urllib.request.Request(url, data=query.encode("ascii"))
        if post
        else urllib.request.Request(f"{url}?{query}")
    )

    for attempt in range(MAX_ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
                eresult = response.headers.get("x-eresult")
                body = response.read()
            if eresult is not None and int(eresult) != ERESULT_OK:
                raise SteamError(f"{method} failed with Steam result code {eresult}")
            return json.loads(body)["response"]
        except urllib.error.HTTPError as error:
            problem = f"HTTP {error.code}"
            if error.code != 429 and error.code < 500:
                raise SteamError(f"{method} failed: {problem}") from error
            delay = retry_delay(error.headers.get("Retry-After"), attempt)
        except (OSError, http.client.HTTPException) as error:
            problem = str(error) or type(error).__name__
            delay = retry_delay(None, attempt)
        except (ValueError, KeyError) as error:
            raise SteamError(f"{method} returned an unexpected response") from error

        if delay is None:
            raise SteamError(f"{method} failed: {problem}, and Steam asks for a longer wait; try again later")
        if attempt + 1 < MAX_ATTEMPTS:
            print(f"{method}: {problem}; retrying in {delay} s", file=sys.stderr)
            time.sleep(delay)

    raise SteamError(f"{method} failed after {MAX_ATTEMPTS} attempts: {problem}")


def fetch_owner_id(item_id):
    response = call_api(
        "ISteamRemoteStorage/GetPublishedFileDetails/v1",
        {"itemcount": 1, "publishedfileids[0]": item_id},
        post=True,
    )
    details = (response.get("publishedfiledetails") or [{}])[0]
    if details.get("result") != ERESULT_OK or not details.get("creator"):
        raise SteamError(f"Workshop item {item_id} was not found or is not public")
    return details["creator"]


def fetch_comments(owner_id, item_id):
    comments = {}
    start = 0
    while True:
        thread = {
            "steamid": owner_id,
            "comment_thread_type": WORKSHOP_ITEM_THREAD_TYPE,
            "gidfeature": item_id,
            "start": start,
            "count": COMMENTS_PER_PAGE,
        }
        response = call_api(
            "ICommunityService/GetCommentThread/v1",
            {"input_json": json.dumps(thread)},
            post=True,
        )
        if "total_count" not in response:
            raise SteamError("Steam's response has no comment count")
        total = response["total_count"]
        page = response.get("comments", [])
        # Keyed by ID: a comment posted during the run shifts older ones onto the next page.
        comments.update((comment["gidcomment"], comment) for comment in page)
        start += len(page)
        if not page or start >= total:
            break
        time.sleep(PAGE_DELAY)

    if len(comments) < total:
        raise SteamError(f"Got only {len(comments)} of {total} comments")
    return sorted(comments.values(), key=lambda comment: comment["timestamp"], reverse=True)


def fetch_player_names(steam_ids, api_key):
    names = {}
    for start in range(0, len(steam_ids), PLAYERS_PER_REQUEST):
        if start:
            time.sleep(PAGE_DELAY)
        batch = steam_ids[start : start + PLAYERS_PER_REQUEST]
        response = call_api(
            "ISteamUser/GetPlayerSummaries/v2",
            {"key": api_key, "steamids": ",".join(batch)},
        )
        names.update((player["steamid"], player["personaname"]) for player in response["players"])
    return names


def main():
    if len(sys.argv) != 2 or not sys.argv[1].isdecimal():
        print(f"Usage: {sys.argv[0]} <Workshop item ID>", file=sys.stderr)
        return 1
    item_id = sys.argv[1]

    try:
        comments = fetch_comments(fetch_owner_id(item_id), item_id)
        api_key = os.environ.get("STEAM_API_KEY")
        names = {}
        if api_key:
            names = fetch_player_names(sorted({comment["steamid"] for comment in comments}), api_key)
    except SteamError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    output = [
        {
            "timestamp": datetime.fromtimestamp(comment["timestamp"], timezone.utc).isoformat(),
            "text": comment.get("text", ""),
            "author": names.get(comment["steamid"], comment["steamid"]),
            "author_link": f"https://steamcommunity.com/profiles/{comment['steamid']}",
        }
        for comment in comments
    ]
    path = f"steam_comments_{item_id}_{datetime.now().strftime('%d%m%y')}.json"
    with open(path, "w", encoding="utf-8") as json_file:
        json.dump(output, json_file, indent=4, ensure_ascii=False)
    print(f"Saved {len(output)} comments to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
