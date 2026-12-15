"""크롤러 공통 로직: 페이지 순회·조기 종료·날짜 필터.

플랫폼(다음/네이버)마다 다른 것은 "목록 한 페이지를 가져오는 방법"뿐이다.
각 크롤러는 fetch_page(page_no) -> (posts, has_next) 함수만 만들고,
순회 방식(요청 간격, 작성일 조기 종료, 페이지 상한, 상한 도달 감지)은 paginate가 맡는다.
"""
import time
from datetime import datetime


def parse_ymd(s):
    """"YYYY-MM-DD" -> datetime. 비어 있으면 None."""
    return datetime.strptime(s, "%Y-%m-%d") if s else None


def page_is_older(posts, from_dt):
    """이 페이지 글이 모두 from_dt보다 오래됐으면 True (더 내려갈 필요 없음).

    목록은 최신순이므로 페이지의 가장 최신 글이 시작일보다 오래되면 이후 페이지도 전부 오래됐다.
    상단 고정(공지) 글이 섞여 있어도 최신 글 기준이라 영향이 없다.
    """
    if not from_dt:
        return False
    dates = [parse_ymd(p["created"]) for p in posts if p["created"]]
    return bool(dates) and max(dates) < from_dt


def filter_by_date(posts, date_from, date_to):
    """작성일이 [date_from, date_to] 안인 글만 남긴다. 둘 다 None이면 그대로 반환."""
    from_dt, to_dt = parse_ymd(date_from), parse_ymd(date_to)
    if not (from_dt or to_dt):
        return posts
    return [
        p for p in posts
        if p["created"]
        and (from_dt is None or parse_ymd(p["created"]) >= from_dt)
        and (to_dt is None or parse_ymd(p["created"]) <= to_dt)
    ]


def paginate(fetch_page, max_pages, from_dt=None, delay=0.8, progress_cb=None):
    """목록 페이지를 최신순으로 순회하며 글을 모은다.

    fetch_page(page_no) -> (posts, has_next)   page_no는 1부터.
    종료 조건: ① 페이지 글이 전부 from_dt보다 오래됨 ② 다음 페이지 없음 ③ max_pages 도달.

    반환: (posts, pages, truncated)
      truncated=True는 ③으로 끝났고 시작일(from_dt)이 지정돼 있어서,
      from_dt까지 못 내려갔을 수 있다는 뜻이다 (오래된 글 누락 가능).
    """
    all_posts = []
    for page in range(1, max_pages + 1):
        if page > 1:
            time.sleep(delay)
        posts, has_next = fetch_page(page)
        all_posts.extend(posts)
        if progress_cb:
            progress_cb(page, max_pages, len(all_posts))

        if page_is_older(posts, from_dt) or not has_next:
            return all_posts, page, False
    return all_posts, max_pages, from_dt is not None


def report_board(source, cafe, board_name, posts, pages, truncated, max_pages):
    """게시판 하나의 수집 결과를 한 줄로 출력하고, 상한 도달 시 경고를 덧붙인다."""
    print(f"[{source}] {cafe} / {board_name}: {len(posts)}개 ({pages}페이지)")
    if truncated:
        dates = [p["created"] for p in posts if p["created"]]
        oldest = min(dates) if dates else "?"
        print(
            f"  ⚠ max_pages={max_pages} 도달 — 수집된 가장 오래된 작성일 {oldest}. "
            f"요청 기간의 오래된 글이 빠졌을 수 있음 (--max-pages를 늘릴 것)"
        )
