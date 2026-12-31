"""viewer/updater.py의 '게시글 새로고침을 보일지' 판별 테스트.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import os
import sys
import threading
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


class FakeClock:
    """시간을 손으로 움직이는 시계. 10분을 실제로 기다리지 않고 쿨다운을 확인한다."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class RefreshGateTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.gate = updater.RefreshGate(cooldown=600, max_run=1200, clock=self.clock)

    def test_it_starts_ready(self):
        self.assertEqual(self.gate.status(), (updater.READY, 0))

    def test_only_one_person_gets_through_while_a_refresh_is_running(self):
        self.assertTrue(self.gate.try_start())
        self.clock.now += 5
        self.assertEqual(self.gate.status(), (updater.RUNNING, 5))
        self.assertFalse(self.gate.try_start())

    def test_the_ten_minutes_count_from_the_moment_the_refresh_finishes(self):
        self.gate.try_start()
        self.clock.now += 240  # 크롤링이 4분 걸렸다
        self.gate.finish()
        self.assertEqual(self.gate.status(), (updater.COOLING, 600))  # 끝난 순간부터 10:00
        self.assertFalse(self.gate.try_start())
        self.clock.now += 1
        self.assertEqual(self.gate.status(), (updater.COOLING, 599))
        self.clock.now += 598.5
        self.assertEqual(self.gate.status(), (updater.COOLING, 1))  # 남은 0.5초도 1초로 올려 센다
        self.clock.now += 0.5
        self.assertEqual(self.gate.status(), (updater.READY, 0))
        self.assertTrue(self.gate.try_start())  # 풀리면 다시 누를 수 있다

    def test_a_failed_refresh_also_starts_the_countdown(self):
        # 실패해도 finish()를 부르므로 같다. 크롤링이 막힌 상태에서 계속 두드리지 않게 한다.
        self.gate.try_start()
        self.gate.finish()
        self.assertEqual(self.gate.status()[0], updater.COOLING)

    def test_a_refresh_that_never_reports_back_is_released_after_the_longest_run(self):
        self.gate.try_start()
        self.clock.now += 1199
        self.assertEqual(self.gate.status()[0], updater.RUNNING)
        self.clock.now += 1
        self.assertEqual(self.gate.status(), (updater.READY, 0))  # 중간에 끊겨 finish()가 안 불린 경우
        self.assertTrue(self.gate.try_start())

    def test_zero_cooldown_means_no_waiting(self):
        self.gate.cooldown = 0
        self.gate.try_start()
        self.gate.finish()
        self.assertEqual(self.gate.status(), (updater.READY, 0))

    def test_reset_forgets_everything(self):
        self.gate.try_start()
        self.gate.finish()
        self.gate.reset()
        self.assertEqual(self.gate.status(), (updater.READY, 0))

    def test_pressing_at_the_same_moment_lets_exactly_one_through(self):
        gate = updater.RefreshGate()  # 진짜 시계
        results, barrier = [], threading.Barrier(30)

        def press():
            barrier.wait()
            results.append(gate.try_start())

        threads = [threading.Thread(target=press) for _ in range(30)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(results.count(True), 1)


class CooldownTextTest(unittest.TestCase):
    def test_cooldown_setting_is_seconds_with_ten_minutes_as_the_default(self):
        self.assertEqual(updater.cooldown_seconds(None), 600)
        self.assertEqual(updater.cooldown_seconds("30"), 30)
        self.assertEqual(updater.cooldown_seconds(" 45 "), 45)
        self.assertEqual(updater.cooldown_seconds("0"), 0)  # 0이면 제한 없음(개발용)
        for bad in ("", "abc", "-5", "1.5"):
            self.assertEqual(updater.cooldown_seconds(bad), 600, bad)

    def test_countdown_reads_as_minutes_and_seconds(self):
        self.assertIn("다시 누를 수 있기까지 10:00", updater.countdown_text(updater.COOLING, 600))
        self.assertIn("다시 누를 수 있기까지 09:42", updater.countdown_text(updater.COOLING, 582))
        self.assertIn("다시 누를 수 있기까지 00:01", updater.countdown_text(updater.COOLING, 1))

    def test_while_running_it_says_so_instead_of_counting(self):
        text = updater.countdown_text(updater.RUNNING, 12)
        self.assertIn("새로고침 중", text)
        self.assertNotRegex(text, r"\d\d:\d\d")


if __name__ == "__main__":
    unittest.main()
