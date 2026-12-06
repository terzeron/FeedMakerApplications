#!/usr/bin/env python

"""블랙툰 작품 페이지에서 회차 목록을 'link<TAB>NNN. title'로 캡처한다.

작품 페이지의 회차 목록은 HTML에 없다. 페이지 스크립트가
'{inc_url1}/data/toonlist/{toonid}.js'의 'var clist = [...]'를 받아 jQuery로 그린다.
headless 렌더링 결과에도 목록이 빠지는 경우가 있어, 페이지 HTML에서 데이터 호스트와
toonid만 뽑고 clist를 직접 받는다. 데이터 호스트는 Referer가 없으면 403을 준다.

2026-12-06: 페이지 HTML의 inc_url1 기본값(speedwebgo.com)은 DNS가 사라졌다. 브라우저는 뒤에 읽는
'{사이트}/data/config.js'가 덮어쓴 inc_url1(gotubex.com)을 쓴다. config.js 값을 먼저 쓰고, 못 받으면 HTML 값을 쓴다.

번호는 od(사이트 회차 id) 오름차순 순번이다. 초기 회차 제목의 '0001 - ' 접두어는 뺀다.
"""

import os
import re
import sys
import json
import getopt
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

from bin.crawler import Crawler, Method
from bin.feed_maker_util import IO


class Options(NamedTuple):
    num_of_recent_feeds: int
    feed_dir_path: Path


class PageInfo(NamedTuple):
    url_prefix: str
    page_url: str
    data_host: str
    toon_id: str


def parse_args(argv: List[str]) -> Options:
    """명령행 인자에서 최근 피드 개수(-n)와 피드 디렉터리(-f)를 읽는다."""
    num_of_recent_feeds = 1000
    feed_dir_path = Path.cwd()
    optlist, _ = getopt.getopt(argv, "n:f:")
    for o, a in optlist:
        if o == "-n":
            num_of_recent_feeds = int(a)
        elif o == "-f":
            feed_dir_path = Path(a)
    return Options(num_of_recent_feeds, feed_dir_path)


URL_RE = r"(?P<page_url>(?P<prefix>https?://[^/\"]+)[^\"]*)"


def read_list_url(feed_dir_path: Path) -> Optional[str]:
    """피드 conf.json의 첫 목록 URL. 페이지에 og:url이 없을 때 쓴다."""
    try:
        conf = json.loads((feed_dir_path / "conf.json").read_text(encoding="utf-8"))
        return conf["configuration"]["collection"]["list_url_list"][0]
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None


def parse_page_info(html: str, fallback_url: Optional[str] = None) -> Optional[PageInfo]:
    """작품 페이지 HTML에서 og:url, inc_url1(데이터 호스트), toonid를 뽑는다.

    2026-12-03 사이트가 og:url 메타 태그를 뺐다. og:url이 없으면 fallback_url(피드 목록 URL)을 쓴다.
    """
    m_url = re.search(r'<meta property="og:url" content="' + URL_RE + '"', html)
    if not m_url and fallback_url:
        m_url = re.fullmatch(URL_RE, fallback_url)
    m_host = re.search(r'inc_url1\s*=\s*"(?P<host>https?://[^"]+?)/?"', html)
    m_id = re.search(r"var\s+toonid\s*=\s*['\"](?P<id>\d+)['\"]", html)
    if not (m_url and m_host and m_id):
        return None
    return PageInfo(
        m_url.group("prefix"),
        m_url.group("page_url"),
        m_host.group("host"),
        m_id.group("id"),
    )


def parse_config_host(js_text: str) -> Optional[str]:
    """'/data/config.js'의 inc_url1(목록 데이터 호스트). 없으면 None."""
    m = re.search(r'inc_url1\s*=\s*"(?P<host>https?://[^"]+?)/?"', js_text or "")
    return m.group("host") if m else None


def resolve_data_host(info: PageInfo, feed_dir_path: Path) -> PageInfo:
    """config.js의 inc_url1이 있으면 그 호스트로 바꾼 PageInfo를 돌려준다."""
    crawler = Crawler(
        dir_path=feed_dir_path,
        method=Method.GET,
        headers={"Referer": info.url_prefix + "/"},
    )
    result, _, _ = crawler.run(f"{info.url_prefix}/data/config.js")
    host = parse_config_host(result) if result else None
    return info._replace(data_host=host) if host else info


def parse_clist(js_text: str) -> List[Dict[str, Any]]:
    """'var clist = [...];' 스크립트에서 회차 목록 JSON을 꺼낸다."""
    m = re.search(r"var\s+clist\s*=\s*(\[.*\])\s*;?\s*$", js_text, re.S)
    if not m:
        return []
    return json.loads(m.group(1))


def build_result_list(
    clist: List[Dict[str, Any]], url_prefix: str, toon_id: str
) -> List[Tuple[str, str, int]]:
    """회차 목록을 최신순 (link, title, 순번)으로 만든다. 순번은 od 오름차순 1부터다."""
    ordered = sorted(clist, key=lambda r: int(r["od"]))
    result_list: List[Tuple[str, str, int]] = []
    for num, r in enumerate(ordered, start=1):
        link = f"{url_prefix}/webtoons/{toon_id}/{r['id']}.html"
        title = re.sub(r"^\d+\s*-\s*", "", r["t"])
        title = re.sub(r"\s+", " ", title).strip()
        result_list.append((link, title, num))
    result_list.reverse()
    return result_list


def render_lines(
    result_list: List[Tuple[str, str, int]], num_of_recent_feeds: int
) -> List[str]:
    """'link\\tNNN. title' 라인 목록을 만든다."""
    return [
        "%s\t%03d. %s" % (link, num, title)
        for link, title, num in result_list[:num_of_recent_feeds]
    ]


