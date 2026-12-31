"""진단: 이 실행 환경에서 다음·네이버 카페에 닿는지 확인한다.

크롤러가 실제로 보내는 첫 요청(첫 게시판 1페이지)과, 비교용으로 포털·카페 첫 화면을 몇 번씩 요청해
성공 여부·상태 코드·오류 종류·걸린 시간을 표로 남긴다. 어디까지 열리는지(연결 자체가 안 되는지,
접속은 되는데 거부되는지, 열리긴 하는데 내용이 다른지)를 구분하는 것이 목적이다.

진단용이라 결과가 나빠도 종료 코드는 0이다(크롤링을 막지 않는다).
요약은 GitHub Actions의 작업 요약($GITHUB_STEP_SUMMARY)에 쓰고, 없으면 화면에만 찍는다.

사용 (app_creator 폴더에서):
    PYTHONPATH=. python ../.github/scripts/probe_hosts.py
"""
import os
import re
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import urlparse

import requests

ATTEMPTS = 3
TIMEOUT = (8, 10)  # (연결, 응답) 초
GAP_SEC = 1.0      # 같은 대상에 연달아 보내지 않도록 시도 사이 간격

DAUM_DEPTH = re.compile(r"firstBbsDepth:\s*'([^']+)'")


@dataclass
class Target:
    name: str
    url: str
    check: Callable                      # response -> (정상 내용인가, 메모)
    params: dict = field(default_factory=dict)
    headers: dict = field(default_factory=dict)


def classify(exc) -> str:
    """요청 예외를 사람이 읽는 종류로 바꾼다. (ConnectTimeout은 ConnectionError의 하위라 먼저 본다)"""
    if isinstance(exc, requests.exceptions.ConnectTimeout):
        return "연결 시간 초과"
    if isinstance(exc, requests.exceptions.ReadTimeout):
        return "응답 시간 초과"
    if isinstance(exc, requests.exceptions.SSLError):
        return "SSL 오류"
    if isinstance(exc, requests.exceptions.ConnectionError):
        return "연결 오류"
    return type(exc).__name__


def reachable_check(resp):
    return resp.status_code < 400, ""


def daum_list_check(resp):
    """다음 목록 페이지: 크롤러가 다음 페이지로 넘어갈 때 쓰는 값(firstBbsDepth)이 들어 있는가."""
    if resp.status_code >= 400:
        return False, ""
    found = bool(DAUM_DEPTH.search(resp.text))
    return found, "" if found else "목록 구조 없음(차단·안내 화면일 수 있음)"


def naver_list_check(resp):
    """네이버 목록 API: JSON이고 message.result.articleList가 있는가."""
    if resp.status_code >= 400:
        return False, ""
    try:
        result = resp.json()["message"]["result"]
    except (ValueError, KeyError, TypeError):
        return False, "JSON 구조 아님(차단·안내 화면일 수 있음)"
    if "articleList" not in result:
        return False, "articleList 없음"
    return True, f"글 {len(result['articleList'])}개"


def build_targets():
    """크롤러와 같은 주소·머리글·게시판을 쓴다 (app_creator가 PYTHONPATH에 있어야 한다)."""
    from crawlers import daum_cafe, naver_cafe
    from crawlers.boards import DAUM_CAFES, NAVER_CAFES

    d_cafe = DAUM_CAFES[0]
    d_board = d_cafe["boards"][0]
    n_cafe = NAVER_CAFES[0]
    n_board = n_cafe["boards"][0]
    ua = {"User-Agent": daum_cafe.HEADERS["User-Agent"]}
    return [
        Target(
            "다음 카페 목록 (크롤러 첫 요청)",
            f"https://cafe.daum.net/_c21_/bbs_list?grpid={d_cafe['grpid']}&fldid={d_board['id']}",
            daum_list_check,
            headers={**daum_cafe.HEADERS, "Referer": f"https://cafe.daum.net/{d_cafe['cafe']}/{d_board['id']}"},
        ),
        Target(
            "네이버 카페 목록 API (크롤러 첫 요청)",
            naver_cafe.API_URL,
            naver_list_check,
            params={
                "search.clubid": n_cafe["clubid"],
                "search.menuid": n_board["id"],
                "search.page": "1",
                "search.perPage": str(naver_cafe.PER_PAGE),
                "search.queryType": "lastArticle",
            },
            headers=naver_cafe.HEADERS,
        ),
        Target("다음 카페 첫 화면", "https://cafe.daum.net/", reachable_check, headers=ua),
        Target("네이버 카페 첫 화면", "https://cafe.naver.com/", reachable_check, headers=ua),
        Target("다음 포털", "https://www.daum.net/", reachable_check, headers=ua),
        Target("네이버 포털", "https://www.naver.com/", reachable_check, headers=ua),
    ]


