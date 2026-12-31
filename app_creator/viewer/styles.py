"""뷰어 전체 CSS. 내용은 style.css에 있고, 여기서는 st.markdown에 넣을 <style> 블록으로 감싼다.

출처 로고(assets/<이름>.png)는 CSS 배경(.src-<이름>)으로 한 번만 넣는다. 카드마다 <img>에 base64를 실으면
카드 수백 장 곳곳에 같은 그림이 되풀이되어 페이지가 무거워지기 때문이다."""
import base64
from pathlib import Path

_HERE = Path(__file__).parent
_CSS = (_HERE / "style.css").read_text(encoding="utf-8")


def logo_css() -> str:
    """assets 폴더의 PNG마다 `.src-<파일 이름> { background-image: url(data:…) }` 한 줄. 파일을 넣으면 규칙이 생긴다."""
    rules = []
    for path in sorted((_HERE / "assets").glob("*.png")):
        data = base64.b64encode(path.read_bytes()).decode("ascii")
        rules.append(f".src-{path.stem} {{ background-image: url(data:image/png;base64,{data}); }}\n")
    return "".join(rules)


APP_CSS = f"\n<style>\n{_CSS}{logo_css()}</style>\n"
