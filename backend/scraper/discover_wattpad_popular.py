"""Discover popular Wattpad stories with strict metadata content filtering.

Rank eligible, previously unseen stories by reads, then votes and comments.
Expand through related tag listings; never pad a shortfall with unchecked URLs.
Run from backend: python -m scraper.discover_wattpad_popular --help
"""

from __future__ import annotations

import csv
import argparse
import gzip
import hashlib
import json
import math
import os
import re
import time
import unicodedata
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urljoin, urlparse, urlunparse

import httpx
from curl_cffi import requests as browser_requests
from selectolax.parser import HTMLParser

from scraper.wattpad import BASE_URL, HEADERS, parse_wattpad
from scraper.content_policy import find_policy_violations


# ---------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------

TARGET = 1000
BACKEND = Path(__file__).resolve().parents[1]
CACHE_DIR = BACKEND.parent / "data" / "raw" / "wattpad-discovery"
MAX_LISTING_PAGES = 400

REQUEST_DELAY = 2.0

# Wattpad discovery surfaces, covering the general feed plus Wattpad's
# own genre/category pages so the pool spans genres from the start.
# The exact HTML can change, so discovery is link-driven rather than
# dependent on a single CSS selector. If Wattpad renames a category
# slug, that one seed simply fails to crawl (logged, not fatal) while
# the rest of the discovery still runs.
POPULAR_SEED_URLS = [
    f"{BASE_URL}/stories",
    f"{BASE_URL}/stories/romance",
    f"{BASE_URL}/stories/fantasy",
    f"{BASE_URL}/stories/adventure",
    f"{BASE_URL}/stories/mystery",
    f"{BASE_URL}/stories/thriller",
    f"{BASE_URL}/stories/horror",
    f"{BASE_URL}/stories/science-fiction",
    f"{BASE_URL}/stories/paranormal",
    f"{BASE_URL}/stories/humor",
    f"{BASE_URL}/stories/teenfiction",
    f"{BASE_URL}/stories/historicalfiction",
    f"{BASE_URL}/stories/werewolf",
    f"{BASE_URL}/stories/classics",
    f"{BASE_URL}/stories/generalfiction",
    f"{BASE_URL}/stories/chicklit",
    f"{BASE_URL}/stories/fanfiction",
]

# ---------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------

@dataclass
class Candidate:
    url: str
    story_id: int | None
    title: str | None
    synopsis: str | None
    author: str = ""
    genres: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

    read_count: int | None = None
    vote_count: int | None = None
    comment_count: int | None = None

    popularity_hits: int = 0
    popularity_score: float = 0.0

    quality_reasons: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------
# URL discovery
# ---------------------------------------------------------------------

def canonical_story_url(url: str) -> str | None:
    absolute = urljoin(BASE_URL, url)
    parsed = urlparse(absolute)

    if parsed.netloc.lower() not in {"www.wattpad.com", "wattpad.com"}:
        return None

    match = re.match(
        r"^/story/(\d+)(?:-[^/?#]+)?/?$",
        parsed.path,
        flags=re.IGNORECASE,
    )

    if not match:
        return None

    path = f"/story/{int(match.group(1))}"

    return urlunparse(("https", "www.wattpad.com", path, "", "", ""))


PROXY_URL = None


class DiscoveryChallengeError(httpx.RequestError):
    """Wattpad served a browser challenge instead of the requested page."""


def is_challenge(response) -> bool:
    return (
        response.headers.get("cf-mitigated", "").casefold() == "challenge"
        or bool(re.search(
            r"<title[^>]*>\s*Just a moment(?:\.\.\.|\u2026)?\s*</title>",
            response.text,
            re.IGNORECASE,
        ))
        or "window._cf_chl_opt" in response.text
    )


