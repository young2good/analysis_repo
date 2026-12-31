"""kickoff.py(Streamlit 진입 파일)가 쓰는 뷰어 부품 모음.

  - data.py:    posts_temp.json(없으면 샘플)을 읽어 화면용 DataFrame으로 만든다
  - filters.py: 도시·완성도·날짜·장소·의도 필터와 KPI 집계 (순수 pandas, streamlit 없음)
  - render.py:  카드·날짜 헤더·칩·KPI의 HTML 문자열과 상단 안내 문구를 만든다 (streamlit 없음)
  - styles.py:  style.css를 읽어 <style> 블록으로 만든다
  - updater.py: "게시글 새로고침" 버튼이 크롤링·파싱 스크립트를 실행하는 부분

위젯을 그리고 흐름을 잇는 일은 진입 파일이 맡고, 여기서는 계산과 HTML 생성만 한다.
"""
