"""게시글 제목에서 경기 날짜·시간을 추출해 정규화하는 모듈.

parse_posts.py 파이프라인에서 사용한다. 출력 형식:
  - 날짜: "YYYY-MM-DD", 모르면 "".
      연도가 없는 표기는 게시일(created)에서 가장 가까운 해로 정한다 (12월 말 글의 "1/3"은 다음 해).
      월 없이 일만 있는 표기("20일(일)")는 게시일 3일 전 이후에 처음 오는 그 날짜로 정한다.
      월만 있는 표기("12월")나 해석할 수 없는 날짜는 날짜 미정("")으로 둔다.
      날짜가 여러 개 나열되면 가장 앞의 날짜 하나만 쓴다. 단 월 없이 나열한 날짜("13.20.27일")는 미정이다.
  - 시간: 24시간제 "HH:MM". 시작·종료를 따로 반환한다.
      시간이 하나만 있으면 시작 시간으로 보고 종료 시간은 비운다. 시간을 모르면 둘 다 "".
      오전/오후 표기가 없는 시각 중 1~5시는 오후로 본다 ("2~4시" → 14:00~16:00).
      6~11시는 오전, 12시 이후는 적힌 그대로다.
      단, 제목에 저녁·야간·밤·심야가 있으면 1~11시를 오후로 본다("저녁 9-11시" → 21:00~23:00).
      새벽·아침이 있으면 1~5시 오후 추정을 하지 않는다. 직접 쓴 오전/오후가 항상 우선한다 (config.EVENING_WORDS).
      "19:00:-21:00", "08 : 00 ~ 11 : 00", "초안산12-14"처럼 구분자·공백이 흔들리거나 한글에 붙은 표기도 읽는다.
  - 표시용: "20:00~23:00", 종료를 모르면 "20:00~", 시간을 모르면 "".
  - 시간대: 시작 시각 기준 "오전"/"낮"/"저녁", 시작 시간을 모르면 "". 구간은 config.TIME_BANDS.
"""
import re
from datetime import date, timedelta

from .config import EVENING_WORDS, MORNING_WORDS, TIME_BANDS

# ── 날짜 ────────────────────────────────────────
# 연도가 있는 표기: 2026.12.13 / 26.12.17. 마지막 숫자 바로 뒤의 콜론은 시각이다("12.12/ 12:00"의 12:00).
_FULL_DATE = re.compile(r'(?<!\d)(\d{4}|\d{2})\s*[./]\s*(\d{1,2})\s*[./]\s*(\d{1,2})(?![\d:])')
# 2026-12-16 처럼 하이픈으로 쓴 날짜. 시간 범위("10-12-14")와 겹치지 않게 연도 네 자리만 읽는다.
_ISO_DATE = re.compile(r'(?<![\d-])(\d{4})-(\d{1,2})-(\d{1,2})(?![\d:-])')
# 12월 6일 / 12월6
_KOR_DATE = re.compile(r'(\d{1,2})월\s*(\d{1,2})일?')
# 12/6, 12.6. 뒤에 숫자 그룹이 더 이어지는 나열("6.13.20.27일")은 날짜로 보지 않는다. 다만 이어지는 숫자가
# 시각이면("12.12/ 12:00~14:00") 날짜가 맞다. 앞에 "숫자-"가 붙은 것은 시간 범위의 끝이다("08-10 / 10-12"의 10 / 10).
_MD_DATE = re.compile(r'(?<![\d./])(?<!\d-)(\d{1,2})\s*[./]\s*(\d{1,2})(?!\d)(?!\s*[./]\s*\d{1,2}(?![\d:]))')


def _parse_created(created):
    try:
        return date.fromisoformat(str(created)[:10])
    except ValueError:
        return None


