"""게시글 제목에서 장소를 추출해 표준 장소명·도시로 매핑하는 모듈.

parse_posts.py 파이프라인에서 사용한다.
장소 사전은 parsing/data/ 의 CSV 두 개로 관리한다 (엑셀로 열어 편집 가능, UTF-8 BOM).
  - venues.csv:  std_name, city, sido, gu   표준 장소명 → 도시·시도·구
                 (gu는 서울·인천은 필수이고 시군구 칩에 쓰인다. 경기는 칩이 city까지만 쓰므로
                  비워도 되고, 넣어 둔 값(안양 동안구 등)은 화면에서 쓰지 않는다. 동·읍·면 값은 넣지 않는다)
  - aliases.csv: alias, std_name        게시글 표기 변형 → 표준 장소명
새 장소는 venues.csv에 한 줄, 표기 변형은 aliases.csv에 한 줄 추가하면 된다.

구장 번호로 나뉘는 장소(뚝섬한강공원 1·2구장)는 번호가 든 alias("뚝섬한강공원1구장")를 둔다.
번호 alias는 제목 원문(공백 제거)에서 먼저 찾고, 번호 없이 쓴 글은 번호 없는 총칭 장소
("뚝섬한강공원축구장")로 간다.
"""
import csv
import re
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
VENUES_CSV = DATA_DIR / "venues.csv"
ALIASES_CSV = DATA_DIR / "aliases.csv"

# 구 단위 필터를 쓰는 시도: 이 시도의 장소는 gu가 반드시 있어야 한다.
GU_REQUIRED_SIDO = {"서울특별시", "인천광역시"}

STOPWORDS = [
    '무료초청', '매치초청', '초청경기', '초청매치', '초청',
    '신청합니다', '신청바랍니다', '신청',
    '경기모집', '경기신청', '경기',
    '주말리그', '주말', '리그',
    '구합니다', '구인', '모집합니다', '모집',
    '합니다', '입니다', '안내', '공지', '친선', '매칭',
    '상대팀', '상대', '팀', '쿼터', '이상', '무관',
]


def _read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [{k: (v or "").strip() for k, v in row.items()} for row in csv.DictReader(f)]


def load_venues():
    """표준 장소명 → {"city", "sido", "gu"} 사전을 반환한다. gu는 없으면 빈 문자열."""
    venues = {}
    for row in _read_csv(VENUES_CSV):
        std = row["std_name"]
        if not std:
            continue
        if not row["city"] or not row["sido"]:
            raise ValueError(f"venues.csv: '{std}'의 city/sido가 비어 있습니다.")
        if std in venues:
            raise ValueError(f"venues.csv: '{std}'가 중복되었습니다.")
        if row["sido"] in GU_REQUIRED_SIDO and not row.get("gu"):
            raise ValueError(f"venues.csv: '{std}'({row['sido']})의 gu가 비어 있습니다.")
        venues[std] = {"city": row["city"], "sido": row["sido"], "gu": row.get("gu", "")}
    return venues


def load_aliases(venues):
    """표기 변형(alias) → 표준 장소명 사전을 반환한다. 표준 장소명은 venues에 있어야 한다."""
    aliases = {}
    for row in _read_csv(ALIASES_CSV):
        alias, std = row["alias"], row["std_name"]
        if not alias:
            continue
        if std not in venues:
            raise ValueError(f"aliases.csv: '{alias}' → '{std}'는 venues.csv에 없는 장소입니다.")
        if alias in aliases:
            raise ValueError(f"aliases.csv: alias '{alias}'가 중복되었습니다.")
        aliases[alias] = std
    return aliases