class DiscoveryClient:
    """Reuse connections/cookies and switch transport once if HTTP is refused."""

    def __init__(self, cache_dir: Path | None = None):
        self.direct = httpx.Client(headers=HEADERS, follow_redirects=True, timeout=20)
        self.browser = None
        self.proxy = PROXY_URL
        self.cache_dir = cache_dir

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.direct.close()
        if self.browser is not None:
            self.browser.close()

    def _browser_get(self, url: str) -> httpx.Response:
        if self.browser is None:
            # Let curl_cffi supply matching browser headers, TLS and HTTP/2.
            # The old User-Agent must not override the Chrome profile.
            self.browser = browser_requests.Session(
                impersonate="chrome",
                headers={"Accept-Language": "en-US,en;q=0.9"},
                timeout=20,
                allow_redirects=True,
            )
        request = httpx.Request("GET", url)
        try:
            response = self.browser.get(url, proxy=self.proxy)
        except browser_requests.exceptions.RequestException as error:
            raise httpx.RequestError(
                f"Wattpad browser request failed ({type(error).__name__}).",
                request=request,
            ) from None
        # Preserve the existing httpx exception contract for API callers.
        return httpx.Response(
            response.status_code,
            # curl_cffi already decompressed the body; do not ask httpx to
            # decode it again using the original wire encoding/length.
            headers={key: value for key, value in response.headers.items()
                     if key.casefold() not in {"content-encoding", "content-length"}},
            text=response.text,
            request=httpx.Request("GET", response.url),
        )

    def fetch(self, url: str) -> str:
        cache = None
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            cache = self.cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".html.gz")
            if cache.exists() and time.time() - cache.stat().st_mtime < 86400:
                try:
                    return gzip.decompress(cache.read_bytes()).decode("utf-8")
                except (OSError, EOFError, UnicodeError):
                    pass
        time.sleep(REQUEST_DELAY)
        if self.browser is not None or self.proxy:
            response = self._browser_get(url)
        else:
            response = self.direct.get(url)
            if response.status_code == 403 or is_challenge(response):
                response = self._browser_get(url)

        if is_challenge(response):
            raise DiscoveryChallengeError(
                "Wattpad is blocking access with a browser challenge.",
                request=response.request,
            )
        response.raise_for_status()

        content_type = response.headers.get("content-type", "")
        if "text/html" not in content_type.lower():
            raise ValueError(f"Expected HTML from Wattpad, got: {content_type}")
        if cache is not None:
            temporary = cache.with_suffix(".tmp")
            temporary.write_bytes(gzip.compress(response.text.encode("utf-8")))
            temporary.replace(cache)
        return response.text



def stop_if_blocked(error: Exception) -> None:
    """Stop the run on access failures rather than repeatedly hitting the site."""
    if isinstance(error, DiscoveryChallengeError):
        raise error
    if isinstance(error, httpx.HTTPStatusError):
        status = error.response.status_code
        if status in {401, 403, 429} or status >= 500:
            raise error


def fetch_html(client: DiscoveryClient, url: str) -> str:
    return client.fetch(url)


def extract_story_urls(html: str, page_url: str) -> set[str]:
    tree = HTMLParser(html)
    urls: set[str] = set()

    for node in tree.css("a[href]"):
        href = node.attributes.get("href")
        if not href:
            continue

        story_url = canonical_story_url(urljoin(page_url, href))
        if story_url:
            urls.add(story_url)

    return urls


def next_listing_page(html: str, page_url: str) -> list[str]:
    """Follow one next page in the same listing, preserving its filters."""
    tree = HTMLParser(html)
    current = urlparse(page_url)
    filters = parse_qs(current.query)
    page_keys = {"page", "pageIndex", "p", "offset"}
    for node in tree.css("a[href]"):
        parsed = urlparse(urljoin(page_url, node.attributes["href"]))
        if parsed.netloc.lower() != current.netloc.lower() or parsed.path != current.path:
            continue
        params = parse_qs(parsed.query)
        changed = [key for key in page_keys if key in params and params[key] != filters.get(key)]
        if len(changed) != 1:
            continue
        key = changed[0]
        value = params[key][0]
        old = filters.get(key, ["0" if key == "offset" else "1"])[0]
        if not value.isdigit() or not old.isdigit():
            continue
        text = node.text(separator=" ", strip=True).casefold()
        explicit_next = "next" in node.attributes.get("rel", "").split() or text in {
            "next", "next >", ">", "\u203a", "\u2192",
        }
        if int(value) <= int(old):
            continue
        if key == "offset" and not explicit_next:
            continue
        if key != "offset" and int(value) != int(old) + 1:
            continue
        if any(k not in page_keys and k in filters and sorted(v) != sorted(filters[k])
               for k, v in params.items()):
            continue
        merged = {**filters, **params}
        return [urlunparse(current._replace(query=urlencode(merged, doseq=True), fragment=""))]
    return []


