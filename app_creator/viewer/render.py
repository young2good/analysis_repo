"""화면에 그릴 HTML 문자열과 안내 문구를 만든다 (매치 카드·날짜 헤더·활성 필터 칩·KPI·상단 안내). streamlit을 쓰지 않는다."""
from datetime import date, timedelta
from html import escape

import pandas as pd

from .filters import WEEKDAY_OPTIONS

# 카테고리(글 구분) 태그에 순서대로 배정하는 고정 색상 슬롯 (최대 8개, 이후는 마지막 슬롯 재사용)
CATEGORICAL_SLOTS = 8


def intent_badge_class(intent: str, ordered_intents: list) -> str:
    idx = ordered_intents.index(intent) if intent in ordered_intents else CATEGORICAL_SLOTS - 1
    return f"badge-cat-{idx % CATEGORICAL_SLOTS + 1}"


# ── 매치 카드 리스트 (경기 날짜별 그룹핑) ────────
def day_header_label(dt: date | None, today: date) -> str:
    if dt is None:
        return "📌 날짜 미정"
    label = f"{dt.month}월 {dt.day}일 {WEEKDAY_OPTIONS[dt.weekday()]}요일"
    if dt == today:
        label += ' <span class="day-chip">오늘</span>'
    elif dt == today + timedelta(days=1):
        label += ' <span class="day-chip">내일</span>'
    return label


def _text(value) -> str:
    """화면에 쓸 글자. 값이 없으면(None·NaN) 빈 문자열이고, 줄바꿈·연속 공백은 공백 하나로 줄인다.
    pandas는 글 열의 None을 NaN으로 바꾸고(pandas 3 이상), NaN은 `or ""`로 걸러지지 않아 "nan"이 찍힌다.

    줄바꿈을 없애는 것도 필수다. 이 글자는 st.markdown에 HTML로 들어가는데, 마크다운은 HTML 블록 안의 빈 줄에서
    블록을 끝내고, Streamlit은 본문 전체의 공통 들여쓰기를 지운 뒤 넘기므로 제목에 줄바꿈이 있으면 그 줄이 맨 앞 칸에서
    시작해 공통 들여쓰기가 사라지고, 그 뒤의 들여쓴 줄이 코드 블록이 되어 HTML 소스가 화면에 그대로 나온다."""
    return "" if pd.isna(value) else " ".join(str(value).split())


def _html(value) -> str:
    """HTML 본문이나 속성에 넣을 글자: _text로 정리하고 <, >, &, 따옴표를 이스케이프한다."""
    return escape(_text(value))


# ── 출처 표시: 사이트 로고 + 그 사이트에서 모으는 카페 이름 ──
# 사이트마다 카페가 하나뿐이라(네이버 haha999, 다음 skfootball) source만으로 정해진다. 로고 그림은 viewer/assets/<로고>.png이고
# styles.py가 `.src-<로고>` CSS로 만든다. 모르는 source는 값을 그대로 보여 준다.
SOURCE_LABELS = {
    "naver_cafe": ("naver", "모두의풋살"),
    "daum_cafe": ("daum", "서경축구클럽"),
}


def source_label(source) -> str:
    """출처 한 칸의 HTML: 알려진 사이트면 로고 + 카페 이름, 아니면 source 글자 그대로, 값이 없으면 빈 문자열.
    로고는 꾸밈이라 보조 기술에는 숨기고(aria-hidden), 뜻은 옆의 카페 이름이 전한다."""
    logo, name = SOURCE_LABELS.get(source if isinstance(source, str) else "", (None, None))
    if logo is None:
        return _html(source)
    return f'<span class="src-logo src-{logo}" aria-hidden="true"></span>{name}'


def _short_date(iso: str) -> str:
    """'2026-08-27' → '8/27'. 실패 시 원문."""
    try:
        _, m, d = str(iso).split("-")
        return f"{int(m)}/{int(d)}"
    except (ValueError, AttributeError):
        return str(iso)


