"""게시글 출력 필드 계약(parsing/schema.py) 테스트.

enrich() 출력과 저장소에 추적되는 posts_sample.json이 POST_FIELDS와 어긋나면 실패한다.
필드를 바꿀 때는 schema.py → enrich() → posts_sample.json(parse_posts 결과로 다시 생성) 순서로 맞춘다.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import json
import sys
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))

import parsing  # noqa: E402
from parsing.schema import FIELD_NAMES, POST_FIELDS, missing_fields, type_problems  # noqa: E402

CRAWL_FIELDS = ("source", "cafe", "board_id", "board", "dataid", "title", "created", "url")


def crawled(title, dataid="1", created="2026-12-10", board="서울북부 주말축구"):
    """크롤러가 내놓는 모양의 글 한 건."""
    return {
        "source": "daum_cafe", "cafe": "skfootball", "board_id": "IxV1", "board": board,
        "dataid": dataid, "title": title, "created": created,
        "url": f"https://cafe.daum.net/skfootball/IxV1/{dataid}",
    }


class SchemaDefinitionTest(unittest.TestCase):
    def test_field_names_are_unique_and_cover_crawl_fields(self):
        self.assertEqual(len(FIELD_NAMES), len(set(FIELD_NAMES)))
        self.assertEqual(len(POST_FIELDS), 28)
        for name in CRAWL_FIELDS:
            self.assertIn(name, FIELD_NAMES)


class EnrichOutputTest(unittest.TestCase):
    def setUp(self):
        self.posts = parsing.enrich([
            # 장소 매핑·시간·마감까지 다 채워지는 글
            crawled("12/26(토)🔷20~22시🔶용마폭포공원축구장 매치 초청합니다. [마감]", dataid="10"),
            # 같은 경기를 다시 올린 글 → 위 글과 묶여 reposts·repost_of가 채워진다
            crawled("12/26(토)🔷20~22시🔶용마폭포공원축구장 매치 초청합니다. [마감]", dataid="11", created="2026-12-11"),
            # 장소·날짜·시간을 하나도 모르는 글 → None과 빈 문자열이 들어가는 쪽
            crawled("같이 뛰실 분", dataid="12"),
            # 같은 자리인데 제목에 의도 단서가 없는 최신 글(기타) → 카드가 되고 위의 두 글이 비슷한 경기로 접힌다
            crawled("12/26(토)🔷20~22시🔶용마폭포공원축구장", dataid="13", created="2026-12-12"),
        ])

    def test_enrich_output_has_exactly_the_schema_fields(self):
        for p in self.posts:
            self.assertEqual(set(p), set(FIELD_NAMES))

    def test_enrich_output_types_match_the_schema(self):
        self.assertEqual(type_problems(self.posts), [])

    def test_fixture_covers_repost_and_unmapped_cases(self):
        # 위 검증이 형식만 맞는 빈 값으로 통과하지 않도록, 값이 실제로 채워진 글과 비어 있는 글이 모두 있음을 확인한다
        rep = next(p for p in self.posts if p["repost_count"])
        self.assertEqual(len(rep["reposts"]), 1)
        self.assertTrue(any(p["repost_of"] for p in self.posts))
        self.assertTrue(rep["is_closed"])
        self.assertIsNotNone(rep["std_name"])
        unmapped = self.posts[2]
        self.assertIsNone(unmapped["std_name"])
        self.assertEqual(unmapped["match_date"], "")

    def test_a_post_with_several_dates_gives_one_schema_complete_item_per_date(self):
        items = parsing.enrich([crawled("12/13, 12/20 일요일 20~22시 용마폭포공원축구장 초청합니다", dataid="20")])
        self.assertEqual([i["match_date"] for i in items], ["2026-12-13", "2026-12-20"])
        for item in items:
            self.assertEqual(set(item), set(FIELD_NAMES))
        self.assertEqual(type_problems(items), [])
        self.assertEqual([(i["date_index"], i["date_count"]) for i in items], [(0, 2), (1, 2)])

    def test_fixture_covers_the_similar_match_case(self):
        card = self.posts[3]
        self.assertEqual(card["intent"], "기타")
        self.assertEqual(card["similar_count"], 2)
        self.assertEqual(len(card["similars"]), 2)  # 접힌 쪽 묶음의 대표 글과 그 재게시
        self.assertEqual(set(card["similars"][0]), {"created", "url", "source", "title", "intent"})
        self.assertEqual(card["similars"][0]["intent"], "상대구함")
        self.assertEqual(self.posts[1]["similar_of"], card["url"])
        self.assertEqual(self.posts[0]["similar_of"], "")  # 재게시 글은 repost_of로 따라서 숨겨지고 직접 가리키지 않는다


class SampleJsonTest(unittest.TestCase):
    """posts_sample.json은 처음 clone한 사람이 보는 데이터이자 필드 포맷의 예시다."""

    @classmethod
    def setUpClass(cls):
        with open(APP_DIR / "posts_sample.json", encoding="utf-8") as f:
            cls.sample = json.load(f)

    def test_sample_is_not_empty(self):
        self.assertTrue(self.sample)

    def test_every_sample_post_has_exactly_the_schema_fields(self):
        for i, p in enumerate(self.sample):
            self.assertEqual(set(p), set(FIELD_NAMES), f"{i}번째 글")

    def test_sample_types_match_the_schema(self):
        self.assertEqual(type_problems(self.sample), [])


class ValidationHelpersTest(unittest.TestCase):
    def setUp(self):
        self.full = parsing.enrich([crawled("12/26(토) 20~22시 용마폭포공원축구장 초청합니다")])[0]

    def test_missing_fields_is_empty_for_a_complete_file(self):
        self.assertEqual(missing_fields([self.full, dict(self.full)]), [])

    def test_missing_fields_names_fields_an_old_format_file_lacks(self):
        old = {k: v for k, v in self.full.items() if k not in ("repost_of", "reposts", "repost_count", "time_band")}
        self.assertEqual(missing_fields([old]), ["time_band", "repost_of", "reposts", "repost_count"])

    def test_missing_fields_reports_a_field_absent_from_any_single_post(self):
        partial = {k: v for k, v in self.full.items() if k != "intent"}
        self.assertEqual(missing_fields([self.full, partial]), ["intent"])

    def test_missing_fields_ignores_extra_fields_and_empty_input(self):
        self.assertEqual(missing_fields([{**self.full, "extra": 1}]), [])
        self.assertEqual(missing_fields([]), [])

    def test_type_problems_reports_wrong_types(self):
        bad = {**self.full, "is_closed": "False", "repost_count": True, "dataid": 123}
        text = "\n".join(type_problems([bad]))
        for name in ("is_closed", "repost_count", "dataid"):
            self.assertIn(name, text)

    def test_type_problems_allows_none_only_where_the_schema_does(self):
        self.assertEqual(type_problems([{**self.full, "std_name": None, "created": None}]), [])
        self.assertIn("title", "\n".join(type_problems([{**self.full, "title": None}])))

    def test_type_problems_skips_missing_fields_and_respects_limit(self):
        self.assertEqual(type_problems([{"title": "x"}]), [])
        many = [{**self.full, "is_closed": 1, "repost_count": "0"} for _ in range(30)]
        self.assertEqual(len(type_problems(many, limit=5)), 5)


if __name__ == "__main__":
    unittest.main()
