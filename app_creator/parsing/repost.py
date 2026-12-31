"""같은 경기로 여러 번 올라온 글을 묶는 모듈. 묶음은 두 단계다.

1) 같은 경기(mark_reposts): 장소 + 경기일 + 시간 + 글 의도가 모두 같은 글(재게시·끌올·교차 게시).
   daum·naver 교차 게시나 날짜 표기 차이(08.08 / 8.8 / 8월 8일)는 파싱 후 값이 같아지므로 자연히 묶인다.
   장소 매칭이 안 된 글은 장소후보 텍스트를 정규화해 보조 키로 쓰되, 후보에 장소성 단어(공원·구장·운동장
   등)가 있을 때만 쓴다(오탐 방지). 장소·날짜·시간 중 하나라도 비면 묶지 않는다.
   끝나는 시각을 적지 않은 글("21:00~")은 같은 장소·경기일·시작 시각의 글에 끝나는 시각이 하나로 정해져
   있으면("21:00~23:00") 그 시간으로 본다(_time_tokens). 두 단계 모두 이 시간으로 같은 자리를 가린다.
2) 비슷한 경기(mark_similar): 장소·경기일·시간은 같은데 글 의도만 다른 글. 의도가 아예 달라도
   ("초청합니다"와 "양도합니다", 구체적인 의도와 제목에 의도 단서가 없는 "기타") 같은 자리의 글이면 묶고,
   한 슬롯에 의도가 셋 이상이어도 전부 한 카드로 묶는다. 같은 의도면 1단계에서 이미 같은 경기로 묶였다.

카드(대표 글)는 두 단계 모두 (작성일, 글 번호)가 가장 큰 최신 글이다. 의도는 보지 않는다. 작성일에는 날짜만 있어서 같은 날 올라온
글끼리는 글 번호(dataid)로 가르는데, 다음 카페와 네이버 카페의 번호 크기가 달라 같은 날 교차 게시는 네이버 글이
대표가 된다(뷰어에서 계산하던 때부터의 동작을 그대로 유지했다). 다음 카페의 번호는 게시판마다 따로 증가하므로
같은 날 다른 게시판 글의 선후도 정확하지 않다. 목록에 시각이 없어 지금은 이 이상 가를 수 없다.

글은 하나도 지우지 않으므로 화면에서 접고 펼칠 수 있다. 접힌 글 목록의 항목은 모두
{created, url, source, title, intent}이다.

묶는 대상은 글이 아니라 항목이다. 한 글에 경기 날짜가 여러 개 적혀 있으면 enrich가 날짜마다 한 항목으로 나누고
(url은 같고 경기일이 다르다), 묶기는 경기일이 키에 들어 있어서 날짜마다 따로 이루어진다. 그래서 같은 글이 13일에는
카드이고 20일에는 다른 글 밑에 접힐 수 있다. 항목은 url이 아니라 (url, 경기일)로 가린다.

mark_reposts(posts)가 모든 글에 아래 필드를 채운다.
  repost_of:    같은 경기 묶음에서 접히는 글이면 묶음 대표 글의 url, 아니면 ""
  reposts:      대표 글에 매달린 같은 경기의 이전 글 목록 (최신순), 아니면 []
  repost_count: len(reposts)
mark_similar(posts)가 mark_reposts 뒤에 아래 필드를 채운다.
  similar_of:    비슷한 경기로 카드 대표 글 밑에 접히는 글이면 그 대표 글의 url, 아니면 ""
  similars:      카드 대표 글에 매달린 비슷한 경기의 글 목록(그 글의 재게시까지 포함, 최신순), 아니면 []
  similar_count: len(similars)
카드로 보이는 글은 repost_of와 similar_of가 모두 ""인 글이다. similar_of가 채워진 글의 재게시는
repost_of가 그 글을 가리키지만 같은 카드 밑에 접히므로 함께 숨겨진다.
"""
import re