def listing_records(value: Any):
    """Yield story cards, never chapters or user statistics."""
    if isinstance(value, dict):
        identity = value.get("story_id", value.get("id"))
        if (str(identity).isdigit() and "title" in value
                and ("readCount" in value or "read_count" in value)):
            yield value
        for child in value.values():
            yield from listing_records(child)
    elif isinstance(value, list):
        for child in value:
            yield from listing_records(child)


def related_listings(html: str, page_url: str) -> list[str]:
    result = set()
    for node in HTMLParser(html).css("a[href]"):
        parsed = urlparse(urljoin(page_url, node.attributes["href"]))
        if parsed.hostname not in {"wattpad.com", "www.wattpad.com"}:
            continue
        match = re.fullmatch(r"/stories/([a-zA-Z0-9-]+)", parsed.path)
        if match and not find_policy_violations("wattpad", {"tags": [match[1]]}):
            result.add(BASE_URL + parsed.path)
    return sorted(result)


def discover_candidates(
    max_pages: int = MAX_LISTING_PAGES,
    hints: dict | None = None,
    cache_dir: Path | None = None,
) -> dict[str, int]:
    """Expand actual public listing links; category pages often lack pagination."""
    hints = hints if hints is not None else {}
    hits: dict[str, int] = {}
    queue = deque(POPULAR_SEED_URLS)
    queued = set(queue)
    visited = 0
    with DiscoveryClient(cache_dir) as client:
        while queue and visited < max_pages:
            url = queue.popleft()
            visited += 1
            try:
                html = fetch_html(client, url)
            except (httpx.HTTPError, ValueError) as exc:
                stop_if_blocked(exc)
                print("LISTING FAILED:", url, type(exc).__name__)
                continue
            urls = extract_story_urls(html, url)
            for record in listing_records(extract_remix_context(html)):
                identity = record.get("story_id", record.get("id"))
                story_url = f"{BASE_URL}/story/{int(identity)}"
                urls.add(story_url)
                hints[story_url] = record
            for story_url in sorted(urls):
                hits[story_url] = hits.get(story_url, 0) + 1
            for link in next_listing_page(html, url) + related_listings(html, url):
                if link not in queued:
                    queue.append(link)
                    queued.add(link)
            print(f"LISTING {visited}/{max_pages}: {len(hits)} stories; {url}", flush=True)
    return hits


def identity_key(title: str | None, author: str | None) -> tuple[str, str]:
    def clean(value):
        return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value or "")).strip().casefold()
    return clean(title), clean(author)


@dataclass
class ExistingCatalog:
    urls: set[str] = field(default_factory=set)
    identities: set[tuple[str, str]] = field(default_factory=set)

    def add_url(self, url):
        canonical = canonical_story_url(url) if isinstance(url, str) else None
        if canonical:
            self.urls.add(canonical)

    def contains(self, url, title, author):
        return (canonical_story_url(url) in self.urls
                or identity_key(title, author) in self.identities)


def database_rows(client, table: str, columns: str):
    # Advance by actual response size: the server may cap pages below 1,000.
    offset = 0
    while True:
        response = (client.table(table).select(columns).order("id")
                    .range(offset, offset + 499).execute())
        if not isinstance(response.data, list):
            raise RuntimeError(f"Could not read {table}; refusing unchecked output")
        if not response.data:
            break
        yield from response.data
        offset += len(response.data)


def load_existing_catalog(client=None) -> ExistingCatalog:
    """Read all published and staged works, across sources. Never silently skip DB."""
    if client is None:
        from dotenv import load_dotenv
        from supabase import create_client
        load_dotenv(BACKEND / ".env")
        url, key = os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_SECRET_KEY")
        if not url or not key:
            raise RuntimeError("SUPABASE_URL and SUPABASE_SECRET_KEY are required for duplicate checks")
        client = create_client(url, key)
    existing = ExistingCatalog()
    for row in database_rows(client, "novels", "id,title,author,reading_links"):
        existing.identities.add(identity_key(row.get("title"), row.get("author")))
        for link in row.get("reading_links") or []:
            existing.add_url(link.get("url"))
    for row in database_rows(client, "scrape_staging", "id,source,source_url,raw_payload"):
        existing.add_url(row.get("source_url"))
        payload = row.get("raw_payload") or {}
        if payload.get("title"):
            existing.identities.add(identity_key(payload.get("title"), payload.get("author")))
        existing.add_url(payload.get("reading_url"))
        if str(row.get("source", "")).casefold() == "wattpad" and str(payload.get("story_id")).isdigit():
            existing.add_url(f"{BASE_URL}/story/{payload['story_id']}")
    print(f"Existing inventory: {len(existing.urls)} Wattpad IDs, {len(existing.identities)} title/author pairs")
    return existing


