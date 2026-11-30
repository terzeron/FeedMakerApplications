#!/usr/bin/env python

"""굿툰(goodtoon) 작품 페이지에서 회차 목록을 'link<TAB>NNN. title'로 캡처한다.

사이트는 WordPress Madara 테마다. 작품 페이지 HTML에는 회차 목록이 없고,
페이지 스크립트가 '{작품 URL}ajax/chapters/'에 POST해서 목록을 채운다.
그래서 stdin 작품 페이지에서 og:url과 og:title만 뽑고 목록은 직접 POST로 받는다.

번호는 제목 끝의 'N화'다. 같은 화가 두 URL로 중복 등록된 경우가 있어
목록(최신순)에서 먼저 나온 URL만 남긴다. 제목은 '작품명 N화'로 정규화한다.
"""

import html
import os
import re
import sys
import getopt
from pathlib import Path
from typing import List, NamedTuple, Optional, Tuple

from bin.crawler import Crawler, Method
from bin.feed_maker_util import IO


class Options(NamedTuple):
    num_of_recent_feeds: int
    feed_dir_path: Path


class PageInfo(NamedTuple):
    page_url: str
    series_title: str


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


def parse_page_info(html: str) -> Optional[PageInfo]:
    """작품 페이지 HTML에서 og:url과 og:title을 뽑는다."""
    m_url = re.search(
        r'<meta property="og:url" content="(?P<url>https?://[^"]+)"', html
    )
    m_title = re.search(r'<meta property="og:title" content="(?P<title>[^"]+)"', html)
    if not (m_url and m_title):
        return None
    page_url = m_url.group("url")
    if not page_url.endswith("/"):
        page_url += "/"
    return PageInfo(page_url, m_title.group("title").strip())


def parse_chapter_list(html: str) -> List[Tuple[str, str]]:
    """ajax/chapters 응답에서 (link, raw title) 목록을 사이트 순서(최신순)대로 뽑는다."""
    return [
        (
            m.group("link").replace("&amp;", "&"),
            re.sub(r"\s+", " ", m.group("title")).strip(),
        )
        for m in re.finditer(
            r'<li class="wp-manga-chapter[^"]*">\s*<a href="(?P<link>[^"]+)">\s*(?P<title>[^<]+?)\s*</a>',
            html,
        )
    ]


def build_result_list(
    chapter_list: List[Tuple[str, str]], series_title: str
) -> List[Tuple[str, str, int]]:
    """제목의 화수로 (link, title, num)을 만든다. 같은 화는 먼저 나온 것만 남긴다."""
    result_list: List[Tuple[str, str, int]] = []
    seen: set[int] = set()
    for link, raw_title in chapter_list:
        # 사이트가 제목 끝에 &nbsp;를 붙인다(2026-11-30). 엔티티를 풀고 공백을 지운 뒤 화수를 찾는다.
        # "67화 시즌1 최종화"처럼 화수 뒤에 글자가 붙는 회차도 있어 끝이 아닌 첫 N화를 쓴다.
        clean = html.unescape(raw_title).replace("\xa0", " ").strip()
        # 회차 제목이 "010"처럼 숫자뿐인 작품도 있다(2026-11-30 불사신 혈량)
        m = re.search(r"(\d+)화", clean) or re.fullmatch(r"0*(\d+)", clean)
        if not m:
            print(
                f"Warning: skip chapter without number '{raw_title}' ({link})",
                file=sys.stderr,
            )
            continue
        num = int(m.group(1))
        if num in seen:
            continue
        seen.add(num)
        result_list.append((link, f"{series_title} {num}화", num))
    return result_list


def render_lines(
    result_list: List[Tuple[str, str, int]], num_of_recent_feeds: int
) -> List[str]:
    """'link\\tNNN. title' 라인 목록을 만든다."""
    return [
        "%s\t%03d. %s" % (link, num, title)
        for link, title, num in result_list[:num_of_recent_feeds]
    ]


def fetch_chapter_html(info: PageInfo, feed_dir_path: Path) -> str:
    """작품 URL의 ajax/chapters/에 POST해서 회차 목록 HTML을 받는다."""
    url = info.page_url + "ajax/chapters/"
    crawler = Crawler(
        dir_path=feed_dir_path,
        method=Method.POST,
        headers={"Referer": info.page_url, "X-Requested-With": "XMLHttpRequest"},
    )
    result, error, _ = crawler.run(url)
    if not result:
        print(f"Error: can't get chapter list from '{url}', {error}", file=sys.stderr)
        return ""
    return result