# 요일 한 글자("토", "일")는 장소 후보에서 지운다. 앞뒤가 한글이면 단어의 일부이므로 남긴다.
_WEEKDAY_TOK = re.compile(r'(?<![가-힣])[월화수목금토일](?![가-힣])')
# 매칭 안 된 장소 후보를 보조 키로 쓰려면 이런 단어가 들어 있어야 한다.
_PLACE_KW = re.compile(r'공원|구장|운동장|체육|학교|센터|스타디움|경기장|그라운드|풋살|필드|축구장')
# 장소 후보에 딸려 오는 글 상투어. 장소 이름 안에 들어갈 일이 없는 말만 넣는다("마감양정고등학교"와
# "양정고등학교"가 같은 장소인데 보조 키가 달라 갈리던 문제). 매칭에 쓰는 후보가 아니라 보조 키에서만 지운다.
_CANDIDATE_NOISE = re.compile(
    r'마감|완료|매치|매칭|드립니다|모십니다|구해요|구합니다|양도|양수|무료|급구|긴급|급하게|용병|초청|초대|있음|없음|추가|교환'
    r'|오늘|내일|이번주|저녁|평일야간|대체공휴일|크리스마스|^or|or$'
)
# 보조 키로 쓸 장소 후보의 최소 길이(공백 제거 후)
_MIN_CANDIDATE_LEN = 6


def _clean(v) -> str:
    return "" if v is None else str(v).strip()


def venue_token(post) -> str:
    """장소 매칭 성공 시 표준명, 실패 시 정규화한 장소후보(장소성 단어가 있을 때만). 없으면 ""."""
    std = _clean(post.get("std_name"))
    if std:
        return std
    cand = re.sub(r"\s+", "", _WEEKDAY_TOK.sub("", _clean(post.get("venue_candidate"))))
    # 상투어를 지운 값을 먼저 쓰고, 지우고 나면 장소 후보로 쓸 수 없게 되는 글("부천체육관양도없음"의 "부천체육관"은
    # 5자)은 지우기 전 값을 쓴다. 그래서 이전에 보조 키가 있던 글이 키를 잃지 않는다.
    for token in (_CANDIDATE_NOISE.sub("", cand), cand):
        if len(token) >= _MIN_CANDIDATE_LEN and _PLACE_KW.search(token):
            return token
    return ""


def slot_key(post, time=None):
    """같은 자리(장소·경기일·시간)를 가리키는 키. 하나라도 비면 None. 글 의도는 보지 않는다.
    time은 글의 match_time 대신 쓸 시간이다(_time_tokens가 정한 값)."""
    venue = venue_token(post)
    day = _clean(post.get("match_date"))
    time = _clean(post.get("match_time")) if time is None else time
    if not (venue and day and time):
        return None
    return venue, day, time


def repost_key(post, time=None):
    """같은 경기를 가리키는 키. 장소·경기일·시간 중 하나라도 비면 None(묶지 않음)."""
    slot = slot_key(post, time)
    if slot is None:
        return None
    return "__".join((*slot, _clean(post.get("intent"))))


_FULL_TIME = re.compile(r'\d\d:\d\d~\d\d:\d\d')
_OPEN_TIME = re.compile(r'(\d\d:\d\d)~')  # 끝나는 시각을 모르는 표기 "21:00~"


def _time_tokens(posts) -> dict:
    """글마다(id(post) → 문자열) 같은 자리를 가릴 때 쓸 시간. 대부분 match_time 그대로다.

    예외는 끝나는 시각을 적지 않은 글("21:00~")이다. 같은 장소·경기일·시작 시각의 다른 글에 끝나는 시각이
    하나로 정해져 있으면("21:00~23:00") 같은 시간으로 본다. 끝나는 시각이 둘 이상이면(20:00~22:00과
    20:00~23:00) 어느 쪽인지 알 수 없어 그대로 둔다. 끝나는 시각이 서로 다른 글끼리는 합치지 않는다."""
    full_times = {}  # (장소, 경기일, 시작 시각) → 그 자리에 적힌 끝나는 시각까지 있는 시간들
    for p in posts:
        time = _clean(p.get("match_time"))
        venue, day = venue_token(p), _clean(p.get("match_date"))
        if venue and day and _FULL_TIME.fullmatch(time):
            full_times.setdefault((venue, day, time[:5]), set()).add(time)

    tokens = {}
    for p in posts:
        time = _clean(p.get("match_time"))
        open_ended = _OPEN_TIME.fullmatch(time)
        venue, day = venue_token(p), _clean(p.get("match_date"))
        if open_ended and venue and day:
            known = full_times.get((venue, day, open_ended.group(1)), ())
            if len(known) == 1:
                time = next(iter(known))
        tokens[id(p)] = time
    return tokens


