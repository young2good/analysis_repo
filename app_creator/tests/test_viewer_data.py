"""viewer/data.py (데이터 파일 선택·읽기·화면용 DataFrame) 테스트. streamlit 없이 돈다.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from viewer import data  # noqa: E402


def post(dataid, created, match_date="2026-12-26"):
    return {"dataid": dataid, "created": created, "match_date": match_date}


class ParseMatchDateTest(unittest.TestCase):
    def test_valid_iso_date(self):
        self.assertEqual(data.parse_match_date("2026-12-26"), date(2026, 12, 26))

    def test_blank_or_malformed_is_none(self):
        for value in ("", "12/26", "2026-13-40", None):
            self.assertIsNone(data.parse_match_date(value), value)


class CreatedRangeTest(unittest.TestCase):
    def test_earliest_and_latest_creation_day(self):
        posts = [post("1", "2026-12-10"), post("2", "2026-12-03"), post("3", "2026-12-16"), post("4", "2026-12-09")]
        self.assertEqual(data.created_range(posts), (date(2026, 12, 3), date(2026, 12, 16)))

    def test_single_day_gives_the_same_day_twice(self):
        self.assertEqual(data.created_range([post("1", "2026-12-10")]), (date(2026, 12, 10), date(2026, 12, 10)))

    def test_unreadable_or_missing_creation_days_are_skipped(self):
        posts = [post("1", ""), post("2", "어제"), {"dataid": "3"}, post("4", "2026-12-12"), post("5", None)]
        self.assertEqual(data.created_range(posts), (date(2026, 12, 12), date(2026, 12, 12)))

    def test_a_time_after_the_day_is_ignored(self):
        self.assertEqual(
            data.created_range([post("1", "2026-12-12 09:30"), post("2", "2026-12-14T23:59:00")]),
            (date(2026, 12, 12), date(2026, 12, 14)),
        )

    def test_nothing_readable_is_none(self):
        self.assertIsNone(data.created_range([]))
        self.assertIsNone(data.created_range([post("1", ""), post("2", "x")]))

    def test_the_range_covers_every_item_of_a_multi_date_post(self):
        """한 글이 날짜마다 항목으로 나뉘어도 작성일은 같으니 기간은 그대로다."""
        posts = [post("1", "2026-12-10", "2026-12-13"), post("1", "2026-12-10", "2026-12-20")]
        self.assertEqual(data.created_range(posts), (date(2026, 12, 10), date(2026, 12, 10)))


class BuildFrameTest(unittest.TestCase):
    def test_newest_created_first_then_numeric_dataid_descending(self):
        df = data.build_frame([
            post("9", "2026-12-10"),
            post("10", "2026-12-10"),     # 글 번호는 숫자로 비교한다("10" > "9")
            post("2", "2026-12-12"),
            post("abc", "2026-12-10"),    # 숫자가 아니면 같은 날 가장 뒤
        ])
        self.assertEqual(df["dataid"].tolist(), ["2", "10", "9", "abc"])
        self.assertEqual(df.index.tolist(), [0, 1, 2, 3])

    def test_adds_match_dt_from_match_date(self):
        df = data.build_frame([post("1", "2026-12-10", "2026-12-26"), post("2", "2026-12-09", "")])
        self.assertEqual(df["match_dt"].tolist(), [date(2026, 12, 26), None])


class DataPathTest(unittest.TestCase):
    def test_uses_posts_temp_when_it_exists_else_the_sample(self):
        with tempfile.TemporaryDirectory() as tmp:
            present = Path(tmp) / "posts_temp.json"
            present.write_text("[]", encoding="utf-8")
            with mock.patch.object(data, "POSTS_JSON", present):
                self.assertEqual(data.resolve_data_path(), present)
            with mock.patch.object(data, "POSTS_JSON", Path(tmp) / "missing.json"):
                self.assertEqual(data.resolve_data_path(), data.SAMPLE_JSON)

    def test_sample_file_is_tracked_next_to_the_app(self):
        self.assertTrue(data.SAMPLE_JSON.exists())
        self.assertEqual(data.SAMPLE_JSON.parent, data.BASE_DIR)

    def test_load_posts_reads_utf8_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.json"
            path.write_text(json.dumps([{"title": "샘플 글"}], ensure_ascii=False), encoding="utf-8")
            self.assertEqual(data.load_posts(path), [{"title": "샘플 글"}])


if __name__ == "__main__":
    unittest.main()
