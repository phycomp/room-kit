"""cubicrouter CLI：python3 -m cubicrouter.cli packages|showcase"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .channels import CHANNELS
from .listing_router import build_packages
from .showcase import build_showcase


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="cubicrouter 上架包與展示頁產生器")
    sub = parser.add_subparsers(dest="command", required=True)

    packages = sub.add_parser("packages", help="產生多通路上架包")
    packages.add_argument("--manifest", required=True)
    packages.add_argument("--assets", required=True)
    packages.add_argument("--out", required=True)
    packages.add_argument("--channels", nargs="*", default=None)

    showcase = sub.add_parser("showcase", help="產生創客展示頁")
    showcase.add_argument("--manifest", required=True)
    showcase.add_argument("--assets", required=True)
    showcase.add_argument("--out", required=True)
    showcase.add_argument("--creator", default="")
    showcase.add_argument("--title", default="")
    return parser


def main() -> int:
    args = _parser().parse_args()
    if args.command == "packages":
        channels = args.channels
        if channels:
            unknown = [c for c in channels if c not in CHANNELS]
            if unknown:
                raise SystemExit("未知通路：" + ", ".join(unknown))
        result = build_packages(args.manifest, args.assets, args.out, channels=channels)
    else:
        result = build_showcase(
            args.manifest,
            args.assets,
            args.out,
            creator=args.creator,
            title=args.title,
        )
        result["index"] = str(Path(result["html"]).parent / "index.json")
        Path(result["index"]).write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
