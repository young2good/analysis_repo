"""viewer/data.py (데이터 파일 선택·읽기·화면용 DataFrame) 테스트. streamlit 없이 돈다.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests  # noqa: E402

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


class FakeResponse:
    def __init__(self, body=b"[]", status=200):
        self.content = body if isinstance(body, bytes) else body.encode("utf-8")
        self.status = status

    def raise_for_status(self):
        if self.status >= 400:
            raise requests.HTTPError(f"{self.status}")


class FakeWeb:
    """requests.get 대신 쓰는 가짜. 주소 끝의 파일 이름별로 응답(또는 던질 예외)을 정해 두고, 불린 주소를 기록한다."""

    def __init__(self, **by_name):
        self.by_name = by_name
        self.calls = []

    def __call__(self, url, timeout=None):
        self.calls.append(url)
        answer = self.by_name[url.rsplit("/", 1)[1]]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def count(self, name):
        return sum(1 for u in self.calls if u.endswith("/" + name))


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


BASE = "https://example.test/data/"
POSTS_BODY = json.dumps([post("1", "2026-12-10"), post("2", "2026-12-11")])
META_BODY = json.dumps({"generated_at": "2027-01-02T03:04:05Z", "posts": 2})


class RemoteBaseTest(unittest.TestCase):
    def test_unset_or_blank_uses_the_data_branch(self):
        for value in (None, "", "   "):
            self.assertEqual(data.remote_base(value), data.DEFAULT_REMOTE_BASE)
        self.assertTrue(data.DEFAULT_REMOTE_BASE.endswith("/data/"))

    def test_off_values_mean_no_remote(self):
        for value in ("0", "off", "OFF", "false", " no "):
            self.assertIsNone(data.remote_base(value), value)

    def test_a_custom_address_gets_exactly_one_trailing_slash(self):
        self.assertEqual(data.remote_base("https://example.test/x"), "https://example.test/x/")
        self.assertEqual(data.remote_base(" https://example.test/x// "), "https://example.test/x/")


class GeneratedAtTest(unittest.TestCase):
    def test_utc_stamp_is_shown_in_korean_time(self):
        got = data._parse_generated_at(META_BODY.encode())
        self.assertEqual(got.strftime("%Y-%m-%d %H:%M"), "2027-01-02 12:04")  # UTC 03:04 → KST 12:04

    def test_a_stamp_without_a_zone_is_taken_as_utc(self):
        got = data._parse_generated_at(b'{"generated_at": "2027-01-02T23:30:00"}')
        self.assertEqual(got.strftime("%Y-%m-%d %H:%M"), "2027-01-03 08:30")

    def test_missing_or_unreadable_is_none(self):
        for body in (b"{}", b"[]", b"not json", b'{"generated_at": "yesterday"}', b'{"generated_at": null}'):
            self.assertIsNone(data._parse_generated_at(body), body)


class RemoteDataTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.web = FakeWeb(**{"posts_temp.json": FakeResponse(POSTS_BODY), "meta.json": FakeResponse(META_BODY)})
        self.remote = data.RemoteData(ttl=300, retry=60, get=self.web, clock=self.clock)

    def test_downloads_the_posts_and_the_update_time(self):
        posts, updated = self.remote.fetch(BASE)
        self.assertEqual([p["dataid"] for p in posts], ["1", "2"])
        self.assertEqual(updated.strftime("%H:%M"), "12:04")
        self.assertEqual(self.web.calls, [BASE + "posts_temp.json", BASE + "meta.json"])

    def test_keeps_the_download_for_the_ttl_then_asks_again(self):
        self.remote.fetch(BASE)
        self.clock.advance(299)
        self.remote.fetch(BASE)
        self.assertEqual(self.web.count("posts_temp.json"), 1)  # 화면을 만질 때마다 내려받지 않는다
        self.clock.advance(2)
        self.remote.fetch(BASE)
        self.assertEqual(self.web.count("posts_temp.json"), 2)

    def test_a_missing_meta_still_gives_the_posts_without_a_time(self):
        for meta in (requests.ConnectionError("down"), FakeResponse("nope", 404), FakeResponse("{}")):
            web = FakeWeb(**{"posts_temp.json": FakeResponse(POSTS_BODY), "meta.json": meta})
            posts, updated = data.RemoteData(get=web, clock=self.clock).fetch(BASE)
            self.assertEqual(len(posts), 2)
            self.assertIsNone(updated)

    def test_failed_first_download_is_none_and_is_not_retried_right_away(self):
        self.web.by_name["posts_temp.json"] = requests.ConnectTimeout("slow")
        self.assertIsNone(self.remote.fetch(BASE))
        self.clock.advance(59)
        self.assertIsNone(self.remote.fetch(BASE))
        self.assertEqual(self.web.count("posts_temp.json"), 1)  # 접속마다 시간 초과를 기다리지 않는다
        self.clock.advance(2)
        self.web.by_name["posts_temp.json"] = FakeResponse(POSTS_BODY)
        self.assertEqual(len(self.remote.fetch(BASE)[0]), 2)  # 기다린 뒤 다시 물어 받는다

    def test_bad_content_counts_as_a_failed_download(self):
        for body, status in (("<html>404</html>", 200), ('{"a": 1}', 200), ("[1, 2]", 200), ("[]", 404), ("", 200)):
            self.web.by_name["posts_temp.json"] = FakeResponse(body, status)
            self.assertIsNone(data.RemoteData(get=self.web, clock=self.clock).fetch(BASE), (body, status))

    def test_keeps_serving_the_old_data_when_a_refresh_fails(self):
        self.remote.fetch(BASE)
        self.clock.advance(301)
        self.web.by_name["posts_temp.json"] = requests.ConnectionError("down")
        posts, updated = self.remote.fetch(BASE)
        self.assertEqual(len(posts), 2)
        self.assertEqual(updated.strftime("%H:%M"), "12:04")
        self.clock.advance(30)
        self.remote.fetch(BASE)
        self.assertEqual(self.web.count("posts_temp.json"), 2)  # 실패한 뒤 잠깐은 다시 묻지 않는다

    def test_a_different_address_does_not_reuse_the_old_one(self):
        self.remote.fetch(BASE)
        self.web.by_name["posts_temp.json"] = FakeResponse("[]")
        self.assertEqual(self.remote.fetch("https://example.test/other/")[0], [])

    def test_a_utf8_bom_is_tolerated(self):
        self.web.by_name["posts_temp.json"] = FakeResponse(b"\xef\xbb\xbf" + POSTS_BODY.encode())
        self.assertEqual(len(self.remote.fetch(BASE)[0]), 2)


class LoadDatasetTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def patched(self, path, fetch):
        """posts_temp.json의 위치와 원격 받기를 바꿔 놓는다. fetch는 fetch(base)의 반환값(또는 던질 예외)."""
        remote = mock.Mock(spec=data.RemoteData)
        remote.fetch.side_effect = [fetch] if not isinstance(fetch, Exception) else fetch
        self.enterContext(mock.patch.object(data, "POSTS_JSON", path))
        self.enterContext(mock.patch.object(data, "REMOTE_DATA", remote))
        return remote

    def test_a_local_file_wins_and_the_remote_is_not_asked(self):
        local = self.tmp / "posts_temp.json"
        local.write_text(json.dumps([post("9", "2026-12-01")]), encoding="utf-8")
        remote = self.patched(local, ([post("1", "2026-12-10")], None))
        got = data.load_dataset(BASE)
        self.assertEqual((got.source, got.label, [p["dataid"] for p in got.posts]), (data.LOCAL, "posts_temp.json", ["9"]))
        self.assertLess(abs(got.updated - datetime.now()), timedelta(minutes=1))  # 파일 수정 시각
        remote.fetch.assert_not_called()

    def test_without_a_local_file_the_data_branch_is_read_with_its_own_update_time(self):
        stamp = datetime(2027, 1, 2, 12, 4, tzinfo=data.KST)
        remote = self.patched(self.tmp / "missing.json", ([post("1", "2026-12-10")], stamp))
        got = data.load_dataset(BASE)
        self.assertEqual((got.source, got.updated, got.remote_failed), (data.REMOTE, stamp, False))
        self.assertEqual([p["dataid"] for p in got.posts], ["1"])
        self.assertIn("data 브랜치", got.label)
        remote.fetch.assert_called_once_with(BASE)

    def test_a_failed_download_falls_back_to_the_sample_and_says_so(self):
        self.patched(self.tmp / "missing.json", None)
        got = data.load_dataset(BASE)
        self.assertEqual((got.source, got.remote_failed, got.updated), (data.SAMPLE, True, None))
        self.assertEqual(got.posts, data.load_posts(data.SAMPLE_JSON))

    def test_with_the_remote_turned_off_the_sample_is_plain_not_a_failure(self):
        remote = self.patched(self.tmp / "missing.json", None)
        got = data.load_dataset(None)
        self.assertEqual((got.source, got.remote_failed), (data.SAMPLE, False))
        remote.fetch.assert_not_called()

    def test_sample_file_is_tracked_next_to_the_app(self):
        self.assertTrue(data.SAMPLE_JSON.exists())
        self.assertEqual(data.SAMPLE_JSON.parent, data.BASE_DIR)

    def test_load_posts_reads_utf8_json(self):
        path = self.tmp / "p.json"
        path.write_text(json.dumps([{"title": "샘플 글"}], ensure_ascii=False), encoding="utf-8")
        self.assertEqual(data.load_posts(path), [{"title": "샘플 글"}])


if __name__ == "__main__":
    unittest.main()
