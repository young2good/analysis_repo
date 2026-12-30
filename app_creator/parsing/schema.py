"""게시글 한 건(posts_temp.json의 한 항목)의 필드 계약.

crawl_posts.py가 만든 원본 필드 8개에 parsing.enrich()가 파생 필드 20개를 더해, 항목 한 건은 이 모듈이
정한 28개 필드를 모두 가진다. 뷰어는 이 필드를 계산 없이 그대로 읽는다.

항목은 글 한 건에 대응하지만, 글에 경기 날짜가 여러 개 적혀 있으면 날짜마다 한 항목이 된다. 그런 항목들은
url·제목·장소·시간이 같고 match_date·date_index만 다르다. 그래서 url만으로는 항목을 가릴 수 없고 (url, match_date)가
항목의 식별자다.

필드를 추가·삭제·이름 변경하면 여기 POST_FIELDS를 먼저 고친다. tests/test_schema.py가 enrich() 출력과
posts_sample.json이 이 목록과 어긋나면 실패해서 알려 준다.
"""
from typing import NamedTuple

NONE = type(None)


class Field(NamedTuple):
    name: str
    types: tuple  # 허용하는 파이썬 타입. NONE이 들어 있으면 null(None)도 허용한다
    group: str
    meaning: str


POST_FIELDS = (
    # ── 크롤링 원본 (crawlers/) ──
    Field("source", (str,), "크롤링", "수집처. daum_cafe / naver_cafe"),
    Field("cafe", (str,), "크롤링", "카페 주소 식별자 (skfootball, haha999)"),
    Field("board_id", (str,), "크롤링", "게시판 id"),
    Field("board", (str,), "크롤링", "게시판 이름"),
    Field("dataid", (str,), "크롤링", "게시판 안의 글 번호. 다음 카페는 게시판마다 따로 증가한다"),
    Field("title", (str,), "크롤링", "글 제목. enrich()가 HTML 엔티티를 풀어 다시 쓴 값(원문은 posts_raw.json)"),
    Field("created", (str, NONE), "크롤링", "작성일 YYYY-MM-DD. 읽지 못하면 None"),
    Field("url", (str,), "크롤링", "글 주소"),
    # ── 장소 (parsing/venue.py) ──
    Field("venue_candidate", (str, NONE), "장소", "제목에서 뽑은 장소 후보 텍스트. 없으면 None"),
    Field("std_name", (str, NONE), "장소", "표준 장소명. 매핑 안 되면 None"),
    Field("city", (str, NONE), "장소", "도시. 매핑 안 되면 None"),
    Field("sido", (str, NONE), "장소", "시도. 매핑 안 되면 None"),
    Field("gu", (str, NONE), "장소", "구. 서울·인천은 필수(시군구 칩에 쓴다). 경기는 일반구가 있는 시만 값이 있고 칩에는 쓰지 않는다. 나머지는 None"),
    # ── 날짜·시간 (parsing/datetime_parse.py) ──
    Field("match_date", (str,), "날짜·시간", "경기일 YYYY-MM-DD. 모르면 빈 문자열. 한 글에 날짜가 여러 개면 날짜마다 한 항목이다"),
    Field("date_index", (int,), "날짜·시간", "한 글에 날짜가 여러 개일 때 몇 번째 날짜인지(제목에 적힌 순서, 0부터). 하나면 0"),
    Field("date_count", (int,), "날짜·시간", "글에 적힌 경기 날짜 수. 날짜를 몰라도 1"),
    Field("start_time", (str,), "날짜·시간", "시작 시각 HH:MM(24시간). 모르면 빈 문자열"),
    Field("end_time", (str,), "날짜·시간", "종료 시각 HH:MM(24시간). 모르면 빈 문자열"),
    Field("match_time", (str,), "날짜·시간", "화면 표시용 시간 20:00~23:00. 모르면 빈 문자열"),
    Field("time_band", (str,), "날짜·시간", "오전 / 낮 / 저녁. 시작 시간을 모르면 빈 문자열"),
    # ── 의도·마감 (parsing/intent.py) ──
    Field("intent", (str,), "의도", "상대구함 / 초청원함 / 양도 / 기타"),
    Field("is_closed", (bool,), "의도", "마감 표시([마감], (완료)) 여부"),
    # ── 재게시 (parsing/repost.py) ──
    Field("repost_of", (str,), "재게시", "같은 경기로 접히는 글이면 묶음 대표 글의 url, 아니면 빈 문자열"),
    Field("reposts", (list,), "재게시", "대표 글에 매달린 같은 경기의 이전 글 [{created, url, source, title, intent}] 최신순, 없으면 []"),
    Field("repost_count", (int,), "재게시", "len(reposts)"),
    # ── 비슷한 경기 (parsing/repost.py) ──
    Field("similar_of", (str,), "비슷한 경기", "비슷한 경기로 접히는 글이면 카드 대표 글의 url, 아니면 빈 문자열"),
    Field("similars", (list,), "비슷한 경기", "카드 대표 글에 매달린 비슷한 경기 글 [{created, url, source, title, intent}] 최신순, 없으면 []"),
    Field("similar_count", (int,), "비슷한 경기", "len(similars)"),
)

FIELD_NAMES = tuple(f.name for f in POST_FIELDS)


def missing_fields(posts) -> list:
    """posts 중 하나라도 갖지 않은 필드 이름을 POST_FIELDS 순서로 돌려준다. 모두 갖췄으면 빈 목록.

    옛 형식의 posts_temp.json을 뷰어가 읽기 전에 걸러내는 데 쓴다. 정의에 없는 여분 필드는 보지 않는다.
    """
    present = None
    for p in posts:
        keys = p.keys()
        present = set(keys) if present is None else present & set(keys)
    if present is None:  # 글이 하나도 없으면 확인할 대상이 없다
        return []
    return [name for name in FIELD_NAMES if name not in present]


def _is_type(value, allowed) -> bool:
    # bool은 int의 하위 타입이라 repost_count 자리에 True가 들어와도 통과하지 않게 따로 가른다
    if isinstance(value, bool):
        return bool in allowed
    return isinstance(value, allowed)


def type_problems(posts, limit=20) -> list:
    """필드 값의 타입이 정의와 다른 곳을 "글 번호: 필드 설명" 문장 목록으로 돌려준다(최대 limit개).

    필드가 빠진 글은 missing_fields의 몫이라 여기서는 건너뛴다.
    """
    problems = []
    for i, p in enumerate(posts):
        for f in POST_FIELDS:
            if f.name in p and not _is_type(p[f.name], f.types):
                allowed = "/".join(t.__name__ for t in f.types)
                problems.append(f"{i}번째 글 {f.name}: {allowed}여야 하는데 {type(p[f.name]).__name__} ({p[f.name]!r:.40})")
                if len(problems) >= limit:
                    return problems
    return problems
