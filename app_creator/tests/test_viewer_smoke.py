"""kickoff.py 스모크 테스트: Streamlit AppTest로 화면을 실제로 한 번 그려 본다.

네트워크·서버 없이 돈다. 데이터는 tmp 파일이나 저장소의 posts_sample.json을 쓰므로 로컬의 posts_temp.json과
무관하다. streamlit이 없는 환경에서는 건너뛴다. "데이터 업데이트"는 run_script를 가짜로 바꿔 크롤링하지 않는다.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))

try:
    from streamlit.testing.v1 import AppTest
except ImportError:  # pragma: no cover
    AppTest = None

from viewer import data  # noqa: E402


@unittest.skipIf(AppTest is None, "streamlit이 설치된 환경에서만 실행한다")
class ViewerSmokeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def run_app(self, posts_json: Path, click_update=False, **patches):
        """data.POSTS_JSON을 posts_json으로 바꿔 놓고 뷰어를 한 번 실행한다(없는 경로면 샘플을 읽는다)."""
        with mock.patch.object(data, "POSTS_JSON", posts_json):
            at = AppTest.from_file(str(APP_DIR / "kickoff.py"), default_timeout=90).run()
            if click_update:
                at.button[0].click()
                at = at.run()
        return at

    def texts(self, elements):
        return [str(e.value) for e in elements]

    def test_renders_the_sample_without_exceptions(self):
        at = self.run_app(self.tmp / "missing.json")
        self.assertEqual(len(at.exception), 0)
        self.assertTrue(any("샘플 데이터입니다" in t for t in self.texts(at.caption)))
        html = "\n".join(self.texts(at.markdown))
        self.assertIn("hero-eyebrow\">KICKOFF<", html)  # 앱 이름이 히어로에 나온다
        self.assertIn("kpi-row", html)
        self.assertTrue("match-card" in html or "empty-note" in html)

    def test_old_format_file_is_explained_not_crashed(self):
        old = self.tmp / "old.json"
        sample = json.loads(data.SAMPLE_JSON.read_text(encoding="utf-8"))
        for p in sample:
            for key in ("repost_of", "reposts", "repost_count"):
                p.pop(key)
        old.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")
        at = self.run_app(old)
        self.assertEqual(len(at.exception), 0)
        message = "\n".join(self.texts(at.error))
        self.assertIn("옛 형식", message)
        for key in ("repost_of", "reposts", "repost_count"):
            self.assertIn(key, message)

    def test_empty_file_shows_a_notice(self):
        empty = self.tmp / "empty.json"
        empty.write_text("[]", encoding="utf-8")
        at = self.run_app(empty)
        self.assertEqual(len(at.exception), 0)
        self.assertTrue(any("표시할 글이 없습니다" in t for t in self.texts(at.info)))

    def test_update_button_runs_crawl_then_parse(self):
        with mock.patch("viewer.updater.run_script", return_value="ok") as run_script:
            at = self.run_app(self.tmp / "missing.json", click_update=True)
        self.assertEqual(len(at.exception), 0)
        names = [call.args[0] for call in run_script.call_args_list]
        self.assertEqual(names, ["crawl_posts.py", "parse_posts.py"])
        crawl_args = list(run_script.call_args_list[0].args)
        self.assertEqual(crawl_args[crawl_args.index("--max-pages") + 1], "1")  # 테스트값(viewer/updater.py)


if __name__ == "__main__":
    unittest.main()