def _nearest_date(month, day, ref):
    """ref(게시일)에서 가장 가까운 해의 month/day를 date로 돌려준다. 없는 날짜면 None."""
    best = None
    for year in (ref.year - 1, ref.year, ref.year + 1):
        try:
            d = date(year, month, day)
        except ValueError:
            continue
        key = (abs((d - ref).days), -d.toordinal())  # 거리가 같으면 더 늦은 날짜
        if best is None or key < best[0]:
            best = (key, d)
    return best[1] if best else None


# 월 없이 일만 적은 "20일(일)", "13일 일요일". 요일("일요일")·기간("3일간", "2일차")·"7일 이내"는 날짜가 아니다.
_MONTHLESS_DAY = re.compile(r'(?<!\d)(\d{1,2})\s*일(?!요일|[간차째전후뒤\d])(?!\s*(?:연속|이내|마다|동안))')
# 월이 없으면 게시일 며칠 전까지를 같은 날로 본다. 요일이 적힌 글 88건으로 정했다: 3~7일은 모두 요일이 맞고,
# 14일로 넓히면 "27일 일요일"(12/11 게시)을 11/27로 읽는 글이 생긴다.
_PAST_GRACE_DAYS = 3
# 일 없이 월만 적은 "1월", "12월매치"
_BARE_MONTH = re.compile(r'(?<!\d)(\d{1,2})월')


def _monthless_day(title):
    """월 없이 적은 경기일("20일"). 날짜 나열의 끝 숫자("13.20.27일"의 27일, "13~15일")는 첫 날짜가 아니므로 읽지 않는다."""
    for m in _MONTHLESS_DAY.finditer(title):
        before = title[:m.start()].rstrip()
        if before and (before[-1] in ",.·/~-" or before[-1].isdigit() or before[-1] == "월"):
            continue
        return int(m.group(1))
    return None


