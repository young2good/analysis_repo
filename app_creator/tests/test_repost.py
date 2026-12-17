"""parsing/repost.py 재게시 묶기 테스트.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import parsing  # noqa: E402
from parsing.repost import mark_reposts, repost_key, venue_token  # noqa: E402


def post(url, created="2026-12-10", dataid="100", source="daum_cafe", std_name="불암산스포츠타운축구장",
         date="2026-12-12", time="14:00~16:00", intent="상대구함", candidate=None):
    return {
        "url": url, "created": created, "dataid": dataid, "source": source,
        "std_name": std_name, "venue_candidate": candidate,
        "match_date": date, "match_time": time, "intent": intent,
    }


class VenueTokenTest(unittest.TestCase):
    def test_matched_venue_uses_standard_name(self):
        self.assertEqual(venue_token(post("a")), "불암산스포츠타운축구장")

    def test_unmatched_candidate_needs_place_word_and_length(self):
        self.assertEqual(venue_token(post("a", std_name=None, candidate="성수동 경수중학교")), "성수동경수중학교")
        # 장소성 단어가 없으면 쓰지 않는다
        self.assertEqual(venue_token(post("a", std_name=None, candidate="삼산 그린 매치팀")), "")
        # 공백 제거 후 6자 미만이면 쓰지 않는다
        self.assertEqual(venue_token(post("a", std_name=None, candidate="어린이 공원")), "")

    def test_weekday_letter_is_dropped_but_not_inside_words(self):
        self.assertEqual(venue_token(post("a", std_name=None, candidate="토 성수동 경수중학교")), "성수동경수중학교")
        # '일산'의 '일'은 단어의 일부라 남는다
        self.assertEqual(venue_token(post("a", std_name=None, candidate="일산 호수공원 축구장")), "일산호수공원축구장")

    def test_key_requires_venue_date_and_time(self):
        self.assertIsNotNone(repost_key(post("a")))
        self.assertIsNone(repost_key(post("a", std_name=None)))
        self.assertIsNone(repost_key(post("a", date="")))
        self.assertIsNone(repost_key(post("a", time="")))


class MarkRepostsTest(unittest.TestCase):
    def test_newest_post_is_representative(self):
        old = post("old", created="2026-12-08", dataid="1")
        new = post("new", created="2026-12-10", dataid="2")
        mark_reposts([old, new])
        self.assertEqual(new["repost_of"], "")
        self.assertEqual(new["repost_count"], 1)
        self.assertEqual(new["reposts"], [{"created": "2026-12-08", "url": "old", "source": "daum_cafe"}])
        self.assertEqual(old["repost_of"], "new")
        self.assertEqual((old["repost_count"], old["reposts"]), (0, []))

    def test_three_posts_list_is_newest_first(self):
        a = post("a", created="2026-12-08", dataid="1")
        b = post("b", created="2026-12-10", dataid="3")
        c = post("c", created="2026-12-09", dataid="2")
        mark_reposts([a, b, c])
        self.assertEqual([r["url"] for r in b["reposts"]], ["c", "a"])
        self.assertEqual((b["repost_count"], c["repost_of"], a["repost_of"]), (2, "b", "b"))

    def test_same_day_uses_post_number(self):
        small = post("small", dataid="141116")
        big = post("big", dataid="141120")
        mark_reposts([small, big])
        self.assertEqual((big["repost_of"], small["repost_of"]), ("", "big"))

    def test_cross_source_same_day_larger_number_wins(self):
        # 다음(14만대)과 네이버(260만대)는 번호 크기가 달라 같은 날 교차 게시는 네이버가 대표다 (현재 동작 유지)
        daum = post("daum", source="daum_cafe", dataid="141116")
        naver = post("naver", source="naver_cafe", dataid="2629114")
        mark_reposts([daum, naver])
        self.assertEqual(naver["repost_count"], 1)
        self.assertEqual(daum["repost_of"], "naver")

    def test_fully_tied_posts_keep_list_order(self):
        first = post("first")
        second = post("second")
        mark_reposts([first, second])
        self.assertEqual((first["repost_of"], second["repost_of"]), ("", "first"))

    def test_non_numeric_post_number_counts_as_oldest(self):
        odd = post("odd", dataid="abc")
        num = post("num", dataid="5")
        mark_reposts([odd, num])
        self.assertEqual(odd["repost_of"], "num")

    def test_different_match_is_not_grouped(self):
        base = post("a")
        for other in (
            post("b", date="2026-12-13"),
            post("c", time="16:00~18:00"),
            post("d", intent="초청원함"),
            post("e", std_name="다른구장"),
        ):
            mark_reposts([base, other])
            self.assertEqual((base["repost_count"], other["repost_of"]), (0, ""), other["url"])

    def test_incomplete_posts_are_never_grouped(self):
        a, b = post("a", time=""), post("b", time="")
        mark_reposts([a, b])
        self.assertEqual((a["repost_of"], b["repost_of"], a["repost_count"]), ("", "", 0))

    def test_unmatched_venue_groups_by_normalized_candidate(self):
        a = post("a", created="2026-12-08", std_name=None, candidate="성수동 경수중학교")
        b = post("b", created="2026-12-10", std_name=None, candidate="성수동경수중학교")
        mark_reposts([a, b])
        self.assertEqual(a["repost_of"], "b")

    def test_every_post_gets_the_fields_and_none_is_dropped(self):
        posts = [post("a"), post("b", date="")]
        out = mark_reposts(posts)
        self.assertEqual(len(out), 2)
        for p in out:
            self.assertEqual(set(p) & {"repost_of", "reposts", "repost_count"}, {"repost_of", "reposts", "repost_count"})

    def test_running_twice_gives_the_same_result(self):
        posts = [post("a", created="2026-12-08", dataid="1"), post("b", created="2026-12-10", dataid="2")]
        mark_reposts(posts)
        first = [dict(p) for p in posts]
        mark_reposts(posts)
        self.assertEqual(posts, first)


class EnrichRepostTest(unittest.TestCase):
    def test_enrich_groups_the_same_match_posted_with_different_wording(self):
        # 실제 장소 사전(parsing/data)의 '불암'·'불암산구장'이 같은 장소로 매칭된다
        posts = parsing.enrich([
            {"title": "12/12(토) 14-16시 불암 초청합니다", "created": "2026-12-08", "dataid": "1",
             "url": "u1", "source": "daum_cafe"},
            {"title": "12월 12일 토요일 14~16시 불암산구장 초청합니다!", "created": "2026-12-10", "dataid": "2",
             "url": "u2", "source": "naver_cafe"},
            {"title": "12/13(일) 14-16시 불암 초청합니다", "created": "2026-12-10", "dataid": "3",
             "url": "u3", "source": "daum_cafe"},
        ])
        old, new, other_day = posts
        self.assertEqual(old["repost_of"], "u2")
        self.assertEqual((new["repost_count"], [r["url"] for r in new["reposts"]]), (1, ["u1"]))
        self.assertEqual((other_day["repost_of"], other_day["repost_count"]), ("", 0))


if __name__ == "__main__":
    unittest.main()
