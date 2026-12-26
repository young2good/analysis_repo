"""화면 필터와 KPI 집계. 위젯 값(선택한 도시·날짜 등)을 받아 DataFrame을 걸러낼 뿐 streamlit을 쓰지 않는다."""
from datetime import date, timedelta

import pandas as pd

VIEW_FILTERED = "필터보기"  # 날짜·시간·장소가 모두 있는 글만 (미완성 포함 선택 가능)
VIEW_ALL = "전체보기"

NO_CITY = "(도시 미지정)"


def city_mask(frame: pd.DataFrame, selected: list) -> pd.Series:
    mask = frame["city"].isin(selected)
    if NO_CITY in selected:
        mask |= frame["city"].isna() | (frame["city"] == "")
    return mask


def city_options(df: pd.DataFrame) -> list:
    """도시 선택지. 도시가 비어 있는 글이 있으면 맨 끝에 NO_CITY를 붙인다."""
    cities = sorted(df["city"].dropna().unique().tolist())
    if (df["city"].isna() | (df["city"] == "")).any():
        cities.append(NO_CITY)
    return cities


def fold_reposts(df: pd.DataFrame, dedup_on: bool) -> pd.DataFrame:
    """재게시 글 접기. 켜면 대표 글만 남기고 접히는 글을 뺀다(이후 필터·KPI는 대표 글 기준).
    끄면 모든 글을 개별 카드로 보여 주도록 카드 안의 접기 표시(reposts·repost_count)를 비운다."""
    if dedup_on:
        return df[df["repost_of"] == ""].reset_index(drop=True)
    df = df.copy()
    df["reposts"] = [[] for _ in range(len(df))]
    df["repost_count"] = 0
    return df


def rows_in_cities(df: pd.DataFrame, selected_cities: list) -> pd.DataFrame:
    """선택한 도시의 글. 도시를 하나도 고르지 않았으면 빈 표."""
    if not selected_cities:
        return pd.DataFrame(columns=df.columns)
    return df[city_mask(df, selected_cities)].copy()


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
                  selected_cities: list, selected_intents: list, exclude_closed: bool,
                  only_evening: bool, selected_dates: set | None, selected_venues: list | None) -> pd.DataFrame:
    """도시·글 구분·마감·시간대, (필터보기일 때) 날짜·장소까지 적용한 화면용 표.
    df_complete는 필터보기에서만 쓰는 complete_rows 결과다."""
    if not selected_cities:
        view = pd.DataFrame(columns=df.columns)
    elif view_mode == VIEW_ALL:
        view = df[city_mask(df, selected_cities)].copy()
    else:  # 필터보기
        view = df_complete.copy()

    if not view.empty:
        if selected_intents:
            view = view[view["intent"].isin(selected_intents)]
        if exclude_closed:
            view = view[~view["is_closed"]]
        if only_evening:
            view = view[view["start_time"] >= "19:00"]  # 시작 시간이 없으면 "" 이라 제외된다

    if view_mode == VIEW_FILTERED and not view.empty:
        if selected_dates is not None:
            # 날짜 미완성 포함 시, 날짜 없는 행은 범위 필터에서 제외하지 않고 유지
            no_date = view["match_date"].astype(str).str.strip() == ""
            view = view[view["match_date"].isin(selected_dates) | no_date]
        if selected_venues:
            # 장소 미완성 포함 시, 장소 없는 행은 장소 필터에서 제외하지 않고 유지
            no_place = view["std_name"].isna() | (view["std_name"].astype(str).str.strip() == "")
            view = view[view["std_name"].isin(selected_venues) | no_place]
    return view


def kpi_counts(view: pd.DataFrame, today: date) -> tuple:
    """(모집중 건수, 오늘부터 7일 안에 경기가 있는 건수)."""
    if view.empty:
        return 0, 0
    week_end = today + timedelta(days=7)
    open_count = int((~view["is_closed"]).sum())
    week_count = int(view["match_dt"].apply(lambda d: isinstance(d, date) and today <= d <= week_end).sum())
    return open_count, week_count
