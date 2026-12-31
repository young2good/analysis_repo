"""크롤링 결과 점검: 출처별 글 수를 세어 요약을 남기고, 한 출처라도 0건이면 실패한다.

다음(daum) 크롤러는 카페가 접근을 막아도 오류를 내지 않고 '목록 파싱 실패'만 찍은 채 0건으로 끝난다.
그래서 종료 코드만으로는 막힘을 알 수 없고, 결과 파일을 직접 세어 봐야 한다.

사용: python check_crawl.py <posts_raw.json> [crawl.log]
요약은 GitHub Actions의 작업 요약($GITHUB_STEP_SUMMARY)에 쓰고, 없으면 화면에 찍는다.
"""
import json
import os
import sys
from collections import Counter

EXPECTED_SOURCES = ("daum_cafe", "naver_cafe")
PARSE_FAIL_MARK = "목록 파싱 실패"
SOURCE_FAIL_MARK = "수집 실패"   # crawl_posts.py --keep-going가 출처 하나가 실패했을 때 남기는 줄


def summarize(posts, log_text="", expected=EXPECTED_SOURCES):
    """글 목록과 크롤링 로그에서 요약을 만든다. problems가 비어 있어야 통과다."""
    by_source = Counter(p.get("source", "?") for p in posts)
    boards = {(p.get("source", "?"), p.get("board", "?")) for p in posts}
    return {
        "total": len(posts),
        "by_source": dict(by_source),
        "boards_with_posts": len(boards),
        "parse_failures": log_text.count(PARSE_FAIL_MARK),
        "source_failures": [line.strip() for line in log_text.splitlines() if SOURCE_FAIL_MARK in line],
        "problems": [f"{source}: 수집된 글이 0건" for source in expected if by_source.get(source, 0) == 0],
    }


def render(result) -> str:
    """사람이 읽는 마크다운 요약."""
    lines = ["## 크롤링 결과", "", "| 출처 | 글 수 |", "| --- | ---: |"]
    for source, count in sorted(result["by_source"].items()):
        lines.append(f"| {source} | {count:,} |")
    lines += [
        "",
        f"- 전체 {result['total']:,}건, 글이 있는 게시판 {result['boards_with_posts']}개",
        f"- 목록 파싱 실패 표시: {result['parse_failures']}건",
    ]
    if result["problems"]:
        lines += ["", "**실패**: " + ", ".join(result["problems"])]
        if result["source_failures"]:
            lines += ["", "크롤러가 남긴 실패 원인:"] + [f"- `{line}`" for line in result["source_failures"]]
        lines += ["", "카페가 이 실행 환경의 접근을 막았을 수 있습니다."]
    else:
        lines += ["", "모든 출처에서 글을 받았습니다."]
    return "\n".join(lines) + "\n"


def main(argv):
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8") as f:
        posts = json.load(f)
    log_text = ""
    if len(argv) > 2:
        with open(argv[2], encoding="utf-8") as f:
            log_text = f.read()
    result = summarize(posts, log_text)
    text = render(result)
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as f:
            f.write(text)
    print(text)
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
