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

## 배포 (Streamlit Community Cloud)

1. 이 저장소(`analysis_repo`)를 GitHub에 push
2. https://share.streamlit.io 에서 "New app" → 이 저장소 선택
3. Main file path: `app_creator/goyang_viewer.py`
4. Deploy

> Vercel은 서버리스 구조라 Streamlit(WebSocket 기반 상시 서버)을 지원하지 않아 Streamlit Community Cloud로 배포한다.