def _recency(post):
    """대표 글을 고르는 기준. 작성일이 같으면 글 번호가 큰 쪽이 최신이다(숫자가 아니면 -1)."""
    try:
        number = float(post.get("dataid"))
    except (TypeError, ValueError):
        number = -1
    return (_clean(post.get("created")), number)


def _entry(post) -> dict:
    """접힌 글 목록의 한 항목. 화면이 글마다 제목·글 구분을 보여 줄 수 있게 담는다."""
    return {
        "created": post.get("created"), "url": post.get("url"), "source": post.get("source"),
        "title": post.get("title"), "intent": post.get("intent"),
    }


def mark_reposts(posts):
    """posts 각 항목에 repost_of / reposts / repost_count 필드를 채워 반환한다. 여러 번 실행해도 같은 결과다."""
    for p in posts:
        p["repost_of"] = ""
        p["reposts"] = []
        p["repost_count"] = 0

    times = _time_tokens(posts)
    groups = {}
    for p in posts:
        key = repost_key(p, times[id(p)])
        if key is not None:
            groups.setdefault(key, []).append(p)

    for group in groups.values():
        if len(group) < 2:
            continue
        # 최신순. 작성일·글 번호가 모두 같으면 목록에서 앞에 있던 글이 먼저다(안정 정렬).
        ordered = sorted(group, key=_recency, reverse=True)
        rep, subs = ordered[0], ordered[1:]
        rep["reposts"] = [_entry(s) for s in subs]
        rep["repost_count"] = len(subs)
        for s in subs:
            s["repost_of"] = rep.get("url")
    return posts


def mark_similar(posts):
    """mark_reposts가 끝난 posts에 similar_of / similars / similar_count 필드를 채워 반환한다.
    여러 번 실행해도 같은 결과다.

    같은 슬롯(장소·경기일·시간)에 같은 경기 묶음 대표가 둘 이상 있으면(= 의도가 서로 다른 묶음이 있으면)
    그중 가장 최신 글이 카드가 되고, 나머지 묶음의 대표 글과 그 재게시가 모두 그 밑에 최신순으로 접힌다."""
    for p in posts:
        p["similar_of"] = ""
        p["similars"] = []
        p["similar_count"] = 0

    # 같은 경기로 접힌 글은 묶음 대표 글별로 모아 둔다. 대표 글이 비슷한 경기로 접히면 이 글들도 따라간다.
    # 한 글에 날짜가 여러 개면 같은 url의 항목이 날짜마다 있으므로 대표 글은 (url, 경기일)로 가린다.
    # 같은 경기로 묶인 글은 경기일이 같다.
    times = _time_tokens(posts)
    reposts_of = {}
    slots = {}
    for p in posts:
        if p.get("repost_of"):
            reposts_of.setdefault((p["repost_of"], p.get("match_date")), []).append(p)
            continue
        slot = slot_key(p, times[id(p)])
        if slot is not None:
            slots.setdefault(slot, []).append(p)

    for heads in slots.values():
        if len(heads) < 2:
            continue
        rep, *others = sorted(heads, key=_recency, reverse=True)
        folded = []
        for other in others:
            other["similar_of"] = rep.get("url")
            folded.append(other)
            folded.extend(reposts_of.get((other.get("url"), other.get("match_date")), []))
        folded.sort(key=_recency, reverse=True)
        rep["similars"] = [_entry(p) for p in folded]
        rep["similar_count"] = len(folded)
    return posts