# ---------------------------------------------------------------------
# Embedded Wattpad metadata
# ---------------------------------------------------------------------

def parse_count(value: Any) -> int | None:
    if value is None:
        return None

    if isinstance(value, bool):
        return None

    if isinstance(value, (int, float)):
        return int(value)

    text = str(value).strip().lower().replace(",", "")

    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([km])?", text)
    if not match:
        return None

    number = float(match.group(1))
    suffix = match.group(2)

    if suffix == "k":
        number *= 1_000
    elif suffix == "m":
        number *= 1_000_000

    return int(number)


def extract_remix_context(html: str) -> Any | None:
    tree = HTMLParser(html)
    marker = "window.__remixContext = "

    for script in tree.css("script"):
        text = script.text()
        if not text or marker not in text:
            continue

        start = text.find(marker)
        json_text = text[start + len(marker):].strip()

        if json_text.endswith(";"):
            json_text = json_text[:-1]

        try:
            return json.loads(json_text)
        except json.JSONDecodeError:
            continue

    return None


def story_records(value: Any, story_id: int) -> list[dict]:
    """Find only this story's records, excluding users and recommendations."""
    found = []
    if isinstance(value, dict):
        identity = value.get("story_id", value.get("storyId", value.get("id")))
        if str(identity) == str(story_id) and "title" in value:
            found.append(value)
        for child in value.values():
            found.extend(story_records(child, story_id))
    elif isinstance(value, list):
        for child in value:
            found.extend(story_records(child, story_id))
    return found


def extract_story_metrics(
    html: str, story_id: int | None = None,
) -> tuple[int | None, int | None, int | None]:
    """Read story-scoped Remix counts, then fall back to visible story labels."""
    context = extract_remix_context(html)
    records = story_records(context, story_id) if story_id is not None else []
    aliases = (
        {"readcount", "reads", "numreads", "totalreads", "readnumber"},
        {"votecount", "votes", "numvotes", "totalvotes", "voteamount"},
        {"commentcount", "comments", "numcomments", "totalcomments"},
    )
    metrics: list[int | None] = []
    tree = HTMLParser(html)
    scope = tree.css_first("[data-testid='story-stats'], .story-stats, .story-info")
    # Unscoped recommendations cannot supply a missing metric.
    text = (scope or tree).text(separator=" ", strip=True) if context is None or scope else ""
    for names, label in zip(aliases, ("reads?", "votes?", "comments?")):
        values = []
        for record in records:
            for key, child in record.items():
                if re.sub(r"[^a-z0-9]", "", str(key).casefold()) in names:
                    number = parse_count(child)
                    if number is not None and number >= 0:
                        values.append(number)
        if values:
            metrics.append(max(values))
            continue
        value = None
        for pattern in (
            rf"\b{label}\s*[:\-]?\s*(\d[\d,]*(?:\.\d+)?\s*[KkMm]?)",
            rf"(\d[\d,]*(?:\.\d+)?\s*[KkMm]?)\s+{label}\b",
        ):
            match = re.search(pattern, text, re.I)
            if match:
                value = parse_count(match.group(1))
                break
        metrics.append(value)
    return tuple(metrics)


# ---------------------------------------------------------------------
# Popularity scoring (no more relevance scoring)
# ---------------------------------------------------------------------

def synopsis_quality_penalty(
    title: str | None,
    synopsis: str | None,
) -> tuple[float, list[str]]:
    title = title or ""
    synopsis = synopsis or ""
    text = f"{title} {synopsis}".strip()

    if not text:
        return 12.0, ["missing-synopsis"]

    penalty = 0.0
    reasons: list[str] = []

    letters = [char for char in text if char.isalpha()]
    if letters:
        upper_ratio = sum(char.isupper() for char in letters) / len(letters)
        if upper_ratio > 0.45 and len(letters) > 30:
            penalty += 4
            reasons.append("excessive-capitalization")

    if re.search(r"([!?])\1{2,}", text):
        penalty += 2
        reasons.append("excessive-punctuation")

    words = re.findall(r"[A-Za-z']+", synopsis.lower())

    if len(words) < 20:
        penalty += 4
        reasons.append("very-short-synopsis")

    if len(words) >= 40:
        unique_ratio = len(set(words)) / len(words)
        if unique_ratio < 0.35:
            penalty += 3
            reasons.append("low-lexical-variety")

    return penalty, reasons


