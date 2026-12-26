"""viewer/render.py (카드·날짜 헤더·칩·KPI HTML) 테스트. streamlit 없이 돈다.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from viewer import render  # noqa: E402

INTENTS = ["상대구함", "양도", "초청원함"]


def card_row(**kw):
    row = {
        "url": "https://cafe.example/1", "title": "12/26 용마폭포공원축구장", "match_time": "20:00~22:00",
        "start_time": "20:00", "std_name": "용마폭포공원축구장", "intent": "상대구함", "is_closed": False,
        "reposts": [], "source": "daum_cafe", "match_dt": date(2026, 12, 26),
    }
    row.update(kw)
    return pd.Series(row)


class IntentBadgeTest(unittest.TestCase):
    def test_slot_follows_position_in_the_ordered_intents(self):
        self.assertEqual(render.intent_badge_class("상대구함", INTENTS), "badge-cat-1")
        self.assertEqual(render.intent_badge_class("초청원함", INTENTS), "badge-cat-3")

    def test_unknown_intent_uses_the_last_slot(self):
        self.assertEqual(render.intent_badge_class("없는의도", INTENTS), "badge-cat-8")

    def test_slots_wrap_after_the_eighth(self):
        many = [f"의도{i}" for i in range(10)]
        self.assertEqual(render.intent_badge_class("의도8", many), "badge-cat-1")


class DayHeaderTest(unittest.TestCase):
    TODAY = date(2026, 12, 26)  # 토요일

    def test_undated_group(self):
        self.assertEqual(render.day_header_label(None, self.TODAY), "📌 날짜 미정")

    def test_label_has_weekday_and_today_or_tomorrow_chip(self):
        today = render.day_header_label(self.TODAY, self.TODAY)
        self.assertTrue(today.startswith("12월 26일 토요일"))
        self.assertIn("오늘", today)
        tomorrow = render.day_header_label(date(2026, 12, 27), self.TODAY)
        self.assertTrue(tomorrow.startswith("12월 27일 일요일"))
        self.assertIn("내일", tomorrow)

    def test_other_days_have_no_chip(self):
        self.assertNotIn("day-chip", render.day_header_label(date(2026, 12, 30), self.TODAY))
        self.assertNotIn("day-chip", render.day_header_label(date(2026, 12, 25), self.TODAY))


class DupsDetailsTest(unittest.TestCase):
    def test_no_reposts_gives_empty_string(self):
        self.assertEqual(render.build_dups_details([]), "")

    def test_lists_each_repost_with_short_date_and_link(self):
        html = render.build_dups_details([
            {"created": "2026-12-15", "url": "https://a/1", "source": "daum_cafe"},
            {"created": "2026-12-09", "url": "https://a/2", "source": "naver_cafe"},
        ])
        self.assertIn("2번 더 올라왔어요", html)
        self.assertIn('href="https://a/1"', html)
        self.assertIn("12/15 · daum_cafe", html)
        self.assertIn("12/9 · naver_cafe", html)

    def test_unreadable_date_is_shown_as_is(self):
        html = render.build_dups_details([{"created": None, "url": "https://a/1", "source": "daum_cafe"}])
        self.assertIn("None · daum_cafe", html)


class MatchCardTest(unittest.TestCase):
    def test_open_card_shows_time_venue_intent_and_open_badge(self):
        html = render.build_match_card(card_row(), INTENTS)
        for text in ("20:00~22:00", "용마폭포공원축구장", "상대구함", "badge-cat-1", "모집중", "daum_cafe", 'href="https://cafe.example/1"'):
            self.assertIn(text, html)
        self.assertNotIn("match-card closed", html)

    def test_closed_card(self):
        html = render.build_match_card(card_row(is_closed=True), INTENTS)
        self.assertIn("match-card closed", html)
        self.assertIn("마감", html)
        self.assertNotIn("모집중", html)

    def test_missing_time_and_venue_show_placeholders(self):
        html = render.build_match_card(card_row(match_time="", std_name=None), INTENTS)
        self.assertIn("시간 미정", html)
        self.assertIn("장소 미정", html)

    def test_title_angle_brackets_are_escaped(self):
        html = render.build_match_card(card_row(title="<b>초청</b> 합니다"), INTENTS)
        self.assertIn("&lt;b&gt;초청&lt;/b&gt; 합니다", html)
        self.assertNotIn("<b>", html)

    def test_reposts_render_a_details_block(self):
        reposts = [{"created": "2026-12-15", "url": "https://a/1", "source": "daum_cafe"}]
        self.assertIn("mc-dups", render.build_match_card(card_row(reposts=reposts), INTENTS))
        self.assertNotIn("mc-dups", render.build_match_card(card_row(), INTENTS))


class MatchListTest(unittest.TestCase):
    TODAY = date(2026, 12, 26)

    def test_empty_frame_shows_the_empty_note(self):
        html = render.build_match_list(pd.DataFrame(columns=card_row().index), INTENTS, self.TODAY)
        self.assertIn("empty-note", html)

    def test_groups_by_day_ascending_with_undated_last(self):
        df = pd.DataFrame([
            card_row(url="https://x/undated", match_dt=None, start_time=""),
            card_row(url="https://x/27", match_dt=date(2026, 12, 27)),
            card_row(url="https://x/26", match_dt=date(2026, 12, 26)),
        ])
        html = render.build_match_list(df, INTENTS, self.TODAY)
        self.assertLess(html.index("12월 26일"), html.index("12월 27일"))
        self.assertLess(html.index("12월 27일"), html.index("날짜 미정"))
        self.assertEqual(html.count('class="day-header"'), 3)

    def test_unknown_start_time_goes_last_within_the_day(self):
        df = pd.DataFrame([
            card_row(url="https://x/blank", start_time="", match_time=""),
            card_row(url="https://x/late", start_time="21:00", match_time="21:00~"),
            card_row(url="https://x/early", start_time="09:00", match_time="09:00~"),
        ])
        html = render.build_match_list(df, INTENTS, self.TODAY)
        self.assertLess(html.index("x/early"), html.index("x/late"))
        self.assertLess(html.index("x/late"), html.index("x/blank"))
        self.assertIn("3건", html)


class ChipsAndKpiTest(unittest.TestCase):
    def test_no_chips_gives_empty_string(self):
        self.assertEqual(render.build_filter_chips([]), "")

    def test_chips_mark_the_accent_one(self):
        html = render.build_filter_chips([("📍", "고양시 +1", True), ("🌙", "19시 이후", False)])
        self.assertEqual(html.count("filter-chip"), 3)  # 컨테이너 filter-chips + 칩 2개
        self.assertIn('filter-chip accent"', html)
        self.assertIn("고양시 +1", html)
        self.assertIn("19시 이후", html)

    def test_kpi_row_shows_the_three_numbers(self):
        html = render.build_kpi_row(12, 9, 4)
        self.assertEqual(html.count("kpi-card"), 3)
        for value in (">12<", ">9<", ">4<"):
            self.assertIn(value, html)


if __name__ == "__main__":
    unittest.main()
