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
from .intent import detect_closed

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
    """월 없이 적은 경기일과 그 표기가 끝나는 위치 (20, end). 없으면 None.
    날짜 나열의 끝 숫자("13.20.27일"의 27일, "13~15일")는 첫 날짜가 아니므로 읽지 않는다."""
    for m in _MONTHLESS_DAY.finditer(title):
        before = title[:m.start()].rstrip()
        if before and (before[-1] in ",.·/~-" or before[-1].isdigit() or before[-1] == "월"):
            continue
        return int(m.group(1)), m.end()
    return None


def _bare_month(title):
    """일 없이 적은 월("1월", "12월매치") 중 처음 것. 없으면 None."""
    return next((int(m.group(1)) for m in _BARE_MONTH.finditer(title) if 1 <= int(m.group(1)) <= 12), None)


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


def _first_date(title, ref):
    """제목에서 처음 읽히는 경기일과 그 표기가 끝나는 위치 (date, end). 없으면 None."""
    for pattern in (_FULL_DATE, _ISO_DATE):
        for m in pattern.finditer(title):
            y, mo, d = m.groups()
            year = int(y) + 2000 if len(y) == 2 else int(y)
            try:
                return date(year, int(mo), int(d)), m.end()
            except ValueError:
                continue

    if ref is None:
        return None
    # "12월 6일"과 "12/6" 표기 중 제목에서 먼저 적힌 것이 경기일이다("12. 13.(일) … (12월 20일, 27일)"의 12/13)
    earliest = None
    for pattern in (_KOR_DATE, _MD_DATE):
        for m in pattern.finditer(title):
            d = _nearest_date(int(m.group(1)), int(m.group(2)), ref)
            if d:
                if earliest is None or m.start() < earliest[2]:
                    earliest = (d, m.end(), m.start())
                break
    if earliest:
        return earliest[0], earliest[1]
    found = _monthless_day(title)
    if found:
        # 일은 따로 적고 월은 앞에 한 번만 적은 글("27년 1월 경기 초청합니다 (23일 삼산)", "12월 일요일 (13일, 20일)")
        day, end = found
        bare_month = _bare_month(title)
        d = _nearest_date(bare_month, day, ref) if bare_month else _upcoming_date(day, ref)
        if d:
            return d, end
    return None


# ── 한 글에 날짜가 여러 개 ─────────────────────────
# 첫 날짜 바로 뒤에 ","·"/"·"및"으로 이어지는 날짜("12월 13일, 20일, 27일", "12월18일(금) / 24일(목)",
# "12/21, 12/28 월요일", "12월30일/1월6일/1월20일")와, 괄호 안에 날짜만 적은 목록("(13.20.27일)",
# "(12월 20일, 27일)")을 모두 읽는다. 괄호에 다른 말이 섞이면 읽지 않는다: "(27일 교환 가능)",
# "(12월20일 구장보유중)"은 경기 날짜가 아니라 교환 제안이다. 날짜는 많아야 _MAX_DATES개다.
# 제목에 요일이 적혀 있으면 첫 날짜 외의 날짜가 그 요일인지 확인하고, 아니면 버린다("29,30일 수요일"의 29일은 화요일).
_MAX_DATES = 8
_WD = '[월화수목금토일]'
_WEEKDAYS = '월화수목금토일'
# 날짜 바로 뒤의 요일: "(일)", "(토요일)", "일요일", " 월 "(앞뒤 공백)
_WEEKDAY_AFTER = re.compile(
    r'\s*\(\s*(' + _WD + r')\s*(?:요일)?\s*\)|\s*(' + _WD + r')요일|\s+(' + _WD + r')(?=[\s,/)\d]|$)'
)
# 날짜 뒤에 붙은 일 단위("12/16일", "26.12.19일"). 요일("일요일")·기간("3일간")은 단위가 아니고, 바로 뒤에 숫자가
# 오면 횟수("1일2회")라서 단위가 아니다. 다만 그 숫자가 다음 날짜("8일15일22일")면 단위다.
_UNIT_AFTER = re.compile(r'\s*일(?!요일|[간차째전후뒤]|\d(?!\d?일))(?!\s*(?:연속|이내|마다|동안))')
_SEP_PUNCT = re.compile(r'\s*(?:[,/·]|및|와|과)\s*')
# "12월 28일 월 20-22시 및 1월 11,25일(월)"처럼 시간 범위를 사이에 두고 "및"으로 이어진 경우
_SEP_AND = re.compile(r'\s*(?:\d{1,2}(?::\d{2})?\s*[-~]\s*\d{1,2}(?::\d{2})?\s*시?\s*)?및\s*')
_TOK_KOR = re.compile(r'(\d{1,2})월\s*(\d{1,2})(일)?')
_TOK_MD = re.compile(r'(?<!\d)(\d{1,2})\s*/\s*(\d{1,2})(?![\d:])(?!\s*-\s*\d)')
_TOK_DAY = re.compile(r'(?<!\d)(\d{1,2})(?:(일)|(?![\d:]))')
# 날짜 뒤에 붙으면 날짜가 아닌 일 없는 숫자: 20시, 20~22, 20-22, 20명 ...
_NOT_A_DAY = re.compile(r'\s*(?:[시분~월명팀세개회번층부쿼원호대]|-\s*\d)')
# 괄호(또는 끝나지 않은 괄호) 안의 내용. 날짜만 적은 목록인지 본다: "13.20.27일", "12월 20일, 27일", "13일, 20일(일)"
_PAREN = re.compile(r'[(\[]([^()\[\]]*)(?:[)\]]|$)')
_PURE_DATE_LIST = re.compile(
    r'\s*(?:(\d{1,2})월\s*)?(\d{1,2}\s*일?(?:\s*[.,·/]\s*\d{1,2}\s*일?)+)\s*(?:' + _WD + r'요일|\(' + _WD + r'\))?\s*'
)