def extract_venue_candidate(title):
    """제목에서 날짜·시간·요일·모집 상투어를 제거해 장소 후보 텍스트만 남긴다."""
    text = title
    text = re.sub(r'\d+월\s*\d*일?', '', text)
    text = re.sub(r'\d+일', '', text)
    text = re.sub(r'\d+시\s*[~\-]\s*\d+시', '', text)
    text = re.sub(r'오전|오후', '', text)
    text = re.sub(r'\d+시', '', text)
    text = re.sub(r'월요일|화요일|수요일|목요일|금요일|토요일|일요일', '', text)
    text = re.sub(r'\s*\d+구장', '', text)
    for w in STOPWORDS:
        text = text.replace(w, '')
    text = re.sub(r'\b[일월달]\b', '', text)
    text = re.sub(r'\b하{1,3}\b', '', text)
    text = re.sub(r'[^\w\s]', ' ', text, flags=re.UNICODE)
    text = re.sub(r'\d+', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text if text else None


def numbered_aliases(alias_map):
    """숫자가 든 alias(구장 번호로 나뉘는 장소의 표기)를 긴 것부터 반환한다."""
    return sorted((a for a in alias_map if re.search(r'\d', a)), key=len, reverse=True)


def match_numbered(title, numbered, alias_map):
    """제목 원문에서 번호가 든 alias를 찾아 표준 장소명을 반환한다. 없으면 None.

    장소 후보(extract_venue_candidate)는 "N구장"과 숫자를 지우므로 1구장과 2구장을 구별할 수 없다.
    그래서 번호로 나뉘는 장소는 원문 제목에서 공백을 뺀 채로 먼저 찾는다.
    """
    if not title or not numbered:
        return None
    compact = re.sub(r'\s+', '', title)
    for alias in numbered:
        if re.sub(r'\s+', '', alias) in compact:
            return alias_map[alias]
    return None


def region_names(venues):
    """venues의 city/sido/gu에서 지역명 집합을 만든다. '파주시'는 '파주'와 '파주시' 둘 다 포함한다.

    지역명만 있는 후보("파주")는 특정 장소를 가리키지 않으므로 역방향 매칭에서 제외하는 데 쓴다.
    """
    names = set()
    for v in venues.values():
        for key in ("city", "sido", "gu"):
            name = v[key]
            if name:
                names.add(name)
                names.add(re.sub(r'(특별시|광역시|시|구|군|도)$', '', name))
    return names


def match_venue(candidate, sorted_aliases, alias_map, venues, regions=frozenset()):
    """장소 후보 텍스트를 alias 사전과 매칭한다. (표준명, 도시, 시도, 구) 반환.

    1) 정방향: 후보 안에 alias가 들어 있으면 매칭 (긴 alias 우선).
    2) 역방향: 후보가 alias 안에 들어 있는 경우(후보가 축약형)는, 후보가 지역명이 아니고
       그 후보를 포함하는 alias들이 모두 같은 표준 장소를 가리킬 때만 매칭한다.
       "파주"처럼 지역명이거나 "남양주종합운동장"처럼 여러 장소(A·B·C 구장)에 걸치면
       임의로 고르지 않고 미매핑으로 둔다.
    """
    if not candidate:
        return None, None, None, None

    std = None
    for alias in sorted_aliases:
        if alias in candidate:
            std = alias_map[alias]
            break

    if std is None and candidate not in regions:
        stds = {alias_map[a] for a in sorted_aliases if candidate in a}
        if len(stds) == 1:
            std = stds.pop()

    if std is None:
        return None, None, None, None
    v = venues[std]
    return std, v["city"], v["sido"], v["gu"] or None


def apply_mapping(posts):
    """posts 각 항목에 venue_candidate / std_name / city / sido / gu 필드를 채워 반환한다."""
    venues = load_venues()
    alias_map = load_aliases(venues)
    sorted_aliases = sorted(alias_map.keys(), key=len, reverse=True)
    regions = region_names(venues)
    numbered = numbered_aliases(alias_map)

    for p in posts:
        candidate = extract_venue_candidate(p["title"])
        std = match_numbered(p["title"], numbered, alias_map)
        if std:
            v = venues[std]
            city, sido, gu = v["city"], v["sido"], v["gu"] or None
        else:
            std, city, sido, gu = match_venue(candidate, sorted_aliases, alias_map, venues, regions)
        p["venue_candidate"] = candidate
        p["std_name"] = std
        p["city"] = city
        p["sido"] = sido
        p["gu"] = gu
    return posts
