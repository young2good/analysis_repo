"""게시글 파싱 패키지.

크롤링된 원본 게시글(제목)에서 파생 필드를 만들어내는 모듈 모음:
  - venue.py:          장소후보 추출 → 표준 장소명 매칭 → 도시 변환
  - datetime_parse.py: 경기 날짜·시간 추출
  - intent.py:         글 의도 분류(상대구함/초청원함/양도/기타) + 마감 여부
  - repost.py:         같은 경기로 여러 번 올라온 글(재게시) 묶기 + 글 의도만 다른 비슷한 경기 묶기

enrich(posts) 하나로 전체 파싱을 적용한다.
"""
import html

from .venue import apply_mapping
from .datetime_parse import classify_time_band, extract_date, extract_time_range, format_time_range
from .intent import classify_intent, detect_closed
from .repost import mark_reposts, mark_similar


def enrich(posts):
    """posts 각 항목에 파생 필드를 채워 반환한다.

    title은 HTML 엔티티를 풀어 다시 쓴다(&lt; → <, &#128311; → 🔷).
    추가 필드: venue_candidate, std_name, city, sido, gu,
              match_date("YYYY-MM-DD", 모르면 ""),
              start_time / end_time("HH:MM" 24시간제, 모르면 ""), match_time(표시용 "20:00~23:00"),
              time_band("오전"/"낮"/"저녁", 시작 시간을 모르면 ""),
              intent, is_closed,
              repost_of(접히는 글이면 대표 글 url, 아니면 ""), reposts(대표 글의 이전 글 목록), repost_count,
              similar_of(비슷한 경기로 접히는 글이면 카드 대표 글 url, 아니면 ""), similars(비슷한 경기 글 목록), similar_count
    """
    # 네이버·다음 목록의 제목에는 &lt; &#128311; 같은 HTML 엔티티가 그대로 들어 있다. 장소 후보에 'lt gt'가
    # 섞이고 화면에 엔티티가 보이므로 파싱 전에 변환한다. 원문은 posts_raw.json에 그대로 남는다.
    for p in posts:
        p["title"] = html.unescape(p["title"])
    posts = apply_mapping(posts)
    for p in posts:
        p["match_date"] = extract_date(p["title"], p.get("created", ""))
        p["start_time"], p["end_time"] = extract_time_range(p["title"])
        p["match_time"] = format_time_range(p["start_time"], p["end_time"])
        p["time_band"] = classify_time_band(p["start_time"])
        p["intent"] = classify_intent(p["title"], p.get("board", ""))
        p["is_closed"] = detect_closed(p["title"])
    # 장소·날짜·시간·의도가 모두 채워진 뒤에 묶는다. 같은 경기를 먼저 묶고, 그 대표들끼리 비슷한 경기로 묶는다.
    return mark_similar(mark_reposts(posts))