def _guarded_unit(title, pos):
    """pos 바로 앞이 "일" 단위로 끝나면 True. 일 뒤에 요일·기간 표기가 이어지면 단위가 아니다."""
    return _UNIT_AFTER.match(title, pos - 1) is not None if pos > 0 and title[pos - 1] == "일" else False


def _read_token(title, pos, punct, prev):
    """pos에서 시작하는 날짜 표기 하나를 (date, end)로 읽는다. 날짜가 아니거나 앞 날짜(prev)보다 늦지 않으면 None.
    punct는 앞 구분자가 ","·"/"·"및"이었는지다. 공백만으로 이어질 때는 일 단위가 붙은 월일·일만 읽는다."""
    year, month = prev.year, prev.month

    m = _TOK_KOR.match(title, pos)
    if m:
        mo, d, unit = int(m.group(1)), int(m.group(2)), m.group(3)
        if not (punct or unit):
            return None
        for y in (year, year + 1):
            try:
                found = date(y, mo, d)
            except ValueError:
                return None
            if found > prev:
                return found, m.end()
        return None

    if punct:
        for pattern in (_FULL_DATE, _ISO_DATE):
            m = pattern.match(title, pos)
            if m:
                y, mo, d = m.groups()
                try:
                    found = date(int(y) + 2000 if len(y) == 2 else int(y), int(mo), int(d))
                except ValueError:
                    return None
                return (found, m.end()) if found > prev else None
        m = _TOK_MD.match(title, pos)
        if m:
            mo, d = int(m.group(1)), int(m.group(2))
            for y in (year, year + 1):
                try:
                    found = date(y, mo, d)
                except ValueError:
                    return None
                if found > prev:
                    return found, m.end()
            return None

    m = _TOK_DAY.match(title, pos)
    if m:
        d, unit = int(m.group(1)), m.group(2)
        end = m.end()
        if unit:
            if not _guarded_unit(title, end):
                return None
        elif not punct or _NOT_A_DAY.match(title, end):
            return None
        try:
            found = date(year, month, d)
        except ValueError:
            return None
        return (found, end) if found > prev else None
    return None


def _read_list(title, pos, first):
    """첫 날짜(first, 위치 pos까지) 뒤에 이어지는 날짜를 읽어 [[date, 그 날짜에 붙은 요일 또는 None], ...]로 돌려준다."""
    entries = [[first, None]]
    prev = first
    while True:
        unit = _UNIT_AFTER.match(title, pos)
        if unit:
            pos = unit.end()
        weekday = _WEEKDAY_AFTER.match(title, pos)
        if weekday:
            entries[-1][1] = next(g for g in weekday.groups() if g)
            pos = weekday.end()
        sep = _SEP_PUNCT.match(title, pos) or _SEP_AND.match(title, pos)
        if sep:
            start, punct = sep.end(), True
        elif pos > 0 and title[pos - 1] in "일)":  # 공백만으로 이어지는 "17일 24일 28일", "1월5일 1월12일"
            start, punct = pos + (len(title[pos:]) - len(title[pos:].lstrip())), False
        else:
            break
        token = _read_token(title, start, punct, prev)
        if token is None:
            break
        prev, pos = token
        entries.append([prev, None])
    return entries


