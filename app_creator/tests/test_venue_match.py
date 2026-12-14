"""parsing/venue.py 장소 매칭 회귀 테스트.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from parsing.venue import (  # noqa: E402
    apply_mapping,
    load_aliases,
    load_venues,
    match_venue,
    region_names,
)

# 매칭 규칙 검증용 작은 사전 (실제 CSV와 독립)
VENUES = {
    "교하체육공원": {"city": "파주시", "sido": "경기도", "gu": ""},
    "파주스타디움보조경기장": {"city": "파주시", "sido": "경기도", "gu": ""},
    "남양주 A구장": {"city": "남양주시", "sido": "경기도", "gu": ""},
    "남양주 B구장": {"city": "남양주시", "sido": "경기도", "gu": ""},
    "탄현체육공원": {"city": "파주시", "sido": "경기도", "gu": ""},
}
ALIAS_MAP = {
    "교하체육공원": "교하체육공원",
    "파주종합운동장": "파주스타디움보조경기장",
    "남양주종합운동장 A구장": "남양주 A구장",
    "남양주종합운동장 B구장": "남양주 B구장",
    "탄현체육공원": "탄현체육공원",
    "탄현": "탄현체육공원",
}
SORTED = sorted(ALIAS_MAP, key=len, reverse=True)
REGIONS = region_names(VENUES)


def match(candidate):
    return match_venue(candidate, SORTED, ALIAS_MAP, VENUES, REGIONS)[0]


class MatchRuleTest(unittest.TestCase):
    def test_alias_inside_candidate_matches(self):
        self.assertEqual(match("파주 탄현체육공원 유료"), "탄현체육공원")

    def test_longest_alias_wins(self):
        # "탄현"과 "탄현체육공원" 둘 다 포함되면 긴 쪽이 우선
        self.assertEqual(match("탄현체육공원"), "탄현체육공원")

    def test_abbreviated_candidate_matches_when_unique(self):
        # 후보 "교하"를 포함하는 alias가 한 장소뿐이면 매칭
        self.assertEqual(match("교하"), "교하체육공원")

    def test_region_name_alone_is_not_a_venue(self):
        # "파주"는 alias "파주종합운동장"에 들어 있지만 지역명이므로 매칭하지 않는다
        self.assertIsNone(match("파주"))
        self.assertIsNone(match("파주시"))

    def test_ambiguous_abbreviation_stays_unmapped(self):
        # "남양주종합운동장"은 A·B 구장에 걸치므로 임의로 고르지 않는다
        self.assertIsNone(match("남양주종합운동장"))

    def test_empty_candidate(self):
        self.assertEqual(match_venue(None, SORTED, ALIAS_MAP, VENUES, REGIONS), (None,) * 4)

    def test_region_names_include_stem_and_full(self):
        self.assertIn("파주", REGIONS)
        self.assertIn("파주시", REGIONS)
        self.assertIn("경기", REGIONS)


class RealDataTest(unittest.TestCase):
    def test_csv_loads_and_validates(self):
        venues = load_venues()
        aliases = load_aliases(venues)
        self.assertTrue(venues)
        self.assertTrue(aliases)

    def test_region_only_title_is_unmapped(self):
        posts = apply_mapping([{"title": "12/6 파주 초청합니다"}])
        self.assertIsNone(posts[0]["std_name"])

    def test_venue_title_is_mapped(self):
        posts = apply_mapping([{"title": "12. 27(일) 파주 탄현체육공원 초청합니다."}])
        self.assertEqual(posts[0]["std_name"], "탄현체육공원 인조잔디축구장")
        self.assertEqual(posts[0]["city"], "파주시")


if __name__ == "__main__":
    unittest.main()
