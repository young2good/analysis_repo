"""'게시글 새로고침' 버튼이 쓰는 부분: 크롤링·파싱 스크립트 실행과 크롤링 페이지 수."""
import os
import subprocess
import sys
from datetime import date

from .data import BASE_DIR


def crawl_pages(today: date, crawl_from: date) -> int:
    """게시판 "하나당" 최대 페이지 수. 현재는 테스트 중이라 crawl_posts.py의 MAX_PAGES와 같게 1페이지만 수집한다.
    운영 전환 시 아래 테스트값을 지우고 운영값을 풀 것 (crawl_posts.py의 MAX_PAGES 주석도 함께 되돌린다).

    [운영값] 실제 종료는 작성일 조기 종료가 맡고 이 값은 안전장치다.
      글이 가장 많은 게시판이 하루 약 1.6페이지(2026-12 측정)라서 하루 2페이지 + 여유분으로 잡는다.
      return max(40, (today - crawl_from).days * 2 + 10)

    [테스트값] 수집 시작일과 관계없이 게시판당 최신 20글만 수집한다.
    """
    return 1


def run_script(name: str, *args: str) -> str:
    """crawl_posts.py / parse_posts.py를 별도 프로세스로 실행하고 stdout을 반환한다."""
    result = subprocess.run(
        [sys.executable, str(BASE_DIR / name), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=BASE_DIR,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr or result.stdout)
    return result.stdout
