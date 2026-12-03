#!/usr/bin/env python
"""공개 회차 페이지의 이미지 목록을 읽는다. 사이트 JavaScript는 실행하지 않는다."""

import base64
import getopt
import re
import subprocess
import sys
from html import escape
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from PIL import Image

# post_process_manga.py의 NOT_READY_MARKER와 같은 값이어야 한다.
NOT_READY_MARKER = "<!-- episode images are not ready -->"


def extract_image_html(page_html: str, page_url: str) -> str:
    soup = BeautifulSoup(page_html, "html.parser")
    content = soup.find(id="toon_img")
    images = content.find_all("img") if content else []
    if not images:
        match = re.search(
            r"\b(?:var|let|const)\s+toon_img\s*=\s*(['\"])(.*?)\1\s*;",
            page_html,
            re.DOTALL,
        )
        if not match:
            raise ValueError("episode image list not found")
        decoded = base64.b64decode(re.sub(r"\s+", "", match.group(2)), validate=True)
        images = BeautifulSoup(decoded.decode("utf-8"), "html.parser").find_all("img")

    lines = ['<meta charset="utf-8">']
    for image in images:
        src = image.get("data-src") or image.get("src")
        if not src:
            raise ValueError("episode image has no URL")
        url = urljoin(page_url, str(src))
        if urlsplit(url).scheme not in ("https", "http") or not urlsplit(url).hostname:
            raise ValueError("episode image URL must use HTTP or HTTPS")
        lines.append(f'<img src="{escape(url, quote=True)}"/>')
    if len(lines) == 1:
        raise ValueError("episode image list is empty")
    return "\n".join(lines)


def validate_downloaded_images(
    content: str, image_dir: Path, image_url: str, not_found_url: str
) -> str:
    """이미지 누락을 병합 전에 감지해 불완전한 회차의 RSS 생성을 막는다.

    원본에 없는 이미지(download_image.py의 대체 이미지)는 허용 개수를
    프레임워크의 threshold_to_remove_html_with_incomplete_image로 판단하므로 통과시킨다.
    """
    images = [
        image
        for image in BeautifulSoup(content, "html.parser").select("img")
        if image.get("src") != not_found_url
    ]
    if not images:
        # post_process_manga.py가 표시한 준비 안 된 회차는 대체 이미지 1장으로 끝낸다.
        # 프레임워크와 후속 작업이 이 html을 이미지 누락 회차로 인지한다.
        if NOT_READY_MARKER in content:
            return f"{content}\n<img src='{not_found_url}' alt='episode images are not ready'/>"
        raise ValueError("downloaded episode has no images")
    for image in images:
        src = str(image.get("src", ""))
        if not src.startswith(image_url.rstrip("/") + "/"):
            raise ValueError("image was not downloaded to this feed's cache")
        filename = src.removeprefix(image_url.rstrip("/") + "/")
        path = (image_dir / filename).resolve()
        if not path.is_relative_to(image_dir.resolve()) or not path.is_file():
            raise ValueError("downloaded episode image is missing")
        with Image.open(path) as downloaded:
            downloaded.verify()
    return content


def download_images(content: str, feed_dir: Path, page_url: str) -> str:
    """공통 다운로드 CLI의 종료 코드를 확인하고 진단 로그를 별도 파일에 보존한다."""
    from bin.feed_maker_util import Env

    script = Path(Env.get("FM_HOME_DIR")) / "utils/download_image.py"
    result = subprocess.run(
        [sys.executable, str(script), "-q", "80", "-f", str(feed_dir), page_url],
        input=content,
        text=True,
        encoding="utf-8",
        capture_output=True,
    )
    if result.stderr:
        with (feed_dir / "download_diagnostics.log").open("a", encoding="utf-8") as log:
            log.write(f"\n{page_url}\n{result.stderr}\n")
    if result.returncode != 0 or not result.stdout:
        raise ValueError(
            f"image download script failed; see {feed_dir / 'download_diagnostics.log'}"
        )
    return result.stdout


def main() -> int:
    try:
        opts, args = getopt.getopt(
            sys.argv[1:], "f:", ["verify-images", "download-images"]
        )
        if len(args) != 1:
            raise ValueError("expected episode URL after -f feed_dir")
        content = sys.stdin.read()
        feed_dir = Path(dict(opts).get("-f", Path.cwd()))
        if any(option == "--download-images" for option, _ in opts):
            result = download_images(content, feed_dir, args[0])
        elif any(option == "--verify-images" for option, _ in opts):
            from bin.feed_maker_util import Env, FileManager

            result = validate_downloaded_images(
                content,
                Path(Env.get("WEB_SERVICE_IMAGE_DIR_PREFIX")) / feed_dir.name,
                Env.get("WEB_SERVICE_IMAGE_URL_PREFIX") + "/" + feed_dir.name,
                FileManager.IMAGE_NOT_FOUND_IMAGE_URL,
            )
        else:
            result = extract_image_html(content, args[0])
    except (getopt.GetoptError, ValueError, UnicodeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
