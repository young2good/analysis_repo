"""parsing/repost.py 재게시 묶기 테스트.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import parsing  # noqa: E402
from parsing.repost import mark_reposts, mark_similar, repost_key, slot_key, venue_token  # noqa: E402


def post(url, created="2026-12-10", dataid="100", source="daum_cafe", std_name="불암산스포츠타운축구장",
         date="2026-12-12", time="14:00~16:00", intent="상대구함", candidate=None):
    return {
        "url": url, "created": created, "dataid": dataid, "source": source,
        "std_name": std_name, "venue_candidate": candidate,
        "match_date": date, "match_time": time, "intent": intent, "title": f"제목 {url}",
    }


def entry(url, created="2026-12-10", source="daum_cafe", intent="상대구함"):
    """접힌 글 목록의 한 항목. post()로 만든 글에서 나오는 모양이다."""
    return {"created": created, "url": url, "source": source, "title": f"제목 {url}", "intent": intent}


class VenueTokenTest(unittest.TestCase):
    def test_matched_venue_uses_standard_name(self):
        self.assertEqual(venue_token(post("a")), "불암산스포츠타운축구장")

    def test_unmatched_candidate_needs_place_word_and_length(self):
        self.assertEqual(venue_token(post("a", std_name=None, candidate="성수동 경수중학교")), "성수동경수중학교")
        # 장소성 단어가 없으면 쓰지 않는다
        self.assertEqual(venue_token(post("a", std_name=None, candidate="삼산 그린 매치팀")), "")
        # 공백 제거 후 6자 미만이면 쓰지 않는다
        self.assertEqual(venue_token(post("a", std_name=None, candidate="어린이 공원")), "")

    def test_post_phrases_stuck_to_an_unmatched_candidate_are_dropped(self):
        # "마감양정고등학교"와 "양정고등학교"가 같은 장소인데 보조 키가 달라 갈리던 문제
        for noisy in ("마감 양정고등학교", "양정고등학교 드립니다", "완료 양정고등학교 매치", "or 양정고등학교"):
            self.assertEqual(venue_token(post("a", std_name=None, candidate=noisy)), "양정고등학교", noisy)
        self.assertEqual(venue_token(post("a", std_name=None, candidate="치동천체육공원 매치")), "치동천체육공원")

    def test_cleaned_candidate_that_is_too_short_falls_back_to_the_original(self):
        # 지우고 나면 "부천체육관"(5자)이라 쓸 수 없으니 이전처럼 지우기 전 값을 쓴다
        self.assertEqual(venue_token(post("a", std_name=None, candidate="부천체육관 양도없음")), "부천체육관양도없음")
        # 상투어만 남기고 장소 이름이 사라지는 후보는 여전히 쓰지 않는다
        self.assertEqual(venue_token(post("a", std_name=None, candidate="축구장 매치 드립니다")), "축구장매치드립니다")
        self.assertEqual(venue_token(post("a", std_name=None, candidate="어린이 공원")), "")

    def test_matched_venue_is_never_cleaned(self):
        self.assertEqual(venue_token(post("a", std_name="마감구장")), "마감구장")

    def test_weekday_letter_is_dropped_but_not_inside_words(self):
        self.assertEqual(venue_token(post("a", std_name=None, candidate="토 성수동 경수중학교")), "성수동경수중학교")
        # '일산'의 '일'은 단어의 일부라 남는다
        self.assertEqual(venue_token(post("a", std_name=None, candidate="일산 호수공원 축구장")), "일산호수공원축구장")

    def test_key_requires_venue_date_and_time(self):
        self.assertIsNotNone(repost_key(post("a")))
        self.assertIsNone(repost_key(post("a", std_name=None)))
        self.assertIsNone(repost_key(post("a", date="")))
        self.assertIsNone(repost_key(post("a", time="")))

    def test_slot_key_ignores_intent_but_repost_key_does_not(self):
        a, b = post("a", intent="상대구함"), post("b", intent="기타")
        self.assertEqual(slot_key(a), slot_key(b))
        self.assertNotEqual(repost_key(a), repost_key(b))
        self.assertIsNone(slot_key(post("c", time="")))


class MarkRepostsTest(unittest.TestCase):
    def test_newest_post_is_representative(self):
        old = post("old", created="2026-12-08", dataid="1")
        new = post("new", created="2026-12-10", dataid="2")
        mark_reposts([old, new])
        self.assertEqual(new["repost_of"], "")
        self.assertEqual(new["repost_count"], 1)
        self.assertEqual(new["reposts"], [entry("old", created="2026-12-08")])  # 제목·글 구분까지 담긴다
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

    def test_unmatched_candidates_that_differ_only_by_post_phrases_group(self):
        a = post("a", created="2026-12-08", std_name=None, candidate="양정고등학교")
        b = post("b", created="2026-12-10", std_name=None, candidate="마감 양정고등학교")
        mark_reposts([a, b])
        self.assertEqual((a["repost_of"], b["repost_count"]), ("b", 1))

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


def grouped(posts):
    """같은 경기 → 비슷한 경기 순으로 묶는다(enrich가 하는 순서)."""
    return mark_similar(mark_reposts(posts))


def visible(posts):
    """카드로 보이는 글의 url (어느 쪽으로도 접히지 않은 글)."""
    return [p["url"] for p in posts if not p["repost_of"] and not p["similar_of"]]


class MarkSimilarTest(unittest.TestCase):
    def test_etc_post_folds_under_the_specific_one_when_the_specific_is_newer(self):
        etc = post("etc", created="2026-12-08", intent="기타")
        host = post("host", created="2026-12-10", intent="상대구함")
        grouped([etc, host])
        self.assertEqual((host["similar_of"], host["similar_count"]), ("", 1))
        self.assertEqual(host["similars"], [entry("etc", created="2026-12-08", intent="기타")])
        self.assertEqual((etc["similar_of"], etc["similar_count"], etc["similars"]), ("host", 0, []))
        self.assertEqual(visible([etc, host]), ["host"])

    def test_the_newest_post_is_the_card_even_when_its_intent_is_etc(self):
        host = post("host", created="2026-12-08", intent="상대구함")
        etc = post("etc", created="2026-12-10", intent="기타")
        grouped([host, etc])
        self.assertEqual(etc["similars"], [entry("host", created="2026-12-08", intent="상대구함")])
        self.assertEqual((host["similar_of"], etc["similar_of"]), ("etc", ""))
        self.assertEqual(visible([host, etc]), ["etc"])

    def test_same_day_uses_post_number_across_sources(self):
        # 다음 글(기타)과 네이버 글(상대구함)이 같은 날이면 번호가 큰 네이버가 카드다(같은 경기 묶기와 같은 규칙)
        etc = post("etc", source="daum_cafe", dataid="67623", intent="기타")
        host = post("host", source="naver_cafe", dataid="2624930", intent="상대구함")
        grouped([etc, host])
        self.assertEqual((host["similar_count"], etc["similar_of"]), (1, "host"))

    def test_reposts_of_the_folded_group_come_along_newest_first(self):
        host = post("host", created="2026-12-10", intent="상대구함")
        etc_old = post("etc_old", created="2026-12-06", dataid="1", intent="기타")
        etc_new = post("etc_new", created="2026-12-08", dataid="2", intent="기타")  # etc_old의 재게시
        grouped([host, etc_old, etc_new])
        # 기타 묶음의 대표는 etc_new이고 etc_old는 그 재게시라, 둘 다 host 카드의 비슷한 경기로 접힌다
        self.assertEqual([s["url"] for s in host["similars"]], ["etc_new", "etc_old"])
        self.assertEqual(host["similar_count"], 2)
        self.assertEqual(etc_new["similar_of"], "host")
        self.assertEqual(etc_old["repost_of"], "etc_new")  # 같은 경기 표시는 그대로 두고, 카드 밑에 함께 숨는다
        self.assertEqual(visible([host, etc_old, etc_new]), ["host"])

    def test_cards_own_reposts_stay_in_the_same_match_block(self):
        host_old = post("host_old", created="2026-12-07", dataid="1", intent="상대구함")
        host_new = post("host_new", created="2026-12-10", dataid="2", intent="상대구함")
        etc = post("etc", created="2026-12-09", intent="기타")
        grouped([host_old, host_new, etc])
        self.assertEqual([r["url"] for r in host_new["reposts"]], ["host_old"])
        self.assertEqual([s["url"] for s in host_new["similars"]], ["etc"])
        self.assertEqual(visible([host_old, host_new, etc]), ["host_new"])

    def test_completely_different_intents_are_similar_too(self):
        # "초청합니다"(상대구함)와 "양도합니다"(양도)는 의도가 아예 다르지만 같은 자리의 글이다
        host = post("host", created="2026-12-08", intent="상대구함")
        transfer = post("transfer", created="2026-12-10", intent="양도")
        grouped([host, transfer])
        self.assertEqual(transfer["similars"], [entry("host", created="2026-12-08", intent="상대구함")])
        self.assertEqual((host["similar_of"], transfer["similar_of"], transfer["similar_count"]), ("transfer", "", 1))
        self.assertEqual(visible([host, transfer]), ["transfer"])

    def test_three_intents_in_one_slot_fold_into_the_newest_card(self):
        host = post("host", created="2026-12-08", dataid="1", intent="상대구함")
        transfer = post("transfer", created="2026-12-09", dataid="2", intent="양도")
        etc = post("etc", created="2026-12-10", dataid="3", intent="기타")
        seeking = post("seeking", created="2026-12-07", dataid="4", intent="초청원함")
        posts = [host, transfer, etc, seeking]
        grouped(posts)
        self.assertEqual(visible(posts), ["etc"])
        self.assertEqual([s["url"] for s in etc["similars"]], ["transfer", "host", "seeking"])  # 최신순
        self.assertEqual([s["intent"] for s in etc["similars"]], ["양도", "상대구함", "초청원함"])
        self.assertEqual(etc["similar_count"], 3)
        for folded in (host, transfer, seeking):
            self.assertEqual(folded["similar_of"], "etc")

    def test_similars_are_ordered_by_recency_across_groups_not_group_by_group(self):
        # 양도 묶음의 재게시(12-09)가 상대구함 묶음의 대표(12-08)보다 최신이다
        card = post("card", created="2026-12-10", dataid="9", intent="기타")
        host = post("host", created="2026-12-08", dataid="5", intent="상대구함")
        transfer_old = post("transfer_old", created="2026-12-06", dataid="1", intent="양도")
        transfer_new = post("transfer_new", created="2026-12-09", dataid="2", intent="양도")
        grouped([card, host, transfer_old, transfer_new])
        self.assertEqual([s["url"] for s in card["similars"]], ["transfer_new", "host", "transfer_old"])

    def test_a_folded_posts_reposts_travel_with_it_for_any_intent(self):
        host = post("host", created="2026-12-10", dataid="9", intent="상대구함")
        transfer_old = post("transfer_old", created="2026-12-06", dataid="1", intent="양도")
        transfer_new = post("transfer_new", created="2026-12-08", dataid="2", intent="양도")
        posts = [host, transfer_old, transfer_new]
        grouped(posts)
        self.assertEqual([s["url"] for s in host["similars"]], ["transfer_new", "transfer_old"])
        self.assertEqual(visible(posts), ["host"])

    def test_only_the_same_slot_is_similar(self):
        host = post("host", intent="상대구함")
        for other in (
            post("day", date="2026-12-13", intent="기타"),
            post("time", time="16:00~18:00", intent="기타"),
            post("venue", std_name="다른구장", intent="기타"),
        ):
            grouped([host, other])
            self.assertEqual((host["similar_count"], other["similar_of"]), (0, ""), other["url"])

    def test_incomplete_slot_is_never_similar(self):
        a, b = post("a", time="", intent="상대구함"), post("b", time="", intent="기타")
        grouped([a, b])
        self.assertEqual((a["similar_count"], b["similar_of"]), (0, ""))

    def test_every_post_gets_the_fields_and_running_twice_gives_the_same_result(self):
        posts = [post("host", created="2026-12-10", intent="상대구함"), post("etc", created="2026-12-08", intent="기타"),
                 post("other", date="2026-12-20", intent="기타")]
        grouped(posts)
        for p in posts:
            self.assertEqual({"similar_of", "similars", "similar_count"} - set(p), set())
        first = [dict(p) for p in posts]
        mark_similar(posts)
        self.assertEqual(posts, first)
        self.assertEqual(len(posts), 3)


class OpenEndedTimeTest(unittest.TestCase):
    """끝나는 시각을 적지 않은 글("14:00~")은 끝나는 시각이 하나로 정해진 같은 자리의 글과 같은 시간으로 본다."""

    def test_open_ended_post_groups_with_the_full_time_of_the_same_slot(self):
        full = post("full", created="2026-12-08", time="14:00~16:00")
        open_ended = post("open", created="2026-12-10", time="14:00~")
        mark_reposts([full, open_ended])
        self.assertEqual((open_ended["repost_count"], full["repost_of"]), (1, "open"))  # 최신 글이 카드다
        self.assertEqual(open_ended["reposts"][0]["url"], "full")

    def test_open_ended_post_is_similar_to_a_full_time_post_of_another_intent(self):
        full = post("full", created="2026-12-08", time="14:00~16:00", intent="양도")
        open_ended = post("open", created="2026-12-10", time="14:00~", intent="상대구함")
        grouped([full, open_ended])
        self.assertEqual((open_ended["similar_count"], full["similar_of"]), (1, "open"))

    def test_open_ended_posts_alone_still_group_with_each_other(self):
        a, b = post("a", time="14:00~"), post("b", time="14:00~")
        mark_reposts([a, b])
        self.assertEqual((a["repost_of"], b["repost_of"]), ("", "a"))

    def test_two_different_end_times_leave_the_open_ended_post_alone(self):
        a = post("a", time="14:00~16:00")
        b = post("b", time="14:00~15:00")
        open_ended = post("open", time="14:00~")
        mark_reposts([a, b, open_ended])
        self.assertEqual([p["repost_of"] for p in (a, b, open_ended)], ["", "", ""])  # 서로 다른 끝 시각은 합치지 않는다

    def test_other_start_venue_or_day_does_not_join(self):
        full = post("full", time="14:00~16:00")
        for other in (
            post("start", time="15:00~"),
            post("venue", time="14:00~", std_name="다른구장"),
            post("day", time="14:00~", date="2026-12-13"),
        ):
            mark_reposts([full, other])
            self.assertEqual((full["repost_count"], other["repost_of"]), (0, ""), other["url"])

    def test_repost_key_accepts_a_replacement_time(self):
        self.assertEqual(repost_key(post("a", time="14:00~"), "14:00~16:00"), repost_key(post("b", time="14:00~16:00")))

    def test_enrich_groups_a_title_without_an_end_time_with_one_that_has_it(self):
        early, late = parsing.enrich([
            {"title": "12/12(토) 14시 불암 초청합니다", "created": "2026-12-08", "dataid": "1", "url": "u1", "source": "daum_cafe"},
            {"title": "12/12(토) 14-16시 불암 초청합니다", "created": "2026-12-10", "dataid": "2", "url": "u2", "source": "daum_cafe"},
        ])
        self.assertEqual((early["match_time"], late["match_time"]), ("14:00~", "14:00~16:00"))
        self.assertEqual((early["repost_of"], late["repost_count"]), ("u2", 1))


class MultiDateItemsTest(unittest.TestCase):
    """한 글에 경기 날짜가 여러 개면 날짜마다 한 항목이 되고, 묶기도 날짜별로 따로 한다."""

    def crawl(self, title, created, dataid, url, source="daum_cafe"):
        return {"title": title, "created": created, "dataid": dataid, "url": url, "source": source}

    def test_enrich_makes_one_item_per_date_sharing_everything_else(self):
        items = parsing.enrich([self.crawl("12월 13일, 20일, 27일 일요일 20-22시 불암 초청합니다", "2026-12-05", "1", "m")])
        self.assertEqual([i["match_date"] for i in items], ["2026-12-13", "2026-12-20", "2026-12-27"])
        self.assertEqual([(i["date_index"], i["date_count"]) for i in items], [(0, 3), (1, 3), (2, 3)])
        self.assertEqual({i["url"] for i in items}, {"m"})
        self.assertEqual(len({(i["title"], i["std_name"], i["match_time"], i["intent"]) for i in items}), 1)

    def test_the_first_date_item_is_the_input_dict_and_other_items_are_copies(self):
        raw = self.crawl("12월 13일, 20일 일요일 20-22시 불암 초청합니다", "2026-12-05", "1", "m")
        items = parsing.enrich([raw])
        self.assertIs(items[0], raw)
        self.assertIsNot(items[1], raw)
        items[1]["reposts"].append("x")  # 항목끼리 목록을 공유하지 않는다
        self.assertEqual(items[0]["reposts"], [])

    def test_single_dated_and_undated_posts_stay_one_item(self):
        one, none = parsing.enrich([
            self.crawl("12월 13일 일요일 20-22시 불암 초청합니다", "2026-12-05", "1", "a"),
            self.crawl("같이 뛰실 분", "2026-12-05", "2", "b"),
        ])
        self.assertEqual((one["date_index"], one["date_count"]), (0, 1))
        self.assertEqual((none["match_date"], none["date_index"], none["date_count"]), ("", 0, 1))

    def test_reposts_of_a_multi_date_post_are_grouped_per_date(self):
        items = parsing.enrich([
            self.crawl("12월 13일, 20일 일요일 20-22시 불암 초청합니다", "2026-12-05", "1", "old"),
            self.crawl("12월 13일, 20일 일요일 20-22시 불암 초청합니다", "2026-12-08", "2", "new"),
        ])
        self.assertEqual(len(items), 4)
        cards = [i for i in items if not i["repost_of"]]
        self.assertEqual([(i["url"], i["match_date"], i["repost_count"]) for i in cards],
                         [("new", "2026-12-13", 1), ("new", "2026-12-20", 1)])  # 날짜마다 새 글이 카드, 옛 글이 접힌다
        folded = [i for i in items if i["repost_of"]]
        self.assertEqual({(i["url"], i["repost_of"]) for i in folded}, {("old", "new")})

    def test_a_post_can_be_a_card_on_one_date_and_folded_on_another(self):
        items = parsing.enrich([
            self.crawl("12월 13일, 20일 일요일 20-22시 불암 초청합니다", "2026-12-05", "1", "multi"),
            self.crawl("12월 20일 일요일 20-22시 불암 초청합니다", "2026-12-08", "2", "single"),
        ])
        by = {(i["url"], i["match_date"]): i for i in items}
        self.assertEqual(by[("multi", "2026-12-13")]["repost_of"], "")     # 13일은 이 글뿐이다
        self.assertEqual(by[("multi", "2026-12-20")]["repost_of"], "single")  # 20일은 새 글이 카드다
        self.assertEqual(by[("single", "2026-12-20")]["repost_count"], 1)

    def test_similar_fold_does_not_pull_in_reposts_that_belong_to_another_date(self):
        # 같은 url "p2"의 항목이 두 날짜에 있다. 13일 카드 밑으로 접힐 때 20일의 재게시를 끌고 오면 안 된다
        p = [post("p", date=d, created="2026-12-05", dataid="1", intent="상대구함") for d in ("2026-12-13", "2026-12-20")]
        p2 = [post("p2", date=d, created="2026-12-06", dataid="2", intent="상대구함") for d in ("2026-12-13", "2026-12-20")]
        q = post("q", date="2026-12-13", created="2026-12-10", dataid="3", intent="기타")
        items = [p[0], p[1], p2[0], p2[1], q]
        grouped(items)
        self.assertEqual([s["url"] for s in q["similars"]], ["p2", "p"])  # 13일의 p2와 그 재게시 p만
        self.assertEqual(q["similar_count"], 2)
        self.assertEqual((p2[0]["similar_of"], p2[1]["similar_of"]), ("q", ""))  # 20일의 p2는 그대로 카드다
        self.assertEqual(p2[1]["repost_count"], 1)
        self.assertEqual(visible(items), ["p2", "q"])


class EnrichSimilarTest(unittest.TestCase):
    """질문에서 나온 실제 예: 같은 경기인데 한쪽 제목에만 '초청합니다'가 있다."""
    def crawl(self):
        return [
            {"title": "12/12 토요일 백운공원10-12시 초청합니다", "created": "2026-12-09", "dataid": "2624930",
             "url": "naver", "source": "naver_cafe"},
            {"title": "12/12 토요일 백운공원 오전 10-12시", "created": "2026-12-09", "dataid": "67623",
             "url": "daum", "source": "daum_cafe"},
        ]

    def test_enrich_folds_the_title_without_intent_under_the_other(self):
        naver, daum = parsing.enrich(self.crawl())
        self.assertEqual((naver["intent"], daum["intent"]), ("상대구함", "기타"))
        self.assertEqual(naver["std_name"], daum["std_name"])
        self.assertEqual((naver["repost_count"], daum["repost_of"]), (0, ""))  # 같은 경기는 아니다
        self.assertEqual((naver["similar_count"], daum["similar_of"]), (1, "naver"))
        self.assertEqual(naver["similars"][0]["title"], "12/12 토요일 백운공원 오전 10-12시")
        self.assertEqual(naver["similars"][0]["intent"], "기타")

    def test_a_later_post_becomes_the_card(self):
        crawl = self.crawl()
        crawl[1]["created"] = "2026-12-10"  # 의도 없는 글이 하루 뒤에 올라왔다
        naver, daum = parsing.enrich(crawl)
        self.assertEqual((daum["similar_count"], naver["similar_of"]), (1, "daum"))

    def test_an_invite_post_and_a_transfer_post_for_the_same_slot_are_similar(self):
        invite, transfer = parsing.enrich([
            {"title": "12/12 토요일 백운공원10-12시 초청합니다", "created": "2026-12-09", "dataid": "2624930",
             "url": "invite", "source": "naver_cafe"},
            {"title": "12/12 토 10-12시 백운공원 양도합니다", "created": "2026-12-11", "dataid": "2626437",
             "url": "transfer", "source": "naver_cafe"},
        ])
        self.assertEqual((invite["intent"], transfer["intent"]), ("상대구함", "양도"))
        self.assertEqual((transfer["similar_count"], invite["similar_of"]), (1, "transfer"))
        self.assertEqual(transfer["similars"][0]["intent"], "상대구함")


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
