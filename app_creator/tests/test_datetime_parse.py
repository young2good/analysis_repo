"""parsing/datetime_parse.py 날짜·시간 정규화 테스트.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import parsing  # noqa: E402
from parsing.config import TIME_BANDS  # noqa: E402
from parsing.datetime_parse import (  # noqa: E402
    classify_time_band,
    extract_date,
    extract_dates,
    extract_time,
    extract_time_range,
    format_time_range,
)


class DateTest(unittest.TestCase):
    def test_korean_month_day(self):
        self.assertEqual(extract_date("12월 13일 일요일 초청", "2026-12-09"), "2026-12-13")

    def test_slash_and_dot(self):
        self.assertEqual(extract_date("12/06(일) 11시-13시 초청", "2026-11-27"), "2026-12-06")
        self.assertEqual(extract_date("12.13 매칭 초청합니다(16-18)", "2026-12-09"), "2026-12-13")

    def test_year_rolls_over_to_next_year(self):
        # 12월 말에 올라온 "1/3" 글은 다음 해
        self.assertEqual(extract_date("1/3 일 20-22 초청", "2026-12-28"), "2027-01-03")

    def test_year_rolls_back_to_previous_year(self):
        # 1월 초에 올라온 "12/30" 글은 전년도
        self.assertEqual(extract_date("12/30 마감 매치", "2027-01-02"), "2026-12-30")

    def test_same_year_when_nearby(self):
        self.assertEqual(extract_date("12/6 일 18-20 김포", "2026-12-04"), "2026-12-06")

    def test_month_only_is_unknown(self):
        self.assertEqual(extract_date("12월 토요일 오전 남양주 체육관 초청", "2026-11-30"), "")
        self.assertEqual(extract_date("*12월 평일야간/토요일오전*인천 매치모집", "2026-12-03"), "")

    def test_full_date_with_year(self):
        # 연도가 적혀 있으면 게시일과 무관하게 그대로 쓴다
        self.assertEqual(extract_date("26.12.17(목)/19:00~22:00/조리체육공원", "2026-12-03"), "2026-12-17")
        self.assertEqual(extract_date("2026.11.28(토)/오전 06:00~10:00", "2026-11-26"), "2026-11-28")
        self.assertEqual(extract_date("2026.11.29.(일) 17시-19시_진건", "2026-11-26"), "2026-11-29")

    def test_hyphen_date_with_year(self):
        self.assertEqual(extract_date("2026-12-16 / 20:00~22:00 / 석수체육공원 축구장", "2026-12-09"), "2026-12-16")
        self.assertEqual(extract_date("2026-12-20 일 20-22시 동탄 동학산11호 매치초청", "2026-12-09"), "2026-12-20")

    def test_time_after_a_dotted_date_is_not_its_day(self):
        # "12.12/ 12:00"의 12:00을 일(日)로 읽어 2012-12-12가 되던 글
        self.assertEqual(extract_date("12.12/ 12:00~14:00 / 계남근린공원 무료초청합니다!", "2026-12-07"), "2026-12-12")
        self.assertEqual(extract_date("12/16 / 20:00~22:00 / 석수체육공원 축구장", "2026-12-09"), "2026-12-16")

    def test_time_ranges_joined_by_a_slash_are_not_a_date(self):
        # "(08-10 / 10-12)"를 10월 10일로 읽던 글. 날짜는 월 없는 "12일"이다
        self.assertEqual(extract_date("12일 오전 (08-10 / 10-12) 초청부탁드립니다", "2026-12-07"), "2026-12-12")
        # 앞에 하이픈이 붙은 진짜 날짜는 그대로 읽는다
        self.assertEqual(extract_date("서울-12/20 20시 초청", "2026-12-09"), "2026-12-20")

    def test_day_without_month_is_the_next_such_day(self):
        self.assertEqual(extract_date("20일(일) 18-20 다락원 초청합니다", "2026-12-14"), "2026-12-20")
        self.assertEqual(extract_date("13일 일요일 보라매 20 ~ 22시 초청", "2026-12-10"), "2026-12-13")
        self.assertEqual(extract_date("12일 오전 (08-10 / 10-12) 초청부탁드립니다", "2026-12-07"), "2026-12-12")
        # 게시일 다음 달로 넘어가는 경우와 해를 넘기는 경우
        self.assertEqual(extract_date("2일 일요일 20-22시 초청", "2026-12-30"), "2027-01-02")
        self.assertEqual(extract_date("31일 토요일 20-22시 초청", "2026-11-29"), "2026-12-31")  # 11월에는 31일이 없다

    def test_day_without_month_uses_a_month_written_elsewhere_in_the_title(self):
        # "27년 1월 경기 (23일 삼산)"은 2027년 1월 23일이다. 게시일의 12월로 읽지 않는다
        self.assertEqual(extract_date("27년 1월 경기 초청합니다 (23일 삼산)", "2026-12-14"), "2027-01-23")
        self.assertEqual(extract_date("27년 1월 경기 초청합니다 (9일, 23일)", "2026-12-12"), "2027-01-09")
        self.assertEqual(extract_date("12월 일요일(13일, 20일, 27일) 20시 - 22시 계양유소년축구장", "2026-12-09"), "2026-12-13")
        self.assertEqual(extract_date("남양주시 오남체육공원 12월매치 17일 24일 28일 초청합니다", "2026-12-14"), "2026-12-17")

    def test_day_without_month_allows_a_few_days_in_the_past_only(self):
        # 게시일 이틀 전 경기를 알리는 글(마감 공지 등)은 이번 달, 닷새 전이면 다음 달 날짜다
        self.assertEqual(extract_date("13일 일요일 매치 마감", "2026-12-15"), "2026-12-13")
        self.assertEqual(extract_date("10일 매치 초청", "2026-12-15"), "2027-01-10")
        # "27일 일요일"을 11/27(14일 전)로 읽지 않는다
        self.assertEqual(extract_date("27일 일요일 20~22시 은평구립축구장 초청", "2026-12-11"), "2026-12-27")

    def test_numbers_that_are_not_a_day_of_the_month_are_ignored(self):
        for title in ("3일간 연속 매치 초청", "2일차 매치 모집", "7일 이내 연락주세요", "20일요일"):
            self.assertEqual(extract_date(title, "2026-12-09"), "", title)
        # 한 글자 접미사는 바로 붙은 경우만 본다: 장소 이름 앞의 날짜는 그대로 읽는다
        self.assertEqual(extract_date("20일 간석체육공원 초청", "2026-12-14"), "2026-12-20")
        self.assertEqual(extract_date("20일 전주월드컵경기장 초청", "2026-12-14"), "2026-12-20")
        # 날짜 나열의 끝 숫자와 범위의 끝 숫자는 첫 날짜가 아니다
        self.assertEqual(extract_date("매주 일요일 13, 20, 27일 20~22시", "2026-12-09"), "")
        self.assertEqual(extract_date("12-14일 초청", "2026-12-09"), "")

    def test_date_list_uses_first_date(self):
        self.assertEqual(extract_date("2026.12.13, 20(일) 오전 8~11시 남양주", "2026-12-09"), "2026-12-13")

    def test_dotted_day_list_is_days_of_the_month_written_elsewhere(self):
        # 날짜 나열("13.20.27일", "6.13.20.27일")을 6/13 같은 날짜가 아니라 "12월"의 날짜들로 읽는다
        self.assertEqual(extract_date("12월 매주 일요일 13~16시 초청합니다 (13.20.27일)", "2026-12-02"), "2026-12-13")
        self.assertEqual(extract_date("12월 매주 일요일 13~16시 초청합니다 (6.13.20.27일)", "2026-11-30"), "2026-12-06")

    def test_dotted_day_list_without_any_month_is_unknown(self):
        self.assertEqual(extract_date("매주 일요일 13~16시 초청합니다 (13.20.27일)", "2026-12-02"), "")

    def test_impossible_date_is_unknown(self):
        self.assertEqual(extract_date("2/30 일 초청", "2026-02-01"), "")

    def test_no_date(self):
        self.assertEqual(extract_date("이번주 상대팀 구합니다~", "2026-12-09"), "")

    def test_year_unknown_without_created(self):
        self.assertEqual(extract_date("12/6 일 18-20", ""), "")


class PastDateWithWrongWeekdayTest(unittest.TestCase):
    """이미 지난 날짜인데 요일도 맞지 않으면 날짜가 틀린 것이다. 요일을 믿고 게시일 이후 처음 오는 그 요일로 옮긴다."""

    def test_wrong_month_is_corrected_by_the_weekday(self):
        # 11/20은 금요일이고 25일 전이다. 일요일은 12/20
        self.assertEqual(extract_date("11월 20일 일요일 오후2시~4시 감일동 축구장 (신구장) 초청", "2026-12-15"), "2026-12-20")

    def test_wrong_day_is_corrected_to_the_next_such_weekday(self):
        self.assertEqual(extract_date("12월 3일 일요일 오후 2시 ~ 4시 석수체육공원 초청합니다", "2026-12-08"), "2026-12-13")
        self.assertEqual(extract_date("12월 9일(토) 10-12시 강서개화구장 초청합니다", "2026-12-15"), "2026-12-19")

    def test_the_posting_day_itself_counts_as_the_next_weekday(self):
        self.assertEqual(extract_date("12월 3일 일요일 초청합니다", "2026-12-13"), "2026-12-13")  # 12/13은 일요일

    def test_a_past_date_that_matches_its_weekday_is_left_alone(self):
        self.assertEqual(extract_date("12월 5일(토) 10-12시 초청합니다", "2026-12-08"), "2026-12-05")

    def test_a_date_that_is_not_past_is_never_moved_even_if_the_weekday_disagrees(self):
        # 어느 쪽이 틀렸는지 알 수 없다: 12/25는 금요일인데 토요일이라고 적었다
        self.assertEqual(extract_date("12월 25일(토) 06:00-08:00 성남 보조경기장 초청합니다", "2026-12-14"), "2026-12-25")
        # 게시일 며칠 전까지는 지난 날짜로 보지 않는다 (12/5는 토요일, 게시일 12/7)
        self.assertEqual(extract_date("12월 5일(일) 초청합니다", "2026-12-07"), "2026-12-05")

    def test_a_closed_post_may_point_at_a_past_match(self):
        self.assertEqual(extract_date("(완료) 12월 5일(일) 10-12시 초청", "2026-12-14"), "2026-12-05")
        self.assertEqual(extract_date("[마감] 12월 5일(일) 10-12시 초청", "2026-12-14"), "2026-12-05")

    def test_only_a_weekday_written_right_after_the_date_is_trusted(self):
        # 일요일이 날짜 뒤가 아니라 앞에 있으면 어느 날짜의 요일인지 알 수 없다
        self.assertEqual(extract_date("일요일 11월 20일 오후2시 초청", "2026-12-15"), "2026-11-20")

    def test_unknown_posting_day_changes_nothing(self):
        self.assertEqual(extract_date("2026.11.20 일요일 초청", ""), "2026-11-20")

    def test_the_corrected_date_is_the_start_of_a_multi_date_list(self):
        self.assertEqual(extract_dates("11월 20일 일요일, 27일 오후 초청", "2026-12-15"), ["2026-12-20", "2026-12-27"])


class MultiDateTest(unittest.TestCase):
    """한 글에 날짜가 여러 개 적힌 경우. 제목에 적힌 순서대로 모두 돌려준다."""

    def dates(self, title, created="2026-12-09"):
        return extract_dates(title, created)

    def test_a_single_date_is_a_list_of_one_and_no_date_is_empty(self):
        self.assertEqual(self.dates("12월 13일 일요일 20-22시 초청"), ["2026-12-13"])
        self.assertEqual(self.dates("이번주 상대팀 구합니다~"), [])
        self.assertEqual(extract_date("12월 13일, 20일 일요일", "2026-12-09"), "2026-12-13")  # extract_date는 첫 날짜

    def test_days_after_the_first_date_separated_by_comma_or_slash(self):
        d = ["2026-12-13", "2026-12-20", "2026-12-27"]
        self.assertEqual(self.dates("12월 13일, 20일 ,27일 일요일 20~22 하남종합운동장"), d)
        self.assertEqual(self.dates("12월13,20,27일(일)오전11시~오후2시 서울송정초등학교"), d)
        self.assertEqual(self.dates("12월 13일 20일 27일 오후 초청합니다"), d)  # 일 단위가 붙으면 공백만으로도 이어진다
        self.assertEqual(self.dates("12월8일15일22일 매주(화) 20시 남양주크낙새구장"), ["2026-12-08", "2026-12-15", "2026-12-22"])
        self.assertEqual(self.dates("12월18일(금) / 24일(목) 20-22시 하남종합"), ["2026-12-18", "2026-12-24"])
        self.assertEqual(self.dates("2026.12.13, 20(일) 오전 8~11시 남양주"), ["2026-12-13", "2026-12-20"])
        self.assertEqual(self.dates("20일 27일 오후경기 초청합니다"), ["2026-12-20", "2026-12-27"])

    def test_month_day_and_full_date_lists(self):
        self.assertEqual(self.dates("12/21, 12/28 월요일 20~22 마도근린공원"), ["2026-12-21", "2026-12-28"])
        self.assertEqual(self.dates("1월달 일요일 성남 경기 초청합니다. (1/10,17,24)"), ["2027-01-10", "2027-01-17", "2027-01-24"])
        self.assertEqual(self.dates("26.12.13(일) / 26.12.27(일) 14-16시 노량진축구장"), ["2026-12-13", "2026-12-27"])

    def test_a_list_can_cross_into_the_next_year(self):
        self.assertEqual(self.dates("12월30일/1월6일/1월20일 수요일 20시~22시 축구 초청합니다."), ["2026-12-30", "2027-01-06", "2027-01-20"])
        self.assertEqual(self.dates("12/25, 1/1일 8-10시 노량진 초청드립니다"), ["2026-12-25", "2027-01-01"])

    def test_and_joins_two_months_across_a_time_range(self):
        self.assertEqual(self.dates("12월 28일 월 20-22시 및 1월 11,25일(월) 20-22시 하남종합운동장"),
                         ["2026-12-28", "2027-01-11", "2027-01-25"])

    def test_dates_in_a_parenthesis_that_holds_nothing_else(self):
        d = ["2026-12-13", "2026-12-20", "2026-12-27"]
        self.assertEqual(self.dates("12월 매주 일요일 다산체육공원축구장 13~16시 초청합니다 (13.20.27일)"), d)
        self.assertEqual(self.dates("12월 일요일 저녁 20시-22시 계양유소년축구장 초청합니다. (13일, 20일, 27일)"), d)
        self.assertEqual(self.dates("27년 1월 경기 초청합니다 (9일, 23일)", "2026-12-12"), ["2027-01-09", "2027-01-23"])
        # 첫 날짜는 가장 먼저 적힌 12/13이고, 괄호의 목록이 나머지를 더한다
        self.assertEqual(self.dates("12. 13.(일) 20시 - 22시 계양유소년축구장 초청합니다. (12월 20일, 27일)"), d)

    def test_exchange_offers_are_not_match_dates(self):
        # 괄호에 다른 말이 섞인 날짜는 교환 제안이다
        for title in (
            "12월13일 오전06-08시 초청해주세요 (12월20일 구장보유중)",
            "12월20일 오전6시8시 용마잔디구장 초청합니다 (27일교환 가능)",
            "12월13일 일 오후1시-3시 (27일 교환경기로 초청해주실팀) 모십니다",
            "19일 토요일 오전경기 초청부탁드립니다 (26일교환가능)",
            "[완료] 12월12일(토) 오전 07-09시 아차산배수지공원 초청합니다 (12월 19일 토요일 오전 6~10시 사이 경기 교환우선",
        ):
            self.assertEqual(len(self.dates(title)), 1, title)

    def test_periods_in_a_parenthesis_are_not_dates(self):
        self.assertEqual(self.dates("[부천]1/12(화),26(화) 21시~23시 구장으로 둘째주(4~7일),넷째주(18일~21일) 교환매치 구합니다."),
                         ["2027-01-12", "2027-01-26"])

    def test_times_after_a_date_are_not_more_dates(self):
        for title in ("12월 13일, 20시 초청", "12/13, 20~22시 초청", "12월 13일 / 20:00~22:00 / 구장", "12월 13일 20-22시"):
            self.assertEqual(self.dates(title), ["2026-12-13"], title)

    def test_a_date_whose_weekday_does_not_match_is_dropped(self):
        # "수요일"인데 12/29는 화요일이다. 첫 날짜 외의 날짜만 요일로 거른다
        self.assertEqual(self.dates("12/16일,23일,29,30일 수요일 팀업캠퍼스 20-22시"), ["2026-12-16", "2026-12-23", "2026-12-30"])

    def test_each_date_may_carry_its_own_weekday(self):
        self.assertEqual(self.dates("12월 27일(일) / 30일(수) 21-23시 율도B 매치초청"), ["2026-12-27", "2026-12-30"])
        # 둘째 날짜의 요일이 틀리면(24일은 목요일) 그 날짜만 빠진다
        self.assertEqual(self.dates("12월 18일(금) / 24일(수) 20-22시 하남종합"), ["2026-12-18"])

    def test_at_most_eight_dates(self):
        title = "12월 1일, 2일, 3일, 4일, 5일, 6일, 7일, 8일, 9일, 10일 매치"
        self.assertEqual(len(self.dates(title)), 8)

    def test_dates_are_distinct_and_not_repeated(self):
        self.assertEqual(self.dates("12월 13일, 13일 매치"), ["2026-12-13"])


class TimeRangeTest(unittest.TestCase):
    def check(self, title, start, end):
        self.assertEqual(extract_time_range(title), (start, end), title)

    def test_colon_range(self):
        self.check("12월 일요일 18:00-20:00 하남보조구장", "18:00", "20:00")
        self.check("26.12.17(목)/19:00~22:00/조리체육공원", "19:00", "22:00")
        self.check("2026.11.28(토)/오전 06:00~10:00/파주", "06:00", "10:00")

    def test_hour_range_with_si(self):
        self.check("12/06(일) 11시-13시 초청", "11:00", "13:00")
        self.check("2026.12.13(일) 13시~16시_고양 백석구장", "13:00", "16:00")

    def test_hour_range_trailing_si(self):
        self.check("12/26 토 7-10시 별무리", "07:00", "10:00")
        self.check("12월 6일 (일) 19~22시 매치", "19:00", "22:00")

    def test_bare_hour_range(self):
        self.check("12/6 일 18-20 김포 신곡축구장", "18:00", "20:00")
        self.check("12월 12일(토) 오전 06-08 용마폭포공원", "06:00", "08:00")
        self.check("12.13 매칭 초청합니다(16-18)", "16:00", "18:00")

    def test_am_pm(self):
        self.check("2026.12.13, 20(일) 오전 8~11시 남양주", "08:00", "11:00")
        self.check("12월 6일 일요일 오후2시~4시 하남 감일동", "14:00", "16:00")
        self.check("구리왕숙 12월13일 오후5시-7시 초청", "17:00", "19:00")

    def test_24h_with_pm_marker_is_not_shifted_twice(self):
        self.check("6일일요일오후14시16시하남종합운동장", "14:00", "16:00")

    def test_adjacent_hours_without_separator(self):
        self.check("12월19일 토요일 오전10시12시 김포걸포공원", "10:00", "12:00")
        self.check("12월 13일 일요일 20시22시 신곡축구장", "20:00", "22:00")

    def test_minutes(self):
        self.check("고양)3일 목 20-22시15분 9대9 무료 초청", "20:00", "22:15")

    def test_no_marker_small_hours_are_afternoon(self):
        self.check("12/13 구리 5~7시 초청", "17:00", "19:00")
        self.check("12/13 구리 2~4시 초청", "14:00", "16:00")

    def test_no_marker_morning_hours_stay_morning(self):
        self.check("12/13 6~8시 초청", "06:00", "08:00")
        self.check("12/13 7~10시 초청", "07:00", "10:00")

    def test_end_midnight(self):
        self.check("12/13 22~24시 초청", "22:00", "24:00")

    def test_end_crossing_noon(self):
        self.check("12/13 오전 11~1시 초청", "11:00", "13:00")

    def test_single_time_is_start_only(self):
        self.check("12월30일 20시 충장근린공원", "20:00", "")
        self.check("12/1 19:00 운정건강공원 매칭팀 구합니다", "19:00", "")
        self.check("(마감)26.12.12(토) 오전6시 다산체육공원", "06:00", "")

    def test_unknown_time(self):
        self.check("12월 27일 상대팀 구합니다~!", "", "")
        self.check("이번주 상대팀 구합니다~", "", "")

    def test_duration_is_not_a_time(self):
        self.check("12/13 2시간 경기 상대팀 구합니다", "", "")


class TimeEdgeCaseTest(unittest.TestCase):
    """실제 제목에서 찾은 표기 흔들림. 2026-12 전수 점검에서 나온 사례들이다."""

    def check(self, title, start, end):
        self.assertEqual(extract_time_range(title), (start, end), title)

    def test_stray_colon_before_range_separator(self):
        # 예전에는 뒤의 21:00만 잡혀 시작이 21:00으로 나왔다
        self.check("12/19 19:00:-21:00", "19:00", "21:00")

    def test_spaces_around_colon(self):
        # 예전에는 "00 ~ 11"을 숫자 범위로 읽어 시작이 00:00으로 나왔다
        self.check("2026년 12월 20일 일요일 08 : 00 ~ 11 : 00 축구 매치 구합니다(경복대학교 남양주캠퍼스)", "08:00", "11:00")
        self.check("12/1 19 : 30 운정건강공원 매칭팀 구합니다", "19:30", "")

    def test_two_digit_range_glued_to_korean(self):
        self.check("12/12(토) 초안산12-14 초청합니다", "12:00", "14:00")
        self.check("12/27일 일요일 20-22의정부직동구장 초청합니다.", "20:00", "22:00")
        self.check("[마감]12/13 일요일 용담근린16-18", "16:00", "18:00")
        self.check("12/18 동구구민운동장21-23 초청합니다", "21:00", "23:00")
        self.check("(마감) 12월11일(금) 남동20-22 초청합니다.", "20:00", "22:00")
        self.check("12/20일 14-16삼산체육관 초청합니다", "14:00", "16:00")

    def test_numbers_next_to_units_are_not_times(self):
        self.check("12월 12-14일 매칭 상대팀 구합니다", "", "")
        self.check("고양 20-22명 모집합니다", "", "")
        self.check("초등 10-12세 유소년 매치 초청", "", "")
        self.check("12월 13-14일 이틀간 초청", "", "")

    def test_numbers_inside_dates_and_codes_are_not_times(self):
        self.check("12/12-14 대회 참가팀 모집", "", "")
        self.check("연락처 010-1234-5678 상대팀 구함", "", "")

    def test_evening_words_make_small_hours_pm(self):
        # 예전에는 "저녁 9-11시"가 09:00~11:00 '오전'으로 나왔다
        self.check("12월 13일 일요일 저녁 9-11시 아차산배수지 초청합니다.", "21:00", "23:00")
        self.check("12월20일(일) 저녁8시-10시 용마폭포공원 매칭초청합니다.", "20:00", "22:00")
        self.check("12/20 일요일 저녁6-8시 우장산축구장 초청", "18:00", "20:00")
        self.check("12월13일 저녁 9시 아차산배수지 초청드립니다.", "21:00", "")
        self.check("12/15 야간 9~11시 초청", "21:00", "23:00")
        self.check("12/15 심야 10시-11시 초청", "22:00", "23:00")
        self.check("12월 15일 화요일 밤9-11 왕숙체육공원 초청합니다", "21:00", "23:00")

    def test_evening_word_does_not_change_24h_or_explicit_times(self):
        self.check("12월 20일 20시-22시 (저녁) 고려대 녹지운동장", "20:00", "22:00")
        self.check("12/13 저녁 20~22시 초청", "20:00", "22:00")
        self.check("12/13 저녁 18:00~20:00 초청", "18:00", "20:00")
        # 오전/오후를 직접 쓴 시각이 우선한다
        self.check("12/13 오전 6시 또는 저녁 8시 가능", "06:00", "")
        self.check("12/13 저녁 오후 7시~9시 초청", "19:00", "21:00")

    def test_evening_range_cannot_cross_midnight(self):
        self.check("12/15 밤 11시-1시 초청", "23:00", "")

    def test_morning_words_keep_small_hours_in_the_morning(self):
        self.check("12/13 새벽 5~7시 초청", "05:00", "07:00")
        self.check("12/13 아침 6-8시 초청", "06:00", "08:00")
        # 새벽/아침 단어가 없으면 기존대로 1~5시는 오후로 본다
        self.check("12/13 5~7시 초청", "17:00", "19:00")

    def test_conflicting_day_part_words_fall_back_to_default(self):
        self.check("12/13 아침 또는 저녁 5~7시 초청", "17:00", "19:00")

    def test_time_band_follows_the_corrected_start(self):
        band = lambda title: classify_time_band(extract_time_range(title)[0])  # noqa: E731
        self.assertEqual(band("12월 13일 일요일 저녁 9-11시 아차산배수지"), "저녁")
        self.assertEqual(band("12/20 일요일 저녁6-8시 우장산축구장"), "저녁")


class FormatTest(unittest.TestCase):
    def test_format(self):
        self.assertEqual(format_time_range("20:00", "23:00"), "20:00~23:00")
        self.assertEqual(format_time_range("20:00", ""), "20:00~")
        self.assertEqual(format_time_range("", ""), "")

    def test_extract_time_display(self):
        self.assertEqual(extract_time("12/6 일 18-20 김포"), "18:00~20:00")
        self.assertEqual(extract_time("12월30일 20시 충장근린공원"), "20:00~")
        self.assertEqual(extract_time("상대팀 구합니다"), "")


class TimeBandTest(unittest.TestCase):
    def test_boundaries(self):
        # 오전: 11시 시작까지, 낮: 17시 시작까지, 그 이후는 저녁
        cases = {
            "00:00": "오전", "06:00": "오전", "11:00": "오전", "11:59": "오전",
            "12:00": "낮", "13:30": "낮", "17:00": "낮", "17:59": "낮",
            "18:00": "저녁", "20:00": "저녁", "23:00": "저녁",
        }
        for start, band in cases.items():
            self.assertEqual(classify_time_band(start), band, start)

    def test_unknown_start_has_no_band(self):
        self.assertEqual(classify_time_band(""), "")

    def test_band_uses_start_time_only(self):
        # 11시에 시작해 낮까지 이어져도 시작 기준으로 오전, 17시 시작은 낮
        band = lambda title: classify_time_band(extract_time_range(title)[0])  # noqa: E731
        self.assertEqual(band("12/6 11시-13시 초청"), "오전")
        self.assertEqual(band("12월 13일 오후5시-7시 초청"), "낮")
        self.assertEqual(band("12월 6일 (일) 19~22시 매치"), "저녁")
        self.assertEqual(band("12월 6일 일요일 오후2시~4시"), "낮")

    def test_config_is_well_formed(self):
        uppers = [upper for _, upper in TIME_BANDS]
        self.assertEqual(uppers, sorted(uppers))
        self.assertEqual(uppers[-1], 24)  # 하루 전체를 덮는다
        for hour in range(24):
            self.assertTrue(classify_time_band(f"{hour:02d}:00"), hour)


class EnrichTest(unittest.TestCase):
    def test_enrich_fills_normalized_fields(self):
        posts = parsing.enrich([
            {"title": "1/3 일 20-22 파주 탄현체육공원 초청합니다", "created": "2026-12-28"},
            {"title": "12월 토요일 오전 상대팀 구합니다", "created": "2026-11-30"},
        ])
        a, b = posts
        self.assertEqual(
            (a["match_date"], a["start_time"], a["end_time"], a["match_time"], a["time_band"]),
            ("2027-01-03", "20:00", "22:00", "20:00~22:00", "저녁"),
        )
        self.assertEqual(
            (b["match_date"], b["start_time"], b["end_time"], b["match_time"], b["time_band"]),
            ("", "", "", "", ""),
        )


if __name__ == "__main__":
    unittest.main()
