# 고양 매치 뷰어

고양시 축구 매칭·양도·초청 경기 게시글을 모아 보여주는 Streamlit 앱.

데이터 파이프라인: `crawl_posts.py`(크롤링) → `parse_posts.py`(파싱) → `posts_temp.json` → `goyang_viewer.py`(뷰어)

| 파일 | git 추적 | 설명 |
|---|---|---|
| `posts_raw.json` | 아니오 (`.gitignore`) | 크롤링 원본. `crawl_posts.py`가 만든다 |
| `posts_temp.json` | 아니오 (`.gitignore`) | 파싱 결과이자 뷰어가 읽는 데이터. `parse_posts.py`가 만든다 |
| `posts_sample.json` | 예 | 데이터 포맷 예시(게시판당 최신 5건 + 고양시 글 일부). 글 필드가 바뀔 때만 갱신한다 |

저장소를 처음 받아 `posts_temp.json`이 아직 없으면 뷰어는 `posts_sample.json`을 대신 보여 준다. "데이터 업데이트"를 누르면 크롤링과 파싱이 실행되어 `posts_temp.json`이 만들어진다. 글의 필드가 바뀌면 샘플도 새 포맷으로 다시 만들어 커밋한다.

## 로컬 실행

저장소 루트(`analysis_repo`)에서 실행한다. 의존성은 루트의 `requirements.txt`를 사용한다.

```
pip install -r requirements.txt
streamlit run app_creator/goyang_viewer.py
```

## 폴더 구조

```
app_creator/
├─ crawl_posts.py       크롤링 실행 → posts_raw.json
├─ parse_posts.py       파싱 실행 → posts_temp.json
├─ goyang_viewer.py     Streamlit 뷰어 (진입 파일)
├─ posts_sample.json    데이터 포맷 예시 (추적)
├─ crawlers/            카페 크롤러와 게시판 목록 (boards.py)
├─ parsing/             장소·날짜·시간·의도 파싱, 장소 사전(data/)
├─ tests/               단위 테스트
└─ archive/             보관용 옛 폴더·파일 (작업 대상 아님, archive/README.md 참고)
```

`archive/`는 GitHub에는 있고, 작업하는 PC에서는 `git sparse-checkout`으로 가려 둘 수 있다. 되살리는 법은 `archive/README.md`에 적어 두었다.

## 크롤링 소스 관리

수집 대상 카페·게시판은 `crawlers/boards.py` 한 곳에서 정한다. 현재 두 카페를 수집한다.

| 플랫폼 | 카페 | 수집 게시판 |
|---|---|---|
| 다음 카페 `daum_cafe` | 서경축구클럽 (`skfootball`) | 축구매치 — 서울북부·서울남부·경기북부·경기남부·인천부천 × 주말·평일 (10개), 구장 양도 — 서울·경기&인천 (2개) |
| 네이버 카페 `naver_cafe` | 모두의 풋살축구 (`haha999`) | [축구] 매칭모집 — 서울동부·서울서부·경기 시군구 묶음 7곳·인천 (10개), 축구장 양도양수 (1개) |

- 게시판 추가·제거: `boards.py`에 한 줄을 더하거나 뺀다. 코드 수정은 필요 없다. 게시판 id 찾는 법과 검토한 후보(측정한 글 수 포함)는 `boards.py` 안에 적어 두었다.
- 새 카페 추가: 다음·네이버 카페면 `boards.py`에 카페 항목을 추가한다. 다른 플랫폼이면 `crawlers/`에 모듈을 만들고 `fetch_page`를 구현해 `crawl_posts.py`의 `CRAWLERS`에 등록한다 (`crawlers/__init__.py` 참고).
- 글 식별: `(source, cafe, board_id, dataid)`. 다음 카페의 `dataid`는 게시판마다 따로 증가하므로 `dataid`만으로는 글을 구별할 수 없다.
- `--max-pages`는 게시판 "하나당" 상한이다. 상한에 걸려 요청 기간이 잘리면 게시판별로 `⚠` 경고가 출력된다.
- **현재는 테스트용으로 게시판당 1페이지(최신 20글)만 수집한다.** 운영값(40페이지, 전체 수집에 약 4분)은 `crawl_posts.py`의 `MAX_PAGES`와 `goyang_viewer.py`의 `crawl_pages`에 주석으로 남아 있다. 운영 전환 시 두 곳을 함께 되돌린다.
- 테스트: `python -m unittest discover -s tests -v` (`app_creator/`에서 실행, 네트워크 없이 실행된다)

