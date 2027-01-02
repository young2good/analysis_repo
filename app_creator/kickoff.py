"""KICKOFF — 파싱이 끝난 posts_temp.json을 읽어 화면에 보여주는 순수 뷰어.

데이터 생성 파이프라인: crawl_posts.py(크롤링) → parse_posts.py(파싱) → posts_temp.json
상단 "게시글 새로고침" 버튼으로 위 파이프라인을 화면에서 직접 실행할 수 있다(로컬 실행일 때만).
배포(Streamlit Community Cloud)에서는 버튼이 서버 파일을 방문자 모두에게 덮어쓰게 되므로 숨긴다. 보일지는
viewer/updater.py의 refresh_enabled가 정한다. 배포에는 로컬 posts_temp.json이 없어서, GitHub Actions 워크플로가
`data` 브랜치에 올린 최신 결과를 받아 보여 준다(읽는 순서는 viewer/data.py: 로컬 파일 → data 브랜치 → 샘플).
보이는 곳에서도 새로고침은 서버 전체에서 한 번에 한 명, 끝난 뒤 10분은 비활성(카운트다운)이다.

이 파일은 위젯을 그리고 흐름을 잇는다. 데이터 읽기·필터·HTML 생성은 viewer/ 패키지에 있다.
"""
from datetime import date

import pandas as pd
import streamlit as st

from parsing.schema import missing_fields
from viewer import data, filters, render, updater
from viewer.filters import VIEW_ALL, VIEW_FILTERED
from viewer.styles import APP_CSS

# ── UI ─────────────────────────────────────────
st.set_page_config(page_title="KICKOFF · 수도권 축구 매칭", page_icon="⚽", layout="wide")
st.markdown(APP_CSS, unsafe_allow_html=True)

# 위쪽 줄: 왼쪽은 제목, 오른쪽은 게시글 새로고침 패널(수집 시작일 · 설명 · 새로고침 버튼).
# 좁은 화면(모바일)에서는 Streamlit이 두 칸을 위아래로 쌓는다. 패널 안은 위젯을 한 줄에 하나씩 쌓아
# 칸이 좁아져도 글자가 깨지지 않게 하고, 설명은 마우스를 올려야 뜨는 help= 대신 늘 보이는 글자로 둔다.
# 배포에서는 패널이 없고 제목만 전체 폭으로 나온다.
today = date.today()
refresh_on = updater.refresh_enabled(updater.read_setting(updater.REFRESH_SETTING))
if refresh_on:
    col_hero, col_panel = st.columns([3, 2], gap="medium", vertical_alignment="center")
else:
    col_hero, col_panel = st.container(), None
