#!/usr/bin/env python

"""고래툰 작품 페이지에서 회차 목록을 'link<TAB>NNN. title'로 캡처한다.

블랙툰과 달리 회차 목록이 HTML에 직접 들어 있다.
'<a class="episode-row" href=... data-episode-no="N">' 안의 <strong>이 제목이다.
초기 회차 제목의 '0001 - ' 접두어는 뺀다.
"""

import os
import re
import sys
import getopt
from typing import List, Tuple

from bin.feed_maker_util import IO


ROW_RE = re.compile(
    r'<a\s+class="episode-row[^"]*"\s+href="(?P<link>[^"]+)"[^>]*'
    r'data-episode-no="(?P<num>\d+)"[^>]*>.*?<strong>(?P<title>.*?)</strong>',
    re.S,
)


def parse_args(argv: List[str]) -> int:
    """명령행 인자에서 최근 피드 개수(-n)를 읽는다. -f는 받기만 한다."""
    num_of_recent_feeds = 1000
    optlist, _ = getopt.getopt(argv, "n:f:")
    for o, a in optlist:
        if o == "-n":
            num_of_recent_feeds = int(a)
    return num_of_recent_feeds


def parse_rows(html: str) -> List[Tuple[str, int, str]]:
    """페이지 HTML에서 (link, 회차 번호, 제목)을 페이지 순서(최신순)대로 뽑는다."""
    result: List[Tuple[str, int, str]] = []
    for m in ROW_RE.finditer(html):
        title = re.sub(r"<[^>]+>", "", m.group("title"))
        title = re.sub(r"^\d+\s*-\s*", "", title.strip())
        title = re.sub(r"\s+", " ", title).strip()
        result.append((m.group("link"), int(m.group("num")), title))
    return result


def render_lines(
    rows: List[Tuple[str, int, str]], num_of_recent_feeds: int
) -> List[str]:
    """'link\\tNNN. title' 라인 목록을 만든다."""
    return [
        "%s\t%03d. %s" % (link, num, title)
        for link, num, title in rows[:num_of_recent_feeds]
    ]


def main() -> int:
    num_of_recent_feeds = parse_args(sys.argv[1:])
    rows = parse_rows(IO.read_stdin())
    if not rows:
        print("Error: can't find episode-row in page", file=sys.stderr)
        return -1
    for line in render_lines(rows, num_of_recent_feeds):
        print(line)
    return 0


if __name__ == "__main__":
    if os.environ.get("TEST", ""):
        import unittest

        class TestCaptureItemGrtoon(unittest.TestCase):
            # 실제 https://006.grtoon.com/webtoon/11925.html 의 회차 행 2개를 줄였다.
            PAGE = """
<a class="episode-row is-updated" href="https://006.grtoon.com/webtoons/11925/1626885.html" data-episode-id="1" data-episode-no="90">
  <span class="episode-title-line">
    <strong>마인화산 90화</strong>
  </span>
</a>
<a class="episode-row hide" href="https://006.grtoon.com/webtoons/11925/1080944.html" data-episode-id="2" data-episode-no="1">
  <span class="episode-title-line">
    <strong>0001 - 마인화산 1화</strong>
  </span>
</a>
"""

            def test_parse_args(self):
                self.assertEqual(parse_args(["-n", "10", "-f", "/x"]), 10)

            def test_end_to_end(self):
                self.assertEqual(
                    render_lines(parse_rows(self.PAGE), 10),
                    [
                        "https://006.grtoon.com/webtoons/11925/1626885.html\t090. 마인화산 90화",
                        "https://006.grtoon.com/webtoons/11925/1080944.html\t001. 마인화산 1화",
                    ],
                )

            def test_no_rows(self):
                self.assertEqual(parse_rows("<html></html>"), [])

        sys.exit(unittest.main())
    else:
        sys.exit(main())
