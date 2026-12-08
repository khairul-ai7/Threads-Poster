"""Fetch fresh Malaysian current-affairs metadata from publisher RSS feeds.

Only titles, short feed descriptions, publication timestamps and canonical links
are used. Article bodies are not scraped or republished.
"""
from __future__ import annotations

import email.utils
import html
import os
import random
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

FEEDS = (
    ("BERNAMA", "https://www.bernama.com/en/rssfeed.php/", ("bernama.com",)),
    ("Malay Mail", "https://www.malaymail.com/rss/malaysia", ("malaymail.com",)),
    ("Malaysiakini", "https://www.malaysiakini.com/en/rss/news.rss", ("malaysiakini.com",)),
)

MAX_AGE_HOURS = max(1, int(os.getenv("CURRENT_AFFAIRS_MAX_AGE_HOURS", "24")))
MAX_ITEMS_PER_FEED = 30
REQUEST_TIMEOUT = 15

# Avoid turning breaking tragedies, crime allegations or graphic incidents into
# engagement bait. The feature focuses on civic, economic and everyday issues.
SENSITIVE_TERMS = re.compile(
    r"\b(?:murder|rape|sexual assault|suicide|dead|death|died|killed|fatal|"
    r"mass casualty|shooting|stabbing|bombing|explosion|kidnap|abduct|"
    r"robbery|assault|abuse|victim|injured|crash that kills|allegedly|"
    r"alleged|charged with|arrested for|guilty of)\b",
    re.IGNORECASE,
)


def _local_name(tag: str) -> str:
    return str(tag).rsplit("}", 1)[-1].casefold()


def _child_text(element, names):
    wanted = {name.casefold() for name in names}
    for child in list(element):
        if _local_name(child.tag) in wanted:
            return "".join(child.itertext()).strip()
    return ""


def _clean(value: str, limit: int = 1200) -> str:
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value[:limit]


def _parse_date(value: str):
    value = str(value or "").strip()
    if not value:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _canonical_link(raw_link: str, feed_url: str, allowed_domains):
    raw_link = html.unescape(str(raw_link or "")).strip()
    if not raw_link:
        return ""
    link = urllib.parse.urljoin(feed_url, raw_link)
    parsed = urllib.parse.urlsplit(link)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not any(
        host == domain or host.endswith("." + domain)
        for domain in allowed_domains
    ):
        return ""
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ""))


def parse_feed(xml_content, publisher, feed_url, allowed_domains, now=None, max_age_hours=None):
    """Parse one RSS/Atom feed and return fresh, safe article metadata only."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    max_age = max_age_hours if max_age_hours is not None else MAX_AGE_HOURS
    cutoff = now - timedelta(hours=max_age)
    try:
        root = ET.fromstring(xml_content)
    except (ET.ParseError, TypeError, ValueError):
        return []

    entries = [
        element for element in root.iter()
        if _local_name(element.tag) in {"item", "entry"}
    ]
    results = []
    for entry in entries[:MAX_ITEMS_PER_FEED]:
        title = _clean(_child_text(entry, ("title",)), 300)
        summary = _clean(
            _child_text(entry, ("description", "summary", "encoded", "content")),
            900,
        )
        raw_link = _child_text(entry, ("link",))
        if not raw_link:
            for child in list(entry):
                if _local_name(child.tag) == "link":
                    raw_link = child.attrib.get("href", "")
                    if raw_link:
                        break
        raw_date = _child_text(
            entry, ("pubDate", "published", "updated", "date", "pubdate")
        )
        published = _parse_date(raw_date)
        link = _canonical_link(raw_link, feed_url, allowed_domains)

        if not title or not published or not link:
            continue
        if published < cutoff or published > now + timedelta(minutes=5):
            continue
        if SENSITIVE_TERMS.search(title + " " + summary):
            continue

        results.append({
            "title": title,
            "summary": summary,
            "publisher": publisher,
            "published_at": published.isoformat(timespec="seconds"),
            "url": link,
        })
    return results


def fetch_current_issues(exclude_urls=None, now=None):
    """Fetch recent Malaysia stories; failed feeds do not stop other feeds."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    excluded = {str(url).strip() for url in (exclude_urls or []) if str(url).strip()}
    collected = []

    for publisher, feed_url, allowed_domains in FEEDS:
        request = urllib.request.Request(
            feed_url,
            headers={
                "User-Agent": "ThreadsCurrentAffairsBot/1.0 (RSS metadata reader)",
                "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
                payload = response.read(2_000_000)
            collected.extend(parse_feed(
                payload, publisher, feed_url, allowed_domains, now=now
            ))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            print(f"[CURRENT-AFFAIRS][WARN] Feed {publisher} tidak dapat dibaca: {exc}")

    unique = {}
    for item in collected:
        if item["url"] in excluded:
            continue
        key = re.sub(r"[^a-z0-9]+", " ", item["title"].casefold()).strip()
        if key not in unique or item["published_at"] > unique[key]["published_at"]:
            unique[key] = item

    return sorted(
        unique.values(),
        key=lambda item: item["published_at"],
        reverse=True,
    )


def choose_current_issue(issues):
    """Pick among the five newest eligible stories to avoid a rigid feed order."""
    candidates = list(issues or [])[:5]
    return random.choice(candidates) if candidates else None
