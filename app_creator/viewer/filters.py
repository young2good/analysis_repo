"""화면 필터와 KPI 집계. 위젯 값(선택한 지역·시간대·날짜 등)을 받아 DataFrame을 걸러낼 뿐 streamlit을 쓰지 않는다."""
from datetime import date, timedelta

import pandas as pd

from parsing.config import TIME_BANDS
from parsing.venue import GU_REQUIRED_SIDO

VIEW_FILTERED = "필터보기"  # 날짜·시간·장소가 모두 있는 글만 (미완성 포함 선택 가능)
VIEW_ALL = "전체보기"

# ── 지역 (시도 → 시군구 2단) ─────────────────────
# 칩을 하나도 고르지 않으면 전체 지역이다. 시도를 고르면 시군구 칩이 나타나고, 시군구를 고른 시도는
# 그 시군구만, 시군구를 고르지 않은 시도는 시도 전체를 보여 준다.
NO_REGION = "지역 미지정"  # 장소를 못 찾아 시도가 비어 있는 글
SIDO_SHORT = {"서울특별시": "서울", "경기도": "경기", "인천광역시": "인천"}  # 칩에 쓰는 약칭이자 표시 순서

# ── 시간대 ──────────────────────────────────────
# 구간은 파싱의 config.TIME_BANDS 한 곳에서 정한다(오전 ~11:59 / 낮 ~17:59 / 저녁 18시부터).
TIME_BAND_OPTIONS = [name for name, _ in TIME_BANDS]

# ── 요일 ────────────────────────────────────────
# date.weekday() 순서(월=0 … 일=6)와 같다. 카드 날짜 헤더의 요일 표기도 이 목록을 쓴다.
WEEKDAY_OPTIONS = ["월", "화", "수", "목", "금", "토", "일"]


def sido_label(sido: str) -> str:
    """칩에 보일 시도 이름. 약칭이 없으면(그 밖의 시도, NO_REGION) 그대로 쓴다."""
    return SIDO_SHORT.get(sido, sido)


def sub_region(frame: pd.DataFrame) -> pd.Series:
    """시군구 단계의 이름. 서울·인천(구 단위로 보는 시도)은 gu, 그 밖의 시도(경기)는 gu가 있어도 city를 쓰고
    앞에 시도 약칭을 붙인다("서울 중구", "인천 중구", "경기 안양시"). 시도나 이름이 비어 있는 글은 빈 문자열."""
    sido = frame["sido"].fillna("")
    gu = frame["gu"].fillna("")
    use_gu = sido.isin(GU_REQUIRED_SIDO) & (gu != "")
    name = gu.where(use_gu, frame["city"].fillna(""))
    label = sido.map(sido_label) + " " + name
    return label.where((sido != "") & (name != ""), "")


def sido_options(df: pd.DataFrame) -> list:
    """시도 선택지(서울·경기·인천 순, 그 밖은 가나다순). 시도가 비어 있는 글이 있으면 맨 끝에 NO_REGION."""
    present = set(df["sido"].dropna().unique()) - {""}
    options = [s for s in SIDO_SHORT if s in present] + sorted(present - set(SIDO_SHORT))
    if (df["sido"].isna() | (df["sido"] == "")).any():
        options.append(NO_REGION)
    return options


def sub_region_options(df: pd.DataFrame, selected_sidos: list) -> list:
    """고른 시도 안의 시군구 선택지. 시도를 안 골랐거나 NO_REGION만 골랐으면 빈 목록."""
    sidos = [s for s in selected_sidos if s != NO_REGION]
    if not sidos:
        return []
    rows = df[df["sido"].isin(sidos)]
    order = {sido_label(s): i for i, s in enumerate(SIDO_SHORT)}
    labels = {s for s in sub_region(rows) if s}
    return sorted(labels, key=lambda s: (order.get(s.split(" ")[0], len(order)), s))


def region_mask(frame: pd.DataFrame, selected_sidos: list, selected_subs: list) -> pd.Series:
    """고른 지역의 글. 시도를 하나도 안 골랐으면 전부(전체 지역)."""
    if not selected_sidos:
        return pd.Series(True, index=frame.index)
    sub = sub_region(frame)
    mask = pd.Series(False, index=frame.index)
    for sido in selected_sidos:
        if sido == NO_REGION:
            mask |= frame["sido"].isna() | (frame["sido"] == "")
            continue
        in_sido = frame["sido"] == sido
        picked = [s for s in selected_subs if s.startswith(sido_label(sido) + " ")]
        mask |= (in_sido & sub.isin(picked)) if picked else in_sido
    return mask


