"""워크플로의 크롤링 점검 스크립트(.github/scripts/check_crawl.py) 테스트.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "check_crawl.py"

spec = importlib.util.spec_from_file_location("check_crawl", SCRIPT)
check_crawl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_crawl)


def post(source, board="b", n=1):
    return [{"source": source, "board": board, "title": f"t{i}"} for i in range(n)]


class SummarizeTest(unittest.TestCase):
    def test_both_sources_present_passes(self):
        result = check_crawl.summarize(post("daum_cafe", "a", 3) + post("naver_cafe", "b", 2) + post("naver_cafe", "c", 1))
        self.assertEqual(result["problems"], [])
        self.assertEqual(result["by_source"], {"daum_cafe": 3, "naver_cafe": 3})
        self.assertEqual(result["total"], 6)
        self.assertEqual(result["boards_with_posts"], 3)

    def test_a_source_with_no_posts_fails_even_though_nothing_crashed(self):
        # 다음이 막히면 오류 없이 0건이 된다
        result = check_crawl.summarize(post("naver_cafe", "b", 5))
        self.assertEqual(result["problems"], ["daum_cafe: 수집된 글이 0건"])

    def test_empty_result_fails_for_every_source(self):
        result = check_crawl.summarize([])
        self.assertEqual(len(result["problems"]), 2)

    def test_parse_failure_lines_in_the_log_are_counted_but_do_not_fail_by_themselves(self):
        log = "[daum_cafe] c / 게시판1: 목록 파싱 실패\n[daum_cafe] c / 게시판2: 목록 파싱 실패\nok\n"
        result = check_crawl.summarize(post("daum_cafe") + post("naver_cafe"), log)
        self.assertEqual(result["parse_failures"], 2)
        self.assertEqual(result["problems"], [])


class SourceFailureTest(unittest.TestCase):
    LOG = ("수집 기간(작성일 기준): 2026-12-18 ~ 2027-01-01 (최근 14일) / 게시판당 최대 40페이지\n"
           "[daum_cafe] 수집 실패: ConnectTimeout: cafe.daum.net timed out\n"
           "[naver_cafe] 1291개 수집\n")

    def test_failure_lines_from_the_crawler_are_collected(self):
        result = check_crawl.summarize(post("naver_cafe", "b", 3), self.LOG)
        self.assertEqual(result["source_failures"], ["[daum_cafe] 수집 실패: ConnectTimeout: cafe.daum.net timed out"])
        self.assertEqual(result["problems"], ["daum_cafe: 수집된 글이 0건"])

    def test_summary_shows_the_reason_under_the_failure(self):
        text = check_crawl.render(check_crawl.summarize(post("naver_cafe", "b", 3), self.LOG))
        self.assertIn("크롤러가 남긴 실패 원인:", text)
        self.assertIn("- `[daum_cafe] 수집 실패: ConnectTimeout: cafe.daum.net timed out`", text)

    def test_no_reason_section_when_nothing_failed(self):
        text = check_crawl.render(check_crawl.summarize(post("daum_cafe") + post("naver_cafe"), "정상 로그\n"))
        self.assertNotIn("실패 원인", text)


class MainTest(unittest.TestCase):
    def run_main(self, posts, log=None):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "posts_raw.json"
            raw.write_text(json.dumps(posts, ensure_ascii=False), encoding="utf-8")
            argv = ["check_crawl.py", str(raw)]
            if log is not None:
                log_path = Path(tmp) / "crawl.log"
                log_path.write_text(log, encoding="utf-8")
                argv.append(str(log_path))
            summary = Path(tmp) / "summary.md"
            env = {k: v for k, v in os.environ.items() if k != "GITHUB_STEP_SUMMARY"}
            env["GITHUB_STEP_SUMMARY"] = str(summary)
            out = io.StringIO()
            with mock.patch.dict(os.environ, env, clear=True), redirect_stdout(out):
                code = check_crawl.main(argv)
            return code, out.getvalue(), summary.read_text(encoding="utf-8")

    def test_passing_run_returns_zero_and_writes_the_job_summary(self):
        code, out, summary = self.run_main(post("daum_cafe", "a", 2) + post("naver_cafe", "b", 2))
        self.assertEqual(code, 0)
        self.assertIn("모든 출처에서 글을 받았습니다", summary)
        self.assertIn("| daum_cafe | 2 |", summary)
        self.assertEqual(out.strip(), summary.strip())

    def test_blocked_source_returns_one_and_says_which(self):
        code, _, summary = self.run_main(post("naver_cafe", "b", 4), log="[daum_cafe] x: 목록 파싱 실패\n")
        self.assertEqual(code, 1)
        self.assertIn("daum_cafe: 수집된 글이 0건", summary)
        self.assertIn("막았을 수 있습니다", summary)
        self.assertIn("목록 파싱 실패 표시: 1건", summary)

    def test_missing_argument_is_a_usage_error(self):
        with redirect_stdout(io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(check_crawl.main(["check_crawl.py"]), 2)


if __name__ == "__main__":
    unittest.main()
