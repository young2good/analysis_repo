"""등록된 크롤러들을 실행해 원본 게시글을 수집하고 posts_raw.json으로 저장한다.

python crawl_posts.py            # 작성일 기준 최근 DEFAULT_DAYS일 게시글 수집
python crawl_posts.py --days 7   # 작성일 기준 최근 7일 게시글 수집

# 테스트용: 시작·끝 작성일을 직접 지정 (지정 시 --days 무시)
# 오래된 기간은 목록 페이지를 더 내려가야 하므로 --max-pages를 함께 늘릴 것
python crawl_posts.py --date-from 2026-03-01 --date-to 2026-03-31 --max-pages 60

수집 기간은 게시글 "작성일" 기준이다 (제목에 적힌 경기일과는 다름 — 경기일 필터는
파싱 후 뷰어에서 수행한다). 크롤링만 담당하며, 파싱은 parse_posts.py에서 수행한다.
수집 대상 카페·게시판은 crawlers/boards.py에서 정한다 (다음/네이버 카페의 게시판 추가는 거기만 고치면 됨).
다른 플랫폼을 추가하려면 crawlers/ 에 모듈을 만들고 CRAWLERS에 등록한다.
"""
import argparse
import json
from datetime import date, timedelta
from pathlib import Path

from crawlers import daum_cafe
from crawlers import naver_cafe

RAW_JSON = Path(__file__).resolve().parent / "posts_raw.json"

# 크롤링 조건 (필요시 여기만 수정)
DEFAULT_DAYS = 14   # 작성일 기준 최근 N일
# 게시판 "하나당" 최대 페이지 수 (한 페이지=20글). 상한에 걸려 기간이 잘리면 게시판별로 ⚠ 경고가 출력된다.
#
# [운영값] 지정한 기간 전체를 수집한다. 현재는 테스트 중이라 주석 처리해 두었다. 운영 전환 시 이 줄을 풀고 테스트값을 지울 것.
#   실제 종료는 작성일 조기 종료가 맡고 이 값은 안전장치다. 글이 가장 많은 게시판(서울남부 주말축구 등)이
#   14일에 약 22페이지가 필요해서 넉넉하게 잡았다. 전체 수집은 20개 게시판 168페이지, 약 4분 걸린다 (2026-12 측정).
# MAX_PAGES = 40
#
# [테스트값] 게시판당 최신 1페이지(20글)만 수집해 크롤링 시간을 줄인다.
#   수집 기간(--days)과 관계없이 각 게시판의 최신 20글만 모인다. 글이 많은 게시판은 하루 안쪽 글만 잡힌다.
#   뷰어의 게시글 새로고침 버튼은 viewer/updater.py의 crawl_pages()가 따로 정하므로 운영 전환 시 그쪽도 함께 되돌릴 것.
MAX_PAGES = 1

CRAWLERS = [
    daum_cafe,
    naver_cafe,
]


def main(days=DEFAULT_DAYS, date_from=None, date_to=None, max_pages=MAX_PAGES, keep_going=False):
    """keep_going=True면 한 출처가 실패해도 오류를 한 줄 남기고 나머지를 계속 수집한다.

    기본(False)은 첫 오류에서 멈춰 파일을 쓰지 않는다 — 앱의 새로고침 버튼은 이 동작에 기대
    (실패하면 기존 데이터를 그대로 두고 오류를 보여 준다). 워크플로만 --keep-going을 켜서
    어느 출처가 왜 실패했는지 로그에 남기고, 출처별 글 수 점검(check_crawl.py)이 실패를 가린다.
    """
    d_to = date.fromisoformat(date_to) if date_to else date.today()
    d_from = date.fromisoformat(date_from) if date_from else d_to - timedelta(days=days)
    label = "직접 지정" if (date_from or date_to) else f"최근 {days}일"
    print(f"수집 기간(작성일 기준): {d_from} ~ {d_to} ({label}) / 게시판당 최대 {max_pages}페이지")

    all_posts = []
    for crawler in CRAWLERS:
        try:
            posts = crawler.collect_posts(
                max_pages=max_pages,
                date_from=d_from.isoformat(),
                date_to=d_to.isoformat(),
            )
        except Exception as exc:
            if not keep_going:
                raise
            # check_crawl.py가 이 문구("수집 실패")를 읽어 요약에 원인으로 보여 준다
            print(f"[{crawler.SOURCE}] 수집 실패: {type(exc).__name__}: {str(exc)[:300]}")
            continue
        print(f"[{crawler.SOURCE}] {len(posts)}개 수집")
        all_posts.extend(posts)

    with open(RAW_JSON, "w", encoding="utf-8") as f:
        json.dump(all_posts, f, ensure_ascii=False, indent=2)

    print(f"saved: {RAW_JSON}")
    print(f"total: {len(all_posts)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="게시글 크롤링 (작성일 기준 최근 N일)")
    parser.add_argument(
        "--days", type=int, default=DEFAULT_DAYS,
        help=f"작성일 기준 최근 N일 게시글 수집 (기본 {DEFAULT_DAYS}일)",
    )
    parser.add_argument(
        "--date-from", metavar="YYYY-MM-DD",
        help="테스트용: 시작 작성일 직접 지정 (지정 시 --days 무시)",
    )
    parser.add_argument(
        "--date-to", metavar="YYYY-MM-DD",
        help="테스트용: 끝 작성일 직접 지정 (기본: 오늘)",
    )
    parser.add_argument(
        "--max-pages", type=int, default=MAX_PAGES,
        help=f"게시판당 목록 최대 페이지 수 (기본 {MAX_PAGES} — 오래된 기간 조회 시 늘릴 것)",
    )
    parser.add_argument(
        "--keep-going", action="store_true",
        help="한 출처가 실패해도 멈추지 않고 나머지를 수집한다 (실패한 출처는 로그에 '수집 실패'로 남김)",
    )
    args = parser.parse_args()
    main(args.days, args.date_from, args.date_to, args.max_pages, args.keep_going)
