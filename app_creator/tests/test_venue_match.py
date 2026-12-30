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
    extract_venue_candidate,
    load_aliases,
    load_venues,
    match_numbered,
    match_venue,
    numbered_aliases,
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


# 구장 번호로 나뉘는 장소 검증용 작은 사전: 1구장·2구장·번호 없는 총칭 장소
NUM_VENUES = {
    "뚝섬1": {"city": "서울특별시", "sido": "서울특별시", "gu": "광진구"},
    "뚝섬2": {"city": "서울특별시", "sido": "서울특별시", "gu": "광진구"},
    "뚝섬": {"city": "서울특별시", "sido": "서울특별시", "gu": "광진구"},
}
NUM_ALIASES = {
    "뚝섬한강공원1구장": "뚝섬1",
    "뚝섬한강공원2구장": "뚝섬2",
    "뚝섬한강공원": "뚝섬",
}
NUMBERED = numbered_aliases(NUM_ALIASES)
NUM_SORTED = sorted(NUM_ALIASES, key=len, reverse=True)
NUM_REGIONS = region_names(NUM_VENUES)


def map_numbered(title):
    """apply_mapping과 같은 순서(번호 alias 먼저, 없으면 후보 매칭)로 표준명을 구한다."""
    std = match_numbered(title, NUMBERED, NUM_ALIASES)
    if std:
        return std
    candidate = extract_venue_candidate(title)
    return match_venue(candidate, NUM_SORTED, NUM_ALIASES, NUM_VENUES, NUM_REGIONS)[0]


class NumberedAliasTest(unittest.TestCase):
    def test_only_aliases_with_digits_are_numbered(self):
        self.assertEqual(set(NUMBERED), {"뚝섬한강공원1구장", "뚝섬한강공원2구장"})

    def test_number_picks_the_field(self):
        self.assertEqual(map_numbered("12/20(일) 09-11시 광진구 뚝섬한강공원1구장 초청"), "뚝섬1")
        self.assertEqual(map_numbered("12/20(일) 09-11시 광진구 뚝섬한강공원2구장 초청"), "뚝섬2")

    def test_spaces_in_title_do_not_matter(self):
        self.assertEqual(map_numbered("12/20(일) 뚝섬 한강공원 2 구장 초청"), "뚝섬2")
        self.assertEqual(map_numbered("12/20(일) 뚝섬한강공원 2구장 초청"), "뚝섬2")

    def test_no_number_falls_back_to_generic_venue(self):
        self.assertEqual(map_numbered("12/20(일) 광진구 뚝섬한강공원 인조잔디구장 초청"), "뚝섬")

    def test_longer_number_is_not_a_false_match(self):
        # "11구장"은 1구장이 아니다
        self.assertIsNone(match_numbered("뚝섬한강공원11구장", NUMBERED, NUM_ALIASES))

    def test_no_numbered_aliases_or_empty_title(self):
        self.assertIsNone(match_numbered("뚝섬한강공원1구장", [], NUM_ALIASES))
        self.assertIsNone(match_numbered(None, NUMBERED, NUM_ALIASES))


