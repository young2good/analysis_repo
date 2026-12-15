"""게시글 크롤러 모음.

구조:
  boards.py       수집 대상 카페·게시판 설정 (게시판을 늘리거나 줄일 때 고치는 곳)
  common.py       페이지 순회·조기 종료·날짜 필터 공통 로직 (paginate)
  daum_cafe.py    다음 카페 크롤러  — 목록 한 페이지를 가져오는 fetch_page만 플랫폼별로 구현
  naver_cafe.py   네이버 카페 크롤러

각 크롤러 모듈은 다음을 제공해야 한다:
  - SOURCE: 플랫폼 식별자 문자열 ("daum_cafe" / "naver_cafe")
  - collect_posts(max_pages, date_from, date_to, progress_cb) -> list[dict]
      max_pages는 게시판 "하나당" 상한이다. boards.py에 등록된 모든 카페·게시판을 수집한다.
    반환 스키마:
      source    플랫폼 식별자
      cafe      카페 식별자 (카페 주소의 이름, 예: skfootball / haha999)
      board_id  게시판 id (다음 fldid / 네이버 menuid)
      board     게시판 이름 (예: "서울북부 주말축구")
      dataid    글 번호
      title     제목
      created   작성일 "YYYY-MM-DD"
      url       글 주소

글 식별: (source, cafe, board_id, dataid).
  다음 카페의 dataid는 게시판별 일련번호라 게시판이 다르면 같은 번호가 나올 수 있다.
  네이버 카페의 articleId는 카페 전체에서 유일하다.

새 크롤링 소스를 추가하려면:
  - 다음/네이버 카페의 게시판·카페 추가 -> boards.py에 항목만 추가 (코드 수정 없음)
  - 다른 플랫폼 -> 모듈을 만들어 fetch_page(page_no) -> (posts, has_next)를 구현하고
    common.paginate로 순회한 뒤, crawl_posts.py의 CRAWLERS에 등록
"""
