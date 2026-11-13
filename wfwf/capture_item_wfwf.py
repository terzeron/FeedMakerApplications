#!/usr/bin/env python


import os
import sys
import re
import getopt
from typing import List, Optional, Tuple
from bin.feed_maker_util import IO


def parse_args(argv: List[str]) -> int:
    """명령행 인자를 파싱해 최근 피드 개수를 반환."""
    num_of_recent_feeds = 1000
    optlist, _ = getopt.getopt(argv, "n:f:")
    for o, a in optlist:
        if o == "-n":
            num_of_recent_feeds = int(a)
    return num_of_recent_feeds


def parse_feed_list(line_list: List[str]) -> List[Tuple[str, str, Optional[int]]]:
    """og:url로 url prefix를 잡은 뒤 ep-item anchor/ep-title을 상태머신으로 추적해 (link, title, data-num) 목록을 만든다."""
    link = ""
    data_num: Optional[int] = None
    url_prefix = ""
    state = 0
    result_list: List[Tuple[str, str, Optional[int]]] = []
    for line in line_list:
        if state == 0:
            m = re.search(
                r'<meta property="og:url" content="(?P<url_prefix>https?://[^/]+)[^"]*"\s*/?>',
                line,
            )
            if m:
                url_prefix = m.group("url_prefix")
                state = 1
        elif state == 1:
            m = re.search(
                r'<a(?:[^>]*)class="ep-item"(?:[^>]*)href="(?P<link>/[^"]*)"', line
            )
            if m:
                link = url_prefix + m.group("link")
                link = re.sub(r"&amp;", "&", link)
                m_num = re.search(r'data-num="(?P<num>\d+)"', line)
                data_num = int(m_num.group("num")) if m_num else None
                state = 2
        elif state == 2:
            m = re.search(
                r'<span class="ep-title">\s*(?P<title>[^<]+?)\s*</span>', line
            )
            if m:
                title = m.group("title")
                title = re.sub(r"\s+", " ", title)
                title = re.sub(r"&nbsp;", " ", title)
                result_list.append((link, title, data_num))
                state = 1
    return result_list


def render_lines(
    result_list: List[Tuple[str, str, Optional[int]]], num_of_recent_feeds: int
) -> List[str]:
    """'link\\t%03d. title' 라인 목록을 만든다.

    list_url_list가 여러 페이지면 페이지마다 따로 실행되므로, 페이지 내 개수 기반
    번호는 페이지끼리 겹친다. 사이트 고유 번호(data-num)가 있으면 그 값을 쓰고,
    없을 때만 전체 개수에서 역순으로 센 번호를 쓴다.
    """
    num = len(result_list)
    lines: List[str] = []
    for link, title, data_num in result_list[:num_of_recent_feeds]:
        lines.append("%s\t%03d. %s" % (link, data_num if data_num is not None else num, title))
        num -= 1
    return lines


def main() -> int:
    num_of_recent_feeds = parse_args(sys.argv[1:])

    line_list = IO.read_stdin_as_line_list()
    result_list = parse_feed_list(line_list)

    for line in render_lines(result_list, num_of_recent_feeds):
        print(line)

    return 0