class RealDataTest(unittest.TestCase):
    def test_csv_loads_and_validates(self):
        venues = load_venues()
        aliases = load_aliases(venues)
        self.assertTrue(venues)
        self.assertTrue(aliases)

    def test_gu_is_a_gu_or_gun_not_a_dong(self):
        # 구가 없는 시는 gu를 비운다. 동·읍·면 값이 들어가면 시군구 필터가 갈라진다.
        for std, v in load_venues().items():
            if v["gu"]:
                self.assertTrue(v["gu"].endswith(("구", "군")), f"{std}: gu={v['gu']!r}")

    def test_numbered_field_and_generic_venue(self):
        def std(title):
            return apply_mapping([{"title": title}])[0]["std_name"]

        self.assertEqual(std("12월13일(일) 18-20시 영롱이갈대1구장"), "영롱이갈대1구장")
        self.assertEqual(std("12월 12일 12-14시 영롱이 갈대 1구장 매치 초청"), "영롱이갈대1구장")
        self.assertEqual(std("12월13일(일) 18-20시 영롱이갈대2구장"), "양평누리체육공원제2축구장")
        self.assertEqual(std("12/13(일) 20시22시 영롱이갈대구장"), "영롱이갈대구장")
        self.assertEqual(std("12/20(일) 09:00 ~11:00 광진구 뚝섬한강공원 인조잔디구장"), "뚝섬한강공원축구장")
        self.assertEqual(std("12/20(일) 뚝섬한강공원2구장 매칭"), "뚝섬한강공원축구장2")
        # 기존 장소는 그대로: 양평누리 1구장·번호 없음은 제1축구장
        self.assertEqual(std("12월 27일(일) 오전 6시 영등포 양평누리체육공원 1구장"), "양평누리체육공원제1축구장")

    def test_batch3_numbered_and_lettered_fields_are_told_apart(self):
        def std(title):
            return apply_mapping([{"title": title}])[0]["std_name"]

        # 숫자로 나뉘는 장소: 번호가 있으면 그 구장, 없으면 총칭 장소
        self.assertEqual(std("12/12(토) 10-12 살곶이2구장 초청합니다!"), "살곶이체육공원축구장2")
        self.assertEqual(std("12월 20일(일) / 18-20시 / 성동구 살곶이체육공원 1구장"), "살곶이체육공원축구장1")
        self.assertEqual(std("12/19 (토) 18~20시 살곶이 축구장 초청합니다"), "살곶이체육공원축구장")
        self.assertEqual(std("12월 27일(일) 해누리1구장 14-16시 초청합니다"), "양천해누리체육공원축구장1")
        self.assertEqual(std("2026.12.13(일) / 16:00~18:00 / 해누리 체육공원 1축구장 풀코트 매칭 초청드립니다."),
                         "양천해누리체육공원축구장1")
        self.assertEqual(std("12월 12일 토요일 8-10시 해누리 인조잔디구장(매칭완료)"), "양천해누리체육공원축구장")
        # 알파벳으로 나뉘는 장소
        self.assertEqual(std("12/12 토요일 18~20시 용인 기흥레스피아A 초청합니다!"), "기흥레스피아 축구장(A구장)")
        self.assertEqual(std("12월 13일 일요일 18~20 기흥레스피아b구장 초청드립니다"), "기흥레스피아 축구장(B구장)")
        self.assertEqual(std("12월 18일 금요일 기흥레스피아 20~22시 매치 초청드립니다."), "기흥레스피아호수공원축구장")
        # 번호가 든 장소명도 찾는다
        self.assertEqual(std("12/19(토) 10-12, 송도문화4 축구장 초청합니다"), "글로벌파크(문화4지구) 축구장")

    def test_batch3_similar_names_are_not_mixed_up(self):
        def std(title):
            return apply_mapping([{"title": title}])[0]["std_name"]

        # 고척중학교·고척근린공원은 고척스카이돔과 다른 장소이고 아직 사전에 없다
        self.assertEqual(std("12/20(일) 20-22시 고척스카이돔 축구장 초청합니다."), "고척스카이돔축구장")
        self.assertIsNone(std("12/19(토) 오전 8-10시 고척중학교 9 vs 9 매치 초청 드립니다."))
        self.assertIsNone(std("12/20(일) 13-15시 고척근린공원 매칭 초청드립니다."))
        # 기흥레스피아와 모현레스피아는 다른 장소
        self.assertIsNone(std("12/19(토) 10-12시 모현레스피아 초청합니다"))

    def test_batch4_alias_only_and_single_venue_cases(self):
        def venue(title):
            p = apply_mapping([{"title": title}])[0]
            return p["std_name"], p["gu"]

        # 은평구민체육센터는 이미 있던 은평구립축구장의 다른 이름이라 새 장소를 만들지 않는다
        self.assertEqual(venue("12/19(토) 08~10시 은평구민체육센터 초청이요"), ("은평구립축구장", "은평구"))
        # 수원월드컵: 보조경기장과 제1인조잔디구장은 다른 장소. 둘 다 안 밝힌 "수원월드컵경기장"만으로는 고르지 않는다
        for title in ("12/12 토 06-09 수원월드컵2구장 초청합니다",
                      "12/20 (일) 수원월드컵보조경기장 1구장(아래) 19:30 ~ 22:30 저녁 매칭팀 초청합니다",
                      "12/19(토) 오전 09시 ~ 12시 수원월드컵경기장 보조2경기장 양도합니다."):
            self.assertEqual(venue(title)[0], "수원월드컵경기장보조경기장")
        self.assertEqual(venue("2026.12.20.(일)/9-12시/수원월드컵경기장 인조1구장")[0], "수원월드컵경기장제1인조잔디구장")
        self.assertIsNone(venue("12/20(일) 수원월드컵경기장 초청합니다")[0])
        # 같은 "월드컵보조"라도 수원이라고 쓰면 수원, 아니면 서울 상암
        self.assertEqual(venue("12/14 월 월드컵보조 20-22 무료초청합니다")[0], "서울월드컵경기장보조경기장")
        # 숫자가 든 장소명, 띄어쓴 표기
        self.assertEqual(venue("12/4 금 동학산 11호  20-22시 매치 초청드립니다")[0], "동학산11호 축구장")
        self.assertEqual(venue("종로구 서울 경신 고등학교 매칭 팀구합니다")[0], "경신고등학교")
        self.assertEqual(venue("12/19(토) 09:00-11:00 군포 시민체육광장 매치 초청드립니다")[0], "군포도시공사 시민체육광장")

    def test_tancheonbyeon_pitches_and_eonnam_high_school(self):
        def venue(title):
            p = apply_mapping([{"title": title}])[0]
            return p["std_name"], p["city"], p["gu"]

        self.assertEqual(venue("12월 26일(토) 오전 8-10시 성남 탄천변a 초청합니다."),
                         ("탄천변제1체육공원 A구장", "성남시", None))
        self.assertEqual(venue("12/13 일요일 성남 탄천변B구장 초청드립니다!")[0], "탄천변제1체육공원 B구장")
        self.assertEqual(venue("13일 일요일 오전 10시~12시 탄천변 축구장 b매칭구합니다")[0], "탄천변제1체육공원 B구장")
        self.assertEqual(venue("12월 13일 일요일 탄천변제1체육공원 초청합니다")[0], "탄천변제1체육공원")   # 구장 표기 없으면 총칭
        # 송파의 탄천축구장은 다른 장소
        self.assertEqual(venue("12월5일 토요일 14-16시 송파 탄천축구장 무료초청드립니다!")[0], "탄천유수지 축구장")
        self.assertEqual(venue("20일 일요일 11시~13시 언남고 무료초청"), ("언남고등학교축구장", "서울특별시", "서초구"))

    def test_gyenam_neighbourhood_park(self):
        p = apply_mapping([{"title": "12.12/ 12:00~14:00 / 계남근린공원 무료초청합니다!"}])[0]
        self.assertEqual((p["std_name"], p["city"], p["gu"]), ("계남근린공원축구장", "서울특별시", "구로구"))

    def test_batch4_neighbours_with_similar_names_stay_unmapped(self):
        def std(title):
            return apply_mapping([{"title": title}])[0]["std_name"]

        self.assertIsNone(std("12/15 화 18:00 응봉풋살장"))                          # 응봉체육공원과 다른 풋살장
        self.assertIsNone(std("12.13 일요일 오전 11~13시 당산서중학교 인조잔디구장 매칭상대 구합니다"))  # 당산중과 다른 학교
        self.assertIsNone(std("[ 일 오후 / 서대문구 신연중학교 ] 고정 매칭팀 구합니다"))

    def test_hanam_complex_is_the_main_stadium_unless_a_sub_field_is_named(self):
        def std(title):
            return apply_mapping([{"title": title}])[0]["std_name"]

        self.assertEqual(std("12월 13일 일요일 20-22시 하남종합 초청합니다"), "하남종합운동장 주경기장")
        self.assertEqual(std("12/13(일) 오전6~8 하남종합 보조B 축구매치팀모집"), "하남종합운동장보조경기장")
        self.assertEqual(std("2026.12.16.수/20:00~22:00/하남종합운동장 보조B"), "하남종합운동장보조경기장")
        # "주경기장"은 상투어 '경기'가 지워져 "하남 주 장"이 된 채로 매칭한다 (띄어 쓴 "하남 주 경기장")
        self.assertEqual(std("12월 13일 일요일 10-12시 하남 주 경기장 초청"), "하남종합운동장 주경기장")

    def test_tancheon_alone_is_not_guessed(self):
        # 서울 송파의 탄천유수지와 성남의 탄천변은 다른 곳이라 '탄천'만으로는 매핑하지 않는다
        def std(title):
            return apply_mapping([{"title": title}])[0]["std_name"]

        self.assertIsNone(std("12/13 일요일 18-20시 탄천 초청합니다"))
        self.assertEqual(std("12/13 일요일 성남 탄천변B구장 초청드립니다!"), "탄천변제1체육공원 B구장")
        self.assertEqual(std("12월5일 토요일 14-16시 송파 탄천축구장 무료초청드립니다!"), "탄천유수지 축구장")

    def test_gu_filled_only_for_cities_with_districts(self):
        def gu(title):
            return apply_mapping([{"title": title}])[0]["gu"]

        self.assertEqual(gu("12월 20일 일요일 오후 4시 비산체육공원 초청합니다"), "동안구")
        self.assertIsNone(gu("12월 19일 토 08~10시 의왕내손체육공원 초청합니다"))

    def test_region_only_title_is_unmapped(self):
        posts = apply_mapping([{"title": "12/6 파주 초청합니다"}])
        self.assertIsNone(posts[0]["std_name"])

    def test_venue_title_is_mapped(self):
        posts = apply_mapping([{"title": "12. 27(일) 파주 탄현체육공원 초청합니다."}])
        self.assertEqual(posts[0]["std_name"], "탄현체육공원 인조잔디축구장")
        self.assertEqual(posts[0]["city"], "파주시")


if __name__ == "__main__":
    unittest.main()
