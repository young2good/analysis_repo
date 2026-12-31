"""'게시글 새로고침' 버튼이 쓰는 부분: 크롤링·파싱 스크립트 실행과 크롤링 페이지 수."""
import math
import os
import subprocess
import sys
import threading
import time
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


# ── 새로고침 쿨다운: 서버 전체에서 10분에 한 번 ─────────────────
# 글 데이터는 서버의 파일 하나를 모든 방문자가 같이 읽는다. 새로고침이 그 파일을 통째로 바꾸므로 한 사람이 누르면
# 모두에게 적용되고, 그래서 제한도 사람별이 아니라 서버 전체에 한 번만 건다. 크롤링이 끝난 때부터 센다.
COOLDOWN_SETTING = "KICKOFF_REFRESH_COOLDOWN"  # 초. 개발 중 확인용으로 줄일 수 있다.
COOLDOWN_SECONDS = 10 * 60
MAX_RUN_SECONDS = 20 * 60  # 이보다 오래 "진행 중"이면 중간에 끊긴 것으로 보고 풀어 준다.

READY, RUNNING, COOLING = "ready", "running", "cooling"


def cooldown_seconds(setting: str | None) -> int:
    """KICKOFF_REFRESH_COOLDOWN 값(초)을 정수로. 없거나 숫자가 아니거나 음수면 기본 10분. 0이면 제한 없음."""
    try:
        value = int(str(setting).strip())
    except ValueError:
        return COOLDOWN_SECONDS
    return value if value >= 0 else COOLDOWN_SECONDS


class RefreshGate:
    """새로고침을 한 번에 한 명만, 끝난 뒤 cooldown초 동안은 아무도 못 하게 막는 문지기.

    Streamlit은 모든 접속을 한 프로세스의 여러 스레드로 처리하므로, 이 객체를 모듈에 하나 두고(GATE) 같이 쓴다.
    서버를 다시 시작하면 상태가 사라진다(쿨다운도 처음부터).
    """

    def __init__(self, cooldown: int = COOLDOWN_SECONDS, max_run: int = MAX_RUN_SECONDS, clock=time.monotonic):
        self.cooldown = cooldown
        self._max_run = max_run
        self._clock = clock
        self._lock = threading.Lock()
        self._busy_since: float | None = None  # 크롤링을 시작한 시각 (진행 중일 때만)
        self._free_at = 0.0  # 이 시각이 지나야 다시 누를 수 있다

    def _status(self, now: float) -> tuple[str, int]:
        if self._busy_since is not None and now - self._busy_since < self._max_run:
            return RUNNING, math.ceil(now - self._busy_since)
        wait = self._free_at - now
        return (COOLING, math.ceil(wait)) if wait > 0 and self._busy_since is None else (READY, 0)

    def status(self) -> tuple[str, int]:
        """(상태, 초). READY면 0, RUNNING이면 지금까지 걸린 초, COOLING이면 다시 누를 수 있기까지 남은 초."""
        with self._lock:
            return self._status(self._clock())

    def try_start(self) -> bool:
        """누를 수 있으면 '진행 중'으로 바꾸고 True. 이미 누가 하는 중이거나 쿨다운 중이면 False.
        확인과 표시를 한 번에 해서 동시에 눌러도 한 명만 통과한다."""
        with self._lock:
            now = self._clock()
            if self._status(now)[0] != READY:
                return False
            self._busy_since = now
            return True

    def finish(self) -> None:
        """크롤링이 끝났다(성공이든 실패든). 이 순간부터 cooldown초를 센다."""
        with self._lock:
            self._busy_since = None
            self._free_at = self._clock() + self.cooldown

    def reset(self) -> None:
        with self._lock:
            self._busy_since = None
            self._free_at = 0.0


GATE = RefreshGate()


def countdown_text(state: str, seconds: int) -> str:
    """버튼 아래에 늘 보이는 안내 글자(마우스를 올려야 뜨는 도움말이 아니다)."""
    if state == RUNNING:
        return "⏳ 지금 새로고침 중이에요. 끝나면 다시 누를 수 있기까지 카운트다운이 시작돼요."
    minutes, secs = divmod(max(seconds, 0), 60)
    return f"⏳ 방금 새로고침했어요. 다시 누를 수 있기까지 {minutes:02d}:{secs:02d}"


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
