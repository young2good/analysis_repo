# 고양 매치 뷰어

고양시 축구 매칭·양도·초청 경기 게시글을 모아 보여주는 Streamlit 앱.

데이터 파이프라인: `crawl_posts.py`(크롤링) → `parse_posts.py`(파싱) → `posts_temp.json` → `goyang_viewer.py`(뷰어)

## 로컬 실행

저장소 루트(`analysis_repo`)에서 실행한다. 의존성은 루트의 `requirements.txt`를 사용한다.

```
pip install -r requirements.txt
streamlit run app_creator/goyang_viewer.py
```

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
- 테스트: `python -m unittest discover -s tests -v` (이 폴더에서 실행)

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
