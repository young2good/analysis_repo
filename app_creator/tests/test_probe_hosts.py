"""워크플로의 접속 진단 스크립트(.github/scripts/probe_hosts.py)와 crawl_posts.py의 --keep-going 테스트.

네트워크 없이 requests.get과 크롤러를 가짜로 바꿔 검증한다. app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import importlib.util
import io
import json
import os
import socket
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import requests

APP_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))

import crawl_posts  # noqa: E402

SCRIPT = APP_DIR.parent / ".github" / "scripts" / "probe_hosts.py"
spec = importlib.util.spec_from_file_location("probe_hosts", SCRIPT)
probe_hosts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe_hosts)


class Resp:
    def __init__(self, status=200, text="", payload=None):
        self.status_code = status
        self.text = text
        self._payload = payload

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


def ok_for(target):
    """대상마다 '정상'으로 판정되는 가짜 응답."""
    if "bbs_list" in target.url:
        return Resp(text="... firstBbsDepth: 'A1', lastBbsDepth: 'B2' ...")
    if "ArticleListV2" in target.url:
        return Resp(payload={"message": {"result": {"articleList": [{}, {}]}}})
    return Resp()


class ClassifyTest(unittest.TestCase):
    def test_connect_timeout_is_not_confused_with_a_plain_connection_error(self):
        # ConnectTimeout은 ConnectionError의 하위 클래스라 순서가 틀리면 "연결 오류"로 잘못 나온다
        self.assertEqual(probe_hosts.classify(requests.exceptions.ConnectTimeout()), "연결 시간 초과")
        self.assertEqual(probe_hosts.classify(requests.exceptions.ConnectionError()), "연결 오류")
        self.assertEqual(probe_hosts.classify(requests.exceptions.ReadTimeout()), "응답 시간 초과")
        self.assertEqual(probe_hosts.classify(requests.exceptions.SSLError()), "SSL 오류")
        self.assertEqual(probe_hosts.classify(requests.exceptions.TooManyRedirects()), "TooManyRedirects")


class ContentCheckTest(unittest.TestCase):
    def test_daum_list_needs_the_paging_marker(self):
        self.assertTrue(probe_hosts.daum_list_check(Resp(text="firstBbsDepth: 'x'"))[0])
        good, note = probe_hosts.daum_list_check(Resp(text="<html>접근이 제한되었습니다</html>"))
        self.assertFalse(good)
        self.assertIn("목록 구조 없음", note)
        self.assertFalse(probe_hosts.daum_list_check(Resp(status=403, text="firstBbsDepth: 'x'"))[0])

    def test_naver_list_needs_json_with_article_list(self):
        good, note = probe_hosts.naver_list_check(Resp(payload={"message": {"result": {"articleList": [{}]}}}))
        self.assertTrue(good)
        self.assertIn("글 1개", note)
        self.assertFalse(probe_hosts.naver_list_check(Resp(text="<html>"))[0])            # JSON 아님
        self.assertFalse(probe_hosts.naver_list_check(Resp(payload={"message": {"result": {}}}))[0])
        self.assertFalse(probe_hosts.naver_list_check(Resp(payload={"x": 1}))[0])
        self.assertFalse(probe_hosts.naver_list_check(Resp(status=429, payload={}))[0])


class ProbeTest(unittest.TestCase):
    def target(self, check=probe_hosts.reachable_check):
        return probe_hosts.Target("t", "https://example.invalid/", check)

    def test_exception_becomes_a_result_instead_of_propagating(self):
        get = mock.Mock(side_effect=requests.exceptions.ConnectTimeout("boom"))
        result = probe_hosts.probe_once(self.target(), get=get)
        self.assertFalse(result["ok"])
        self.assertIsNone(result["status"])
        self.assertEqual(result["error"], "연결 시간 초과")

    def test_blocked_page_with_status_200_is_not_ok(self):
        get = mock.Mock(return_value=Resp(text="blocked"))
        result = probe_hosts.probe_once(self.target(probe_hosts.daum_list_check), get=get)
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 200)
        self.assertIn("목록 구조 없음", result["note"])

    def test_probe_repeats_and_pauses_between_attempts_only(self):
        get = mock.Mock(return_value=Resp())
        sleep = mock.Mock()
        results = probe_hosts.probe(self.target(), attempts=3, get=get, sleep=sleep)
        self.assertEqual(len(results), 3)
        self.assertEqual(get.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_request_gets_the_targets_params_and_headers_and_a_timeout(self):
        t = probe_hosts.Target("t", "https://x/", probe_hosts.reachable_check, params={"a": "1"}, headers={"H": "v"})
        get = mock.Mock(return_value=Resp())
        probe_hosts.probe_once(t, get=get)
        _, kwargs = get.call_args
        self.assertEqual(kwargs["params"], {"a": "1"})
        self.assertEqual(kwargs["headers"], {"H": "v"})
        self.assertEqual(kwargs["timeout"], probe_hosts.TIMEOUT)


class ResolveTest(unittest.TestCase):
    def test_dns_failure_is_reported_not_raised(self):
        text = probe_hosts.resolve("nope.invalid", getaddrinfo=mock.Mock(side_effect=socket.gaierror("no")))
        self.assertIn("DNS 실패", text)

    def test_addresses_are_deduplicated_and_shortened(self):
        infos = [(0, 0, 0, "", (f"1.1.1.{i % 5}", 443)) for i in range(10)]
        text = probe_hosts.resolve("x", getaddrinfo=mock.Mock(return_value=infos))
        self.assertIn("1.1.1.0", text)
        self.assertTrue(text.endswith("…"))


class MainTest(unittest.TestCase):
    def run_main(self, get):
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "summary.md"
            env = {k: v for k, v in os.environ.items() if k != "GITHUB_STEP_SUMMARY"}
            env["GITHUB_STEP_SUMMARY"] = str(summary)
            out = io.StringIO()
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(probe_hosts, "resolve", return_value="1.2.3.4"), \
                    mock.patch.object(probe_hosts, "GAP_SEC", 0), \
                    redirect_stdout(out):
                code = probe_hosts.main(["probe_hosts.py"], get=get)
            return code, out.getvalue(), summary.read_text(encoding="utf-8")

    def test_targets_use_the_crawlers_own_first_requests(self):
        targets = {t.name: t for t in probe_hosts.build_targets()}
        daum = targets["다음 카페 목록 (크롤러 첫 요청)"]
        self.assertIn("cafe.daum.net/_c21_/bbs_list?grpid=", daum.url)
        self.assertIn("Referer", daum.headers)
        naver = targets["네이버 카페 목록 API (크롤러 첫 요청)"]
        self.assertEqual(naver.params["search.page"], "1")
        self.assertIn("search.clubid", naver.params)

    def test_everything_open(self):
        def get(url, params=None, headers=None, timeout=None):
            target = next(t for t in probe_hosts.build_targets() if t.url == url)
            return ok_for(target)

        code, out, summary = self.run_main(get)
        self.assertEqual(code, 0)
        self.assertIn("| 다음 카페 목록 (크롤러 첫 요청) | 3/3 |", summary)
        self.assertIn("- 다음: 모두 열립니다.", summary)
        self.assertIn("- 네이버: 모두 열립니다.", summary)
        self.assertEqual(out.strip(), summary.strip())

    def test_daum_unreachable_but_naver_open_still_exits_zero_and_explains(self):
        def get(url, params=None, headers=None, timeout=None):
            if "daum.net" in url:
                raise requests.exceptions.ConnectTimeout("timed out")
            target = next(t for t in probe_hosts.build_targets() if t.url == url)
            return ok_for(target)

        code, _, summary = self.run_main(get)
        self.assertEqual(code, 0)  # 진단은 크롤링을 막지 않는다
        self.assertIn("연결 시간 초과 ×3", summary)
        self.assertIn("0/3", summary)
        self.assertIn("- 다음: 하나도 열리지 않습니다. 연결 시간 초과가 반복되면", summary)
        self.assertIn("- 네이버: 모두 열립니다.", summary)

    def test_a_site_with_no_targets_is_not_mentioned(self):
        only_other = probe_hosts.Target("다른 곳", "https://example.invalid/", probe_hosts.reachable_check)
        get = mock.Mock(side_effect=requests.exceptions.ConnectTimeout())
        _, _, summary = self.run_main_with(get, [only_other])
        self.assertNotIn("- 다음", summary)
        self.assertNotIn("- 네이버", summary)

    def run_main_with(self, get, targets):
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "summary.md"
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary)}), \
                    mock.patch.object(probe_hosts, "resolve", return_value="-"), \
                    mock.patch.object(probe_hosts, "GAP_SEC", 0), \
                    redirect_stdout(out):
                code = probe_hosts.main(["probe_hosts.py"], targets=targets, get=get)
            return code, out.getvalue(), summary.read_text(encoding="utf-8")

    def test_partly_open_is_called_partly_open(self):
        def get(url, params=None, headers=None, timeout=None):
            if "cafe.naver.com" in url:
                return Resp(status=403)
            target = next(t for t in probe_hosts.build_targets() if t.url == url)
            return ok_for(target)

        _, _, summary = self.run_main(get)
        self.assertIn("HTTP 403 (내용 이상) ×3", summary)
        self.assertIn("- 네이버: 일부만 열립니다", summary)


class FakeCrawler:
    def __init__(self, source, posts=None, error=None):
        self.SOURCE = source
        self.posts = posts or []
        self.error = error

    def collect_posts(self, **kwargs):
        if self.error:
            raise self.error
        return list(self.posts)


class KeepGoingTest(unittest.TestCase):
    def run_main(self, crawlers, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "posts_raw.json"
            out = io.StringIO()
            with mock.patch.object(crawl_posts, "RAW_JSON", raw), \
                    mock.patch.object(crawl_posts, "CRAWLERS", crawlers), \
                    redirect_stdout(out):
                try:
                    crawl_posts.main(days=3, **kwargs)
                    error = None
                except Exception as exc:  # noqa: BLE001
                    error = exc
            written = json.loads(raw.read_text(encoding="utf-8")) if raw.exists() else None
            return error, out.getvalue(), written

    def test_default_stops_at_the_first_error_and_writes_nothing(self):
        # 앱의 새로고침 버튼이 기대는 동작: 실패하면 기존 파일을 건드리지 않는다
        crawlers = [FakeCrawler("daum_cafe", error=requests.exceptions.ConnectTimeout("x")),
                    FakeCrawler("naver_cafe", posts=[{"source": "naver_cafe"}])]
        error, _, written = self.run_main(crawlers)
        self.assertIsInstance(error, requests.exceptions.ConnectTimeout)
        self.assertIsNone(written)

    def test_keep_going_reports_the_failure_and_still_collects_the_rest(self):
        crawlers = [FakeCrawler("daum_cafe", error=requests.exceptions.ConnectTimeout("timed out after 10s")),
                    FakeCrawler("naver_cafe", posts=[{"source": "naver_cafe", "title": "a"}])]
        error, out, written = self.run_main(crawlers, keep_going=True)
        self.assertIsNone(error)
        self.assertIn("[daum_cafe] 수집 실패: ConnectTimeout: timed out after 10s", out)
        self.assertIn("[naver_cafe] 1개 수집", out)
        self.assertEqual(written, [{"source": "naver_cafe", "title": "a"}])

    def test_keep_going_does_not_change_a_clean_run(self):
        crawlers = [FakeCrawler("daum_cafe", posts=[{"source": "daum_cafe"}]),
                    FakeCrawler("naver_cafe", posts=[{"source": "naver_cafe"}])]
        error, out, written = self.run_main(crawlers, keep_going=True)
        self.assertIsNone(error)
        self.assertNotIn("수집 실패", out)
        self.assertEqual(len(written), 2)

    def test_long_error_text_is_cut(self):
        crawlers = [FakeCrawler("daum_cafe", error=RuntimeError("x" * 1000))]
        _, out, _ = self.run_main(crawlers, keep_going=True)
        failure_line = next(line for line in out.splitlines() if "수집 실패" in line)
        self.assertLess(len(failure_line), 400)

    def test_cli_offers_the_flag(self):
        # --help는 크롤링을 시작하지 않고 설명만 찍고 끝난다 (실제 크롤링·파일 쓰기 없음)
        import subprocess
        done = subprocess.run([sys.executable, "-X", "utf8", str(APP_DIR / "crawl_posts.py"), "--help"],
                              capture_output=True, text=True, encoding="utf-8", cwd=str(APP_DIR))
        self.assertEqual(done.returncode, 0)
        self.assertIn("--keep-going", done.stdout)


if __name__ == "__main__":
    unittest.main()
