"""viewer/render.py (카드·날짜 헤더·칩·KPI HTML) 테스트. streamlit 없이 돈다.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import sys
import textwrap
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from viewer import data, render, styles  # noqa: E402

INTENTS = ["상대구함", "양도", "초청원함"]
# 출처 칸에 나오는 로고 + 카페 이름(naver_cafe → 모두의풋살, daum_cafe → 서경축구클럽)
NAVER_LABEL = '<span class="src-logo src-naver" aria-hidden="true"></span>모두의풋살'
DAUM_LABEL = '<span class="src-logo src-daum" aria-hidden="true"></span>서경축구클럽'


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


def folded(url, created="2026-12-15", source="daum_cafe", title="12/26 용마폭포공원축구장", intent="상대구함"):
    """카드 안에 접힌 글 한 건(reposts·similars의 항목)."""
    return {"created": created, "url": url, "source": source, "title": title, "intent": intent}


class DupsDetailsTest(unittest.TestCase):
    def test_no_reposts_gives_empty_string(self):
        self.assertEqual(render.build_dups_details([]), "")

    def test_lists_each_repost_with_short_date_title_and_link(self):
        html = render.build_dups_details([
            folded("https://a/1", title="첫 글"),
            folded("https://a/2", created="2026-12-09", source="naver_cafe", title="둘째 글"),
        ], INTENTS)
        self.assertIn("2번 더 올라왔어요", html)
        self.assertIn('href="https://a/1"', html)
        self.assertIn("12/15 · " + DAUM_LABEL, html)
        self.assertIn("12/9 · " + NAVER_LABEL, html)
        self.assertNotIn("daum_cafe", html)
        self.assertNotIn("naver_cafe", html)
        self.assertEqual(html.count('class="dup-row"'), 2)  # 접힌 글마다 한 줄
        self.assertIn("첫 글", html)
        self.assertIn("둘째 글", html)

    def test_each_row_shows_its_intent_badge(self):
        html = render.build_dups_details([folded("https://a/1", intent="양도")], INTENTS)
        self.assertIn('badge badge-cat-2">양도', html)

    def test_unreadable_date_is_shown_as_is(self):
        html = render.build_dups_details([folded("https://a/1", created=None)])
        self.assertIn("None · " + DAUM_LABEL, html)

    def test_title_and_url_cannot_inject_html(self):
        html = render.build_dups_details([folded('https://a/1"><script>', title="<b>글</b> & 글")])
        self.assertNotIn("<script>", html)
        self.assertNotIn("<b>", html)
        self.assertIn("&lt;b&gt;글&lt;/b&gt; &amp; 글", html)

    def test_a_row_without_a_title_still_renders(self):
        self.assertIn('class="dup-row"', render.build_dups_details([{"created": "2026-12-15", "url": "u", "source": "daum_cafe"}]))


class SimilarDetailsTest(unittest.TestCase):
    def test_no_similars_gives_empty_string(self):
        self.assertEqual(render.build_similar_details([]), "")

    def test_lists_each_similar_post_with_its_intent(self):
        html = render.build_similar_details([
            folded("https://a/1", intent="기타", title="기타 글"),
            folded("https://a/2", intent="양도", title="양도 글"),
        ], INTENTS)
        self.assertIn("비슷한 경기 2건", html)
        self.assertIn("mc-similar", html)
        self.assertEqual(html.count('class="dup-row"'), 2)
        self.assertIn(">기타<", html)
        self.assertIn('badge badge-cat-2">양도', html)


class SourceLabelTest(unittest.TestCase):
    """출처는 사이트 로고 + 카페 이름으로 보여 준다(source 값 naver_cafe·daum_cafe는 화면에 나오지 않는다)."""

    def test_naver_shows_the_naver_logo_and_its_cafe_name(self):
        self.assertEqual(render.source_label("naver_cafe"), NAVER_LABEL)

    def test_daum_shows_the_daum_logo_and_its_cafe_name(self):
        self.assertEqual(render.source_label("daum_cafe"), DAUM_LABEL)

    def test_an_unknown_source_is_shown_as_it_is_without_a_logo(self):
        self.assertEqual(render.source_label("kakao_cafe"), "kakao_cafe")
        self.assertNotIn("src-logo", render.source_label("kakao_cafe"))

    def test_an_unknown_source_is_escaped(self):
        label = render.source_label('<img src=x onerror="1">')
        self.assertNotIn("<img", label)
        self.assertIn("&lt;img", label)

    def test_a_missing_source_is_blank_not_the_word_nan(self):
        for value in (None, float("nan"), pd.NA, ""):
            self.assertEqual(render.source_label(value), "", repr(value))

    def test_the_card_shows_the_label_in_the_source_corner(self):
        naver = render.build_match_card(card_row(source="naver_cafe"), INTENTS)
        daum = render.build_match_card(card_row(source="daum_cafe"), INTENTS)
        self.assertIn(f'<div class="mc-src">{NAVER_LABEL}</div>', naver)
        self.assertIn(f'<div class="mc-src">{DAUM_LABEL}</div>', daum)
        for html in (naver, daum):
            self.assertNotIn("naver_cafe", html)
            self.assertNotIn("daum_cafe", html)

    def test_a_card_without_a_source_has_an_empty_corner_and_no_nan(self):
        html = render.build_match_card(card_row(source=None), INTENTS)
        self.assertIn('<div class="mc-src"></div>', html)
        self.assertNotIn("nan", html.lower().replace("naver", ""))

    def test_the_card_stays_one_markdown_safe_line_with_a_logo(self):
        html = render.build_match_card(card_row(source="naver_cafe"), INTENTS)
        self.assertEqual(markdown_safe_problems(html), [])


class LogoCssTest(unittest.TestCase):
    """로고 그림은 카드마다 싣지 않고 CSS에 한 번만 들어간다(styles.py)."""

    def test_each_source_logo_has_a_css_rule_with_an_embedded_png(self):
        for _, (logo, _name) in render.SOURCE_LABELS.items():
            self.assertRegex(styles.APP_CSS, rf"\.src-{logo} \{{ background-image: url\(data:image/png;base64,[A-Za-z0-9+/=]+\); \}}")

    def test_logo_files_are_small_real_pngs(self):
        for _, (logo, _name) in render.SOURCE_LABELS.items():
            raw = (Path(styles.__file__).parent / "assets" / f"{logo}.png").read_bytes()
            self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n", logo)
            self.assertLess(len(raw), 10_000, logo)  # 사이트 로고는 작은 아이콘이다

    def test_the_logo_is_in_the_page_once_not_once_per_card(self):
        cards = "".join(render.build_match_card(card_row(url=f"https://x/{i}", source="naver_cafe"), INTENTS) for i in range(50))
        self.assertNotIn("base64", cards)
        self.assertEqual(styles.APP_CSS.count(".src-naver {"), 1)


class MatchCardTest(unittest.TestCase):
    def test_open_card_shows_time_venue_intent_and_open_badge(self):
        html = render.build_match_card(card_row(), INTENTS)
        for text in ("20:00~22:00", "용마폭포공원축구장", "상대구함", "badge-cat-1", "모집중", 'href="https://cafe.example/1"'):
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
        reposts = [folded("https://a/1")]
        self.assertIn("mc-dups", render.build_match_card(card_row(reposts=reposts), INTENTS))
        self.assertNotIn("mc-dups", render.build_match_card(card_row(), INTENTS))

    def test_similar_block_comes_after_the_same_match_block(self):
        html = render.build_match_card(
            card_row(reposts=[folded("https://a/1")], similars=[folded("https://a/2", intent="기타")]), INTENTS)
        self.assertLess(html.index("같은 경기로 이전에 1번 더 올라왔어요"), html.index("비슷한 경기 1건"))

    def test_similar_block_alone_and_card_without_the_field(self):
        html = render.build_match_card(card_row(similars=[folded("https://a/2", intent="기타")]), INTENTS)
        self.assertIn("비슷한 경기 1건", html)
        self.assertNotIn("같은 경기로 이전에", html)
        self.assertNotIn("비슷한 경기", render.build_match_card(card_row(), INTENTS))  # similars 열이 없는 행도 그려진다


def markdown_safe_problems(html: str) -> list:
    """st.markdown에 HTML로 넣을 문자열에서 마크다운이 HTML로 읽지 않을 줄을 찾는다.

    마크다운은 HTML 블록을 빈 줄에서 끝내고, 그 뒤의 4칸 이상 들여쓴 줄을 코드 블록으로 읽는다. Streamlit은 본문의
    공통 들여쓰기를 지운 뒤 넘기므로, 줄 하나라도 맨 앞 칸에서 시작하면 지워지는 들여쓰기가 없어진다. 그래서 모든 줄이
    들여쓰기 없이 "<"로 시작하고 빈 줄이 없어야 한다(어느 줄이 깨져도 나머지가 코드로 보이지 않는다)."""
    problems = []
    for i, line in enumerate(html.split("\n")):
        if not line.strip():
            problems.append(f"{i}번째 줄이 빈 줄이다")
        elif line != line.lstrip():
            problems.append(f"{i}번째 줄이 들여쓰기로 시작한다: {line[:40]!r}")
        elif not line.startswith("<"):
            problems.append(f"{i}번째 줄이 HTML 태그가 아니라 글자로 시작한다: {line[:40]!r}")
    return problems


# 줄바꿈·탭·CR·줄 구분 문자가 든 제목. 실제 글 중에도 있다("\n12/8(화),  12/22(화)\n20:00~22:00 …")
BREAKING_TITLES = (
    "\n12/8(화),  12/22(화)\n20:00~22:00 은평구립구장 매치 상대팀 초청합니다",
    "12/14(월) 18~20시 효창공원 매치구합니다\n",
    "첫 줄\n\n빈 줄 다음 줄\n    네 칸 들여쓴 줄",
    "탭\t과 CR\r과 줄 구분 과 NEL\u0085과 NBSP 뒤",
)


class LineBreakSafetyTest(unittest.TestCase):
    """제목에 줄바꿈이 있어도 카드 HTML이 화면에 소스로 나오지 않는다."""

    def entry(self, title):
        return {"created": "2026-12-15", "url": "https://a/1", "source": "daum_cafe", "title": title, "intent": "상대구함"}

    def test_a_card_is_a_single_line_whatever_the_title_holds(self):
        for title in BREAKING_TITLES:
            html = render.build_match_card(
                card_row(title=title, reposts=[self.entry(title)], similars=[self.entry(title)]), INTENTS)
            self.assertNotIn("\n", html, repr(title))
            self.assertNotIn("\r", html, repr(title))
            self.assertNotIn(" ", html, repr(title))

    def test_whitespace_in_a_title_collapses_to_single_spaces(self):
        html = render.build_match_card(card_row(title="\n12/8(화),  12/22(화)\n20:00~22:00 은평구립구장"), INTENTS)
        self.assertIn('<div class="mc-title">12/8(화), 12/22(화) 20:00~22:00 은평구립구장</div>', html)

    def test_the_list_has_no_blank_or_indented_lines_for_any_title(self):
        rows = []
        for i, title in enumerate(BREAKING_TITLES * 2):
            # 접힌 글이 있는 카드와 없는 카드를 섞는다: 없는 카드는 예전에 빈 줄을 남겼다
            extra = {"reposts": [self.entry(title)]} if i % 2 else {}
            rows.append(card_row(url=f"https://x/{i}", title=title, match_dt=date(2026, 12, 12 + i % 3), **extra))
        html = render.build_match_list(pd.DataFrame(rows), INTENTS, date(2026, 12, 12))
        self.assertEqual(markdown_safe_problems(html), [])
        # Streamlit이 넘기기 전에 하는 정리(들여쓰기 제거·앞뒤 공백 제거)가 아무것도 바꾸지 않는다
        self.assertEqual(textwrap.dedent(html).strip(), html)

    def test_the_real_sample_renders_without_blank_or_indented_lines(self):
        df = data.build_frame(data.load_posts(data.SAMPLE_JSON))
        html = render.build_match_list(df, INTENTS, date(2026, 12, 12))
        self.assertEqual(markdown_safe_problems(html), [])

    def test_markup_characters_in_a_title_are_escaped(self):
        html = render.build_match_card(card_row(title='<img src=x onerror="a()"> & "따옴표"'), INTENTS)
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img src=x onerror=&quot;a()&quot;&gt; &amp; &quot;따옴표&quot;", html)


class MissingValueTest(unittest.TestCase):
    """장소·시간을 모르는 글은 "장소 미정"·"시간 미정"으로 보인다. 값이 None이든 NaN이든 같다."""

    def test_none_nan_and_na_show_the_placeholders(self):
        for missing in (None, float("nan"), pd.NA):
            html = render.build_match_card(card_row(std_name=missing, match_time=missing), INTENTS)
            self.assertIn("장소 미정", html, repr(missing))
            self.assertIn("시간 미정", html, repr(missing))
            self.assertNotIn(">nan<", html, repr(missing))

    def test_known_values_are_shown_and_stripped(self):
        html = render.build_match_card(card_row(std_name=" 용마폭포공원축구장 ", match_time=" 20:00~22:00 "), INTENTS)
        self.assertIn('<div class="mc-venue">용마폭포공원축구장</div>', html)
        self.assertIn('<span class="t">20:00~22:00</span>', html)

    def test_posts_without_a_venue_read_from_json_render_as_a_placeholder(self):
        # None은 DataFrame을 만들 때 NaN이 될 수 있으므로(pandas 3) 실제 읽기 경로로 확인한다
        df = data.build_frame(data.load_posts(data.SAMPLE_JSON))
        unmapped = df[df["std_name"].isna()]
        self.assertFalse(unmapped.empty)  # 샘플에 장소 없는 글이 없으면 이 확인이 아무것도 보지 못한다
        html = render.build_match_list(unmapped, INTENTS, date(2026, 12, 12))
        self.assertIn("장소 미정", html)
        self.assertNotIn(">nan<", html)


class MultiDateBadgeTest(unittest.TestCase):
    def test_card_of_a_multi_date_post_says_which_date_it_is(self):
        html = render.build_match_card(card_row(date_index=1, date_count=3), INTENTS)
        self.assertIn("badge-multi", html)
        self.assertIn("📅 2/3", html)
        self.assertIn("이 글에 적힌 경기 날짜 3개 중 2번째", html)

    def test_single_date_card_and_a_row_without_the_fields_have_no_badge(self):
        self.assertNotIn("badge-multi", render.build_match_card(card_row(date_index=0, date_count=1), INTENTS))
        self.assertNotIn("badge-multi", render.build_match_card(card_row(), INTENTS))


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


class HeaderNoteTest(unittest.TestCase):
    """상단 안내 문구. 마우스를 올려야 뜨는 도움말이 아니라 화면에 늘 보이는 글자로 쓴다."""

    TODAY = date(2026, 12, 31)

    def test_crawl_range_note_says_from_which_day_to_today_and_that_it_is_the_posting_date(self):
        note = render.crawl_range_note(date(2026, 12, 1), self.TODAY)
        self.assertEqual(
            note,
            "12월 1일 이후부터 오늘까지 작성된 글을 수집합니다. 글을 올린 날짜 기준이며 경기 날짜와는 무관합니다.",
        )

    def test_crawl_range_note_follows_the_chosen_day(self):
        self.assertTrue(render.crawl_range_note(date(2026, 12, 25), self.TODAY).startswith("12월 25일 이후부터 오늘까지"))
        self.assertTrue(render.crawl_range_note(self.TODAY, self.TODAY).startswith("12월 31일 이후부터 오늘까지"))

    def test_crawl_range_note_adds_the_year_for_another_year(self):
        note = render.crawl_range_note(date(2025, 12, 20), date(2026, 1, 5))
        self.assertTrue(note.startswith("2025년 12월 20일 이후부터 오늘까지"))

    def test_data_range_note_in_the_same_year(self):
        note = render.data_range_note((date(2026, 12, 2), date(2026, 12, 16)), 2893, self.TODAY)
        self.assertEqual(note, "12월 2일부터 12월 16일까지 작성된 글 2,893건 중에서 보여 줍니다.")

    def test_data_range_note_for_a_single_day(self):
        note = render.data_range_note((date(2026, 12, 16), date(2026, 12, 16)), 20, self.TODAY)
        self.assertEqual(note, "12월 16일에 작성된 글 20건 중에서 보여 줍니다.")

    def test_data_range_note_adds_the_year_once_when_the_data_is_from_last_year(self):
        note = render.data_range_note((date(2026, 12, 2), date(2026, 12, 16)), 2893, date(2027, 1, 1))
        self.assertEqual(note, "2026년 12월 2일부터 12월 16일까지 작성된 글 2,893건 중에서 보여 줍니다.")

    def test_data_range_note_adds_both_years_when_the_range_crosses_a_new_year(self):
        note = render.data_range_note((date(2026, 12, 28), date(2027, 1, 3)), 50, date(2027, 1, 4))
        self.assertEqual(note, "2026년 12월 28일부터 2027년 1월 3일까지 작성된 글 50건 중에서 보여 줍니다.")

    def test_data_range_note_without_a_readable_range_still_gives_the_count(self):
        self.assertEqual(render.data_range_note(None, 1200, self.TODAY), "전체 글 1,200건 중에서 보여 줍니다.")

    def test_notes_avoid_the_tilde_that_markdown_reads_as_strikethrough(self):
        notes = [
            render.crawl_range_note(date(2026, 12, 1), self.TODAY),
            render.data_range_note((date(2026, 12, 2), date(2026, 12, 16)), 10, self.TODAY),
        ]
        for note in notes:
            self.assertNotIn("~", note)


class ChipsAndKpiTest(unittest.TestCase):
    def test_no_chips_gives_empty_string(self):
        self.assertEqual(render.build_filter_chips([]), "")

    def test_chips_mark_the_accent_one(self):
        html = render.build_filter_chips([("📍", "고양시 +1", True), ("🌙", "19시 이후", False)])
        self.assertEqual(html.count("filter-chip"), 3)  # 컨테이너 filter-chips + 칩 2개
        self.assertIn('filter-chip accent"', html)
        self.assertIn("고양시 +1", html)
        self.assertIn("19시 이후", html)

    def test_chip_text_is_escaped_because_users_type_the_venue_search(self):
        html = render.build_filter_chips([("🥅", '장소 <b onclick="x()">백운</b> & "a"', False)])
        self.assertNotIn("<b", html)
        self.assertIn("&lt;b onclick=", html)
        self.assertIn("&amp;", html)
        self.assertEqual(html.count("<span"), 2)  # 칩 안에 새로 생긴 태그가 없다

    def test_chip_text_stays_on_one_line_and_the_html_is_markdown_safe(self):
        html = render.build_filter_chips([("🥅", "장소 백운\n\n   공원", False)])
        self.assertEqual(markdown_safe_problems(html), [])
        self.assertNotIn("\n", html)
        self.assertIn("장소 백운 공원", html)  # 줄바꿈·연속 공백은 공백 하나로

    def test_kpi_row_shows_the_three_numbers(self):
        html = render.build_kpi_row(12, 9, 4)
        self.assertEqual(html.count("kpi-card"), 3)
        for value in (">12<", ">9<", ">4<"):
            self.assertIn(value, html)


if __name__ == "__main__":
    unittest.main()
