"""parsing.enrich 전체 파이프라인 테스트 (제목 전처리 등).

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import parsing  # noqa: E402

FIELDS = ("match_date", "start_time", "end_time", "match_time", "time_band", "intent", "is_closed", "std_name")


def enrich_one(title, created="2026-12-10", board="서울북부 주말축구"):
    return parsing.enrich([{"title": title, "created": created, "board": board}])[0]


class HtmlEntityTest(unittest.TestCase):
    def test_named_and_numeric_entities_are_unescaped(self):
        p = enrich_one("&lt;무료초청&gt;12/13(일) / 12~15시(3시간) / 성수동 경수중학교 매칭팀 초청합니다!")
        self.assertEqual(p["title"], "<무료초청>12/13(일) / 12~15시(3시간) / 성수동 경수중학교 매칭팀 초청합니다!")

        p = enrich_one("12/26(토)&#128311;20~22시&#128310;용마폭포공원축구장 매치 초청합니다.")
        self.assertEqual(p["title"], "12/26(토)🔷20~22시🔶용마폭포공원축구장 매치 초청합니다.")

        p = enrich_one("12/20일 14-16삼산체육관 초청합니&#45820;")
        self.assertTrue(p["title"].endswith("초청합니닼"))

    def test_entity_noise_does_not_leak_into_venue_candidate(self):
        p = enrich_one("&lt;무료초청&gt;12/13(일) / 12~15시(3시간) / 성수동 경수중학교 매칭팀 초청합니다!")
        words = (p["venue_candidate"] or "").split()
        self.assertNotIn("lt", words)
        self.assertNotIn("gt", words)
        self.assertIn("성수동", words)

    def test_parsed_fields_match_the_already_unescaped_title(self):
        escaped = "12/26(토)&#128311;20~22시&#128310;용마폭포공원축구장 매치 초청합니다."
        plain = "12/26(토)🔷20~22시🔶용마폭포공원축구장 매치 초청합니다."
        a, b = enrich_one(escaped), enrich_one(plain)
        for f in FIELDS + ("venue_candidate",):
            self.assertEqual(a[f], b[f], f)
        self.assertEqual((a["match_date"], a["start_time"], a["end_time"]), ("2026-12-26", "20:00", "22:00"))
        self.assertEqual(a["std_name"], "용마폭포공원축구장")

    def test_closed_mark_in_escaped_brackets_is_still_detected(self):
        p = enrich_one("12월12일 토요일 12-14시 송파 잠실어울림축구장 매칭팀 초청드립니다! &lt;마감&gt;")
        self.assertTrue(p["is_closed"])
        self.assertNotIn("gt", (p["venue_candidate"] or "").split())

    def test_title_without_entities_is_unchanged(self):
        title = "12/12 토 불암 14-16 초청드립니다 (A&B 팀)"
        self.assertEqual(enrich_one(title)["title"], title)

    def test_enrich_overwrites_title_in_place(self):
        # enrich는 넘겨받은 글의 title을 새 값으로 덮어쓴다. 원문 보존은 posts_raw.json(크롤러 산출물)의 몫이다.
        raw = {"title": "&lt;초청&gt; 12/13 20-22시", "created": "2026-12-10"}
        parsing.enrich([raw])
        self.assertEqual(raw["title"], "<초청> 12/13 20-22시")


if __name__ == "__main__":
    unittest.main()
