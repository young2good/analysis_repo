"""다음 카페 게시판 크롤러. 수집 대상 카페·게시판은 crawlers/boards.py의 DAUM_CAFES에서 정한다.

목록 API(/_c21_/bbs_list) 응답이 JS 코드(articles.push({...}))라서 정규식으로 파싱하고,
페이지 이동은 firstbbsdepth/lastbbsdepth 커서 토큰 방식을 따른다.

주의: 다음 카페의 dataid는 카페 전체가 아니라 "게시판별" 일련번호다.
      서로 다른 게시판의 글이 같은 dataid를 가질 수 있으므로 글 식별은 (cafe, board_id, dataid)로 한다.
"""
import re
import time
from datetime import datetime

from .boards import DAUM_CAFES
from .common import filter_by_date, get_with_retry, paginate, parse_ymd, report_board

SOURCE = "daum_cafe"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
}
PAGE_DELAY_SEC = 0.8
BOARD_DELAY_SEC = 0.8   # 게시판 사이 간격 (같은 호스트에 연속 요청이 몰리지 않게)
TIMEOUT_SEC = 10

# JS 문자열 이스케이프: \uXXXX, \xNN, 그 외 \c (\' \" \\ \/ \n ...)
_JS_ESCAPE = re.compile(r"\\(u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|.)", re.S)
_JS_SIMPLE = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}
# title: '...' — 값 안의 \' 는 문자열 끝이 아니다
_TITLE_RE = re.compile(r"title:\s*'((?:[^'\\]|\\.)*)'", re.S)


def _decode_js_string(s):
    """JS 문자열 리터럴 내용을 파이썬 문자열로 푼다.

    json.loads는 \\' 와 \\xNN 을 못 풀어 제목에 작은따옴표 등이 있으면 예외가 난다.
    이모지는 \\ud83d\\ude00 처럼 서로게이트 쌍으로 오므로 풀고 나서 합쳐 준다.
    """
    def repl(m):
        e = m.group(1)
        if len(e) > 1 and e[0] in "ux":
            return chr(int(e[1:], 16))
        return _JS_SIMPLE.get(e, e)

    out = _JS_ESCAPE.sub(repl, s)
    return out.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _parse_pushes(raw, cafe, board):
    """목록 응답에서 글을 뽑아 공통 스키마(+게시판 정보)로 반환한다."""
    result = []
    for item in re.findall(r'articles\.push\(\{.*?\}\)', raw, re.S):
        dm = re.search(r"dataid:\s*'(\d+)'", item)
        tm = _TITLE_RE.search(item)
        cm = re.search(r"created:\s*'([^']+)'", item)
        if not (dm and tm):
            continue
        try:
            created_dt = datetime.strptime(cm.group(1), "%y.%m.%d") if cm else None
        except ValueError:
            created_dt = None
        dataid = dm.group(1)
        result.append({
            "source":   SOURCE,
            "cafe":     cafe["cafe"],
            "board_id": board["id"],
            "board":    board["name"],
            "dataid":   dataid,
            "title":    _decode_js_string(tm.group(1)),
            "created":  created_dt.strftime("%Y-%m-%d") if created_dt else None,
            "url":      f"https://cafe.daum.net/{cafe['cafe']}/{board['id']}/{dataid}",
        })
    return result


def _make_fetcher(cafe, board):
    """게시판 하나의 fetch_page(page_no) -> (posts, has_next)를 만든다 (커서 토큰은 클로저에 보관)."""
    base = f"https://cafe.daum.net/_c21_/bbs_list?grpid={cafe['grpid']}&fldid={board['id']}"
    headers = {**HEADERS, "Referer": f"https://cafe.daum.net/{cafe['cafe']}/{board['id']}"}
    cursor = {"first": None, "last": None}

    def fetch_page(page):
        if page == 1:
            url = base
        else:
            url = (
                f"{base}&page={page}&prev_page={page - 1}&listnum=20"
                f"&firstbbsdepth={cursor['first']}&lastbbsdepth={cursor['last']}"
            )
        raw = get_with_retry(url, headers=headers, timeout=TIMEOUT_SEC).text
        posts = _parse_pushes(raw, cafe, board)
        m_first = re.search(r"firstBbsDepth:\s*'([^']+)'", raw)
        m_last = re.search(r"lastBbsDepth:\s*'([^']+)'", raw)
        if not (m_first and m_last):
            if page == 1 and not posts:
                print(f"[{SOURCE}] {cafe['cafe']} / {board['name']}: 목록 파싱 실패")
            return posts, False
        cursor["first"], cursor["last"] = m_first.group(1), m_last.group(1)
        return posts, True

    return fetch_page


def collect_posts(max_pages=15, date_from=None, date_to=None, progress_cb=None):
    """DAUM_CAFES에 등록된 모든 게시판의 글을 수집해 공통 스키마 리스트로 반환한다.

    max_pages: 게시판 "하나당" 최대 페이지 수 (한 페이지 = 20글)
    date_from/date_to: "YYYY-MM-DD" (None이면 해당 방향 제한 없음)
    progress_cb: callable(cur_page, max_pages, total_count) — 게시판마다 호출된다
    """
    from_dt = parse_ymd(date_from)
    all_posts = []
    first = True
    for cafe in DAUM_CAFES:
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
