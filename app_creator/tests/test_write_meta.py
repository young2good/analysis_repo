"""워크플로의 meta.json 작성 스크립트(.github/scripts/write_meta.py) 테스트.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "write_meta.py"

spec = importlib.util.spec_from_file_location("write_meta", SCRIPT)
write_meta = importlib.util.module_from_spec(spec)
spec.loader.exec_module(write_meta)

NOW = datetime(2027, 1, 2, 3, 4, 5, tzinfo=timezone.utc)


class BuildMetaTest(unittest.TestCase):
    def test_stamp_is_utc_with_a_z_and_posts_are_counted_once_per_url(self):
        posts = [{"url": "a"}, {"url": "a"}, {"url": "b"}]  # 한 글이 날짜마다 항목으로 나뉘면 url이 같다
        self.assertEqual(write_meta.build_meta(posts, now=NOW), {"generated_at": "2027-01-02T03:04:05Z", "posts": 2})

    def test_another_zone_is_converted_to_utc(self):
        kst = datetime(2027, 1, 2, 12, 4, 5, tzinfo=timezone(timedelta(hours=9)))
        self.assertEqual(write_meta.build_meta([], now=kst)["generated_at"], "2027-01-02T03:04:05Z")

    def test_days_and_run_id_are_added_only_when_given(self):
        meta = write_meta.build_meta([], days=3, run_id=12345, now=NOW)
        self.assertEqual((meta["days"], meta["run_id"]), (3, "12345"))
        self.assertNotIn("days", write_meta.build_meta([], now=NOW))
        self.assertNotIn("run_id", write_meta.build_meta([], now=NOW))

    def test_the_stamp_is_what_the_app_reads(self):
        """앱(viewer/data.py)이 이 스크립트가 만든 generated_at을 한국 시각으로 읽을 수 있어야 한다."""
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from viewer import data
        body = json.dumps(write_meta.build_meta([], now=NOW)).encode()
        self.assertEqual(data._parse_generated_at(body).strftime("%Y-%m-%d %H:%M"), "2027-01-02 12:04")


class MainTest(unittest.TestCase):
    def test_writes_utf8_json_with_a_final_newline(self):
        with tempfile.TemporaryDirectory() as tmp:
            posts, out = Path(tmp) / "posts_temp.json", Path(tmp) / "meta.json"
            posts.write_text(json.dumps([{"url": "a", "title": "글"}], ensure_ascii=False), encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                code = write_meta.main([str(out), str(posts), "--days", "3", "--run-id", "99"])
            self.assertEqual(code, 0)
            text = out.read_text(encoding="utf-8")
            self.assertTrue(text.endswith("\n"))
            meta = json.loads(text)
            self.assertEqual((meta["posts"], meta["days"], meta["run_id"]), (1, 3, "99"))
            self.assertRegex(meta["generated_at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


if __name__ == "__main__":
    unittest.main()