def _upcoming_date(day, ref):
    """ref(게시일) _PAST_GRACE_DAYS일 전 이후에 처음 오는 day일. 월이 없는 표기에 쓴다. 없는 날짜면 None."""
    earliest = ref - timedelta(days=_PAST_GRACE_DAYS)
    best = None
    for offset in (-1, 0, 1, 2):
        month = ref.month - 1 + offset
        try:
            d = date(ref.year + month // 12, month % 12 + 1, day)
        except ValueError:
            continue
        if d >= earliest and (best is None or d < best):
            best = d
    return best


def extract_date(title: str, created="") -> str:
    """제목에서 경기 날짜를 "YYYY-MM-DD"로 추출한다. 모르면 "".

    created는 게시일("YYYY-MM-DD ..."). 연도가 없는 표기의 연도를 정하는 기준이다.
    """
    for pattern in (_FULL_DATE, _ISO_DATE):
        for m in pattern.finditer(title):
            y, mo, d = m.groups()
            year = int(y) + 2000 if len(y) == 2 else int(y)
            try:
                return date(year, int(mo), int(d)).isoformat()
            except ValueError:
                continue

    ref = _parse_created(created)
    if ref is None:
        return ""
    for pattern in (_KOR_DATE, _MD_DATE):
        for m in pattern.finditer(title):
            d = _nearest_date(int(m.group(1)), int(m.group(2)), ref)
            if d:
                return d.isoformat()
    day = _monthless_day(title)
    if day:
        # 일은 따로 적고 월은 앞에 한 번만 적은 글("27년 1월 경기 초청합니다 (23일 삼산)", "12월 일요일 (13일, 20일)")
        bare_month = next((int(m.group(1)) for m in _BARE_MONTH.finditer(title) if 1 <= int(m.group(1)) <= 12), None)
        d = _nearest_date(bare_month, day, ref) if bare_month else _upcoming_date(day, ref)
        if d:
            return d.isoformat()
    return ""


# ── 시간 ────────────────────────────────────────
_AP = r'(?:(오전|오후)\s*)?'  # 오전/오후 접두 (캡처 1개)
_DAY_PART = '(?:' + '|'.join(EVENING_WORDS + MORNING_WORDS) + ')'  # 저녁·밤·새벽 같은 시간대 단어
_EVENING_RE = re.compile('|'.join(EVENING_WORDS))
_MORNING_RE = re.compile('|'.join(MORNING_WORDS))
# 숫자 범위 바로 뒤에 붙으면 시각이 아닌 단위: 12-14일, 20-22명, 10-12세 ...
_NOT_TIME_UNIT = '일월년시분명팀세개회번층부쿼원호'

# 18:00~20:00 / 오전 06:00-10:00 / 19:00:-21:00 (시각 뒤 콜론) / 08 : 00 ~ 11 : 00 (콜론 주변 공백)
_T_COLON_RANGE = re.compile(
    _AP + r'(\d{1,2})\s*:\s*(\d{2})\s*:?\s*[-~]\s*' + _AP + r'(\d{1,2})\s*:\s*(\d{2})'
)
# 13시~16시 / 오후 2시-4시 / 14시16시 / 8시30분~10시
_T_SI_RANGE = re.compile(
    _AP + r'(\d{1,2})시(?!간)\s*(?:(\d{1,2})분)?\s*[-~]?\s*' + _AP + r'(\d{1,2})시(?!간)\s*(?:(\d{1,2})분)?'
)
# 7~10시 / 오전 8-11시 / 20-22시15분
_T_NUM_SI_RANGE = re.compile(
    _AP + r'(\d{1,2})\s*[-~]\s*' + _AP + r'(\d{1,2})\s*시(?!간)(?:\s*(\d{1,2})분)?'
)
# 14-16 (시 없이 숫자만). 날짜(12/13-14)나 다른 숫자 뒤에 붙은 경우는 제외한다.
# 오전/오후나 저녁·밤 같은 시간대 단어가 바로 앞에 붙은 경우("밤9-11")는 시각으로 본다.
_T_NUM_RANGE = re.compile(
    r'(?:(오전|오후)\s*|' + _DAY_PART + r'\s*|(?<![\w/.:]))(\d{1,2})\s*[-~]\s*(\d{1,2})(?![\w/.:])'
)
# 초안산12-14 / 20-22의정부직동구장 처럼 한글에 붙어 있는 두 자리 범위. 범위 뒤에 단위가 붙으면 시각이 아니다.
# 영문·숫자·날짜 기호가 붙은 것(2026-12-14, 010-1234, A12-14)과 '월' 바로 뒤(12월20-22)는 제외한다.
_T_NUM_RANGE_GLUED = re.compile(
    r'(?<![\d/.:\-_A-Za-z월])(\d{2})\s*[-~]\s*(\d{2})(?![\d/.:\-_A-Za-z' + _NOT_TIME_UNIT + r'])'
)
# 19:30 / 19 : 30
_T_COLON = re.compile(r'(?<![\d:])' + _AP + r'(\d{1,2})\s*:\s*(\d{2})(?![\d:])')
# 10시 / 오전 6시 / 8시30분
_T_SI = re.compile(_AP + r'(\d{1,2})시(?!간)(?:\s*(\d{1,2})분)?')


def _int(v):
    return None if v is None else int(v)


def _day_part(title):
    """제목의 시간대 단어로 본 오전/오후 힌트. "pm"(저녁·밤 등) / "am"(새벽·아침) / None(없거나 서로 충돌)."""
    evening, morning = bool(_EVENING_RE.search(title)), bool(_MORNING_RE.search(title))
    if evening and not morning:
        return "pm"
    if morning and not evening:
        return "am"
    return None


def _hour24(hour, marker, guess_pm, day_part=None):
    if marker == "오후":
        return hour + 12 if hour < 12 else hour
    if marker == "오전":
        return 0 if hour == 12 else hour
    if day_part == "pm" and 1 <= hour <= 11:  # 저녁 9시 → 21시
        return hour + 12
    if day_part == "am":  # 새벽 5시는 05시 그대로 (1~5시 오후 추정을 하지 않는다)
        return hour
    if guess_pm and 1 <= hour <= 5:
        return hour + 12
    return hour


def _to_range(sh, sm=None, eh=None, em=None, s_mark=None, e_mark=None, guess_pm=False, day_part=None):
    """원시 시·분을 24시간제 ((시, 분) 시작, (시, 분) 종료 또는 None)로 바꾼다. 시작이 올바르지 않으면 None."""
    sm = sm or 0
    if not (0 <= sh <= 23 and 0 <= sm <= 59):
        return None
    start_h = _hour24(sh, s_mark, guess_pm, day_part)
    if start_h > 23:
        return None
    start = (start_h, sm)

    end = None
    if eh is not None:
        em = em or 0
        if 0 <= eh <= 24 and 0 <= em <= 59:
            marker = e_mark or s_mark
            if marker is None and start_h != sh:  # 시작을 오후로 추정했다면 종료도 오후
                marker = "오후"
            end_h = _hour24(eh, marker, False)
            if (end_h, em) <= start and end_h < 12:  # "11~1시"처럼 오후로 넘어가는 경우
                end_h += 12
            if (end_h, em) > start and end_h * 60 + em <= 24 * 60:
                end = (end_h, em)
    return start, end


def _fmt(hm):
    return f"{hm[0]:02d}:{hm[1]:02d}"


# (패턴, 매치 그룹 → _to_range 인자). 위에서부터 먼저 맞는 것을 쓴다.
_TIME_RULES = [
    (_T_COLON_RANGE, lambda g: dict(sh=int(g[1]), sm=int(g[2]), eh=int(g[4]), em=int(g[5]),
                                    s_mark=g[0], e_mark=g[3])),
    (_T_SI_RANGE, lambda g: dict(sh=int(g[1]), sm=_int(g[2]), eh=int(g[4]), em=_int(g[5]),
                                 s_mark=g[0], e_mark=g[3], guess_pm=True)),
    (_T_NUM_SI_RANGE, lambda g: dict(sh=int(g[1]), eh=int(g[3]), em=_int(g[4]),
                                     s_mark=g[0], e_mark=g[2], guess_pm=True)),
    (_T_NUM_RANGE, lambda g: dict(sh=int(g[1]), eh=int(g[2]), s_mark=g[0], guess_pm=True)),
    (_T_NUM_RANGE_GLUED, lambda g: dict(sh=int(g[0]), eh=int(g[1]), guess_pm=True)),
    (_T_COLON, lambda g: dict(sh=int(g[1]), sm=int(g[2]), s_mark=g[0])),
    (_T_SI, lambda g: dict(sh=int(g[1]), sm=_int(g[2]), s_mark=g[0], guess_pm=True)),
]


def extract_time_range(title: str) -> tuple[str, str]:
    """제목에서 (시작, 종료) 시간을 24시간제 "HH:MM"으로 추출한다.

    시간이 하나만 있으면 (시작, ""), 시간을 모르면 ("", "").
    """
    day_part = _day_part(title)
    for pattern, to_args in _TIME_RULES:
        for m in pattern.finditer(title):
            result = _to_range(**to_args(m.groups()), day_part=day_part)
            if result:
                start, end = result
                return _fmt(start), _fmt(end) if end else ""
    return "", ""


def format_time_range(start: str, end: str) -> str:
    """화면 표시용 문자열. "20:00~23:00", 종료를 모르면 "20:00~", 시간을 모르면 ""."""
    if not start:
        return ""
    return f"{start}~{end}" if end else f"{start}~"


def extract_time(title: str) -> str:
    """제목에서 표시용 시간 문자열을 만든다."""
    return format_time_range(*extract_time_range(title))


def classify_time_band(start_time: str) -> str:
    """시작 시각("HH:MM")이 속한 시간대 이름("오전"/"낮"/"저녁"). 시작 시간을 모르면 "".

    구간은 config.TIME_BANDS 한 곳에서 정의한다. 종료 시각이 아니라 시작 시각만 본다.
    """
    if not start_time:
        return ""
    hour = int(start_time[:2])
    for name, upper in TIME_BANDS:
        if hour < upper:
            return name
    return TIME_BANDS[-1][0]
