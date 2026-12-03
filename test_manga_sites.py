import json
from pathlib import Path
from unittest.mock import patch

import pytest
from bs4 import BeautifulSoup

from capture_item_manga import collect_episodes, parse_episodes, render_episodes
from post_process_manga import extract_images


@pytest.mark.parametrize(
    "site,html",
    [
        (
            "comictt",
            '<a href="/mview2.php?id=11"><span class="episode-number">11화</span></a><a href="/mview2.php?id=1"><span class="episode-number">작품 1화</span></a>',
        ),
        (
            "namee",
            '<a href="detail.php?wi=11">11화</a><a href="detail.php?wi=1">1화 : 시작</a>',
        ),
        (
            "yatoon",
            '<a href="/viewer/11"><span class="episode-item-title">11화</span></a><a href="/viewer/1"><span class="episode-item-title">1화 : 시작</span></a>',
        ),
        (
            "marumaru",
            json.dumps(
                {
                    "item": {"slug": "824295"},
                    "episodes": [
                        {"id": 11, "number": 11, "title": "11화"},
                        {"id": 1, "number": 1, "title": "1화"},
                    ],
                }
            ),
        ),
    ],
)
def test_exact_first_episode(site, html):
    episodes = parse_episodes(site, html, "https://example.com/")
    output = render_episodes(episodes, 1, 1)
    assert len(output.splitlines()) == 1
    assert "\t001. " in output
    assert "11화" not in output


def test_links_follow_page_og_url_host():
    html = '<meta property="og:url" content="https://comictt11.com/mview1.php?id=8508"/><a href="/mview2.php?id=1"><span class="episode-number">1화</span></a>'
    episodes = parse_episodes("comictt", html, "https://comictt10.com/")
    assert (
        render_episodes(episodes, 1, 1)
        == "https://comictt11.com/mview2.php?id=1\t001. 1화"
    )


@pytest.mark.parametrize(
    "site,html",
    [
        (
            "comictt",
            '<img src="/ad.jpg"><div class="fmans_image-view"><img src="/sprite.png" data-original="/chapter.jpg"></div>',
        ),
        (
            "namee",
            '<img src="/ad.jpg"><div class="list_p_img"><img src="/chapter.jpg"></div>',
        ),
        (
            "yatoon",
            '<img src="/ad.jpg"><section class="viewer-images"><img src="/chapter.jpg"></section>',
        ),
        (
            "marumaru",
            json.dumps(
                {
                    "ok": True,
                    "item": {
                        "ready": True,
                        "body": [{"kind": "image", "url": "/chapter.jpg"}],
                    },
                }
            ),
        ),
    ],
)
def test_extracts_chapter_images_and_excludes_ads(site, html):
    images = BeautifulSoup(
        extract_images(site, html, "https://example.com/viewer/1"), "html.parser"
    ).select("img")
    assert [image["src"] for image in images] == ["https://example.com/chapter.jpg"]


def test_missing_or_unsafe_content_fails():
    with pytest.raises(ValueError):
        render_episodes([], 1, 1)
    with pytest.raises(ValueError):
        extract_images("comictt", "<html>challenge</html>", "https://example.com/")
    with pytest.raises(ValueError):
        extract_images(
            "namee",
            '<div class="list_p_img"><img src="javascript:alert(1)"></div>',
            "https://example.com/",
        )


def test_yatoon_follows_pagination_to_first_episode():
    page = '<div id="episodeScrollSentinel" data-cursor-id="11" data-webtoon-id="2" data-has-more="1"></div>'
    response = json.dumps(
        {
            "html": '<a href="/viewer/1"><span class="episode-item-title">1화</span></a>',
            "hasMore": False,
        }
    )
    with patch("capture_item_manga.Crawler") as crawler:
        crawler.return_value.run.return_value = (response, "", None)
        episodes = collect_episodes(
            "yatoon", page, "https://example.com/", Path("/tmp"), 1
        )
    assert render_episodes(episodes, 1, 1) == "https://example.com/viewer/1\t001. 1화"
