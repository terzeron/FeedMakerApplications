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


def extract_images(site: str, content: str, page_url: str) -> str:
    if site == "marumaru":
        data = read_json(content)
        if not data.get("ok") or not data.get("item", {}).get("ready"):
            raise ValueError("episode images are not ready")
        sources = [block["url"] for block in data["item"]["body"] if block.get("kind") == "image"]
    else:
        selectors = {"comictt": ".fmans_image-view > img[data-original]", "namee": ".list_p_img img", "yatoon": ".viewer-images img"}
        soup = BeautifulSoup(content, "html.parser")
        sources = [image.get("data-original") or image.get("data-src") or image.get("src") for image in soup.select(selectors[site])]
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
            api_url = "https://api.storagewebtoon.store/api/v1/reader/A2/episodes/" + episode_id
            crawler = Crawler(dir_path=args.f, timeout=60, num_retries=1, headers={"Accept": "application/json"})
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
