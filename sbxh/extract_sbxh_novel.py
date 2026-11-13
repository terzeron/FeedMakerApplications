#!/usr/bin/env python
"""Render publicly readable sbxh novel text as standalone HTML for run.py."""

import argparse
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


# Front/back matter episodes (author bio, TOC, colophon) are as short as ~130 chars.
MIN_TEXT_LEN = 50


def render_document(title, text, source):
    if len(text.strip()) < MIN_TEXT_LEN:
        raise ValueError("Novel body is empty or incomplete")
    paragraphs = "".join(f"<p>{html.escape(p)}</p>\n" for p in text.split("\n\n"))
    return (
        '<!doctype html>\n<html lang="ko"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(title)}</title><style>"
        "body{max-width:48em;margin:3em auto;padding:0 1em;font-family:serif;line-height:1.9}"
        "p{white-space:pre-wrap;margin:0 0 1.3em}</style></head><body>"
        f"<h1>{html.escape(title)}</h1><main>{paragraphs}</main>"
        f'<footer><a href="{html.escape(source, quote=True)}">원문</a></footer></body></html>\n'
    )


def extract(url, timeout):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            response = page.goto(url, wait_until="domcontentloaded", timeout=timeout)
            if not response or not response.ok:
                raise ValueError("Failed to load novel page")
            page.wait_for_function(
                "n => typeof window.__novelTTSText === 'string'"
                " && window.__novelTTSText.trim().length >= n",
                arg=MIN_TEXT_LEN,
                timeout=timeout,
            )
            data = page.evaluate("""() => ({
                title:document.title,text:window.__novelTTSText,
                images:document.querySelector('[style*="novel-font-size"]')
                    ?.__novelShadow?.querySelectorAll('img[src]:not([src=""])').length || 0
            })""")
            if data["images"]:
                raise ValueError(
                    "Illustrated novel: inline images need explicit download support"
                )
            return render_document(data["title"], data["text"], url)
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-f", type=Path, required=True)
    parser.add_argument("url")
    args = parser.parse_args()
    config = json.loads((args.f / "conf.json").read_text())["configuration"]
    base = urlsplit(config["collection"]["list_url_list"][0])
    target = urlsplit(args.url)
    if (
        target.scheme != "https"
        or target.netloc != base.netloc
        or not re.fullmatch(re.escape(base.path.rstrip("/")) + r"/\d+", target.path)
    ):
        raise ValueError("Episode URL does not belong to the configured novel")
    sys.stdin.read()  # Consume the crawler output; body text requires browser rendering.
    print(extract(args.url, config["extraction"].get("timeout", 60) * 1000), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
