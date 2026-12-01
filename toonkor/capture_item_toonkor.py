#!/usr/bin/env python


import os
import sys
import re
import getopt
from typing import List, NamedTuple, Optional, Tuple
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from bin.feed_maker_util import IO


class Options(NamedTuple):
    num_of_recent_feeds: int = 1000
    episode: Optional[int] = None


def parse_args(argv: List[str]) -> Options:
    """최근 피드 개수와 선택할 회차를 읽는다. -f는 FeedMaker 호환용이다."""
    num_of_recent_feeds = 1000
    episode = None
    optlist, _ = getopt.getopt(argv, "f:n:", ["episode="])
    for o, a in optlist:
        if o == "-n":
            num_of_recent_feeds = int(a)
        elif o == "--episode":
            episode = int(a)
    if num_of_recent_feeds < 0 or (episode is not None and episode < 1):
        raise ValueError("-n must be nonnegative; --episode must be positive")
    return Options(num_of_recent_feeds, episode)


def parse_feed_list(line_list: List[str]) -> List[Tuple[str, str]]:
    """회차 셀의 링크와 실제 제목을 읽고 날짜, 댓글, HTML 태그를 제외한다."""
    soup = BeautifulSoup("\n".join(line_list), "html.parser")
    meta = soup.find("meta", property="og:url")
    if not meta or not meta.get("content"):
        return []
    page_url = str(meta["content"])
    result_list: List[Tuple[str, str]] = []
    for cell in soup.select("td.content__title[data-role]"):
        anchor = cell.select_one("a[aria-label]")
        title = anchor.get("aria-label") if anchor else cell.get("alt")
        if not title:
            for extra in cell.select(".ep-c, .ep-d"):
                extra.decompose()
            title = (cell.select_one(".ep-row") or cell).get_text(" ", strip=True)
        title = " ".join(str(title).split())
        link = urljoin(page_url, str(cell["data-role"]))
        if title and urlsplit(link).scheme in ("http", "https"):
            result_list.append((link, title))
    return result_list


def render_lines(
    result_list: List[Tuple[str, str]],
    num_of_recent_feeds: int,
    episode: Optional[int] = None,
) -> List[str]:
    """제목의 화수를 번호로 쓴다. 지정한 회차를 고른 뒤 개수 제한을 적용한다."""
    chapters = [
        int(match.group(1))
        if (match := re.search(r"(?<!\d)(\d+)\s*화", title))
        else None
        for _, title in result_list
    ]
    last_chapter = max((number for number in chapters if number is not None), default=0)
    lines: List[str] = []
    for index, (link, title) in enumerate(result_list):
        chapter = chapters[index]
        if episode is not None and chapter != episode:
            continue
        num = chapter if chapter is not None else len(result_list) - index
        if chapter is None and "프롤로그" in title:
            num = 0
        elif chapter is None and "마지막화" in title:
            num = last_chapter + 1
        lines.append("%s\t%03d. %s" % (link, num, title))
    return lines[:num_of_recent_feeds]