with col_hero:
    st.markdown(
        """
        <div class="app-hero">
          <div class="hero-eyebrow">KICKOFF</div>
          <div class="hero-title">이번 주 축구,<br><span class="hl">어디서</span> 할까? <span class="hl">누구랑</span> 할까?</div>
          <div class="hero-sub">Find your match. Kick off.<br>서울·경기·인천 축구 매칭·양도·초청 경기를 한곳에서</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# 새로고침은 서버 전체에서 한 번에 한 명, 끝난 뒤 10분은 아무도 못 누른다(updater.GATE). 누른 사람의 요청은 버튼의
# on_click이 표시만 해 두고, 이번 실행의 맨 앞에서 문지기를 통과해야 크롤링이 돈다. 그래야 이번 실행에서 버튼을 그릴 때
# 이미 "진행 중"이라 비활성으로 그려진다.
def _request_refresh():
    st.session_state["refresh_requested"] = True


@st.fragment(run_every=1)
def _cooldown_note():
    """버튼 밑 안내와 카운트다운. 1초마다 이 조각만 다시 그리고, 풀리면 화면 전체를 다시 그려 버튼을 켠다."""
    state, seconds = updater.GATE.status()
    if state == updater.READY:
        st.rerun()
    st.caption(updater.countdown_text(state, seconds))


updater.GATE.cooldown = updater.cooldown_seconds(updater.read_setting(updater.COOLDOWN_SETTING))
requested = st.session_state.pop("refresh_requested", False)
claimed = requested and updater.GATE.try_start()

cooldown_slot = None
if col_panel is not None:
    with col_panel:
        with st.container(border=True):
            crawl_from = st.date_input("수집 시작일", value=today.replace(day=1), max_value=today)
            st.caption(render.crawl_range_note(crawl_from, today))
            st.button("🔄 게시글 새로고침", width="stretch", on_click=_request_refresh,
                      disabled=updater.GATE.status()[0] != updater.READY)
            cooldown_slot = st.empty()

# 마지막 업데이트와 보는 기간. 새로고침이 끝나 데이터를 읽은 뒤에 채우려고 자리만 잡아 둔다.
mtime_slot = st.empty()

crawl_to = today

if requested and not claimed:
    st.info("다른 곳에서 이미 새로고침 중이거나 방금 마쳐서 이번 요청은 실행하지 않았어요. 카운트다운이 끝나면 다시 누를 수 있어요.")

if claimed:
    try:
        # 게시판당 최대 페이지 수(테스트값 ↔ 운영값)는 viewer/updater.py의 crawl_pages()에서 정한다.
        crawl_pages = updater.crawl_pages(today, crawl_from)
        with st.status("게시글 새로고침 중...", expanded=True) as status:
            try:
                st.write(f"1/2 크롤링 중... (작성일 {crawl_from} ~ {crawl_to})")
                st.code(updater.run_script(
                    "crawl_posts.py",
                    "--date-from", crawl_from.isoformat(),
                    "--date-to", crawl_to.isoformat(),
                    "--max-pages", str(crawl_pages),
                ))
                st.write("2/2 파싱 중... (parse_posts.py)")
                st.code(updater.run_script("parse_posts.py"))
                status.update(label="새로고침 완료 — 아래 목록은 최신 게시글입니다", state="complete", expanded=False)
            except Exception as e:
                status.update(label="새로고침 실패 — 기존 데이터로 표시합니다", state="error")
                st.error(f"{e}")
    finally:
        updater.GATE.finish()  # 성공이든 실패든 끝난 순간부터 10분을 센다. 화면이 중간에 끊겨도 반드시 푼다.

# 카운트다운은 크롤링이 끝난 뒤에 그린다. 크롤링 중에 1초마다 도는 조각이 있으면 실행과 겹칠 수 있다.
# 방금 크롤링한 접속은 버튼이 "진행 중"으로 비활성이 되어 있으니, 쿨다운이 0초라 이미 풀렸어도 조각을 그려
# 풀린 것을 보고 화면을 다시 그리게(버튼 켜기) 한다.
if cooldown_slot is not None and (claimed or updater.GATE.status()[0] != updater.READY):
    with cooldown_slot.container():
        _cooldown_note()

dataset = data.load_dataset(data.remote_base(updater.read_setting(data.DATA_URL_SETTING)))
posts = dataset.posts

# 개발 편의용: json에 담긴 전체 글 수. 도시·글 구분 필터와 재게시 접기를 적용하기 전 값이다.
# 한 글에 날짜가 여러 개면 날짜마다 항목이 있으니, 항목이 아니라 글 주소로 센다.
total_posts = len({p["url"] for p in posts})
# 마지막 업데이트 시각과, 지금 화면이 어느 기간에 작성된 글을 바탕으로 하는지(이 위에 지역·요일 등 필터가 걸린다).
# 기간은 파일에 든 글의 작성일에서 읽으므로, 수집 시작일 칸의 값(다음에 수집할 범위)과 다를 수 있다.
range_note = render.data_range_note(data.created_range(posts), total_posts, today)
if dataset.source == data.SAMPLE:
    hint = ""
    if dataset.remote_failed:
        hint += " 최신 데이터를 불러오지 못했어요. 잠시 뒤 다시 열어 보세요."
    if refresh_on:  # 새로고침 버튼이 없는 배포에서는 그 버튼을 안내하지 않는다.
        hint += " 게시글 새로고침을 누르면 최신 글로 바뀝니다."
    mtime_slot.caption(f"샘플 데이터입니다.{hint} · {range_note}")
elif dataset.updated and (dataset.source == data.REMOTE or refresh_on):
    # 로컬 파일의 수정 시각은 데이터를 만든 때와 같을 때만(로컬 실행) 적는다. 배포에서 저장소에 든 파일이라면 그 시각은
    # 저장소를 내려받은 때라 적지 않는다. data 브랜치 데이터는 워크플로가 올린 meta.json의 만든 시각을 적는다.
    mtime_slot.caption(f"마지막 업데이트 {dataset.updated:%Y-%m-%d %H:%M} · {range_note}")
else:
    mtime_slot.caption(range_note)

# 글의 필드 목록은 parsing/schema.py가 정한다. 뷰어는 그 필드를 계산 없이 읽기만 하므로,
# 필드가 빠진 옛 형식 파일은 중간에 KeyError로 죽기 전에 여기서 안내하고 멈춘다.
# 안내할 해결 방법은 데이터가 어디서 왔는지에 따라 다르다: data 브랜치는 워크플로를 다시 돌리고, 로컬 파일은 다시 만든다.
if not posts:
    st.info(
        "data 브랜치에 글이 없습니다. GitHub Actions의 'Crawl posts' 워크플로를 다시 실행해 주세요."
        if dataset.source == data.REMOTE else
        "표시할 글이 없습니다. 위의 '게시글 새로고침'으로 글을 수집해 주세요."
        if refresh_on else
        "표시할 글이 없습니다. 로컬에서 크롤링·파싱을 돌려 만든 `posts_temp.json`을 올려 주세요."
    )
    st.stop()
_missing = missing_fields(posts)
if _missing:
    st.error(
        f"`{dataset.label}`이 옛 형식이라 읽을 수 없습니다 (없는 필드: {', '.join(_missing)}). "
        + ("GitHub Actions의 'Crawl posts' 워크플로를 다시 실행해 data 브랜치를 새로 만들어 주세요."
           if dataset.source == data.REMOTE else
           "위의 '게시글 새로고침'을 누르거나 `python parse_posts.py`를 다시 실행해 주세요."
           if refresh_on else
           "로컬에서 `python parse_posts.py`를 다시 실행해 만든 `posts_temp.json`을 올려 주세요.")
    )
    st.stop()

df = data.build_frame(posts)
all_intents = sorted(df["intent"].dropna().unique().tolist())


# ── 재게시·비슷한 경기 글 ────────────────────────
# 같은 경기로 여러 번 올라온 글과, 장소·경기일·시간은 같고 글 구분만 다른 비슷한 경기는 파싱 단계
# (parsing/repost.py)에서 이미 묶여 있다. 뷰어는 읽기만 한다.
#   repost_of / reposts / repost_count    : 같은 경기. 접힐 글이면 대표 글의 url, 대표 글의 이전 글 목록, 그 건수
#   similar_of / similars / similar_count : 비슷한 경기. 접힐 글이면 카드 대표 글의 url, 카드에 접힌 글 목록, 그 건수
# 글 목록 항목은 {created, url, source, title, intent}이다.
has_reposts = bool(filters.folded_mask(df).any())

# ── 필터 상태 초기화 ────────────────────────────
selected_dates = None
df_complete = None
date_filter_label = None
include_no_date = include_no_time = include_no_place = False

# ── 사이드바 ①: 보기 방식 · 지역 ────────────────
# 필터는 모두 왼쪽 사이드바에 펼쳐 둔다(팝오버로 접어 두지 않는다). 아래 ②가 이어서 그린다.
with st.sidebar:
    st.markdown('<div class="side-label">🔍 보기 방식</div>', unsafe_allow_html=True)
    view_mode = st.segmented_control(
        "보기 방식",
        [VIEW_FILTERED, VIEW_ALL],
        default=VIEW_FILTERED,
        label_visibility="collapsed",
        help="필터보기: 날짜·시간·장소가 모두 입력된 게시글만 표시",
    ) or VIEW_FILTERED

    _dup_total = int(filters.folded_mask(df).sum())
    dedup_on = st.checkbox(
        f"재게시·비슷한 글 접기{f' ({_dup_total}건)' if _dup_total else ''}",
        value=True,
        help="같은 경기(장소·경기일·시간·글 구분)로 여러 번 올라온 글과, 장소·경기일·시간은 같고 글 구분만 "
             "다른 비슷한 경기를 최신 1건만 표시하고 나머지는 카드 안에 접어 둡니다. "
             "글 구분 필터는 접힌 글의 구분도 함께 봅니다.",
    )

    # 지역은 시도 → 시군구 2단이고, 아무것도 고르지 않으면 전체 지역이다.
    st.markdown('<div class="side-label">📍 지역</div>', unsafe_allow_html=True)
    selected_sidos = st.pills(
        "시도 선택",
        options=filters.sido_options(df),
        selection_mode="multi",
        default=[],
        format_func=filters.sido_label,
        label_visibility="collapsed",
        help="아무것도 고르지 않으면 전체 지역입니다. 시도를 고르면 시군구를 고를 수 있습니다.",
    ) or []
    _sub_options = filters.sub_region_options(df, selected_sidos)
    selected_subs = []
    if _sub_options:
        st.markdown('<div class="side-label">시군구</div>', unsafe_allow_html=True)
        selected_subs = st.pills(
            "시군구 선택",
            options=_sub_options,
            selection_mode="multi",
            default=[],
            label_visibility="collapsed",
            help="시군구를 고른 시도는 그 시군구만, 고르지 않은 시도는 전체를 보여 줍니다.",
        ) or []

# 재게시·비슷한 글 접기: 카드 대표행만 남기고 접히는 글 제거 (이후 필터·KPI는 대표행 기준, 글 구분 필터만 접힌 글도 봄)
df = filters.fold_reposts(df, dedup_on)

# ── 사이드바 ②: 글 구분 · 마감 · 요일 · 시간대 · 장소 검색 · 미완성 포함 · 경기 날짜 ──
# 재게시 접기를 거친 df가 있어야 df_complete와 날짜 달력을 만들 수 있어서 ①과 따로 연다.
with st.sidebar:
    st.divider()
    st.markdown('<div class="side-label">🏷️ 글 구분</div>', unsafe_allow_html=True)
    selected_intents = st.pills(
        "글 구분",
        options=all_intents,
        selection_mode="multi",
        default=all_intents,
        label_visibility="collapsed",
    )
    exclude_closed = st.checkbox("마감된 글 제외", value=False)

    st.markdown('<div class="side-label">📆 요일</div>', unsafe_allow_html=True)
    # key는 style.css가 이 칩 줄만 골라 좌우 여백을 줄이는 데 쓴다(7개가 사이드바 한 줄에 들어가게).
    selected_weekdays = st.pills(
        "요일",
        options=filters.WEEKDAY_OPTIONS,
        selection_mode="multi",
        default=[],
        key="weekday_pills",
        label_visibility="collapsed",
        help="경기 날짜의 요일 기준입니다. 아무것도 고르지 않으면 전체이고, 고르면 경기 날짜를 모르는 글은 빠집니다.",
    ) or []

    st.markdown('<div class="side-label">🕐 시간대</div>', unsafe_allow_html=True)
    selected_bands = st.pills(
        "시간대",
        options=filters.TIME_BAND_OPTIONS,
        selection_mode="multi",
        default=[],
        label_visibility="collapsed",
        help="경기 시작 시각 기준입니다(오전 ~11:59, 낮 ~17:59, 저녁 18시부터). "
             "아무것도 고르지 않으면 전체이고, 고르면 시간을 모르는 글은 빠집니다.",
    ) or []

    # 장소는 칩을 누르는 대신 이름의 일부를 쳐서 찾는다(장소가 100곳이 넘어 칩으로는 펼칠 수 없다).
    # 쓰는 법은 마우스를 올려야 뜨는 도움말이 아니라 화면에 늘 보이는 글자로 적는다.
    st.markdown('<div class="side-label">🥅 장소</div>', unsafe_allow_html=True)
    venue_query = st.text_input(
        "장소 검색", placeholder="예: 백운공원, 하남 주경기장", label_visibility="collapsed",
    )
    st.caption("장소 이름의 일부를 입력하세요. 쉼표(,)로 여러 곳을 함께 찾습니다.")

    if view_mode == VIEW_FILTERED:
        st.divider()
        st.markdown('<div class="side-label">🧩 미완성 항목 포함</div>', unsafe_allow_html=True)
        incomplete = st.pills(
            "미완성 포함",
            options=["날짜", "시간", "장소"],
            selection_mode="multi",
            default=[],
            label_visibility="collapsed",
            help="선택한 항목이 비어 있어도 목록에 표시합니다",
        )
        include_no_date  = "날짜" in incomplete
        include_no_time  = "시간" in incomplete
        include_no_place = "장소" in incomplete

        df_complete = filters.complete_rows(
            filters.rows_in_region(df, selected_sidos, selected_subs),
            include_no_date, include_no_time, include_no_place,
        )
        valid_dts = filters.valid_match_dates(df_complete)

        st.divider()
        st.markdown('<div class="side-label">📅 경기 날짜</div>', unsafe_allow_html=True)
        if valid_dts:
            dmin, dmax = valid_dts[0], valid_dts[-1]
            picked = st.date_input(
                "날짜 범위",
                value=(dmin, dmax),
                min_value=dmin,
                max_value=dmax,
                label_visibility="collapsed",
                help="달력에서 시작일과 종료일을 차례로 클릭하세요",
            )
            # 시작일만 클릭한 상태면 1개짜리 튜플이 오므로 종료일로도 사용
            if isinstance(picked, (tuple, list)):
                start = picked[0]
                end = picked[1] if len(picked) == 2 else picked[0]
            else:
                start = end = picked
            selected_dates = filters.dates_in_range(df_complete, start, end)
            if not (start == dmin and end == dmax):
                date_filter_label = f"{start.month}/{start.day}~{end.month}/{end.day}"
        else:
            selected_dates = None  # 달력 자체가 없으면 날짜 필터 미적용
            if df_complete.empty:
                st.warning("조건에 맞는 게시글이 없습니다.")

# ── 활성 필터 칩 ────────────────────────────────
chips: list[tuple[str, str, bool]] = []
region_label = filters.region_summary(selected_sidos, selected_subs)
if region_label:
    chips.append(("📍", region_label, True))
if view_mode == VIEW_ALL:
    chips.append(("👁️", VIEW_ALL, False))
if selected_intents and set(selected_intents) != set(all_intents):
    _label = (
        f"{selected_intents[0]} 외 {len(selected_intents) - 1}"
        if len(selected_intents) > 1 else selected_intents[0]
    )
    chips.append(("🏷️", _label, False))
if exclude_closed:
    chips.append(("⛔", "모집중만", False))
if selected_weekdays and set(selected_weekdays) != set(filters.WEEKDAY_OPTIONS):
    # 칩을 고른 순서가 아니라 월~일 순서로 보여 준다
    chips.append(("📆", "·".join(w for w in filters.WEEKDAY_OPTIONS if w in selected_weekdays), False))
if selected_bands and set(selected_bands) != set(filters.TIME_BAND_OPTIONS):
    chips.append(("🕐", "·".join(selected_bands), False))
if not dedup_on and has_reposts:
    chips.append(("🔁", "재게시·비슷한 글 펼침", False))
if date_filter_label:
    chips.append(("📅", date_filter_label, False))
_incomplete_on = [
    k for k, v in (("날짜", include_no_date), ("시간", include_no_time), ("장소", include_no_place)) if v
]
if _incomplete_on:
    chips.append(("🧩", f"{'·'.join(_incomplete_on)} 미완성 포함", False))
if filters.venue_terms(venue_query):
    chips.append(("🥅", f"장소 {' '.join(venue_query.split())}", False))

if chips:
    st.markdown(render.build_filter_chips(chips), unsafe_allow_html=True)

# ── 필터 적용 ───────────────────────────────────
view = filters.apply_filters(
    df, df_complete,
    view_mode=view_mode, selected_sidos=selected_sidos, selected_subs=selected_subs,
    selected_intents=selected_intents, exclude_closed=exclude_closed,
    selected_bands=selected_bands, include_no_time=include_no_time,
    selected_weekdays=selected_weekdays, include_no_date=include_no_date,
    venue_query=venue_query, include_no_place=include_no_place,
    selected_dates=selected_dates,
)

# ── KPI 요약 ────────────────────────────────────
open_count, week_count = filters.kpi_counts(view, today)
st.markdown(render.build_kpi_row(len(view), open_count, week_count), unsafe_allow_html=True)

# ── 게시글 테이블 ───────────────────────────────
caption_region = region_label or "전체 지역"
if view_mode == VIEW_ALL:
    st.caption(f"[{caption_region}] 전체 {len(view)}개 표시 중")
else:
    total_complete = len(df_complete) if df_complete is not None else 0
    st.caption(f"[{caption_region}] 조건 충족 {total_complete}개 중 · {len(view)}개 표시 중")
st.markdown(render.build_match_list(view, all_intents, today), unsafe_allow_html=True)