def _title_weekday(title):
    """제목에 "일요일"·"(토)" 꼴로 적힌 요일이 한 가지뿐이면 그 요일, 아니면 None."""
    found = set(re.findall(r'(' + _WD + r')요일|\((' + _WD + r')\)', title))
    letters = {a or b for a, b in found}
    return letters.pop() if len(letters) == 1 else None


def _weekday_ok(d, weekday):
    return weekday is None or d.weekday() == _WEEKDAYS.index(weekday)


def _listed_dates(title, ref, first):
    """괄호 안에 날짜만 적은 목록의 날짜들. 월은 목록 안의 월, 제목의 일 없는 월, 첫 날짜의 월 순서로 쓴다."""
    out = []
    for paren in _PAREN.finditer(title):
        content = paren.group(1)
        m = _PURE_DATE_LIST.fullmatch(content)
        if not m or "일" not in content:
            continue
        days = [int(n) for n in re.findall(r'\d{1,2}', m.group(2))]
        month = int(m.group(1)) if m.group(1) else _bare_month(title)
        weekday = None
        wm = re.search(r'(' + _WD + r')요일|\((' + _WD + r')\)\s*$', content)
        if wm:
            weekday = wm.group(1) or wm.group(2)
        for day in days:
            if month and ref:
                d = _nearest_date(month, day, ref)
            elif first:
                try:
                    d = date(first.year, first.month, day)
                except ValueError:
                    d = None
            else:
                d = None
            if d:
                out.append((d, weekday))
    return out


def _weekday_after(title, end):
    """위치 end에서 끝나는 날짜 바로 뒤에 적힌 요일 글자("일"). 없으면 None."""
    unit = _UNIT_AFTER.match(title, end)
    weekday = _WEEKDAY_AFTER.match(title, unit.end() if unit else end)
    return next(g for g in weekday.groups() if g) if weekday else None


def _past_date_by_weekday(title, d, end, ref):
    """이미 지난 날짜인데 바로 뒤에 적힌 요일과도 맞지 않으면, 요일을 믿고 게시일 이후 처음 오는 그 요일로 옮긴다.

    "11월 20일 일요일"을 12/15에 올린 글은 11/20(금요일)이 아니라 작성자가 월을 잘못 쓴 것이고, 일요일은 12/20이다.
    새 경기를 구하는 글이 지난 날짜를 가리킬 수는 없는데 요일까지 어긋나니 날짜 쪽이 틀린 것이다. 앞으로의 날짜가 요일과
    어긋난 글은 어느 쪽이 틀렸는지 알 수 없어 그대로 둔다. 마감 글은 지난 경기를 가리킬 수 있어 건드리지 않는다."""
    weekday = _weekday_after(title, end)
    if weekday is None or _weekday_ok(d, weekday) or d >= ref - timedelta(days=_PAST_GRACE_DAYS) or detect_closed(title):
        return d
    return ref + timedelta(days=(_WEEKDAYS.index(weekday) - ref.weekday()) % 7)


def extract_dates(title: str, created="") -> list:
    """제목에 적힌 경기 날짜를 적힌 순서대로 "YYYY-MM-DD" 목록으로 돌려준다. 하나도 모르면 [].

    날짜가 하나면 길이 1이다. 한 글에 여러 날짜가 적혀 있으면("12월 13일, 20일, 27일 일요일") 날짜마다 한 건이고,
    첫 날짜가 extract_date의 값이다.
    """
    ref = _parse_created(created)
    first = _first_date(title, ref)
    if first and ref:
        first = (_past_date_by_weekday(title, first[0], first[1], ref), first[1])
    global_weekday = _title_weekday(title)

    dates = []  # (날짜, 기대하는 요일)
    if first:
        entries = _read_list(title, first[1], first[0])
        chain_weekday = entries[-1][1]  # "13,20,27일(일)"처럼 끝에 한 번 적은 요일은 목록 전체에 해당한다
        for i, (d, weekday) in enumerate(entries):
            expected = weekday or chain_weekday or global_weekday
            if i == 0 or _weekday_ok(d, expected):
                dates.append(d)
    for d, weekday in _listed_dates(title, ref, first[0] if first else None):
        if d not in dates and _weekday_ok(d, weekday or global_weekday):
            dates.append(d)
    return [d.isoformat() for d in dates[:_MAX_DATES]]


def extract_date(title: str, created="") -> str:
    """제목에서 경기 날짜를 "YYYY-MM-DD"로 추출한다. 모르면 "". 여러 개면 가장 앞에 적힌 날짜다.

    created는 게시일("YYYY-MM-DD ..."). 연도가 없는 표기의 연도를 정하는 기준이다.
    """
    dates = extract_dates(title, created)
    return dates[0] if dates else ""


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