def score_popularity(
    *,
    title: str | None,
    synopsis: str | None,
    read_count: int | None,
    vote_count: int | None,
    comment_count: int | None,
    popularity_hits: int,
) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []

    if read_count is not None:
        score += math.log10(read_count + 1) * 10.0
        reasons.append(f"reads={read_count}")

    if vote_count is not None:
        score += min(4.0, math.log10(vote_count + 1)) * 0.25
        reasons.append(f"votes={vote_count}")

    if comment_count is not None:
        score += min(4.0, math.log10(comment_count + 1)) * 0.10
        reasons.append(f"comments={comment_count}")

    score += min(popularity_hits, 10) * 0.05
    reasons.append(f"listing-hits={popularity_hits}")

    _, penalty_reasons = synopsis_quality_penalty(title, synopsis)
    reasons.extend(f"presentation:{reason}" for reason in penalty_reasons)

    return score, reasons


# ---------------------------------------------------------------------
# Scrape, hard-filter, and score
# ---------------------------------------------------------------------

# Reads are required to establish popularity. Votes enforce their floor when
# available; missing reads cannot be replaced by listing appearances.
MIN_VOTE_COUNT = 50
MIN_READ_COUNT = 5_000


SEXUAL_DISCLOSURE = re.compile(
    r"\b(?:sex(?:ual)? (?:content|scenes?|themes|acts)|sexually explicit|"
    r"explicit sexual content|smut(?:ty)?|erotica?|nsfw|porn(?:ography|ographic)?|"
    r"hentai|ecchi|harem|bdsm|incest|sexual (?:assault|violence)|rape|"
    r"(?:spicy|steamy|erotic) romance|(?:mature|adult|explicit) (?:content|scenes?|themes))\b"
    r"|(?<!\w)(?:18|21)\s*\+",
    re.IGNORECASE,
)
NEGATED_DISCLOSURE = re.compile(
    r"\b(?:no|not|without|free of|does not contain|doesn't contain|will not contain)"
    r"\s+(?:(?:any|explicit|sexual|graphic)\s+)*$",
    re.IGNORECASE,
)



def description_disclosures(*texts: str) -> list[str]:
    reasons = []
    for text in texts:
        text = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text or ""))
        for match in SEXUAL_DISCLOSURE.finditer(text):
            prefix = text[max(0, match.start() - 70):match.start()]
            suffix = text[match.end():match.end() + 6]
            if NEGATED_DISCLOSURE.search(prefix) or re.match(r"[- ]free\b", suffix, re.I):
                continue
            label = f"description:{match.group(0).casefold()}"
            if label not in reasons:
                reasons.append(label)
    return reasons


def sexual_content_reasons(html: str, novel: dict) -> list[str]:
    reasons = find_policy_violations("wattpad", novel)
    tree = HTMLParser(html)
    texts = [novel.get("title") or "", novel.get("synopsis") or ""]
    if tree.css_first("[data-testid='mature-badge'], [aria-label='Mature']") is not None:
        reasons.append("metadata:mature")
    for node in tree.css(".story-description, [data-testid='story-description'], div._66soR.waz33"):
        texts.append(node.text(separator=" ", strip=True))
    for record in story_records(extract_remix_context(html), novel["story_id"]):
        reasons.extend(find_policy_violations("wattpad", record))
        # Mature is a conservative discovery exclusion, even if no tags say so.
        for key in ("mature", "isMature", "is_mature"):
            if record.get(key) is True or str(record.get(key)).casefold() in {"1", "true"}:
                reasons.append("metadata:mature")
                break
        for key in ("description", "synopsis"):
            if isinstance(record.get(key), str):
                texts.append(HTMLParser(record[key]).text(separator=" ", strip=True))
    reasons.extend(description_disclosures(*texts))
    return list(dict.fromkeys(reasons))


