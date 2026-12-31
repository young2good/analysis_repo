#!/usr/bin/env bash
# 결과 파일을 data 브랜치에 올린다.
#
# 매번 "커밋 하나짜리 새 이력"으로 덮어쓴다(강제 푸시). 갱신이 반복돼도 저장소가 커지지 않고, 앱은 늘 최신 파일 하나만 읽는다.
# 이력이 필요 없는 데이터 전용 브랜치에만 쓰도록 브랜치 이름은 data 또는 data-로 시작하는 것만 받는다(master 보호).
#
# 사용: publish_data.sh <브랜치> <커밋 메시지> <파일>...
# 환경변수:
#   PUBLISH_URL   올릴 저장소 주소 (기본 https://github.com/$GITHUB_REPOSITORY.git, 시험할 때는 로컬 경로)
#   GITHUB_TOKEN  있으면 이 토큰으로 인증한다 (Actions에서는 secrets.GITHUB_TOKEN)
set -euo pipefail

if [ "$#" -lt 3 ]; then
  echo "사용: $0 <브랜치> <커밋 메시지> <파일>..." >&2
  exit 2
fi
branch="$1"
message="$2"
shift 2

case "$branch" in
  data | data-*) ;;
  *)
    echo "거부: '$branch' 브랜치에는 올리지 않습니다(data 또는 data-로 시작하는 이름만 허용)." >&2
    exit 2
    ;;
esac

url="${PUBLISH_URL:-https://github.com/${GITHUB_REPOSITORY:?PUBLISH_URL 또는 GITHUB_REPOSITORY가 필요합니다}.git}"

for f in "$@"; do
  [ -f "$f" ] || { echo "파일이 없습니다: $f" >&2; exit 2; }
done

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

cp -- "$@" "$work"/
git -C "$work" init -q -b "$branch"
# 이 PC처럼 autocrlf가 켜진 곳에서도 파일을 바이트 그대로 올린다(줄바꿈 변환 끔).
git -C "$work" config core.autocrlf false
git -C "$work" config user.name "github-actions[bot]"
git -C "$work" config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git -C "$work" add -A
git -C "$work" commit -q -m "$message"

auth=()
if [ -n "${GITHUB_TOKEN:-}" ]; then
  # actions/checkout이 쓰는 것과 같은 방식. 토큰을 주소에 넣지 않는다.
  basic="$(printf 'x-access-token:%s' "$GITHUB_TOKEN" | base64 | tr -d '\n')"
  echo "::add-mask::$basic"
  auth=(-c "http.extraheader=AUTHORIZATION: basic $basic")
fi

git -C "$work" "${auth[@]}" push --force "$url" "HEAD:refs/heads/$branch"
echo "올렸습니다: $branch ($(git -C "$work" rev-parse --short HEAD)), 파일 $#개"