if __name__ == "__main__":
    if os.environ.get("TEST", ""):
        import unittest

        class TestCaptureItemWfwf(unittest.TestCase):
            # --- parse_args ---

            def test_parse_args_default(self):
                self.assertEqual(parse_args([]), 1000)

            def test_parse_args_num(self):
                self.assertEqual(parse_args(["-n", "5"]), 5)

            def test_parse_args_f_ignored(self):
                self.assertEqual(parse_args(["-f", "feed.xml"]), 1000)

            def test_parse_args_combined(self):
                self.assertEqual(parse_args(["-f", ".", "-n", "3"]), 3)

            # --- parse_feed_list ---

            def _page(self, items):
                lines = [
                    '<meta property="og:url" content="https://wfwf.test/list?id=1" />'
                ]
                for link, title in items:
                    lines.append(f'<a class="ep-item" href="{link}">')
                    lines.append(f'<span class="ep-title">{title}</span>')
                return lines

            def test_parse_feed_list_basic(self):
                lines = self._page([("/cartoon/100", "Title One")])
                self.assertEqual(
                    parse_feed_list(lines),
                    [("https://wfwf.test/cartoon/100", "Title One", None)],
                )

            def test_parse_feed_list_multiple(self):
                lines = self._page([("/c/1", "T1"), ("/c/2", "T2")])
                self.assertEqual(
                    parse_feed_list(lines),
                    [
                        ("https://wfwf.test/c/1", "T1", None),
                        ("https://wfwf.test/c/2", "T2", None),
                    ],
                )

            def test_parse_feed_list_unescapes_amp_in_link(self):
                lines = [
                    '<meta property="og:url" content="https://wfwf.test/list" />',
                    '<a class="ep-item" href="/c/1&amp;x=2&amp;num=1">',
                    '<span class="ep-title">T</span>',
                ]
                self.assertEqual(
                    parse_feed_list(lines), [("https://wfwf.test/c/1&x=2&num=1", "T", None)]
                )

            def test_parse_feed_list_collapses_title_whitespace(self):
                lines = [
                    '<meta property="og:url" content="https://wfwf.test/list" />',
                    '<a class="ep-item" href="/c/1">',
                    '<span class="ep-title">  Hello   World&nbsp;! </span>',
                ]
                self.assertEqual(
                    parse_feed_list(lines),
                    [("https://wfwf.test/c/1", "Hello World !", None)],
                )

            def test_parse_feed_list_captures_data_num(self):
                lines = [
                    '<meta property="og:url" content="https://wfwf.test/list" />',
                    '<a class="ep-item" href="/c/1" data-num="319">',
                    '<span class="ep-title">T</span>',
                ]
                self.assertEqual(
                    parse_feed_list(lines), [("https://wfwf.test/c/1", "T", 319)]
                )

            def test_parse_feed_list_no_meta_returns_empty(self):
                lines = [
                    '<a class="ep-item" href="/c/1">',
                    '<span class="ep-title">T</span>',
                ]
                self.assertEqual(parse_feed_list(lines), [])

            def test_parse_feed_list_empty(self):
                self.assertEqual(parse_feed_list([]), [])

            # --- render_lines ---

            def test_render_lines_numbering_descends_from_total(self):
                result = [("l1", "A", None), ("l2", "B", None), ("l3", "C", None)]
                self.assertEqual(
                    render_lines(result, 1000),
                    ["l1\t003. A", "l2\t002. B", "l3\t001. C"],
                )

            def test_render_lines_limit_keeps_total_based_numbering(self):
                result = [("l1", "A", None), ("l2", "B", None), ("l3", "C", None)]
                # 전체 3개 기준으로 번호를 매기되 상위 2개만 출력
                self.assertEqual(render_lines(result, 2), ["l1\t003. A", "l2\t002. B"])

            def test_render_lines_uses_data_num_when_present(self):
                # 여러 페이지로 나뉜 목록도 사이트 고유 번호를 쓰므로 번호가 겹치지 않는다
                result = [("l1", "A", 319), ("l2", "B", 318)]
                self.assertEqual(
                    render_lines(result, 1000), ["l1\t319. A", "l2\t318. B"]
                )

            def test_render_lines_falls_back_per_item_without_data_num(self):
                result = [("l1", "A", 50), ("l2", "B", None)]
                self.assertEqual(
                    render_lines(result, 1000), ["l1\t050. A", "l2\t001. B"]
                )

            def test_render_lines_empty(self):
                self.assertEqual(render_lines([], 1000), [])

            # --- end-to-end with real sampled crawl data ---
            # 입력: crawler.py로 list_url(https://wfwf416.com/cl?toon=12235)을
            #       받아온 실제 HTML 중 파서가 매칭하는 영역(og:url meta + ep-item
            #       anchor/ep-title 블록 3개)만 샘플링한 것.
            # 기대 출력: 동일 입력을 'capture_item_wfwf.py -n 5'로 직접 실행해 캡처한 결과.
            REAL_SAMPLE_LINES = [
                '<meta property="og:url" content="https://wfwf416.com">',
                '    <a class="ep-item" href="/cv?toon=12235&num=64" data-num="64">',
                '      <div class="ep-num">64</div>',
                '      <div class="ep-content"><span class="ep-title">검은사기 34권</span></div>',
                '      <div class="ep-date">2018-09-27</div>',
                "    </a>",
                '    <a class="ep-item" href="/cv?toon=12235&num=63" data-num="63">',
                '      <div class="ep-num">63</div>',
                '      <div class="ep-content"><span class="ep-title">검은사기 33권</span></div>',
                '      <div class="ep-date">2018-09-27</div>',
                "    </a>",
                '    <a class="ep-item" href="/cv?toon=12235&num=62" data-num="62">',
                '      <div class="ep-num">62</div>',
                '      <div class="ep-content"><span class="ep-title">검은사기 32권</span></div>',
                '      <div class="ep-date">2018-09-27</div>',
                "    </a>",
            ]

            def test_real_sample_end_to_end(self):
                result = parse_feed_list(self.REAL_SAMPLE_LINES)
                lines = render_lines(result, 5)
                self.assertEqual(
                    lines,
                    [
                        "https://wfwf416.com/cv?toon=12235&num=64\t064. 검은사기 34권",
                        "https://wfwf416.com/cv?toon=12235&num=63\t063. 검은사기 33권",
                        "https://wfwf416.com/cv?toon=12235&num=62\t062. 검은사기 32권",
                    ],
                )

        sys.exit(unittest.main())
    else:
        sys.exit(main())
