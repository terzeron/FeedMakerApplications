#!/usr/bin/env python


import os
import sys
import re
import getopt
from typing import List, Optional, Tuple
from bin.feed_maker_util import IO

# 뉴토끼 목록 페이지의 og:url/canonical은 죽은 미러를 가리킬 수 있으므로
# url prefix로 쓰지 않는다. 실제 접속 가능한 도메인을 기본값으로 두고
# -u 로 override 한다.
DEFAULT_URL_PREFIX = "https://newtoki1.org"

# 회차 목록은 <li class="list-item"> 하나가 한 회차다. 사이트가 매긴 전역
# 회차 번호는 wr-num, 링크와 제목은 a.item-subject 에 있다. 제목 뒤에는
# 댓글·좋아요 수 span이 붙으므로 첫 태그 앞 텍스트만 제목으로 쓴다.
# 페이지 사이드바 등 다른 목록과 섞이지 않도록 list-item 블록 단위로 찾는다.
_ITEM_PATTERN = re.compile(
    r'<li\b[^>]*\bclass="list-item"[^>]*>(?P<body>.*?)</li>',
    re.DOTALL,
)
_LINK_PATTERN = re.compile(
    r'<a\b(?=[^>]*\bclass="item-subject")[^>]*\bhref="(?P<link>/(?:webtoon|manhwa)/\d+/[^"]+)"[^>]*>'
    r'(?P<title>[^<]*)',
)

# 목록은 페이지(?epage=N)마다 따로 이 스크립트에 들어오므로 페이지 안에서
# 센 번호는 페이지끼리 겹친다. 사이트가 매긴 전역 회차 번호(wr-num)를
# 일련번호로 쓰고, 없을 때만 페이지 내 역순 번호로 대신한다.
_NO_PATTERN = re.compile(r'<div class="wr-num">\s*(\d+)\s*</div>')


def parse_args(argv: List[str]) -> Tuple[int, str]:
    """명령행 인자를 파싱해 (최근 피드 개수, url prefix)를 반환."""
    num_of_recent_feeds = 1000
    url_prefix = DEFAULT_URL_PREFIX
    optlist, _ = getopt.getopt(argv, "f:n:u:")
    for o, a in optlist:
        if o == "-n":
            num_of_recent_feeds = int(a)
        elif o == "-u":
            url_prefix = a.rstrip("/")
    return num_of_recent_feeds, url_prefix


def parse_feed_list(
    content: str, url_prefix: str
) -> List[Tuple[str, str, Optional[int]]]:
    """전체 HTML에서 list-item의 wr-num/item-subject를 짝지어 (link, title, 사이트 회차 번호) 목록을 만든다."""
    result_list: List[Tuple[str, str, Optional[int]]] = []
    for m in _ITEM_PATTERN.finditer(content):
        body = m.group("body")
        link_match = _LINK_PATTERN.search(body)
        if not link_match:
            continue
        no_match = _NO_PATTERN.search(body)
        no = int(no_match.group(1)) if no_match else None
        link = url_prefix + link_match.group("link")
        link = re.sub(r"&amp;", "&", link)
        title = link_match.group("title")
        title = re.sub(r"&nbsp;", " ", title)
        title = re.sub(r"\s+", " ", title).strip()
        result_list.append((link, title, no))
    return result_list


def render_lines(
    result_list: List[Tuple[str, str, Optional[int]]], num_of_recent_feeds: int
) -> List[str]:
    """사이트 회차 번호(없으면 전체 개수에서 센 역순 번호)로 'link\\t%03d. title' 라인 목록을 만든다."""
    num = len(result_list)
    lines: List[str] = []
    for link, title, no in result_list[:num_of_recent_feeds]:
        lines.append("%s\t%03d. %s" % (link, no if no is not None else num, title))
        num -= 1
    return lines


def main() -> int:
    num_of_recent_feeds, url_prefix = parse_args(sys.argv[1:])

    content = "\n".join(IO.read_stdin_as_line_list())
    result_list = parse_feed_list(content, url_prefix)

    for line in render_lines(result_list, num_of_recent_feeds):
        print(line)

    return 0