def _fold_rows(items: list, ordered_intents: list) -> str:
    """접힌 글 한 줄씩: 작성일·출처, 글 구분 배지, 제목(글 링크). 제목은 HTML로 읽히지 않게 이스케이프하고 줄바꿈을 없앤다."""
    rows = ""
    for d in items:
        intent = d.get("intent") or ""
        badge = (
            f'<span class="badge {intent_badge_class(intent, ordered_intents)}">{_html(intent)}</span>'
            if intent else ""
        )
        rows += (
            f'<a class="dup-row" href="{_html(d["url"])}" target="_blank">'
            f'<span class="dup-meta">{_short_date(d["created"])} · {source_label(d["source"])}</span>'
            f'{badge}<span class="dup-title">{_html(d.get("title"))}</span></a>'
        )
    return rows


def _fold_details(items: list, ordered_intents: list, summary: str, extra_class: str = "") -> str:
    if not items:
        return ""
    return (
        f'<details class="mc-dups{extra_class}"><summary>{summary}</summary>'
        f'{_fold_rows(items, ordered_intents)}</details>'
    )


def build_dups_details(reposts: list, ordered_intents: list = ()) -> str:
    """같은 경기로 접힌 글(재게시) 목록을 <details>로 접어 반환. 없으면 빈 문자열."""
    return _fold_details(reposts, ordered_intents, f"같은 경기로 이전에 {len(reposts)}번 더 올라왔어요")


def build_similar_details(similars: list, ordered_intents: list = ()) -> str:
    """비슷한 경기(장소·경기일·시간은 같고 글 구분만 다른 글) 목록을 <details>로 접어 반환. 없으면 빈 문자열."""
    return _fold_details(similars, ordered_intents, f"비슷한 경기 {len(similars)}건", " mc-similar")


def build_match_card(r: pd.Series, ordered_intents: list) -> str:
    """카드 한 장의 HTML. 줄바꿈이 하나도 없는 한 줄이다: 마크다운은 HTML 안의 빈 줄과 들여쓴 줄을 HTML로 읽지 않아서
    줄을 나누면 글 제목에 따라 소스가 화면에 그대로 나온다(_text 참고)."""
    url    = _html(r["url"])
    title  = _html(r["title"])
    source = source_label(r["source"])
    closed = bool(r.get("is_closed"))

    time_txt  = _html(r["match_time"])
    place_txt = _html(r["std_name"])
    time_html  = (
        f'<span class="t">{time_txt}</span>' if time_txt
        else '<span class="t tbd">시간 미정</span>'
    )
    venue_html = (
        f'<div class="mc-venue">{place_txt}</div>' if place_txt
        else '<div class="mc-venue tbd">장소 미정</div>'
    )

    intent = r.get("intent") or ""
    badges = (
        f'<span class="badge {intent_badge_class(intent, ordered_intents)}">{_html(intent)}</span>'
        if intent else ""
    )
    # 한 글에 날짜가 여러 개 적혀 있으면 날짜마다 카드가 나온다. 같은 글의 몇 번째 날짜인지 알려 준다.
    date_count = int(r.get("date_count") or 1)
    if date_count > 1:
        nth = int(r.get("date_index") or 0) + 1
        badges += (
            f' <span class="badge badge-multi" title="이 글에 적힌 경기 날짜 {date_count}개 중 {nth}번째">'
            f'📅 {nth}/{date_count}</span>'
        )
    badges += (
        ' <span class="badge badge-closed">마감</span>' if closed
        else ' <span class="badge badge-open">모집중</span>'
    )

    # 같은 경기로 접힌 글 아래에 비슷한 경기 블록이 온다
    dups_html = (
        build_dups_details(r.get("reposts") or [], ordered_intents)
        + build_similar_details(r.get("similars") or [], ordered_intents)
    )

    return (
        f'<div class="match-card{" closed" if closed else ""}">'
        f'<a class="mc-main" href="{url}" target="_blank">'
        f'<div class="mc-time">{time_html}</div>'
        f'<div class="mc-body">{venue_html}<div class="mc-title">{title}</div></div>'
        f'<div class="mc-side"><div>{badges}</div><div class="mc-src">{source}</div></div>'
        f'</a>{dups_html}</div>'
    )


