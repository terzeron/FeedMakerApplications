#!/usr/bin/env python
"""네 만화 사이트의 회차 목록을 FeedMaker 형식으로 출력한다."""

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from bin.crawler import Crawler


def read_json(content: str) -> dict:
    pre = BeautifulSoup(content, "html.parser").find("pre")
    return json.loads(pre.get_text() if pre else content)


def parse_episodes(
    site: str, content: str, base_url: str
) -> list[tuple[int, str, str]]:
    if site == "marumaru":
        data = read_json(content)
        work = data["item"]
        return [
            (
                int(ep["number"]),
                urljoin(
                    base_url, f"/webtoon/{work.get('slug') or work['id']}/{ep['id']}"
                ),
                ep["title"],
            )
            for ep in data["episodes"]
        ]
    soup = BeautifulSoup(content, "html.parser")
    # 도메인이 바뀌어도 url_prefix_for_guid는 옛 호스트에 머문다. toonkor·wfwf처럼 페이지의 og:url 호스트를 우선한다.
    og_url = soup.select_one('meta[property="og:url"][content]')
    if og_url and urlsplit(str(og_url["content"])).scheme in ("http", "https"):
        base_url = str(og_url["content"])
    selectors = {
        "comictt": 'a[href^="/mview2.php?id="]',
        "namee": 'a[href^="detail.php?wi="]',
        "yatoon": 'a[href^="/viewer/"]',
    }
    title_selectors = {
        "comictt": ".episode-number",
        "namee": "",
        "yatoon": ".episode-item-title",
    }
    result = []
    for anchor in soup.select(selectors[site]):
        title_tag = (
            anchor.select_one(title_selectors[site])
            if title_selectors[site]
            else anchor
        )
        if not title_tag:
            continue
        title = " ".join(title_tag.get_text(" ", strip=True).split())
        match = re.search(r"(?<!\d)(\d+)\s*화", title)
        url = urljoin(base_url, str(anchor["href"]))
        if match and urlsplit(url).scheme in ("http", "https"):
            result.append((int(match.group(1)), url, title))
    return result


def collect_episodes(
    site: str, content: str, base_url: str, feed_dir: Path, episode: int | None
) -> list[tuple[int, str, str]]:
    result = parse_episodes(site, content, base_url)
    if site != "yatoon":
        return result
    soup = BeautifulSoup(content, "html.parser")
    sentinel = soup.select_one("#episodeScrollSentinel[data-cursor-id]")
    if not sentinel:
        return result
    cursor = str(sentinel["data-cursor-id"])
    work_id = str(sentinel["data-webtoon-id"])
    if not work_id.isdecimal() or not cursor.isdecimal():
        raise ValueError("invalid episode cursor")
    seen: set[str] = set()
    crawler = Crawler(
        dir_path=feed_dir,
        timeout=60,
        num_retries=1,
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    while sentinel.get("data-has-more") == "1" and (
        episode is None or not any(number == episode for number, _, _ in result)
    ):
        if cursor in seen or len(seen) >= 200:
            raise ValueError("episode pagination did not finish")
        seen.add(cursor)
        url = urljoin(
            base_url, f"/ajax/episode-more.php?id={work_id}&cursor_id={cursor}"
        )
        response, error, _ = crawler.run(url)
        if not response:
            raise ValueError(error or "episode page is empty")
        data = read_json(response)
        result.extend(parse_episodes(site, data["html"], base_url))
        if not data["hasMore"]:
            break
        cursor = str(data["nextCursor"])
        if not cursor.isdecimal():
            raise ValueError("invalid next episode cursor")
    return result


def render_episodes(
    episodes: list[tuple[int, str, str]], episode: int | None, limit: int
) -> str:
    selected = sorted(set(episodes), reverse=True)
    if episode is not None:
        selected = [item for item in selected if item[0] == episode]
    if not selected:
        raise ValueError("requested episode not found")
    return "\n".join(
        f"{url}\t{number:03d}. {title}" for number, url, title in selected[:limit]
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("-f", type=Path, required=True)
    parser.add_argument("-n", type=int, default=1000)
    parser.add_argument("--episode", type=int)
    args = parser.parse_args()
    try:
        if args.n < 1 or (args.episode is not None and args.episode < 1):
            raise ValueError("episode and item count must be positive")
        config = json.loads((args.f / "conf.json").read_text())["configuration"]
        base_url = config["rss"]["url_prefix_for_guid"] + "/"
        episodes = collect_episodes(
            args.f.parent.name, sys.stdin.read(), base_url, args.f, args.episode
        )
        print(render_episodes(episodes, args.episode, args.n))
        return 0
    except (KeyError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