def region_summary(selected_sidos: list, selected_subs: list) -> str:
    """고른 지역을 칩·캡션에 쓸 짧은 글로. 아무것도 안 골랐으면 빈 문자열(전체 지역).
    시군구를 고른 시도는 그 시군구로, 안 고른 시도는 시도 이름으로 풀어 쓴다("서울·경기 고양시").
    항목이 4개 이상이면 "경기 하남시 외 3"처럼 줄인다."""
    parts = []
    for sido in selected_sidos:
        name = sido_label(sido)
        picked = [s for s in selected_subs if s.startswith(name + " ")]
        parts.extend(picked or [name])
    if len(parts) > 3:
        return f"{parts[0]} 외 {len(parts) - 1}"
    return "·".join(parts)


def folded_mask(df: pd.DataFrame) -> pd.Series:
    """다른 글 밑에 접히는 글: 같은 경기의 재게시이거나 비슷한 경기로 접히는 글."""
    return (df["repost_of"] != "") | (df["similar_of"] != "")


def fold_reposts(df: pd.DataFrame, dedup_on: bool) -> pd.DataFrame:
    """재게시·비슷한 글 접기. 켜면 카드 대표 글만 남기고 접히는 글을 뺀다(이후 필터·KPI는 대표 글 기준,
    단 글 구분 필터는 접힌 글의 구분도 본다). 끄면 모든 글을 개별 카드로 보여 주도록 카드 안의 접기 표시
    (reposts·repost_count·similars·similar_count)를 비운다."""
    if dedup_on:
        return df[~folded_mask(df)].reset_index(drop=True)
    df = df.copy()
    for field in ("reposts", "similars"):
        df[field] = [[] for _ in range(len(df))]
    df["repost_count"] = 0
    df["similar_count"] = 0
    return df


def weekday_names(df: pd.DataFrame) -> pd.Series:
    """각 글의 경기일 요일("월"~"일"). 경기일을 모르는 글은 빈 문자열.
    파싱이 확정한 날짜(match_dt)에서 계산하므로 제목에 적힌 요일 글자가 아니라 실제 날짜의 요일이다."""
    return df["match_dt"].map(lambda d: WEEKDAY_OPTIONS[d.weekday()] if isinstance(d, date) else "").astype(str)


def weekday_mask(df: pd.DataFrame, selected_weekdays: list) -> pd.Series:
    """고른 요일에 경기가 있는 글. 경기일을 모르는 글은 어느 요일도 아니므로 걸리지 않는다."""
    return weekday_names(df).isin(set(selected_weekdays) - {""})


def venue_terms(query: str) -> list:
    """장소 검색어를 [[낱말, ...], ...]로 푼다. 쉼표로 나눈 덩어리는 하나라도 맞으면 되고(여러 곳을 함께 찾기),
    덩어리 안의 낱말은 공백으로 나눠 모두 들어 있어야 한다("하남 주경기장"). 대소문자는 구별하지 않는다.
    비었거나 쉼표·공백뿐이면 빈 목록이고, 빈 목록은 장소를 거르지 않는다는 뜻이다."""
    groups = [[word.casefold() for word in chunk.split()] for chunk in (query or "").split(",")]
    return [g for g in groups if g]


def venue_mask(df: pd.DataFrame, query: str) -> pd.Series:
    """장소 이름(std_name)이 검색어에 맞는 글. 검색어가 비었으면 전부. 장소를 모르는 글은 검색어가 있으면 걸리지 않는다."""
    groups = venue_terms(query)
    if not groups:
        return pd.Series(True, index=df.index)
    names = df["std_name"].fillna("").astype(str).str.casefold()
    mask = pd.Series(False, index=df.index)
    for words in groups:
        hit = pd.Series(True, index=df.index)
        for word in words:
            hit &= names.str.contains(word, regex=False)
        mask |= hit
    return mask


def intent_mask(df: pd.DataFrame, selected_intents: list) -> pd.Series:
    """글 구분 필터에 걸리는 카드. 카드 대표 글의 구분뿐 아니라 그 카드 안에 접힌 글(비슷한 경기)의 구분이
    하나라도 고른 구분이면 남긴다. 같은 경기로 접힌 글은 대표 글과 구분이 같아 따로 볼 필요가 없다."""
    picked = set(selected_intents)
    in_fold = df["similars"].apply(lambda items: any(item.get("intent") in picked for item in items))
    return df["intent"].isin(picked) | in_fold


def rows_in_region(df: pd.DataFrame, selected_sidos: list, selected_subs: list) -> pd.DataFrame:
    """선택한 지역의 글. 지역을 안 골랐으면 전체."""
    return df[region_mask(df, selected_sidos, selected_subs)].copy()