def main() -> int:
    options = parse_args(sys.argv[1:])
    info = parse_page_info(IO.read_stdin())
    if not info:
        print("Error: can't find og:url or og:title in page", file=sys.stderr)
        return -1

    chapter_list = parse_chapter_list(fetch_chapter_html(info, options.feed_dir_path))
    for line in render_lines(
        build_result_list(chapter_list, info.series_title), options.num_of_recent_feeds
    ):
        print(line)
    return 0


if __name__ == "__main__":
    if os.environ.get("TEST", ""):
        import unittest

        class TestCaptureItemGoodtoon(unittest.TestCase):
            PAGE = "\n".join(
                [
                    '<meta property="og:title" content="수상한 소공자는 천하십대고수" />',
                    '<meta property="og:url" content="https://www.goodtoon013.com/manga/gt-16757/" />',
                ]
            )

            # 실제 https://www.goodtoon013.com/manga/gt-16757/ajax/chapters/ 응답 일부.
            # 124화가 /124/와 /1004770/ 두 URL로 중복되고, 오래된 회차는 '0001 - ' 접두어나 'N화'만 있다.
            CHAPTERS = "\n".join(
                [
                    '<ul class="main version-chap no-volumn">',
                    '<li class="wp-manga-chapter    ">',
                    '<a href="https://www.goodtoon013.com/manga/gt-16757/124/">',
                    "\t수상한 소공자는 천하십대고수 124화\t\t\t\t\t\t\t\t</a>",
                    '<span class="chapter-release-date"><i>26.06.11</i></span>',
                    "</li>",
                    '<li class="wp-manga-chapter    ">',
                    '<a href="https://www.goodtoon013.com/manga/gt-16757/1004770/">',
                    "\t수상한 소공자는 천하십대고수 124화\t\t</a>",
                    "</li>",
                    '<li class="wp-manga-chapter    ">',
                    '<a href="https://www.goodtoon013.com/manga/gt-16757/844894/">',
                    "\t63화\t</a>",
                    "</li>",
                    '<li class="wp-manga-chapter    ">',
                    '<a href="https://www.goodtoon013.com/manga/gt-16757/719907/">',
                    "\t0001 - 수상한 소공자는 천하십대고수 1화\t</a>",
                    "</li>",
                ]
            )

            def test_parse_args(self):
                self.assertEqual(
                    parse_args(["-n", "10", "-f", "/x"]), Options(10, Path("/x"))
                )

            def test_parse_page_info(self):
                self.assertEqual(
                    parse_page_info(self.PAGE),
                    PageInfo(
                        "https://www.goodtoon013.com/manga/gt-16757/",
                        "수상한 소공자는 천하십대고수",
                    ),
                )

            def test_parse_page_info_adds_trailing_slash(self):
                page = self.PAGE.replace("gt-16757/", "gt-16757")
                self.assertEqual(
                    parse_page_info(page).page_url,
                    "https://www.goodtoon013.com/manga/gt-16757/",
                )

            def test_parse_page_info_missing(self):
                self.assertIsNone(parse_page_info("<html></html>"))

            def test_parse_chapter_list_empty(self):
                self.assertEqual(parse_chapter_list(""), [])

            def test_end_to_end(self):
                result = build_result_list(
                    parse_chapter_list(self.CHAPTERS), "수상한 소공자는 천하십대고수"
                )
                self.assertEqual(
                    render_lines(result, 1000),
                    [
                        "https://www.goodtoon013.com/manga/gt-16757/124/\t124. 수상한 소공자는 천하십대고수 124화",
                        "https://www.goodtoon013.com/manga/gt-16757/844894/\t063. 수상한 소공자는 천하십대고수 63화",
                        "https://www.goodtoon013.com/manga/gt-16757/719907/\t001. 수상한 소공자는 천하십대고수 1화",
                    ],
                )

            def test_render_lines_limit(self):
                result = build_result_list(parse_chapter_list(self.CHAPTERS), "T")
                self.assertEqual(len(render_lines(result, 1)), 1)

        sys.exit(unittest.main())
    else:
        sys.exit(main())
