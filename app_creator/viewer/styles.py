"""뷰어 전체 CSS. 내용은 style.css에 있고, 여기서는 st.markdown에 넣을 <style> 블록으로 감싼다."""
from pathlib import Path

_CSS = (Path(__file__).parent / "style.css").read_text(encoding="utf-8")

APP_CSS = f"\n<style>\n{_CSS}</style>\n"