def readiness_reasons(html: str, novel: dict) -> list[str]:
    """Conservative metadata checks to avoid wasting later profiling calls."""
    reasons = []
    records = story_records(extract_remix_context(html), novel["story_id"])
    # Missing safety metadata is not evidence of an all-ages story.
    if not any(record.get(key) is False or str(record.get(key)).casefold() in {"0", "false"}
               for record in records for key in ("mature", "isMature", "is_mature")):
        reasons.append("unverified-maturity")
    if not any(isinstance(record.get("tags"), list) and record["tags"] for record in records):
        reasons.append("missing-story-tags")
    if len((novel.get("synopsis") or "").split()) < 30:
        reasons.append("insufficient-synopsis")
    parts = [parse_count(record.get("numParts", record.get("part_count"))) for record in records]
    known_parts = [part for part in parts if part is not None]
    if max(known_parts or [novel.get("chapter_count") or 0]) < 5:
        reasons.append("fewer-than-five-parts")
    non_novel_tags = {
        "poetry", "poem", "poems", "oneshot", "oneshots", "shortstory", "shortstories",
        "artbook", "artbooks", "bookcovers", "roleplay", "roleplays", "nonfiction",
        "bookrecommendations", "readinglist", "writingtips",
    }
    labels = [*novel.get("genres", []), *novel.get("tags", [])]
    labels.extend(tag for record in records for tag in record.get("tags", []))
    if any(re.sub(r"[\W_]+", "", label.casefold()) in non_novel_tags
           for label in labels if isinstance(label, str)):
        reasons.append("non-novel-format")
    return reasons


def scrape_and_score(
    popularity_hits: dict[str, int], existing: ExistingCatalog | None = None,
    hints: dict | None = None, cache_dir: Path | None = None,
    eligible_goal: int | None = None, rejections: list | None = None,
) -> list[Candidate]:
    existing = existing or ExistingCatalog()
    hints = hints or {}
    rejections = rejections if rejections is not None else []

    def reject(url, reasons):
        rejections.append({"url": url, "reasons": reasons})

    unique_hits: dict[str, int] = {}
    for url, hits in popularity_hits.items():
        canonical = canonical_story_url(url)
        if canonical:
            unique_hits[canonical] = max(hits, unique_hits.get(canonical, 0))
    candidates: list[Candidate] = []
    consecutive_server_errors = 0
    print(f"\n=== SCRAPING AND CLASSIFYING {len(unique_hits)} CANDIDATES ===")
    ordered = sorted(unique_hits, key=lambda url: (
        parse_count(hints.get(url, {}).get("readCount")) or 0, unique_hits[url], url,
    ), reverse=True)
    with DiscoveryClient(cache_dir) as client:
        for index, url in enumerate(ordered, start=1):
            hits = unique_hits[url]
            if url in existing.urls:
                reject(url, ["already-in-inventory"])
                continue
            hint = hints.get(url, {})
            preliminary = find_policy_violations("wattpad", hint)
            if hint.get("mature") is True:
                preliminary.append("listing:mature")
            preliminary.extend(description_disclosures(hint.get("description", "")))
            if preliminary:
                reject(url, preliminary)
                continue
            print(f"[{index}/{len(unique_hits)}] {url}")
            try:
                html = fetch_html(client, url)
                consecutive_server_errors = 0
                novel = parse_wattpad(html, url)
                if (not isinstance(novel.get("title"), str) or not novel["title"].strip()
                        or not isinstance(novel.get("author"), str) or not novel["author"].strip()
                        or canonical_story_url(f"{BASE_URL}/story/{novel.get('story_id')}") != url):
                    reject(url, ["incomplete-or-mismatched-metadata"])
                    print("SKIPPED: incomplete story metadata")
                    continue
                if existing.contains(url, novel["title"], novel["author"]):
                    reject(url, ["already-in-inventory"])
                    continue
                violations = sexual_content_reasons(html, novel) + readiness_reasons(html, novel)
                if violations:
                    reject(url, violations)
                    print(f"SKIPPED: {novel['title']!r} (content policy: {violations})")
                    continue
                reads, votes, comments = extract_story_metrics(html, novel["story_id"])
                if reads is None or reads < MIN_READ_COUNT:
                    reject(url, ["insufficient-or-missing-reads"])
                    print(f"SKIPPED: {novel['title']!r} (reads={reads})")
                    continue
                if votes is not None and votes < MIN_VOTE_COUNT:
                    reject(url, ["insufficient-votes"])
                    print(f"SKIPPED: {novel['title']!r} (votes={votes})")
                    continue
                score, reasons = score_popularity(
                    title=novel["title"], synopsis=novel.get("synopsis"),
                    read_count=reads, vote_count=votes, comment_count=comments,
                    popularity_hits=hits,
                )
                candidates.append(Candidate(
                    url=url, story_id=novel["story_id"], title=novel["title"],
                    synopsis=novel.get("synopsis"), genres=novel["genres"],
                    author=novel["author"],
                    tags=novel["tags"], read_count=reads, vote_count=votes,
                    comment_count=comments, popularity_hits=hits,
                    popularity_score=score, quality_reasons=reasons,
                ))
                print(f"ELIGIBLE: {len(candidates)}; reads={reads}", flush=True)
                if eligible_goal and len(select_popular(candidates, eligible_goal)) >= eligible_goal:
                    break
            except Exception as exc:
                if isinstance(exc, httpx.HTTPStatusError) and 500 <= exc.response.status_code < 600:
                    # An individual broken novel must not discard the batch.
                    # Repeated failures indicate a source outage; stop normally.
                    consecutive_server_errors += 1
                    if consecutive_server_errors >= 3:
                        stop_if_blocked(exc)
                else:
                    consecutive_server_errors = 0
                    stop_if_blocked(exc)
                print("FAILED:", type(exc).__name__, exc)
                reject(url, [f"fetch-or-parse:{type(exc).__name__}"])
    return candidates