## 장소 사전 관리

게시글 제목의 장소 표기를 표준 장소명·지역으로 바꾸는 사전은 `parsing/data/` 의 CSV 두 개로 관리한다 (UTF-8 BOM, 엑셀로 편집 가능).

| 파일 | 열 | 용도 |
|---|---|---|
| `venues.csv` | `std_name, city, sido, gu` | 표준 장소명 → 도시·시도·구. 표준명은 네이버지도 표기를 따른다. `gu`는 서울·인천만 필수. |
| `aliases.csv` | `alias, std_name` | 게시글 표기 변형 → 표준 장소명. |

- 새 장소: `venues.csv`에 한 줄 추가 → 표기 변형을 `aliases.csv`에 한 줄씩 추가
- 이미 있는 장소의 새 표기: `aliases.csv`에만 추가
- 반영: `python parse_posts.py`로 `posts_temp.json`을 다시 만든다. 사전이 잘못되면(중복, 없는 장소 참조, `gu` 누락) 실행 시 에러로 알려 준다.
- 매칭 규칙: 제목 속에 alias가 들어 있으면 매칭(긴 alias 우선). 제목이 alias의 축약형일 때는 지역명이 아니고 한 장소로만 특정될 때만 매칭한다. 애매하면 미매핑으로 둔다.
- 테스트: `python -m unittest discover -s tests -v` (`app_creator/`에서 실행)

## 날짜·시간 표기

`parsing/datetime_parse.py`가 제목에서 날짜·시간을 뽑아 아래 형태로 정규화한다. 모르는 값은 빈 문자열이다.

| 필드 | 형태 | 규칙 |
|---|---|---|
| `match_date` | `2026-12-13` | 연도가 없으면 게시일에서 가장 가까운 해로 정한다(12월 말 글의 "1/3"은 다음 해). 월만 있거나("12월") 해석할 수 없으면 날짜 미정. 날짜가 여러 개 나열되면 가장 앞 날짜. |
| `start_time`, `end_time` | `20:00` | 24시간제. 시간이 하나만 적혀 있으면 시작 시간이고 종료 시간은 비운다. |
| `match_time` | `20:00~23:00` | 화면 표시용. 종료를 모르면 `20:00~`, 시간을 모르면 빈 값(화면에는 "시간 미정"). |
| `time_band` | `저녁` | 시작 시각 기준. 오전: 11시 시작까지(`~11:59`), 낮: 17시 시작까지(`~17:59`), 그 이후는 저녁. 시작 시간을 모르면 빈 값. 구간은 `parsing/config.py`의 `TIME_BANDS`에서만 정의한다. |

- 오전/오후 표기가 없는 `1~5시`는 오후로 본다(`2~4시` → `14:00~16:00`). `6~11시`는 오전, 12시 이후는 적힌 그대로다.
- 뷰어는 이 값을 계산하지 않고 그대로 읽는다. 정렬은 `start_time`, "19시 이후" 필터는 `start_time >= "19:00"` 기준이다.

## 배포 (Streamlit Community Cloud)

1. 이 저장소(`analysis_repo`)를 GitHub에 push
2. https://share.streamlit.io 에서 "New app" → 이 저장소 선택
3. Main file path: `app_creator/goyang_viewer.py`
4. Deploy

> Vercel은 서버리스 구조라 Streamlit(WebSocket 기반 상시 서버)을 지원하지 않아 Streamlit Community Cloud로 배포한다.
