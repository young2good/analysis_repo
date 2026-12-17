# archive — 보관용 (더 이상 작업하지 않음)

"상대팀 구함" 앱을 만들기 전후에 쓰던 옛 폴더·파일을 모아 둔 곳이다. 지금의 크롤링·파싱·뷰어(`crawlers/`, `parsing/`, `crawl_posts.py`, `parse_posts.py`, `goyang_viewer.py`)는 이 폴더를 참조하지 않고, 이 폴더의 코드는 수정하지 않는다. 이동만 했고 파일 내용과 스크립트 안의 경로는 고치지 않았다(옛 스크립트들은 자기 폴더 기준 경로를 써서 그대로는 실행되지 않을 수 있다).

| 항목 | 만든 시기 | 무엇이었나 |
|---|---|---|
| `crawling first/` | 2026-05 말 | 카페 게시판 크롤링을 처음 시도한 노트북 3개 |
| `data/` | 2026-05 | 선수별 쿼터 포지션을 날짜별로 기록한 json 6개. 옛 선수 평가·출석 앱이 읽고 쓰던 데이터 |
| `deprecated/` | 2026-05 말 ~ 07 | `0[deprecated]*.py`: 옛 선수 평가·출석·표시 앱(Streamlit·tkinter). `cafe_viewer/`: 크롤링을 내장했던 옛 카페 게시판 뷰어와 일회성 저장 스크립트(파일 머리에 `[DEPRECATED]` 표시, 지금은 `goyang_viewer.py`·`crawlers/`가 대신함) |
| `draft app/` | 2026-05 말 | 출석부 tkinter 앱과 표시 페이지 초안 |
| `formation.png` | 2026-05 | `draft app/[app] attendance_sheet.py`가 쓰던 포메이션 이미지 |
| `posts.json` | 2026-05 말 | 파싱 결과 샘플 256건(`city, created, dataid, std_name, title, venue_candidate`). 지금의 `posts_sample.json`과는 다른 옛 포맷 |
| `region_analysis/` | 2026-05 말 ~ 06 | 게시판·지역별 글 수 분석: 노트북, Streamlit 앱(`app.py`), 가설 검정(`analyze_hypothesis.py`), 차트, 크롤링(`crawl_boards.py`)과 그 데이터(parquet·json) |
| `venue_dimension/` | 2026-06 ~ 12 | 장소 사전을 처음 만든 5단계 스크립트(`step1_crawl.py` → `step5_build_dimension.py`), 새 장소 수집 스크립트, 손으로 검수한 엑셀(`venues_manual_review*.xlsx`, `venue_dimension.xlsx`, `alias_mapping.xlsx` 등). 지금 장소 사전은 `parsing/data/venues.csv`·`aliases.csv`(CSV)로 관리한다 |

## 이 폴더가 로컬에서 안 보이는 이유

GitHub의 master에는 이 폴더가 그대로 있고, 작업하는 PC에서는 `git sparse-checkout`으로 가려 둘 수 있다(파일이 로컬에서 사라지고 `git status`에는 삭제로 뜨지 않는다).

```
# 숨기기 (저장소 루트에서)
git sparse-checkout set --no-cone '/*' '!/app_creator/archive/'

# 다시 보기
git sparse-checkout disable
```

이 설정은 저장소 복사본마다 따로 적용된다. 새로 clone하면 `archive/`가 그대로 내려온다.
