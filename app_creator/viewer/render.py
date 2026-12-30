"""화면에 그릴 HTML 문자열을 만든다 (매치 카드·날짜 헤더·활성 필터 칩·KPI). streamlit을 쓰지 않는다."""
from datetime import date, timedelta
from html import escape

import pandas as pd

# 카테고리(글 구분) 태그에 순서대로 배정하는 고정 색상 슬롯 (최대 8개, 이후는 마지막 슬롯 재사용)
CATEGORICAL_SLOTS = 8

WEEKDAY_KO = ["월", "화", "수", "목", "금", "토", "일"]


def intent_badge_class(intent: str, ordered_intents: list) -> str:
    idx = ordered_intents.index(intent) if intent in ordered_intents else CATEGORICAL_SLOTS - 1
    return f"badge-cat-{idx % CATEGORICAL_SLOTS + 1}"


# ── 매치 카드 리스트 (경기 날짜별 그룹핑) ────────
def day_header_label(dt: date | None, today: date) -> str:
    if dt is None:
        return "📌 날짜 미정"
    label = f"{dt.month}월 {dt.day}일 {WEEKDAY_KO[dt.weekday()]}요일"
    if dt == today:
        label += ' <span class="day-chip">오늘</span>'
    elif dt == today + timedelta(days=1):
        label += ' <span class="day-chip">내일</span>'
    return label


def _text(value) -> str:
    """화면에 쓸 글자. 값이 없으면(None·NaN) 빈 문자열이다.
    pandas는 글 열의 None을 NaN으로 바꾸고(pandas 3 이상), NaN은 `or ""`로 걸러지지 않아 "nan"이 찍힌다."""
    return "" if pd.isna(value) else str(value).strip()


def _short_date(iso: str) -> str:
    """'2026-08-27' → '8/27'. 실패 시 원문."""
    try:
        _, m, d = str(iso).split("-")
        return f"{int(m)}/{int(d)}"
    except (ValueError, AttributeError):
        return str(iso)


def _fold_rows(items: list, ordered_intents: list) -> str:
    """접힌 글 한 줄씩: 작성일·출처, 글 구분 배지, 제목(글 링크). 제목은 HTML로 읽히지 않게 이스케이프한다."""
    rows = ""
    for d in items:
        intent = d.get("intent") or ""
        badge = (
            f'<span class="badge {intent_badge_class(intent, ordered_intents)}">{escape(intent)}</span>'
            if intent else ""
        )
        rows += (
            f'<a class="dup-row" href="{escape(str(d["url"]))}" target="_blank">'
            f'<span class="dup-meta">{_short_date(d["created"])} · {escape(str(d["source"]))}</span>'
            f'{badge}<span class="dup-title">{escape(str(d.get("title") or ""))}</span></a>'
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
    url    = r["url"]
    title  = r["title"].replace("<", "&lt;").replace(">", "&gt;")
    closed = bool(r.get("is_closed"))

    time_txt  = _text(r["match_time"])
    place_txt = _text(r["std_name"])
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
        f'<span class="badge {intent_badge_class(intent, ordered_intents)}">{intent}</span>'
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

    return f"""
    <div class="match-card{' closed' if closed else ''}">
      <a class="mc-main" href="{url}" target="_blank">
        <div class="mc-time">{time_html}</div>
        <div class="mc-body">
          {venue_html}
          <div class="mc-title">{title}</div>
        </div>
        <div class="mc-side">
          <div>{badges}</div>
          <div class="mc-src">{r["source"]}</div>
        </div>
      </a>
      {dups_html}
    </div>"""


def build_match_list(df: pd.DataFrame, ordered_intents: list, today: date) -> str:
    if df.empty:
        return '<div class="empty-note">🔍 조건에 맞는 경기가 없어요. 필터를 넓혀보세요!</div>'

    # 경기 날짜 오름차순, 날짜 미정은 마지막 그룹으로
    df = df.copy()
    df["_grp"] = df["match_dt"].apply(lambda d: d if isinstance(d, date) else None)
    df["_ord"] = df["_grp"].apply(lambda d: d if d else date.max)
    df["_tord"] = df["start_time"].replace("", "99:99")  # 시간 미정은 같은 날짜 안에서 마지막
    df = df.sort_values(["_ord", "_tord"])

    html = ""
    for grp_dt, grp in df.groupby("_grp", dropna=False, sort=False):
        grp_dt = grp_dt if isinstance(grp_dt, date) else None
        cards = "".join(build_match_card(r, ordered_intents) for _, r in grp.iterrows())
        html += f"""
        <div class="day-header">{day_header_label(grp_dt, today)}
          <span class="day-count">{len(grp)}건</span>
        </div>
        <div class="match-list">{cards}</div>"""
    return html


# ── 활성 필터 칩 · KPI ──────────────────────────
def build_filter_chips(chips: list) -> str:
    """chips는 (아이콘, 글자, 강조 여부) 목록. 비어 있으면 빈 문자열."""
    if not chips:
        return ""
    chip_html = "".join(
        f'<span class="filter-chip{" accent" if acc else ""}">'
        f'<span class="fc-ic">{ic}</span>{txt}</span>'
        for ic, txt, acc in chips
    )
    return f'<div class="filter-chips">{chip_html}</div>'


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
