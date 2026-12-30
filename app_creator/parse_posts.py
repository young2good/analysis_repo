"""posts_raw.json을 읽어 파싱을 적용하고 posts_temp.json으로 저장한다.

python parse_posts.py

크롤링 없이 파싱만 다시 수행하므로, parsing/ 모듈(장소 매핑·날짜·시간·의도 분류·재게시 묶기)을
수정한 뒤 빠르게 재실행할 수 있다. 크롤링은 crawl_posts.py에서 수행한다.
"""
import json
from collections import Counter
from pathlib import Path

import parsing
from parsing.schema import type_problems

BASE_DIR = Path(__file__).resolve().parent
RAW_JSON = BASE_DIR / "posts_raw.json"
OUTPUT_JSON = BASE_DIR / "posts_temp.json"


def main():
    with open(RAW_JSON, encoding="utf-8") as f:
        posts = json.load(f)

    posts = parsing.enrich(posts)

    # 글의 필드 계약은 parsing/schema.py다. 어긋나도 갱신이 막히지 않게 저장은 계속하고 알리기만 한다.
    # 필드 목록이 어긋나는지는 tests/test_schema.py가 잡는다.
    problems = type_problems(posts, limit=5)
    if problems:
        print("경고: 필드 값의 타입이 parsing/schema.py 정의와 다릅니다 (저장은 계속합니다):")
        for line in problems:
            print("  ", line)

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(posts, f, ensure_ascii=False, indent=2)

    goyang = sum(1 for p in posts if p["city"] == "고양시")
    unmapped = sum(1 for p in posts if not p["std_name"])
    closed = sum(1 for p in posts if p["is_closed"])
    intents = Counter(p["intent"] for p in posts)
    folded = sum(1 for p in posts if p["repost_of"])
    repost_groups = sum(1 for p in posts if p["repost_count"])
    similar_cards = sum(1 for p in posts if p["similar_count"])
    similar_folded = sum(p["similar_count"] for p in posts)
    multi_posts = sum(1 for p in posts if p["date_index"] == 0 and p["date_count"] > 1)
    extra_items = sum(1 for p in posts if p["date_index"] > 0)

    print(f"saved: {OUTPUT_JSON}")
    print(f"total: {len(posts)} / 고양시: {goyang} / 미매핑: {unmapped} / 마감: {closed}")
    print(f"글 {len(posts) - extra_items}건 중 날짜가 여러 개인 글 {multi_posts}건이 날짜마다 나뉘어 {extra_items}건이 더 생김")
    print(f"재게시: {repost_groups}개 그룹에서 {folded}건이 대표 글 밑으로 접힘")
    print(f"비슷한 경기: {similar_cards}개 카드 밑에 {similar_folded}건이 접힘(그 글의 재게시 포함)")
    print("의도 분류:", dict(intents))


if __name__ == "__main__":
    main()
