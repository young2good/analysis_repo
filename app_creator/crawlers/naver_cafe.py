"""네이버 카페 게시판 크롤러. 수집 대상 카페·게시판은 crawlers/boards.py의 NAVER_CAFES에서 정한다.

목록은 비로그인으로 열리는 목록 API(ArticleListV2.json)를 사용하고,
페이지 이동은 search.page 증가 + 응답의 hasNext 플래그를 따른다.
작성일은 writeDateTimestamp(밀리초 epoch)를 YYYY-MM-DD로 변환한다.

주의: articleId는 카페 전체에서 유일하다 (다음 카페와 달리 게시판별 번호가 아님).
"""
import time
from datetime import datetime

from .boards import NAVER_CAFES
from .common import filter_by_date, get_with_retry, paginate, parse_ymd, report_board

SOURCE = "naver_cafe"

API_URL = "https://apis.naver.com/cafe-web/cafe2/ArticleListV2.json"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://cafe.naver.com/",
}
PAGE_DELAY_SEC = 0.8
BOARD_DELAY_SEC = 0.8   # 게시판 사이 간격
TIMEOUT_SEC = 10
PER_PAGE = 20


def _make_fetcher(cafe, board):
    """게시판 하나의 fetch_page(page_no) -> (posts, has_next)를 만든다."""
    url_prefix = f"https://cafe.naver.com/f-e/cafes/{cafe['clubid']}/articles/"

    def fetch_page(page):
        params = {
            "search.clubid": cafe["clubid"],
            "search.menuid": board["id"],
            "search.page": str(page),
            "search.perPage": str(PER_PAGE),
            "search.queryType": "lastArticle",
        }
        resp = get_with_retry(API_URL, params=params, headers=HEADERS, timeout=TIMEOUT_SEC)
        result = resp.json()["message"]["result"]

        posts = []
        for a in result.get("articleList", []):
            ts = a.get("writeDateTimestamp")
            article_id = str(a["articleId"])
            posts.append({
                "source":   SOURCE,
                "cafe":     cafe["cafe"],
                "board_id": board["id"],
                "board":    board["name"],
                "dataid":   article_id,
                "title":    a.get("subject", ""),
                "created":  datetime.fromtimestamp(ts / 1000).strftime("%Y-%m-%d") if ts else None,
                "url":      url_prefix + article_id,
            })
        return posts, result.get("hasNext", False)

    return fetch_page


def collect_posts(max_pages=15, date_from=None, date_to=None, progress_cb=None):
    """NAVER_CAFES에 등록된 모든 게시판의 글을 수집해 공통 스키마 리스트로 반환한다.

    max_pages: 게시판 "하나당" 최대 페이지 수 (한 페이지 = 20글)
    date_from/date_to: "YYYY-MM-DD" (None이면 해당 방향 제한 없음)
    progress_cb: callable(cur_page, max_pages, total_count) — 게시판마다 호출된다
    """
    from_dt = parse_ymd(date_from)
    all_posts = []
    first = True
    for cafe in NAVER_CAFES:
        for board in cafe["boards"]:
            if not first:
                time.sleep(BOARD_DELAY_SEC)
            first = False
            posts, pages, truncated = paginate(
                _make_fetcher(cafe, board), max_pages, from_dt,
                delay=PAGE_DELAY_SEC, progress_cb=progress_cb,
            )
            posts = filter_by_date(posts, date_from, date_to)
            report_board(SOURCE, cafe["cafe"], board["name"], posts, pages, truncated, max_pages)
            all_posts.extend(posts)
    return all_posts
