"""'게시글 새로고침' 버튼이 쓰는 부분: 크롤링·파싱 스크립트 실행과 크롤링 페이지 수."""
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

from .data import BASE_DIR

# 화면에 '게시글 새로고침'을 보일지 정하는 설정 이름. 환경변수나 Streamlit secrets에 둔다.
REFRESH_SETTING = "KICKOFF_REFRESH"
_OFF = {"0", "false", "off", "no", "n"}
_ON = {"1", "true", "on", "yes", "y"}
# Streamlit Community Cloud는 저장소를 이 폴더 아래에 내려받아 실행한다.
_CLOUD_ROOT = "/mount/src"


def read_setting(name: str) -> str | None:
    """환경변수를 먼저 보고, 없으면 Streamlit secrets를 본다. 둘 다 없으면(secrets 파일이 없을 때도) None."""
    value = os.environ.get(name)
    if value is None:
        try:
            import streamlit as st
            value = st.secrets.get(name)
        except Exception:  # secrets가 없는 로컬 실행에서는 예외가 나므로 없는 것으로 본다
            value = None
    return None if value is None else str(value)


def refresh_enabled(setting: str | None, base_dir: Path = BASE_DIR) -> bool:
    """뷰어에 '게시글 새로고침'을 보일지.

    새로고침은 서버 디스크의 posts_raw.json·posts_temp.json을 통째로 덮어쓰고 방문자 모두에게 적용된다.
    그래서 배포(Streamlit Community Cloud)에서는 숨기고, 데이터는 로컬에서 만들어 올린 파일을 쓴다.

    setting이 0/false/off/no면 숨기고 1/true/on/yes면 보인다(대소문자·공백 무시). 그 밖이거나 없으면
    자동으로 정한다: Community Cloud(/mount/src 아래에서 실행)이면 숨기고, 로컬이면 보인다.
    """
    value = (setting or "").strip().casefold()
    if value in _OFF:
        return False
    if value in _ON:
        return True
    return not base_dir.as_posix().startswith(_CLOUD_ROOT)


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
