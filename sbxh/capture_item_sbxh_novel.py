#!/usr/bin/env python
"""Capture an sbxh novel's complete episode list for run.py."""
import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright


def parse_episodes(content, list_url):
    soup = BeautifulSoup(content, 'html.parser')
    episodes = []
    for a in soup.select('a.novel-ep-link'):
        number = re.fullmatch(r'(\d+)화', a.select_one('.ne-num').get_text(strip=True))
        if not number:
            raise ValueError('Unrecognized episode number')
        episodes.append((int(number[1]), urljoin(list_url, a['href']),
                         a.select_one('.ne-title').get_text(' ', strip=True)))
    return sorted(episodes, reverse=True)


def capture(content, list_url, timeout):
    episodes = parse_episodes(content, list_url)
    if not episodes:
        raise ValueError('No novel episodes found')
    expected = max(e[0] for e in episodes)
    if len(episodes) < expected:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.goto(list_url, wait_until='domcontentloaded', timeout=timeout)
                # SSR buttons can be visible before React attaches their handlers.
                page.wait_for_timeout(1500)
                while page.locator('a.novel-ep-link').count() < expected:
                    count = page.locator('a.novel-ep-link').count()
                    page.get_by_role('button', name='이전 회차 더 보기').click(timeout=timeout)
                    page.wait_for_function(
                        '(n) => document.querySelectorAll("a.novel-ep-link").length > n',
                        arg=count, timeout=timeout)
                episodes = parse_episodes(page.content(), list_url)
            finally:
                browser.close()
    if sorted(e[0] for e in episodes) != list(range(1, expected + 1)):
        raise ValueError('Missing or duplicate episode numbers')
    if len({e[1] for e in episodes}) != expected:
        raise ValueError('Duplicate episode URLs')
    return episodes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-f', type=Path, required=True)
    parser.add_argument('-n', type=int, default=1000)
    args = parser.parse_args()
    config = json.loads((args.f / 'conf.json').read_text())['configuration']['collection']
    urls = config['list_url_list']
    if len(urls) != 1:
        raise ValueError('Configure exactly one novel list URL per feed')
    for number, url, title in capture(sys.stdin.read(), urls[0], config.get('timeout', 60) * 1000)[:args.n]:
        print(f'{url}\t{number:03d}. {title}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