# ---------------------------------------------------------------------
# Popularity selection
# ---------------------------------------------------------------------

def popularity_rank(candidate: Candidate) -> tuple:
    return (
        candidate.read_count or 0, candidate.vote_count or 0,
        candidate.comment_count or 0, candidate.popularity_score,
        -(candidate.story_id or 0),
    )


def select_popular(candidates: list[Candidate], target: int = TARGET) -> list[Candidate]:
    """Strict reads-first ranking, deduplicated by story ID and title/author."""
    selected = []
    seen_urls, seen_identities = set(), set()
    for candidate in sorted(candidates, key=popularity_rank, reverse=True):
        url = canonical_story_url(candidate.url)
        identity = identity_key(candidate.title, candidate.author)
        if url in seen_urls or identity in seen_identities:
            continue
        if len(selected) >= target:
            break
        selected.append(candidate)
        seen_urls.add(url)
        seen_identities.add(identity)
    return selected


# ---------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------

def write_outputs(
    selected: list[Candidate], all_candidates: list[Candidate],
    output_dir: Path = BACKEND, target: int = TARGET,
) -> None:
    if len(selected) != target or len(select_popular(selected, target)) != target:
        raise RuntimeError(f"Exactly {target} unique eligible stories are required; outputs preserved")
    output_dir.mkdir(parents=True, exist_ok=True)
    urls = [candidate.url for candidate in selected]

    with (output_dir / "popular_wattpad_urls.txt.pending").open("w", encoding="utf-8", newline="\n") as file:
        json.dump(urls, file, indent=2)
        file.write("\n")

    selected_urls = {candidate.url for candidate in selected}

    with open(
        output_dir / "popular_wattpad_audit.csv.pending", "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file,
            lineterminator="\n",
            fieldnames=[
                "selected",
                "url",
                "story_id",
                "title",
                "author",
                "popularity_score",
                "read_count",
                "vote_count",
                "comment_count",
                "popularity_hits",
                "genres",
                "tags",
                "quality_reasons",
                "synopsis",
            ],
        )
        writer.writeheader()

        for candidate in sorted(
            all_candidates,
            key=popularity_rank,
            reverse=True,
        ):
            writer.writerow({
                "selected": candidate.url in selected_urls,
                "url": candidate.url,
                "story_id": candidate.story_id,
                "title": candidate.title,
                "author": candidate.author,
                "popularity_score": candidate.popularity_score,
                "read_count": candidate.read_count,
                "vote_count": candidate.vote_count,
                "comment_count": candidate.comment_count,
                "popularity_hits": candidate.popularity_hits,
                "genres": json.dumps(candidate.genres, ensure_ascii=False),
                "tags": json.dumps(candidate.tags, ensure_ascii=False),
                "quality_reasons": json.dumps(
                    candidate.quality_reasons, ensure_ascii=False
                ),
                "synopsis": candidate.synopsis,
            })
    # Only promote complete artifacts. A shortfall never overwrites the old list.
    for name in ("popular_wattpad_audit.csv", "popular_wattpad_urls.txt"):
        (output_dir / (name + ".pending")).replace(output_dir / name)


