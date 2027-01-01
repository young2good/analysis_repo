"""data 브랜치에 같이 올릴 meta.json을 만든다. 앱이 "마지막 업데이트" 시각을 보여 주는 데 쓴다.

앱은 data 브랜치의 파일을 내려받아서 파일 수정 시각으로는 데이터를 만든 때를 알 수 없다(내려받은 때가 된다).
그래서 파싱이 끝난 직후의 시각을 파일에 적어 둔다. generated_at은 UTC이고, 한국 시각으로 바꾸는 것은 앱이 한다.

사용: python write_meta.py <meta.json> <posts_temp.json> [--days N] [--run-id ID]
"""
import argparse
import json
import sys
from datetime import datetime, timezone


def build_meta(posts, days=None, run_id=None, now=None) -> dict:
    """meta.json에 들어갈 내용. 앱이 읽는 것은 generated_at뿐이고, 나머지는 사람이 확인하는 용도다."""
    now = now or datetime.now(timezone.utc)
    meta = {
        "generated_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "posts": len({p.get("url") for p in posts}),  # 한 글이 날짜마다 항목으로 나뉘어 있어도 한 번만 센다
    }
    if days is not None:
        meta["days"] = days
    if run_id:
        meta["run_id"] = str(run_id)
    return meta


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("meta_path")
    parser.add_argument("posts_path")
    parser.add_argument("--days", type=int)
    parser.add_argument("--run-id")
    args = parser.parse_args(argv)
    with open(args.posts_path, encoding="utf-8") as f:
        posts = json.load(f)
    meta = build_meta(posts, args.days, args.run_id)
    with open(args.meta_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"{args.meta_path}: {meta}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
