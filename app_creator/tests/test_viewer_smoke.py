"""kickoff.py 스모크 테스트: Streamlit AppTest로 화면을 실제로 한 번 그려 본다.

네트워크·서버 없이 돈다. 데이터는 tmp 파일이나 저장소의 posts_sample.json을 쓰므로 로컬의 posts_temp.json과
무관하다. streamlit이 없는 환경에서는 건너뛴다. "게시글 새로고침"은 run_script를 가짜로 바꿔 크롤링하지 않는다.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import json
import os
import re
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

APP_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))

try:
    from streamlit.testing.v1 import AppTest
except ImportError:  # pragma: no cover
    AppTest = None

import parsing  # noqa: E402
from viewer import data, filters, styles, updater  # noqa: E402


@unittest.skipIf(AppTest is None, "streamlit이 설치된 환경에서만 실행한다")
class ViewerSmokeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        # 새로고침 문지기는 서버 전체가 같이 쓰는 모듈 객체라, 테스트끼리 쿨다운이 새지 않게 매번 비운다.
        updater.GATE.reset()
        self.addCleanup(updater.GATE.reset)
        # 로컬 posts_temp.json이 없으면 GitHub data 브랜치를 받으러 가므로, 테스트는 기본으로 원격을 끈다(네트워크 없이 돈다).
        self.enterContext(mock.patch.dict(os.environ, {"KICKOFF_DATA_URL": "off"}))

    def run_app(self, posts_json: Path, click_update=False, interact=None, **patches):
        """data.POSTS_JSON을 posts_json으로 바꿔 놓고 뷰어를 한 번 실행한다(없는 경로면 샘플을 읽는다).
        interact(at)을 주면 첫 실행 뒤에 위젯을 만지고 다시 실행한다. 같은 patch 안에서 돈다."""
        with mock.patch.object(data, "POSTS_JSON", posts_json):
            at = AppTest.from_file(str(APP_DIR / "kickoff.py"), default_timeout=90).run()
            if click_update:
                at.button[0].click()
                at = at.run()
            if interact:
                interact(at)
                at = at.run()
        return at

    def texts(self, elements):
        return [str(e.value) for e in elements]

    @staticmethod
    def pills(at, label):
        found = [b for b in at.get("button_group") if b.label == label]
        return found[0] if found else None

    def first_sido(self, at):
        """시도 칩 중 서울·경기·인천 하나를 (원본 값, 칩에 보이는 약칭)으로. 칩의 options는 약칭으로 나온다."""
        by_short = {short: sido for sido, short in filters.SIDO_SHORT.items()}
        short = next(o for o in self.pills(at, "시도 선택").options if o in by_short)
        return by_short[short], short

    def test_renders_the_sample_without_exceptions(self):
        at = self.run_app(self.tmp / "missing.json")
        self.assertEqual(len(at.exception), 0)
        self.assertTrue(any("샘플 데이터입니다" in t for t in self.texts(at.caption)))
        html = "\n".join(self.texts(at.markdown))
        self.assertIn("hero-eyebrow\">KICKOFF<", html)  # 앱 이름이 히어로에 나온다
        self.assertIn("kpi-row", html)
        self.assertTrue("match-card" in html or "empty-note" in html)

    REFRESH = "🔄 게시글 새로고침"

    def test_refresh_panel_explains_itself_with_visible_text_not_hover_help(self):
        at = self.run_app(self.tmp / "missing.json")
        self.assertEqual(len(at.exception), 0)
        labels = [b.label for b in at.button]
        self.assertIn(self.REFRESH, labels)
        shown = "\n".join(self.texts(at.markdown) + self.texts(at.caption) + labels)
        self.assertNotIn("데이터 업데이트", shown)  # 옛 이름이 어디에도 남지 않는다

        # 마우스를 올려야 뜨는 도움말(help=)은 쓰지 않는다. 모바일에는 hover가 없다.
        self.assertEqual(at.date_input[0].label, "수집 시작일")
        self.assertFalse(at.date_input[0].help)
        self.assertFalse(next(b for b in at.button if b.label == self.REFRESH).help)

        today = date.today()
        explained = [t for t in self.texts(at.caption) if "이후부터 오늘까지 작성된 글을 수집합니다" in t]
        self.assertEqual(len(explained), 1)
        self.assertTrue(explained[0].startswith(f"{today.month}월 1일 이후부터"))  # 기본 시작일은 이번 달 1일
        self.assertIn("경기 날짜와는 무관", explained[0])

    def test_refresh_panel_follows_the_chosen_start_day(self):
        today = date.today()
        picked = today - timedelta(days=3)
        at = self.run_app(self.tmp / "missing.json", interact=lambda a: a.date_input[0].set_value(picked))
        self.assertEqual(len(at.exception), 0)
        year = f"{picked.year}년 " if picked.year != today.year else ""  # 올해가 아니면 연도도 적는다
        expected = f"{year}{picked.month}월 {picked.day}일 이후부터 오늘까지"
        self.assertTrue(any(t.startswith(expected) for t in self.texts(at.caption)), expected)

    def test_header_note_gives_last_update_and_the_span_of_posts_being_viewed(self):
        sample = json.loads(data.SAMPLE_JSON.read_text(encoding="utf-8"))
        for p in sample:
            p["created"] = "2026-12-10"
        sample[0]["created"] = "2026-12-03"
        sample[-1]["created"] = "2026-12-20"
        path = self.tmp / "posts_temp.json"
        path.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")

        at = self.run_app(path)
        self.assertEqual(len(at.exception), 0)
        note = next(t for t in self.texts(at.caption) if "마지막 업데이트" in t)
        self.assertRegex(note, r"마지막 업데이트 \d{4}-\d{2}-\d{2} \d{2}:\d{2}")
        self.assertIn("12월 3일부터", note)
        self.assertIn("12월 20일까지 작성된 글", note)
        self.assertIn(f"글 {len({p['url'] for p in sample}):,}건 중에서", note)

    def test_sample_note_also_gives_the_span_and_names_the_refresh_button(self):
        at = self.run_app(self.tmp / "missing.json")
        note = next(t for t in self.texts(at.caption) if "샘플 데이터입니다" in t)
        self.assertIn("게시글 새로고침을 누르면", note)
        self.assertIn("작성된 글", note)
        self.assertNotIn("마지막 업데이트", note)

    def test_region_starts_as_everywhere_and_sub_regions_follow_the_chosen_sido(self):
        at = self.run_app(self.tmp / "missing.json")
        self.assertTrue(any("[전체 지역]" in t for t in self.texts(at.caption)))  # 기본은 특정 도시로 고정하지 않는다
        self.assertEqual(self.pills(at, "시도 선택").value, [])
        self.assertIsNone(self.pills(at, "시군구 선택"))  # 시도를 고르기 전에는 시군구 칩이 없다

        sido, short = self.first_sido(at)
        at = self.run_app(self.tmp / "missing.json", interact=lambda a: self.pills(a, "시도 선택").set_value([sido]))
        self.assertEqual(len(at.exception), 0)
        self.assertTrue(any(f"[{short}]" in t for t in self.texts(at.caption)))
        subs = self.pills(at, "시군구 선택")
        self.assertIsNotNone(subs)
        self.assertTrue(subs.options and all(o.startswith(short + " ") for o in subs.options))

    def test_cards_show_the_site_logo_and_cafe_name_instead_of_the_source_code(self):
        at = self.run_app(self.tmp / "missing.json")
        self.assertEqual(len(at.exception), 0)
        html = "\n".join(self.texts(at.markdown))
        corners = re.findall(r'<div class="mc-src">(.*?)</div>', html)
        self.assertTrue(corners)
        self.assertEqual({c.split("</span>")[-1] for c in corners} - {"모두의풋살", "서경축구클럽"}, set())
        self.assertIn('class="src-logo src-naver"', html)
        self.assertIn('class="src-logo src-daum"', html)
        for code in ("naver_cafe", "daum_cafe"):
            self.assertNotIn(f'<div class="mc-src">{code}', html)
            self.assertNotIn(f"· {code}", html)  # 접힌 글 목록에도 코드 대신 로고·이름
        self.assertIn("url(data:image/png;base64,", html)  # 로고 그림은 CSS에 한 번

    def test_sub_region_and_time_band_narrow_the_list(self):
        def pick(a):
            self.pills(a, "시도 선택").set_value([self.first_sido(a)[0]])

        def pick_sub_and_band(a):
            pick(a)
            a.run()
            self.pills(a, "시군구 선택").set_value(self.pills(a, "시군구 선택").options[:1])
            a.run()
            self.pills(a, "시간대").set_value(["저녁"])

        total = self.count_cards(self.run_app(self.tmp / "missing.json"))
        at = self.run_app(self.tmp / "missing.json", interact=pick_sub_and_band)
        self.assertEqual(len(at.exception), 0)
        self.assertLessEqual(self.count_cards(at), total)
        self.assertTrue(any("🕐" in t and "저녁" in t for t in self.texts(at.markdown)))  # 활성 필터 칩
        self.assertEqual([c for c in at.checkbox if (c.label or "").startswith("19시")], [])  # 옛 체크박스는 없다

    def count_cards(self, at):
        return "\n".join(self.texts(at.markdown)).count('class="match-card')

    def day_labels(self, at):
        """화면에 그려진 날짜 헤더 글자("12월 12일 토요일")."""
        return [m.strip() for m in re.findall(r'class="day-header">([^<]+)', "\n".join(self.texts(at.markdown)))]

    @staticmethod
    def venue_box(at):
        return next(t for t in at.text_input if t.label == "장소 검색")

    def venues_on_cards(self, at):
        return re.findall(r'class="mc-venue">([^<]*)<', "\n".join(self.texts(at.markdown)))

    def test_filters_are_all_in_the_sidebar_and_no_popover_is_left(self):
        at = self.run_app(self.tmp / "missing.json")
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(at.get("popover"), [])  # 접어 두는 "세부 필터" 팝오버가 없다
        in_sidebar = {b.label for b in at.sidebar.get("button_group")}
        for label in ("시도 선택", "글 구분", "요일", "시간대", "미완성 포함"):
            self.assertIn(label, in_sidebar)
        self.assertEqual([t.label for t in at.sidebar.text_input], ["장소 검색"])
        self.assertTrue(any(c.label == "마감된 글 제외" for c in at.sidebar.checkbox))
        # 메인 영역에는 필터 위젯이 없다(수집 시작일과 새로고침 버튼뿐)
        self.assertEqual([b.label for b in at.main.get("button_group")], [])
        self.assertNotIn("세부 필터", "\n".join(self.texts(at.markdown) + self.texts(at.caption)))

    def test_the_weekday_chips_key_matches_the_css_that_keeps_them_on_one_line(self):
        at = self.run_app(self.tmp / "missing.json")
        key = self.pills(at, "요일").key
        self.assertEqual(key, "weekday_pills")
        self.assertIn(f".st-key-{key}", styles.APP_CSS)  # 키를 바꾸면 CSS도 함께 바꿔야 7칸이 한 줄에 들어간다

    def test_venue_search_box_explains_itself_with_visible_text(self):
        at = self.run_app(self.tmp / "missing.json")
        box = self.venue_box(at)
        self.assertFalse(box.help)  # hover 도움말을 쓰지 않는다
        self.assertTrue(box.placeholder)
        self.assertTrue(any("쉼표" in t for t in self.texts(at.sidebar.caption)))
        self.assertEqual(box.value, "")

    def test_venue_search_narrows_the_cards_to_matching_venues(self):
        missing = self.tmp / "missing.json"
        everything = self.run_app(missing)
        venues = self.venues_on_cards(everything)
        self.assertGreater(len(set(venues)), 1)  # 샘플에 장소가 여러 곳이라야 아래 비교가 의미 있다
        term = venues[0]

        at = self.run_app(missing, interact=lambda a: self.venue_box(a).set_value(term))
        self.assertEqual(len(at.exception), 0)
        shown = self.venues_on_cards(at)
        self.assertTrue(shown)
        self.assertTrue(all(term in v for v in shown))
        self.assertLess(len(shown), len(venues))
        self.assertIn(f'<span class="fc-ic">🥅</span>장소 {term}</span>', "\n".join(self.texts(at.markdown)))  # 활성 필터 칩

    def test_venue_search_with_a_comma_finds_several_venues(self):
        missing = self.tmp / "missing.json"
        venues = sorted(set(self.venues_on_cards(self.run_app(missing))))
        self.assertGreater(len(venues), 1)
        a, b = venues[0], venues[-1]
        at = self.run_app(missing, interact=lambda x: self.venue_box(x).set_value(f"{a}, {b}"))
        self.assertEqual(set(self.venues_on_cards(at)), {a, b})

    def test_venue_search_that_matches_nothing_shows_an_empty_list_without_errors(self):
        at = self.run_app(self.tmp / "missing.json", interact=lambda a: self.venue_box(a).set_value("없는경기장zzz"))
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(self.venues_on_cards(at), [])
        self.assertTrue(any("0개 표시 중" in t for t in self.texts(at.caption)))

    def test_what_is_typed_in_the_venue_search_never_becomes_html(self):
        typed = '<b onclick="x()">백운</b>'
        at = self.run_app(self.tmp / "missing.json", interact=lambda a: self.venue_box(a).set_value(typed))
        self.assertEqual(len(at.exception), 0)
        html = "\n".join(self.texts(at.markdown))
        self.assertNotIn("<b onclick", html)
        self.assertIn("&lt;b onclick=", html)

    def test_weekday_chips_keep_only_the_chosen_weekdays(self):
        missing = self.tmp / "missing.json"
        everything = self.run_app(missing)
        self.assertEqual(self.pills(everything, "요일").value, [])
        self.assertEqual(self.pills(everything, "요일").options, filters.WEEKDAY_OPTIONS)
        weekdays_shown = {label.split()[-1] for label in self.day_labels(everything)}
        self.assertGreater(len(weekdays_shown), 1)  # 샘플에 요일이 여러 가지라야 아래 비교가 의미 있다
        chip = '<span class="fc-ic">📆</span>'  # 활성 필터 칩 (위젯 이름표의 📆와 구별한다)
        self.assertNotIn(chip, "\n".join(self.texts(everything.markdown)))  # 안 골랐으면 칩이 없다

        picked = next(w for w in ("토요일", "일요일") if w in weekdays_shown)
        at = self.run_app(missing, interact=lambda a: self.pills(a, "요일").set_value([picked[0]]))
        self.assertEqual(len(at.exception), 0)
        labels = self.day_labels(at)
        self.assertTrue(labels)
        self.assertEqual({label.split()[-1] for label in labels}, {picked})  # 고른 요일의 헤더만 남는다
        self.assertLess(self.count_cards(at), self.count_cards(everything))
        self.assertIn(f"{chip}{picked[0]}</span>", "\n".join(self.texts(at.markdown)))  # 활성 필터 칩

    def test_old_format_file_is_explained_not_crashed(self):
        old = self.tmp / "old.json"
        sample = json.loads(data.SAMPLE_JSON.read_text(encoding="utf-8"))
        gone = ("repost_of", "reposts", "repost_count", "similar_of", "similars", "similar_count",
                "date_index", "date_count")
        for p in sample:
            for key in gone:
                p.pop(key)
        old.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")
        at = self.run_app(old)
        self.assertEqual(len(at.exception), 0)
        message = "\n".join(self.texts(at.error))
        self.assertIn("옛 형식", message)
        self.assertIn("게시글 새로고침", message)  # 화면에 있는 버튼 이름 그대로 안내한다
        for key in gone:
            self.assertIn(key, message)

    def similar_pair_file(self):
        """같은 자리에 글 구분만 다른 두 글(상대구함 최신, 기타)을 파싱해 만든 posts json."""
        crawled = [
            {"source": "naver_cafe", "cafe": "c", "board_id": "1", "board": "축매ㅣ인천", "dataid": "2624930",
             "title": "12/12 토요일 백운공원10-12시 초청합니다", "created": "2026-12-10", "url": "https://n/1"},
            {"source": "daum_cafe", "cafe": "c", "board_id": "2", "board": "인천부천 주말축구", "dataid": "67623",
             "title": "12/12 토요일 백운공원 오전 10-12시", "created": "2026-12-09", "url": "https://d/1"},
        ]
        path = self.tmp / "similar.json"
        path.write_text(json.dumps(parsing.enrich(crawled), ensure_ascii=False), encoding="utf-8")
        return path

    def test_similar_posts_fold_into_one_card_and_expand_with_the_toggle_off(self):
        path = self.similar_pair_file()
        at = self.run_app(path)
        self.assertEqual(len(at.exception), 0)
        html = "\n".join(self.texts(at.markdown))
        self.assertEqual(self.count_cards(at), 1)
        self.assertIn("비슷한 경기 1건", html)
        self.assertIn("백운공원 오전 10-12시", html)  # 접힌 글의 제목이 펼침 안에 있다
        self.assertTrue(any(c.label.startswith("재게시·비슷한 글 접기 (") for c in at.checkbox))

        def fold_off(a):
            next(c for c in a.checkbox if c.label.startswith("재게시·비슷한 글 접기")).set_value(False)

        at = self.run_app(path, interact=fold_off)
        self.assertEqual(self.count_cards(at), 2)  # 접기를 끄면 두 글이 따로 카드가 된다
        self.assertNotIn("비슷한 경기 1건", "\n".join(self.texts(at.markdown)))  # 접힌 글이 따로 카드가 되어 블록이 없다
        self.assertTrue(any("재게시·비슷한 글 펼침" in t for t in self.texts(at.markdown)))

    def test_titles_with_line_breaks_do_not_turn_the_list_into_code(self):
        # 제목에 줄바꿈이 있으면 카드 HTML의 한 줄이 맨 앞 칸에서 시작해 Streamlit이 들여쓰기를 지우지 못하고,
        # 마크다운이 그 뒤의 들여쓴 줄을 코드 블록으로 읽어 HTML 소스가 화면에 그대로 나왔다
        path = self.tmp / "breaks.json"
        titles = [
            "\n12/13(일) 20-22시 불암 초청합니다\n",
            "12/13(일) 20-22시 불암 초청합니다\n\n둘째 줄",
            "12/13(일) 20-22시 불암산 초청합니다",  # 줄바꿈 없는 글과 섞는다
        ]
        crawled = [{"source": "daum_cafe", "cafe": "c", "board_id": "1", "board": "서울북부 주말축구", "dataid": str(i),
                    "title": t, "created": "2026-12-05", "url": f"https://d/{i}"} for i, t in enumerate(titles)]
        path.write_text(json.dumps(parsing.enrich(crawled), ensure_ascii=False), encoding="utf-8")
        at = self.run_app(path)
        self.assertEqual(len(at.exception), 0)
        listing = next(t for t in self.texts(at.markdown) if 'class="match-list"' in t)
        for i, line in enumerate(listing.split("\n")):
            self.assertTrue(line.startswith("<"), f"{i}번째 줄이 HTML 태그로 시작하지 않는다: {line[:50]!r}")
        self.assertIn("12/13(일) 20-22시 불암 초청합니다", listing)

    def test_a_post_with_several_dates_shows_one_card_per_date(self):
        path = self.tmp / "multi.json"
        crawled = [{"source": "daum_cafe", "cafe": "c", "board_id": "1", "board": "서울북부 주말축구", "dataid": "9",
                    "title": "12월 13일, 20일, 27일 일요일 20-22시 불암산 초청합니다", "created": "2026-12-05", "url": "https://d/m"}]
        path.write_text(json.dumps(parsing.enrich(crawled), ensure_ascii=False), encoding="utf-8")
        at = self.run_app(path)
        self.assertEqual(len(at.exception), 0)
        html = "\n".join(self.texts(at.markdown))
        self.assertEqual(self.count_cards(at), 3)                        # 날짜마다 카드 한 장
        for header in ("12월 13일 일요일", "12월 20일 일요일", "12월 27일 일요일"):
            self.assertIn(header, html)
        for badge in ("📅 1/3", "📅 2/3", "📅 3/3"):
            self.assertIn(badge, html)
        self.assertTrue(any("글 1건 중에서" in t for t in self.texts(at.caption)))  # 글 한 건이다(항목 3개가 아니다)

    def test_intent_filter_also_matches_the_post_folded_inside_a_card(self):
        # 카드는 상대구함이고 기타 글이 그 안에 접혀 있다. 기타만 골라도 그 카드가 남는다
        at = self.run_app(self.similar_pair_file(), interact=lambda a: self.pills(a, "글 구분").set_value(["기타"]))
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(self.count_cards(at), 1)
        self.assertIn("비슷한 경기 1건", "\n".join(self.texts(at.markdown)))

    def test_empty_file_shows_a_notice(self):
        empty = self.tmp / "empty.json"
        empty.write_text("[]", encoding="utf-8")
        at = self.run_app(empty)
        self.assertEqual(len(at.exception), 0)
        info = "\n".join(self.texts(at.info))
        self.assertIn("표시할 글이 없습니다", info)
        self.assertIn("게시글 새로고침", info)  # 화면에 있는 버튼 이름 그대로 안내한다

    def test_update_button_runs_crawl_then_parse(self):
        with mock.patch("viewer.updater.run_script", return_value="ok") as run_script:
            at = self.run_app(self.tmp / "missing.json", click_update=True)
        self.assertEqual(len(at.exception), 0)
        names = [call.args[0] for call in run_script.call_args_list]
        self.assertEqual(names, ["crawl_posts.py", "parse_posts.py"])
        crawl_args = list(run_script.call_args_list[0].args)
        self.assertEqual(crawl_args[crawl_args.index("--max-pages") + 1], "1")  # 테스트값(viewer/updater.py)
        self.assertTrue(any("새로고침 완료" in s.label for s in at.status))  # 끝나면 진행 표시가 완료로 바뀐다

    # ── 새로고침 쿨다운: 서버 전체에서 한 번에 한 명, 끝난 뒤 10분은 비활성 + 카운트다운 ──

    def refresh_button(self, at):
        return next(b for b in at.button if b.label == self.REFRESH)

    def countdown_notes(self, at):
        return [t for t in self.texts(at.caption) if "다시 누를 수 있기까지" in t]

    def refresh_once(self, **kwargs):
        with mock.patch("viewer.updater.run_script", return_value="ok") as run_script:
            at = self.run_app(self.tmp / "missing.json", click_update=True, **kwargs)
        return at, run_script

    def test_the_button_starts_enabled_with_no_countdown(self):
        at = self.run_app(self.tmp / "missing.json")
        self.assertFalse(self.refresh_button(at).disabled)
        self.assertEqual(self.countdown_notes(at), [])

    def test_after_a_refresh_the_button_is_disabled_with_a_countdown_from_ten_minutes(self):
        at, run_script = self.refresh_once()
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(run_script.call_count, 2)  # 크롤링 + 파싱
        self.assertTrue(self.refresh_button(at).disabled)
        notes = self.countdown_notes(at)
        self.assertEqual(len(notes), 1)
        self.assertRegex(notes[0], r"기까지 (10:00|09:5\d)")  # 끝난 직후라 10분에서 시작한다
        self.assertEqual(updater.GATE.status()[0], updater.COOLING)

    def test_anyone_opening_the_page_during_the_countdown_sees_it_disabled_too(self):
        self.refresh_once()  # 한 명이 새로고침한다
        with mock.patch("viewer.updater.run_script") as run_script:
            other = self.run_app(self.tmp / "missing.json")  # 다른 접속
        self.assertTrue(self.refresh_button(other).disabled)
        self.assertEqual(len(self.countdown_notes(other)), 1)
        run_script.assert_not_called()

    def test_a_press_that_slips_through_during_the_countdown_is_refused_without_crawling(self):
        self.refresh_once()
        with mock.patch("viewer.updater.run_script") as run_script:
            at = self.run_app(
                self.tmp / "missing.json",
                interact=lambda a: a.session_state.__setitem__("refresh_requested", True),
            )
        run_script.assert_not_called()
        self.assertEqual(len(at.exception), 0)
        self.assertIn("이번 요청은 실행하지 않았어요", "\n".join(self.texts(at.info)))
        self.assertTrue(self.refresh_button(at).disabled)

    def test_while_someone_else_is_refreshing_the_button_is_disabled_and_says_so(self):
        self.assertTrue(updater.GATE.try_start())  # 다른 접속이 크롤링 중이다
        at = self.run_app(self.tmp / "missing.json")
        self.assertTrue(self.refresh_button(at).disabled)
        self.assertTrue(any("지금 새로고침 중이에요" in t for t in self.texts(at.caption)))

    def test_the_button_comes_back_when_the_ten_minutes_are_over(self):
        self.refresh_once()
        updater.GATE.reset()  # 10분이 지난 것과 같다(시간 경과 자체는 test_updater.py에서 본다)
        at = self.run_app(self.tmp / "missing.json")
        self.assertFalse(self.refresh_button(at).disabled)
        self.assertEqual(self.countdown_notes(at), [])

    def test_a_failed_refresh_also_starts_the_countdown_and_the_error_is_shown(self):
        with mock.patch("viewer.updater.run_script", side_effect=RuntimeError("차단됨")):
            at = self.run_app(self.tmp / "missing.json", click_update=True)
        self.assertEqual(len(at.exception), 0)
        self.assertIn("차단됨", "\n".join(self.texts(at.error)))
        self.assertTrue(self.refresh_button(at).disabled)
        self.assertEqual(len(self.countdown_notes(at)), 1)

    def test_the_countdown_length_can_be_shortened_for_trying_it_out(self):
        with mock.patch.dict(os.environ, {"KICKOFF_REFRESH_COOLDOWN": "0"}):
            at, _ = self.refresh_once()
        self.assertEqual(len(at.exception), 0)
        self.assertFalse(self.refresh_button(at).disabled)  # 0초면 바로 다시 누를 수 있다
        self.assertEqual(self.countdown_notes(at), [])

    # ── 배포 화면: 새로고침이 서버 파일을 방문자 모두에게 덮어쓰므로 숨긴다 ──

    def run_deployed(self, posts_json: Path, **kwargs):
        """KICKOFF_REFRESH=0으로 배포 화면을 흉내 내 뷰어를 실행한다."""
        with mock.patch.dict(os.environ, {"KICKOFF_REFRESH": "0"}):
            return self.run_app(posts_json, **kwargs)

    def test_deployed_view_has_no_refresh_panel_but_keeps_everything_else(self):
        with mock.patch("viewer.updater.run_script") as run_script:
            at = self.run_deployed(self.tmp / "missing.json")
        self.assertEqual(len(at.exception), 0)
        self.assertNotIn("수집 시작일", [d.label for d in at.date_input])  # 수집 시작일 칸이 없다(경기 날짜 달력은 남는다)
        self.assertNotIn(self.REFRESH, [b.label for b in at.button])
        shown = "\n".join(self.texts(at.markdown) + self.texts(at.caption))
        self.assertNotIn("수집합니다", shown)  # 수집 설명도 없다
        self.assertNotIn("게시글 새로고침", shown)  # 없는 버튼을 안내하지 않는다
        run_script.assert_not_called()  # 크롤링은 어떤 경로로도 돌지 않는다
        html = "\n".join(self.texts(at.markdown))
        self.assertIn("hero-eyebrow\">KICKOFF<", html)  # 제목은 그대로 나온다
        self.assertIn("kpi-row", html)
        self.assertIsNotNone(self.pills(at, "시도 선택"))  # 사이드바 필터도 그대로다

    def test_deployed_note_gives_the_span_without_a_misleading_update_time(self):
        sample = json.loads(data.SAMPLE_JSON.read_text(encoding="utf-8"))
        for p in sample:
            p["created"] = "2026-12-10"
        sample[0]["created"] = "2026-12-03"
        path = self.tmp / "posts_temp.json"
        path.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")

        at = self.run_deployed(path)
        self.assertEqual(len(at.exception), 0)
        notes = [t for t in self.texts(at.caption) if "작성된 글" in t]
        self.assertEqual(len(notes), 1)
        self.assertIn("12월 3일부터", notes[0])
        # 배포에서 파일 수정 시각은 저장소를 내려받은 때라 데이터를 만든 때가 아니다.
        self.assertNotIn("마지막 업데이트", notes[0])

    def test_deployed_notice_for_sample_empty_and_old_files_does_not_point_at_the_missing_button(self):
        at = self.run_deployed(self.tmp / "missing.json")
        self.assertTrue(any(t.startswith("샘플 데이터입니다.") for t in self.texts(at.caption)))

        empty = self.tmp / "empty.json"
        empty.write_text("[]", encoding="utf-8")
        info = "\n".join(self.texts(self.run_deployed(empty).info))
        self.assertIn("표시할 글이 없습니다", info)
        self.assertNotIn("게시글 새로고침", info)
        self.assertIn("posts_temp.json", info)

        sample = json.loads(data.SAMPLE_JSON.read_text(encoding="utf-8"))
        for p in sample:
            p.pop("repost_of")
        old = self.tmp / "old.json"
        old.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")
        message = "\n".join(self.texts(self.run_deployed(old).error))
        self.assertIn("옛 형식", message)
        self.assertIn("repost_of", message)
        self.assertNotIn("게시글 새로고침", message)

    def run_remote(self, result, **env):
        """로컬 파일이 없고 data 브랜치 받기(RemoteData.fetch)가 result를 돌려준다고 치고 배포 화면을 실행한다."""
        with mock.patch.dict(os.environ, {"KICKOFF_DATA_URL": "https://example.test/data/", **env}), \
                mock.patch.object(data.REMOTE_DATA, "fetch", return_value=result) as fetch:
            at = self.run_deployed(self.tmp / "missing.json")
        return at, fetch

    def test_deployed_app_shows_the_data_branch_with_the_time_from_meta_json(self):
        sample = json.loads(data.SAMPLE_JSON.read_text(encoding="utf-8"))
        for p in sample:
            p["created"] = "2026-12-10"
        updated = datetime(2027, 1, 2, 12, 4, tzinfo=data.KST)
        at, fetch = self.run_remote((sample, updated))
        self.assertEqual(len(at.exception), 0)
        fetch.assert_called_with("https://example.test/data/")
        notes = [t for t in self.texts(at.caption) if "마지막 업데이트" in t]
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0].startswith("마지막 업데이트 2027-01-02 12:04"), notes[0])
        self.assertNotIn("샘플 데이터입니다", "\n".join(self.texts(at.caption)))
        self.assertIn("match-card", "\n".join(self.texts(at.markdown)))

    def test_data_branch_without_an_update_time_gives_only_the_span(self):
        sample = json.loads(data.SAMPLE_JSON.read_text(encoding="utf-8"))
        at, _ = self.run_remote((sample, None))
        self.assertEqual(len(at.exception), 0)
        captions = "\n".join(self.texts(at.caption))
        self.assertIn("작성된 글", captions)
        self.assertNotIn("마지막 업데이트", captions)

    def test_failed_download_shows_the_sample_and_says_the_latest_could_not_be_loaded(self):
        at, _ = self.run_remote(None)
        self.assertEqual(len(at.exception), 0)
        note = next(t for t in self.texts(at.caption) if "샘플 데이터입니다" in t)
        self.assertIn("불러오지 못했어요", note)
        self.assertNotIn("게시글 새로고침", note)  # 배포에는 그 버튼이 없다

    def test_plain_sample_does_not_claim_a_failed_download(self):
        at = self.run_app(self.tmp / "missing.json")  # 원격을 끈 기본 상태
        note = next(t for t in self.texts(at.caption) if "샘플 데이터입니다" in t)
        self.assertNotIn("불러오지 못했어요", note)

    def test_old_or_empty_data_branch_points_at_the_workflow_not_at_local_files(self):
        sample = json.loads(data.SAMPLE_JSON.read_text(encoding="utf-8"))
        for p in sample:
            p.pop("repost_of")
        message = "\n".join(self.texts(self.run_remote((sample, None))[0].error))
        self.assertIn("옛 형식", message)
        self.assertIn("repost_of", message)
        self.assertIn("워크플로", message)
        self.assertNotIn("posts_temp.json을 올려", message)

        info = "\n".join(self.texts(self.run_remote(([], None))[0].info))
        self.assertIn("data 브랜치에 글이 없습니다", info)
        self.assertIn("워크플로", info)

    def test_the_setting_can_force_the_refresh_panel_on(self):
        with mock.patch.dict(os.environ, {"KICKOFF_REFRESH": "1"}):
            at = self.run_app(self.tmp / "missing.json")
        self.assertIn(self.REFRESH, [b.label for b in at.button])
        self.assertIn("수집 시작일", [d.label for d in at.date_input])


if __name__ == "__main__":
    unittest.main()
