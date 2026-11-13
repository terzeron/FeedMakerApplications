#!/usr/bin/env python


import os
import sys
import re
import getopt
from typing import List, Optional, Tuple
from bin.feed_maker_util import IO

# sbxh(뉴토끼 계열) 목록 페이지는 og:url/canonical이 죽은 미러(sbxh6 등,
# 텔레그램 주소 채널로 redirect)를 가리키므로 url prefix로 쓸 수 없다.
# 실제 접속 가능한 도메인을 기본값으로 두고 -u 로 override 한다.
DEFAULT_URL_PREFIX = "https://sbxh9.com"

# Next.js SSR HTML은 한 줄이 매우 길어 line 단위 상태머신 대신 전체 blob에
# 정규식을 적용한다. class="ep-row-v2-link" anchor 안의 href와, 그 뒤
# ep-row-v2-title > strong 텍스트를 (link, title)로 짝짓는다.
# 사이트가 anchor 속성 순서를 바꾸고(href가 class 앞) data-ntk-soft-link
# 같은 속성을 추가해도 깨지지 않도록, class 존재는 lookahead로 확인하고
# href는 태그 내 위치와 무관하게 뽑는다.
_ITEM_PATTERN = re.compile(
    r'<a\b(?=[^>]*\bclass="ep-row-v2-link")[^>]*\bhref="(?P<link>/(?:webtoon|manhwa)/\d+/[^"]+)"[^>]*>'
    r'(?P<body>.*?)<div class="ep-row-v2-title"><strong>(?P<title>.*?)</strong>',
    re.DOTALL,
)

# 목록은 페이지(?epage=N)마다 따로 이 스크립트에 들어오므로 페이지 안에서
# 센 번호는 페이지끼리 겹친다. 사이트가 매긴 전역 회차 번호(ep-row-v2-no)를
# 일련번호로 쓰고, 없을 때만 페이지 내 역순 번호로 대신한다.
_NO_PATTERN = re.compile(r'<span class="ep-row-v2-no">\s*(\d+)\s*</span>')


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
    """전체 HTML에서 ep-row-v2-link/no/title를 짝지어 (link, title, 사이트 회차 번호) 목록을 만든다."""
    result_list: List[Tuple[str, str, Optional[int]]] = []
    for m in _ITEM_PATTERN.finditer(content):
        no_match = _NO_PATTERN.search(m.group("body"))
        no = int(no_match.group(1)) if no_match else None
        link = url_prefix + m.group("link")
        link = re.sub(r"&amp;", "&", link)
        title = m.group("title")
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
                    parse_args(["-u", "https://sbxh10.com/"]),
                    (1000, "https://sbxh10.com"),
                )

            def test_parse_args_combined(self):
                self.assertEqual(
                    parse_args(["-f", ".", "-n", "3"]), (3, DEFAULT_URL_PREFIX)
                )

            # --- parse_feed_list ---

            def _item(self, link, title, no=1):
                return f'<a class="ep-row-v2-link" href="{link}"><div class="ep-row-v2-thumb"><img src="x"/><span class="ep-row-v2-no">{no}</span></div><div class="ep-row-v2-body"><div class="ep-row-v2-title"><strong>{title}</strong></div></div></a>'

            def test_parse_feed_list_basic(self):
                content = self._item(
                    "/webtoon/57369982/1237502", "1년차 만렙 매니저 97화"
                )
                self.assertEqual(
                    parse_feed_list(content, DEFAULT_URL_PREFIX),
                    [
                        (
                            "https://sbxh9.com/webtoon/57369982/1237502",
                            "1년차 만렙 매니저 97화",
                            1,
                        )
                    ],
                )

            def test_parse_feed_list_nonnumeric_epid(self):
                content = self._item(
                    "/webtoon/57369982/kp-57369982-69705723", "1년차 만렙 매니저 196화"
                )
                self.assertEqual(
                    parse_feed_list(content, DEFAULT_URL_PREFIX),
                    [
                        (
                            "https://sbxh9.com/webtoon/57369982/kp-57369982-69705723",
                            "1년차 만렙 매니저 196화",
                            1,
                        )
                    ],
                )

            def test_parse_feed_list_multiple_preserves_order(self):
                content = self._item("/webtoon/1/196", "196화") + self._item(
                    "/webtoon/1/195", "195화"
                )
                self.assertEqual(
                    parse_feed_list(content, "https://sbxh9.com"),
                    [
                        ("https://sbxh9.com/webtoon/1/196", "196화", 1),
                        ("https://sbxh9.com/webtoon/1/195", "195화", 1),
                    ],
                )

            def test_parse_feed_list_collapses_title_whitespace(self):
                content = self._item(
                    "/webtoon/1/1", "  0097 -  1년차   만렙&nbsp;매니저 97화 "
                )
                self.assertEqual(
                    parse_feed_list(content, "https://sbxh9.com"),
                    [
                        (
                            "https://sbxh9.com/webtoon/1/1",
                            "0097 - 1년차 만렙 매니저 97화",
                            1,
                        )
                    ],
                )

            def test_parse_feed_list_href_before_class(self):
                # 실제 사이트 마크업: href가 class 앞에 오고 data-ntk-soft-link 속성이 붙는다.
                content = '<a href="/webtoon/59771249/1591484" class="ep-row-v2-link" data-ntk-soft-link=""><div class="ep-row-v2-thumb"><span class="ep-row-v2-no">136</span></div><div class="ep-row-v2-body"><div class="ep-row-v2-title"><strong>사신표월 시즌3 41화(시즌3 마지막화)</strong></div></div></a>'
                self.assertEqual(
                    parse_feed_list(content, DEFAULT_URL_PREFIX),
                    [
                        (
                            "https://sbxh9.com/webtoon/59771249/1591484",
                            "사신표월 시즌3 41화(시즌3 마지막화)",
                            136,
                        )
                    ],
                )

            def test_parse_feed_list_manhwa_path(self):
                # 만화(/manhwa/) 목록도 웹툰(/webtoon/)과 같은 마크업을 쓴다.
                content = '<a href="/manhwa/8470/68067" class="ep-row-v2-link" data-ntk-soft-link=""><div class="ep-row-v2-body"><div class="ep-row-v2-title"><strong>15권</strong></div></div></a>'
                self.assertEqual(
                    parse_feed_list(content, DEFAULT_URL_PREFIX),
                    [("https://sbxh9.com/manhwa/8470/68067", "15권", None)],
                )

            def test_parse_feed_list_missing_no_does_not_borrow_next_item(self):
                # 번호 span이 없는 항목이 다음 항목의 번호를 가져가면 안 된다.
                content = '<a href="/webtoon/1/2" class="ep-row-v2-link"><div class="ep-row-v2-body"><div class="ep-row-v2-title"><strong>2화</strong></div></div></a>' + self._item("/webtoon/1/1", "1화", 1)
                self.assertEqual(
                    parse_feed_list(content, "https://sbxh9.com"),
                    [
                        ("https://sbxh9.com/webtoon/1/2", "2화", None),
                        ("https://sbxh9.com/webtoon/1/1", "1화", 1),
                    ],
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