if __name__ == "__main__":
    if os.environ.get("TEST", ""):
        import unittest

        class TestCaptureItemSbxh(unittest.TestCase):
            # --- parse_args ---

            def test_parse_args_default(self):
                self.assertEqual(parse_args([]), (1000, DEFAULT_URL_PREFIX))

            def test_parse_args_num(self):
                self.assertEqual(parse_args(["-n", "5"]), (5, DEFAULT_URL_PREFIX))

            def test_parse_args_f_ignored(self):
                self.assertEqual(
                    parse_args(["-f", "feed.xml"]), (1000, DEFAULT_URL_PREFIX)
                )

            def test_parse_args_url_prefix_override(self):
                self.assertEqual(
                    parse_args(["-u", "https://newtoki2.org/"]),
                    (1000, "https://newtoki2.org"),
                )

            def test_parse_args_combined(self):
                self.assertEqual(
                    parse_args(["-f", ".", "-n", "3"]), (3, DEFAULT_URL_PREFIX)
                )

            # --- parse_feed_list ---

            def _item(self, link, title, no=1):
                return f'<li class="list-item" data-index="{no}"><div class="wr-num">{no}</div><div class="wr-subject"><a rel="fd62fd8db7" href="{link}" class="item-subject">{title}<span class="theme-episode-title-metrics"><span class="theme-episode-title-metric is-comment" title="댓글 3"><i class="fa fa-commenting-o"></i>3</span></span></a><div class="item-details"><span>2026.11.02</span></div></div><div class="wr-date hidden-xs">2026.11.02</div></li>'

            def test_parse_feed_list_basic(self):
                content = self._item(
                    "/webtoon/67137961/goodtoon-82274393522238", "군림천하 60화", 63
                )
                self.assertEqual(
                    parse_feed_list(content, DEFAULT_URL_PREFIX),
                    [
                        (
                            "https://newtoki1.org/webtoon/67137961/goodtoon-82274393522238",
                            "군림천하 60화",
                            63,
                        )
                    ],
                )

            def test_parse_feed_list_real_markup_with_whitespace(self):
                # 실제 사이트 마크업: 줄바꿈·들여쓰기가 있고 제목 뒤에 댓글 수 span이 붙는다.
                content = '''<li class="list-item" data-index="62">
          <div class="wr-num">62</div>
          <div class="wr-subject">
            <a rel="fd62fd8db7" href="/webtoon/67137961/tkor5-1191795" class="item-subject">
              군림천하 59화<span class="theme-episode-title-metrics"><span class="theme-episode-title-metric is-comment" title="댓글 3"><i class="fa fa-commenting-o"></i>3</span></span>
            </a>
          </div>
        </li>'''
                self.assertEqual(
                    parse_feed_list(content, DEFAULT_URL_PREFIX),
                    [("https://newtoki1.org/webtoon/67137961/tkor5-1191795", "군림천하 59화", 62)],
                )

            def test_parse_feed_list_multiple_preserves_order(self):
                content = self._item("/webtoon/1/196", "196화", 196) + self._item(
                    "/webtoon/1/195", "195화", 195
                )
                self.assertEqual(
                    parse_feed_list(content, "https://newtoki1.org"),
                    [
                        ("https://newtoki1.org/webtoon/1/196", "196화", 196),
                        ("https://newtoki1.org/webtoon/1/195", "195화", 195),
                    ],
                )

            def test_parse_feed_list_collapses_title_whitespace(self):
                content = self._item(
                    "/webtoon/1/1", "  0097 -  1년차   만렙&nbsp;매니저 97화 "
                )
                self.assertEqual(
                    parse_feed_list(content, "https://newtoki1.org"),
                    [
                        (
                            "https://newtoki1.org/webtoon/1/1",
                            "0097 - 1년차 만렙 매니저 97화",
                            1,
                        )
                    ],
                )

            def test_parse_feed_list_manhwa_path(self):
                # 만화(/manhwa/) 목록도 웹툰(/webtoon/)과 같은 마크업을 쓴다.
                content = self._item("/manhwa/8470/68067", "15권", 15)
                self.assertEqual(
                    parse_feed_list(content, DEFAULT_URL_PREFIX),
                    [("https://newtoki1.org/manhwa/8470/68067", "15권", 15)],
                )

            def test_parse_feed_list_missing_no_does_not_borrow_next_item(self):
                # 번호 div가 없는 항목이 다음 항목의 번호를 가져가면 안 된다.
                content = '<li class="list-item"><a href="/webtoon/1/2" class="item-subject">2화</a></li>' + self._item("/webtoon/1/1", "1화", 1)
                self.assertEqual(
                    parse_feed_list(content, "https://newtoki1.org"),
                    [
                        ("https://newtoki1.org/webtoon/1/2", "2화", None),
                        ("https://newtoki1.org/webtoon/1/1", "1화", 1),
                    ],
                )

            def test_parse_feed_list_ignores_item_subject_outside_list_item(self):
                # 사이드바 추천 목록 등 list-item 밖의 링크는 회차로 보지 않는다.
                content = '<a href="/webtoon/2/9" class="item-subject">다른 작품</a>' + self._item("/webtoon/1/1", "1화", 1)
                self.assertEqual(
                    parse_feed_list(content, DEFAULT_URL_PREFIX),
                    [("https://newtoki1.org/webtoon/1/1", "1화", 1)],
                )

            def test_parse_feed_list_empty(self):
                self.assertEqual(parse_feed_list("", DEFAULT_URL_PREFIX), [])

            # --- render_lines ---

            def test_render_lines_numbering_descends_from_total(self):
                result = [("l1", "A", None), ("l2", "B", None), ("l3", "C", None)]
                self.assertEqual(
                    render_lines(result, 1000),
                    ["l1\t003. A", "l2\t002. B", "l3\t001. C"],
                )

            def test_render_lines_limit_keeps_total_based_numbering(self):
                result = [("l1", "A", None), ("l2", "B", None), ("l3", "C", None)]
                self.assertEqual(render_lines(result, 2), ["l1\t003. A", "l2\t002. B"])

            def test_render_lines_uses_site_no_across_pages(self):
                # 2페이지(?epage=2)를 따로 처리해도 1페이지와 번호가 겹치지 않는다.
                page1 = [("l120", "120화", 120), ("l21", "21화", 21)]
                page2 = [("l20", "20화", 20), ("l1", "1화", 1)]
                self.assertEqual(render_lines(page1, 1000), ["l120\t120. 120화", "l21\t021. 21화"])
                self.assertEqual(render_lines(page2, 1000), ["l20\t020. 20화", "l1\t001. 1화"])

            def test_render_lines_mixes_site_no_and_fallback(self):
                result = [("l1", "A", 50), ("l2", "B", None)]
                self.assertEqual(render_lines(result, 1000), ["l1\t050. A", "l2\t001. B"])

            def test_render_lines_empty(self):
                self.assertEqual(render_lines([], 1000), [])

        sys.exit(unittest.main())
    else:
        sys.exit(main())