def probe_once(target, get=requests.get, clock=time.monotonic):
    """한 번 요청해 결과를 dict로 돌려준다. 예외는 밖으로 내보내지 않는다."""
    started = clock()
    try:
        resp = get(target.url, params=target.params or None, headers=target.headers, timeout=TIMEOUT)
    except requests.exceptions.RequestException as exc:
        return {"ok": False, "status": None, "error": classify(exc), "note": "", "seconds": clock() - started}
    good, note = target.check(resp)
    return {"ok": good, "status": resp.status_code, "error": "", "note": note, "seconds": clock() - started}


def probe(target, attempts=ATTEMPTS, get=requests.get, sleep=time.sleep, clock=time.monotonic):
    results = []
    for i in range(attempts):
        if i:
            sleep(GAP_SEC)
        results.append(probe_once(target, get=get, clock=clock))
    return results


def resolve(host, getaddrinfo=socket.getaddrinfo):
    """DNS가 되는지와 어떤 주소로 풀리는지. 실패하면 오류 문구를 돌려준다."""
    try:
        infos = getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError as exc:
        return f"DNS 실패({type(exc).__name__})"
    addrs = sorted({info[4][0] for info in infos})
    return ", ".join(addrs[:3]) + (" …" if len(addrs) > 3 else "")


def describe(results) -> str:
    """시도 결과들을 한 칸짜리 문장으로: 상태 코드·오류 종류를 개수와 함께."""
    parts = []
    counts = {}
    for r in results:
        key = r["error"] or f"HTTP {r['status']}" + ("" if r["ok"] else f" ({r['note'] or '내용 이상'})")
        counts[key] = counts.get(key, 0) + 1
    for key, n in counts.items():
        parts.append(f"{key} ×{n}")
    notes = sorted({r["note"] for r in results if r["ok"] and r["note"]})
    return ", ".join(parts) + (f" · {', '.join(notes)}" if notes else "")


def render(rows) -> str:
    """rows: [(Target, results, dns)] → 마크다운 요약."""
    lines = [
        "## 접속 진단",
        "",
        "| 대상 | 성공/시도 | 결과 | 평균 소요(초) | DNS |",
        "| --- | ---: | --- | ---: | --- |",
    ]
    for target, results, dns in rows:
        ok = sum(1 for r in results if r["ok"])
        avg = sum(r["seconds"] for r in results) / len(results) if results else 0.0
        lines.append(f"| {target.name} | {ok}/{len(results)} | {describe(results)} | {avg:.1f} | {dns} |")
    lines += ["", conclusion(rows)]
    return "\n".join(lines) + "\n"


def conclusion(rows) -> str:
    """표만 보고 읽기 어려운 사람을 위한 한두 줄 해석."""
    by_name = {t.name: results for t, results, _ in rows}

    def all_ok(prefix):
        group = [r for name, results in by_name.items() if name.startswith(prefix) for r in results]
        return bool(group) and all(r["ok"] for r in group)

    def none_ok(prefix):
        group = [r for name, results in by_name.items() if name.startswith(prefix) for r in results]
        return bool(group) and not any(r["ok"] for r in group)

    notes = []
    for label, prefix in (("다음", "다음"), ("네이버", "네이버")):
        if not any(name.startswith(prefix) for name in by_name):
            continue  # 그 사이트 대상이 없으면 말하지 않는다
        if all_ok(prefix):
            notes.append(f"- {label}: 모두 열립니다.")
        elif none_ok(prefix):
            errors = {r["error"] for name, results in by_name.items() if name.startswith(prefix) for r in results if r["error"]}
            hint = (" 연결 시간 초과가 반복되면 이 실행 서버(해외 IP)의 연결을 받지 않는 것일 가능성이 큽니다."
                    if "연결 시간 초과" in errors else "")
            notes.append(f"- {label}: 하나도 열리지 않습니다.{hint}")
        else:
            notes.append(f"- {label}: 일부만 열립니다(위 표에서 어느 대상인지 확인).")
    return "\n".join(notes)


def main(argv, targets=None, get=requests.get):
    targets = targets if targets is not None else build_targets()
    with ThreadPoolExecutor(max_workers=len(targets)) as pool:
        futures = [pool.submit(probe, t, get=get) for t in targets]
        results = [f.result() for f in futures]
    rows = [(t, res, resolve(urlparse(t.url).hostname)) for t, res in zip(targets, results)]
    text = render(rows)
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
