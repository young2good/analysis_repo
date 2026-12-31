"""뷰어가 읽는 데이터: 파일 위치, 읽기, 화면용 DataFrame 만들기."""
import json
from datetime import date
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent  # app_creator/
POSTS_JSON = BASE_DIR / "posts_temp.json"
# posts_temp.json은 크롤링·파싱 산출물이라 git에서 추적하지 않는다(.gitignore).
# 아직 만들어지지 않았을 때(처음 clone한 경우 등)에는 저장소의 포맷 샘플을 대신 읽는다.
SAMPLE_JSON = BASE_DIR / "posts_sample.json"


def resolve_data_path() -> Path:
    """읽을 파일. posts_temp.json이 있으면 그 파일, 없으면 샘플."""
    return POSTS_JSON if POSTS_JSON.exists() else SAMPLE_JSON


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
