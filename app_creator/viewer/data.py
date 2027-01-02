"""뷰어가 읽는 데이터: 파일 위치, 읽기, 화면용 DataFrame 만들기.

읽는 순서는 ① 로컬 posts_temp.json ② GitHub `data` 브랜치(워크플로가 올린 최신 결과) ③ 저장소의 포맷 샘플이다.
streamlit 없이 돌아서 테스트하기 쉽다. 원격 파일의 캐시도 여기서 직접 한다.
"""
import json
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent.parent  # app_creator/
POSTS_JSON = BASE_DIR / "posts_temp.json"
# posts_temp.json은 크롤링·파싱 산출물이라 git에서 추적하지 않는다(.gitignore).
# 아직 만들어지지 않았을 때(처음 clone한 경우 등)에는 저장소의 포맷 샘플을 대신 읽는다.
SAMPLE_JSON = BASE_DIR / "posts_sample.json"

# ── 원격(GitHub data 브랜치) ────────────────────────────────
# .github/workflows/crawl.yml이 크롤링·파싱 결과(posts_temp.json)와 만든 시각(meta.json)을 data 브랜치에 올린다.
# 배포(Streamlit Community Cloud)에는 로컬 posts_temp.json이 없으니 이 파일을 읽는다. 공개 저장소라 로그인 없이 받는다.
DEFAULT_REMOTE_BASE = "https://raw.githubusercontent.com/young2good/analysis_repo/data/"
DATA_URL_SETTING = "KICKOFF_DATA_URL"  # 받아올 폴더 주소(끝의 / 는 있든 없든 된다). 0/off/false/no면 원격을 읽지 않는다.
_OFF = {"0", "false", "off", "no", "n"}
REMOTE_POSTS_NAME = "posts_temp.json"
REMOTE_META_NAME = "meta.json"
REMOTE_TTL = 5 * 60    # raw.githubusercontent.com이 파일을 약 5분 캐시하니 더 자주 물어도 같은 파일이다.
REMOTE_RETRY = 60      # 받기에 실패하면 이 시간 동안은 다시 묻지 않는다(화면을 조작할 때마다 기다리지 않게).
KST = timezone(timedelta(hours=9))  # 한국은 서머타임이 없어 고정 +9시간이면 된다(서버가 UTC여도 한국 시각으로 보여 준다)

LOCAL, REMOTE, SAMPLE = "local", "remote", "sample"


def remote_base(setting: str | None) -> str | None:
    """KICKOFF_DATA_URL 값에서 원격 폴더 주소를 정한다. 없으면 기본 data 브랜치, 꺼짐 값이면 None(원격을 읽지 않음)."""
    value = (setting or "").strip()
    if not value:
        return DEFAULT_REMOTE_BASE
    if value.casefold() in _OFF:
        return None
    return value.rstrip("/") + "/"


def _parse_posts(raw: bytes) -> list:
    """내려받은 글 목록. 글 목록(JSON 배열)이 아니면 — 404 안내 페이지 같은 — 받지 않은 것으로 본다."""
    posts = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(posts, list) or not all(isinstance(p, dict) for p in posts):
        raise ValueError("글 목록(JSON 배열)이 아닙니다")
    return posts


def _parse_generated_at(raw: bytes) -> datetime | None:
    """meta.json의 generated_at(UTC, 예 2027-01-02T03:04:05Z)을 한국 시각으로. 없거나 읽을 수 없으면 None."""
    try:
        meta = json.loads(raw.decode("utf-8-sig"))
        stamp = datetime.fromisoformat(str(meta["generated_at"]))
    except (ValueError, KeyError, TypeError):
        return None
    if stamp.tzinfo is None:  # 시간대 표시가 없으면 워크플로가 쓰는 UTC로 본다
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(KST)


