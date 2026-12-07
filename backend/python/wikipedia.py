"""Import Wikipedia article titles and pageview counts for rarity scoring."""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


USER_AGENT = (
    "Krillion2/1.0 "
    "(https://github.com/rlchisholm-lab/Krillion.2)"
)
PAGEVIEW_SOURCE = "Wikipedia pageviews (enwiki, last 30 days)"


def _get_json(url: str) -> dict:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def fetch_category_pageviews(category: str, limit: int = 200) -> list[tuple[str, int]]:
    """Fetch up to ``limit`` article titles and their recent English Wikipedia views."""
    category = category.strip()
    if category.startswith("Category:"):
        category = category[len("Category:"):].strip()
    if not category:
        raise ValueError("Enter a Wikipedia category name.")
    if not 1 <= limit <= 1000:
        raise ValueError("Article limit must be between 1 and 1000.")

    titles = []
    continuation = None
    while len(titles) < limit:
        parameters = {
            "action": "query",
            "list": "categorymembers",
            "cmtitle": f"Category:{category.replace(' ', '_')}",
            "cmnamespace": "0",
            "cmlimit": min(500, limit - len(titles)),
            "format": "json",
        }
        if continuation:
            parameters["cmcontinue"] = continuation
        data = _get_json(
            "https://en.wikipedia.org/w/api.php?" + urlencode(parameters)
        )
        titles.extend(
            item["title"]
            for item in data.get("query", {}).get("categorymembers", [])
            if isinstance(item.get("title"), str)
        )
        continuation = data.get("continue", {}).get("cmcontinue")
        if not continuation:
            break

    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    start = yesterday - timedelta(days=29)
    start_date = start.strftime("%Y%m%d")
    end_date = yesterday.strftime("%Y%m%d")
    results = []
    for index, title in enumerate(titles):
        if index:
            time.sleep(0.1)
        encoded_title = quote(title.replace(" ", "_"), safe="")
        url = (
            "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
            f"en.wikipedia/all-access/all-agents/{encoded_title}/daily/"
            f"{start_date}/{end_date}"
        )
        data = _get_json(url)
        views = sum(
            item.get("views", 0)
            for item in data.get("items", [])
            if isinstance(item.get("views"), int)
        )
        if views > 0:
            results.append((title, views))
    return results
