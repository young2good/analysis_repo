"""viewer/updater.py의 '게시글 새로고침을 보일지' 판별 테스트.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

APP_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))

try:
    import streamlit
except ImportError:  # pragma: no cover
    streamlit = None

from viewer import updater  # noqa: E402

CLOUD = Path("/mount/src/analysis_repo/app_creator")  # Streamlit Community Cloud가 저장소를 내려받는 자리
LOCAL = Path("E:/younghyun/git_younghyun/analysis_repo/app_creator")


class RefreshEnabledTest(unittest.TestCase):
    def test_local_shows_it_and_community_cloud_hides_it_when_nothing_is_set(self):
        self.assertTrue(updater.refresh_enabled(None, LOCAL))
        self.assertFalse(updater.refresh_enabled(None, CLOUD))

    def test_a_folder_that_only_looks_like_the_cloud_path_is_not_the_cloud(self):
        self.assertTrue(updater.refresh_enabled(None, Path("/home/me/mount/src/app_creator")))

    def test_off_values_hide_it_even_locally(self):
        for value in ("0", "false", "FALSE", "off", " no ", "N"):
            self.assertFalse(updater.refresh_enabled(value, LOCAL), value)

    def test_on_values_show_it_even_on_the_cloud(self):
        for value in ("1", "true", "True", "ON", " yes ", "y"):
            self.assertTrue(updater.refresh_enabled(value, CLOUD), value)

    def test_empty_or_unknown_values_fall_back_to_the_automatic_choice(self):
        for value in ("", "  ", "maybe", "2"):
            self.assertTrue(updater.refresh_enabled(value, LOCAL), value)
            self.assertFalse(updater.refresh_enabled(value, CLOUD), value)

    def test_the_real_app_folder_here_is_not_the_cloud(self):
        # 이 테스트가 돌아가는 곳(로컬·CI)에서 기본값이 '보임'이어야 다른 화면 테스트가 성립한다.
        self.assertTrue(updater.refresh_enabled(None))


class ReadSettingTest(unittest.TestCase):
    def test_environment_variable_comes_first(self):
        with mock.patch.dict(os.environ, {"KICKOFF_REFRESH": "0"}):
            self.assertEqual(updater.read_setting("KICKOFF_REFRESH"), "0")

    @unittest.skipIf(streamlit is None, "streamlit이 설치된 환경에서만 실행한다")
    def test_falls_back_to_streamlit_secrets_and_turns_values_into_text(self):
        env = {k: v for k, v in os.environ.items() if k != "KICKOFF_REFRESH"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(streamlit, "secrets", {"KICKOFF_REFRESH": 0}):
            self.assertEqual(updater.read_setting("KICKOFF_REFRESH"), "0")

    @unittest.skipIf(streamlit is None, "streamlit이 설치된 환경에서만 실행한다")
    def test_missing_secrets_file_is_the_same_as_no_setting(self):
        class NoSecrets:
            def get(self, name, default=None):
                raise FileNotFoundError("no secrets.toml")

        env = {k: v for k, v in os.environ.items() if k != "KICKOFF_REFRESH"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(streamlit, "secrets", NoSecrets()):
            self.assertIsNone(updater.read_setting("KICKOFF_REFRESH"))


if __name__ == "__main__":
    unittest.main()
