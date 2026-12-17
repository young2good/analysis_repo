"""parsing/intent.py 글 의도 분류 테스트.

app_creator 폴더에서 실행한다:
    python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import parsing  # noqa: E402
from parsing.intent import (  # noqa: E402
    INTENT_ETC,
    INTENT_HOSTING,
    INTENT_SEEKING,
    INTENT_TRANSFER,
    classify_intent,
    detect_closed,
)

MATCH_BOARD = "서울북부 평일축구"
TRANSFER_BOARDS = ("서울 구장 양도", "경기&인천 구장 양도", "축구장ㅣ양도양수")


class TitleRuleTest(unittest.TestCase):
    """게시판 정보 없이 제목만으로 정하는 기존 규칙 (회귀 방지)."""

    def check(self, title, expected, board=""):
        self.assertEqual(classify_intent(title, board), expected, title)

    def test_hosting(self):
        self.check("12월 13일 일요일 20-22시 불암산 매칭팀 초청합니다", INTENT_HOSTING)
        self.check("12/19 (토) 18~20시 살곶이 축구장 상대팀 구합니다", INTENT_HOSTING)
        self.check("파주 12/10(목)19-22시 금촌보조구장 매칭팀 구합니다~~!!", INTENT_HOSTING)

    def test_seeking(self):
        self.check("12월27일 오전06-08시 초청해주세요 (교환가능)", INTENT_SEEKING)
        self.check("19일 토요일 오전경기 초청부탁드립니다", INTENT_SEEKING)
        self.check("12/20 일요일 저녁 어디든 가능합니다", INTENT_SEEKING)

    def test_transfer_word_in_title(self):
        self.check("12.13 18~20시 인천 신트리공원 양도합니다(상대x)", INTENT_TRANSFER)
        self.check("★12월 13일 일요일 21-23시 부천 체육관 무료 양도 합니다. (상대 O)★", INTENT_TRANSFER)

    def test_transfer_word_beats_hosting_word(self):
        self.check("12/18 금요일 20-22 어린이 대공원 축구장 매치 구합니다.(매치양도)", INTENT_TRANSFER)

    def test_no_signal_is_etc(self):
        self.check("12/12 토 10-12시 동국대학교 대운동장", INTENT_ETC, MATCH_BOARD)
        self.check("매치연락주세요.", INTENT_ETC, MATCH_BOARD)
        self.check("마감", INTENT_ETC, MATCH_BOARD)

    def test_board_is_optional(self):
        self.assertEqual(classify_intent("12/12 토 10-12시 동국대학교 대운동장"), INTENT_ETC)


class OpponentMarkTest(unittest.TestCase):
    """제목에 상대O/X 표기가 있으면, 다른 단서가 없을 때 양도로 본다."""

    def test_marks_mean_transfer_even_in_a_match_board(self):
        titles = [
            "12/16(수) 하남종합운동장 20-22시(상대O)",
            "12/16(수) 하남종합운동장 20-22시 (상대o)",
            "12/5(토) 의왕축구장 6-8시 (상대x)",
            "12/13 (일) 오정구장 13~15 무료 상대방(O)",
            "12일(토) 16-18시 송도랜드마크 축구장 (상대팀o)",
            "12/11 금 21-23시 오정구장 무료(상대 ㅇ)",
            "12월 20일 오후2시인천대공원 (상대팀있음)",
            "12/13 일요일 20-22시 우장산 (상대없음)",
            "20일 일요일 효창운동장 저녁 6시 (상대0)",
            "12월 13일 (일) 16시 ~ 18시 강서 우장산축구장 (상대팀 X)",
        ]
        for title in titles:
            self.assertEqual(classify_intent(title, MATCH_BOARD), INTENT_TRANSFER, title)

    def test_explicit_hosting_or_seeking_words_win_over_the_mark(self):
        self.assertEqual(classify_intent("12/13 20-22시 불암산 초청합니다 (상대팀 없음)", MATCH_BOARD), INTENT_HOSTING)
        self.assertEqual(classify_intent("12/13 20-22시 초청해주세요 (상대 없음)", MATCH_BOARD), INTENT_SEEKING)

    def test_word_sangdae_alone_is_not_a_mark(self):
        self.assertEqual(classify_intent("12/13 20-22시 상대 팀 있으면 연락주세요", MATCH_BOARD), INTENT_ETC)
        self.assertEqual(classify_intent("12/13 20-22시 상대팀 구합니다", MATCH_BOARD), INTENT_HOSTING)


class TransferBoardTest(unittest.TestCase):
    """양도 게시판의 글은 제목에 '양도'가 없어도 양도다. 단, 제목에 분명한 다른 의도가 있으면 제목이 이긴다."""

    def test_bare_slot_posts_are_transfers(self):
        for board in TRANSFER_BOARDS:
            for title in (
                "12/12 토 08시~10시 백운공원축구장",
                "12월 20일 일요일 13-15시 아차산배수지축구장",
                "인천 율도공원B구장 아침07:00-09:00",
                "26일(토)/18:00~20:00/방배배수지체육공원",
            ):
                self.assertEqual(classify_intent(title, board), INTENT_TRANSFER, (board, title))

    def test_same_titles_in_a_match_board_stay_etc(self):
        self.assertEqual(classify_intent("12/12 토 08시~10시 백운공원축구장", MATCH_BOARD), INTENT_ETC)

    def test_marks_in_transfer_board(self):
        board = "서울 구장 양도"
        self.assertEqual(classify_intent("12/16(수) 하남종합운동장 20-22시(상대O)", board), INTENT_TRANSFER)
        self.assertEqual(classify_intent("12/5(토) 과천 관문체육공원 10-12시 상대팀x 50%가격으로 가져가세용", board), INTENT_TRANSFER)

    def test_slot_wanted_post_is_still_transfer_family(self):
        # 양수(받는 쪽) 요청도 양도·양수 게시판의 글이다
        title = "12/30(수) 20~22시 서울 서부·서남권 11대11 구장 양수합니다 (상대팀 X)"
        self.assertEqual(classify_intent(title, "축구장ㅣ양도양수"), INTENT_TRANSFER)

    def test_clear_title_signal_beats_the_board(self):
        # 실제로 양도 게시판에 올라온, 양도가 아닌 글 3건
        board = "축구장ㅣ양도양수"
        self.assertEqual(classify_intent("12월 20일 일 12~14시 과천문원체육공원 상대팀 구합니다.", board), INTENT_HOSTING)
        self.assertEqual(classify_intent("급구)금일 21-23시 부천체육관 초청드립니다", board), INTENT_HOSTING)
        self.assertEqual(classify_intent("1월 토요일 저녁 매칭 or 운동장 구합니다.", board), INTENT_HOSTING)

    def test_closed_notice_in_transfer_board(self):
        self.assertEqual(classify_intent("마감", "서울 구장 양도"), INTENT_TRANSFER)
        self.assertTrue(detect_closed("마감"))

    def test_new_transfer_board_is_picked_up_by_name(self):
        # boards.py에 '양도'가 들어간 이름의 게시판을 추가하면 코드 수정 없이 적용된다
        self.assertEqual(classify_intent("12/12 토 08시~10시 백운공원축구장", "풋살장ㅣ양도양수"), INTENT_TRANSFER)


class ClosedTest(unittest.TestCase):
    def test_detect_closed(self):
        self.assertTrue(detect_closed("[마감]12/13 일요일 용담근린16-18"))
        self.assertTrue(detect_closed("12.20 일요일 14~16시 용마산(마감)"))
        self.assertTrue(detect_closed("12월13일 일요일 오후 14~16 매칭완료"))
        self.assertFalse(detect_closed("12/13 일 20-22시 초청합니다"))

    def test_closed_is_independent_of_intent(self):
        p = parsing.enrich([{"title": "[마감] 12/13 일 20-22시 불암산 초청합니다", "created": "2026-12-10"}])[0]
        self.assertEqual((p["intent"], p["is_closed"]), (INTENT_HOSTING, True))


class EnrichIntentTest(unittest.TestCase):
    def test_enrich_passes_the_board_name(self):
        posts = parsing.enrich([
            {"title": "12/12 토 08시~10시 백운공원축구장", "created": "2026-12-10", "board": "경기&인천 구장 양도"},
            {"title": "12/12 토 08시~10시 백운공원축구장", "created": "2026-12-10", "board": "경기남부 주말축구"},
        ])
        self.assertEqual([p["intent"] for p in posts], [INTENT_TRANSFER, INTENT_ETC])

    def test_enrich_works_without_a_board_field(self):
        p = parsing.enrich([{"title": "12/12 토 08시~10시 백운공원축구장", "created": "2026-12-10"}])[0]
        self.assertEqual(p["intent"], INTENT_ETC)


if __name__ == "__main__":
    unittest.main()
