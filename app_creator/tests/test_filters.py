"""viewer/filters.py (도시·완성도·날짜·장소·의도 필터, KPI) 테스트. streamlit 없이 돈다.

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
from viewer.filters import NO_CITY, VIEW_ALL, VIEW_FILTERED  # noqa: E402


def post(**kw):
    row = {
        "city": "고양시", "std_name": "고양종합운동장", "match_date": "2026-12-26", "match_time": "20:00~22:00",
        "start_time": "20:00", "match_dt": date(2026, 12, 26), "intent": "상대구함", "is_closed": False,
        "repost_of": "", "reposts": [], "repost_count": 0,
    }
    row.update(kw)
    return row


def frame(*rows):
    return pd.DataFrame(list(rows))


class CityTest(unittest.TestCase):
    def setUp(self):
        self.df = frame(post(city="고양시"), post(city="서울"), post(city=None), post(city=""))

    def test_mask_selects_listed_cities(self):
        self.assertEqual(filters.city_mask(self.df, ["고양시"]).tolist(), [True, False, False, False])

    def test_no_city_option_also_matches_none_and_blank(self):
        self.assertEqual(filters.city_mask(self.df, [NO_CITY]).tolist(), [False, False, True, True])
        self.assertEqual(filters.city_mask(self.df, ["서울", NO_CITY]).tolist(), [False, True, True, True])

    def test_options_are_sorted_with_no_city_last_only_when_needed(self):
        with_unmapped = frame(post(city="고양시"), post(city="서울"), post(city=None))  # 실제 데이터의 미매핑은 null
        self.assertEqual(filters.city_options(with_unmapped), ["고양시", "서울", NO_CITY])
        self.assertEqual(filters.city_options(frame(post(city="서울"), post(city="고양시"))), ["고양시", "서울"])

    def test_rows_in_cities_is_empty_without_selection(self):
        out = filters.rows_in_cities(self.df, [])
        self.assertTrue(out.empty)
        self.assertEqual(list(out.columns), list(self.df.columns))
        self.assertEqual(len(filters.rows_in_cities(self.df, ["고양시"])), 1)


class FoldRepostsTest(unittest.TestCase):
    def setUp(self):
        self.reposts = [{"created": "2026-12-15", "url": "https://a/1", "source": "daum_cafe"}]
        self.df = frame(
            post(repost_count=1, reposts=self.reposts),
            post(repost_of="https://a/rep"),
            post(),
        )

    def test_on_keeps_only_representative_and_plain_posts(self):
        out = filters.fold_reposts(self.df, True)
        self.assertEqual(len(out), 2)
        self.assertEqual(out.index.tolist(), [0, 1])
        self.assertEqual((out["repost_of"] != "").sum(), 0)
        self.assertEqual(out.iloc[0]["repost_count"], 1)

    def test_off_keeps_every_post_but_hides_the_fold_markers(self):
        out = filters.fold_reposts(self.df, False)
        self.assertEqual(len(out), 3)
        self.assertEqual(out["repost_count"].tolist(), [0, 0, 0])
        self.assertEqual(out["reposts"].tolist(), [[], [], []])

    def test_off_does_not_modify_the_input(self):
        filters.fold_reposts(self.df, False)
        self.assertEqual(self.df["repost_count"].tolist(), [1, 0, 0])
        self.assertEqual(self.df.iloc[0]["reposts"], self.reposts)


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
            post(url_id=2, city="서울"),                                      # 1 다른 도시
            post(url_id=3, intent="양도"),                                    # 2
            post(url_id=4, is_closed=True),                                  # 3
            post(url_id=5, start_time="18:59", match_time="18:59~"),         # 4 19시 전
            post(url_id=6, start_time="19:00", match_time="19:00~"),         # 5 정각
            post(url_id=7, match_date="", match_dt=None),                    # 6 날짜 없음
            post(url_id=8, std_name=None),                                   # 7 장소 없음
            post(url_id=9, start_time="", match_time=""),                    # 8 시간 없음
        )

    def run_filters(self, df_complete=None, **overrides):
        args = dict(
            view_mode=VIEW_ALL, selected_cities=["고양시"], selected_intents=[], exclude_closed=False,
            only_evening=False, selected_dates=None, selected_venues=None,
        )
        args.update(overrides)
        return filters.apply_filters(self.df, df_complete, **args)

    def ids(self, view):
        return view["url_id"].tolist()

    def test_all_mode_ignores_completeness_and_filters_by_city(self):
        self.assertEqual(self.ids(self.run_filters()), [1, 3, 4, 5, 6, 7, 8, 9])

    def test_no_city_selected_gives_empty(self):
        self.assertTrue(self.run_filters(selected_cities=[]).empty)

    def test_intent_and_closed_filters(self):
        self.assertEqual(self.ids(self.run_filters(selected_intents=["양도"])), [3])
        self.assertNotIn(4, self.ids(self.run_filters(exclude_closed=True)))

    def test_evening_filter_keeps_19_00_and_drops_earlier_or_blank_start(self):
        got = self.ids(self.run_filters(only_evening=True))
        self.assertIn(6, got)
        self.assertNotIn(5, got)
        self.assertNotIn(9, got)

    def test_filtered_mode_starts_from_the_complete_rows(self):
        complete = filters.complete_rows(filters.rows_in_cities(self.df, ["고양시"]), False, False, False)
        view = self.run_filters(complete, view_mode=VIEW_FILTERED)
        self.assertEqual(self.ids(view), [1, 3, 4, 5, 6])  # 날짜·장소·시간이 비어 있는 7·8·9번은 빠진다

    def test_date_filter_keeps_undated_rows_that_were_let_in(self):
        complete = filters.complete_rows(filters.rows_in_cities(self.df, ["고양시"]), True, False, False)
        view = self.run_filters(complete, view_mode=VIEW_FILTERED, selected_dates={"2026-12-30"})
        self.assertEqual(self.ids(view), [7])  # 12/30 글은 없고, 날짜 없는 7번만 남는다

    def test_venue_filter_keeps_placeless_rows_that_were_let_in(self):
        complete = filters.complete_rows(filters.rows_in_cities(self.df, ["고양시"]), False, False, True)
        view = self.run_filters(complete, view_mode=VIEW_FILTERED, selected_venues=["없는경기장"])
        self.assertEqual(self.ids(view), [8])

    def test_date_and_venue_filters_do_not_apply_in_all_mode(self):
        view = self.run_filters(selected_dates={"1999-01-01"}, selected_venues=["없는경기장"])
        self.assertEqual(len(view), 8)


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
