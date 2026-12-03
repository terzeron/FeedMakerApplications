#!/usr/bin/env python
"""광고를 제외하고 회차의 실제 이미지 주소만 추출한다."""

import argparse
import sys
from html import escape
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from bin.crawler import Crawler
from capture_item_manga import read_json

# 사이트가 아직 이미지를 만들지 않은 회차 표시. 이미지 태그가 없어 download_image.py를 그대로 지나고,
# 마지막 단계 post_process_toonkor.py --verify-images가 대체 이미지로 바꾼다.
NOT_READY_MARKER = "<!-- episode images are not ready -->"


def extract_images(site: str, content: str, page_url: str) -> str:
    if site == "marumaru":
        data = read_json(content)
        if not data.get("ok"):
            raise ValueError("episode API returned an error")
        item = data.get("item") or {}
        sources = (
            [
                block["url"]
                for block in item.get("body") or []
                if block.get("kind") == "image"
            ]
            if item.get("ready")
            else []
        )
        if not sources:
            # 준비 안 된 회차(ready=false, 본문이 '이미지 처리 중'뿐)도 추출을 끝낸다.
            # 회차는 newlist에 남고 이미지 누락 회차로 기록되어 후속 작업이 누락으로 인지한다.
            return '<meta charset="utf-8">\n' + NOT_READY_MARKER
    else:
        selectors = {
            "comictt": ".fmans_image-view > img[data-original]",
            "namee": ".list_p_img img",
            "yatoon": ".viewer-images img",
        }
        soup = BeautifulSoup(content, "html.parser")
        sources = [
            image.get("data-original") or image.get("data-src") or image.get("src")
            for image in soup.select(selectors[site])
        ]
    if not sources:
        raise ValueError("episode has no images")
    lines = ['<meta charset="utf-8">']
    for source in sources:
        if not source:
            raise ValueError("episode image has no URL")
        url = urljoin(page_url, source)
        if urlsplit(url).scheme not in ("http", "https") or not urlsplit(url).hostname:
            raise ValueError("episode image must use HTTP or HTTPS")
        lines.append(f'<img src="{escape(url, quote=True)}"/>')
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("-f", type=Path, required=True)
    parser.add_argument("url")
    args = parser.parse_args()
    try:
        site = args.f.parent.name
        content = sys.stdin.read()
        if site == "marumaru":
            episode_id = urlsplit(args.url).path.rstrip("/").rsplit("/", 1)[-1]
            if not episode_id.isdecimal():
                raise ValueError("invalid episode ID")
            api_url = (
                "https://api.storagewebtoon.store/api/v1/reader/A2/episodes/"
                + episode_id
            )
            crawler = Crawler(
                dir_path=args.f,
                timeout=60,
                num_retries=1,
                headers={"Accept": "application/json"},
            )
            content, error, _ = crawler.run(api_url)
            if not content:
                raise ValueError(error or "episode API is empty")
        print(extract_images(site, content, args.url))
        return 0
    except (KeyError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
