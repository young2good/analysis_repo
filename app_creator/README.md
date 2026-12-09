# 고양 매치 뷰어

고양시 축구 매칭·양도·초청 경기 게시글을 모아 보여주는 Streamlit 앱.

데이터 파이프라인: `crawl_posts.py`(크롤링) → `parse_posts.py`(파싱) → `posts_temp.json` → `goyang_viewer.py`(뷰어)

## 로컬 실행

저장소 루트(`analysis_repo`)에서 실행한다. 의존성은 루트의 `requirements.txt`를 사용한다.

```
pip install -r requirements.txt
streamlit run app_creator/goyang_viewer.py
```

## 배포 (Streamlit Community Cloud)

1. 이 저장소(`analysis_repo`)를 GitHub에 push
2. https://share.streamlit.io 에서 "New app" → 이 저장소 선택
3. Main file path: `app_creator/goyang_viewer.py`
4. Deploy

> Vercel은 서버리스 구조라 Streamlit(WebSocket 기반 상시 서버)을 지원하지 않아 Streamlit Community Cloud로 배포한다.
