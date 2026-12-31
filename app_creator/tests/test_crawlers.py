"""crawlers/ 단위 테스트. 네트워크 없이 requests.get을 가짜로 바꿔 검증한다.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import io
import re
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from crawlers import boards, common, daum_cafe, naver_cafe  # noqa: E402
from crawlers.common import parse_ymd  # noqa: E402


def post(created, dataid="1"):
    return {"created": created, "dataid": dataid}


class CommonTest(unittest.TestCase):
    def test_page_is_older(self):
        from_dt = parse_ymd("2026-12-10")
        self.assertTrue(common.page_is_older([post("2026-12-09"), post("2026-12-01")], from_dt))
        self.assertFalse(common.page_is_older([post("2026-12-11"), post("2026-12-01")], from_dt))
        self.assertFalse(common.page_is_older([post("2026-12-10")], from_dt))   # 시작일 당일은 아직 포함
        self.assertFalse(common.page_is_older([], from_dt))
        self.assertFalse(common.page_is_older([post(None)], from_dt))
        self.assertFalse(common.page_is_older([post("2020-01-01")], None))      # 시작일 미지정이면 계속

    def test_filter_by_date_is_inclusive(self):
        posts = [post("2026-12-09"), post("2026-12-10"), post("2026-12-12"), post("2026-12-13"), post(None)]
        got = common.filter_by_date(posts, "2026-12-10", "2026-12-12")
        self.assertEqual([p["created"] for p in got], ["2026-12-10", "2026-12-12"])
        self.assertIs(common.filter_by_date(posts, None, None), posts)

    def _fetcher(self, pages):
        """pages: [(posts, has_next), ...]. 호출된 페이지 번호를 calls에 기록한다."""
        calls = []

        def fetch(n):
            calls.append(n)
            return pages[n - 1]
        return fetch, calls

    @mock.patch("crawlers.common.time.sleep")
    def test_paginate_stops_when_page_is_older(self, sleep):
        fetch, calls = self._fetcher([
            ([post("2026-12-12")], True),
            ([post("2026-12-09")], True),   # 시작일보다 오래됨 → 여기서 종료
            ([post("2026-12-01")], True),
        ])
        posts, pages, truncated = common.paginate(fetch, 10, parse_ymd("2026-12-10"))
        self.assertEqual((pages, truncated, calls), (2, False, [1, 2]))
        self.assertEqual(len(posts), 2)
        self.assertEqual(sleep.call_count, 1)   # 첫 페이지 앞에서는 쉬지 않는다

    @mock.patch("crawlers.common.time.sleep")
    def test_paginate_stops_when_no_next(self, sleep):
        fetch, calls = self._fetcher([([post("2026-12-12")], True), ([post("2026-12-11")], False)])
        _, pages, truncated = common.paginate(fetch, 10, parse_ymd("2026-12-01"))
        self.assertEqual((pages, truncated, calls), (2, False, [1, 2]))

    @mock.patch("crawlers.common.time.sleep")
    def test_paginate_flags_truncation_at_page_cap(self, sleep):
        pages_ = [([post("2026-12-12")], True)] * 5
        fetch, calls = self._fetcher(pages_)
        _, pages, truncated = common.paginate(fetch, 3, parse_ymd("2026-12-01"))
        self.assertEqual((pages, truncated, calls), (3, True, [1, 2, 3]))

    @mock.patch("crawlers.common.time.sleep")
    def test_paginate_cap_is_not_truncation_without_from_date(self, sleep):
        fetch, _ = self._fetcher([([post("2026-12-12")], True)] * 5)
        _, _, truncated = common.paginate(fetch, 3, None)
        self.assertFalse(truncated)

    def test_report_board_warns_only_when_truncated(self):
        posts = [post("2026-12-05"), post("2026-12-12")]
        buf = io.StringIO()
        with redirect_stdout(buf):
            common.report_board("s", "cafe", "게시판", posts, 3, False, 3)
        self.assertNotIn("⚠", buf.getvalue())
        buf = io.StringIO()
        with redirect_stdout(buf):
            common.report_board("s", "cafe", "게시판", posts, 3, True, 3)
        self.assertIn("⚠", buf.getvalue())
        self.assertIn("2026-12-05", buf.getvalue())


class BoardsConfigTest(unittest.TestCase):
    def test_every_cafe_has_boards_and_unique_ids(self):
        for cafes, id_key in ((boards.DAUM_CAFES, "grpid"), (boards.NAVER_CAFES, "clubid")):
            self.assertEqual(len({c["cafe"] for c in cafes}), len(cafes), "카페 식별자 중복")
            for cafe in cafes:
                self.assertTrue(cafe[id_key], cafe)
                self.assertTrue(cafe["boards"], f"{cafe['cafe']}: 게시판 없음")
                ids = [b["id"] for b in cafe["boards"]]
                names = [b["name"] for b in cafe["boards"]]
                self.assertEqual(len(set(ids)), len(ids), f"{cafe['cafe']}: 게시판 id 중복")
                self.assertEqual(len(set(names)), len(names), f"{cafe['cafe']}: 게시판 이름 중복")
                self.assertTrue(all(n.strip() for n in names))

    def test_id_formats(self):
        for cafe in boards.DAUM_CAFES:
            for b in cafe["boards"]:
                self.assertRegex(b["id"], r"^[A-Za-z0-9]{4}$", b)    # 다음 fldid
        for cafe in boards.NAVER_CAFES:
            for b in cafe["boards"]:
                self.assertRegex(b["id"], r"^\d+$", b)               # 네이버 menuid

    def test_original_sources_are_still_collected(self):
        """게시판을 늘려도 기존 수집 대상(경기북부 주말축구, 고양/파주/김포 축구 매칭)은 유지돼야 한다."""
        daum_ids = {b["id"] for c in boards.DAUM_CAFES if c["cafe"] == "skfootball" for b in c["boards"]}
        naver_ids = {b["id"] for c in boards.NAVER_CAFES if c["clubid"] == "11367414" for b in c["boards"]}
        self.assertIn("IxVG", daum_ids)
        self.assertIn("647", naver_ids)


# ── 다음 카페 ─────────────────────────────────────────────

DAUM_CAFE = {"cafe": "testcafe", "grpid": "GRP01", "boards": []}
BOARD_A = {"id": "AAAA", "name": "A 게시판"}
BOARD_B = {"id": "BBBB", "name": "B 게시판"}


def daum_page_text(items, first="F", last="L"):
    """다음 목록 응답과 같은 모양의 JS 텍스트. items: [(dataid, 이미 이스케이프된 title, 'yy.mm.dd')]"""
    pushes = "".join(
        "articles.push({\n\t\tdataid: '%s',\n\t\tgrpid: 'GRP01',\n\t\ttitle: '%s',\n"
        "\t\tcreated: '%s',\n\t\tauthor: 'x',\n\t});\n" % it
        for it in items
    )
    tokens = f"firstBbsDepth: '{first}',\nlastBbsDepth: '{last}'\n" if first else ""
    return pushes + tokens


class FakeResponse:
    def __init__(self, text="", data=None):
        self.text = text
        self._data = data

    def json(self):
        return self._data


class DaumDecodeTest(unittest.TestCase):
    def test_unicode_escapes_and_slash(self):
        self.assertEqual(daum_cafe._decode_js_string(r"12\/19 토 19-21시"), "12/19 토 19-21시")

    def test_escaped_apostrophe_and_hex_escape(self):
        # json.loads는 \' 와 \x 를 못 풀어 예외가 났다
        self.assertEqual(daum_cafe._decode_js_string(r"it\'s \x41"), "it's A")

    def test_backslash_and_plain_text(self):
        self.assertEqual(daum_cafe._decode_js_string(r"a\\b"), "a\\b")
        self.assertEqual(daum_cafe._decode_js_string("그냥 글"), "그냥 글")

    def test_emoji_surrogate_pair_is_joined(self):
        out = daum_cafe._decode_js_string(r"😀 매치")
        self.assertEqual(out, "😀 매치")
        out.encode("utf-8")   # 단독 서로게이트가 남아 있으면 여기서 예외

    def test_parse_pushes_survives_tricky_titles(self):
        raw = daum_page_text([
            ("101", r"서울 12\/19", "26.12.15"),
            ("102", r"it\'s a title", "26.12.15"),     # \' 포함 — 예전에는 전체 크롤링이 죽었다
            ("103", "a}b 구함", "26.12.14"),            # } 포함 — 예전에는 조용히 누락됐다
        ])
        got = daum_cafe._parse_pushes(raw, DAUM_CAFE, BOARD_A)
        self.assertEqual([p["dataid"] for p in got], ["101", "102", "103"])
        self.assertEqual([p["title"] for p in got], ["서울 12/19", "it's a title", "a}b 구함"])

    def test_parse_pushes_fields(self):
        got = daum_cafe._parse_pushes(daum_page_text([("55", "x", "26.12.15")]), DAUM_CAFE, BOARD_A)[0]
        self.assertEqual(got, {
            "source": "daum_cafe", "cafe": "testcafe", "board_id": "AAAA", "board": "A 게시판",
            "dataid": "55", "title": "x", "created": "2026-12-15",
            "url": "https://cafe.daum.net/testcafe/AAAA/55",
        })


class GetWithRetryTest(unittest.TestCase):
    """일시적인 연결 실패는 다시 시도하고, 거부(403)나 잘못된 요청은 그대로 둔다."""

    def setUp(self):
        self.sleep = mock.patch("crawlers.common.time.sleep").start()
        self.addCleanup(mock.patch.stopall)

    def run_get(self, outcomes, url="https://cafe.daum.net/_c21_/bbs_list?grpid=SECRET1&fldid=AB", **kwargs):
        """outcomes: 호출마다 돌려줄 응답 또는 던질 예외. (결과, 호출 횟수, 출력)을 돌려준다."""
        seq = list(outcomes)
        calls = []

        def fake_get(u, **kw):
            calls.append((u, kw))
            item = seq.pop(0)
            if isinstance(item, BaseException):
                raise item
            return item

        out = io.StringIO()
        with mock.patch.object(common.requests, "get", fake_get), redirect_stdout(out):
            try:
                result = common.get_with_retry(url, **kwargs)
            except Exception as exc:  # noqa: BLE001
                result = exc
        return result, calls, out.getvalue()

    def test_success_first_time_makes_one_call_and_never_sleeps(self):
        ok = FakeResponse("x")
        result, calls, out = self.run_get([ok])
        self.assertIs(result, ok)
        self.assertEqual(len(calls), 1)
        self.sleep.assert_not_called()
        self.assertEqual(out, "")

    def test_recovers_after_two_connect_timeouts_waiting_2_then_5_seconds(self):
        ok = FakeResponse("x")
        timeout = requests.exceptions.ConnectTimeout("t")
        result, calls, out = self.run_get([timeout, timeout, ok])
        self.assertIs(result, ok)
        self.assertEqual(len(calls), 3)
        self.assertEqual([c.args[0] for c in self.sleep.call_args_list], [2, 5])
        self.assertIn("ConnectTimeout", out)
        self.assertIn("(2/3)", out)
        self.assertIn("(3/3)", out)

    def test_gives_up_after_three_attempts_and_raises_the_last_error(self):
        errors = [requests.exceptions.ConnectTimeout("1"), requests.exceptions.ConnectionError("2"),
                  requests.exceptions.ConnectTimeout("3")]
        result, calls, _ = self.run_get(errors)
        self.assertIs(result, errors[-1])
        self.assertEqual(len(calls), 3)
        self.assertEqual(self.sleep.call_count, 2)   # 마지막 실패 뒤에는 쉬지 않는다

    def test_read_timeout_and_broken_body_are_retried_too(self):
        ok = FakeResponse("x")
        for exc in (requests.exceptions.ReadTimeout("r"), requests.exceptions.ChunkedEncodingError("c"),
                    requests.exceptions.SSLError("s")):
            with self.subTest(exc=type(exc).__name__):
                result, calls, _ = self.run_get([exc, ok])
                self.assertIs(result, ok)
                self.assertEqual(len(calls), 2)

    def test_server_busy_statuses_are_retried_and_the_last_response_is_returned(self):
        busy = [FakeResponse("b"), FakeResponse("b"), FakeResponse("b")]
        for r in busy:
            r.status_code = 503
        result, calls, out = self.run_get(busy)
        self.assertIs(result, busy[-1])          # 예외로 바꾸지 않고 호출한 쪽이 처리하게 둔다
        self.assertEqual(len(calls), 3)
        self.assertIn("HTTP 503", out)

    def test_busy_then_ok_returns_the_ok_response(self):
        busy, ok = FakeResponse("b"), FakeResponse("ok")
        busy.status_code, ok.status_code = 429, 200
        result, calls, _ = self.run_get([busy, ok])
        self.assertIs(result, ok)
        self.assertEqual(len(calls), 2)

    def test_refusal_is_not_retried(self):
        forbidden = FakeResponse("no")
        forbidden.status_code = 403
        result, calls, _ = self.run_get([forbidden])
        self.assertIs(result, forbidden)
        self.assertEqual(len(calls), 1)
        self.sleep.assert_not_called()

    def test_other_errors_are_not_retried(self):
        bad = requests.exceptions.InvalidURL("bad")
        result, calls, _ = self.run_get([bad])
        self.assertIs(result, bad)
        self.assertEqual(len(calls), 1)

    def test_arguments_are_passed_through_unchanged(self):
        _, calls, _ = self.run_get([FakeResponse("x")], params={"a": "1"}, headers={"H": "v"}, timeout=10)
        self.assertEqual(calls[0][1], {"params": {"a": "1"}, "headers": {"H": "v"}, "timeout": 10})

    def test_log_names_the_host_but_not_the_full_url(self):
        _, _, out = self.run_get([requests.exceptions.ConnectTimeout("t"), FakeResponse("x")])
        self.assertIn("cafe.daum.net", out)
        self.assertNotIn("SECRET1", out)

    def test_response_without_a_status_code_is_returned_as_is(self):
        # 다른 테스트의 가짜 응답처럼 status_code가 없어도 깨지지 않는다
        plain = FakeResponse("x")
        plain.__dict__.pop("status_code", None)
        result, calls, _ = self.run_get([plain])
        self.assertIs(result, plain)
        self.assertEqual(len(calls), 1)



class DaumCollectTest(unittest.TestCase):
    """requests.get을 가짜로 바꿔 여러 게시판 순회를 검증한다."""

    def setUp(self):
        # (fldid, page) -> 응답 텍스트. 같은 dataid를 두 게시판이 각자 갖는 상황을 일부러 만든다.
        self.pages = {
            ("AAAA", 1): daum_page_text([("10", "A 최신", "26.12.15"), ("9", "A 중간", "26.12.12")], "f1", "l1"),
            ("AAAA", 2): daum_page_text([("8", "A 오래됨", "26.12.01")], "f2", "l2"),
            ("AAAA", 3): daum_page_text([("7", "A 더오래됨", "26.11.01")], "f3", "l3"),   # 호출되면 안 된다
            ("BBBB", 1): daum_page_text([("10", "B 최신", "26.12.14")], ""),            # 토큰 없음 = 마지막 페이지
        }
        self.requested = []

        def fake_get(url, headers=None, timeout=None):
            fld = re.search(r"fldid=(\w+)", url).group(1)
            pm = re.search(r"[?&]page=(\d+)", url)
            page = int(pm.group(1)) if pm else 1
            self.requested.append((fld, page, url, headers, timeout))
            return FakeResponse(self.pages[(fld, page)])

        self.fake_get = fake_get
        patches = [
            mock.patch.object(common.requests, "get", fake_get),
            mock.patch.object(daum_cafe.time, "sleep"),
            mock.patch("crawlers.common.time.sleep"),
            mock.patch.object(daum_cafe, "DAUM_CAFES", [{**DAUM_CAFE, "boards": [BOARD_A, BOARD_B]}]),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def collect(self, **kw):
        with redirect_stdout(io.StringIO()) as out:
            posts = daum_cafe.collect_posts(**kw)
        return posts, out.getvalue()

    def test_collects_every_board_and_tags_posts(self):
        posts, _ = self.collect(max_pages=5, date_from="2026-12-10", date_to="2026-12-15")
        got = {(p["board_id"], p["dataid"]) for p in posts}
        # 두 게시판의 dataid 10이 모두 살아남는다 — dataid만으로는 식별할 수 없다
        self.assertEqual(got, {("AAAA", "10"), ("AAAA", "9"), ("BBBB", "10")})
        urls = {p["url"] for p in posts}
        self.assertIn("https://cafe.daum.net/testcafe/AAAA/10", urls)
        self.assertIn("https://cafe.daum.net/testcafe/BBBB/10", urls)

    def test_stops_paging_once_page_is_older_than_from_date(self):
        self.collect(max_pages=5, date_from="2026-12-10")
        a_pages = [page for fld, page, *_ in self.requested if fld == "AAAA"]
        self.assertEqual(a_pages, [1, 2])   # 3페이지는 요청하지 않는다

    def test_requests_carry_timeout_and_board_referer(self):
        self.collect(max_pages=5, date_from="2026-12-10")
        for fld, _, _, headers, timeout in self.requested:
            self.assertIsNotNone(timeout)
            self.assertTrue(headers["Referer"].endswith(f"/testcafe/{fld}"))

    def test_page_two_uses_cursor_from_page_one(self):
        self.collect(max_pages=5, date_from="2026-12-10")
        url = next(u for fld, page, u, *_ in self.requested if fld == "AAAA" and page == 2)
        self.assertIn("firstbbsdepth=f1", url)
        self.assertIn("lastbbsdepth=l1", url)

    def test_warns_when_page_cap_cuts_the_period(self):
        _, out = self.collect(max_pages=1, date_from="2026-12-01")
        self.assertIn("⚠", out)
        self.assertIn("A 게시판", out)

    def test_a_transient_timeout_is_retried_instead_of_losing_the_whole_cafe(self):
        failures = [requests.exceptions.ConnectTimeout("t")]

        def flaky(url, **kw):
            if failures:
                raise failures.pop()
            return self.fake_get(url, **kw)

        with mock.patch.object(common.requests, "get", flaky):
            posts, out = self.collect(max_pages=5, date_from="2026-12-10", date_to="2026-12-15")
        self.assertEqual({(p["board_id"], p["dataid"]) for p in posts}, {("AAAA", "10"), ("AAAA", "9"), ("BBBB", "10")})
        self.assertIn("다시 시도", out)

    def test_a_cafe_that_never_answers_still_fails_loudly(self):
        # 재시도가 오류를 삼키면 안 된다: 계속 안 열리면 예외가 올라가 워크플로의 점검이 잡는다
        def dead(url, **kw):
            raise requests.exceptions.ConnectTimeout("t")

        with mock.patch.object(common.requests, "get", dead):
            with self.assertRaises(requests.exceptions.ConnectTimeout):
                self.collect(max_pages=5)

    def test_empty_first_page_reports_parse_failure_and_returns_nothing(self):
        self.pages[("BBBB", 1)] = "<html>error</html>"
        posts, out = self.collect(max_pages=5, date_from="2026-12-10")
        self.assertIn("목록 파싱 실패", out)
        self.assertNotIn("BBBB", {p["board_id"] for p in posts})


# ── 네이버 카페 ───────────────────────────────────────────

NAVER_CAFE = {"cafe": "ncafe", "clubid": "999", "boards": [{"id": "11", "name": "N1"}, {"id": "22", "name": "N2"}]}


def naver_result(articles, has_next):
    return FakeResponse(data={"message": {"result": {"articleList": articles, "hasNext": has_next}}})


def ts_ms(y, m, d):
    from datetime import datetime
    return int(datetime(y, m, d, 12).timestamp() * 1000)


class NaverCollectTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        data = {
            ("11", 1): naver_result([
                {"articleId": 500, "subject": "새 글", "writeDateTimestamp": ts_ms(2026, 12, 15)},
                {"articleId": 499, "subject": "글", "writeDateTimestamp": ts_ms(2026, 12, 12)},
            ], True),
            ("11", 2): naver_result([
                {"articleId": 498, "subject": "오래됨", "writeDateTimestamp": ts_ms(2026, 11, 1)},
            ], True),
            ("22", 1): naver_result([
                {"articleId": 700, "subject": "다른 게시판", "writeDateTimestamp": ts_ms(2026, 12, 14)},
            ], False),
        }

        def fake_get(url, params=None, headers=None, timeout=None):
            key = (params["search.menuid"], int(params["search.page"]))
            self.calls.append((key, params, timeout))
            return data[key]

        self.fake_get = fake_get
        patches = [
            mock.patch.object(common.requests, "get", fake_get),
            mock.patch.object(naver_cafe.time, "sleep"),
            mock.patch("crawlers.common.time.sleep"),
            mock.patch.object(naver_cafe, "NAVER_CAFES", [NAVER_CAFE]),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def collect(self, **kw):
        with redirect_stdout(io.StringIO()):
            return naver_cafe.collect_posts(**kw)

    def test_collects_every_board_with_fields(self):
        posts = self.collect(max_pages=5, date_from="2026-12-10", date_to="2026-12-15")
        self.assertEqual([(p["board_id"], p["board"], p["dataid"]) for p in posts],
                         [("11", "N1", "500"), ("11", "N1", "499"), ("22", "N2", "700")])
        self.assertEqual(posts[0]["source"], "naver_cafe")
        self.assertEqual(posts[0]["cafe"], "ncafe")
        self.assertEqual(posts[0]["created"], "2026-12-15")
        self.assertEqual(posts[0]["url"], "https://cafe.naver.com/f-e/cafes/999/articles/500")

    def test_each_board_is_queried_with_its_own_menuid(self):
        self.collect(max_pages=5, date_from="2026-12-10")
        self.assertEqual([k for k, *_ in self.calls], [("11", 1), ("11", 2), ("22", 1)])
        self.assertTrue(all(p["search.clubid"] == "999" for _, p, _ in self.calls))
        self.assertTrue(all(t is not None for *_, t in self.calls))

    def test_a_transient_connection_error_is_retried(self):
        failures = [requests.exceptions.ConnectionError("c")]

        def flaky(url, **kw):
            if failures:
                raise failures.pop()
            return self.fake_get(url, **kw)

        with mock.patch.object(common.requests, "get", flaky):
            posts = self.collect(max_pages=5, date_from="2026-12-10", date_to="2026-12-15")
        self.assertEqual([p["dataid"] for p in posts], ["500", "499", "700"])

    def test_period_filter_drops_old_posts(self):
        posts = self.collect(max_pages=5, date_from="2026-12-10", date_to="2026-12-15")
        self.assertNotIn("498", {p["dataid"] for p in posts})


if __name__ == "__main__":
    unittest.main()
