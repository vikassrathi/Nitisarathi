"""
Government scheme news

GET /api/news?language=hi|en   Latest Press Information Bureau (PIB) releases about welfare schemes.

Read live (no key) from two public RSS feeds, cached for 30 minutes:
- Press Information Bureau releases that are about welfare (marked "official")
- Google News search for scheme news from the last week
Headlines naming a scheme in our catalogue are tagged with it. If the feeds
can't be reached (e.g. an offline Docker demo) the list is empty and the UI
shows official links instead.
"""
import logging
import re
import time
import urllib.parse
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET
from typing import Any, Dict, List

import httpx
from fastapi import APIRouter

logger = logging.getLogger(__name__)
router = APIRouter()

FEEDS = {
    "en": "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3",
    "hi": "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=2&Regid=3&reg=48",
}
SEARCH = {
    "en": ("government scheme yojana India when:7d", "hl=en-IN&gl=IN&ceid=IN:en"),
    "hi": ("सरकारी योजना when:7d", "hl=hi&gl=IN&ceid=IN:hi"),
}
MAX_ITEMS = 40
CACHE_SECONDS = 30 * 60
_cache: Dict[str, Dict[str, Any]] = {}

WELFARE_WORDS = [
    "yojana", "scheme", "pension", "kisan", "farmer", "ayushman", "awas", "ration", "scholarship", "welfare",
    "beneficiar", "self help group", "mgnrega", "rozgar", "ujjwala", "jan dhan", "dbt",
    "garib", "garib kalyan", "anganwadi", "maternity", "e-shram", "svanidhi", "vishwakarma", "mudra", "skill", "lakhpati",
    "योजना", "पेंशन", "किसान", "आयुष्मान", "आवास", "राशन", "छात्रवृत्ति", "लाभार्थी", "स्वयं सहायता",
    "रोज़गार", "रोजगार", "उज्ज्वला", "जन धन", "बीमा", "गरीब", "आंगनवाड़ी", "मातृ", "श्रम", "स्वनिधि", "विश्वकर्मा",
    "कौशल", "लखपति", "अन्न",
]


def _scheme_tags(title: str) -> List[Dict[str, str]]:
    """Schemes from our catalogue that a headline mentions (by short, full or Hindi name)."""
    from backend.routers.schemes import get_all_schemes

    low = title.lower()
    tags = []
    for s in get_all_schemes():
        names = [s.get("name"), s.get("full_name"), s.get("name_hi")]
        for n in names:
            n = (n or "").lower().strip()
            if len(n) >= 4 and n in low:
                tags.append({"scheme_id": s.get("scheme_id"), "name": s.get("name"), "name_hi": s.get("name_hi")})
                break
    return tags


def _get(url: str) -> ET.Element:
    with httpx.Client(timeout=12, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (NitiSarathi news)"}) as c:
        response = c.get(url)
        response.raise_for_status()
    return ET.fromstring(response.content.lstrip(b"\xef\xbb\xbf"))


def _timestamp(text: str) -> int:
    try:
        return int(parsedate_to_datetime(text).timestamp())
    except (TypeError, ValueError):
        return 0


def _items(root: ET.Element, official: bool) -> List[Dict[str, Any]]:
    items = []
    for item in root.iter("item"):
        title = re.sub(r"\s+", " ", (item.findtext("title") or "")).strip()
        link = (item.findtext("link") or "").strip()
        if not link or len(title) < 15 or " " not in title:
            continue  # empty or junk titles ("BlogDescription")
        source = (item.findtext("source") or "").strip()
        if source and title.endswith(f" - {source}"):
            title = title[: -len(source) - 3].strip()  # Google News appends " - Publisher"
        tags = _scheme_tags(title)
        welfare = bool(tags) or any(w in title.lower() for w in WELFARE_WORDS)
        if official and not welfare:
            continue  # PIB publishes everything; keep only welfare news
        is_pib = official or "pib.gov.in" in source
        items.append({"title": title, "link": link, "schemes": tags, "official": is_pib,
                      "source": "PIB" if is_pib else (source or None),
                      "published": _timestamp(item.findtext("pubDate") or "")})
    return items


def _fetch(language: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    errors = 0
    try:
        items += _items(_get(FEEDS[language]), official=True)
    except Exception as e:
        errors += 1
        logger.warning("PIB feed failed: %s", e)
    try:
        query, params = SEARCH[language]
        items += _items(_get(f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&{params}"), official=False)
    except Exception as e:
        errors += 1
        logger.warning("News search failed: %s", e)
    if errors == 2:
        raise RuntimeError("no news source reachable")
    seen, unique = set(), []
    for item in sorted(items, key=lambda x: -x["published"]):
        key = re.sub(r"\W+", "", item["title"].lower())[:60]
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique[:MAX_ITEMS]


@router.get("/news")
def news(language: str = "hi"):
    language = language if language in FEEDS else "hi"
    cached = _cache.get(language)
    if cached and time.time() - cached["at"] < CACHE_SECONDS:
        return cached["data"]
    try:
        items = _fetch(language)
        data = {"available": True, "items": items,
                "fetched_at": int(time.time())}
        _cache[language] = {"at": time.time(), "data": data}
        return data
    except Exception as e:
        logger.warning("News feed unavailable: %s", e)
        if cached:
            return cached["data"]  # stale is better than nothing
        return {"available": False, "items": []}
