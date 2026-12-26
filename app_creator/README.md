# KICKOFF

수도권(서울·경기·인천) 축구 매칭·양도·초청 경기 게시글을 모아 보여주는 Streamlit 앱. "이번 주 축구, 어디서 할까? 누구랑 할까?"에 답하는 것이 목표다.

데이터 파이프라인: `crawl_posts.py`(크롤링) → `parse_posts.py`(파싱) → `posts_temp.json` → `kickoff.py`(뷰어)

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
streamlit run app_creator/kickoff.py
```

## 폴더 구조

```
app_creator/
├─ crawl_posts.py       크롤링 실행 → posts_raw.json
├─ parse_posts.py       파싱 실행 → posts_temp.json
├─ kickoff.py           Streamlit 뷰어 (진입 파일: 위젯을 그리고 흐름을 잇는다)
├─ viewer/              뷰어 부품: data(읽기)·filters(필터·KPI)·render(HTML)·style.css·updater(업데이트 실행)
├─ posts_sample.json    데이터 포맷 예시 (추적)
├─ crawlers/            카페 크롤러와 게시판 목록 (boards.py)
├─ parsing/             장소·날짜·시간·의도 파싱, 장소 사전(data/), 글 필드 계약(schema.py)
├─ tests/               단위 테스트 (뷰어 화면 스모크 테스트 포함)
└─ archive/             보관용 옛 폴더·파일 (작업 대상 아님, archive/README.md 참고)
```

## 글 필드 (출력 스키마)

`posts_temp.json`의 글 한 건은 아래 23개 필드를 모두 가진다. 목록의 기준은 `parsing/schema.py`의 `POST_FIELDS`이고, 뷰어는 이 필드를 계산 없이 그대로 읽는다. "없음"은 JSON `null`, "빈 값"은 빈 문자열이다.

| 묶음 | 필드 | 값 |
|---|---|---|
| 크롤링 | `source` `cafe` `board_id` `board` | 수집처(`daum_cafe`/`naver_cafe`), 카페 식별자, 게시판 id·이름 |
| | `dataid` `url` | 게시판 안의 글 번호(문자열), 글 주소 |
| | `title` | 제목. HTML 엔티티를 푼 값이다(원문은 `posts_raw.json`) |
| | `created` | 작성일 `YYYY-MM-DD`. 읽지 못하면 없음 |
| 장소 | `venue_candidate` | 제목에서 뽑은 장소 후보. 없으면 없음 |
| | `std_name` `city` `sido` `gu` | 표준 장소명·도시·시도·구. 매핑 안 되면 없음(`gu`는 서울·인천만 값이 있다) |
| 날짜·시간 | `match_date` `start_time` `end_time` `match_time` `time_band` | 아래 "날짜·시간 표기" 참고. 모르면 빈 값 |
| 의도 | `intent` `is_closed` | 아래 "글 의도와 마감" 참고 |
| 재게시 | `repost_of` `reposts` `repost_count` | 아래 "재게시 묶기" 참고 |

- 필드를 더하거나 바꿀 때는 `schema.py` → 파싱 코드 → `posts_sample.json`(`parse_posts.py` 결과로 다시 생성) 순서로 맞춘다. `tests/test_schema.py`가 `enrich()` 출력과 `posts_sample.json`이 `schema.py`와 어긋나면 실패한다.
- `parse_posts.py`는 값의 타입이 정의와 다르면 경고를 출력하고 저장은 계속한다.
- 뷰어는 필드가 빠진 옛 형식의 `posts_temp.json`을 읽으면 어떤 필드가 없는지 알려 주고 멈춘다. "데이터 업데이트"를 누르거나 `python parse_posts.py`를 다시 실행하면 된다.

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
- **현재는 테스트용으로 게시판당 1페이지(최신 20글)만 수집한다.** 운영값(40페이지, 전체 수집에 약 4분)은 `crawl_posts.py`의 `MAX_PAGES`와 `viewer/updater.py`의 `crawl_pages()`에 주석으로 남아 있다. 운영 전환 시 두 곳을 함께 되돌린다.
- 테스트: `python -m unittest discover -s tests -v` (`app_creator/`에서 실행, 네트워크 없이 실행된다. 뷰어 스모크 테스트는 streamlit이 설치된 환경에서만 돈다)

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
- 제목에 `저녁`·`야간`·`밤`·`심야`가 있으면 `1~11시`를 오후로 본다(`저녁 9-11시` → `21:00~23:00`). `새벽`·`아침`이 있으면 위의 "1~5시는 오후" 추정을 하지 않는다. 두 종류가 함께 있으면 어느 쪽인지 알 수 없으므로 기본 규칙을 따른다. 제목에 직접 쓴 `오전`/`오후`가 항상 우선한다. 단어 목록은 `parsing/config.py`의 `EVENING_WORDS`·`MORNING_WORDS`.
- 표기가 흔들려도 읽는다: `19:00:-21:00`(시각 뒤 콜론), `08 : 00 ~ 11 : 00`(콜론 주변 공백), `초안산12-14`·`20-22의정부직동구장`(한글에 붙은 두 자리 범위). 범위 뒤에 `일 월 명 세` 같은 단위가 붙거나(`12-14일`, `20-22명`) 영문·숫자·날짜 기호에 붙은 숫자(`010-1234`, `A12-14`)는 시간으로 보지 않는다.
- 글자마다 띄어 쓴 제목(`2 0 2 6 년 …`)은 읽지 않고 시간 미정으로 둔다(2026-12 기준 3건).
- 뷰어는 이 값을 계산하지 않고 그대로 읽는다. 정렬은 `start_time`, "19시 이후" 필터는 `start_time >= "19:00"` 기준이다.
- 제목에 남은 HTML 엔티티(`&lt;`, `&#128311;`)는 파싱 첫 단계에서 풀어 일반 문자로 바꾼다. 원문은 `posts_raw.json`에 그대로 있다.

