# 전직지존 소설 피드

`conf.json`을 읽는 기존 FeedMaker `run.py`로 수집하고 추출한다.
프로젝트의 `.venv`와 `.env`를 활성화한 환경에서 실행한다.

```sh
cd /home/terzeron/workspace/fma/sbxh
run.py former_summit
```

- 목차: `../capture_item_sbxh_novel.py`가 `이전 회차 더 보기`를 눌러 전체 회차를 수집한다.
- 본문: `../extract_sbxh_novel.py`가 브라우저에서 공개 본문을 읽어 UTF-8 HTML을 반환한다.
- 결과: `newlist/`의 회차 목록, `html/`의 URL 해시별 HTML, `former_summit.xml`.
- `is_completed: true`는 완결작 설정이며, `window_size: 275`로 전체 회차를 포함한다.
- 기존 HTML은 FeedMaker의 일반 캐시 규칙에 따라 재사용한다.
- CAPTCHA, 로그인, 유료 회차는 우회하지 않는다. 본문이 없거나 삽화가 있으면 실패한다.

다른 소설은 이 디렉터리의 `conf.json`을 새 피드 디렉터리에 복사한다.
`collection.list_url_list`, `collection.window_size`, `rss.title`, `rss.link`를 바꾼다.
목차 수집 제한은 `item_capture_script`의 `-n` 값으로 지정한다.
공통 스크립트와 기존 `run.py`는 그대로 사용한다.

이번 로컬 검증에서는 `WEB_SERVICE_FEED_DIR_PREFIX`와
`WEB_SERVICE_IMAGE_DIR_PREFIX`를 이 피드의 `local_output/` 아래로 지정했다.
공개 서비스 경로에는 업로드하지 않았다.