def complete_rows(df_base: pd.DataFrame, include_no_date: bool, include_no_time: bool,
                  include_no_place: bool) -> pd.DataFrame:
    """날짜·시간·장소가 모두 있는 글. include_no_*를 켠 항목은 비어 있어도 남긴다."""
    has_date = df_base["match_date"].astype(str).str.strip() != ""
    has_time = df_base["match_time"].astype(str).str.strip() != ""
    has_place = df_base["std_name"].notna() & (df_base["std_name"].astype(str).str.strip() != "")

    cond = pd.Series(True, index=df_base.index)
    if not include_no_date:
        cond &= has_date
    if not include_no_time:
        cond &= has_time
    if not include_no_place:
        cond &= has_place
    return df_base[cond].copy().reset_index(drop=True)


def valid_match_dates(df: pd.DataFrame) -> list:
    """경기일을 읽은 글의 날짜를 오름차순으로. 날짜 범위 달력의 최소·최대를 정하는 데 쓴다."""
    return sorted(d for d in df["match_dt"].tolist() if d)


def dates_in_range(df: pd.DataFrame, start: date, end: date) -> set:
    """start~end(양끝 포함)에 경기가 있는 글의 match_date 문자열 집합."""
    return {
        md for md, dt in zip(df["match_date"], df["match_dt"].tolist())
        if dt and start <= dt <= end
    }


def apply_filters(df: pd.DataFrame, df_complete: pd.DataFrame | None, *, view_mode: str,
                  selected_sidos: list, selected_subs: list, selected_intents: list, exclude_closed: bool,
                  selected_bands: list, include_no_time: bool,
                  selected_weekdays: list, include_no_date: bool,
                  venue_query: str, include_no_place: bool,
                  selected_dates: set | None) -> pd.DataFrame:
    """지역·글 구분·마감·시간대·요일·장소 검색, (필터보기일 때) 날짜 범위까지 적용한 화면용 표.
    df_complete는 필터보기에서만 쓰는 complete_rows 결과다(지역은 이미 걸러져 있다).
    시간대를 골랐을 때 시간을 모르는 글은 빠지고, 필터보기에서 "시간 미완성 포함"을 켰으면 남는다.
    요일도 같아서, 경기일을 모르는 글은 빠지고 필터보기에서 "날짜 미완성 포함"을 켰으면 남는다.
    장소 검색도 같아서, 검색어가 있으면 장소를 모르는 글은 빠지고 필터보기에서 "장소 미완성 포함"을 켰으면 남는다.
    요일은 카드 대표 글 기준이다: 재게시·비슷한 경기로 접힌 글은 대표 글과 경기일이 같아 요일도 같다."""
    if view_mode == VIEW_ALL:
        view = rows_in_region(df, selected_sidos, selected_subs)
    else:  # 필터보기
        view = df_complete.copy()

    if not view.empty:
        if selected_intents:
            view = view[intent_mask(view, selected_intents)]
        if exclude_closed:
            view = view[~view["is_closed"]]
        if selected_bands:
            in_band = view["time_band"].isin(selected_bands)
            if view_mode == VIEW_FILTERED and include_no_time:
                in_band |= view["time_band"].astype(str).str.strip() == ""
            view = view[in_band]
        if selected_weekdays:
            in_weekday = weekday_mask(view, selected_weekdays)
            if view_mode == VIEW_FILTERED and include_no_date:
                in_weekday |= weekday_names(view) == ""
            view = view[in_weekday]
        if venue_terms(venue_query):
            in_venue = venue_mask(view, venue_query)
            if view_mode == VIEW_FILTERED and include_no_place:
                in_venue |= view["std_name"].isna() | (view["std_name"].astype(str).str.strip() == "")
            view = view[in_venue]

    if view_mode == VIEW_FILTERED and not view.empty:
        if selected_dates is not None:
            # 날짜 미완성 포함 시, 날짜 없는 행은 범위 필터에서 제외하지 않고 유지
            no_date = view["match_date"].astype(str).str.strip() == ""
            view = view[view["match_date"].isin(selected_dates) | no_date]
    return view


def kpi_counts(view: pd.DataFrame, today: date) -> tuple:
    """(모집중 건수, 오늘부터 7일 안에 경기가 있는 건수)."""
    if view.empty:
        return 0, 0
    week_end = today + timedelta(days=7)
    open_count = int((~view["is_closed"]).sum())
    week_count = int(view["match_dt"].apply(lambda d: isinstance(d, date) and today <= d <= week_end).sum())
    return open_count, week_count
