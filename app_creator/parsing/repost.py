"""같은 경기로 여러 번 올라온 글(재게시·끌올·교차 게시)을 묶는 모듈.

같은 경기 = 장소 + 경기일 + 시간 + 글 의도가 모두 같은 글. daum·naver 교차 게시나 날짜 표기 차이
(08.08 / 8.8 / 8월 8일)는 파싱 후 값이 같아지므로 자연히 묶인다. 장소 매칭이 안 된 글은 장소후보
텍스트를 정규화해 보조 키로 쓰되, 후보에 장소성 단어(공원·구장·운동장 등)가 있을 때만 쓴다(오탐 방지).
장소·날짜·시간 중 하나라도 비면 묶지 않는다.

그룹의 대표 글은 (작성일, 글 번호)가 가장 큰 글이다. 작성일에는 날짜만 있어서 같은 날 올라온 글끼리는
글 번호(dataid)로 가르는데, 다음 카페와 네이버 카페의 번호 크기가 달라 같은 날 교차 게시는 네이버 글이
대표가 된다(뷰어에서 계산하던 때부터의 동작을 그대로 유지했다).

mark_reposts(posts)가 모든 글에 아래 필드를 채운다. 글은 하나도 지우지 않으므로 화면에서 접고 펼칠 수 있다.
  repost_of:    접히는 글이면 대표 글의 url, 아니면 ""
  reposts:      대표 글에 매달린 이전 글 목록 [{created, url, source}] (최신순), 아니면 []
  repost_count: len(reposts)
"""
import re

# 요일 한 글자("토", "일")는 장소 후보에서 지운다. 앞뒤가 한글이면 단어의 일부이므로 남긴다.
_WEEKDAY_TOK = re.compile(r'(?<![가-힣])[월화수목금토일](?![가-힣])')
# 매칭 안 된 장소 후보를 보조 키로 쓰려면 이런 단어가 들어 있어야 한다.
_PLACE_KW = re.compile(r'공원|구장|운동장|체육|학교|센터|스타디움|경기장|그라운드|풋살|필드|축구장')
# 보조 키로 쓸 장소 후보의 최소 길이(공백 제거 후)
_MIN_CANDIDATE_LEN = 6


def _clean(v) -> str:
    return "" if v is None else str(v).strip()


def venue_token(post) -> str:
    """장소 매칭 성공 시 표준명, 실패 시 정규화한 장소후보(장소성 단어가 있을 때만). 없으면 ""."""
    std = _clean(post.get("std_name"))
    if std:
        return std
    cand = _WEEKDAY_TOK.sub("", _clean(post.get("venue_candidate")))
    cand = re.sub(r"\s+", "", cand)
    return cand if len(cand) >= _MIN_CANDIDATE_LEN and _PLACE_KW.search(cand) else ""


def repost_key(post):
    """같은 경기를 가리키는 키. 장소·경기일·시간 중 하나라도 비면 None(묶지 않음)."""
    venue = venue_token(post)
    day = _clean(post.get("match_date"))
    time = _clean(post.get("match_time"))
    if not (venue and day and time):
        return None
    return "__".join((venue, day, time, _clean(post.get("intent"))))


def _recency(post):
    """대표 글을 고르는 기준. 작성일이 같으면 글 번호가 큰 쪽이 최신이다(숫자가 아니면 -1)."""
    try:
        number = float(post.get("dataid"))
    except (TypeError, ValueError):
        number = -1
    return (_clean(post.get("created")), number)


def mark_reposts(posts):
    """posts 각 항목에 repost_of / reposts / repost_count 필드를 채워 반환한다. 여러 번 실행해도 같은 결과다."""
    for p in posts:
        p["repost_of"] = ""
        p["reposts"] = []
        p["repost_count"] = 0

    groups = {}
    for p in posts:
        key = repost_key(p)
        if key is not None:
            groups.setdefault(key, []).append(p)

    for group in groups.values():
        if len(group) < 2:
            continue
        # 최신순. 작성일·글 번호가 모두 같으면 목록에서 앞에 있던 글이 먼저다(안정 정렬).
        ordered = sorted(group, key=_recency, reverse=True)
        rep, subs = ordered[0], ordered[1:]
        rep["reposts"] = [{"created": s.get("created"), "url": s.get("url"), "source": s.get("source")} for s in subs]
        rep["repost_count"] = len(subs)
        for s in subs:
            s["repost_of"] = rep.get("url")
    return posts