def make_toonlist_url(info: PageInfo, now: datetime) -> str:
    """clist URL에 사이트와 같은 'v=s_YYYYmmddHHMM' 쿼리를 붙인다.

    쿼리가 없으면 Cloudflare 엣지 캐시(max-age 1년)가 오래된 clist를 돌려준다.
    """
    return f"{info.data_host}/data/toonlist/{info.toon_id}.js?v=s_{now:%Y%m%d%H%M}"


def fetch_clist(info: PageInfo, feed_dir_path: Path) -> List[Dict[str, Any]]:
    """작품 페이지를 Referer로 붙여 데이터 호스트에서 clist를 받는다."""
    url = make_toonlist_url(info, datetime.now())
    crawler = Crawler(
        dir_path=feed_dir_path,
        method=Method.GET,
        headers={"Referer": info.url_prefix + "/"},
    )
    result, error, _ = crawler.run(url)
    if not result:
        print(f"Error: can't get toonlist from '{url}', {error}", file=sys.stderr)
        return []
    return parse_clist(result)


def main() -> int:
    options = parse_args(sys.argv[1:])
    html = IO.read_stdin()
    info = parse_page_info(html, read_list_url(options.feed_dir_path))
    if not info:
        print("Error: can't find og:url, inc_url1 or toonid in page", file=sys.stderr)
        return -1

    info = resolve_data_host(info, options.feed_dir_path)
    clist = fetch_clist(info, options.feed_dir_path)
    result_list = build_result_list(clist, info.url_prefix, info.toon_id)
    for line in render_lines(result_list, options.num_of_recent_feeds):
        print(line)
    return 0


if __name__ == "__main__":
    if os.environ.get("TEST", ""):
        import unittest

        class TestCaptureItemBlacktoon(unittest.TestCase):
            PAGE = "\n".join(
                [
                    'inc_url1 = "https://ttjsde.speedwebgo.com";//toonlistjs',
                    '<meta property="og:url" content="https://blacktoon510.com/webtoon/11925.html"></head>',
                    "\tvar toonid = '11925';",
                ]
            )

            # 실제 https://bjst.speedwebgo.com/data/toonlist/11925.js 의 앞 2개·뒤 2개 항목을 줄였다.
            CLIST_JS = (
                'var clist = [{"id":"1080944","t":"0001 - \\ub9c8\\uc778\\ud654\\uc0b0 1\\ud654","u":"\\/webtoons\\/11925\\/1080944.html","od":1080944,"d":"2022-07-29"},'
                '{"id":"1080948","t":"0002 - \\ub9c8\\uc778\\ud654\\uc0b0 2\\ud654","u":"\\/webtoons\\/11925\\/1080948.html","od":1080948,"d":"2022-07-29"},'
                '{"id":"1626884","t":"\\ub9c8\\uc778\\ud654\\uc0b0 89\\ud654","u":"\\/webtoons\\/11925\\/1626884.html","od":1626884,"d":"2026-06-30"},'
                '{"id":"1626885","t":"\\ub9c8\\uc778\\ud654\\uc0b0 90\\ud654","u":"\\/webtoons\\/11925\\/1626885.html","od":1626885,"d":"2026-06-30"}];'
            )

            def test_parse_args(self):
                self.assertEqual(
                    parse_args(["-n", "10", "-f", "/x"]), Options(10, Path("/x"))
                )

            def test_parse_page_info(self):
                self.assertEqual(
                    parse_page_info(self.PAGE),
                    PageInfo(
                        "https://blacktoon510.com",
                        "https://blacktoon510.com/webtoon/11925.html",
                        "https://ttjsde.speedwebgo.com",
                        "11925",
                    ),
                )

            def test_parse_page_info_fallback_url(self):
                page = self.PAGE.replace(
                    '<meta property="og:url" content="https://blacktoon510.com/webtoon/11925.html">', ""
                )
                self.assertIsNone(parse_page_info(page))
                self.assertEqual(
                    parse_page_info(page, "https://blacktoon512.com/webtoon/11925.html"),
                    PageInfo(
                        "https://blacktoon512.com",
                        "https://blacktoon512.com/webtoon/11925.html",
                        "https://ttjsde.speedwebgo.com",
                        "11925",
                    ),
                )

            def test_parse_page_info_missing(self):
                self.assertIsNone(parse_page_info("<html></html>"))

            def test_make_toonlist_url(self):
                info = parse_page_info(self.PAGE)
                self.assertEqual(
                    make_toonlist_url(info, datetime(2026, 12, 2, 23, 15)),
                    "https://ttjsde.speedwebgo.com/data/toonlist/11925.js?v=s_202612022315",
                )

            def test_parse_config_host(self):
                cfg = 'inc_url = "https://djs.gotubex.com";//s\r\ninc_url1 = "https://bjst.gotubex.com";//toonlistjs\r\n'
                self.assertEqual(parse_config_host(cfg), "https://bjst.gotubex.com")
                self.assertIsNone(parse_config_host("var site_url = 'x';"))
                self.assertIsNone(parse_config_host(None))

            def test_parse_clist_invalid(self):
                self.assertEqual(parse_clist("var x = 1;"), [])

            def test_end_to_end(self):
                result = build_result_list(
                    parse_clist(self.CLIST_JS), "https://blacktoon510.com", "11925"
                )
                self.assertEqual(
                    render_lines(result, 3),
                    [
                        "https://blacktoon510.com/webtoons/11925/1626885.html\t004. 마인화산 90화",
                        "https://blacktoon510.com/webtoons/11925/1626884.html\t003. 마인화산 89화",
                        "https://blacktoon510.com/webtoons/11925/1080948.html\t002. 마인화산 2화",
                    ],
                )

        sys.exit(unittest.main())
    else:
        sys.exit(main())