def build_match_list(df: pd.DataFrame, ordered_intents: list, today: date) -> str:
    if df.empty:
        return '<div class="empty-note">🔍 조건에 맞는 경기가 없어요. 필터를 넓혀보세요!</div>'

    # 경기 날짜 오름차순, 날짜 미정은 마지막 그룹으로
    df = df.copy()
    df["_grp"] = df["match_dt"].apply(lambda d: d if isinstance(d, date) else None)
    df["_ord"] = df["_grp"].apply(lambda d: d if d else date.max)
    df["_tord"] = df["start_time"].replace("", "99:99")  # 시간 미정은 같은 날짜 안에서 마지막
    df = df.sort_values(["_ord", "_tord"])

    # 줄은 모두 "<"로 시작하고(들여쓰기 없음) 빈 줄이 없다. 마크다운은 HTML 안의 빈 줄에서 HTML을 끝내고 들여쓴 줄을
    # 코드로 읽기 때문에, 이 모양이면 글 제목이 무엇이든 소스가 화면에 나오지 않는다(_text 참고).
    lines = []
    for grp_dt, grp in df.groupby("_grp", dropna=False, sort=False):
        grp_dt = grp_dt if isinstance(grp_dt, date) else None
        lines.append(f'<div class="day-header">{day_header_label(grp_dt, today)} <span class="day-count">{len(grp)}건</span></div>')
        lines.append('<div class="match-list">')
        lines.extend(build_match_card(r, ordered_intents) for _, r in grp.iterrows())
        lines.append('</div>')
    return "\n".join(lines)


# ── 활성 필터 칩 · KPI ──────────────────────────
def build_filter_chips(chips: list) -> str:
    """chips는 (아이콘, 글자, 강조 여부) 목록. 비어 있으면 빈 문자열.
    글자는 HTML로 이스케이프한다: 장소 검색어처럼 사용자가 친 글이 들어오기 때문이다."""
    if not chips:
        return ""
    chip_html = "".join(
        f'<span class="filter-chip{" accent" if acc else ""}">'
        f'<span class="fc-ic">{ic}</span>{_html(txt)}</span>'
        for ic, txt, acc in chips
    )
    return f'<div class="filter-chips">{chip_html}</div>'


# ── 상단 안내 문구 (수집 시작일 설명 · 지금 보는 글의 기간) ──
# 이 문구들은 화면에 늘 보이는 글자로 둔다. 마우스를 올려야 뜨는 도움말(help=)은 모바일에서 쓸 수 없다.
# "~"는 마크다운에서 취소선으로 읽힐 수 있어 "부터 … 까지"로 쓴다.
def _day_text(d: date, with_year: bool) -> str:
    return f"{d.year}년 {d.month}월 {d.day}일" if with_year else f"{d.month}월 {d.day}일"


def crawl_range_note(crawl_from: date, today: date) -> str:
    """수집 시작일 칸 밑 설명. 어느 날짜의 글부터 모으는지, 그 날짜가 무엇의 날짜인지를 밝힌다."""
    return (
        f"{_day_text(crawl_from, crawl_from.year != today.year)} 이후부터 오늘까지 작성된 글을 수집합니다. "
        "글을 올린 날짜 기준이며 경기 날짜와는 무관합니다."
    )


def data_range_note(created_range: tuple | None, total_posts: int, today: date) -> str:
    """지금 화면이 어느 기간에 작성된 글 몇 건을 바탕으로 하는지(이 위에 지역·요일 같은 필터가 걸린다).
    올해가 아닌 날짜가 끼면 연도도 적는다(같은 해면 앞쪽에만)."""
    if created_range is None:
        return f"전체 글 {total_posts:,}건 중에서 보여 줍니다."
    start, end = created_range
    with_year = start.year != today.year or end.year != today.year
    if start == end:
        span = f"{_day_text(start, with_year)}에 작성된"
    else:
        end_text = _day_text(end, with_year and end.year != start.year)
        span = f"{_day_text(start, with_year)}부터 {end_text}까지 작성된"
    return f"{span} 글 {total_posts:,}건 중에서 보여 줍니다."


def build_kpi_row(total: int, open_count: int, week_count: int) -> str:
    return f"""
    <div class="kpi-row">
      <div class="kpi-card">
        <span class="kpi-value">{total}</span>
        <span class="kpi-label">전체 경기</span>
      </div>
      <div class="kpi-card">
        <span class="kpi-value">{open_count}</span>
        <span class="kpi-label">모집중</span>
      </div>
      <div class="kpi-card">
        <span class="kpi-value">{week_count}</span>
        <span class="kpi-label">이번 주</span>
      </div>
    </div>
    """