## 글 의도와 마감

`parsing/intent.py`가 제목(과 게시판 이름)으로 `intent`를 정한다. 아래 순서에서 먼저 걸린 것이 이긴다.

| 순서 | 단서 | `intent` |
|---|---|---|
| 1 | 제목에 `양도` | 양도 |
| 2 | 초청 요청 표현(`초청해주세요` 등) | 초청원함 |
| 3 | 상대 구인 표현(`초청합니다`, `구합니다` 등) | 상대구함 |
| 4 | 제목에 `상대O/X/ㅇ/있음/없음` 표기(`(상대O)`, `상대팀 없음`) | 양도 |
| 5 | 위에 안 걸렸고 게시판 이름에 `양도`가 있음 | 양도 |
| 6 | 그 외 | 기타 |

- 4·5번은 제목에 분명한 신호(1~3번)가 없을 때만 쓰는 보조 단서다. 양도 게시판에 올라온 "상대팀 구합니다"는 3번이 먼저 걸려 상대구함으로 남는다.
- 양도 게시판 판별은 이름의 `양도` 포함 여부다. 새 양도 게시판은 `boards.py`에 이름만 맞춰 추가하면 코드 수정 없이 적용된다.
- 마감(`[마감]`, `(완료)`)은 의도와 별개의 `is_closed` 플래그다.

## 재게시 묶기

같은 팀이 같은 경기를 날마다 다시 올리는 글을 `parsing/repost.py`가 묶는다. 뷰어는 결과만 읽는다.

- 묶는 키: 장소(`std_name`, 없으면 `공원·구장·운동장` 같은 장소성 단어가 있는 장소 후보) + 경기 날짜 + 경기 시간 + 의도. 장소·날짜·시간 중 하나라도 비면 키를 만들지 않고 묶지 않는다.
- 대표 글: 묶음에서 `created`가 가장 최근인 글. 같은 날이면 `dataid` 숫자가 큰 글이다. 다음 카페(14만대)와 네이버 카페(260만대)의 `dataid` 크기가 달라, 같은 날 두 카페에 올라온 경우 네이버가 대표가 된다(현재 동작).
- 글은 하나도 지우지 않고 필드만 붙인다. 뷰어의 "재게시 글 접기"가 이 필드로 접거나 펼친다. 이 필드가 없는 옛 `posts_temp.json`은 뷰어가 읽지 않고 다시 만들라고 안내한다(위 "글 필드 (출력 스키마)" 참고).

| 필드 | 대표 글 | 접히는 글 | 해당 없음 |
|---|---|---|---|
| `repost_count` | 접히는 글 수 | `0` | `0` |
| `reposts` | `[{created, url, source}]` 최신순 | `[]` | `[]` |
| `repost_of` | `""` | 대표 글의 `url` | `""` |

- 같은 제목인데 장소·날짜·시간이 비어 못 묶이는 글은 아직 묶지 않는다(2026-12 기준 165묶음·312건). 구장 매핑이 좋아진 뒤 제목 기반 보조 키를 검토한다.

## 배포 (Streamlit Community Cloud)

1. 이 저장소(`analysis_repo`)를 GitHub에 push
2. https://share.streamlit.io 에서 "New app" → 이 저장소 선택
3. Main file path: `app_creator/kickoff.py`
4. Deploy

> Vercel은 서버리스 구조라 Streamlit(WebSocket 기반 상시 서버)을 지원하지 않아 Streamlit Community Cloud로 배포한다.