def main(argv=None) -> None:
    global REQUEST_DELAY
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=int, default=TARGET)
    parser.add_argument("--listing-pages", type=int, default=MAX_LISTING_PAGES,
                        help="Maximum related listing pages to explore (default: 400)")
    parser.add_argument("--eligible-pool", type=int, default=None,
                        help="Stop after this many eligible works; default: 1.25 times target. "
                             "Use 0 to inspect every discovered candidate.")
    parser.add_argument("--output-dir", type=Path, default=BACKEND)
    parser.add_argument("--cache-dir", type=Path, default=CACHE_DIR,
                        help="Successful public HTML cached for 24 hours; reruns resume cheaply")
    parser.add_argument("--request-delay", type=float, default=REQUEST_DELAY,
                        help="Seconds before each uncached request (default: 2)")
    parser.add_argument("--exclude-file", type=Path, action="append", default=[],
                        help="Additional JSON URL arrays to exclude")
    args = parser.parse_args(argv)
    if args.target <= 0 or args.listing_pages <= 0:
        parser.error("target and listing-pages must be positive")
    if not math.isfinite(args.request_delay) or args.request_delay < 0:
        parser.error("request-delay must be finite and nonnegative")
    REQUEST_DELAY = args.request_delay
    goal = args.eligible_pool if args.eligible_pool is not None else math.ceil(args.target * 1.25)
    if goal and goal < args.target:
        parser.error("eligible-pool must be zero or at least target")
    existing = load_existing_catalog()
    # Prior exported recommendations are excluded as well as DB inventory.
    previous = args.output_dir / "popular_wattpad_urls.txt"
    exclusions = [*args.exclude_file, *([previous] if previous.exists() else [])]
    for path in exclusions:
        urls = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(urls, list) or not all(isinstance(url, str) for url in urls):
            raise ValueError(f"Expected a JSON URL array: {path}")
        for url in urls:
            existing.add_url(url)
    hints: dict = {}
    rejections: list = []
    try:
        hits = discover_candidates(args.listing_pages, hints, args.cache_dir)
        candidates = scrape_and_score(hits, existing, hints, args.cache_dir, goal, rejections)
    except (DiscoveryChallengeError, httpx.HTTPStatusError) as exc:
        retry_after = (exc.response.headers.get("retry-after")
                       if isinstance(exc, httpx.HTTPStatusError) else None)
        detail = f"HTTP {exc.response.status_code}" if isinstance(exc, httpx.HTTPStatusError) else "browser challenge"
        args.cache_dir.mkdir(parents=True, exist_ok=True)
        (args.cache_dir / "last-run.json").write_text(json.dumps({
            "status": "blocked", "reason": detail, "retry_after": retry_after,
            "rejections": rejections,
        }, indent=2) + "\n", encoding="utf-8")
        raise RuntimeError(
            f"Wattpad stopped discovery ({detail}). Existing outputs preserved; cached pages retained. "
            + (f"Retry-After: {retry_after}. " if retry_after else "")
            + "Wait before rerunning; increase --request-delay if rate limited."
        ) from None
    # Catalog may have changed during a long crawl. Recheck immediately before export.
    refreshed = load_existing_catalog()
    candidates = [candidate for candidate in candidates
                  if not refreshed.contains(candidate.url, candidate.title, candidate.author)]
    selected = select_popular(candidates, args.target)
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "target": args.target, "discovered": len(hits), "eligible": len(candidates),
        "selected": len(selected), "rejections": rejections,
        "ranking": "Reads, votes, comments; most popular among verified candidates",
        "screening": "Shared tag policy, mature flags and description disclosures; metadata only",
    }
    (args.cache_dir / "last-run.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if len(selected) != args.target:
        raise RuntimeError(
            f"Only {len(selected)}/{args.target} new eligible novels found. Existing outputs preserved. "
            "Increase --listing-pages and rerun; successful pages are cached for 24 hours."
        )
    write_outputs(selected, candidates, args.output_dir, args.target)
    print(f"Wrote exactly {len(selected)} new Wattpad stories to {args.output_dir}")
    print(f"Reads range: {selected[-1].read_count:,} to {selected[0].read_count:,}")
    print("Metadata screening cannot certify undisclosed content or guarantee Gemini profiling acceptance.")


if __name__ == "__main__":
    main()
