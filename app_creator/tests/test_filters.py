"""viewer/filters.py (지역·시간대·완성도·날짜·장소·의도 필터, KPI) 테스트. streamlit 없이 돈다.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from viewer import filters  # noqa: E402
from viewer.filters import NO_REGION, VIEW_ALL, VIEW_FILTERED  # noqa: E402


def post(**kw):
    row = {
        "sido": "경기도", "city": "고양시", "gu": None, "std_name": "고양종합운동장",
        "match_date": "2026-12-26", "match_time": "20:00~22:00", "start_time": "20:00", "time_band": "저녁", "match_dt": date(2026, 12, 26), "intent": "상대구함", "is_closed": False,
        "repost_of": "", "reposts": [], "repost_count": 0,
        "similar_of": "", "similars": [], "similar_count": 0,
    }
    row.update(kw)
    return row


def frame(*rows):
    return pd.DataFrame(list(rows))


def seoul(gu, **kw):
    return post(sido="서울특별시", city="서울특별시", gu=gu, **kw)


def incheon(gu, **kw):
    return post(sido="인천광역시", city="인천광역시", gu=gu, **kw)


def unmapped(**kw):
    return post(sido=None, city=None, gu=None, std_name=None, **kw)


class RegionTest(unittest.TestCase):
    def setUp(self):
        self.df = frame(
            post(city="하남시"),          # 0 경기 하남시
            post(city="고양시"),          # 1 경기 고양시
            seoul("중구"),               # 2 서울 중구
            seoul("강동구"),             # 3 서울 강동구
            incheon("중구"),             # 4 인천 중구 (서울 중구와 이름이 같다)
            unmapped(),                  # 5 미매핑
        )

    def mask(self, sidos, subs=()):
        return filters.region_mask(self.df, list(sidos), list(subs)).tolist()

    def test_sub_region_uses_gu_in_seoul_and_incheon_and_city_in_gyeonggi(self):
        self.assertEqual(
            filters.sub_region(self.df).tolist(),
            ["경기 하남시", "경기 고양시", "서울 중구", "서울 강동구", "인천 중구", ""],
        )

    def test_gyeonggi_uses_city_even_when_the_venue_has_a_gu(self):
        # 안양·성남처럼 일반구가 있는 시도 칩은 시까지만 보여 준다(구 값은 화면에서 쓰지 않는다)
        df = frame(post(city="안양시", gu="동안구"), post(city="안양시", gu="만안구"), post(city="안양시"))
        self.assertEqual(filters.sub_region(df).tolist(), ["경기 안양시"] * 3)
        self.assertEqual(filters.sub_region_options(df, ["경기도"]), ["경기 안양시"])

    def test_same_gu_name_in_two_sidos_stays_distinguishable(self):
        got = filters.sub_region(self.df)
        self.assertNotEqual(got[2], got[4])

    def test_nothing_selected_means_every_region_including_unmapped(self):
        self.assertEqual(self.mask([]), [True] * 6)
        self.assertEqual(self.mask([], ["서울 중구"]), [True] * 6)  # 시도 없이 시군구만 남은 상태는 무시

    def test_sido_alone_selects_the_whole_sido(self):
        self.assertEqual(self.mask(["서울특별시"]), [False, False, True, True, False, False])
        self.assertEqual(self.mask(["서울특별시", "경기도"]), [True, True, True, True, False, False])

    def test_sub_region_narrows_only_the_sido_it_belongs_to(self):
        # 서울은 강동구만, 경기는 시군구를 안 골랐으니 경기 전체
        self.assertEqual(self.mask(["서울특별시", "경기도"], ["서울 강동구"]), [True, True, False, True, False, False])

    def test_two_sidos_with_a_same_named_gu_do_not_mix(self):
        self.assertEqual(self.mask(["서울특별시", "인천광역시"], ["서울 중구"]), [False, False, True, False, True, False])
        self.assertEqual(self.mask(["인천광역시"], ["인천 중구"]), [False, False, False, False, True, False])

    def test_no_region_option_selects_posts_without_a_sido(self):
        self.assertEqual(self.mask([NO_REGION]), [False, False, False, False, False, True])
        self.assertEqual(self.mask(["서울특별시", NO_REGION]), [False, False, True, True, False, True])

    def test_sido_options_follow_seoul_gyeonggi_incheon_with_no_region_last(self):
        self.assertEqual(filters.sido_options(self.df), ["서울특별시", "경기도", "인천광역시", NO_REGION])
        only_mapped = self.df.iloc[:5]
        self.assertEqual(filters.sido_options(only_mapped), ["서울특별시", "경기도", "인천광역시"])

    def test_unknown_sido_is_kept_after_the_known_ones(self):
        df = frame(post(sido="세종특별자치시", city="세종시"), seoul("중구"))
        self.assertEqual(filters.sido_options(df), ["서울특별시", "세종특별자치시"])
        self.assertEqual(filters.sub_region(df).tolist(), ["세종특별자치시 세종시", "서울 중구"])

    def test_sub_region_options_list_only_the_selected_sidos(self):
        self.assertEqual(filters.sub_region_options(self.df, []), [])
        self.assertEqual(filters.sub_region_options(self.df, [NO_REGION]), [])
        self.assertEqual(filters.sub_region_options(self.df, ["서울특별시"]), ["서울 강동구", "서울 중구"])
        self.assertEqual(
            filters.sub_region_options(self.df, ["인천광역시", "경기도", "서울특별시"]),
            ["서울 강동구", "서울 중구", "경기 고양시", "경기 하남시", "인천 중구"],
        )

    def test_rows_in_region_returns_a_copy_and_keeps_all_rows_when_nothing_selected(self):
        out = filters.rows_in_region(self.df, [], [])
        self.assertEqual(len(out), 6)
        out["city"] = "바뀜"
        self.assertEqual(self.df.iloc[0]["city"], "하남시")
        self.assertEqual(len(filters.rows_in_region(self.df, ["경기도"], ["경기 고양시"])), 1)

    def test_summary_text(self):
        self.assertEqual(filters.region_summary([], []), "")
        self.assertEqual(filters.region_summary(["서울특별시", "경기도"], []), "서울·경기")
        self.assertEqual(filters.region_summary([NO_REGION], []), NO_REGION)
        self.assertEqual(filters.region_summary(["경기도"], ["경기 하남시"]), "경기 하남시")
        self.assertEqual(filters.region_summary(["경기도"], ["경기 하남시", "경기 고양시", "경기 구리시"]),
                         "경기 하남시·경기 고양시·경기 구리시")
        self.assertEqual(filters.region_summary(["경기도"], ["경기 하남시", "경기 고양시", "경기 구리시", "경기 김포시"]),
                         "경기 하남시 외 3")

    def test_summary_does_not_hide_a_sido_whose_sub_regions_were_not_picked(self):
        # 서울은 전체, 경기는 고양시만 보이는 상태이므로 "경기 고양시"라고만 쓰면 거짓이 된다
        self.assertEqual(filters.region_summary(["서울특별시", "경기도"], ["경기 고양시"]), "서울·경기 고양시")
        self.assertEqual(filters.region_summary(["서울특별시", "경기도", NO_REGION], ["경기 고양시"]), "서울·경기 고양시·지역 미지정")


class FoldRepostsTest(unittest.TestCase):
    def setUp(self):
        self.reposts = [{"created": "2026-12-15", "url": "https://a/1", "source": "daum_cafe", "title": "t", "intent": "상대구함"}]
        self.similars = [{"created": "2026-12-14", "url": "https://a/2", "source": "naver_cafe", "title": "u", "intent": "기타"}]
        self.df = frame(
            post(repost_count=1, reposts=self.reposts, similar_count=1, similars=self.similars),  # 0 카드 대표
            post(repost_of="https://a/rep"),                                                       # 1 같은 경기로 접힘
            post(similar_of="https://a/rep"),                                                      # 2 비슷한 경기로 접힘
            post(),                                                                                # 3 단독 글
        )

    def test_on_keeps_only_representative_and_plain_posts(self):
        out = filters.fold_reposts(self.df, True)
        self.assertEqual(len(out), 2)
        self.assertEqual(out.index.tolist(), [0, 1])
        self.assertEqual(filters.folded_mask(out).sum(), 0)
        self.assertEqual((out.iloc[0]["repost_count"], out.iloc[0]["similar_count"]), (1, 1))

    def test_folded_mask_covers_both_kinds_of_fold(self):
        self.assertEqual(filters.folded_mask(self.df).tolist(), [False, True, True, False])

    def test_off_keeps_every_post_but_hides_the_fold_markers(self):
        out = filters.fold_reposts(self.df, False)
        self.assertEqual(len(out), 4)
        self.assertEqual(out["repost_count"].tolist(), [0, 0, 0, 0])
        self.assertEqual(out["similar_count"].tolist(), [0, 0, 0, 0])
        self.assertEqual(out["reposts"].tolist(), [[]] * 4)
        self.assertEqual(out["similars"].tolist(), [[]] * 4)

    def test_off_does_not_modify_the_input(self):
        filters.fold_reposts(self.df, False)
        self.assertEqual(self.df["repost_count"].tolist(), [1, 0, 0, 0])
        self.assertEqual(self.df.iloc[0]["reposts"], self.reposts)
        self.assertEqual(self.df.iloc[0]["similars"], self.similars)


class IntentMaskTest(unittest.TestCase):
    def setUp(self):
        etc_inside = [{"created": "2026-12-14", "url": "u", "source": "daum_cafe", "title": "t", "intent": "기타"}]
        transfer_inside = [{"created": "2026-12-14", "url": "v", "source": "daum_cafe", "title": "t", "intent": "양도"}]
        self.df = frame(
            post(intent="상대구함"),                                        # 0 접힌 글 없음
            post(intent="상대구함", similars=etc_inside, similar_count=1),  # 1 안에 기타가 접혀 있다
            post(intent="기타", similars=transfer_inside, similar_count=1), # 2 카드는 기타, 안에 양도
        )

    def mask(self, *intents):
        return filters.intent_mask(self.df, list(intents)).tolist()

    def test_card_matches_on_its_own_intent(self):
        self.assertEqual(self.mask("상대구함"), [True, True, False])

    def test_card_also_matches_on_an_intent_folded_inside_it(self):
        self.assertEqual(self.mask("기타"), [False, True, True])
        self.assertEqual(self.mask("양도"), [False, False, True])

    def test_several_picked_intents_are_combined(self):
        self.assertEqual(self.mask("양도", "상대구함"), [True, True, True])

    def test_unfolded_view_sees_only_the_cards_own_intent(self):
        # 접기를 끄면 접힌 글이 따로 카드가 되므로 안에 든 구분은 비운다
        off = filters.fold_reposts(self.df, False)
        self.assertEqual(filters.intent_mask(off, ["기타"]).tolist(), [False, False, True])


class CompleteRowsTest(unittest.TestCase):
    def setUp(self):
        self.df = frame(
            post(),
            post(match_date=""),
            post(match_time=""),
            post(std_name=None),
            post(std_name="  "),
        )

    def test_default_needs_date_time_and_place(self):
        out = filters.complete_rows(self.df, False, False, False)
        self.assertEqual(len(out), 1)
        self.assertEqual(out.index.tolist(), [0])

    def test_each_include_flag_lets_that_blank_through(self):
        self.assertEqual(len(filters.complete_rows(self.df, True, False, False)), 2)
        self.assertEqual(len(filters.complete_rows(self.df, False, True, False)), 2)
        self.assertEqual(len(filters.complete_rows(self.df, False, False, True)), 3)  # None과 공백 장소
        self.assertEqual(len(filters.complete_rows(self.df, True, True, True)), 5)

    def test_empty_input_stays_empty(self):
        empty = pd.DataFrame(columns=self.df.columns)
        self.assertTrue(filters.complete_rows(empty, False, False, False).empty)


class DatesTest(unittest.TestCase):
    def setUp(self):
        self.df = frame(
            post(match_date="2026-12-24", match_dt=date(2026, 12, 24)),
            post(match_date="2026-12-26", match_dt=date(2026, 12, 26)),
            post(match_date="", match_dt=None),
            post(match_date="2026-12-30", match_dt=date(2026, 12, 30)),
        )

    def test_valid_dates_are_sorted_and_skip_undated(self):
        self.assertEqual(filters.valid_match_dates(self.df), [date(2026, 12, 24), date(2026, 12, 26), date(2026, 12, 30)])

    def test_range_includes_both_ends(self):
        got = filters.dates_in_range(self.df, date(2026, 12, 24), date(2026, 12, 26))
        self.assertEqual(got, {"2026-12-24", "2026-12-26"})

    def test_single_day_range(self):
        self.assertEqual(filters.dates_in_range(self.df, date(2026, 12, 30), date(2026, 12, 30)), {"2026-12-30"})


class ApplyFiltersTest(unittest.TestCase):
    def setUp(self):
        self.df = frame(
            post(url_id=1),                                                  # 0 완성, 저녁
            seoul("중구", url_id=2),                                          # 1 다른 시도
            post(url_id=3, intent="양도"),                                    # 2
            post(url_id=4, is_closed=True),                                  # 3
            post(url_id=5, start_time="17:59", match_time="17:59~", time_band="낮"),    # 4 저녁 직전
            post(url_id=6, start_time="18:00", match_time="18:00~", time_band="저녁"),  # 5 저녁 시작
            post(url_id=7, match_date="", match_dt=None),                    # 6 날짜 없음
            post(url_id=8, std_name=None),                                   # 7 장소 없음
            post(url_id=9, start_time="", match_time="", time_band=""),      # 8 시간 없음
        )

    def run_filters(self, df_complete=None, **overrides):
        args = dict(
            view_mode=VIEW_ALL, selected_sidos=["경기도"], selected_subs=[], selected_intents=[], exclude_closed=False,
            selected_bands=[], include_no_time=False, selected_weekdays=[], include_no_date=False,
            venue_query="", include_no_place=False, selected_dates=None,
        )
        args.update(overrides)
        return filters.apply_filters(self.df, df_complete, **args)

    def ids(self, view):
        return view["url_id"].tolist()

    def test_all_mode_ignores_completeness_and_filters_by_region(self):
        self.assertEqual(self.ids(self.run_filters()), [1, 3, 4, 5, 6, 7, 8, 9])

    def test_no_region_selected_shows_every_region(self):
        self.assertEqual(self.ids(self.run_filters(selected_sidos=[])), [1, 2, 3, 4, 5, 6, 7, 8, 9])

    def test_intent_and_closed_filters(self):
        self.assertEqual(self.ids(self.run_filters(selected_intents=["양도"])), [3])
        self.assertNotIn(4, self.ids(self.run_filters(exclude_closed=True)))

    def test_intent_filter_keeps_a_card_whose_folded_post_has_the_intent(self):
        inside = [{"created": "2026-12-14", "url": "u", "source": "daum_cafe", "title": "t", "intent": "양도"}]
        self.df.at[0, "similars"] = inside  # 0번 카드(상대구함) 안에 양도 글이 접혀 있다
        self.assertEqual(self.ids(self.run_filters(selected_intents=["양도"])), [1, 3])

    def test_time_band_filter_picks_by_band_and_drops_unknown_time(self):
        self.assertEqual(self.ids(self.run_filters(selected_bands=["낮"])), [5])
        evening = self.ids(self.run_filters(selected_bands=["저녁"]))
        self.assertIn(6, evening)      # 18:00 정각부터 저녁
        self.assertNotIn(5, evening)   # 17:59는 낮
        self.assertNotIn(9, evening)   # 시간을 모르는 글은 빠진다

    def test_several_bands_are_combined(self):
        got = self.ids(self.run_filters(selected_bands=["낮", "저녁"]))
        self.assertIn(5, got)
        self.assertIn(6, got)
        self.assertNotIn(9, got)

    def test_all_mode_never_keeps_unknown_time_even_if_the_flag_is_on(self):
        self.assertNotIn(9, self.ids(self.run_filters(selected_bands=["저녁"], include_no_time=True)))

    def test_filtered_mode_keeps_unknown_time_only_when_it_was_let_in(self):
        for include, expected in ((False, False), (True, True)):
            complete = filters.complete_rows(filters.rows_in_region(self.df, ["경기도"], []), False, include, False)
            view = self.run_filters(complete, view_mode=VIEW_FILTERED, selected_bands=["낮"], include_no_time=include)
            self.assertEqual(9 in self.ids(view), expected, include)

    def test_filtered_mode_starts_from_the_complete_rows(self):
        complete = filters.complete_rows(filters.rows_in_region(self.df, ["경기도"], []), False, False, False)
        view = self.run_filters(complete, view_mode=VIEW_FILTERED)
        self.assertEqual(self.ids(view), [1, 3, 4, 5, 6])  # 날짜·장소·시간이 비어 있는 7·8·9번은 빠진다

    def test_date_filter_keeps_undated_rows_that_were_let_in(self):
        complete = filters.complete_rows(filters.rows_in_region(self.df, ["경기도"], []), True, False, False)
        view = self.run_filters(complete, view_mode=VIEW_FILTERED, selected_dates={"2026-12-30"})
        self.assertEqual(self.ids(view), [7])  # 12/30 글은 없고, 날짜 없는 7번만 남는다

    def test_venue_search_keeps_placeless_rows_that_were_let_in(self):
        complete = filters.complete_rows(filters.rows_in_region(self.df, ["경기도"], []), False, False, True)
        for include, expected in ((False, []), (True, [8])):
            view = self.run_filters(complete, view_mode=VIEW_FILTERED, venue_query="없는경기장", include_no_place=include)
            self.assertEqual(self.ids(view), expected, include)

    def test_venue_search_works_in_all_mode_and_drops_placeless_rows(self):
        self.assertEqual(self.ids(self.run_filters(venue_query="종합")), [1, 3, 4, 5, 6, 7, 9])  # 장소가 없는 8번은 빠진다
        self.assertEqual(self.ids(self.run_filters(venue_query="없는경기장")), [])
        # 전체보기에서는 "장소 미완성 포함"이 없으니 켜져 있어도 장소 없는 글은 남지 않는다
        self.assertNotIn(8, self.ids(self.run_filters(venue_query="종합", include_no_place=True)))

    def test_blank_venue_search_filters_nothing(self):
        for query in ("", "   ", " , ,"):
            self.assertEqual(len(self.run_filters(venue_query=query)), 8, repr(query))

    def test_venue_search_combines_with_the_other_filters(self):
        self.assertEqual(self.ids(self.run_filters(venue_query="고양", selected_intents=["양도"])), [3])
        self.assertEqual(self.ids(self.run_filters(venue_query="고양", selected_bands=["낮"])), [5])

    def test_date_filter_does_not_apply_in_all_mode(self):
        view = self.run_filters(selected_dates={"1999-01-01"})
        self.assertEqual(len(view), 8)


def dated(url_id, day, **kw):
    """2026-12-<day>에 열리는 글. 2026-12-26이 토요일이니 21=월 22=화 23=수 24=목 25=금 26=토 27=일."""
    return post(url_id=url_id, match_date=f"2026-12-{day:02d}", match_dt=date(2026, 12, day), **kw)


class WeekdayTest(unittest.TestCase):
    def setUp(self):
        self.df = frame(
            dated(1, 21),   # 0 월
            dated(2, 25),   # 1 금
            dated(3, 26),   # 2 토
            dated(4, 27),   # 3 일 (주의 마지막 요일, weekday()==6)
            dated(5, 26, intent="양도"),   # 4 토
            post(url_id=6, match_date="", match_dt=None),   # 5 날짜 없음
        )

    def ids(self, view):
        return view["url_id"].tolist()

    def run_filters(self, df_complete=None, **overrides):
        args = dict(
            view_mode=VIEW_ALL, selected_sidos=[], selected_subs=[], selected_intents=[], exclude_closed=False,
            selected_bands=[], include_no_time=False, selected_weekdays=[], include_no_date=False,
            venue_query="", include_no_place=False, selected_dates=None,
        )
        args.update(overrides)
        return filters.apply_filters(self.df, df_complete, **args)

    def test_options_run_monday_to_sunday_like_date_weekday(self):
        self.assertEqual(filters.WEEKDAY_OPTIONS, ["월", "화", "수", "목", "금", "토", "일"])
        for i, name in enumerate(filters.WEEKDAY_OPTIONS):
            self.assertEqual(filters.WEEKDAY_OPTIONS[date(2026, 12, 21 + i).weekday()], name)

    def test_weekday_names_come_from_the_match_date_and_are_blank_when_unknown(self):
        self.assertEqual(filters.weekday_names(self.df).tolist(), ["월", "금", "토", "일", "토", ""])

    def test_a_date_in_another_year_still_gets_its_own_weekday(self):
        df = frame(post(match_date="2027-01-01", match_dt=date(2027, 1, 1)))  # 2027-01-01은 금요일
        self.assertEqual(filters.weekday_names(df).tolist(), ["금"])

    def test_mask_picks_only_the_chosen_weekdays(self):
        self.assertEqual(self.df[filters.weekday_mask(self.df, ["토"])]["url_id"].tolist(), [3, 5])
        self.assertEqual(self.df[filters.weekday_mask(self.df, ["일"])]["url_id"].tolist(), [4])
        self.assertEqual(self.df[filters.weekday_mask(self.df, ["월"])]["url_id"].tolist(), [1])

    def test_mask_never_matches_a_post_without_a_date(self):
        self.assertFalse(filters.weekday_mask(self.df, filters.WEEKDAY_OPTIONS).iloc[5])
        self.assertFalse(filters.weekday_mask(self.df, [""]).any())

    def test_mask_on_an_empty_frame_is_empty(self):
        empty = self.df.iloc[0:0]
        self.assertEqual(len(filters.weekday_mask(empty, ["토"])), 0)

    def test_nothing_selected_keeps_every_post_even_without_a_date(self):
        self.assertEqual(self.ids(self.run_filters()), [1, 2, 3, 4, 5, 6])

    def test_several_weekdays_are_combined(self):
        self.assertEqual(self.ids(self.run_filters(selected_weekdays=["토", "일"])), [3, 4, 5])

    def test_all_seven_weekdays_drop_only_the_posts_without_a_date(self):
        self.assertEqual(self.ids(self.run_filters(selected_weekdays=filters.WEEKDAY_OPTIONS)), [1, 2, 3, 4, 5])

    def test_all_mode_never_keeps_a_post_without_a_date_even_if_the_flag_is_on(self):
        view = self.run_filters(selected_weekdays=["토"], include_no_date=True)
        self.assertNotIn(6, self.ids(view))

    def test_filtered_mode_keeps_undated_posts_only_when_they_were_let_in(self):
        for include, expected in ((False, False), (True, True)):
            complete = filters.complete_rows(self.df, include, False, False)
            view = self.run_filters(complete, view_mode=VIEW_FILTERED, selected_weekdays=["토"], include_no_date=include)
            self.assertEqual(6 in self.ids(view), expected, include)
            self.assertEqual([i for i in self.ids(view) if i != 6], [3, 5])  # 날짜 있는 글은 토요일만

    def test_it_combines_with_the_other_filters(self):
        self.assertEqual(self.ids(self.run_filters(selected_weekdays=["토"], selected_intents=["양도"])), [5])
        self.assertEqual(self.ids(self.run_filters(selected_weekdays=["토"], selected_bands=["낮"])), [])
        self.assertEqual(self.ids(self.run_filters(selected_weekdays=["토"], selected_bands=["저녁"])), [3, 5])

    def test_filtered_mode_applies_the_weekday_before_the_date_range(self):
        complete = filters.complete_rows(self.df, False, False, False)
        view = self.run_filters(
            complete, view_mode=VIEW_FILTERED, selected_weekdays=["토", "일"], selected_dates={"2026-12-26"},
        )
        self.assertEqual(self.ids(view), [3, 5])  # 일요일(12/27)은 날짜 범위 밖이라 빠진다

    def test_a_card_is_judged_by_its_own_date_not_by_what_is_folded_inside(self):
        """접힌 글은 대표 글과 같은 슬롯(같은 경기일)이라 요일도 같다. 대표 글만 보면 된다."""
        inside = [{"created": "2026-12-14", "url": "u", "source": "daum_cafe", "title": "t", "intent": "양도"}]
        self.df.at[2, "similars"] = inside
        self.assertEqual(self.ids(self.run_filters(selected_weekdays=["토"])), [3, 5])
        self.assertEqual(self.ids(self.run_filters(selected_weekdays=["일"])), [4])


class VenueSearchTest(unittest.TestCase):
    NAMES = ["백운공원축구장", "하남종합운동장 주경기장", "하남종합운동장보조경기장", None, "기흥레스피아 축구장(A구장)"]

    def setUp(self):
        self.df = frame(*[post(url_id=i, std_name=n) for i, n in enumerate(self.NAMES)])

    def hits(self, query):
        return self.df[filters.venue_mask(self.df, query)]["url_id"].tolist()

    def test_terms_split_on_commas_then_spaces_and_ignore_case(self):
        self.assertEqual(filters.venue_terms("백운공원, 하남 주경기장"), [["백운공원"], ["하남", "주경기장"]])
        self.assertEqual(filters.venue_terms("  A구장  "), [["a구장"]])

    def test_blank_queries_have_no_terms(self):
        for query in ("", "   ", ",", " , ,  ", None):
            self.assertEqual(filters.venue_terms(query), [], repr(query))

    def test_a_part_of_the_name_is_enough(self):
        self.assertEqual(self.hits("백운"), [0])
        self.assertEqual(self.hits("하남"), [1, 2])
        self.assertEqual(self.hits("종합운동장"), [1, 2])

    def test_words_in_one_chunk_must_all_be_in_the_name_in_any_order(self):
        self.assertEqual(self.hits("하남 주경기장"), [1])
        self.assertEqual(self.hits("주경기장 하남"), [1])
        self.assertEqual(self.hits("백운 주경기장"), [])  # 한 이름에 둘 다 있어야 한다

    def test_a_comma_looks_for_several_venues_at_once(self):
        self.assertEqual(self.hits("백운, 주경기장"), [0, 1])
        self.assertEqual(self.hits("백운,"), [0])  # 끝의 빈 덩어리는 무시한다

    def test_case_is_ignored(self):
        self.assertEqual(self.hits("a구장"), [4])
        self.assertEqual(self.hits("A구장"), [4])

    def test_the_query_is_plain_text_not_a_pattern(self):
        self.assertEqual(self.hits("(a구장)"), [4])
        self.assertEqual(self.hits(".*"), [])
        self.assertEqual(self.hits("["), [])

    def test_empty_query_matches_every_post_including_those_without_a_venue(self):
        self.assertEqual(self.hits(""), [0, 1, 2, 3, 4])

    def test_a_post_without_a_venue_never_matches_a_real_query(self):
        self.assertNotIn(3, self.hits("하남"))
        self.assertNotIn(3, self.hits("nan"))
        self.assertNotIn(3, self.hits("none"))


class KpiTest(unittest.TestCase):
    TODAY = date(2026, 12, 26)

    def test_empty_view_is_zero(self):
        self.assertEqual(filters.kpi_counts(pd.DataFrame(columns=["is_closed", "match_dt"]), self.TODAY), (0, 0))

    def test_counts_open_posts_and_next_seven_days_inclusive(self):
        view = frame(
            post(match_dt=date(2026, 12, 25)),               # 어제: 이번 주 아님
            post(match_dt=date(2026, 12, 26)),               # 오늘
            post(match_dt=date(2027, 1, 2), is_closed=True), # 7일 뒤(포함), 마감
            post(match_dt=date(2027, 1, 3)),                 # 8일 뒤: 제외
            post(match_dt=None),                             # 날짜 미정
        )
        self.assertEqual(filters.kpi_counts(view, self.TODAY), (4, 2))


if __name__ == "__main__":
    unittest.main()