def main() -> int:
    try:
        options = parse_args(sys.argv[1:])
    except (getopt.GetoptError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    line_list = IO.read_stdin_as_line_list()
    result_list = parse_feed_list(line_list)

    lines = render_lines(result_list, options.num_of_recent_feeds, options.episode)
    if options.episode is not None and options.num_of_recent_feeds and not lines:
        print(f"Error: episode {options.episode} not found", file=sys.stderr)
        return 1
    for line in lines:
        print(line)

    return 0


if __name__ == "__main__":
    if os.environ.get("TEST", ""):
        import unittest

        class TestCaptureItemToonkor(unittest.TestCase):
            # --- parse_args ---

            def test_parse_args_default(self):
                self.assertEqual(parse_args([]), Options(1000))

            def test_parse_args_num(self):
                self.assertEqual(parse_args(["-n", "5"]), Options(5))

            # --- parse_feed_list ---

            def _page(self, items):
                lines = ['<meta property="og:url" content="https://toonkor.test/x" />']
                for link, title in items:
                    lines.append(f'<td class="content__title" data-role="{link}">')
                    lines.append(f"  {title} </td>")
                return lines

            def test_parse_feed_list_basic(self):
                lines = self._page([("/page/1", "1화")])
                self.assertEqual(
                    parse_feed_list(lines), [("https://toonkor.test/page/1", "1화")]
                )

            def test_parse_feed_list_unescapes_amp(self):
                lines = self._page([("/page/1&amp;x=2", "T")])
                self.assertEqual(
                    parse_feed_list(lines)[0][0], "https://toonkor.test/page/1&x=2"
                )

            def test_parse_feed_list_multiple(self):
                lines = self._page([("/p/1", "A"), ("/p/2", "B")])
                self.assertEqual([t for _, t in parse_feed_list(lines)], ["A", "B"])

            def test_parse_feed_list_requires_og_url(self):
                lines = [
                    '<td class="content__title" data-role="/p/1">',
                    "  T </td>",
                ]
                self.assertEqual(parse_feed_list(lines), [])

            def test_parse_feed_list_empty(self):
                self.assertEqual(parse_feed_list([]), [])

            # --- render_lines ---

            def test_render_lines_numbering_descends_from_total(self):
                result = [("l1", "A"), ("l2", "B"), ("l3", "C")]
                self.assertEqual(
                    render_lines(result, 1000),
                    ["l1\t003. A", "l2\t002. B", "l3\t001. C"],
                )

            def test_render_lines_limit_keeps_total_based_numbering(self):
                result = [("l1", "A"), ("l2", "B"), ("l3", "C")]
                self.assertEqual(render_lines(result, 2), ["l1\t003. A", "l2\t002. B"])

            def test_render_lines_empty(self):
                self.assertEqual(render_lines([], 1000), [])

            # --- end-to-end with real sampled crawl data ---
            # 입력: crawler.py(--render-js=true)로 toonkor 현행 도메인(tkr501.com)의 시리즈 페이지
            #       /webtoon/4430 을 받아온 실제 HTML 중 파서가 매칭하는 영역(og:url + content__title td
            #       + 업로드일자 셀) 3개만 샘플링. 제목과 화수는 alt에서 읽는다.
            REAL_SAMPLE_LINES = [
                '<meta property="og:url" content="https://tkr501.com/webtoon/4430"></head>',
                '\t\t\t\t\t\t<td style="padding: 1%;" class="content__title" name="view_list" data-role="/webtoon/990130/4430" alt="던전 리셋 266화" id="ortitle990130"><span style="margin-top: 1rem;font-size: 1.6rem;font-weight: bold;">던전 리셋 266화</span>',
                "\t\t\t\t\t\t\t25-09-29\t\t\t\t\t\t</td>",
                '\t\t\t\t\t\t<td style="padding: 1%;" class="content__title" name="view_list" data-role="/webtoon/988736/4430" alt="던전 리셋 265화" id="ortitle988736"><span style="margin-top: 1rem;font-size: 1.6rem;font-weight: bold;">던전 리셋 265화</span>',
                "\t\t\t\t\t\t\t25-09-22\t\t\t\t\t\t</td>",
                '\t\t\t\t\t\t<td style="padding: 1%;" class="content__title" name="view_list" data-role="/webtoon/986132/4430" alt="던전 리셋 264화" id="ortitle986132"><span style="margin-top: 1rem;font-size: 1.6rem;font-weight: bold;">던전 리셋 264화</span>',
                "\t\t\t\t\t\t\t25-09-08\t\t\t\t\t\t</td>",
            ]

            def test_real_sample_end_to_end(self):
                result = parse_feed_list(self.REAL_SAMPLE_LINES)
                lines = render_lines(result, 5)
                self.assertEqual(
                    lines,
                    [
                        "https://tkr501.com/webtoon/990130/4430\t266. 던전 리셋 266화",
                        "https://tkr501.com/webtoon/988736/4430\t265. 던전 리셋 265화",
                        "https://tkr501.com/webtoon/986132/4430\t264. 던전 리셋 264화",
                    ],
                )

        sys.exit(unittest.main())
    else:
        sys.exit(main())