class RemoteData:
    """data 브랜치의 글 목록을 받아 잠깐 기억해 두는 객체. 서버 전체(모든 접속)가 하나를 같이 쓴다.

    화면을 조작할 때마다 스크립트가 다시 도니, 그때마다 내려받지 않고 REMOTE_TTL 동안은 기억한 것을 준다.
    받기에 실패하면 이미 받아 둔 옛 데이터를 계속 주고(없으면 None), REMOTE_RETRY 동안은 다시 묻지 않는다.
    """

    def __init__(self, ttl: int = REMOTE_TTL, retry: int = REMOTE_RETRY, get=requests.get, clock=time.monotonic):
        self._ttl = ttl
        self._retry = retry
        self._get = get
        self._clock = clock
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._base: str | None = None
            self._value: tuple[list, datetime | None] | None = None
            self._fresh_until = 0.0   # 이 시각 전까지는 기억한 값을 그대로 쓴다
            self._retry_at = 0.0      # 받기에 실패했으면 이 시각 전까지는 다시 묻지 않는다

    def fetch(self, base: str) -> tuple[list, datetime | None] | None:
        """(글 목록, 만든 시각). 만든 시각은 meta.json을 못 읽으면 None. 글 목록을 못 받았고 기억한 것도 없으면 None."""
        with self._lock:
            now = self._clock()
            if base != self._base:  # 주소를 바꿨으면 이전 주소의 값은 버린다
                self._base, self._value, self._fresh_until, self._retry_at = base, None, 0.0, 0.0
            if self._value is not None and now < self._fresh_until:
                return self._value
            if now < self._retry_at:
                return self._value
            try:
                self._value = self._download(base)
            except Exception:  # 연결 실패·시간 초과·HTTP 오류·내용 이상 모두 같게 다룬다(기억한 옛 값이 있으면 그걸 준다)
                self._retry_at = now + self._retry
            else:
                self._fresh_until = now + self._ttl
            return self._value

    def _download(self, base: str) -> tuple[list, datetime | None]:
        response = self._get(base + REMOTE_POSTS_NAME, timeout=(5, 20))
        response.raise_for_status()
        posts = _parse_posts(response.content)
        try:  # 만든 시각을 못 읽어도 글은 보여 준다
            meta = self._get(base + REMOTE_META_NAME, timeout=(5, 5))
            meta.raise_for_status()
            updated = _parse_generated_at(meta.content)
        except Exception:
            updated = None
        return posts, updated


REMOTE_DATA = RemoteData()


@dataclass(frozen=True)
class Dataset:
    """화면이 읽은 데이터와 그 출처."""
    posts: list
    source: str                       # LOCAL / REMOTE / SAMPLE
    label: str                        # 안내 글에 쓰는 이름
    updated: datetime | None = None   # 데이터를 만든 시각(모르면 None). LOCAL은 파일 수정 시각이다.
    remote_failed: bool = False       # 원격을 읽으려 했지만 못 받아서 샘플로 대신한 경우


def load_dataset(remote: str | None) -> Dataset:
    """읽을 데이터를 정해 읽는다. 로컬 posts_temp.json → 원격(remote가 None이면 건너뜀) → 샘플."""
    if POSTS_JSON.exists():
        return Dataset(load_posts(POSTS_JSON), LOCAL, POSTS_JSON.name,
                       datetime.fromtimestamp(POSTS_JSON.stat().st_mtime))
    if remote:
        got = REMOTE_DATA.fetch(remote)
        if got is not None:
            return Dataset(got[0], REMOTE, f"{REMOTE_POSTS_NAME}(data 브랜치)", got[1])
    return Dataset(load_posts(SAMPLE_JSON), SAMPLE, SAMPLE_JSON.name, remote_failed=bool(remote))


def load_posts(path: Path) -> list:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def parse_match_date(md) -> date | None:
    """파싱된 'YYYY-MM-DD' 문자열을 date로 변환. 비었거나 형식이 다르면 None."""
    try:
        return date.fromisoformat(str(md))
    except ValueError:
        return None


def created_range(posts: list) -> tuple[date, date] | None:
    """글 작성일(created)의 가장 이른 날과 가장 늦은 날. 읽을 수 있는 작성일이 하나도 없으면 None.
    화면에 "언제부터 언제까지 작성된 글을 보고 있는지" 알려 주는 데 쓴다."""
    days = [d for d in (parse_match_date(str(p.get("created", ""))[:10]) for p in posts) if d]
    return (min(days), max(days)) if days else None


def build_frame(posts: list) -> pd.DataFrame:
    """글 목록을 화면용 DataFrame으로 만든다. 작성일 최신순(같은 날은 글 번호가 큰 순)이고,
    경기일을 date로 바꾼 match_dt 열이 붙는다. 글의 필드 자체는 계산하지 않고 그대로 둔다."""
    df = pd.DataFrame(posts)
    df["_dnum"] = pd.to_numeric(df["dataid"], errors="coerce").fillna(-1)
    df = df.sort_values(["created", "_dnum"], ascending=False).reset_index(drop=True)
    df["match_dt"] = [parse_match_date(md) for md in df["match_date"]]
    return df
