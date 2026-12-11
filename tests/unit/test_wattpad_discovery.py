"""Discovery must never fill a quota with existing or unchecked works."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from scraper import discover_wattpad_popular as discovery


URL = "https://www.wattpad.com/story/123"


def page(story_id=123, **overrides):
    record = {
        "story_id": story_id, "title": f"The Journey {story_id}", "author": "Writer",
        "synopsis": "A traveler sets out to find the missing kingdom. " * 6,
        "tags": ["fantasy"], "mature": False, "part_count": 20,
        "readCount": 1_000_000, "voteCount": 2000, "commentCount": 100,
    }
    record.update(overrides)
    return '<script>window.__remixContext = ' + json.dumps({"story": record}) + ';</script>'


def candidate(story_id, reads, title=None, author="Writer", **kwargs):
    return discovery.Candidate(
        url=f"https://www.wattpad.com/story/{story_id}", story_id=story_id,
        title=title or f"Story {story_id}", author=author, synopsis="A story",
        read_count=reads, **kwargs,
    )


@pytest.fixture
def fetch(monkeypatch):
    fetcher = Mock(return_value=page())
    monkeypatch.setattr(discovery, "fetch_html", fetcher)
    return fetcher


def test_default_is_exactly_one_thousand():
    assert discovery.TARGET == 1000


def test_canonical_ids_ignore_slug_query_fragment():
    assert discovery.canonical_story_url("http://wattpad.com/story/00123-old?x=1#top") == URL
    assert discovery.canonical_story_url("https://evil.test/story/123") is None


def test_pure_popularity_no_genre_reservations():
    pool = [candidate(i, 10000 - i, genres=["Romance"]) for i in range(1, 12)]
    pool.append(candidate(20, 500, genres=["Fantasy"]))
    assert discovery.select_popular(pool, 10) == pool[:10]
    assert discovery.select_popular(pool, 0) == []


def test_deduplicates_id_and_normalized_title_author():
    high = candidate(1, 1000, title="The Journey")
    same_work = candidate(2, 900, title=" THE  JOURNEY ", author="writer")
    same_id = candidate(1, 800, title="Renamed")
    other_author = candidate(3, 700, title="The Journey", author="Another")
    assert discovery.select_popular([same_work, same_id, other_author, high]) == [high, other_author]


def test_database_pagination_includes_staging_and_cross_source_titles():
    client = Mock()
    tables = {
        "novels": [
            [{"id": 1, "title": "The Journey", "author": "Writer", "reading_links": [{"url": URL + "-old"}]}],
            [{"id": 2, "title": "Another source", "author": "A", "reading_links": []}], [],
        ],
        "scrape_staging": [
            [{"id": 3, "source": "wattpad", "source_url": URL.replace("123", "456"),
              "raw_payload": {"title": "Staged", "author": "B", "story_id": 789}}], [],
        ],
    }
    queries = {}
    for name, responses in tables.items():
        query = Mock()
        query.select.return_value = query
        query.order.return_value = query
        query.range.return_value = query
        query.execute.side_effect = [SimpleNamespace(data=rows) for rows in responses]
        queries[name] = query
    client.table.side_effect = queries.__getitem__
    existing = discovery.load_existing_catalog(client)
    assert len(existing.urls) == 3
    assert existing.contains(URL + "-new", "renamed", "new")
    assert existing.contains("/story/999", " another SOURCE ", "a")
    assert existing.contains("/story/999", "Staged", "B")
    assert queries["novels"].range.call_args_list[1].args == (1, 500)


def test_database_errors_propagate():
    client = Mock()
    client.table.side_effect = RuntimeError("database unavailable")
    with pytest.raises(RuntimeError, match="database unavailable"):
        discovery.load_existing_catalog(client)


def test_existing_id_is_never_fetched(fetch):
    existing = discovery.ExistingCatalog(urls={URL})
    assert discovery.scrape_and_score({URL + "-renamed": 1}, existing) == []
    fetch.assert_not_called()


def test_existing_title_author_is_excluded(fetch):
    existing = discovery.ExistingCatalog(identities={("the journey 123", "writer")})
    assert discovery.scrape_and_score({URL: 1}, existing) == []


def test_clean_popular_story_passes(fetch):
    result = discovery.scrape_and_score({URL: 1, URL + "-slug": 2})
    assert len(result) == 1
    assert result[0].read_count == 1_000_000
    fetch.assert_called_once()


@pytest.mark.parametrize("overrides", [
    {"mature": True}, {"mature": None}, {"tags": ["Reverse-Harem"]},
    {"tags": []}, {"synopsis": "Contains explicit sexual content."},
    {"part_count": 1}, {"synopsis": "Too short"}, {"readCount": None},
    {"readCount": 100}, {"voteCount": 1}, {"story_id": 999},
    {"tags": ["poetry"]}, {"title": "The Journey １８＋"},
])
def test_rejects_policy_unknown_metadata_and_unready_works(fetch, overrides):
    fetch.return_value = page(**overrides)
    assert discovery.scrape_and_score({URL: 1}) == []


def test_listing_policy_rejections_save_story_requests(fetch):
    assert discovery.scrape_and_score({URL: 1}, hints={URL: {"tags": ["smut"]}}) == []
    fetch.assert_not_called()


def test_metrics_do_not_use_recommendation_counts():
    html = page(readCount=None) + '<div class="recommendations">999M reads</div>'
    assert discovery.extract_story_metrics(html, 123)[0] is None


def test_related_listings_stay_on_source_and_skip_banned_tags():
    html = '<a href="/stories/magic">Magic</a><a href="/stories/smut">Smut</a>'
    html += '<a href="https://evil.test/stories/fantasy">Other</a>'
    assert discovery.related_listings(html, URL) == ["https://www.wattpad.com/stories/magic"]


def test_discovery_expands_related_tags_without_pagination(monkeypatch):
    monkeypatch.setattr(discovery, "POPULAR_SEED_URLS", ["https://www.wattpad.com/stories"])
    fetch = Mock(side_effect=[
        '<a href="/story/1-one">One</a><a href="/stories/magic">Magic</a>',
        '<a href="/story/2-two">Two</a><a href="/stories/magic">Magic</a>',
    ])
    monkeypatch.setattr(discovery, "fetch_html", fetch)
    result = discovery.discover_candidates(max_pages=10)
    assert set(result) == {"https://www.wattpad.com/story/1", "https://www.wattpad.com/story/2"}
    assert fetch.call_count == 2


def test_shortfall_preserves_outputs(tmp_path):
    output = tmp_path / "popular_wattpad_urls.txt"
    output.write_text("previous", encoding="utf-8")
    with pytest.raises(RuntimeError, match="Exactly 1000"):
        discovery.write_outputs([candidate(1, 10000)], [], tmp_path)
    assert output.read_text() == "previous"


def test_successful_output_contains_exactly_one_thousand_unique_urls(tmp_path):
    selected = [candidate(i, 1_000_000 - i) for i in range(1, 1001)]
    discovery.write_outputs(selected, selected, tmp_path)
    urls = json.loads((tmp_path / "popular_wattpad_urls.txt").read_text())
    assert len(urls) == len(set(urls)) == 1000
    assert urls == [work.url for work in selected]
    assert not list(tmp_path.glob("*.pending"))


def test_cache_reuses_html_but_not_errors(monkeypatch, tmp_path):
    monkeypatch.setattr(discovery.time, "sleep", Mock())
    response = httpx.Response(200, text=page(), headers={"content-type": "text/html"},
                              request=httpx.Request("GET", URL))
    with discovery.DiscoveryClient(tmp_path) as client:
        client.direct = Mock()
        client.direct.get.return_value = response
        assert client.fetch(URL) == client.fetch(URL) == page()
        client.direct.get.assert_called_once()
        bad_url = URL.replace("123", "456")
        client.direct.get.return_value = httpx.Response(
            404, request=httpx.Request("GET", bad_url))
        with pytest.raises(httpx.HTTPStatusError):
            client.fetch(bad_url)
    assert len(list(tmp_path.glob("*.html.gz"))) == 1


def test_main_rechecks_database_before_export(monkeypatch, tmp_path):
    work = candidate(1, 10000)
    loader = Mock(side_effect=[discovery.ExistingCatalog(), discovery.ExistingCatalog(urls={work.url})])
    monkeypatch.setattr(discovery, "load_existing_catalog", loader)
    monkeypatch.setattr(discovery, "discover_candidates", lambda *args: {work.url: 1})
    monkeypatch.setattr(discovery, "scrape_and_score", lambda *args: [work])
    with pytest.raises(RuntimeError, match="Only 0/1"):
        discovery.main(["--target", "1", "--output-dir", str(tmp_path), "--cache-dir", str(tmp_path)])
    assert loader.call_count == 2
    assert not (tmp_path / "popular_wattpad_urls.txt").exists()


def test_main_excludes_previous_export(monkeypatch, tmp_path):
    previous = tmp_path / "popular_wattpad_urls.txt"
    previous.write_text(json.dumps([URL + "-old-slug"]), encoding="utf-8")
    monkeypatch.setattr(discovery, "load_existing_catalog", discovery.ExistingCatalog)
    monkeypatch.setattr(discovery, "discover_candidates", lambda *args: {URL: 1})

    def scrape(hits, existing, *args):
        assert URL in existing.urls
        return []

    monkeypatch.setattr(discovery, "scrape_and_score", scrape)
    with pytest.raises(RuntimeError, match="Only 0/1"):
        discovery.main(["--target", "1", "--output-dir", str(tmp_path), "--cache-dir", str(tmp_path)])
    assert json.loads(previous.read_text()) == [URL + "-old-slug"]


def test_main_reports_rate_limit_and_preserves_output(monkeypatch, tmp_path):
    previous = tmp_path / "popular_wattpad_urls.txt"
    previous.write_text(json.dumps([URL]), encoding="utf-8")
    response = httpx.Response(429, headers={"Retry-After": "600"}, request=httpx.Request("GET", URL))
    discover = Mock(side_effect=httpx.HTTPStatusError(
        "rate limit", request=response.request, response=response))
    monkeypatch.setattr(discovery, "load_existing_catalog", discovery.ExistingCatalog)
    monkeypatch.setattr(discovery, "discover_candidates", discover)
    with pytest.raises(RuntimeError, match="Retry-After: 600"):
        discovery.main(["--output-dir", str(tmp_path), "--cache-dir", str(tmp_path)])
    report = json.loads((tmp_path / "last-run.json").read_text())
    assert report["status"] == "blocked"
    assert json.loads(previous.read_text()) == [URL]


def test_rate_limit_aborts_without_retrying(fetch):
    response = httpx.Response(429, request=httpx.Request("GET", URL))
    fetch.side_effect = httpx.HTTPStatusError("rate limit", request=response.request, response=response)
    with pytest.raises(httpx.HTTPStatusError):
        discovery.scrape_and_score({URL: 1, URL.replace("123", "456"): 1})
    fetch.assert_called_once()
